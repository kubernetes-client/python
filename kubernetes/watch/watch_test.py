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

import json
import os
import threading
import time
from types import SimpleNamespace
from typing import Any, Optional
import unittest
from unittest.mock import Mock, call

from urllib3.exceptions import ProtocolError

from kubernetes import client, config
from kubernetes.client import ApiException

from .watch import Watch, iter_resp_lines


class WatchTests(unittest.TestCase):
    def setUp(self):
        # counter for a test that needs test global state
        self.callcount = 0

    def test_generated_api_streams_raw_response(self):
        fake_resp = Mock()
        fake_resp.stream.return_value = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test"}}}\n'
        ]
        api = client.CoreV1Api()
        api.api_client.call_api = Mock(
            return_value=SimpleNamespace(response=fake_resp, status=200)
        )

        events = list(Watch().stream(api.list_namespace, timeout_seconds=1))

        self.assertEqual('test', events[0]['object'].metadata.name)
        api.api_client.call_api.assert_called_once()

    def test_watch_with_zero_timeout_retries(self):
        # A timeout of 0 falls back to the server's own default watch timeout,
        # the same as when the argument is omitted, so a closed stream is
        # resumed rather than ending the watch.
        fake_resp = Mock()
        fake_resp.stream.return_value = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test", "resourceVersion": "10"}}}\n'
        ]
        api = client.CoreV1Api()
        api.api_client.call_api = Mock(
            return_value=SimpleNamespace(response=fake_resp, status=200)
        )

        watch = Watch()
        events = []
        for event in watch.stream(api.list_namespace, timeout_seconds=0):
            events.append(event)
            if len(events) == 3:
                watch.stop()

        self.assertEqual(3, api.api_client.call_api.call_count)
        self.assertEqual(
            ['test', 'test', 'test'],
            [event['object'].metadata.name for event in events])

    def test_watch_with_zero_timeout_keeps_resource_version(self):
        # The reconnect carries the resourceVersion and the 0 timeout, so the
        # resumed watch continues where the closed stream stopped.
        fake_resp = Mock()
        fake_resp.stream.return_value = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test", "resourceVersion": "10"}}}\n'
        ]
        api = client.CoreV1Api()
        api.api_client.call_api = Mock(
            return_value=SimpleNamespace(response=fake_resp, status=200)
        )

        watch = Watch()
        events = []
        for event in watch.stream(api.list_namespace, timeout_seconds=0):
            events.append(event)
            if len(events) == 2:
                watch.stop()

        calls = api.api_client.call_api.call_args_list
        self.assertEqual(2, len(calls))
        first_path, second_path = calls[0].args[1], calls[1].args[1]
        self.assertIn('timeoutSeconds=0', first_path)
        self.assertNotIn('resourceVersion', first_path)
        self.assertIn('timeoutSeconds=0', second_path)
        self.assertIn('resourceVersion=10', second_path)

    def test_watch_with_none_timeout_retries(self):
        fake_resp = Mock()
        fake_resp.stream.return_value = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test", "resourceVersion": "10"}}}\n'
        ]
        api = client.CoreV1Api()
        api.api_client.call_api = Mock(
            return_value=SimpleNamespace(response=fake_resp, status=200)
        )

        watch = Watch()
        events = []
        for event in watch.stream(api.list_namespace, timeout_seconds=None):
            events.append(event)
            if len(events) == 3:
                watch.stop()

        self.assertEqual(3, api.api_client.call_api.call_count)

    def test_watch_with_negative_timeout_does_not_retry(self):
        fake_resp = Mock()
        fake_resp.stream.return_value = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test", "resourceVersion": "10"}}}\n'
        ]
        api = client.CoreV1Api()
        api.api_client.call_api = Mock(
            return_value=SimpleNamespace(response=fake_resp, status=200)
        )

        events = list(Watch().stream(api.list_namespace, timeout_seconds=-1))

        self.assertEqual(1, len(events))
        api.api_client.call_api.assert_called_once()

    def test_typing_annotation_falls_back_to_documented_model(self):
        def list_pods() -> Optional[client.V1PodList]:
            """:rtype: V1PodList"""

        def list_any() -> Any:
            """:rtype: V1PodList"""

        self.assertEqual('V1Pod', Watch().get_return_type(list_pods))
        self.assertEqual('V1Pod', Watch().get_return_type(list_any))

    def test_watch_with_decode(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '{"type": "ADDED", "object": {"metadata": {"name": "test1",'
                '"resourceVersion": "1"}, "spec": {}, "status": {}}}\n',
                '{"type": "ADDED", "object": {"metadata": {"name": "test2",'
                '"resourceVersion": "2"}, "spec": {}, "sta',
                'tus": {}}}\n'
                '{"type": "ADDED", "object": {"metadata": {"name": "test3",'
                '"resourceVersion": "3"}, "spec": {}, "status": {}}}\n',
                'should_not_happened\n'])

        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        w = Watch()
        count = 1
        for e in w.stream(fake_api.get_namespaces):
            self.assertEqual("ADDED", e['type'])
            # make sure decoder worked and we got a model with the right name
            self.assertEqual("test%d" % count, e['object'].metadata.name)
            # make sure decoder worked and updated Watch.resource_version
            self.assertEqual(
                "%d" % count, e['object'].metadata.resource_version)
            self.assertEqual("%d" % count, w.resource_version)
            count += 1
            # make sure we can stop the watch and the last event with won't be
            # returned
            if count == 4:
                w.stop()

        # make sure that all three records were consumed by the stream
        self.assertEqual(4, count)

        fake_api.get_namespaces.assert_called_once_with(
            _preload_content=False, watch=True)
        fake_resp.stream.assert_called_once_with(
            amt=None, decode_content=False)
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_watch_with_interspersed_newlines(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '\n',
                '{"type": "ADDED", "object": {"metadata":',
                '{"name": "test1","resourceVersion": "1"}}}\n{"type": "ADDED", ',
                '"object": {"metadata": {"name": "test2", "resourceVersion": "2"}}}\n',
                '\n',
                '',
                '{"type": "ADDED", "object": {"metadata": {"name": "test3", "resourceVersion": "3"}}}\n',
                '\n\n\n',
                '\n',
            ])

        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        w = Watch()
        count = 0

        # Consume all test events from the mock service, stopping when no more data is available.
        # Note that "timeout_seconds" below is not a timeout; rather, it disables retries and is
        # the only way to do so. Without that, the stream will re-read the test data forever.
        for e in w.stream(fake_api.get_namespaces, timeout_seconds=1):
            count += 1
            self.assertEqual("test%d" % count, e['object'].metadata.name)
        self.assertEqual(3, count)

    def test_watch_skips_lines_that_are_not_events(self):
        event = ('{"type": "ADDED", "object": {"metadata": {"name": "test1",'
                 '"resourceVersion": "1"}}}\n')
        for line in ['\n', '  \n', '\r\n', 'not json\n']:
            with self.subTest(line=line):
                fake_resp = Mock()
                fake_resp.stream = Mock(return_value=[line, event])
                fake_api = Mock()
                fake_api.get_namespaces = Mock(return_value=fake_resp)
                fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

                events = list(Watch().stream(
                    fake_api.get_namespaces, timeout_seconds=1))

                self.assertEqual(
                    [('ADDED', 'test1')],
                    [(e['type'], e['object'].metadata.name) for e in events])

    def test_watch_stop_is_honoured_on_skipped_line(self):
        """No event after a skipped line is yielded once stop() is called."""
        w = Watch()

        def stream(**_):
            w.stop()
            yield '\n'
            yield ('{"type": "ADDED", "object": {"metadata": '
                   '{"name": "test1", "resourceVersion": "1"}}}\n')

        fake_resp = Mock()
        fake_resp.stream = Mock(side_effect=stream)
        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = list(w.stream(fake_api.get_namespaces))

        self.assertEqual([], events)
        fake_api.get_namespaces.assert_called_once()

    def test_watch_for_follow_yields_empty_lines(self):
        fake_resp = Mock()
        fake_resp.stream = Mock(return_value=['line1\n\nline2\n'])
        fake_api = Mock()
        fake_api.read_namespaced_pod_log = Mock(return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = (
            ':param follow:\n:type follow: bool\n:rtype: str')

        lines = list(Watch().stream(
            fake_api.read_namespaced_pod_log, timeout_seconds=1))

        self.assertEqual(['line1', '', 'line2'], lines)

    def test_watch_with_multibyte_utf8(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                # two-byte utf-8 character
                '{"type":"MODIFIED","object":{"data":{"utf-8":"© 1"},"metadata":{"name":"test1","resourceVersion":"1"}}}\n',
                # same copyright character expressed as bytes
                b'{"type":"MODIFIED","object":{"data":{"utf-8":"\xC2\xA9 2"},"metadata":{"name":"test2","resourceVersion":"2"}}}\n'
                # same copyright character with bytes split across two stream chunks
                b'{"type":"MODIFIED","object":{"data":{"utf-8":"\xC2',
                b'\xA9 3"},"metadata":{"n',
                # more chunks of the same event, sent as a mix of bytes and strings
                'ame":"test3","resourceVersion":"3"',
                '}}}',
                b'\n'
            ])

        fake_api = Mock()
        fake_api.get_configmaps = Mock(return_value=fake_resp)
        fake_api.get_configmaps.__doc__ = ':rtype: V1ConfigMapList'

        w = Watch()
        count = 0

        # Consume all test events from the mock service, stopping when no more data is available.
        # Note that "timeout_seconds" below is not a timeout; rather, it disables retries and is
        # the only way to do so. Without that, the stream will re-read the test data forever.
        for event in w.stream(fake_api.get_configmaps, timeout_seconds=1):
            count += 1
            self.assertEqual("MODIFIED", event['type'])
            self.assertEqual("test%d" % count, event['object'].metadata.name)
            self.assertEqual("© %d" % count, event['object'].data["utf-8"])
            self.assertEqual(
                "%d" % count, event['object'].metadata.resource_version)
            self.assertEqual("%d" % count, w.resource_version)
        self.assertEqual(3, count)

    def test_watch_with_invalid_utf8(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            # test 1 uses 1 invalid utf-8 byte
            # test 2 uses a sequence of 2 invalid utf-8 bytes
            # test 3 uses a sequence of 3 invalid utf-8 bytes
            return_value=[
                # utf-8 sequence for 😄 is \xF0\x9F\x98\x84
                # all other sequences below are invalid
                # ref: https://www.w3.org/2001/06/utf-8-wrong/UTF-8-test.html
                b'{"type":"MODIFIED","object":{"data":{"utf-8":"\xF0\x9F\x98\x84 1","invalid":"\x80 1"},"metadata":{"name":"test1"}}}\n',
                b'{"type":"MODIFIED","object":{"data":{"utf-8":"\xF0\x9F\x98\x84 2","invalid":"\xC0\xAF 2"},"metadata":{"name":"test2"}}}\n',
                # mix bytes/strings and split byte sequences across chunks
                b'{"type":"MODIFIED","object":{"data":{"utf-8":"\xF0\x9F\x98',
                b'\x84 ',
                b'',
                b'3","invalid":"\xE0\x80',
                b'\xAF ',
                '3"},"metadata":{"n',
                'ame":"test3"',
                '}}}',
                b'\n'
            ])

        fake_api = Mock()
        fake_api.get_configmaps = Mock(return_value=fake_resp)
        fake_api.get_configmaps.__doc__ = ':rtype: V1ConfigMapList'

        w = Watch()
        count = 0

        # Consume all test events from the mock service, stopping when no more data is available.
        # Note that "timeout_seconds" below is not a timeout; rather, it disables retries and is
        # the only way to do so. Without that, the stream will re-read the test data forever.
        for event in w.stream(fake_api.get_configmaps, timeout_seconds=1):
            count += 1
            self.assertEqual("MODIFIED", event['type'])
            self.assertEqual("test%d" % count, event['object'].metadata.name)
            self.assertEqual("😄 %d" % count, event['object'].data["utf-8"])
            # expect N replacement characters in test N
            self.assertEqual("� %d".replace('�', '�'*count) %
                             count, event['object'].data["invalid"])
        self.assertEqual(3, count)

    def test_watch_for_follow(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                'log_line_1\n',
                'log_line_2\n'])

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = Mock(return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = (
            ':param follow:\n:type follow: bool\n:rtype: str')

        w = Watch()
        count = 1
        for e in w.stream(fake_api.read_namespaced_pod_log):
            self.assertEqual("log_line_1", e)
            count += 1
            # make sure we can stop the watch and the last event with won't be
            # returned
            if count == 2:
                w.stop()

        fake_api.read_namespaced_pod_log.assert_called_once_with(
            _preload_content=False, follow=True)
        fake_resp.stream.assert_called_once_with(
            amt=None, decode_content=False)
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_iter_resp_lines_with_many_lines_in_one_segment(self):
        """A response with a known length arrives as a single segment."""
        lines = [f"line {i}" for i in range(20000)]
        resp = Mock()
        resp.stream = Mock(return_value=["\n".join(lines).encode() + b"\nend"])

        self.assertEqual(
            list(iter_resp_lines(resp, yield_unterminated_line=True)),
            lines + ["end"])

    def test_watch_for_follow_yields_last_line_without_newline(self):
        cases = [
            ("newline terminated", [b'line1\nline2\n'], ['line1', 'line2']),
            ("unterminated", [b'line1\nline2'], ['line1', 'line2']),
            ("empty line before unterminated", ['line1\n\n', 'line2'],
             ['line1', '', 'line2']),
            ("multibyte split across final chunks",
             [b'line1\nli\xC2', b'\xA9'], ['line1', 'li©']),
            ("truncated multibyte", [b'line1\nli\xC2'], ['line1', 'li�']),
        ]
        for name, chunks, expected in cases:
            with self.subTest(name):
                # given
                fake_resp = Mock()
                fake_resp.stream = Mock(return_value=chunks)
                fake_api = Mock()
                fake_api.read_namespaced_pod_log = Mock(return_value=fake_resp)
                fake_api.read_namespaced_pod_log.__doc__ = (
                    ':param follow:\n:type follow: bool\n:rtype: str')

                # when
                lines = list(Watch().stream(fake_api.read_namespaced_pod_log))

                # then
                self.assertEqual(expected, lines)

    def test_watch_ignores_truncated_event_at_end(self):
        """A trailing fragment without a newline is not a complete event."""
        chunks = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test1",'
            '"resourceVersion": "1"}}}\n',
            '{"type": "ADDED", "object": {"metadata": {"na',
        ]
        for deserialize in (True, False):
            with self.subTest(deserialize=deserialize):
                # given
                fake_resp = Mock()
                fake_resp.stream = Mock(return_value=chunks)
                fake_api = Mock()
                fake_api.get_namespaces = Mock(return_value=fake_resp)
                fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

                # when
                events = list(Watch().stream(
                    fake_api.get_namespaces, timeout_seconds=1,
                    deserialize=deserialize))

                # then
                self.assertEqual(['ADDED'], [e and e['type'] for e in events])

    def test_watch_resource_version_set(self):
        # https://github.com/kubernetes-client/python/issues/700
        # ensure watching from a resource version does reset to resource
        # version 0 after k8s resets the watch connection
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        values = [
            '{"type": "ADDED", "object": {"metadata": {"name": "test1",'
            '"resourceVersion": "1"}, "spec": {}, "status": {}}}\n',
            '{"type": "ADDED", "object": {"metadata": {"name": "test2",'
            '"resourceVersion": "2"}, "spec": {}, "sta',
            'tus": {}}}\n'
            '{"type": "ADDED", "object": {"metadata": {"name": "test3",'
            '"resourceVersion": "3"}, "spec": {}, "status": {}}}\n'
        ]

        # return nothing on the first call and values on the second
        # this emulates a watch from a rv that returns nothing in the first k8s
        # watch reset and values later

        def get_values(*args, **kwargs):
            self.callcount += 1
            if self.callcount == 1:
                return []
            else:
                return values

        fake_resp.stream = Mock(
            side_effect=get_values)

        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        w = Watch()
        # ensure we keep our requested resource version or the version latest
        # returned version when the existing versions are older than the
        # requested version
        # needed for the list existing objects, then watch from there use case
        calls = []

        iterations = 2
        # first two calls must use the passed rv, the first call is a
        # "reset" and does not actually return anything
        # the second call must use the same rv but will return values
        # (with a wrong rv but a real cluster would behave correctly)
        # calls following that will use the rv from those returned values
        calls.append(call(_preload_content=False, watch=True,
                          resource_version="5"))
        calls.append(call(_preload_content=False, watch=True,
                          resource_version="5"))
        for i in range(iterations):
            # ideally we want 5 here but as rv must be treated as an
            # opaque value we cannot interpret it and order it so rely
            # on k8s returning the events completely and in order
            calls.append(call(_preload_content=False, watch=True,
                              resource_version="3"))

        for c, e in enumerate(w.stream(fake_api.get_namespaces,
                                       resource_version="5")):
            if c == len(values) * iterations:
                w.stop()

        # check calls are in the list, gives good error output
        fake_api.get_namespaces.assert_has_calls(calls)
        # more strict test with worse error message
        self.assertEqual(fake_api.get_namespaces.mock_calls, calls)

    def test_new_stream_does_not_resume_previous_resource_version(self):
        w = Watch()
        response = Mock()
        response.stream.return_value = []
        first = Mock(return_value=response)
        self.assertEqual(list(w.stream(first, resource_version="123", timeout_seconds=1)), [])

        second = Mock(side_effect=[response, AssertionError("Unexpected reconnect")])
        self.assertEqual(list(w.stream(second)), [])
        second.assert_called_once_with(watch=True, _preload_content=False)
        self.assertIsNone(w.resource_version)

    def test_watch_stream_twice(self):
        w = Watch(float)
        for step in ['first', 'second']:
            fake_resp = Mock()
            fake_resp.close = Mock()
            fake_resp.release_conn = Mock()
            fake_resp.stream = Mock(
                return_value=['{"type": "ADDED", "object": 1}\n'] * 4)

            fake_api = Mock()
            fake_api.get_namespaces = Mock(return_value=fake_resp)
            fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

            count = 1
            for e in w.stream(fake_api.get_namespaces):
                count += 1
                if count == 3:
                    w.stop()

            self.assertEqual(count, 3)
            fake_api.get_namespaces.assert_called_once_with(
                _preload_content=False, watch=True)
            fake_resp.stream.assert_called_once_with(
                amt=None, decode_content=False)
            fake_resp.close.assert_called_once()
            fake_resp.release_conn.assert_called_once()

    def test_watch_stream_loop(self):
        w = Watch(float)

        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=['{"type": "ADDED", "object": 1}\n'])

        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        count = 0

        # when timeout_seconds is set, auto-exist when timeout reaches
        for e in w.stream(fake_api.get_namespaces, timeout_seconds=1):
            count = count + 1
        self.assertEqual(count, 1)

        # when no timeout_seconds, only exist when w.stop() is called
        for e in w.stream(fake_api.get_namespaces):
            count = count + 1
            if count == 2:
                w.stop()

        self.assertEqual(count, 2)
        self.assertEqual(fake_api.get_namespaces.call_count, 2)
        self.assertEqual(fake_resp.stream.call_count, 2)
        self.assertEqual(fake_resp.close.call_count, 2)
        self.assertEqual(fake_resp.release_conn.call_count, 2)

    def test_watch_stop_during_request(self):
        """stop() called while the request is in flight ends the stream."""
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=['{"type": "ADDED", "object": 1}\n'])

        w = Watch(float)

        def get_namespaces(**kwargs):
            # Simulate stop() from another thread before the response
            # headers arrive, i.e. before the stream holds the response.
            stopper = threading.Thread(target=w.stop)
            stopper.start()
            stopper.join(timeout=5)
            return fake_resp

        fake_api = Mock()
        fake_api.get_namespaces = Mock(side_effect=get_namespaces)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = list(w.stream(fake_api.get_namespaces))

        self.assertEqual([], events)
        fake_api.get_namespaces.assert_called_once_with(
            _preload_content=False, watch=True)
        fake_resp.stream.assert_not_called()
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_watch_stop_during_reconnect_request(self):
        """stop() during a reconnect request ends the stream unread."""
        first_resp = Mock()
        first_resp.stream = Mock(
            return_value=['{"type": "ADDED", "object": 1}\n'])
        second_resp = Mock()
        second_resp.stream = Mock(
            return_value=['{"type": "ADDED", "object": 2}\n'])

        w = Watch(float)

        def get_namespaces(**kwargs):
            if fake_api.get_namespaces.call_count == 1:
                return first_resp
            stopper = threading.Thread(target=w.stop)
            stopper.start()
            stopper.join(timeout=5)
            return second_resp

        fake_api = Mock()
        fake_api.get_namespaces = Mock(side_effect=get_namespaces)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = list(w.stream(fake_api.get_namespaces, resource_version='1'))

        self.assertEqual(1, len(events))
        self.assertEqual(2, fake_api.get_namespaces.call_count)
        second_resp.stream.assert_not_called()
        second_resp.close.assert_called_once()
        second_resp.release_conn.assert_called_once()

    def test_watch_stop_from_another_thread_ends_stream_quietly(self):
        """The read error caused by stop() from another thread is not
        raised."""
        cases = [
            ("watch", ':rtype: V1NamespaceList',
             '{"type": "ADDED", "object": 1}\n',
             [{"type": "ADDED", "object": 1.0, "raw_object": 1}]),
            ("follow", ':param follow:\n:type follow: bool\n:rtype: str',
             'log_line_1\n', ['log_line_1']),
        ]
        for name, doc, line, expected in cases:
            with self.subTest(name):
                # given
                reading = threading.Event()
                stopped = threading.Event()

                def stream(**kwargs):
                    yield line
                    # The next read blocks until stop() shuts the
                    # connection down, and then fails.
                    reading.set()
                    stopped.wait(timeout=5)
                    raise ProtocolError("Response ended prematurely")

                fake_resp = Mock()
                fake_resp.stream = Mock(side_effect=stream)
                fake_api = Mock()
                fake_api.read = Mock(return_value=fake_resp)
                fake_api.read.__doc__ = doc
                w = Watch(float)

                def stop():
                    reading.wait(timeout=5)
                    w.stop()
                    stopped.set()

                stopper = threading.Thread(target=stop)
                stopper.start()

                # when
                items = list(w.stream(fake_api.read))
                stopper.join(timeout=5)

                # then
                self.assertEqual(expected, items)
                fake_api.read.assert_called_once()
                fake_resp.close.assert_called_once()
                fake_resp.release_conn.assert_called_once()

    def test_unmarshal_with_float_object(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "ADDED", "object": 1}', 'float')
        self.assertEqual("ADDED", event['type'])
        self.assertEqual(1.0, event['object'])
        self.assertTrue(isinstance(event['object'], float))
        self.assertEqual(1, event['raw_object'])

    def test_unmarshal_with_no_return_type(self):
        w = Watch()
        event = w.unmarshal_event('{"type": "ADDED", "object": ["test1"]}',
                                  None)
        self.assertEqual("ADDED", event['type'])
        self.assertEqual(["test1"], event['object'])
        self.assertEqual(["test1"], event['raw_object'])

    def test_unmarshal_with_custom_object(self):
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

    def test_unmarshal_with_bookmark(self):
        w = Watch()
        event = w.unmarshal_event(
            '{"type":"BOOKMARK","object":{"kind":"Job","apiVersion":"batch/v1"'
            ',"metadata":{"resourceVersion":"1"},"spec":{"template":{'
            '"metadata":{},"spec":{"containers":null}}},"status":{}}}',
            'V1Job')
        self.assertEqual("BOOKMARK", event['type'])
        self.assertEqual("1", w.resource_version)

    def test_unmarshal_with_bookmark_metadata_not_in_dict(self):
        w = Watch()
        event = w.unmarshal_event(
            '{"type":"BOOKMARK","object":{"metadata": "not-a-dict"}}',
            'V1Job')
        self.assertEqual("BOOKMARK", event['type'])
        self.assertEqual(None, w.resource_version)

    def test_unmarshal_with_bookmark_metadata_without_resource_version(self):
        w = Watch()
        event = w.unmarshal_event(
            '{"type":"BOOKMARK","object":{"metadata": {"name": "foo"}}}',
            'V1Job')
        self.assertEqual("BOOKMARK", event['type'])
        self.assertEqual(None, w.resource_version)

    def test_watch_with_exception(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(side_effect=KeyError('expected'))

        fake_api = Mock()
        fake_api.get_thing = Mock(return_value=fake_resp)

        w = Watch()
        try:
            for _ in w.stream(fake_api.get_thing):
                self.fail(self, "Should fail on exception.")
        except KeyError:
            pass
            # expected

        fake_api.get_thing.assert_called_once_with(
            _preload_content=False, watch=True)
        fake_resp.stream.assert_called_once_with(
            amt=None, decode_content=False)
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_watch_with_error_event(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '{"type": "ERROR", "object": {"code": 410, '
                '"reason": "Gone", "message": "error message"}}\n'])

        fake_api = Mock()
        fake_api.get_thing = Mock(return_value=fake_resp)

        w = Watch()
        # No events are generated when no initial resourceVersion is passed
        # No retry is attempted either, preventing an ApiException
        assert not list(w.stream(fake_api.get_thing))

        fake_api.get_thing.assert_called_once_with(
            _preload_content=False, watch=True)
        fake_resp.stream.assert_called_once_with(
            amt=None, decode_content=False)
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_watch_retries_on_error_event(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '{"type": "ERROR", "object": {"code": 410, '
                '"reason": "Gone", "message": "error message"}}\n'])

        fake_api = Mock()
        fake_api.get_thing = Mock(return_value=fake_resp)

        w = Watch()
        try:
            for _ in w.stream(fake_api.get_thing, resource_version=0):
                self.fail(self, "Should fail with ApiException.")
        except client.rest.ApiException:
            pass

        # Two calls should be expected during a retry
        fake_api.get_thing.assert_has_calls(
            [call(resource_version=0, _preload_content=False, watch=True)] * 2)
        fake_resp.stream.assert_has_calls(
            [call(amt=None, decode_content=False)] * 2)
        assert fake_resp.close.call_count == 2
        assert fake_resp.release_conn.call_count == 2

    def test_watch_blank_line_does_not_reset_410_retry(self):
        """A blank line before a repeated 410 must not allow a second retry."""
        fake_resp = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '\n',
                '{"type": "ERROR", "object": {"code": 410, '
                '"reason": "Gone", "message": "error message"}}\n'])

        fake_api = Mock()
        fake_api.get_thing = Mock(side_effect=[
            fake_resp, fake_resp, AssertionError("retried more than once")])

        with self.assertRaises(client.rest.ApiException) as cm:
            list(Watch().stream(fake_api.get_thing, resource_version="5"))

        self.assertEqual(410, cm.exception.status)
        self.assertEqual(2, fake_api.get_thing.call_count)

    def test_watch_with_error_event_and_timeout_param(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(
            return_value=[
                '{"type": "ERROR", "object": {"code": 410, '
                '"reason": "Gone", "message": "error message"}}\n'])

        fake_api = Mock()
        fake_api.get_thing = Mock(return_value=fake_resp)

        w = Watch()
        try:
            for _ in w.stream(fake_api.get_thing, timeout_seconds=10):
                self.fail(self, "Should fail with ApiException.")
        except client.rest.ApiException:
            pass

        fake_api.get_thing.assert_called_once_with(
            _preload_content=False, watch=True, timeout_seconds=10)
        fake_resp.stream.assert_called_once_with(
            amt=None, decode_content=False)
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()
    
    def test_pod_log_empty_lines(self):
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(return_value=[
            "Hello from Docker\n",
            "\n",
            "\n",
            "Another log line\n",
            "\n",
            "Final log\n"
        ])

        fake_api = Mock()
        fake_api.read_namespaced_pod_log = Mock(return_value=fake_resp)
        fake_api.read_namespaced_pod_log.__doc__ = ":param follow: bool"

        w = Watch()
        log_output = list(w.stream(
            fake_api.read_namespaced_pod_log,
            name="demo-bug",
            namespace="default",
            follow=True
        ))

        expected_log = [
            "Hello from Docker",
            "",
            "",
            "Another log line",
            "",
            "Final log"
        ]

        self.assertEqual(log_output, expected_log)
        fake_api.read_namespaced_pod_log.assert_called_once_with(
            name="demo-bug",
            namespace="default",
            follow=True,
            _preload_content=False
        )
        fake_resp.close.assert_called_once()
        fake_resp.release_conn.assert_called_once()

    def test_watch_with_deserialize_param(self):
        """test watch.stream() deserialize param"""
        # prepare test data
        test_json = '{"type": "ADDED", "object": {"metadata": {"name": "test1", "resourceVersion": "1"}, "spec": {}, "status": {}}}'
        fake_resp = Mock()
        fake_resp.close = Mock()
        fake_resp.release_conn = Mock()
        fake_resp.stream = Mock(return_value=[test_json + '\n'])
    
        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'
    
        # test case with deserialize=True
        w = Watch()
        count = 0
        for e in w.stream(fake_api.get_namespaces, deserialize=True):
            self.assertEqual("ADDED", e['type'])
            # Verify that the object is deserialized correctly
            self.assertTrue(hasattr(e['object'], 'metadata'))
            self.assertEqual("test1", e['object'].metadata.name)
            self.assertEqual("1", e['object'].metadata.resource_version)
            # Verify that the original object is saved
            self.assertEqual(json.loads(test_json)['object'], e['raw_object'])
            count += 1
            if count == 1:
                w.stop()
        self.assertEqual(1, count)
    
        # test case with deserialize=False
        w = Watch()
        for e in w.stream(fake_api.get_namespaces, deserialize=False):
            self.assertEqual("ADDED", e['type'])
            # The validation object remains in the original dictionary format
            self.assertIsInstance(e['object'], dict)
            self.assertEqual("test1", e['object']['metadata']['name'])
            self.assertEqual("1", e['object']['metadata']['resourceVersion'])
            w.stop()

        # verify the api is called twice
        fake_api.get_namespaces.assert_has_calls([
            call(_preload_content=False, watch=True),
            call(_preload_content=False, watch=True)
        ])

    def test_watch_with_deserialize_false_skips_blank_lines(self):
        fake_resp = Mock()
        fake_resp.stream = Mock(return_value=[
            '\n',
            '{"type": "ADDED", "object": {"metadata": {"name": "test1"}}}\n',
            '\n\n',
            '{"type": "ADDED", "object": {"metadata": {"name": "test2"}}}\n',
        ])
        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = list(Watch().stream(
            fake_api.get_namespaces, deserialize=False, timeout_seconds=1))

        self.assertEqual([
            {"type": "ADDED", "object": {"metadata": {"name": "test1"}}},
            {"type": "ADDED", "object": {"metadata": {"name": "test2"}}},
        ], events)

    def test_watch_with_deserialize_false_honours_stop_on_blank_line(self):
        """No event after a skipped blank line is yielded once stopped."""
        w = Watch()

        def stream(**_):
            w.stop()
            yield '\n'
            yield ('{"type": "ADDED", "object": {"metadata": '
                   '{"name": "test1", "resourceVersion": "1"}}}\n')

        fake_resp = Mock()
        fake_resp.stream = Mock(side_effect=stream)
        fake_api = Mock()
        fake_api.get_namespaces = Mock(return_value=fake_resp)
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        events = list(w.stream(fake_api.get_namespaces, deserialize=False))

        self.assertEqual([], events)
        fake_api.get_namespaces.assert_called_once()

    def test_watch_with_deserialize_false_tracks_resource_version(self):
        """Reconnect from the last non-empty RV, not the initial one."""
        first_resp = Mock()
        first_resp.stream = Mock(return_value=[
            '{"type": "ADDED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": "2"}}}\n',
            '{"type": "BOOKMARK", "object": {"metadata": '
            '{"resourceVersion": "3"}}}\n',
            '{"type": "MODIFIED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": ""}}}\n',
        ])
        second_resp = Mock()
        second_resp.stream = Mock(return_value=[
            '{"type": "DELETED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": "4"}}}\n',
        ])
        fake_api = Mock()
        fake_api.get_namespaces = Mock(side_effect=[first_resp, second_resp])
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        w = Watch()
        types = []
        for e in w.stream(fake_api.get_namespaces, deserialize=False,
                          resource_version="1"):
            types.append(e['type'])
            if e['type'] == 'DELETED':
                w.stop()

        self.assertEqual(['ADDED', 'BOOKMARK', 'MODIFIED', 'DELETED'], types)
        fake_api.get_namespaces.assert_has_calls([
            call(_preload_content=False, watch=True, resource_version="1"),
            call(_preload_content=False, watch=True, resource_version="3"),
        ])
        self.assertEqual("4", w.resource_version)

    def test_watch_without_return_type_tracks_resource_version(self):
        """A list function without a return type, e.g. a lambda wrapper."""
        first_resp = Mock()
        first_resp.stream = Mock(return_value=[
            '{"type": "ADDED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": "2"}}}\n',
            '{"type": "BOOKMARK", "object": {"metadata": '
            '{"resourceVersion": "3"}}}\n',
            '{"type": "MODIFIED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": ""}}}\n',
        ])
        second_resp = Mock()
        second_resp.stream = Mock(return_value=[
            '{"type": "DELETED", "object": {"metadata": {"name": "test1", '
            '"resourceVersion": "4"}}}\n',
        ])
        fake_api = Mock()
        fake_api.get_namespaces = Mock(side_effect=[first_resp, second_resp])
        fake_api.get_namespaces.__doc__ = ':rtype: V1NamespaceList'

        w = Watch()
        events = []
        for e in w.stream(lambda **kw: fake_api.get_namespaces(**kw),
                          resource_version="1"):
            events.append(e)
            if e['type'] == 'DELETED':
                w.stop()

        self.assertEqual(['ADDED', 'BOOKMARK', 'MODIFIED', 'DELETED'],
                         [e['type'] for e in events])
        self.assertEqual("test1", events[0]['object']['metadata']['name'])
        fake_api.get_namespaces.assert_has_calls([
            call(_preload_content=False, watch=True, resource_version="1"),
            call(_preload_content=False, watch=True, resource_version="3"),
        ])
        self.assertEqual("4", w.resource_version)

    def test_watch_with_deserialize_false_raises_on_error_event(self):
        """410 retries once from the last event's RV; ERROR RV is ignored."""
        for code, expected_rvs in ((410, ["1", "5"]), (500, ["1"])):
            with self.subTest(code=code):
                error = ('{"type": "ERROR", "object": {"metadata": '
                         '{"resourceVersion": "9"}, "code": %d, "reason": '
                         '"Gone", "message": "error message"}}\n' % code)
                first_resp = Mock()
                first_resp.stream = Mock(return_value=[
                    '{"type": "ADDED", "object": {"metadata": {"name": '
                    '"test1", "resourceVersion": "5"}}}\n', error])
                retry_resp = Mock()
                retry_resp.stream = Mock(return_value=[error])
                fake_api = Mock()
                fake_api.get_thing = Mock(
                    side_effect=[first_resp, retry_resp])
                w = Watch()

                with self.assertRaises(ApiException) as ctx:
                    list(w.stream(fake_api.get_thing, deserialize=False,
                                  resource_version="1"))

                self.assertEqual(code, ctx.exception.status)
                self.assertEqual(
                    [call(_preload_content=False, watch=True,
                          resource_version=rv) for rv in expected_rvs],
                    fake_api.get_thing.call_args_list)
                self.assertEqual("5", w.resource_version)
    

if __name__ == '__main__':
    unittest.main()
