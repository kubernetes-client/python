# Copyright 2019 The Kubernetes Authors.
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

import importlib
import os
import tempfile
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from kubernetes.aio.client import ApiClient
from kubernetes.aio.utils import create_from_dict, create_from_yaml

# kubernetes.aio.utils exports a function with the same name as the module
# that defines it, so reach the module directly to patch it.
create_from_yaml_module = importlib.import_module(
    'kubernetes.aio.utils.create_from_yaml')


class CreateFromYamlTest(IsolatedAsyncioTestCase):

    async def test_list_in_resource_kind(self):
        resource = {'apiVersion': 'gateway.networking.k8s.io/v1',
                    'kind': 'ListenerSet', 'metadata': {'name': 'example'}}
        typed_list = {'apiVersion': resource['apiVersion'],
                      'kind': 'ListenerSetList',
                      'items': [{'metadata': {'name': 'example'}}]}
        generic_list = {'apiVersion': 'v1', 'kind': 'List', 'items': [resource.copy()]}
        for manifest in (resource.copy(), typed_list, generic_list):
            with self.subTest(kind=manifest['kind']), patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                await create_from_dict(None, manifest)
                create.assert_awaited_once()
                self.assertEqual(create.await_args.args[1], resource)

    async def test_resource_kind_ending_in_list(self):
        resource = {'apiVersion': 'resources.teleport.dev/v1',
                    'kind': 'TeleportAccessList',
                    'metadata': {'name': 'example'},
                    'spec': {'title': 'Example'}}
        with patch.object(
                create_from_yaml_module, 'create_from_yaml_single_item') as create:
            await create_from_dict(None, dict(resource))
        create.assert_awaited_once()
        self.assertEqual(create.await_args.args[1], resource)

    async def test_create_from_yaml(self):
        api_client = ApiClient()
        api_client.call_api = AsyncMock()
        api_client.call_api.return_value.read = AsyncMock()
        api_client.response_deserialize = Mock()
        api_client.response_deserialize.return_value.data = 'mock-value'

        created = await create_from_yaml(api_client, 'kubernetes/aio/utils/nginx-deployment.yaml')

        # simple check for api call
        self.assertEqual(api_client.call_api.await_args.args[0], 'POST')
        self.assertTrue(api_client.call_api.await_args.args[1].endswith(
            '/apis/apps/v1/namespaces/default/deployments'))

        # returned values
        self.assertEqual(created, [['mock-value']])

    async def test_manifest_is_read_as_utf8(self):
        with tempfile.TemporaryDirectory() as yaml_dir:
            yaml_file = os.path.join(yaml_dir, 'configmap.yaml')
            with open(yaml_file, 'w', encoding='utf-8') as f:
                f.write('apiVersion: v1\nkind: ConfigMap\n'
                        'metadata: {name: x}\ndata: {greeting: caf\u00e9}\n')
            with patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                await create_from_yaml(None, yaml_file)
        self.assertEqual(
            {'greeting': 'caf\u00e9'}, create.await_args.args[1]['data'])

    async def test_empty_documents_are_skipped(self):
        with tempfile.TemporaryDirectory() as yaml_dir:
            yaml_file = os.path.join(yaml_dir, 'configmaps.yaml')
            with open(yaml_file, 'w', encoding='utf-8') as f:
                f.write('---\n# only a comment\n---\n'
                        'apiVersion: v1\nkind: ConfigMap\nmetadata: {name: x}\n'
                        '---\n---\n'
                        'apiVersion: v1\nkind: ConfigMap\nmetadata: {name: y}\n---\n')
            with patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                created = await create_from_yaml(None, yaml_file)
        self.assertEqual(
            ['x', 'y'],
            [call.args[1]['metadata']['name'] for call in create.await_args_list])
        self.assertEqual(2, len(created))

    async def test_equals_sign_value_is_read_as_a_string(self):
        with tempfile.TemporaryDirectory() as yaml_dir:
            yaml_file = os.path.join(yaml_dir, 'configmap.yaml')
            with open(yaml_file, 'w', encoding='utf-8') as f:
                f.write('apiVersion: v1\nkind: ConfigMap\n'
                        'metadata: {name: x}\n'
                        'data:\n  separator: =\n  quoted: "="\n')
            with patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                await create_from_yaml(None, yaml_file)
        self.assertEqual(
            {'separator': '=', 'quoted': '='},
            create.await_args.args[1]['data'])

    async def test_empty_namespace_falls_back_to_argument(self):
        for namespace in (None, ''):
            with self.subTest(namespace=namespace):
                api_client = ApiClient()
                api_client.call_api = AsyncMock()
                api_client.call_api.return_value.read = AsyncMock()
                api_client.response_deserialize = Mock()

                await create_from_dict(api_client, {
                    'apiVersion': 'v1',
                    'kind': 'ConfigMap',
                    'metadata': {'name': 'x', 'namespace': namespace},
                }, namespace='team-b')

                self.assertTrue(
                    api_client.call_api.await_args.args[1].endswith(
                        '/api/v1/namespaces/team-b/configmaps'))

    async def test_create_from_dict(self):
        api_client = ApiClient()
        api_client.call_api = AsyncMock()
        api_client.call_api.return_value.read = AsyncMock()
        api_client.response_deserialize = Mock()
        api_client.response_deserialize.return_value.data = 'mock-value'

        created = await create_from_dict(api_client, {
            'apiVersion': 'apps/v1',
            'kind': 'Deployment',
            'metadata': {
                'name': 'nginx-deployment'},
            'spec': {
                'replicas': 3,
                'selector': {'matchLabels': {'app': 'nginx'}},
                'template': {
                    'metadata': {'labels': {'app': 'nginx'}},
                    'spec': {
                        'containers': [{
                            'name': 'nginx',
                            'image': 'nginx:1.7.9',
                        }],
                    },
                },
            }
        })

        # simple check for api call
        self.assertEqual(api_client.call_api.await_args.args[0], 'POST')
        self.assertTrue(api_client.call_api.await_args.args[1].endswith(
            '/apis/apps/v1/namespaces/default/deployments'))

        # returned values
        self.assertEqual(created, ['mock-value'])
