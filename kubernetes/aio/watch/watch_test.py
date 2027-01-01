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

import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, call, create_autospec

import aiohttp
from aiohttp import web

import kubernetes.aio
from kubernetes.aio.client import ApiClient, Configuration, CoreV1Api
from kubernetes.aio.watch import Watch


async def _watch_operation(*args, **kwargs):
    pass


class WatchTest(IsolatedAsyncioTestCase):

    async def test_new_stream_does_not_resume_previous_resource_version(self):
        async with Watch() as watch:
            first = create_autospec(_watch_operation)
            watch.stream(first, resource_version="123")
            self.assertEqual(watch.resource_version, "123")

            response = Mock()
            response.content.readline = AsyncMock(return_value=b"")
            second = create_autospec(
                _watch_operation, side_effect=[response, asyncio.CancelledError()])
            with self.assertRaises(asyncio.CancelledError):
                await watch.stream(second).__anext__()
            second.assert_called_with(watch=True, _preload_content=False)

    async def test_watch_with_decode(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        side_effects = [
            {
                "type": "ADDED",
                "object": {
                    "metadata": {"name": "test{}".format(uid),
                                 "resourceVersion": str(uid)},
                    "spec": {}, "status": {}
                }
            }
            for uid in range(3)
        ]
        side_effects = [json.dumps(_).encode('utf8') for _ in side_effects]
        side_effects.extend([AssertionError('Should not have been called')])
        fake_resp.content.readline.side_effect = side_effects

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        count = 0
        async with watch:
            async for e in watch.stream(fake_api.get_namespaces, resource_version='123'):
                self.assertEqual("ADDED", e['type'])
                # make sure decoder worked and we got a model with the right name
                self.assertEqual("test%d" % count, e['object'].metadata.name)
                # make sure decoder worked and updated Watch.resource_version
                self.assertEqual(e['object'].metadata.resource_version, str(count))
                self.assertEqual(watch.resource_version, str(count))

                # Stop the watch. This must not return the next event which would
                # be an AssertionError exception.
                count += 1
                if count == len(side_effects) - 1:
                    watch.stop()

        fake_api.get_namespaces.assert_called_once_with(
            _preload_content=False, watch=True, resource_version='123')
        fake_resp.release.assert_called_once_with()

        # last resource_version has to be stored in the object
        self.assertEqual(watch.resource_version, '2')

    async def test_watch_for_follow(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        side_effects = ['log_line_1', 'log_line_2', '']
        side_effects = [_.encode('utf8') for _ in side_effects]
        side_effects.extend([AssertionError('Should not have been called')])
        fake_resp.content.readline.side_effect = side_effects

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ':param follow:\n:type follow: bool\n:rtype: str'

        watch = kubernetes.aio.watch.Watch()
        logs = []
        async with watch:
            async for e in watch.stream(fake_api.read_namespaced_pod_log):
                logs.append(e)

        self.assertListEqual(logs, ['log_line_1', 'log_line_2'])
        fake_api.read_namespaced_pod_log.assert_called_once_with(
            _preload_content=False, follow=True)
        fake_resp.release.assert_called_once_with()

    async def test_watch_for_follow_replaces_invalid_utf8(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        # 0xe9 is "é" in Latin-1 and not valid UTF-8 on its own.
        fake_resp.content.readline.side_effect = [
            b'caf\xe9\n', 'café\n'.encode('utf8'), b'',
            AssertionError('Should not have been called')]

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ':param follow:\n:type follow: bool\n:rtype: str'

        logs = []
        async with Watch() as watch:
            async for e in watch.stream(fake_api.read_namespaced_pod_log):
                logs.append(e)

        self.assertListEqual(logs, ['caf\ufffd\n', 'café\n'])

    async def test_watch_for_follow_does_not_retry_on_client_timeout(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        # The first line arrives, then the client-side read timeout expires.
        # Reconnecting would re-read the log from the beginning and repeat the
        # lines the caller already received.
        fake_resp.content.readline.side_effect = [
            'log_line_1\n'.encode('utf8'),
            asyncio.TimeoutError(),
            AssertionError('Should not have been called')]

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ':param follow:\n:type follow: bool\n:rtype: str'

        logs = []
        with self.assertRaises(asyncio.TimeoutError):
            async with Watch() as watch:
                async for e in watch.stream(fake_api.read_namespaced_pod_log):
                    logs.append(e)

        self.assertListEqual(logs, ['log_line_1\n'])
        fake_api.read_namespaced_pod_log.assert_called_once_with(
            _preload_content=False, follow=True)

    async def test_watch_for_follow_keeps_unterminated_last_line(self):
        for doc in (':param follow:\n:rtype: str', ':param follow:'):
            with self.subTest(doc=doc):
                fake_resp = Mock()
                fake_resp.content.readline = AsyncMock(
                    side_effect=[b'first line\n', b'last line', b''])
                read_log = create_autospec(_watch_operation, return_value=fake_resp)
                read_log.__doc__ = doc

                async with Watch() as watch:
                    logs = [line async for line in watch.stream(
                        read_log, timeout_seconds=10)]

                self.assertEqual(logs, ['first line\n', 'last line'])
                read_log.assert_called_once_with(
                    _preload_content=False, follow=True, timeout_seconds=10)

    async def test_watch_discards_truncated_event_and_resumes_from_bookmark(self):
        bookmark = {"type": "BOOKMARK", "object": {"metadata": {"resourceVersion": "7"}}}
        added = {"type": "ADDED", "object": {"metadata": {"resourceVersion": "8"}}}
        first_resp = Mock()
        first_resp.content.readline = AsyncMock(side_effect=[
            json.dumps(bookmark).encode('utf8') + b'\n',
            b'{"type":"ADDED","object":', b''])
        second_resp = Mock()
        second_resp.content.readline = AsyncMock(
            side_effect=[json.dumps(added).encode('utf8') + b'\n'])
        list_objects = create_autospec(
            _watch_operation, side_effect=[first_resp, second_resp])

        events = []
        async with Watch() as watch:
            async for event in watch.stream(list_objects, resource_version='2'):
                events.append(event)
                if isinstance(event, dict) and event['type'] == 'ADDED':
                    watch.stop()

        self.assertEqual(events, [
            dict(bookmark, raw_object=bookmark['object']),
            dict(added, raw_object=added['object']),
        ])
        self.assertEqual(first_resp.content.readline.await_count, 3)
        self.assertEqual(list_objects.call_args_list, [
            call(_preload_content=False, watch=True, resource_version='2'),
            call(_preload_content=False, watch=True, resource_version='7'),
        ])

    async def test_watch_discards_truncated_event_without_retry_when_bounded(self):
        added = {"type": "ADDED", "object": {"metadata": {"resourceVersion": "7"}}}
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock(side_effect=[
            json.dumps(added).encode('utf8') + b'\n',
            b'{"type":"ADDED","object":', b''])
        list_objects = create_autospec(_watch_operation, return_value=fake_resp)

        async with Watch() as watch:
            events = [event async for event in watch.stream(
                list_objects, timeout_seconds=10)]

        self.assertEqual(events, [dict(added, raw_object=added['object'])])
        self.assertEqual(fake_resp.content.readline.await_count, 3)
        list_objects.assert_called_once_with(
            _preload_content=False, watch=True, timeout_seconds=10)

    async def test_watch_replaces_invalid_utf8_in_event(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        event = b'{"type": "ADDED", "object": {"metadata": {"name": "caf\xe9"}}}\n'
        fake_resp.content.readline.side_effect = [event, b'']

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = []
        async with Watch() as watch:
            async for e in watch.stream(fake_api.get_namespaces, timeout_seconds=10):
                events.append(e)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['object'].metadata.name, 'caf\ufffd')

    async def test_watch_k8s_empty_response(self):
        """Stop the iterator when the response is empty.

        This typically happens when the user supplied timeout expires.

        """
        # Mock the readline return value to first return a valid response
        # followed by an empty response.
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        side_effects = [
            {"type": "ADDED", "object": {"metadata": {"name": "test0"}, "spec": {}, "status": {}}},
            {"type": "ADDED", "object": {"metadata": {"name": "test1"}, "spec": {}, "status": {}}},
        ]
        side_effects = [json.dumps(_).encode('utf8') for _ in side_effects]
        fake_resp.content.readline.side_effect = side_effects + [b'']

        # Fake the K8s resource object to watch.
        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        # Iteration must cease after all valid responses were received.
        watch = kubernetes.aio.watch.Watch()
        cnt = 0
        async for _ in watch.stream(fake_api.get_namespaces): # noqa
            cnt += 1
        self.assertEqual(cnt, len(side_effects))

    async def test_unmarshal_with_float_object(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "ADDED", "object": 1}', 'float')
        self.assertEqual("ADDED", event['type'])
        self.assertEqual(1.0, event['object'])
        self.assertTrue(isinstance(event['object'], float))
        self.assertEqual(1, event['raw_object'])

    async def test_unmarshal_without_return_type(self):
        w = Watch()
        event = w.unmarshal_event(
            '{"type": "ADDED", "object": ["test1"]}', None)
        self.assertEqual("ADDED", event['type'])
        self.assertEqual(["test1"], event['object'])
        self.assertEqual(["test1"], event['raw_object'])

    async def test_unmarshal_with_empty_return_type(self):
        # empty string as a return_type is a default value
        # if watch can't detect object by function's name
        w = Watch()
        event = w.unmarshal_event(
            '{"type": "ADDED", "object": ["test1"]}', '')
        self.assertEqual("ADDED", event['type'])
        self.assertEqual(["test1"], event['object'])
        self.assertEqual(["test1"], event['raw_object'])

    async def test_unmarshall_k8s_error_response(self):
        """Never parse messages of type ERROR.

        This test uses an actually recorded error, in this case for an outdated
        resource version.

        """
        # An actual error response sent by K8s during testing.
        k8s_err = {
            'type': 'ERROR',
            'object': {
                'kind': 'Status',
                'apiVersion': 'v1',
                'metadata': {},
                'status': 'Failure',
                'message': 'too old resource version: 1 (8146471)',
                'reason': 'Gone',
                'code': 410
            }
        }

        with self.assertRaisesRegex(
                kubernetes.aio.client.exceptions.ApiException,
                r'\(410\)\nReason: Gone: too old resource version: 1 \(8146471\)'):
            Watch().unmarshal_event(json.dumps(k8s_err), None)

    async def test_unmarshall_k8s_error_response_401_gke(self):
        """Never parse messages of type ERROR.

        This test uses an actually recorded error returned by GKE.

        """
        # An actual error response sent by K8s during testing.
        k8s_err = {
            'kind': 'Status',
            'apiVersion': 'v1',
            'metadata': {},
            'status': 'Failure',
            'message': 'Unauthorized',
            'reason': 'Unauthorized',
            'code': 401
        }

        with self.assertRaisesRegex(
                kubernetes.aio.client.exceptions.ApiException,
                r'\(401\)\nReason: Unauthorized: Unauthorized'):
            Watch().unmarshal_event(json.dumps(k8s_err), None)

    async def test_unmarshal_with_custom_object(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "ADDED", "object": {"apiVersion":'
                                  '"test.com/v1beta1","kind":"foo","metadata":'
                                  '{"name": "bar", "resourceVersion": "1"}}}',
                                  'object')
        self.assertEqual("ADDED", event['type'])
        # make sure decoder deserialized json into dictionary and updated
        # Watch.resource_version
        self.assertTrue(isinstance(event['object'], dict))
        self.assertEqual("1", event['object']['metadata']['resourceVersion'])
        self.assertEqual("1", w.resource_version)

    async def test_watch_with_exception(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.content.readline.side_effect = KeyError("expected")
        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        with self.assertRaises(KeyError):
            watch = kubernetes.aio.watch.Watch()
            async for e in watch.stream(fake_api.get_namespaces, timeout_seconds=10): # noqa
                pass

    async def test_watch_retry_timeout(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        mock_event = {"type": "ADDED",
                      "object": {"metadata": {"name": "test1555",
                                              "resourceVersion": "1555"},
                                 "spec": {},
                                 "status": {}}}

        fake_resp.content.readline.side_effect = [json.dumps(mock_event).encode('utf8'),
                                                  asyncio.TimeoutError(),
                                                  b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces) as stream:
            async for e in stream: # noqa
                pass

        fake_api.get_namespaces.assert_has_calls(
            [call(_preload_content=False, watch=True),
             call(_preload_content=False, watch=True, resource_version='1555')])
        fake_resp.release.assert_called_once_with()

    async def test_watch_with_zero_timeout_retries(self):
        # A timeout of 0 falls back to the server's own default watch timeout,
        # the same as when the argument is omitted, so a closed stream is
        # resumed rather than ending the watch.
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        mock_event = {"type": "ADDED",
                      "object": {"metadata": {"name": "test1555",
                                              "resourceVersion": "1555"},
                                 "spec": {},
                                 "status": {}}}

        fake_resp.content.readline.side_effect = [
            json.dumps(mock_event).encode('utf8'), b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces, timeout_seconds=0) as stream:
            async for e in stream:  # noqa
                pass

        fake_api.get_namespaces.assert_has_calls(
            [call(_preload_content=False, watch=True, timeout_seconds=0),
             call(_preload_content=False, watch=True, timeout_seconds=0,
                  resource_version='1555')])

    async def test_watch_with_none_timeout_retries(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        mock_event = {"type": "ADDED",
                      "object": {"metadata": {"name": "test1555",
                                              "resourceVersion": "1555"},
                                 "spec": {},
                                 "status": {}}}
        fake_resp.content.readline.side_effect = [
            json.dumps(mock_event).encode('utf8'), b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces,
                                timeout_seconds=None) as stream:
            async for e in stream:  # noqa
                pass

        fake_api.get_namespaces.assert_has_calls(
            [call(_preload_content=False, watch=True, timeout_seconds=None),
             call(_preload_content=False, watch=True, timeout_seconds=None,
                  resource_version='1555')])

    async def test_watch_with_negative_timeout_does_not_retry(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        mock_event = {"type": "ADDED",
                      "object": {"metadata": {"name": "test1555",
                                              "resourceVersion": "1555"},
                                 "spec": {},
                                 "status": {}}}
        fake_resp.content.readline.side_effect = [
            json.dumps(mock_event).encode('utf8'), b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces, timeout_seconds=-1) as stream:
            async for e in stream:  # noqa
                pass

        fake_api.get_namespaces.assert_called_once_with(
            _preload_content=False, watch=True, timeout_seconds=-1)

    async def test_watch_retry_410(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        mock_event1 = {
            "type": "ADDED",
            "object": {
                "metadata":
                    {
                        "name": "test1555",
                        "resourceVersion": "1555"
                    },
                "spec": {},
                "status": {}
            }
        }

        mock_event2 = {
            "type": "ADDED",
            "object": {
                "metadata":
                    {
                        "name": "test1555",
                        "resourceVersion": "1555"
                    },
                "spec": {},
                "status": {}
            }
        }

        mock_410 = {
            'type': 'ERROR',
            'object': {
                'kind': 'Status',
                'apiVersion': 'v1',
                'metadata': {},
                'status': 'Failure',
                'message': 'too old resource version: 1 (8146471)',
                'reason': 'Gone',
                'code': 410
            }
        }

        # retry 410
        fake_resp.content.readline.side_effect = [json.dumps(mock_event1).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  json.dumps(mock_event2).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces) as stream:
            async for e in stream: # noqa
                pass

        fake_api.get_namespaces.assert_has_calls(
            [call(_preload_content=False, watch=True),
             call(_preload_content=False, watch=True, resource_version='1555')])
        fake_resp.release.assert_called_once_with()

        # retry 410 only once
        fake_resp.content.readline.side_effect = [json.dumps(mock_event1).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  json.dumps(mock_event2).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        with self.assertRaisesRegex(
                kubernetes.aio.client.exceptions.ApiException,
                r'\(410\)\nReason: Gone: too old resource version: 1 \(8146471\)'):
            watch = kubernetes.aio.watch.Watch()
            async with watch.stream(fake_api.get_namespaces) as stream:
                async for e in stream: # noqa
                    pass

        # no retry 410 if timeout is passed
        fake_resp.content.readline.side_effect = [json.dumps(mock_event1).encode('utf8'),
                                                  json.dumps(mock_410).encode('utf8'),
                                                  b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        with self.assertRaisesRegex(
                kubernetes.aio.client.exceptions.ApiException,
                r'\(410\)\nReason: Gone: too old resource version: 1 \(8146471\)'):
            watch = kubernetes.aio.watch.Watch()
            async with watch.stream(fake_api.get_namespaces, timeout_seconds=10) as stream:
                async for e in stream: # noqa
                    pass

    async def test_watch_skips_blank_lines(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        event = {
            "type": "ADDED",
            "object": {"metadata": {"name": "test0", "resourceVersion": "1"},
                       "spec": {}, "status": {}},
        }
        fake_resp.content.readline.side_effect = [
            b"\n", json.dumps(event).encode('utf8') + b"\n", b"\r\n", b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = []
        async with Watch() as watch:
            async for e in watch.stream(fake_api.get_namespaces, timeout_seconds=10):
                events.append(e)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['type'], "ADDED")
        self.assertEqual(events[0]['object'].metadata.name, "test0")

    async def test_watch_blank_line_does_not_reset_410_retry(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()
        mock_410 = {
            'type': 'ERROR',
            'object': {
                'kind': 'Status', 'apiVersion': 'v1', 'metadata': {},
                'status': 'Failure', 'reason': 'Gone', 'code': 410,
                'message': 'too old resource version: 1 (8146471)',
            }
        }
        # Every response is a blank line followed by 410 Gone. The watch must
        # retry once and then raise, not reconnect forever.
        fake_resp.content.readline.side_effect = [
            b"\n", json.dumps(mock_410).encode('utf8'),
            b"\n", json.dumps(mock_410).encode('utf8'),
            AssertionError('Should not have been called')]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        with self.assertRaisesRegex(
                kubernetes.aio.client.exceptions.ApiException, r'\(410\)'):
            async with Watch() as watch:
                async for e in watch.stream(fake_api.get_namespaces):  # noqa
                    pass
        self.assertEqual(fake_api.get_namespaces.call_count, 2)

    async def test_watch_timeout_with_resource_version(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock()
        fake_resp.release = Mock()

        fake_resp.content.readline.side_effect = [asyncio.TimeoutError(),
                                                  b""]

        fake_api = Mock()
        fake_api.get_namespaces = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        watch = kubernetes.aio.watch.Watch()
        async with watch.stream(fake_api.get_namespaces, resource_version='10') as stream:
            async for e in stream: # noqa
                pass

        # all calls use the passed resource version
        fake_api.get_namespaces.assert_has_calls(
            [call(_preload_content=False, watch=True, resource_version='10'),
             call(_preload_content=False, watch=True, resource_version='10')])

        fake_resp.release.assert_called_once_with()
        self.assertEqual(watch.resource_version, '10')

    async def test_unmarshal_bookmark_succeeds_and_preserves_resource_version(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "BOOKMARK", "object": {"apiVersion":'
                                  '"test.com/v1beta1","kind":"foo","metadata":'
                                  '{"name": "bar", "resourceVersion": "1"}}}',
                                  'object')
        self.assertEqual("BOOKMARK", event['type'])

        # make sure the resource version is preserved,
        # and the watcher's resource_version is updated
        self.assertTrue(isinstance(event['raw_object'], dict))
        self.assertEqual("1", event['raw_object']['metadata']['resourceVersion'])
        self.assertEqual("1", w.resource_version)

    async def test_unmarshal_job_bookmark_succeeds_and_preserves_resource_version(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "BOOKMARK", "object": {"apiVersion":'
                                  '"batch/v1","kind":"Job","metadata":'
                                  '{"name": "bar", "resourceVersion": "1"},'
                                  '"spec": {"template": {"metadata": '
                                  '{"creationTimestamp":null}, "spec": '
                                  '{"containers":null}}}}}',
                                  'object')
        self.assertEqual("BOOKMARK", event['type'])

        # make sure the resource version is preserved,
        # and the watcher's resource_version is updated
        self.assertTrue(isinstance(event['raw_object'], dict))
        self.assertEqual("1", event['raw_object']['metadata']['resourceVersion'])
        self.assertEqual("1", w.resource_version)

    async def test_unmarshall_job_bookmark_malformed_object_fails(self):
        # An actual error response sent by K8s during testing.
        k8s_err = {
            'type': 'BOOKMARK',
            'object': {
                'kind': 'Job',
                'apiVersion': 'batch/v1',
                'metadata': {},
            }
        }

        with self.assertRaises(Exception):
            Watch().unmarshal_event(json.dumps(k8s_err), None)

    async def test_watch_for_follow_str_annotation(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock(side_effect=[
            b'plain line\n',
            b'{"level":"info","msg":"ok"}\n',
            b'{"code":500,"message":"app error"}\n',
            b'',
            AssertionError('Should not have been called'),
        ])
        fake_resp.release = Mock()

        class FakeCoreV1Api:
            def __init__(self):
                self.read_namespaced_pod_log_without_preload_content = AsyncMock(
                    return_value=fake_resp)

            async def read_namespaced_pod_log(self, *args, **kwargs) -> str:
                """Stream pod logs.

                :param follow:
                """
                raise AssertionError('Should dispatch to without_preload_content')

        api = FakeCoreV1Api()
        logs = []
        async with Watch() as watch:
            async for line in watch.stream(api.read_namespaced_pod_log):
                logs.append(line)

        self.assertListEqual(logs, [
            'plain line\n',
            '{"level":"info","msg":"ok"}\n',
            '{"code":500,"message":"app error"}\n',
        ])
        api.read_namespaced_pod_log_without_preload_content.assert_called_once_with(
            follow=True)
        fake_resp.release.assert_called_once_with()

    async def test_watch_for_follow_explicit_str_type(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock(side_effect=[
            b'{"level":"info","msg":"ok"}\n',
            b'',
            AssertionError('Should not have been called'),
        ])
        fake_resp.release = Mock()

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ':param follow:'

        logs = []
        async with Watch(return_type=str) as watch:
            async for line in watch.stream(fake_api.read_namespaced_pod_log):
                logs.append(line)

        self.assertListEqual(logs, ['{"level":"info","msg":"ok"}\n'])
        fake_api.read_namespaced_pod_log.assert_called_once_with(
            _preload_content=False, follow=True)
        fake_resp.release.assert_called_once_with()

    async def test_watch_for_follow_explicit_str_name(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock(side_effect=[
            b'{"level":"info","msg":"ok"}\n',
            b'',
            AssertionError('Should not have been called'),
        ])
        fake_resp.release = Mock()

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = create_autospec(
            _watch_operation, return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ':param follow:'

        logs = []
        async with Watch(return_type='str') as watch:
            async for line in watch.stream(fake_api.read_namespaced_pod_log):
                logs.append(line)

        self.assertListEqual(logs, ['{"level":"info","msg":"ok"}\n'])
        fake_api.read_namespaced_pod_log.assert_called_once_with(
            _preload_content=False, follow=True)
        fake_resp.release.assert_called_once_with()

    async def test_watch_for_follow_str_annotation_empty_and_zero_timeout(self):
        fake_resp = Mock()
        fake_resp.content.readline = AsyncMock(side_effect=[
            b'',
            AssertionError('Should not have been called'),
        ])
        fake_resp.release = Mock()

        async def read_log(*args, **kwargs) -> str:
            """Stream pod logs.

            :param follow:
            """
            pass

        mock_read_log = create_autospec(read_log, return_value=fake_resp)
        mock_read_log.__doc__ = read_log.__doc__

        logs = []
        async with Watch() as watch:
            async for line in watch.stream(mock_read_log, timeout_seconds=0):
                logs.append(line)

        self.assertListEqual(logs, [])
        mock_read_log.assert_called_once_with(
            _preload_content=False, follow=True, timeout_seconds=0)
        fake_resp.release.assert_called_once_with()

    async def test_watch_for_follow_streams_lines_over_4_mib(self):
        long_lines = [b'x' * 4_194_303 + b'\n', b'y' * 4_194_304 + b'\n', b'tail']

        async def respond(req):
            return web.Response(body=b''.join(long_lines))

        app = web.Application()
        app.router.add_get('/api/v1/namespaces/default/pods/demo/log', respond)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        try:
            host = f'http://127.0.0.1:{runner.addresses[0][1]}'
            async with ApiClient(Configuration(host=host)) as api:
                async with Watch() as watch:
                    logs = [
                        line async for line in watch.stream(
                            CoreV1Api(api).read_namespaced_pod_log,
                            'demo',
                            'default',
                            _request_timeout=5,
                        )
                    ]
        finally:
            await runner.cleanup()

        self.assertEqual([line.encode('utf8') for line in logs], long_lines)

    async def test_watch_stream_reader_buffers_split_and_multiple_lines(self):
        reader = aiohttp.StreamReader(
            protocol=Mock(), limit=64, loop=asyncio.get_running_loop())
        reader.feed_data(b'first\nsec')
        reader.feed_data(b'ond\nthird')
        reader.feed_eof()

        fake_resp = Mock()
        fake_resp.content = reader
        fake_resp.release = Mock()

        read_log = create_autospec(_watch_operation, return_value=fake_resp)
        read_log.__doc__ = ':param follow:\n:rtype: str'

        async with Watch() as watch:
            logs = [line async for line in watch.stream(read_log)]

        self.assertEqual(logs, ['first\n', 'second\n', 'third'])
        fake_resp.release.assert_called_once_with()

    async def test_watch_reconnect_clears_buffered_partial_line(self):
        first_reader = Mock(spec=aiohttp.StreamReader)
        first_reader.readany = AsyncMock(
            side_effect=[b'{"partial":', asyncio.TimeoutError()])
        first_resp = Mock()
        first_resp.content = first_reader
        first_resp.close = Mock()
        first_resp.release = Mock()

        added = {"type": "ADDED", "object": {"metadata": {"resourceVersion": "2"}}}
        second_reader = aiohttp.StreamReader(
            protocol=Mock(), limit=64, loop=asyncio.get_running_loop())
        second_reader.feed_data(json.dumps(added).encode('utf8') + b'\n')
        second_reader.feed_eof()
        second_resp = Mock()
        second_resp.content = second_reader
        second_resp.close = Mock()
        second_resp.release = Mock()

        list_objects = create_autospec(
            _watch_operation, side_effect=[first_resp, second_resp])

        events = []
        async with Watch() as watch:
            async for event in watch.stream(list_objects, resource_version='1'):
                events.append(event)
                watch.stop()

        self.assertEqual(events, [dict(added, raw_object=added['object'])])
        first_resp.close.assert_called_once_with()
        self.assertEqual(list_objects.call_args_list, [
            call(_preload_content=False, watch=True, resource_version='1'),
            call(_preload_content=False, watch=True, resource_version='1'),
        ])

    async def test_watch_410_reconnect_clears_buffered_trailing_bytes(self):
        mock_410 = {
            'type': 'ERROR',
            'object': {
                'kind': 'Status',
                'apiVersion': 'v1',
                'metadata': {},
                'status': 'Failure',
                'message': 'too old resource version: 1 (8146471)',
                'reason': 'Gone',
                'code': 410,
            },
        }
        first_reader = aiohttp.StreamReader(
            protocol=Mock(), limit=64, loop=asyncio.get_running_loop())
        first_reader.feed_data(json.dumps(mock_410).encode('utf8') + b'\n{"stale":')
        first_reader.feed_eof()
        first_resp = Mock()
        first_resp.content = first_reader
        first_resp.close = Mock()
        first_resp.release = Mock()

        added = {"type": "ADDED", "object": {"metadata": {"resourceVersion": "2"}}}
        second_reader = aiohttp.StreamReader(
            protocol=Mock(), limit=64, loop=asyncio.get_running_loop())
        second_reader.feed_data(json.dumps(added).encode('utf8') + b'\n')
        second_reader.feed_eof()
        second_resp = Mock()
        second_resp.content = second_reader
        second_resp.close = Mock()
        second_resp.release = Mock()

        list_objects = create_autospec(
            _watch_operation, side_effect=[first_resp, second_resp])

        events = []
        async with Watch() as watch:
            async for event in watch.stream(list_objects, resource_version='1'):
                events.append(event)
                watch.stop()

        self.assertEqual(events, [dict(added, raw_object=added['object'])])
        first_resp.close.assert_called_once_with()
        self.assertEqual(list_objects.call_args_list, [
            call(_preload_content=False, watch=True, resource_version='1'),
            call(_preload_content=False, watch=True, resource_version='1'),
        ])
