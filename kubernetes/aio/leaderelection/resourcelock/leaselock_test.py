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

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from kubernetes.aio.client import ApiClient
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
