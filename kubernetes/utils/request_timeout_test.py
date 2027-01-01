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

from unittest import TestCase, mock

from kubernetes.client import ApiClient, Configuration, CoreV1Api


class RequestTimeoutTest(TestCase):

    def assert_request_timeout(self, api_client, expected, **kwargs):
        with api_client, mock.patch.object(api_client.rest_client, 'request') as request:
            request.return_value.status = 200
            CoreV1Api(api_client).list_namespace(_preload_content=False, **kwargs)
            request.assert_called_once()
            self.assertEqual(expected, request.call_args.kwargs['_request_timeout'])

    def test_unset_timeout(self):
        configuration = Configuration()
        self.assertIsNone(configuration.request_timeout)
        self.assert_request_timeout(ApiClient(configuration), None)

    def test_configured_timeout(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        self.assert_request_timeout(ApiClient(configuration), 5)

    def test_configured_connect_and_read_timeouts(self):
        configuration = Configuration(request_timeout=(3, 10))
        self.assert_request_timeout(ApiClient(configuration), (3, 10))

    def test_explicit_timeout_takes_precedence(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        self.assert_request_timeout(ApiClient(configuration), 1, _request_timeout=1)

    def test_default_configuration_timeout(self):
        configuration = Configuration()
        configuration.request_timeout = 5
        with mock.patch.object(Configuration, '_default'):
            Configuration.set_default(configuration)
            configuration.request_timeout = 10
            self.assert_request_timeout(ApiClient(), 5)
