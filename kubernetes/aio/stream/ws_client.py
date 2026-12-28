# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

from __future__ import annotations

import asyncio
import codecs
import json
from collections.abc import Awaitable, Coroutine, Generator
from contextlib import AbstractAsyncContextManager
from types import TracebackType
from typing import Any, Literal, TypeVar, cast, overload
from urllib.parse import urlencode, urlparse, urlunparse

from aiohttp import (ClientSession, ClientWebSocketResponse, ClientWSTimeout,
                     WSMsgType)
from aiohttp.client_ws import DEFAULT_WS_CLIENT_TIMEOUT

from kubernetes.aio.client import ApiClient
from kubernetes.aio.client.configuration import Configuration
from kubernetes.aio.client.rest import RESTResponse

RequestTimeout = float | tuple[float | None, float | None] | None
T = TypeVar('T')

STDIN_CHANNEL = 0
STDOUT_CHANNEL = 1
STDERR_CHANNEL = 2
ERROR_CHANNEL = 3
RESIZE_CHANNEL = 4
CLOSE_CHANNEL = 255

V4_CHANNEL_PROTOCOL = 'v4.channel.k8s.io'
V5_CHANNEL_PROTOCOL = 'v5.channel.k8s.io'


def get_websocket_url(url: str) -> str:
    parsed_url = urlparse(url)
    parts = list(parsed_url)
    if parsed_url.scheme == 'http':
        parts[0] = 'ws'
    elif parsed_url.scheme == 'https':
        parts[0] = 'wss'
    return urlunparse(parts)


async def _wait(coro: Awaitable[T], timeout: float) -> T:
    """Await coro, cancelling it after timeout seconds."""
    # asyncio.wait() is used because asyncio.wait_for() can swallow a
    # cancellation of the caller on Python 3.10 and 3.11.
    task = asyncio.ensure_future(coro)
    try:
        done, _ = await asyncio.wait({task}, timeout=timeout)
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task})
        if not task.cancelled():
            task.exception()  # retrieved even if it is not returned
    if not done:
        raise asyncio.TimeoutError()
    return task.result()


async def _ws_connect(
    session: ClientSession, url: str, deadline: float, **kwargs: Any,
) -> ClientWebSocketResponse:
    task = asyncio.ensure_future(cast(
        'Coroutine[Any, Any, ClientWebSocketResponse]',
        session.ws_connect(url, **kwargs),
    ))
    try:
        return await _wait(task, deadline)
    except BaseException:
        # The handshake may have finished after the deadline or just as the
        # caller was cancelled.
        if task.done() and not task.cancelled() and task.exception() is None:
            await task.result().close()
        raise


class _WsConnect(Coroutine[Any, Any, ClientWebSocketResponse]):
    """Like the object ws_connect() returns: await it or use async with."""

    def __init__(
        self, coro: Coroutine[Any, Any, ClientWebSocketResponse],
    ) -> None:
        self._coro = coro

    def send(self, arg: Any) -> Any:
        return self._coro.send(arg)

    def throw(self, *args: Any) -> Any:
        return self._coro.throw(*args)

    def close(self) -> None:
        return self._coro.close()

    def __await__(self) -> Generator[Any, Any, ClientWebSocketResponse]:
        return self._coro.__await__()

    async def __aenter__(self) -> ClientWebSocketResponse:
        self._ws = await self._coro
        return await self._ws.__aenter__()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return await self._ws.__aexit__(exc_type, exc, tb)


class WsResponse(RESTResponse):

    def __init__(
        self,
        status: int,
        data: bytes,
        response: AbstractAsyncContextManager[ClientWebSocketResponse] | None = None,
    ) -> None:
        self.status = status
        self.data = cast(Any, data)
        self.response = response
        # Command output is plain text. Without a content type the generated
        # client parses output that happens to be valid JSON.
        self._headers: dict[str, str] = {
            'content-type': 'text/plain; charset=utf-8',
        }
        self.reason = None

    @property
    def headers(self) -> dict[str, str]:
        return self._headers

    async def read(self) -> bytes:  # type: ignore[override, unused-ignore]
        return cast(bytes, self.data)

    def getheaders(self) -> dict[str, str]:
        return self.headers

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)


class WsApiClient(ApiClient):
    """Async exec transport.

    Preloaded responses incrementally decode UTF-8 stdout and stderr with
    replacement for invalid bytes and honor v5 binary channel close frames.
    Without preloading, the raw aiohttp WebSocket is returned; callers are
    responsible for channel framing and close messages. Explicitly empty
    Sec-WebSocket-Protocol headers are rejected. When preloading, a number
    _request_timeout is a deadline for the whole call, and a (connect, read)
    tuple bounds the handshake, up to the upgrade response, and each
    receive; with a heartbeat shorter than the read timeout, pongs also
    restart the receive. Without preloading, the number or the connect
    value only bounds the handshake; pass a timeout to receive().
    """

    def __init__(
        self,
        configuration: Configuration | None = None,
        header_name: str | None = None,
        header_value: str | None = None,
        cookie: str | None = None,
        pool_threads: int = 1,
        heartbeat: float | None = None,
    ) -> None:
        super().__init__(configuration, header_name, header_value, cookie)
        self.heartbeat = heartbeat

    @classmethod
    def parse_error_data(cls, error_data: str | bytes) -> int:
        """
        Parse data received on ERROR_CHANNEL and return the command exit code.
        """
        error_data_json = json.loads(error_data)
        if error_data_json.get("status") == "Success":
            return 0
        return int(error_data_json["details"]["causes"][0]['message'])

    async def call_api(
        self,
        method: str,
        url: str,
        header_params: dict[str, str] | None = None,
        body: Any = None,
        post_params: list[tuple[str, Any]] | None = None,
        _request_timeout: RequestTimeout = None,
        _preload_content: bool = True,
    ) -> WsResponse:
        response = await self.request(
            method,
            url,
            headers=header_params,
            body=body,
            post_params=post_params,
            _request_timeout=_request_timeout,
            _preload_content=_preload_content,
        )
        if _preload_content:
            return cast(WsResponse, response)
        return WsResponse(
            200,
            b'',
            response=cast(
                'AbstractAsyncContextManager[ClientWebSocketResponse]',
                response,
            ),
        )

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: Literal[True] = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse: ...

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        *,
        _preload_content: Literal[False],
        _request_timeout: RequestTimeout = None,
    ) -> AbstractAsyncContextManager[ClientWebSocketResponse]: ...

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: bool = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse | AbstractAsyncContextManager[ClientWebSocketResponse]: ...

    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: bool = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse | AbstractAsyncContextManager[ClientWebSocketResponse]:
        if (_preload_content and _request_timeout
                and isinstance(_request_timeout, (int, float))):
            # A number is a deadline for the whole preloaded call.
            return await _wait(self.request(
                method, url, query_params=query_params, headers=headers,
                post_params=post_params, body=body), _request_timeout)

        # Expand command parameter list to indivitual command params
        if query_params:
            new_query_params: list[tuple[str, Any]] = []
            for key, value in query_params:
                if key == 'command' and isinstance(value, list):
                    for command in value:
                        new_query_params.append((key, command))
                else:
                    new_query_params.append((key, value))
            query_params = new_query_params

        headers = headers.copy() if headers is not None else {}
        protocol_header = next(
            (key for key in headers if key.lower() == 'sec-websocket-protocol'),
            None,
        )
        if protocol_header is None:
            protocols = [V5_CHANNEL_PROTOCOL, V4_CHANNEL_PROTOCOL]
            headers['sec-websocket-protocol'] = ','.join(protocols)
        else:
            protocols = [
                protocol.strip()
                for protocol in headers[protocol_header].split(',')
                if protocol.strip()
            ]
            if not protocols:
                raise ValueError('Sec-WebSocket-Protocol must not be empty')

        if query_params:
            url += '?' + urlencode(query_params)

        url = get_websocket_url(url)
        pool_manager = self.rest_client.pool_manager
        if pool_manager is None:
            pool_manager = self.rest_client._create_pool_manager()
            self.rest_client.pool_manager = pool_manager

        connect_timeout: float | None = None
        read_timeout: float | None = None
        if _request_timeout:
            if isinstance(_request_timeout, (int, float)):
                connect_timeout = _request_timeout  # raw calls only
            elif (isinstance(_request_timeout, tuple)
                    and len(_request_timeout) == 2):
                connect_timeout, read_timeout = _request_timeout
        kwargs: dict[str, Any] = dict(
            headers=headers, protocols=protocols, heartbeat=self.heartbeat,
        )
        if _preload_content and read_timeout is not None:
            # ClientWSTimeout() defaults ws_close to None (wait forever).
            kwargs['timeout'] = ClientWSTimeout(
                ws_receive=read_timeout,
                ws_close=DEFAULT_WS_CLIENT_TIMEOUT.ws_close,
            )
        if not connect_timeout:
            # ws_connect defaults to decoding text on aiohttp versions with
            # a generic ClientWebSocketResponse.
            connect = cast(
                'AbstractAsyncContextManager[ClientWebSocketResponse]',
                pool_manager.ws_connect(url, **kwargs),
            )
        else:
            connect = _WsConnect(_ws_connect(
                pool_manager, url, connect_timeout, **kwargs,
            ))

        if _preload_content:

            resp_all = ''
            decoders = {
                channel: codecs.getincrementaldecoder('utf-8')('replace')
                for channel in (STDOUT_CHANNEL, STDERR_CHANNEL)
            }
            async with connect as ws:
                async for msg in ws:
                    if msg.type == WSMsgType.ERROR:
                        raise cast(BaseException, ws.exception() or msg.data)
                    if msg.type not in (WSMsgType.BINARY, WSMsgType.TEXT):
                        continue
                    data = msg.data
                    if not data:
                        continue
                    channel = (
                        data[0]
                        if isinstance(data, bytes)
                        else ord(cast(str, data)[0])
                    )
                    if channel == CLOSE_CHANNEL:
                        if (
                            msg.type == WSMsgType.BINARY
                            and len(data) == 2
                            and ws.protocol == V5_CHANNEL_PROTOCOL
                        ):
                            decoder = decoders.pop(data[1], None)
                            if decoder is not None:
                                resp_all += decoder.decode(b'', final=True)
                        continue
                    if channel not in decoders:
                        continue
                    data = data[1:]
                    if isinstance(data, str):
                        data = data.encode('utf-8')
                    resp_all += decoders[channel].decode(data)

            for decoder in decoders.values():
                resp_all += decoder.decode(b'', final=True)

            return WsResponse(200, resp_all.encode('utf-8'))

        else:

            return connect
