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

import os
import time
from datetime import datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, Mock, patch

from kubernetes.aio.client import ApiClient, V1Lease, V1LeaseSpec
from kubernetes.aio.leaderelection.leaderelectionrecord import (
    LeaderElectionRecord,
)
from kubernetes.aio.leaderelection.resourcelock.leaselock import LeaseLock


def make_lock():
    # Fake the request and the response handling of the client, but keep the
    # generated API so that it still validates the lock's arguments.
    api_client = ApiClient()
    api_client.call_api = AsyncMock()
    api_client.call_api.return_value.read = AsyncMock()
    api_client.response_deserialize = Mock()
    return LeaseLock("lock", "default", "candidate", api_client), api_client


class LeaseLockTest(IsolatedAsyncioTestCase):
    async def test_create_posts_the_lease(self):
        lock, api_client = make_lock()
        record = LeaderElectionRecord(
            "candidate",
            "17",
            "2026-08-29 01:02:03.456789",
            "2026-08-29 01:02:03.456789",
        )

        created = await lock.create("lock", "default", record)

        self.assertTrue(created)
        method, url, _, body = api_client.call_api.await_args.args[:4]
        self.assertEqual("POST", method)
        self.assertTrue(
            url.endswith("/apis/coordination.k8s.io/v1/namespaces/default/leases")
        )
        self.assertEqual("lock", body["metadata"]["name"])
        self.assertEqual("candidate", body["spec"]["holderIdentity"])
        self.assertEqual(17, body["spec"]["leaseDurationSeconds"])

    def test_update_lease_skips_none_or_unparseable_times(self):
        lock, _ = make_lock()
        record = LeaderElectionRecord("candidate", "17", None, "")

        spec = lock.update_lease(record)

        self.assertEqual("candidate", spec.holder_identity)
        self.assertEqual(17, spec.lease_duration_seconds)
        self.assertIsNone(spec.acquire_time)
        self.assertIsNone(spec.renew_time)

    def test_update_lease_accepts_z_suffix_from_time_str_to_iso(self):
        lock, _ = make_lock()
        record = LeaderElectionRecord(
            "candidate",
            "17",
            "2026-08-29 01:02:03.456789",
            "2026-08-29 01:02:03.456789",
        )
        with patch.object(
            lock, "time_str_to_iso", return_value="2026-08-28T19:32:03.456789Z"
        ):
            spec = lock.update_lease(record)

        expected = datetime(
            2026, 8, 28, 19, 32, 3, 456789, tzinfo=timezone.utc
        )
        self.assertEqual(expected, spec.acquire_time)
        self.assertEqual(expected, spec.renew_time)


@skipUnless(hasattr(time, "tzset"), "requires tzset")
class LeaseLockTimeZoneTest(IsolatedAsyncioTestCase):
    """The election record holds local wall clock. The Lease is shared with
    other clients, so it has to carry the real UTC instant."""

    def setUp(self):
        self.addCleanup(time.tzset)
        # UTC+05:30, no DST
        env = patch.dict(os.environ, {"TZ": "Asia/Kolkata"})
        env.start()
        self.addCleanup(env.stop)
        time.tzset()

    async def test_create_writes_the_real_utc_instant(self):
        # str(datetime) drops the microseconds when they are exactly zero
        for microsecond in (456789, 0):
            with self.subTest(microsecond=microsecond):
                lock, api_client = make_lock()
                now = str(datetime(2026, 8, 29, 1, 2, 3, microsecond))
                record = LeaderElectionRecord("candidate", "17", now, now)

                self.assertTrue(await lock.create("lock", "default", record))

                spec = api_client.call_api.await_args.args[3]["spec"]
                expected = datetime(
                    2026, 8, 28, 19, 32, 3, microsecond, tzinfo=timezone.utc
                )
                for field in ("acquireTime", "renewTime"):
                    self.assertIn(field, spec)
                    written = datetime.fromisoformat(spec[field])
                    self.assertEqual(expected, written)

    async def test_renewing_keeps_the_acquire_time(self):
        lock, api_client = make_lock()
        acquired = datetime(
            2026, 8, 28, 19, 32, 3, 456789, tzinfo=timezone.utc
        )
        api_client.response_deserialize.return_value.data = V1Lease(
            spec=V1LeaseSpec(
                holder_identity="candidate",
                lease_duration_seconds=17,
                acquire_time=acquired,
                renew_time=acquired,
            )
        )

        _, observed = await lock.get("lock", "default")
        self.assertEqual("2026-08-29 01:02:03.456789", observed.acquire_time)
        self.assertEqual("2026-08-29 01:02:03.456789", observed.renew_time)

        # a leader renews with the acquire time it read from the lock
        record = LeaderElectionRecord(
            "candidate",
            "17",
            observed.acquire_time,
            "2026-08-29 01:02:05.456789",
        )
        self.assertTrue(await lock.update("lock", "default", record))

        method, _, _, body = api_client.call_api.await_args.args[:4]
        spec = body["spec"]
        self.assertEqual("PUT", method)
        self.assertEqual(acquired.isoformat(), spec["acquireTime"])
        renewed = acquired + timedelta(seconds=2)
        self.assertEqual(renewed.isoformat(), spec["renewTime"])

    async def test_fractional_lease_duration_is_stored_as_whole_seconds(self):
        lock, _ = make_lock()
        now = str(datetime(2026, 8, 29, 1, 2, 3))
        for raw, expected in (("17", 17), ("4.0", 4), ("2.5", 3)):
            with self.subTest(raw=raw):
                record = LeaderElectionRecord("candidate", raw, now, now)
                spec = lock.update_lease(record)
                self.assertEqual(expected, spec.lease_duration_seconds)
