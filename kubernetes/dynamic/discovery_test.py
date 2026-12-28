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

import copy
import os
import tempfile
import unittest
from unittest import mock

from .client import DynamicClient
from .discovery import EagerDiscoverer, LazyDiscoverer
from .exceptions import ResourceNotFoundError
from .resource import ResourceInstance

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

    def request(self, method, path, body=None, **params):
        response = copy.deepcopy(RESPONSES[path.strip('/')])
        return response if path == '/version' else ResourceInstance(self, response)


class DiscovererTest(unittest.TestCase):
    def each_client(self, check):
        """ Run a check with both discoverers, without and with a cache file """
        for discoverer in (LazyDiscoverer, EagerDiscoverer):
            with tempfile.TemporaryDirectory() as directory:
                for cached in (False, True):
                    with self.subTest(discoverer=discoverer.__name__, cached=cached):
                        check(FakeDynamicClient(
                            mock.Mock(**{'configuration.host': 'http://localhost'}),
                            os.path.join(directory, 'cache'), discoverer))

    def test_get_by_name(self):
        def check(client):
            for attributes, name in (
                ({'api_version': 'v1', 'name': 'pods'}, 'pods'),
                ({'api_version': 'v1', 'short_names': ['ep']}, 'endpoints'),
                ({'singular_name': 'endpoints'}, 'endpoints'),
                ({'name': 'processedtemplates'}, 'processedtemplates'),
                ({'name': 'templates'}, 'templates'),
            ):
                self.assertEqual(name, client.resources.get(**attributes).name)

        self.each_client(check)

    def test_base_resource_with_shared_kind(self):
        def check(client):
            lists = client.resources.search(kind='TemplateList')
            self.assertEqual(
                ['processedtemplates', 'templates'],
                [resource_list.base_resource().name for resource_list in lists])
            self.assertEqual(
                '<ResourceList(template.openshift.io/v1/templates)>', repr(lists[1]))

        self.each_client(check)

    def test_search_matches_all_attributes(self):
        def check(client):
            found = client.resources.search(preferred=True, namespaced=True)
            self.assertEqual(
                {'pods', 'endpoints', 'processedtemplates', 'templates'},
                {resource.name for resource in found})
            with self.assertRaises(ResourceNotFoundError):
                client.resources.get(kind='Pod', name='nodes', namespaced=True)

        self.each_client(check)

    def test_iterate(self):
        def check(client):
            kinds = list(client.resources)
            self.assertEqual(
                {'Pod', 'PodList', 'Node', 'NodeList', 'Endpoints', 'EndpointsList',
                 'Template', 'TemplateList', 'List'},
                {resource.kind for found in kinds for resource in found})

        self.each_client(check)


if __name__ == '__main__':
    unittest.main()
