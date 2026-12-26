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

"""Example: use the async SharedInformer to watch pods in a namespace.

The informer runs a background asyncio task that keeps a local cache
synchronised with the Kubernetes API server.  The rest of the program is
free to query the cache, or to await other work, without worrying about
connectivity or retries.  Handlers may be plain functions or coroutine
functions; this example uses a coroutine function for ADDED events.
"""

import asyncio

from kubernetes.aio.client import ApiClient, CoreV1Api
from kubernetes.aio.config import load_kube_config
from kubernetes.aio.informer import ADDED, DELETED, MODIFIED, SharedInformer


def _pod_name(pod):
    if isinstance(pod, dict):
        return pod["metadata"]["name"]
    return pod.metadata.name


def on_pod_modified(pod):
    print("[MODIFIED]", _pod_name(pod))


def on_pod_deleted(pod):
    print("[DELETED] ", _pod_name(pod))


async def on_pod_added(pod):
    # Coroutine handlers are awaited before the next event is processed.
    await asyncio.sleep(0)
    print("[ADDED]   ", _pod_name(pod))


async def main():
    await load_kube_config()

    # Closing the ApiClient on exit closes its HTTP session.
    async with ApiClient() as api:
        v1 = CoreV1Api(api)
        informer = SharedInformer(
            list_func=v1.list_namespaced_pod,
            namespace="default",
            resync_period=60,
        )

        informer.add_event_handler(ADDED, on_pod_added)
        informer.add_event_handler(MODIFIED, on_pod_modified)
        informer.add_event_handler(DELETED, on_pod_deleted)

        informer.start()
        print('Informer started. Watching pods in "default" namespace ...')
        if not await informer.wait_for_sync(timeout=30):
            print("Initial list not finished yet; "
                  "the cache may be incomplete.")

        try:
            while True:
                print("Cached pods: {}".format(len(informer.cache.list())))
                await asyncio.sleep(10)
        finally:
            await informer.stop()
            print("Informer stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
