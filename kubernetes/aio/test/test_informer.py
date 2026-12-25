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

"""Unit tests for kubernetes.aio.informer."""

import asyncio
import time
import types
import unittest
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import (
    ClientConnectionResetError,
    ClientConnectorError,
    ClientPayloadError,
    ServerDisconnectedError,
)

from kubernetes.aio.client.exceptions import ApiException
from kubernetes.aio.client.models import V1Namespace, V1ObjectMeta, V1Pod
from kubernetes.aio.informer.cache import ObjectCache, _meta_namespace_key
from kubernetes.aio.informer.informer import (
    ADDED,
    BOOKMARK,
    DELETED,
    ERROR,
    MODIFIED,
    SharedInformer,
)


def _make_pod(namespace, name):
    """Return a simple dict-based pod object."""
    return {"metadata": {"namespace": namespace, "name": name}}


class _Script:
    """One watch stream: the events to yield, then an error or a clean end."""

    def __init__(self, events=(), exc=None, on_end=None):
        self.events = list(events)
        self.exc = exc
        self.on_end = on_end


class _FakeStream:
    def __init__(self, watch, script):
        self._watch = watch
        self._script = script
        self._index = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._index < len(self._script.events):
            event = self._script.events[self._index]
            self._index += 1
            obj = event.get("object")
            if isinstance(obj, dict):
                rv = (obj.get("metadata") or {}).get("resourceVersion")
                if rv is not None:
                    self._watch.resource_version = rv
            return event
        if self._script.on_end is not None:
            self._script.on_end()
        if self._script.exc is not None:
            raise self._script.exc
        raise StopAsyncIteration


class _FakeWatch:
    """Stand-in for kubernetes.aio.watch.Watch driven by a list of scripts."""

    def __init__(self, scripts):
        self._scripts = list(scripts)
        self.resource_version = None
        self.closed = False
        self.stopped = False
        self.calls = []

    def stream(self, func, **kwargs):
        self.calls.append(kwargs)
        script = self._scripts.pop(0) if len(self._scripts) > 1 \
            else self._scripts[0]
        return _FakeStream(self, script)

    def stop(self):
        self.stopped = True

    async def close(self):
        self.closed = True


def _list_response(items=(), resource_version="1"):
    resp = MagicMock()
    resp.items = list(items)
    resp.metadata = MagicMock(resource_version=resource_version)
    return resp


class TestMetaNamespaceKey(unittest.TestCase):
    def test_namespaced_dict(self):
        obj = {"metadata": {"namespace": "ns", "name": "pod"}}
        self.assertEqual(_meta_namespace_key(obj), "ns/pod")

    def test_cluster_scoped_dict(self):
        self.assertEqual(_meta_namespace_key({"metadata": {"name": "n1"}}),
                         "n1")

    def test_no_metadata(self):
        self.assertEqual(_meta_namespace_key({}), "")

    def test_namespaced_model(self):
        pod = V1Pod(metadata=V1ObjectMeta(namespace="ns", name="pod"))
        self.assertEqual(_meta_namespace_key(pod), "ns/pod")

    def test_cluster_scoped_model(self):
        ns = V1Namespace(metadata=V1ObjectMeta(name="kube-system"))
        self.assertEqual(_meta_namespace_key(ns), "kube-system")

    def test_model_without_metadata(self):
        self.assertEqual(_meta_namespace_key(V1Pod()), "")

    def test_object_with_dict_metadata(self):
        obj = types.SimpleNamespace(
            metadata={"namespace": "ns", "name": "pod"})
        self.assertEqual(_meta_namespace_key(obj), "ns/pod")


class TestObjectCache(unittest.TestCase):
    def test_put_and_list(self):
        cache = ObjectCache()
        pod = _make_pod("default", "p1")
        cache._put(pod)
        self.assertEqual(cache.list(), [pod])
        self.assertEqual(cache.list_keys(), ["default/p1"])

    def test_remove(self):
        cache = ObjectCache()
        pod = _make_pod("default", "p1")
        cache._put(pod)
        cache._remove(pod)
        self.assertEqual(cache.list(), [])

    def test_replace_all(self):
        cache = ObjectCache()
        cache._put(_make_pod("default", "old"))
        cache._replace_all([_make_pod("default", "new")])
        self.assertEqual(cache.list_keys(), ["default/new"])

    def test_get_and_get_by_key(self):
        cache = ObjectCache()
        pod = _make_pod("default", "p1")
        cache._put(pod)
        self.assertIs(cache.get(pod), pod)
        self.assertIs(cache.get_by_key("default/p1"), pod)
        self.assertIsNone(cache.get_by_key("default/missing"))

    def test_models_are_keyed_by_namespace_and_name(self):
        cache = ObjectCache()
        pod = V1Pod(metadata=V1ObjectMeta(namespace="default", name="p1"))
        cache._put(pod)
        self.assertEqual(cache.list_keys(), ["default/p1"])
        self.assertIs(cache.get(pod), pod)

    def test_custom_key_func(self):
        cache = ObjectCache(key_func=lambda obj: obj["id"])
        cache._put({"id": "x"})
        self.assertEqual(cache.list_keys(), ["x"])


class TestSharedInformerHandlers(IsolatedAsyncioTestCase):
    def setUp(self):
        self.list_func = AsyncMock(return_value=_list_response())
        self.informer = SharedInformer(list_func=self.list_func)

    async def test_add_handler_and_fire(self):
        received = []
        self.informer.add_event_handler(ADDED, received.append)
        pod = _make_pod("default", "p1")
        await self.informer._fire(ADDED, pod)
        self.assertEqual(received, [pod])

    async def test_remove_handler(self):
        received = []
        self.informer.add_event_handler(ADDED, received.append)
        self.informer.remove_event_handler(ADDED, received.append)
        await self.informer._fire(ADDED, _make_pod("default", "p1"))
        self.assertEqual(received, [])

    def test_remove_unknown_handler_noop(self):
        self.informer.remove_event_handler(MODIFIED, lambda x: x)

    def test_invalid_event_type_raises(self):
        with self.assertRaises(ValueError):
            self.informer.add_event_handler("UNKNOWN", lambda x: x)

    async def test_handler_exception_is_swallowed(self):
        def bad_handler(obj):
            raise RuntimeError("boom")

        received = []
        self.informer.add_event_handler(ADDED, bad_handler)
        self.informer.add_event_handler(ADDED, received.append)
        await self.informer._fire(ADDED, _make_pod("default", "p1"))
        self.assertEqual(len(received), 1)

    async def test_async_handler_is_awaited(self):
        received = []

        async def handler(obj):
            await asyncio.sleep(0)
            received.append(obj)

        self.informer.add_event_handler(ADDED, handler)
        pod = _make_pod("default", "p1")
        await self.informer._fire(ADDED, pod)
        self.assertEqual(received, [pod])

    async def test_async_handler_exception_is_swallowed(self):
        async def bad_handler(obj):
            raise RuntimeError("boom")

        received = []
        self.informer.add_event_handler(MODIFIED, bad_handler)
        self.informer.add_event_handler(MODIFIED, received.append)
        await self.informer._fire(MODIFIED, _make_pod("default", "p1"))
        self.assertEqual(len(received), 1)


class TestSharedInformerWatchLoop(IsolatedAsyncioTestCase):
    """Drive the watch loop with a fake Watch."""

    def _make_informer(self, watch, list_func=None, **kwargs):
        if list_func is None:
            list_func = AsyncMock(return_value=_list_response())
        informer = SharedInformer(list_func=list_func, **kwargs)
        # The loop must not sleep through a test.
        informer._wait = AsyncMock()
        patcher = patch(
            "kubernetes.aio.informer.informer.Watch", return_value=watch)
        patcher.start()
        self.addCleanup(patcher.stop)
        return informer, list_func

    async def _run_until_stopped(self, informer, timeout=2.0):
        informer.start()
        await asyncio.wait_for(informer._task, timeout)
        await informer.stop()

    async def test_initial_list_fires_added_for_each_item(self):
        items = [_make_pod("default", "p1"), _make_pod("default", "p2")]
        list_func = AsyncMock(return_value=_list_response(items, "7"))
        watch = _FakeWatch([_Script(on_end=lambda: None)])
        informer, _ = self._make_informer(watch, list_func=list_func)

        added = []
        informer.add_event_handler(ADDED, added.append)
        watch._scripts[0].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        self.assertEqual(added, items)
        self.assertEqual(sorted(informer.cache.list_keys()),
                         ["default/p1", "default/p2"])
        self.assertTrue(informer.has_synced())

    async def test_added_modified_deleted_events_update_cache(self):
        pod = _make_pod("default", "p1")
        other = _make_pod("default", "p2")
        events = [
            {"type": ADDED, "object": pod},
            {"type": ADDED, "object": other},
            {"type": MODIFIED, "object": pod},
            {"type": DELETED, "object": other},
        ]
        watch = _FakeWatch([_Script(events)])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        added, modified, deleted = [], [], []
        informer.add_event_handler(ADDED, added.append)
        informer.add_event_handler(MODIFIED, modified.append)
        informer.add_event_handler(DELETED, deleted.append)

        await self._run_until_stopped(informer)

        self.assertEqual(added, [pod, other])
        self.assertEqual(modified, [pod])
        self.assertEqual(deleted, [other])
        self.assertEqual(informer.cache.list_keys(), ["default/p1"])

    async def test_bookmark_fires_handler_with_raw_object(self):
        bookmark = {"metadata": {"resourceVersion": "9"}}
        events = [{"type": BOOKMARK, "object": bookmark,
                   "raw_object": bookmark}]
        watch = _FakeWatch([_Script(events)])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        received = []
        informer.add_event_handler(BOOKMARK, received.append)

        await self._run_until_stopped(informer)

        self.assertEqual(received, [bookmark])
        self.assertEqual(informer.cache.list(), [])
        self.assertEqual(informer._resource_version, "9")

    async def test_selectors_and_namespace_forwarded(self):
        watch = _FakeWatch([_Script()])
        informer, list_func = self._make_informer(
            watch,
            namespace="kube-system",
            label_selector="app=myapp",
            field_selector="status.phase=Running",
        )
        watch._scripts[0].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        list_func.assert_awaited_once_with(
            namespace="kube-system",
            label_selector="app=myapp",
            field_selector="status.phase=Running",
        )
        kwargs = watch.calls[0]
        self.assertEqual(kwargs["namespace"], "kube-system")
        self.assertEqual(kwargs["label_selector"], "app=myapp")
        self.assertEqual(kwargs["field_selector"], "status.phase=Running")

    async def test_watch_resumes_from_initial_list_resource_version(self):
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        kwargs = watch.calls[0]
        self.assertEqual(kwargs["resource_version"], "1")
        self.assertTrue(kwargs["allow_watch_bookmarks"])

    async def test_dict_list_response_is_supported(self):
        resp = {
            "metadata": {"resourceVersion": "5"},
            "items": [_make_pod("default", "p1")],
        }
        list_func = AsyncMock(return_value=resp)
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch, list_func=list_func)
        watch._scripts[0].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        self.assertEqual(informer.cache.list_keys(), ["default/p1"])
        self.assertEqual(watch.calls[0]["resource_version"], "5")

    async def test_relist_fires_deleted_modified_added(self):
        keep = _make_pod("default", "keep")
        gone = _make_pod("default", "gone")
        new = _make_pod("default", "new")
        list_func = AsyncMock(side_effect=[
            _list_response([keep, gone], "1"),
            _list_response([keep, new], "2"),
        ])
        informer = SharedInformer(list_func=list_func)

        events = []
        for event_type in (ADDED, MODIFIED, DELETED):
            informer.add_event_handler(
                event_type,
                lambda obj, t=event_type: events.append(
                    (t, obj["metadata"]["name"])),
            )

        await informer._initial_list()
        await informer._initial_list()

        self.assertEqual(events, [
            (ADDED, "keep"),
            (ADDED, "gone"),
            (DELETED, "gone"),
            (MODIFIED, "keep"),
            (ADDED, "new"),
        ])
        self.assertEqual(sorted(informer.cache.list_keys()),
                         ["default/keep", "default/new"])
        self.assertEqual(informer._resource_version, "2")

    async def test_410_gone_triggers_relist(self):
        list_func = AsyncMock(return_value=_list_response(
            [_make_pod("default", "p1")], "1"))
        watch = _FakeWatch([
            _Script(exc=ApiException(status=410)),
            _Script(),
        ])
        informer, _ = self._make_informer(watch, list_func=list_func)
        watch._scripts[1].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        self.assertEqual(list_func.await_count, 2)
        self.assertEqual(informer._resource_version, "1")

    async def test_non_410_api_exception_reconnects_without_relist(self):
        list_func = AsyncMock(return_value=_list_response([], "3"))
        watch = _FakeWatch([
            _Script(exc=ApiException(status=500)),
            _Script(),
        ])
        informer, _ = self._make_informer(watch, list_func=list_func)
        watch._scripts[1].on_end = informer._stop_event.set

        errors = []
        informer.add_event_handler(ERROR, errors.append)

        await self._run_until_stopped(informer)

        self.assertEqual(list_func.await_count, 1)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].status, 500)
        self.assertEqual(watch.calls[1]["resource_version"], "3")

    async def test_list_error_fires_error_handler_and_retries(self):
        list_func = AsyncMock(side_effect=[RuntimeError("api down"),
                                           _list_response([], "1")])
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch, list_func=list_func)
        watch._scripts[0].on_end = informer._stop_event.set

        errors = []
        informer.add_event_handler(ERROR, errors.append)

        await self._run_until_stopped(informer)

        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RuntimeError)
        informer._wait.assert_awaited_once_with(5)
        self.assertTrue(informer.has_synced())

    async def test_start_is_idempotent(self):
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        informer.start()
        task = informer._task
        informer.start()
        self.assertIs(informer._task, task)
        await asyncio.wait_for(task, 2.0)
        await informer.stop()

    async def test_stop_cancels_pending_watch(self):
        class _BlockingStream:
            def __aiter__(self):
                return self

            async def __anext__(self):
                await asyncio.sleep(3600)

        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch)
        watch.stream = lambda func, **kw: _BlockingStream()

        informer.start()
        await asyncio.sleep(0)
        await asyncio.wait_for(informer.stop(), 1.0)

        self.assertTrue(watch.closed)
        self.assertIsNone(informer._task)

    async def test_stop_from_handler_does_not_deadlock(self):
        events = [{"type": ADDED, "object": _make_pod("default", "p1")}]
        watch = _FakeWatch([_Script(events)])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        async def handler(obj):
            await informer.stop()

        informer.add_event_handler(ADDED, handler)
        informer.start()
        await asyncio.wait_for(informer._task, 2.0)

        self.assertEqual(informer.cache.list_keys(), ["default/p1"])

    async def test_stop_from_handler_does_not_read_the_next_event(self):
        """stop() from a handler must not wait for the next stream read."""
        first = {"type": ADDED, "object": _make_pod("default", "p1")}

        class _BlockingAfterFirst:
            def __init__(self):
                self._sent = False

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._sent:
                    self._sent = True
                    return first
                # The next read never returns, as with resync_period == 0.
                await asyncio.sleep(3600)

        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch)
        watch.stream = lambda func, **kw: _BlockingAfterFirst()

        async def handler(obj):
            await informer.stop()

        informer.add_event_handler(ADDED, handler)
        informer.start()
        await asyncio.wait_for(informer._task, 2.0)

        self.assertTrue(watch.stopped)
        self.assertEqual(informer.cache.list_keys(), ["default/p1"])

    async def test_wait_for_sync_times_out(self):
        list_func = AsyncMock(return_value=_list_response())
        informer = SharedInformer(list_func=list_func)
        self.assertFalse(await informer.wait_for_sync(timeout=0.01))
        self.assertFalse(informer.has_synced())

    async def test_wait_for_sync_returns_true_after_list(self):
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set

        informer.start()
        self.assertTrue(await informer.wait_for_sync(timeout=2.0))
        await informer.stop()

    async def test_wait_for_sync_returns_when_stopped(self):
        informer = SharedInformer(list_func=AsyncMock())
        waiter = asyncio.ensure_future(informer.wait_for_sync())
        await asyncio.sleep(0)
        await informer.stop()
        self.assertFalse(await asyncio.wait_for(waiter, 1.0))

    async def test_has_synced_stays_true_after_restart(self):
        watch = _FakeWatch([_Script(), _Script()])
        informer, _ = self._make_informer(watch)
        watch._scripts[0].on_end = informer._stop_event.set
        watch._scripts[1].on_end = informer._stop_event.set

        informer.start()
        await asyncio.wait_for(informer._task, 2.0)
        await informer.stop()
        self.assertTrue(informer.has_synced())

        informer.start()
        await asyncio.wait_for(informer._task, 2.0)
        await informer.stop()
        self.assertTrue(informer.has_synced())
        self.assertTrue(await informer.wait_for_sync(timeout=0))

    async def test_resync_sets_server_side_timeout(self):
        watch = _FakeWatch([_Script()])
        informer, _ = self._make_informer(watch, resync_period=30)
        watch._scripts[0].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        self.assertIn("timeout_seconds", watch.calls[0])
        self.assertGreaterEqual(watch.calls[0]["timeout_seconds"], 1)

    async def test_dropped_connection_resumes_without_relist_or_backoff(self):
        for exc in (ClientPayloadError("Response payload is not completed"),
                    ServerDisconnectedError(),
                    ClientConnectionResetError("Connection reset by peer"),
                    asyncio.TimeoutError()):
            with self.subTest(exc=type(exc).__name__):
                pod = {"metadata": {"namespace": "default", "name": "p1",
                                    "resourceVersion": "4"}}
                watch = _FakeWatch([
                    _Script([{"type": ADDED, "object": pod}], exc=exc),
                    _Script(),
                ])
                informer, list_func = self._make_informer(watch)
                watch._scripts[1].on_end = informer._stop_event.set
                errors = []
                informer.add_event_handler(ERROR, errors.append)

                await self._run_until_stopped(informer)

                self.assertEqual(list_func.await_count, 1)
                self.assertEqual(watch.calls[1]["resource_version"], "4")
                informer._wait.assert_not_awaited()
                self.assertEqual(errors, [exc])
                self.assertEqual(informer.cache.list_keys(), ["default/p1"])

    async def test_connect_error_backs_off(self):
        # A failure to connect is not a closed stream, so it backs off even
        # after the previous stream delivered events.
        pod = {"metadata": {"namespace": "default", "name": "p1",
                            "resourceVersion": "4"}}
        exc = ClientConnectorError(
            MagicMock(), OSError(111, "Connection refused"))
        watch = _FakeWatch([
            _Script([{"type": ADDED, "object": pod}], exc=exc),
            _Script(),
        ])
        informer, list_func = self._make_informer(watch)
        watch._scripts[1].on_end = informer._stop_event.set

        await self._run_until_stopped(informer)

        self.assertEqual(list_func.await_count, 1)
        informer._wait.assert_awaited_once()
        delay = informer._wait.await_args.args[0]
        self.assertGreaterEqual(delay, 0.8)
        self.assertLessEqual(delay, 1.6)
        self.assertEqual(watch.calls[1]["resource_version"], "4")

    async def test_resync_relists_and_diffs_the_cache(self):
        keep = _make_pod("default", "keep")
        gone = _make_pod("default", "gone")
        list_func = AsyncMock(side_effect=[
            _list_response([keep, gone], "1"),
            _list_response([keep], "2"),
        ])
        # The first stream outlives the resync period, so the resync is due
        # when it ends.
        watch = _FakeWatch([
            _Script(on_end=lambda: time.sleep(0.05)),
            _Script(),
        ])
        informer, _ = self._make_informer(
            watch, list_func=list_func, resync_period=0.01)
        watch._scripts[1].on_end = informer._stop_event.set
        events = []
        for event_type in (ADDED, MODIFIED, DELETED):
            informer.add_event_handler(
                event_type,
                lambda obj, t=event_type: events.append(
                    (t, obj["metadata"]["name"])),
            )

        await self._run_until_stopped(informer)

        self.assertEqual(list_func.await_count, 2)
        self.assertEqual(events, [
            (ADDED, "keep"),
            (ADDED, "gone"),
            (DELETED, "gone"),
            (MODIFIED, "keep"),
        ])
        self.assertEqual(informer.cache.list_keys(), ["default/keep"])
        self.assertEqual(watch.calls[1]["resource_version"], "2")

    async def test_resync_list_error_fires_error_and_keeps_watching(self):
        list_func = AsyncMock(side_effect=[
            _list_response([_make_pod("default", "p1")], "1"),
            RuntimeError("api down"),
        ])
        watch = _FakeWatch([
            _Script(on_end=lambda: time.sleep(0.05)),
            _Script(),
        ])
        informer, _ = self._make_informer(
            watch, list_func=list_func, resync_period=0.01)
        watch._scripts[1].on_end = informer._stop_event.set
        errors = []
        informer.add_event_handler(ERROR, errors.append)

        await self._run_until_stopped(informer)

        self.assertEqual(list_func.await_count, 2)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RuntimeError)
        self.assertEqual(informer.cache.list_keys(), ["default/p1"])
        self.assertEqual(watch.calls[1]["resource_version"], "1")
