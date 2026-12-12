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

import unittest
from unittest import mock

from kubernetes.utils import create_from_dict


def config_map(**metadata):
    return {
        'apiVersion': 'v1',
        'kind': 'ConfigMap',
        'metadata': {'name': 'demo', **metadata},
        'data': {'key': 'value'},
    }


class CreateFromDictApplyTest(unittest.TestCase):

    def apply(self, data, **kwargs):
        with mock.patch('kubernetes.dynamic.client.DynamicClient') as dynamic:
            create_from_dict(mock.Mock(), data, apply=True, **kwargs)
        return dynamic.return_value.resources.get.return_value \
            .server_side_apply

    def test_apply_uses_manifest_namespace(self):
        server_side_apply = self.apply(config_map(namespace='team-a'))
        self.assertEqual(
            server_side_apply.call_args.kwargs['namespace'], 'team-a')

    def test_apply_manifest_namespace_overrides_argument(self):
        server_side_apply = self.apply(
            config_map(namespace='team-a'), namespace='team-b')
        self.assertEqual(
            server_side_apply.call_args.kwargs['namespace'], 'team-a')

    def test_apply_falls_back_to_namespace_argument(self):
        server_side_apply = self.apply(config_map(), namespace='team-b')
        self.assertEqual(
            server_side_apply.call_args.kwargs['namespace'], 'team-b')


if __name__ == '__main__':
    unittest.main()
