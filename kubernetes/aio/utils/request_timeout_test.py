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

from unittest import IsolatedAsyncioTestCase, mock

from kubernetes.aio.client import ApiClient, Configuration, CoreV1Api


class RequestTimeoutTest(IsolatedAsyncioTestCase):

    async def assert_request_timeout(self, api_client, expected, **kwargs):
        async with api_client:
            with mock.patch.object(api_client.rest_client, 'request') as request:
                await CoreV1Api(api_client).list_namespace_without_preload_content(**kwargs)
                request.assert_awaited_once()
                self.assertEqual(expected, request.call_args.kwargs['_request_timeout'])

    async def test_unset_timeout(self):
        configuration = Configuration()
        self.assertIsNone(configuration.request_timeout)
        await self.assert_request_timeout(ApiClient(configuration), None)

    async def test_configured_timeout(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        await self.assert_request_timeout(ApiClient(configuration), 5)

    async def test_configured_connect_and_read_timeouts(self):
        configuration = Configuration(request_timeout=(3, 10))
        await self.assert_request_timeout(ApiClient(configuration), (3, 10))

    async def test_explicit_timeout_takes_precedence(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        await self.assert_request_timeout(ApiClient(configuration), 1, _request_timeout=1)

    async def test_default_configuration_timeout(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        with mock.patch.object(Configuration, '_default'):
            Configuration.set_default(configuration)
            configuration.request_timeout = 10
            await self.assert_request_timeout(ApiClient(), 5)
