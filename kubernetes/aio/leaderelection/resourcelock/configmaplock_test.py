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

import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from kubernetes.aio.client import ApiClient, V1ConfigMap, V1ObjectMeta
from kubernetes.aio.leaderelection.leaderelectionrecord import (
    LeaderElectionRecord,
)
from kubernetes.aio.leaderelection.resourcelock.configmaplock import (
    ConfigMapLock,
)


def make_lock():
    # Fake the request and the response handling of the client, but keep the
    # generated API so that it still validates the lock's arguments.
    api_client = ApiClient()
    api_client.call_api = AsyncMock()
    api_client.call_api.return_value.read = AsyncMock()
    api_client.response_deserialize = Mock()
    return ConfigMapLock("lock", "default", "candidate", api_client), api_client


class ConfigMapLockTest(IsolatedAsyncioTestCase):
    async def test_create_posts_the_config_map(self):
        lock, api_client = make_lock()
        record = LeaderElectionRecord(
            "candidate", "17", "2026-08-29 01:02:03", "2026-08-29 01:02:03"
        )

        created = await lock.create("lock", "default", record)

        self.assertTrue(created)
        method, url, _, body = api_client.call_api.await_args.args[:4]
        self.assertEqual("POST", method)
        self.assertTrue(url.endswith("/api/v1/namespaces/default/configmaps"))
        self.assertEqual("lock", body["metadata"]["name"])
        annotation = body["metadata"]["annotations"][
            "control-plane.alpha.kubernetes.io/leader"
        ]
        self.assertEqual("candidate", json.loads(annotation)["holderIdentity"])

    async def test_update_initializes_missing_annotations(self):
        lock, api_client = make_lock()
        lock.configmap_reference = V1ConfigMap(
            metadata=V1ObjectMeta(name="lock", annotations=None)
        )
        record = LeaderElectionRecord(
            "candidate",
            "17",
            "2026-08-29 01:02:03.456789",
            "2026-08-29 01:02:03.456789",
        )

        updated = await lock.update("lock", "default", record)

        self.assertTrue(updated)
        method, _, _, body = api_client.call_api.await_args.args[:4]
        self.assertEqual("PUT", method)
        self.assertIn(
            lock.leader_electionrecord_annotationkey,
            body["metadata"]["annotations"],
        )

    async def test_get_initializes_missing_annotations(self):
        for annotations in (None, {}):
            with self.subTest(annotations=annotations):
                lock, api_client = make_lock()
                api_client.response_deserialize.return_value.data = (
                    V1ConfigMap(
                        metadata=V1ObjectMeta(
                            name="lock", annotations=annotations
                        )
                    )
                )

                ok, record = await lock.get("lock", "default")

                self.assertTrue(ok)
                self.assertIsNone(record)
                self.assertEqual(
                    {lock.leader_electionrecord_annotationkey: ""},
                    lock.configmap_reference.metadata.annotations,
                )
