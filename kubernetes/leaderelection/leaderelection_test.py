# Copyright 2021 The Kubernetes Authors.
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


from . import leaderelection
from .leaderelectionrecord import LeaderElectionRecord
from kubernetes.client.rest import ApiException
from . import electionconfig
import unittest
import threading
import json
import sys
import time
import pytest
from unittest.mock import patch
from urllib3.exceptions import LocationParseError, ProtocolError

thread_lock = threading.RLock()

class LeaderElectionTest(unittest.TestCase):
    def test_simple_leader_election(self):
        election_history = []
        leadership_history = []

        def on_create():
            election_history.append("create record")
            leadership_history.append("get leadership")

        def on_update():
            election_history.append("update record")

        def on_change():
            election_history.append("change record")

        mock_lock = MockResourceLock("mock", "mock_namespace", "mock", thread_lock, on_create, on_update, on_change, None)

        def on_started_leading():
            leadership_history.append("start leading")

        def on_stopped_leading():
            leadership_history.append("stop leading")

        # Create config 4.5 4 3
        config = electionconfig.Config(lock=mock_lock, lease_duration=2.5,
                                       renew_deadline=2, retry_period=1.5, onstarted_leading=on_started_leading,
                                       onstopped_leading=on_stopped_leading)

        # Enter leader election
        leaderelection.LeaderElection(config).run()

        self.assert_history(election_history, ["create record", "update record", "update record", "update record"])
        self.assert_history(leadership_history, ["get leadership", "start leading", "stop leading"])

    def test_leader_election(self):
        election_history = []
        leadership_history = []

        def on_create_A():
            election_history.append("A creates record")
            leadership_history.append("A gets leadership")

        def on_update_A():
            election_history.append("A updates record")

        def on_change_A():
            election_history.append("A gets leadership")

        mock_lock_A = MockResourceLock("mock", "mock_namespace", "MockA", thread_lock, on_create_A, on_update_A, on_change_A, None)
        mock_lock_A.renew_count_max = 3

        def on_started_leading_A():
            leadership_history.append("A starts leading")

        def on_stopped_leading_A():
            leadership_history.append("A stops leading")

        config_A = electionconfig.Config(lock=mock_lock_A, lease_duration=2.5,
                                         renew_deadline=2, retry_period=1.5, onstarted_leading=on_started_leading_A,
                                         onstopped_leading=on_stopped_leading_A)

        def on_create_B():
            election_history.append("B creates record")
            leadership_history.append("B gets leadership")

        def on_update_B():
            election_history.append("B updates record")

        def on_change_B():
            leadership_history.append("B gets leadership")

        mock_lock_B = MockResourceLock("mock", "mock_namespace", "MockB", thread_lock, on_create_B, on_update_B, on_change_B, None)
        mock_lock_B.renew_count_max = 4

        def on_started_leading_B():
            leadership_history.append("B starts leading")

        def on_stopped_leading_B():
            leadership_history.append("B stops leading")

        config_B = electionconfig.Config(lock=mock_lock_B, lease_duration=2.5,
                                         renew_deadline=2, retry_period=1.5, onstarted_leading=on_started_leading_B,
                                         onstopped_leading=on_stopped_leading_B)

        mock_lock_B.leader_record = mock_lock_A.leader_record

        threading.daemon = True
        # Enter leader election for A
        threading.Thread(target=leaderelection.LeaderElection(config_A).run()).start()

        # Enter leader election for B
        threading.Thread(target=leaderelection.LeaderElection(config_B).run()).start()

        time.sleep(5)

        self.assert_history(election_history,
                            ["A creates record",
                             "A updates record",
                             "A updates record",
                             "B updates record",
                             "B updates record",
                             "B updates record",
                             "B updates record"])
        self.assert_history(leadership_history,
                            ["A gets leadership",
                             "A starts leading",
                             "A stops leading",
                             "B gets leadership",
                             "B starts leading",
                             "B stops leading"])


    """Expected behavior: to check if the leader stops leading if it fails to update the lock within the renew_deadline
    and stops leading after finally timing out. The difference between each try comes out to be approximately the sleep
    time.
    Example:
    create record:  0s
    on try update:  1.5s
    on update:  zzz s
    on try update:  3s
    on update: zzz s 
    on try update:  4.5s
    on try update:  6s
    Timeout - Leader Exits"""
    def test_Leader_election_with_renew_deadline(self):
        election_history = []
        leadership_history = []

        def on_create():
            election_history.append("create record")
            leadership_history.append("get leadership")

        def on_update():
            election_history.append("update record")

        def on_change():
            election_history.append("change record")

        def on_try_update():
            election_history.append("try update record")

        mock_lock = MockResourceLock("mock", "mock_namespace", "mock", thread_lock, on_create, on_update, on_change, on_try_update)
        mock_lock.renew_count_max = 3

        def on_started_leading():
            leadership_history.append("start leading")

        def on_stopped_leading():
            leadership_history.append("stop leading")

        # Create config
        config = electionconfig.Config(lock=mock_lock, lease_duration=2.5,
                                       renew_deadline=2, retry_period=1.5, onstarted_leading=on_started_leading,
                                       onstopped_leading=on_stopped_leading)

        # Enter leader election
        leaderelection.LeaderElection(config).run()

        self.assert_history(election_history,
                            ["create record",
                             "try update record",
                             "update record",
                             "try update record",
                             "update record",
                             "try update record",
                             "try update record"])

        self.assert_history(leadership_history, ["get leadership", "start leading", "stop leading"])

    def test_onstarted_leading_runs_in_daemon_thread(self):
        captured = {}
        started = threading.Event()

        def on_started_leading():
            captured["daemon"] = threading.current_thread().daemon
            started.set()

        mock_lock = MockResourceLock("mock", "mock_namespace", "mock", thread_lock,
                                     lambda: None, lambda: None, lambda: None, None)
        mock_lock.renew_count_max = 1

        config = electionconfig.Config(lock=mock_lock, lease_duration=2,
                                       renew_deadline=1.5, retry_period=1,
                                       onstarted_leading=on_started_leading,
                                       onstopped_leading=lambda: None)

        leaderelection.LeaderElection(config).run()

        self.assertTrue(started.wait(1), "onstarted_leading callback did not run")
        self.assertIn("daemon", captured)
        self.assertTrue(captured["daemon"])

    """Expected behavior: if onstarted_leading raises, the lease it protects is no
    longer backed by any running work, so the candidate must stop renewing it and
    run onstopped_leading. The lock below never refuses a renewal, so the renew
    loop can only end because the callback failed."""
    def test_stops_leading_when_onstarted_leading_raises(self):
        stopped = threading.Event()

        mock_lock = MockResourceLock("mock", "mock_namespace", "mock", thread_lock,
                                     lambda: None, lambda: None, lambda: None, None)
        mock_lock.renew_count_max = sys.maxsize

        def on_started_leading():
            raise RuntimeError("onstarted_leading failed")

        config = electionconfig.Config(lock=mock_lock, lease_duration=2,
                                       renew_deadline=1.5, retry_period=1.1,
                                       onstarted_leading=on_started_leading,
                                       onstopped_leading=stopped.set)

        # Run in a daemon thread so a regression times out instead of hanging.
        threading.Thread(target=leaderelection.LeaderElection(config).run,
                         daemon=True).start()

        self.assertTrue(stopped.wait(10),
                        "onstopped_leading was not called after onstarted_leading raised")

    """Expected behavior: a renew request that never gets a reply must not keep
    the candidate leading. When the second renewal hangs, run() stops leading
    retry_period + renew_deadline (2.5s) after the last write, before that
    lease (4s) expires, and returns while the request is still hanging. The
    hung request runs in a daemon thread, so it cannot keep the process up."""
    def test_stops_leading_when_renew_request_hangs(self):
        stopped = threading.Event()
        lock = HangingRenewLock(answers=1)
        election = make_election(lock, stopped.set)
        runner = threading.Thread(target=election.run, daemon=True)
        runner.start()

        try:
            self.assertTrue(stopped.wait(10), "leader did not stop leading")
            self.assertLess(time.monotonic() - lock.written_at, 4)
            runner.join(1)
            self.assertFalse(runner.is_alive(), "run() did not return")
            self.assertTrue(lock.daemon)
        finally:
            lock.released.set()

    """Expected behavior: a renew request left hanging by an election that
    stopped leading must finish before a new election on the same lock sends
    any request, so the two never race on the lock."""
    def test_acquire_waits_for_hanging_renew_request(self):
        stopped = threading.Event()
        lock = HangingRenewLock()
        first = make_election(lock, stopped.set)
        threading.Thread(target=first.run, daemon=True).start()
        election = make_election(lock)
        acquired = []

        try:
            self.assertTrue(stopped.wait(10), "leader did not stop leading")
            follower = threading.Thread(
                target=lambda: acquired.append(election.acquire()),
                daemon=True)
            follower.start()
            follower.join(0.5)
        finally:
            lock.released.set()
        follower.join(10)

        self.assertEqual([True], acquired)
        self.assertEqual(1, lock.max_in_flight)

    """Expected behavior, unchanged: an error other than a transport error
    raised by the lock while renewing still propagates out of run()."""
    def test_run_raises_renew_error(self):
        lock = HangingRenewLock(error=TypeError("bug in custom lock"))
        election = make_election(lock)
        raised = []

        def run():
            try:
                election.run()
            except TypeError as e:
                raised.append(e)

        runner = threading.Thread(target=run, daemon=True)
        runner.start()
        runner.join(10)

        self.assertEqual([lock.error], raised)

    """Expected behavior: a transport error raised by the lock while
    renewing, such as a refused connection while the API server restarts,
    fails that attempt. The leader keeps retrying until renew_deadline
    (1.5s), then stops leading before the lease (4s) expires."""
    def test_stops_leading_at_renew_deadline_when_renew_raises(self):
        stopped = threading.Event()
        lock = HangingRenewLock(error=ProtocolError("Connection aborted."))
        election = make_election(lock, stopped.set)
        runner = threading.Thread(target=election.run, daemon=True)
        runner.start()

        self.assertTrue(stopped.wait(10), "leader did not stop leading")
        elapsed = time.monotonic() - lock.written_at
        self.assertGreater(elapsed, 1, "leader did not retry")
        self.assertLess(elapsed, 4)
        runner.join(1)
        self.assertFalse(runner.is_alive(), "run() did not return")

    """Expected behavior: a transport error raised by the lock fails only
    that attempt, so a follower retries and becomes the leader. Any other
    error, such as a bug in a custom lock or an invalid host in the
    configuration, still propagates out of acquire()."""
    def test_acquire_retries_only_after_lock_transport_error(self):
        held = LeaderElectionRecord("candidate", "4", "then", "then")
        for method, record in (("get", None), ("create", None),
                               ("update", held)):
            for error in (TypeError("bug in custom lock"),
                          LocationParseError("127.0.0.1:99999")):
                with self.subTest(method=method, error=type(error).__name__):
                    lock = FailOnceLock(method, error, record)
                    with self.assertRaises(type(error)):
                        make_election(lock).acquire()

            with self.subTest(method=method, error="ProtocolError"):
                error = ProtocolError("Connection aborted.")
                lock = FailOnceLock(method, error, record)
                election = make_election(lock)
                acquired = []
                follower = threading.Thread(
                    target=lambda: acquired.append(election.acquire()),
                    daemon=True)
                follower.start()
                follower.join(10)

                self.assertEqual([True], acquired)
                self.assertIsNone(lock.error, "the lock did not raise")
                self.assertEqual("candidate", lock.written.holder_identity)

    """Expected behavior: if a renew thread cannot be started, the error is
    raised and a later election on the same lock is not blocked by it."""
    def test_acquire_after_renew_thread_fails_to_start(self):
        lock = RecordingLock("candidate", None)
        error = RuntimeError("can't start new thread")
        with patch.object(threading.Thread, "start", side_effect=error):
            with self.assertRaises(RuntimeError):
                make_election(lock).try_renew(time.monotonic() + 1)

        self.assertTrue(make_election(lock).acquire())

    def test_acquire_survives_non_json_error_body(self):
        """A proxy answering with an HTML error page must not kill the elector."""
        class GatewayErrorLock:
            def __init__(self):
                self.name = "lock"
                self.namespace = "ns"
                self.identity = "candidate"

            def get(self, name, namespace):
                return False, ApiException(
                    status=502, reason="Bad Gateway",
                    body="<html><body>502 Bad Gateway</body></html>")

        config = electionconfig.Config(
            lock=GatewayErrorLock(), lease_duration=4, renew_deadline=3,
            retry_period=1, onstarted_leading=lambda: None,
            onstopped_leading=lambda: None)

        result = leaderelection.LeaderElection(config).try_acquire_or_renew()
        self.assertFalse(result)

    def test_acquire_survives_empty_error_body(self):
        class EmptyErrorLock:
            def __init__(self):
                self.name = "lock"
                self.namespace = "ns"
                self.identity = "candidate"

            def get(self, name, namespace):
                return False, ApiException(status=500, reason="Server Error",
                                           body=None)

        config = electionconfig.Config(
            lock=EmptyErrorLock(), lease_duration=4, renew_deadline=3,
            retry_period=1, onstarted_leading=lambda: None,
            onstopped_leading=lambda: None)

        result = leaderelection.LeaderElection(config).try_acquire_or_renew()
        self.assertFalse(result)

    def test_acquire_still_creates_on_clean_404(self):
        class NotFoundLock:
            def __init__(self):
                self.name = "lock"
                self.namespace = "ns"
                self.identity = "candidate"
                self.created = False

            def get(self, name, namespace):
                if self.created:
                    return True, LeaderElectionRecord(
                        "candidate", "4", "now", "now")
                return False, ApiException(
                    status=404, reason="Not Found",
                    body=json.dumps({'code': 404}))

            def create(self, name, namespace, election_record):
                self.created = True
                return True

            def update(self, name, namespace, updated_record):
                return True

        config = electionconfig.Config(
            lock=NotFoundLock(), lease_duration=4, renew_deadline=3,
            retry_period=1, onstarted_leading=lambda: None,
            onstopped_leading=lambda: None)

        self.assertTrue(leaderelection.LeaderElection(config).try_acquire_or_renew())

    def assert_history(self, history, expected):
        self.assertIsNotNone(expected)
        self.assertIsNotNone(history)
        self.assertEqual(len(expected), len(history))

        for idx in range(len(history)):
            self.assertEqual(history[idx], expected[idx],
                              msg="Not equal at index {}, expected {}, got {}".format(idx, expected[idx],
                                                                                      history[idx]))


class MockResourceLock:
    def __init__(self, name, namespace, identity, shared_lock, on_create=None, on_update=None, on_change=None, on_try_update=None):
        # self.leader_record is shared between two MockResourceLock objects
        self.leader_record = []
        self.renew_count = 0
        self.renew_count_max = 4
        self.name = name
        self.namespace = namespace
        self.identity = str(identity)
        self.lock = shared_lock

        self.on_create = on_create
        self.on_update = on_update
        self.on_change = on_change
        self.on_try_update = on_try_update

    def get(self, name, namespace):
        self.lock.acquire()
        try:
            if self.leader_record:
                return True, self.leader_record[0]

            ApiException.body = json.dumps({'code': 404})
            return False, ApiException
        finally:
            self.lock.release()

    def create(self, name, namespace, election_record):
        self.lock.acquire()
        try:
            if len(self.leader_record) == 1:
                return False
            self.leader_record.append(election_record)
            self.on_create()
            self.renew_count += 1
            return True
        finally:
            self.lock.release()

    def update(self, name, namespace, updated_record):
        self.lock.acquire()
        try:
            if self.on_try_update:
                self.on_try_update()
            if self.renew_count >= self.renew_count_max:
                return False

            old_record = self.leader_record[0]
            self.leader_record[0] = updated_record

            self.on_update()

            if old_record.holder_identity != updated_record.holder_identity:
                self.on_change()

            self.renew_count += 1
            return True
        finally:
            self.lock.release()


class RecordingLock:
    """Holds a single record and keeps the last one written to it."""
    def __init__(self, identity, record):
        self.name = "lock"
        self.namespace = "ns"
        self.identity = identity
        self.record = record
        self.written = None

    def get(self, name, namespace):
        if self.record is None:
            return False, ApiException(status=404, reason="Not Found",
                                       body=json.dumps({'code': 404}))
        return True, self.record

    def create(self, name, namespace, election_record):
        self.written = election_record
        return True

    def update(self, name, namespace, updated_record):
        self.written = updated_record
        return True


class HangingRenewLock(RecordingLock):
    """Creates the lock on request, answers the given number of gets, then
    raises error or blocks each get until released."""
    def __init__(self, answers=0, error=None):
        super().__init__("candidate", None)
        self.written_at = None
        self.answers = answers
        self.error = error
        self.daemon = None
        self.released = threading.Event()
        self.in_flight = 0
        self.max_in_flight = 0
        self.counter = threading.Lock()

    def get(self, name, namespace):
        if self.record is None:
            return super().get(name, namespace)
        if self.error is not None:
            raise self.error
        if self.answers > 0:
            self.answers -= 1
            return True, self.record
        self.daemon = threading.current_thread().daemon
        with self.counter:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.released.wait()
        with self.counter:
            self.in_flight -= 1
        return True, self.record

    def create(self, name, namespace, election_record):
        return self.update(name, namespace, election_record)

    def update(self, name, namespace, updated_record):
        self.record = updated_record
        self.written_at = time.monotonic()
        return True


class FailOnceLock(RecordingLock):
    """Raises error from the first call to the named method."""
    def __init__(self, method, error, record=None):
        super().__init__("candidate", record)
        self.method = method
        self.error = error

    def fail_once(self, method):
        if method == self.method and self.error is not None:
            error, self.error = self.error, None
            raise error

    def get(self, name, namespace):
        self.fail_once("get")
        return super().get(name, namespace)

    def create(self, name, namespace, election_record):
        self.fail_once("create")
        return super().create(name, namespace, election_record)

    def update(self, name, namespace, updated_record):
        self.fail_once("update")
        return super().update(name, namespace, updated_record)


def make_election(lock, onstopped_leading=lambda: None):
    config = electionconfig.Config(
        lock=lock, lease_duration=4, renew_deadline=1.5, retry_period=1,
        onstarted_leading=lambda: None, onstopped_leading=onstopped_leading)
    return leaderelection.LeaderElection(config)


class LeaderTransitionsTest(unittest.TestCase):

    def test_new_lock_starts_with_zero_transitions(self):
        lock = RecordingLock("candidate", None)
        election = make_election(lock)

        self.assertTrue(election.try_acquire_or_renew())
        self.assertEqual(0, lock.written.leader_transitions)

    def test_renewing_leader_keeps_leader_transitions(self):
        record = LeaderElectionRecord("candidate", "4", "then", "then", 3)
        lock = RecordingLock("candidate", record)
        election = make_election(lock)
        election.observed_record = record

        self.assertTrue(election.try_acquire_or_renew())
        self.assertEqual(3, lock.written.leader_transitions)
        self.assertEqual("then", lock.written.acquire_time)

    def test_taking_over_an_expired_lock_counts_a_transition(self):
        record = LeaderElectionRecord("other", "4", "then", "then", 3)
        lock = RecordingLock("candidate", record)
        election = make_election(lock)
        election.observed_record = record
        election.observed_time_milliseconds = 0

        self.assertTrue(election.try_acquire_or_renew())
        self.assertEqual("candidate", lock.written.holder_identity)
        self.assertEqual(4, lock.written.leader_transitions)

    def test_lock_held_by_another_candidate_is_left_alone(self):
        record = LeaderElectionRecord("other", "4", "then", "then", 3)
        lock = RecordingLock("candidate", record)

        self.assertFalse(make_election(lock).try_acquire_or_renew())
        self.assertIsNone(lock.written)

    def test_taking_over_a_released_lock_counts_a_transition(self):
        record = LeaderElectionRecord(None, None, None, None, 2)
        lock = RecordingLock("candidate", record)

        self.assertTrue(make_election(lock).try_acquire_or_renew())
        self.assertEqual("candidate", lock.written.holder_identity)
        self.assertEqual(3, lock.written.leader_transitions)


class LeaseDurationTest(unittest.TestCase):
    def assert_lease_expiry(self, own_duration, recorded_duration, before, after):
        record = LeaderElectionRecord("holder", recorded_duration, "then", "then")
        lock = RecordingLock("candidate", record)
        config = electionconfig.Config(
            lock=lock, lease_duration=own_duration, renew_deadline=3, retry_period=1,
            onstarted_leading=lambda: None, onstopped_leading=None)
        election = leaderelection.LeaderElection(config)

        with patch.object(leaderelection.time, "time", return_value=100) as clock:
            self.assertFalse(election.try_acquire_or_renew())
            clock.return_value = 100 + before
            self.assertFalse(election.try_acquire_or_renew())
            self.assertIsNone(lock.written)
            clock.return_value = 100 + after
            self.assertTrue(election.try_acquire_or_renew())
            self.assertEqual("candidate", lock.written.holder_identity)

    def test_shorter_candidate_duration_waits_for_holder(self):
        self.assert_lease_expiry(4, "30", before=5, after=30)

    def test_longer_candidate_duration_uses_holder_duration(self):
        self.assert_lease_expiry(30, 4, before=3, after=5)

    def test_fractional_holder_duration(self):
        self.assert_lease_expiry(30, "17.5", before=17.25, after=17.75)

    def test_invalid_holder_duration_falls_back_to_candidate(self):
        for duration in ("invalid", [], True, 10**400, "nan", "inf", "0", "-5"):
            with self.subTest(duration=duration):
                self.assert_lease_expiry(4, duration, before=3, after=5)


if __name__ == '__main__':
    unittest.main()
