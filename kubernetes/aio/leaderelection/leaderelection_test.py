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


import asyncio
import json
import unittest
from collections.abc import Callable
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import aiohttp

from kubernetes.aio.client.rest import ApiException
from kubernetes.aio.leaderelection import electionconfig, leaderelection
from kubernetes.aio.leaderelection.leaderelectionrecord import (
    LeaderElectionRecord,
)
from kubernetes.aio.leaderelection.resourcelock.baselock import BaseLock


class LeaderElectionTest(IsolatedAsyncioTestCase):
    async def test_simple_leader_election(self) -> None:
        election_history = []
        leadership_history = []

        def on_create():
            election_history.append("create record")
            leadership_history.append("get leadership")

        def on_update():
            election_history.append("update record")

        def on_change():
            election_history.append("change record")

        mock_lock = MockResourceLock(
            "mock",
            "mock_namespace",
            "mock",
            asyncio.Lock(),
            on_create,
            on_update,
            on_change,
            None,
        )

        async def on_started_leading() -> None:
            leadership_history.append("start leading")

        async def on_stopped_leading() -> None:
            leadership_history.append("stop leading")

        # Create config 4.5 4 3
        config = electionconfig.Config(
            lock=mock_lock,
            lease_duration=2.5,
            renew_deadline=2,
            retry_period=1.5,
            onstarted_leading=on_started_leading(),
            onstopped_leading=on_stopped_leading(),
        )

        # Enter leader election
        await leaderelection.LeaderElection(config).run()

        self.assert_history(
            election_history,
            ["create record", "update record", "update record", "update record"],
        )
        self.assert_history(
            leadership_history, ["get leadership", "start leading", "stop leading"]
        )

    async def test_leader_election(self) -> None:
        election_history = []
        leadership_history = []

        def on_create_A():
            election_history.append("A creates record")
            leadership_history.append("A gets leadership")

        def on_update_A():
            election_history.append("A updates record")

        def on_change_A():
            election_history.append("A gets leadership")

        lock = asyncio.Lock()

        mock_lock_A = MockResourceLock(
            "mock",
            "mock_namespace",
            "MockA",
            lock,
            on_create_A,
            on_update_A,
            on_change_A,
            None,
        )
        mock_lock_A.renew_count_max = 3

        async def on_started_leading_A():
            leadership_history.append("A starts leading")

        async def on_stopped_leading_A():
            leadership_history.append("A stops leading")

        config_A = electionconfig.Config(
            lock=mock_lock_A,
            lease_duration=2.5,
            renew_deadline=2,
            retry_period=1.5,
            onstarted_leading=on_started_leading_A(),
            onstopped_leading=on_stopped_leading_A(),
        )

        def on_create_B():
            election_history.append("B creates record")
            leadership_history.append("B gets leadership")

        def on_update_B():
            election_history.append("B updates record")

        def on_change_B():
            leadership_history.append("B gets leadership")

        mock_lock_B = MockResourceLock(
            "mock",
            "mock_namespace",
            "MockB",
            lock,
            on_create_B,
            on_update_B,
            on_change_B,
            None,
        )
        mock_lock_B.renew_count_max = 4

        async def on_started_leading_B():
            leadership_history.append("B starts leading")

        async def on_stopped_leading_B():
            leadership_history.append("B stops leading")

        config_B = electionconfig.Config(
            lock=mock_lock_B,
            lease_duration=2.5,
            renew_deadline=2,
            retry_period=1.5,
            onstarted_leading=on_started_leading_B(),
            onstopped_leading=on_stopped_leading_B(),
        )

        mock_lock_B.leader_record = mock_lock_A.leader_record

        config_A_election = asyncio.create_task(
            leaderelection.LeaderElection(config_A).run()
        )
        config_B_election = asyncio.create_task(
            leaderelection.LeaderElection(config_B).run()
        )

        await asyncio.gather(config_A_election, config_B_election)

        self.assert_history(
            election_history,
            [
                "A creates record",
                "A updates record",
                "A updates record",
                "B updates record",
                "B updates record",
                "B updates record",
                "B updates record",
            ],
        )
        self.assert_history(
            leadership_history,
            [
                "A gets leadership",
                "A starts leading",
                "A stops leading",
                "B gets leadership",
                "B starts leading",
                "B stops leading",
            ],
        )

    """Expected behavior: to check if the leader stops leading if it fails to update the lock within the renew_deadline
    and stops leading after finally timing out. The difference between each try comes out to be approximately the sleep
    time.
    Example:
    create record:  0s
    on try update:  0s
    on update:  0s
    on try update:  1.5s
    on update:  1.5s
    on try update:  3s
    on try update:  4.5s
    Timeout at 5s (3s + renew_deadline) - Leader Exits"""

    async def test_leader_election_with_renew_deadline(self) -> None:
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

        mock_lock = MockResourceLock(
            "mock",
            "mock_namespace",
            "mock",
            asyncio.Lock(),
            on_create,
            on_update,
            on_change,
            on_try_update,
        )
        mock_lock.renew_count_max = 3

        async def on_started_leading():
            leadership_history.append("start leading")

        async def on_stopped_leading():
            leadership_history.append("stop leading")

        # Create config
        config = electionconfig.Config(
            lock=mock_lock,
            lease_duration=2.5,
            renew_deadline=2,
            retry_period=1.5,
            onstarted_leading=on_started_leading(),
            onstopped_leading=on_stopped_leading(),
        )

        # Enter leader election
        await leaderelection.LeaderElection(config).run()

        self.assert_history(
            election_history,
            [
                "create record",
                "try update record",
                "update record",
                "try update record",
                "update record",
                "try update record",
                "try update record",
            ],
        )

        self.assert_history(
            leadership_history, ["get leadership", "start leading", "stop leading"]
        )

    async def test_leader_stops_at_renew_deadline_when_renew_hangs(self) -> None:
        """A renew request that never returns is cancelled at the deadline."""
        loop = asyncio.get_running_loop()
        renew_started = loop.create_future()
        renew_cancelled = loop.create_future()
        leading_cancelled = loop.create_future()
        leadership_history = []

        async def on_renew():
            renew_started.set_result(loop.time())
            try:
                # The API server never answers.
                await loop.create_future()
            except asyncio.CancelledError:
                renew_cancelled.set_result(None)
                raise

        async def on_started_leading():
            leadership_history.append("start leading")
            try:
                await loop.create_future()
            except asyncio.CancelledError:
                leading_cancelled.set_result(None)
                raise

        async def on_stopped_leading():
            leadership_history.append("stop leading")

        config = electionconfig.Config(
            lock=RenewHookLock(on_renew),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading(),
            onstopped_leading=on_stopped_leading(),
        )

        await asyncio.wait_for(leaderelection.LeaderElection(config).run(), 10)
        stopped_at = loop.time()
        await asyncio.wait_for(leading_cancelled, 1)
        await asyncio.wait_for(renew_cancelled, 1)

        self.assert_history(leadership_history, ["start leading", "stop leading"])
        elapsed = stopped_at - renew_started.result()
        self.assertGreater(elapsed, config.renew_deadline - 0.5)
        self.assertLess(elapsed, config.lease_duration)

    async def test_leader_stops_at_renew_deadline_when_lock_raises(self) -> None:
        """A transport error from the lock fails the renew, not run()."""
        loop = asyncio.get_running_loop()
        renew_attempts = []
        leading_cancelled = loop.create_future()
        leadership_history = []

        async def on_renew():
            renew_attempts.append(loop.time())
            # The API server went away.
            raise aiohttp.ServerDisconnectedError()

        async def on_started_leading():
            leadership_history.append("start leading")
            try:
                await loop.create_future()
            except asyncio.CancelledError:
                leading_cancelled.set_result(None)
                raise

        async def on_stopped_leading():
            leadership_history.append("stop leading")

        config = electionconfig.Config(
            lock=RenewHookLock(on_renew),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading(),
            onstopped_leading=on_stopped_leading(),
        )

        await asyncio.wait_for(leaderelection.LeaderElection(config).run(), 10)
        stopped_at = loop.time()
        await asyncio.wait_for(leading_cancelled, 1)

        self.assert_history(leadership_history, ["start leading", "stop leading"])
        self.assertGreater(len(renew_attempts), 1)
        elapsed = stopped_at - renew_attempts[0]
        self.assertGreater(elapsed, config.renew_deadline - 0.5)
        self.assertLess(elapsed, config.lease_duration)

    async def test_leader_stops_when_onstarted_leading_raises(self) -> None:
        """The callback's error is logged even if the lease is then lost."""
        for renewed in (True, False):
            with self.subTest(renewed=renewed):
                error = RuntimeError("onstarted_leading failed")
                leadership_history = []

                async def on_renew():
                    # If never refused, only the failed callback can end run().
                    return renewed

                async def on_started_leading():
                    leadership_history.append("start leading")
                    raise error

                async def on_stopped_leading():
                    leadership_history.append("stop leading")

                config = electionconfig.Config(
                    lock=RenewHookLock(on_renew),
                    lease_duration=2,
                    renew_deadline=1.5,
                    retry_period=1,
                    onstarted_leading=on_started_leading,
                    onstopped_leading=on_stopped_leading,
                )

                with self.assertLogs(leaderelection.logger, "ERROR") as logs:
                    await asyncio.wait_for(
                        leaderelection.LeaderElection(config).run(), 10
                    )

                self.assert_history(
                    leadership_history, ["start leading", "stop leading"]
                )
                self.assertEqual([r.exc_info[1] for r in logs.records], [error])

    async def test_follower_retries_after_lock_raises(self) -> None:
        """Transport errors while acquiring are retried, not ending run()."""
        failed = []
        leadership_history = []

        class FlakyLock(RenewHookLock):
            async def get(self, name, namespace):
                if "get" not in failed:
                    failed.append("get")
                    raise asyncio.TimeoutError()
                return await super().get(name, namespace)

            async def create(self, name, namespace, election_record):
                if "create" not in failed:
                    failed.append("create")
                    raise aiohttp.ClientOSError(104, "Connection reset by peer")
                return await super().create(name, namespace, election_record)

        async def on_renew():
            return False

        async def on_started_leading():
            leadership_history.append("start leading")

        async def on_stopped_leading():
            leadership_history.append("stop leading")

        config = electionconfig.Config(
            lock=FlakyLock(on_renew),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading(),
            onstopped_leading=on_stopped_leading(),
        )

        await asyncio.wait_for(leaderelection.LeaderElection(config).run(), 10)

        self.assertCountEqual(failed, ["get", "create"])
        self.assert_history(leadership_history, ["start leading", "stop leading"])

    async def test_lock_error_other_than_transport_ends_run(self) -> None:
        """Only transport errors are retried; other lock errors end run()."""
        errors = [
            TypeError("unexpected argument"),
            aiohttp.InvalidUrlClientError("http://[::1"),
            aiohttp.NonHttpUrlClientError("localhost:6443"),
        ]
        for method in ("get", "create", "update"):
            for error in errors:
                with self.subTest(method=method, error=error):

                    async def fail(*args, **kwargs):
                        raise error

                    lock = RenewHookLock(fail)
                    if method != "update":
                        setattr(lock, method, fail)

                    async def on_started_leading():
                        pass

                    config = electionconfig.Config(
                        lock=lock,
                        lease_duration=2,
                        renew_deadline=1.5,
                        retry_period=1,
                        onstarted_leading=on_started_leading,
                        onstopped_leading=None,
                    )

                    with self.assertRaises(type(error)):
                        await asyncio.wait_for(
                            leaderelection.LeaderElection(config).run(), 5
                        )

    async def test_cancel_during_successful_renew_stops_run(self) -> None:
        """Cancelling run() just as a renew succeeds must still cancel run()."""
        cancel_requested = []
        run_task = None

        async def on_renew():
            # The caller cancels run() while this renew succeeds.
            if not cancel_requested:
                cancel_requested.append(True)
                run_task.cancel()
            return True

        async def on_started_leading():
            pass

        config = electionconfig.Config(
            lock=RenewHookLock(on_renew),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading(),
            onstopped_leading=None,
        )

        run_task = asyncio.create_task(leaderelection.LeaderElection(config).run())

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(run_task, 5)

    async def test_leader_stops_leading_when_run_ends_early(self) -> None:
        """run() ends after stopping the leader, and still raises."""
        errors = {
            "cancelled": asyncio.CancelledError,
            "renew fails": TypeError,
            "callback fails": ValueError,
        }
        for case, expected in errors.items():
            with self.subTest(case):
                leading_started = asyncio.Event()
                leadership_history = []

                async def on_renew():
                    await leading_started.wait()
                    if case == "renew fails":
                        raise TypeError("unexpected argument")
                    run_task.cancel()
                    return True

                async def on_stopped_leading():
                    await asyncio.sleep(0)
                    leadership_history.append("stop leading")
                    if case == "callback fails":
                        raise ValueError("cannot stop")

                run_task = asyncio.create_task(
                    self.lead_with_cleanup(
                        on_renew,
                        on_stopped_leading,
                        leading_started,
                        leadership_history,
                    )
                )

                with self.assertRaises(expected):
                    await asyncio.wait_for(run_task, 5)
                self.assert_history(
                    leadership_history,
                    ["start leading", "leading cancelled", "stop leading", "cleaned"],
                )

    async def test_cancelling_all_tasks_cancels_leader_once(self) -> None:
        """asyncio.run() cancels every task when its main coroutine returns."""
        for run_first in (True, False):
            with self.subTest(run_first=run_first):
                leading_started = asyncio.Event()
                leadership_history = []

                async def on_renew():
                    return True

                async def on_stopped_leading():
                    leadership_history.append("stop leading")

                others = asyncio.all_tasks()
                run_task = asyncio.create_task(
                    self.lead_with_cleanup(
                        on_renew,
                        on_stopped_leading,
                        leading_started,
                        leadership_history,
                    )
                )
                await asyncio.wait_for(leading_started.wait(), 5)

                tasks = asyncio.all_tasks() - others
                for task in sorted(tasks, key=lambda t: (t is run_task) != run_first):
                    task.cancel()
                await asyncio.wait(tasks, timeout=5)

                self.assertTrue(run_task.cancelled())
                self.assertCountEqual(
                    leadership_history,
                    ["start leading", "leading cancelled", "stop leading", "cleaned"],
                )

    async def test_cancel_before_leading_skips_callbacks(self) -> None:
        """A follower never led, so cancelling run() calls no callback."""
        leadership_history = []

        async def create(name, namespace, election_record):
            run_task.cancel()
            return False

        async def on_started_leading():
            leadership_history.append("start leading")

        async def on_stopped_leading():
            leadership_history.append("stop leading")

        lock = RenewHookLock(on_renew=None)
        lock.create = create
        config = electionconfig.Config(
            lock=lock,
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading,
            onstopped_leading=on_stopped_leading,
        )

        run_task = asyncio.create_task(leaderelection.LeaderElection(config).run())

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(run_task, 5)
        self.assert_history(leadership_history, [])

    async def test_try_acquire_handles_non_api_exception(self):
        class ErrorLock(BaseLock):
            async def get(self, name, namespace):
                return False, RuntimeError("boom")

            async def create(self, name, namespace, election_record):
                return False

            async def update(self, name, namespace, updated_record):
                return False

        async def on_started_leading():
            pass

        config = electionconfig.Config(
            lock=ErrorLock("lock", "default", "candidate"),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading,
            onstopped_leading=None,
        )
        elector = leaderelection.LeaderElection(config)

        self.assertFalse(await elector.try_acquire_or_renew())

    async def test_acquire_survives_non_json_error_body(self):
        """A proxy answering with an HTML error page must not kill the elector."""

        class GatewayErrorLock:
            def __init__(self):
                self.name = "lock"
                self.namespace = "ns"
                self.identity = "candidate"

            async def get(self, name, namespace):
                return False, ApiException(
                    status=502,
                    reason="Bad Gateway",
                    body="<html><body>502 Bad Gateway</body></html>",
                )

            async def create(self, name, namespace, election_record):
                return False

        config = electionconfig.Config(
            lock=GatewayErrorLock(),
            lease_duration=4,
            renew_deadline=3,
            retry_period=1,
            onstarted_leading=lambda: None,
            onstopped_leading=lambda: None,
        )

        elector = leaderelection.LeaderElection(config)
        result = await elector.try_acquire_or_renew()
        self.assertFalse(result)

    def assert_history(self, history, expected) -> None:
        self.assertIsNotNone(expected)
        self.assertIsNotNone(history)
        self.assertEqual(len(expected), len(history))

        for idx in range(len(history)):
            self.assertEqual(
                history[idx],
                expected[idx],
                msg=f"Not equal at index {idx}, expected {expected[idx]}, got {history[idx]}",
            )

    async def lead_with_cleanup(
        self, on_renew, on_stopped_leading, leading_started, history
    ) -> None:
        """Run an election whose leader awaits while it is cleaning up."""

        async def on_started_leading():
            history.append("start leading")
            leading_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                history.append("leading cancelled")
                await asyncio.sleep(0.1)
                history.append("cleaned")

        config = electionconfig.Config(
            lock=RenewHookLock(on_renew),
            lease_duration=2,
            renew_deadline=1.5,
            retry_period=1,
            onstarted_leading=on_started_leading,
            onstopped_leading=on_stopped_leading,
        )
        await leaderelection.LeaderElection(config).run()


class LeaseDurationTest(IsolatedAsyncioTestCase):
    async def assert_lease_expiry(
        self, own_duration, recorded_duration, before, after
    ) -> None:
        async def on_renew():
            return True

        record = LeaderElectionRecord("holder", recorded_duration, "then", "then")
        lock = RenewHookLock(on_renew)
        lock.leader_record.append(record)
        config = electionconfig.Config(
            lock=lock,
            lease_duration=own_duration,
            renew_deadline=3,
            retry_period=1,
            onstarted_leading=on_renew,
            onstopped_leading=None,
        )
        election = leaderelection.LeaderElection(config)

        with patch.object(leaderelection.time, "time", return_value=100) as clock:
            self.assertFalse(await election.try_acquire_or_renew())
            clock.return_value = 100 + before
            self.assertFalse(await election.try_acquire_or_renew())
            self.assertIs(record, lock.leader_record[0])
            clock.return_value = 100 + after
            self.assertTrue(await election.try_acquire_or_renew())
            self.assertEqual("mock", lock.leader_record[0].holder_identity)

    async def test_shorter_candidate_duration_waits_for_holder(self) -> None:
        await self.assert_lease_expiry(4, "30", before=5, after=30)

    async def test_longer_candidate_duration_uses_holder_duration(self) -> None:
        await self.assert_lease_expiry(30, 4, before=3, after=5)

    async def test_fractional_holder_duration(self) -> None:
        await self.assert_lease_expiry(30, "17.5", before=17.25, after=17.75)

    async def test_invalid_holder_duration_falls_back_to_candidate(self) -> None:
        for duration in ("invalid", [], True, 10**400, "nan", "inf", "0", "-5"):
            with self.subTest(duration=duration):
                await self.assert_lease_expiry(4, duration, before=3, after=5)


class RenewHookLock(BaseLock):
    """Lock that is created on first use and answers renews with on_renew()."""

    def __init__(self, on_renew: Callable) -> None:
        super().__init__("mock", "mock_namespace", "mock")
        self.leader_record: list[LeaderElectionRecord] = []
        self.on_renew = on_renew

    async def get(self, name, namespace):
        if self.leader_record:
            return True, self.leader_record[0]
        ex = ApiException()
        ex.body = json.dumps({"code": 404}).encode()
        return False, ex

    async def create(self, name, namespace, election_record):
        self.leader_record.append(election_record)
        return True

    async def update(self, name, namespace, updated_record):
        self.leader_record[0] = updated_record
        return await self.on_renew()


class MockResourceLock(BaseLock):
    def __init__(
        self,
        name: str,
        namespace: str,
        identity: str,
        shared_lock: asyncio.Lock,
        on_create: Callable,
        on_update: Callable,
        on_change: Callable,
        on_try_update: Callable | None,
    ) -> None:
        # self.leader_record is shared between two MockResourceLock objects
        self.leader_record: list[LeaderElectionRecord] = []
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

    async def get(
        self, name: str, namespace: str
    ) -> tuple[bool, LeaderElectionRecord] | tuple[bool, Exception] | tuple[bool, None]:
        await self.lock.acquire()
        try:
            if self.leader_record:
                return True, self.leader_record[0]

            ex = ApiException()
            ex.body = json.dumps({"code": 404}).encode()
            return False, ex
        finally:
            self.lock.release()

    async def create(
        self, name: str, namespace: str, election_record: LeaderElectionRecord
    ) -> bool:
        await self.lock.acquire()
        try:
            if len(self.leader_record) == 1:
                return False
            self.leader_record.append(election_record)
            self.on_create()
            self.renew_count += 1
            return True
        finally:
            self.lock.release()

    async def update(
        self, name: str, namespace: str, updated_record: LeaderElectionRecord
    ) -> bool:
        await self.lock.acquire()
        try:
            if self.on_try_update:
                self.on_try_update()
            if self.renew_count >= self.renew_count_max:
                return False

            old_record = self.leader_record[0]
            self.leader_record[0] = updated_record

            self.on_update()

            if old_record.holder_identity != updated_record.holder_identity:
                await asyncio.sleep(2)
                self.on_change()

            self.renew_count += 1
            return True
        finally:
            self.lock.release()


if __name__ == "__main__":
    unittest.main()
