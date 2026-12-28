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

import copy
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from kubernetes.aio.client import api_client
from kubernetes.aio.dynamic import DynamicClient
from kubernetes.aio.dynamic.discovery import Discoverer, EagerDiscoverer, LazyDiscoverer
from kubernetes.aio.dynamic.exceptions import ResourceNotFoundError
from kubernetes.aio.dynamic.resource import ResourceInstance
from kubernetes.aio.e2e_test import base


class TestDiscoverer(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):
        cls.config = base.get_e2e_configuration()

    async def test_init_cache_from_file(self):
        async with api_client.ApiClient(configuration=self.config) as apic:
            client = await DynamicClient(apic)

            await client.resources.get(api_version='v1', kind='Node')
            mtime1 = os.path.getmtime(client.resources._Discoverer__cache_file)

        async with api_client.ApiClient(configuration=self.config) as apic:
            client = await DynamicClient(apic)

            await client.resources.get(api_version='v1', kind='Node')
            mtime2 = os.path.getmtime(client.resources._Discoverer__cache_file)

        # test no Discoverer._write_cache called
        self.assertTrue(mtime1 == mtime2)

    async def test_cache_decoder_resource_and_subresource(self):
        async with api_client.ApiClient(configuration=self.config) as apic:
            client = await DynamicClient(apic)

            # first invalidate cache
            await client.resources.invalidate_cache()

        # do Discoverer.__init__
        async with api_client.ApiClient(configuration=self.config) as apic:
            client = await DynamicClient(apic)
            # the resources of client will use _cache['resources'] in memory
            deploy1 = await client.resources.get(kind='Deployment', api_version="apps/v1")

        # do Discoverer.__init__
        async with api_client.ApiClient(configuration=self.config) as apic:
            client2 = await DynamicClient(apic)
            # the resources of client will use _cache['resources'] decode from cache file
            deploy2 = await client2.resources.get(kind='Deployment', api_version="apps/v1")

        deploy2.client = deploy1.client
        # test Resource is the same
        self.assertDictEqual(deploy1.to_dict(), deploy2.to_dict())

    @patch('kubernetes.aio.dynamic.discovery.Discoverer.get_resources_for_api_version', new_callable=AsyncMock)
    async def test_get_resources_for_api_version(self, mock_get_resources):
        """Test case for get_resources_for_api_version"""
        mock_get_resources.return_value = {
            'resources': [{'name': 'pods', 'kind': 'Pod'}],
            'subresources': {
                'virtualmachineinstances': {
                    'sev/fetchcertchain': {'name': 'virtualmachineinstances/sev/fetchcertchain'}
                }
            }
        }

        # Create a mock client with the necessary attributes
        mock_client = MagicMock()
        mock_client.configuration.host = "https://mock-host"

        discoverer = Discoverer(client=mock_client)
        response = await discoverer.get_resources_for_api_version('api', 'v1', 'pods', True)
        self.assertEqual(response['resources'][0]['name'], 'pods')
        self.assertEqual(response['resources'][0]['kind'], 'Pod')
        self.assertIn('virtualmachineinstances', response['subresources'])
        self.assertIn('sev/fetchcertchain', response['subresources']['virtualmachineinstances'])


RESPONSES = {
    'version': {'major': '1', 'minor': '36'},
    'apis': {'kind': 'APIGroupList', 'groups': [{
        'name': 'template.openshift.io',
        'versions': [{'groupVersion': 'template.openshift.io/v1', 'version': 'v1'}],
        'preferredVersion': {'groupVersion': 'template.openshift.io/v1', 'version': 'v1'},
    }]},
    'api/v1': {'kind': 'APIResourceList', 'resources': [
        {'name': 'pods', 'kind': 'Pod', 'namespaced': True},
        {'name': 'nodes', 'kind': 'Node', 'namespaced': False},
        {'name': 'endpoints', 'kind': 'Endpoints', 'namespaced': True,
         'singularName': 'endpoints', 'shortNames': ['ep']},
    ]},
    # OpenShift serves two resources with the kind Template.
    'apis/template.openshift.io/v1': {'kind': 'APIResourceList', 'resources': [
        {'name': 'processedtemplates', 'kind': 'Template', 'namespaced': True},
        {'name': 'templates', 'kind': 'Template', 'namespaced': True},
    ]},
}


class FakeDynamicClient(DynamicClient):
    """ Answers the discovery requests without a cluster """

    async def request(self, method, path, body=None, **params):
        response = copy.deepcopy(RESPONSES[path.strip('/')])
        return response if path == '/version' else ResourceInstance(self, response)


class TestDiscovererLookup(unittest.IsolatedAsyncioTestCase):
    async def each_client(self, check):
        """ Run a check with both discoverers, without and with a cache file """
        for discoverer in (LazyDiscoverer, EagerDiscoverer):
            with tempfile.TemporaryDirectory() as directory:
                for cached in (False, True):
                    with self.subTest(discoverer=discoverer.__name__, cached=cached):
                        await check(await FakeDynamicClient(
                            MagicMock(**{'configuration.host': 'http://localhost'}),
                            os.path.join(directory, 'cache'), discoverer))

    async def test_get_by_name(self):
        async def check(client):
            for attributes, name in (
                ({'api_version': 'v1', 'name': 'pods'}, 'pods'),
                ({'api_version': 'v1', 'short_names': ['ep']}, 'endpoints'),
                ({'singular_name': 'endpoints'}, 'endpoints'),
                ({'name': 'processedtemplates'}, 'processedtemplates'),
                ({'name': 'templates'}, 'templates'),
            ):
                resource = await client.resources.get(**attributes)
                self.assertEqual(name, resource.name)

        await self.each_client(check)

    async def test_base_resource_with_shared_kind(self):
        async def check(client):
            lists = await client.resources.search(kind='TemplateList')
            base_resources = [await resource_list.base_resource() for resource_list in lists]
            self.assertEqual(
                ['processedtemplates', 'templates'],
                [resource.name for resource in base_resources])
            self.assertEqual(
                '<ResourceList(template.openshift.io/v1/templates)>', repr(lists[1]))

        await self.each_client(check)

    async def test_search_matches_all_attributes(self):
        async def check(client):
            found = await client.resources.search(preferred=True, namespaced=True)
            self.assertEqual(
                {'pods', 'endpoints', 'processedtemplates', 'templates'},
                {resource.name for resource in found})
            with self.assertRaises(ResourceNotFoundError):
                await client.resources.get(kind='Pod', name='nodes', namespaced=True)

        await self.each_client(check)

    async def test_iterate(self):
        async def check(client):
            if isinstance(client.resources, LazyDiscoverer):
                kinds = [found async for found in client.resources]
            else:
                kinds = list(client.resources)
            self.assertEqual(
                {'Pod', 'PodList', 'Node', 'NodeList', 'Endpoints', 'EndpointsList',
                 'Template', 'TemplateList', 'List'},
                {resource.kind for found in kinds for resource in found})

        await self.each_client(check)


if __name__ == '__main__':
    unittest.main()
