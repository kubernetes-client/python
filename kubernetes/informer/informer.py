# Copyright 2026 The Kubernetes Authors.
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

"""Informer implementation for the Kubernetes Python client.

Provides SharedInformer: a background watcher that keeps a local
ObjectCache in sync with the Kubernetes API server and notifies
registered event-handler callbacks.
"""

import logging
import math
import random
import threading
import time
from collections.abc import Callable
from typing import Any

from urllib3.exceptions import ProtocolError, ReadTimeoutError

from kubernetes.client.exceptions import ApiException
from kubernetes.watch import Watch

from .cache import ObjectCache, _meta_namespace_key

logger = logging.getLogger(__name__)


# Event types emitted to registered handlers
ADDED = "ADDED"
MODIFIED = "MODIFIED"
DELETED = "DELETED"
BOOKMARK = "BOOKMARK"
ERROR = "ERROR"

# Delay before reconnecting a failed watch: 0.8s doubling up to 30s, plus up
# to 100% jitter, so a persistent failure costs at most one request every
# 30-60s.
_WATCH_BACKOFF_INITIAL = 0.8
_WATCH_BACKOFF_MAX = 30.0
# The backoff starts over when it has not backed off for more than this many
# seconds, so a failure after a long healthy period starts again from 0.8s.
_WATCH_BACKOFF_RESET = 120.0
# Errors raised while reading a watch stream (connection reset or closed,
# incomplete read, read timeout) that mean the stream closed rather than
# failed, so the watch is resumed without waiting.
_WATCH_CLOSED_ERRORS = (ProtocolError, ReadTimeoutError)
# A stream that closes within this many seconds of the watch request without
# delivering an event is a failure ("very short watch"), so a server that
# ends every stream at once does not cause a reconnect loop.
_VERY_SHORT_WATCH = 1.0


def _list_items_and_resource_version(resp: Any) -> tuple[list[Any], str | None]:
    """Return the items and resourceVersion of a list response.

    Supports both generated model objects and the plain dicts returned by
    CustomObjectsApi list functions.
    """
    if isinstance(resp, dict):
        meta = resp.get("metadata") or {}
        return resp.get("items") or [], meta.get("resourceVersion")
    items = getattr(resp, "items", []) or []
    meta = getattr(resp, "metadata", None)
    return items, getattr(meta, "resource_version", None)


class SharedInformer:
    """Watch a Kubernetes resource and maintain a local cache.

    The informer starts a daemon thread that continuously watches the
    given resource via ``list_func``.  On each event the local
    :class:`ObjectCache` is updated and registered
    event-handler callbacks are invoked.

    Parameters
    ----------
    list_func:
        Bound API method used for the initial list **and** as the watch
        source.  It must accept the same keyword arguments as a generated
        list function, including watch-only ones such as watch and
        allow_watch_bookmarks (e.g. CoreV1Api().list_namespaced_pod).
    namespace:
        Kubernetes namespace to watch.  Pass None for cluster-scoped
        or all-namespace list functions.
    resync_period:
        How often (seconds) to perform a full re-list from the API server,
        counted from the end of the previous list, or from the restart when
        :meth:`start` resumes after :meth:`stop` without a re-list.  On a
        healthy watch the resync runs when the watch ends on its server-side
        timeout, which has whole-second granularity, so it can run up to a
        second late and a fractional period is effectively rounded up.  After
        a watch failure it runs once the reconnect backoff wait ends.
        Defaults to 0 which disables periodic resyncs.
    label_selector:
        Optional label selector string forwarded to the API server.
    field_selector:
        Optional field selector string forwarded to the API server.
    key_func:
        Optional callable (obj) -> str used to key objects in the
        cache.  Defaults to namespace/name.
    """

    def __init__(
        self,
        list_func: Callable[..., Any],
        namespace: str | None = None,
        resync_period: float = 0,
        label_selector: str | None = None,
        field_selector: str | None = None,
        key_func: Callable[[Any], str] | None = None,
    ) -> None:
        self._list_func = list_func
        self._namespace = namespace
        self._resync_period = resync_period
        self._label_selector = label_selector
        self._field_selector = field_selector

        self._cache = ObjectCache(key_func=key_func)
        self._handlers: dict[str, list[Callable[[Any], Any]]] = {
            ADDED: [],
            MODIFIED: [],
            DELETED: [],
            BOOKMARK: [],
            ERROR: [],
        }
        self._handler_lock = threading.Lock()

        self._watch: Watch | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        # RV of the last list or processed watch event (an event dropped on
        # stop is not processed); None forces a full re-list.
        self._resource_version: str | int | None = None
        # Guards _synced; notified after each list and by stop() after it
        # sets _stop_event.
        self._sync_cond = threading.Condition()
        self._synced = False

    # ---------------------------------------------------------------- #
    # Public API                                                        #
    # ---------------------------------------------------------------- #

    @property
    def cache(self) -> ObjectCache:
        """The :class:`ObjectCache` maintained by this informer."""
        return self._cache

    def has_synced(self) -> bool:
        """Return True once the initial list has been applied.

        The informer is synced when the objects of a full list are in
        :attr:`cache` and the ADDED, MODIFIED and DELETED handlers for that
        list have returned.  It stays synced afterwards, including during
        re-lists, watch failures and after :meth:`stop` and :meth:`start`,
        since the cache is kept across a restart.
        """
        return self._synced

    def wait_for_sync(self, timeout: float | None = None) -> bool:
        """Block until the informer has synced (see :meth:`has_synced`).

        Returns True once synced.  Returns False when *timeout* seconds pass
        first, or when the informer is stopped (and not restarted) while
        waiting.  On a stopped informer it returns the current
        :meth:`has_synced` without waiting.  When called before
        :meth:`start`, it waits for the informer to be started and synced.

        Do not call it from an event handler: handlers run on the informer
        thread, which cannot finish the list while it waits.

        Parameters
        ----------
        timeout:
            Maximum number of seconds to wait.  None (the default) waits until
            the informer syncs or is stopped.
        """
        with self._sync_cond:
            self._sync_cond.wait_for(
                lambda: self._synced or self._stop_event.is_set(), timeout)
            return self._synced

    def add_event_handler(
        self, event_type: str, handler: Callable[[Any], Any]
    ) -> None:
        """Register a callback for a specific event type.

        Parameters
        ----------
        event_type:
            One of :data:`ADDED`, :data:`MODIFIED`, :data:`DELETED`,
            :data:`BOOKMARK` or :data:`ERROR`.
        handler:
            Callable invoked with the event object (or the raw exception for
            ERROR events).  BOOKMARK handlers receive the raw bookmark dict,
            whose ``metadata.resourceVersion`` is the new resource version.
        """
        if event_type not in self._handlers:
            raise ValueError(
                "Unknown event_type {!r}. Use one of: {}".format(
                    event_type, ", ".join(sorted(self._handlers)),
                )
            )
        with self._handler_lock:
            self._handlers[event_type].append(handler)

    def remove_event_handler(
        self, event_type: str, handler: Callable[[Any], Any]
    ) -> None:
        """Deregister a previously registered *handler*.

        No-op if *handler* is not registered.
        """
        with self._handler_lock:
            try:
                self._handlers[event_type].remove(handler)
            except (KeyError, ValueError):
                pass

    def start(self) -> None:
        """Start the background watch loop in a daemon thread.

        Calling :meth:`start` more than once without an intervening
        :meth:`stop` is a no-op.
        """
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="SharedInformer",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Ask the background watch loop to stop and join the thread.

        When called from an event handler, it returns without waiting for
        the thread to exit, and start() has no effect until the thread
        exits; call stop() from another thread to wait for it.
        """
        # Set the event before reading _watch: _run_loop publishes _watch
        # before re-checking the event.  Read _watch once because the loop
        # may reset it to None concurrently.
        self._stop_event.set()
        with self._sync_cond:
            self._sync_cond.notify_all()
        watch = self._watch
        if watch is not None:
            watch.stop()
        if self._thread is threading.current_thread():
            # Keep _thread so that start() does not run a second loop
            # while this one is still exiting.
            return
        if self._thread is not None:
            self._thread.join()
        self._thread = None

    # ---------------------------------------------------------------- #
    # Internal helpers                                                  #
    # ---------------------------------------------------------------- #

    def _build_kwargs(self) -> dict[str, Any]:
        kw = {}
        if self._namespace is not None:
            kw["namespace"] = self._namespace
        if self._label_selector is not None:
            kw["label_selector"] = self._label_selector
        if self._field_selector is not None:
            kw["field_selector"] = self._field_selector
        return kw

    def _fire(self, event_type: str, obj: Any) -> None:
        """Execute all registered callbacks for *event_type*, passing *obj*.

        Callbacks are invoked sequentially on the informer's background thread.
        Any exception raised by an individual handler is logged and swallowed so
        that remaining handlers still run.
        """
        with self._handler_lock:
            handlers = list(self._handlers.get(event_type, []))
        for fn in handlers:
            try:
                fn(obj)
            except Exception:
                logger.exception(
                    "Exception in informer handler for %s", event_type
                )

    def _initial_list(self) -> None:
        """List all objects and populate the cache, firing ADDED/MODIFIED/DELETED events.

        On the first call (empty cache) every returned item fires ADDED.
        On subsequent calls (resync or after a 410 Gone) the new list is
        diffed against the existing cache:
        * Items absent from the new list fire DELETED.
        * Items present in both fire MODIFIED.
        * Items only in the new list fire ADDED.
        """
        kw = self._build_kwargs()
        resp = self._list_func(**kw)
        items, rv = _list_items_and_resource_version(resp)

        # Build key → item map for incoming items.
        new_items_map: dict[str, Any] = {}
        for item in items:
            key = self._cache._key_func(item)
            new_items_map[key] = item

        # Snapshot the old keys before replacing the cache.
        old_keys: set[str] = set(self._cache.list_keys())

        # Fire DELETED for items no longer present in the new list.
        for key in old_keys:
            if key not in new_items_map:
                old_obj = self._cache.get_by_key(key)
                if old_obj is not None:
                    self._fire(DELETED, old_obj)

        # Atomically replace the cache.
        self._cache._replace_all(items)

        # Fire ADDED for genuinely new items, MODIFIED for existing ones.
        for key, item in new_items_map.items():
            if key in old_keys:
                self._fire(MODIFIED, item)
            else:
                self._fire(ADDED, item)

        self._resource_version = rv or "0"
        with self._sync_cond:
            self._synced = True
            self._sync_cond.notify_all()

    def _run_loop(self) -> None:
        """Background loop: list then watch, reconnect on errors.

        After a watch error, including 410 Gone, the loop waits with an
        exponential backoff before it watches or lists again: the delay
        starts at 0.8s and doubles up to 30s, each wait adds up to 100%
        jitter (so at most 60s), and the delay starts over after 2 minutes
        without a backoff.  A stream that ends or drops (for example a
        connection reset) is watched again right away unless it closed
        within a second of the request without an event.
        Without ``resync_period``, ``Watch.stream`` reconnects a stream that
        ended normally by itself, so the loop only sees streams that drop.

        A full re-list is only performed when ``self._resource_version`` is
        ``None`` (first start or after a 410 Gone response).  On all other
        reconnects the last processed ``resourceVersion`` is reused so that no
        events are missed and the API server does not need to send a full
        object snapshot.

        A periodic resync is due ``resync_period`` seconds after the last
        list, or after the loop starts if it resumes without a list.  Watch
        reconnects do not restart this deadline; a resync that falls due
        during a backoff wait runs when the wait ends.
        """
        backoff_duration = _WATCH_BACKOFF_INITIAL
        last_backoff_at = time.monotonic()
        resync_period = float(self._resync_period)
        next_resync = time.monotonic() + resync_period
        while not self._stop_event.is_set():
            # Full re-list only when we have no resource version to resume from.
            if self._resource_version is None:
                try:
                    self._initial_list()
                except Exception as exc:
                    logger.exception("Error during initial list; retrying")
                    self._fire(ERROR, exc)
                    self._stop_event.wait(timeout=5)
                    continue
                next_resync = time.monotonic() + resync_period

            # Watch loop
            self._watch = Watch()
            # stop() may have run during the list above, when there was no
            # Watch to stop.  Check again after publishing self._watch so
            # that such a stop() does not open a watch; a stop() that sees
            # the new Watch relies on Watch.stop().
            if self._stop_event.is_set():
                self._watch = None
                break
            kw = self._build_kwargs()
            kw["resource_version"] = self._resource_version
            # Ask for BOOKMARK events so that the resource version keeps
            # advancing while no matching object changes.  Otherwise, once
            # other changes push that version out of the server's watch
            # history, a reconnect gets 410 Gone and forces a full re-list.
            kw["allow_watch_bookmarks"] = True
            # When a resync period is configured, set a server-side watch
            # timeout so that the stream ends when the next resync is due even
            # if no events arrive.  Otherwise the stream never returns to this
            # loop, because Watch.stream reconnects a closed stream by itself.
            # Round up so that the stream does not end before the resync is
            # due.
            if self._resync_period > 0:
                kw["timeout_seconds"] = max(
                    1, math.ceil(next_resync - time.monotonic()))
            stream_closed = False
            got_event = False
            watch_start = time.monotonic()
            watch_end = watch_start
            try:
                for event in self._watch.stream(self._list_func, **kw):
                    if self._stop_event.is_set():
                        break
                    got_event = True
                    evt_type = event.get("type")
                    obj = event.get("object")
                    # Sync the most recent resource version from the Watch
                    # instance (updated by unmarshal_event before yielding).
                    # Do this after the stop check above, so an event dropped
                    # on stop() does not advance it, and before firing
                    # handlers so consumers that wake on an event immediately
                    # see the advanced resource version.
                    if self._watch is not None and self._watch.resource_version:
                        self._resource_version = self._watch.resource_version
                    if evt_type == ADDED:
                        self._cache._put(obj)
                        self._fire(ADDED, obj)
                    elif evt_type == MODIFIED:
                        self._cache._put(obj)
                        self._fire(MODIFIED, obj)
                    elif evt_type == DELETED:
                        self._cache._remove(obj)
                        self._fire(DELETED, obj)
                    elif evt_type == BOOKMARK:
                        # BOOKMARK events carry an updated resource version but
                        # no object state change; the Watch instance already
                        # records the new resource_version internally.
                        self._fire(BOOKMARK, event.get("raw_object", obj))
                    elif evt_type == ERROR:
                        self._fire(ERROR, obj)
                stream_closed, watch_end = True, time.monotonic()
            except ApiException as exc:
                if exc.status == 410:
                    # The stored resource version is too old; force a full re-list.
                    logger.warning(
                        "Watch expired (410 Gone); will re-list from scratch"
                    )
                    self._resource_version = None
                else:
                    logger.warning(
                        "Watch stream ended with ApiException (status=%s); reconnecting",
                        exc.status,
                    )
                self._fire(ERROR, exc)
            except Exception as exc:
                if self._stop_event.is_set():
                    # An error after stop was requested is not a failure:
                    # stop() shuts the connection down, so the read fails.
                    break
                stream_closed = isinstance(exc, _WATCH_CLOSED_ERRORS)
                watch_end = time.monotonic()
                logger.exception("Unexpected error in watch loop; reconnecting")
                self._fire(ERROR, exc)
            finally:
                # The resource version is synced per processed event above.
                self._watch = None

            # Back off after any failure (410 included) and after a very short
            # watch, but not after a stream that closed.
            if not self._stop_event.is_set() and (not stream_closed or (
                    not got_event
                    and watch_end - watch_start < _VERY_SHORT_WATCH)):
                now = time.monotonic()
                if now - last_backoff_at > _WATCH_BACKOFF_RESET:
                    backoff_duration = _WATCH_BACKOFF_INITIAL
                last_backoff_at = now
                delay = backoff_duration + random.random() * backoff_duration
                backoff_duration = min(
                    backoff_duration * 2, _WATCH_BACKOFF_MAX)
                self._stop_event.wait(delay)

            # Periodic resync: after the watch stream exits (whether due to the
            # server-side timeout_seconds, a stop request, or an error) check if
            # a resync is due.  This path is what actually fires the resync when
            # the cluster is quiet and no events arrive for resync_period seconds.
            # When the loop backed off above, the check runs once the wait
            # ends, so the list request is throttled by the same backoff.  The
            # wait counts towards the deadline and every list sets a new one,
            # so periodic resync lists are still at least resync_period apart.
            if (
                not self._stop_event.is_set()
                and self._resource_version is not None  # 410 already schedules a re-list
                and self._resync_period > 0
                and time.monotonic() >= next_resync
            ):
                logger.debug("Informer resync triggered")
                try:
                    self._initial_list()
                except Exception as exc:
                    logger.exception("Error during resync list; continuing")
                    self._fire(ERROR, exc)
                next_resync = time.monotonic() + resync_period
