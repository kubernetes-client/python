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

"""Informer implementation for the asynchronous Kubernetes Python client.

Provides SharedInformer: a background watcher that keeps a local
ObjectCache in sync with the Kubernetes API server and notifies
registered event-handler callbacks. It is the asyncio counterpart of
:class:`kubernetes.informer.SharedInformer` and takes the same arguments;
the watch runs as an asyncio task instead of a thread, and handlers may be
plain functions or coroutine functions.
"""

import asyncio
import inspect
import logging
import math
import random
import time
from collections.abc import Callable
from typing import Any

from aiohttp import (
    ClientConnectionResetError,
    ClientPayloadError,
    ServerDisconnectedError,
)

from kubernetes.aio.client.exceptions import ApiException
from kubernetes.aio.watch import Watch

from .cache import ObjectCache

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
# read timeout) that mean the stream closed rather than failed, so the watch
# is resumed without waiting.  This matches the sync informer, which treats
# only a dropped connection and a read timeout as a closed stream: other
# aiohttp errors, such as a failure to connect or a TLS error, are failures
# and are retried with a backoff.
_WATCH_CLOSED_ERRORS = (
    ClientPayloadError,
    ServerDisconnectedError,
    ClientConnectionResetError,
    asyncio.TimeoutError,
)
# A stream that closes within this many seconds of the watch request without
# delivering an event is a failure ("very short watch"), so a server that
# ends every stream at once does not cause a reconnect loop.  This only
# applies to streams the informer sees close: without a resync_period,
# Watch.stream reconnects a stream that ended normally by itself.
_VERY_SHORT_WATCH = 1.0


def _list_items_and_resource_version(
    resp: Any,
) -> tuple[list[Any], str | None]:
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

    The informer starts an asyncio task that continuously watches the given
    resource via ``list_func``.  On each event the local
    :class:`ObjectCache` is updated and registered event-handler callbacks
    are invoked.

    Parameters
    ----------
    list_func:
        Bound API method used for the initial list **and** as the watch
        source.  It must accept the same keyword arguments as a generated
        async list function, including watch-only ones such as watch and
        allow_watch_bookmarks (e.g. ``CoreV1Api().list_namespaced_pod``).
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

    Notes
    -----
    :meth:`start` is a plain method that must be called from the event loop
    the informer should run on; :meth:`stop` and :meth:`wait_for_sync` are
    coroutines and must be awaited. Event handlers run on the informer task,
    so a handler may be a plain function or a coroutine function, and the
    informer awaits it before it processes the next event.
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

        self._watch: Watch | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        # RV of the last list or processed watch event (an event dropped on
        # stop is not processed); None forces a full re-list.
        self._resource_version: str | int | None = None
        # Set after each list and by stop(); wait_for_sync waits on it.
        self._sync_event = asyncio.Event()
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

    async def wait_for_sync(self, timeout: float | None = None) -> bool:
        """Wait until the informer has synced (see :meth:`has_synced`).

        Returns True once synced.  Returns False when *timeout* seconds pass
        first, or when the informer is stopped (and not restarted) while
        waiting.  On a stopped informer it returns the current
        :meth:`has_synced` without waiting.  When called before
        :meth:`start`, it waits for the informer to be started and synced.

        Do not await it from an event handler: handlers run on the informer
        task, which cannot finish the list while it waits.

        Parameters
        ----------
        timeout:
            Maximum number of seconds to wait.  None (the default) waits until
            the informer syncs or is stopped.
        """
        if not self._synced:
            try:
                await asyncio.wait_for(self._sync_event.wait(), timeout)
            except asyncio.TimeoutError:
                pass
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
            A coroutine function is awaited before the next event is
            processed.
        """
        if event_type not in self._handlers:
            raise ValueError(
                "Unknown event_type {!r}. Use one of: {}".format(
                    event_type, ", ".join(sorted(self._handlers)),
                )
            )
        self._handlers[event_type].append(handler)

    def remove_event_handler(
        self, event_type: str, handler: Callable[[Any], Any]
    ) -> None:
        """Deregister a previously registered *handler*.

        No-op if *handler* is not registered.
        """
        try:
            self._handlers[event_type].remove(handler)
        except (KeyError, ValueError):
            pass

    def start(self) -> None:
        """Start the background watch loop as an asyncio task.

        Must be called from a running event loop, which the informer then
        uses for the rest of its life.  Calling :meth:`start` more than once
        without an intervening :meth:`stop` is a no-op.
        """
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        if not self._synced:
            self._sync_event.clear()
        self._task = asyncio.get_running_loop().create_task(
            self._run_loop(), name="SharedInformer"
        )

    async def stop(self) -> None:
        """Ask the background watch loop to stop and wait for it to exit.

        The task is cancelled, so a handler that is running when :meth:`stop`
        is awaited is interrupted.  When called from an event handler, it
        returns without waiting for the task to exit, and :meth:`start` has
        no effect until the task exits; await :meth:`stop` from another task
        to wait for it.
        """
        self._stop_event.set()
        self._sync_event.set()
        task = self._task
        if task is None or task.done():
            self._task = None
            return
        watch = self._watch
        if watch is not None:
            watch.stop()
        if task is asyncio.current_task():
            # Keep _task so that start() does not run a second loop while
            # this one is still exiting.
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        self._task = None

    # ---------------------------------------------------------------- #
    # Internal helpers                                                  #
    # ---------------------------------------------------------------- #

    def _build_kwargs(self) -> dict[str, Any]:
        kw: dict[str, Any] = {}
        if self._namespace is not None:
            kw["namespace"] = self._namespace
        if self._label_selector is not None:
            kw["label_selector"] = self._label_selector
        if self._field_selector is not None:
            kw["field_selector"] = self._field_selector
        return kw

    async def _fire(self, event_type: str, obj: Any) -> None:
        """Run the callbacks for *event_type*, passing *obj*.

        Callbacks are invoked in registration order on the informer task, and
        an awaitable returned by a handler is awaited.  Any exception raised
        by an individual handler is logged and swallowed so that remaining
        handlers still run.
        """
        for fn in list(self._handlers.get(event_type, [])):
            try:
                result = fn(obj)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                logger.exception(
                    "Exception in informer handler for %s", event_type
                )

    async def _wait(self, delay: float) -> None:
        """Sleep for *delay* seconds, or until the informer is stopped."""
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass

    async def _initial_list(self) -> None:
        """List all objects, fill the cache, fire ADDED/MODIFIED/DELETED.

        On the first call (empty cache) every returned item fires ADDED.
        On subsequent calls (resync or after a 410 Gone) the new list is
        diffed against the existing cache:
        * Items absent from the new list fire DELETED.
        * Items present in both fire MODIFIED.
        * Items only in the new list fire ADDED.
        """
        kw = self._build_kwargs()
        resp = await self._list_func(**kw)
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
                    await self._fire(DELETED, old_obj)

        # Atomically replace the cache.
        self._cache._replace_all(items)

        # Fire ADDED for genuinely new items, MODIFIED for existing ones.
        for key, item in new_items_map.items():
            if key in old_keys:
                await self._fire(MODIFIED, item)
            else:
                await self._fire(ADDED, item)

        self._resource_version = rv or "0"
        self._synced = True
        self._sync_event.set()

    async def _run_loop(self) -> None:
        """Background loop: list then watch, reconnect on errors.

        After a watch error, including 410 Gone, the loop waits with an
        exponential backoff before it watches or lists again: the delay
        starts at 0.8s and doubles up to 30s, each wait adds up to 100%
        jitter (so at most 60s), and the delay starts over after 2 minutes
        without a backoff.  A stream that ends or drops (for example a
        connection reset) is watched again right away unless it closed
        within a second of the request without an event.
        Without ``resync_period``, ``Watch.stream`` reconnects a stream that
        ended normally by itself, so the loop only sees streams that drop,
        and a server that ends every stream at once is watched again without
        a backoff.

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
            # Full re-list only when there is no resource version to resume
            # from.
            if self._resource_version is None:
                try:
                    await self._initial_list()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.exception("Error during initial list; retrying")
                    await self._fire(ERROR, exc)
                    await self._wait(5)
                    continue
                next_resync = time.monotonic() + resync_period

            # Watch loop
            watch = Watch()
            self._watch = watch
            # stop() may have run during the list above, when there was no
            # Watch to stop.  Check again after publishing self._watch so
            # that such a stop() does not open a watch.
            if self._stop_event.is_set():
                self._watch = None
                await watch.close()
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
            # if no events arrive.  Round up so that the stream does not end
            # before the resync is due.
            if self._resync_period > 0:
                kw["timeout_seconds"] = max(
                    1, math.ceil(next_resync - time.monotonic()))
            stream_closed = False
            got_event = False
            watch_start = time.monotonic()
            watch_end = watch_start
            try:
                async for event in watch.stream(self._list_func, **kw):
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
                    if watch.resource_version:
                        self._resource_version = watch.resource_version
                    if evt_type == ADDED:
                        self._cache._put(obj)
                        await self._fire(ADDED, obj)
                    elif evt_type == MODIFIED:
                        self._cache._put(obj)
                        await self._fire(MODIFIED, obj)
                    elif evt_type == DELETED:
                        self._cache._remove(obj)
                        await self._fire(DELETED, obj)
                    elif evt_type == BOOKMARK:
                        # BOOKMARK events carry an updated resource version
                        # but no object state change; the Watch instance
                        # already records the new resource_version.
                        await self._fire(
                            BOOKMARK, event.get("raw_object", obj))
                    elif evt_type == ERROR:
                        await self._fire(ERROR, obj)
                    if self._stop_event.is_set():
                        # A handler awaited stop(): do not block on the next
                        # read, which may never return when there is no
                        # resync period.
                        break
                stream_closed, watch_end = True, time.monotonic()
            except ApiException as exc:
                if exc.status == 410:
                    # The stored resource version is too old; force a full
                    # re-list.
                    logger.warning(
                        "Watch expired (410 Gone); will re-list from scratch"
                    )
                    self._resource_version = None
                else:
                    logger.warning(
                        "Watch stream ended with ApiException (status=%s); "
                        "reconnecting",
                        exc.status,
                    )
                await self._fire(ERROR, exc)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self._stop_event.is_set():
                    # An error after stop was requested is not a failure:
                    # stop() shuts the connection down, so the read fails.
                    break
                stream_closed = isinstance(exc, _WATCH_CLOSED_ERRORS)
                watch_end = time.monotonic()
                logger.exception(
                    "Unexpected error in watch loop; reconnecting")
                await self._fire(ERROR, exc)
            finally:
                # The resource version is synced per processed event above.
                self._watch = None
                try:
                    await watch.close()
                except Exception:
                    logger.debug("Error closing informer watch", exc_info=True)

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
                await self._wait(delay)

            # Periodic resync: after the watch stream exits (whether due to
            # the server-side timeout_seconds, a stop request, or an error)
            # check if a resync is due.  This path is what actually fires the
            # resync when the cluster is quiet and no events arrive for
            # resync_period seconds.  When the loop backed off above, the
            # check runs once the wait ends, so the list request is throttled
            # by the same backoff.
            # The wait counts towards the deadline and every list sets a new
            # one, so periodic resync lists are still at least resync_period
            # apart.
            if (
                not self._stop_event.is_set()
                # After a 410 Gone the loop re-lists anyway.
                and self._resource_version is not None
                and self._resync_period > 0
                and time.monotonic() >= next_resync
            ):
                logger.debug("Informer resync triggered")
                try:
                    await self._initial_list()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.exception("Error during resync list; continuing")
                    await self._fire(ERROR, exc)
                next_resync = time.monotonic() + resync_period
