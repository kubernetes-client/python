# Copyright 2016 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import http
import inspect
import json
import pydoc
from collections.abc import Callable, Iterator
from typing import cast, Any, Generic, Literal, ParamSpec, Protocol, TypeVar, overload
from typing_extensions import TypedDict, NotRequired

from kubernetes import client

PYDOC_RETURN_LABEL = ":rtype:"
PYDOC_FOLLOW_PARAM = ":param follow:"

# Removing this suffix from return type name should give us event's object
# type. e.g., if list_namespaces() returns "NamespaceList" type,
# then list_namespaces(watch=true) returns a stream of events with objects
# of type "Namespace". In case this assumption is not true, user should
# provide return_type to Watch class's __init__.
TYPE_LIST_SUFFIX = "List"

HTTP_STATUS_GONE = http.HTTPStatus.GONE

_T = TypeVar("_T")
_P = ParamSpec("_P")


def _find_return_type(func: Callable[..., Any]) -> type[object] | str:
    return_type = inspect.signature(func).return_annotation
    if (
        return_type is not inspect.Signature.empty
        and return_type is not Any
        and inspect.isclass(return_type)
    ):
        return return_type
    if (
        isinstance(return_type, str)
        and hasattr(client.models, return_type)
    ):
        return return_type
    for line in (pydoc.getdoc(func) or '').splitlines():
        if line.startswith(PYDOC_RETURN_LABEL):
            return line[len(PYDOC_RETURN_LABEL):].strip()
    return ""


def iter_resp_lines(resp: Any, *, yield_unterminated_line: bool=False) -> Iterator[str]:
    """Yield newline-terminated lines decoded as utf-8 from resp.

    If yield_unterminated_line is True, data left in the buffer without a
    trailing newline when the stream ends is yielded as a final line.
    """
    buffer = bytearray()
    for segment in resp.stream(amt=None, decode_content=False):

        # Append the segment (chunk) to the buffer
        #
        # Performance note: depending on contents of buffer and the type+value of segment,
        # encoding segment into the buffer could be a wasteful step. The approach used here
        # simplifies the logic farther down, but in the future it may be reasonable to
        # sacrifice readability for performance.
        if isinstance(segment, bytes):
            buffer.extend(segment)
        elif isinstance(segment, str):
            buffer.extend(segment.encode("utf-8"))
        else:
            raise TypeError(
                f"Received invalid segment type, {type(segment)}, from stream. Accepts only 'str' or 'bytes'.")

        # Split by newline (safe for utf-8 because multi-byte sequences cannot contain the newline byte)
        next_newline = buffer.find(b'\n')
        while next_newline != -1:
            # Convert bytes to a valid utf-8 string, replacing any invalid utf-8 with the '�' character
            line = buffer[:next_newline].decode(
                "utf-8", errors="replace")
            buffer = buffer[next_newline+1:]
            if line:
                yield line
            else:
                yield ''  # Only print one empty line
            next_newline = buffer.find(b'\n')

    if yield_unterminated_line and buffer:
        yield buffer.decode("utf-8", errors="replace")


class ListResponse(Protocol[_T]):
    items: list[_T]


class WatchEvent(TypedDict, Generic[_T]):
    type: Literal["ADDED", "MODIFIED", "DELETED", "BOOKMARK", "ERROR"]
    object: _T
    raw_object: NotRequired[dict[str, Any]]


class Watch:

    def __init__(self, return_type: type[Any] | str | None = None):
        self._raw_return_type = return_type
        self._stop = False
        self._api_client = client.ApiClient()
        self.resource_version: str | int | None = None
        self._resp: Any = None

    def stop(self) -> None:
        self._stop = True
        if hasattr(self, '_resp') and self._resp:
            import socket
            try:
                # Python SSL/socket GIL Workaround: Force-shutdown the raw socket under HTTP/1.1 
                # to immediately unblock the background thread blocked in CPython's ssl.read() recv_into
                # call. This avoids deadlock where close() hangs waiting for SSL socket locks held by 
                # the blocked read call. The actual response/connection closing is handled in the finally 
                # block when the stream loop exits.
                conn = getattr(self._resp, 'connection', None)
                sock = getattr(conn, 'sock', None) if conn else None
                if sock:
                    sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass

    def get_return_type(self, func: Callable[..., Any]) -> type[Any] | str:
        if self._raw_return_type:
            return self._raw_return_type
        return_type = _find_return_type(func)
        return_type_name = (
            return_type if isinstance(return_type, str) else return_type.__name__
        )
        if return_type_name.endswith(TYPE_LIST_SUFFIX):
            item_type_name = return_type_name[:-len(TYPE_LIST_SUFFIX)]
            if isinstance(return_type, str):
                return item_type_name
            return cast(str, getattr(client.models, item_type_name))
        return return_type

    def get_watch_argument_name(self, func: Callable[..., Any]) -> Literal['follow', 'watch']:
        if (
            'follow' in inspect.signature(func).parameters
            or PYDOC_FOLLOW_PARAM in (pydoc.getdoc(func) or '')
        ):
            return 'follow'
        else:
            return 'watch'

    def _track_raw_resource_version(self, event: Any) -> None:
        # Record the resource version of an event that was not
        # deserialized, so that a reconnect resumes from the last event.
        raw = event.get('object') if isinstance(event, dict) else None
        metadata = raw.get('metadata') if isinstance(raw, dict) else None
        rv = metadata.get('resourceVersion') \
            if isinstance(metadata, dict) else None
        if rv and event.get('type') != 'ERROR':
            self.resource_version = rv

    def unmarshal_event(self, data: str, return_type: str | type[Any] | None) -> Any | None:
        if not data or data.isspace():
            return None
        try:
            js = json.loads(data)
            js['raw_object'] = js['object']

            if not return_type:
                # The object stays a raw dict, e.g. for a lambda wrapper
                # around a list function; still track its resource version.
                self._track_raw_resource_version(js)
                return js

            if js['type'] == 'BOOKMARK':
                # Extract and store resource_version from BOOKMARK event for
                # efficiency. No deserialization as event can be incomplete.
                if isinstance(js['object'], dict) and 'metadata' in js['object']:
                    metadata = js['object']['metadata']
                    if isinstance(metadata, dict) and 'resourceVersion' in metadata:
                        self.resource_version = metadata['resourceVersion']
            elif js['type'] != 'ERROR':
                # deserialize() does accept non-strings, but the Openapi Generator
                # types it wrong
                # https://github.com/OpenAPITools/openapi-generator/pull/25798
                js['object'] = self._api_client.deserialize(
                    json.dumps(js['raw_object']),
                    return_type,  # type: ignore[arg-type]
                    'application/json',
                )
                if hasattr(js['object'], 'metadata'):
                    self.resource_version = js['object'].metadata.resource_version
                # For custom objects that we don't have model defined, json
                # deserialization results in dictionary
                elif (isinstance(js['object'], dict) and 'metadata' in js['object']
                      and 'resourceVersion' in js['object']['metadata']):
                    self.resource_version = js['object']['metadata'][
                        'resourceVersion']
            return js
        except json.JSONDecodeError:
            return None

    @overload
    def stream(
        self,
        func: Callable[_P, ListResponse[_T]],
        *args: _P.args,
        **kwargs: _P.kwargs,
    ) -> Iterator[WatchEvent[_T]]: ...

    @overload
    def stream(
        self,
        func: Callable[..., ListResponse[_T]],
        *args: Any,
        deserialize: Literal[False],
        **kwargs: Any,
    ) -> Iterator[dict[str, Any]]: ...

    @overload
    def stream(
        self,
        func: Callable[_P, str],
        *args: _P.args,
        **kwargs: _P.kwargs,
    ) -> Iterator[str]: ...

    @overload
    def stream(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Iterator[Any]: ...

    def stream(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Iterator[Any]:
        """Watch an API resource and stream the result back via a generator.

        Note that watching an API resource can expire. The method tries to
        resume automatically once from the last result, but if that last result
        is too old as well, an `ApiException` exception will be thrown with
        ``code`` 410. In that case you have to recover yourself, probably
        by listing the API resource to obtain the latest state and then
        watching from that state on by setting ``resource_version`` to
        one returned from listing.

        :param func: The API function pointer. Any parameter to the function
                     can be passed after this parameter.

        :return: Event object with these keys:
                   'type': The type of event such as "ADDED", "DELETED", etc.
                   'raw_object': a dict representing the watched object.
                   'object': A model representation of raw_object. The name of
                             model will be determined based on
                             the func's doc string. If it cannot be determined,
                             'object' value will be the same as 'raw_object'.

                   BOOKMARK events are yielded like other watch events. Their
                   'object' and 'raw_object' values remain dictionaries because
                   a bookmark can contain only resource metadata. The watcher
                   updates its resource_version from the bookmark so reconnects
                   continue from the latest observed position.

        Example:
            v1 = kubernetes.client.CoreV1Api()
            watch = kubernetes.watch.Watch()
            for e in watch.stream(v1.list_namespace, resource_version=1127):
                type_ = e['type']
                object_ = e['object']  # object is one of type return_type
                raw_object = e['raw_object']  # raw_object is a dict
                ...
                if should_stop:
                    watch.stop()
        """

        self._stop = False
        return_type = self.get_return_type(func)
        watch_arg = self.get_watch_argument_name(func)
        kwargs[watch_arg] = True
        kwargs['_preload_content'] = False
        self.resource_version = kwargs.get('resource_version')

        # Do not attempt retries if the caller bounds the watch with a timeout,
        # so the call returns within it. A timeout of 0 does not bound it: the
        # server falls back to its own default watch timeout (30-60 minutes by
        # default) exactly as when the argument is omitted, so reconnects stay
        # enabled, and None behaves the same. A negative value is not a bound
        # either way: the server skips its fallback and expires at once, so
        # retrying would spin.
        timeout_seconds = kwargs.get('timeout_seconds')
        disable_retries = timeout_seconds is not None and timeout_seconds != 0
        retry_after_410 = False
        deserialize = kwargs.pop('deserialize', True)
        while True:
            resp = func(*args, **kwargs)
            self._resp = resp
            try:
                # stop() may have been called while the request was in
                # flight. Keep this check after storing self._resp: stop()
                # sets _stop before reading _resp, so either this check sees
                # the flag or stop() sees the response and shuts it down.
                if self._stop:
                    break
                status = getattr(resp, 'status', None)
                if isinstance(status, int) and not 200 <= status <= 299:
                    self._api_client.response_deserialize(resp, {})
                # A watch event is complete only when terminated by a
                # newline, but the last log line may not end with one.
                for line in iter_resp_lines(
                        resp, yield_unterminated_line=watch_arg == "follow"):
                    # unmarshal when we are receiving events from watch,
                    # return raw string when we are streaming log
                    if watch_arg == "watch":
                        if deserialize:
                            event = self.unmarshal_event(line, return_type)
                        else:
                            # Only do basic JSON parsing, no deserialize
                            # Blank lines are not events.
                            event = json.loads(line) \
                                if line and not line.isspace() else None
                            self._track_raw_resource_version(event)
                        if isinstance(event, dict) \
                                and event['type'] == 'ERROR':
                            # 'object' of an ERROR event is never
                            # deserialized, so it is the raw Status dict.
                            obj = event['object']
                            # Current request expired, let's retry, (if enabled)
                            # but only if we have not already retried.
                            if not disable_retries and not retry_after_410 and \
                                    obj['code'] == HTTP_STATUS_GONE:
                                retry_after_410 = True
                                break
                            else:
                                reason = "%s: %s" % (
                                    obj['reason'], obj['message'])
                                raise client.exceptions.ApiException(
                                    status=obj['code'], reason=reason)
                        elif event is not None:
                            # unmarshal_event returns None for blank or
                            # undecodable lines; skip them.
                            retry_after_410 = False
                            yield event
                    else:
                        if line:
                            yield line  # Normal non-empty line
                        else:
                            yield ''  # Only yield one empty line
                    if self._stop:
                        break
            except Exception:
                # An error after stop was requested is not a failure:
                # stop() shuts the connection down, so the read fails.
                if not self._stop:
                    raise
                break
            finally:
                resp.close()
                resp.release_conn()
                self._resp = None
                if self.resource_version is not None:
                    kwargs['resource_version'] = self.resource_version
                else:
                    self._stop = True

            if self._stop or disable_retries:
                break
