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

import importlib
import os
import tempfile
import unittest
from unittest import mock

from kubernetes.utils import create_from_dict
from kubernetes.utils.create_from_yaml import create_from_directory

# kubernetes.utils re-exports the create_from_yaml function under the same
# name as the module that defines it, so reach the module directly to patch
# the function create_from_directory calls.
create_from_yaml_module = importlib.import_module(
    'kubernetes.utils.create_from_yaml')


class TestCreateFromDirectoryOrder(unittest.TestCase):

    def test_files_are_applied_in_sorted_order(self):
        names = [
            '03-service.yaml',
            '00-namespace.yaml',
            '02-customresource.yaml',
            '01-crd.yaml',
        ]
        with tempfile.TemporaryDirectory() as yaml_dir:
            for name in names:
                with open(os.path.join(yaml_dir, name), 'w') as f:
                    f.write('apiVersion: v1\nkind: ConfigMap\n'
                            'metadata:\n  name: x\n')

            applied = []

            def fake_create_from_yaml(k8s_client, yaml_file=None, *args, **kwargs):
                applied.append(os.path.basename(str(yaml_file)))
                return []

            # Directory entries come back from the filesystem in an arbitrary
            # order. Pin that order to the reverse of the sorted one so the
            # assertion does not depend on the filesystem.
            filesystem_order = sorted(names, reverse=True)
            with mock.patch('os.listdir', return_value=filesystem_order), \
                    mock.patch.object(
                        create_from_yaml_module, 'create_from_yaml',
                        fake_create_from_yaml):
                create_from_directory(None, yaml_dir=yaml_dir)

        self.assertEqual(sorted(names), applied)


class TestCreateFromDict(unittest.TestCase):

    def test_list_in_resource_kind(self):
        resource = {'apiVersion': 'gateway.networking.k8s.io/v1',
                    'kind': 'ListenerSet', 'metadata': {'name': 'example'}}
        typed_list = {'apiVersion': resource['apiVersion'],
                      'kind': 'ListenerSetList',
                      'items': [{'metadata': {'name': 'example'}}]}
        generic_list = {'apiVersion': 'v1', 'kind': 'List', 'items': [resource.copy()]}
        for manifest in (resource.copy(), typed_list, generic_list):
            with self.subTest(kind=manifest['kind']), mock.patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                create_from_yaml_module.create_from_dict(None, manifest, apply=True)
                create.assert_called_once()
                self.assertEqual(create.call_args.args[1], resource)

    def test_resource_kind_ending_in_list(self):
        resource = {'apiVersion': 'resources.teleport.dev/v1',
                    'kind': 'TeleportAccessList',
                    'metadata': {'name': 'example'},
                    'spec': {'title': 'Example'}}
        with mock.patch.object(
                create_from_yaml_module, 'create_from_yaml_single_item') as create:
            create_from_yaml_module.create_from_dict(
                None, dict(resource), apply=True)
        create.assert_called_once()
        self.assertEqual(create.call_args.args[1], resource)


class TestCreateFromYamlFile(unittest.TestCase):

    def test_manifest_is_read_as_utf8(self):
        with tempfile.TemporaryDirectory() as yaml_dir:
            yaml_file = os.path.join(yaml_dir, 'configmap.yaml')
            with open(yaml_file, 'w', encoding='utf-8') as f:
                f.write('apiVersion: v1\nkind: ConfigMap\n'
                        'metadata: {name: x}\ndata: {greeting: caf\u00e9}\n')
            with mock.patch.object(
                    create_from_yaml_module, 'create_from_yaml_single_item') as create:
                create_from_yaml_module.create_from_yaml(None, yaml_file)
        self.assertEqual(
            {'greeting': 'caf\u00e9'}, create.call_args.args[1]['data'])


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
        for metadata in ({}, {'namespace': None}, {'namespace': ''}):
            with self.subTest(metadata=metadata):
                server_side_apply = self.apply(
                    config_map(**metadata), namespace='team-b')
                self.assertEqual(
                    server_side_apply.call_args.kwargs['namespace'],
                    'team-b')


class CreateFromDictNamespaceTest(unittest.TestCase):

    def create(self, data, **kwargs):
        with mock.patch('kubernetes.client.CoreV1Api') as core_v1_api:
            create_from_dict(mock.Mock(), data, **kwargs)
        return core_v1_api.return_value.create_namespaced_config_map

    def test_create_manifest_namespace_overrides_argument(self):
        create = self.create(
            config_map(namespace='team-a'), namespace='team-b')
        self.assertEqual(create.call_args.kwargs['namespace'], 'team-a')

    def test_create_falls_back_to_namespace_argument(self):
        for metadata in ({}, {'namespace': None}, {'namespace': ''}):
            with self.subTest(metadata=metadata):
                create = self.create(
                    config_map(**metadata), namespace='team-b')
                self.assertEqual(
                    create.call_args.kwargs['namespace'], 'team-b')


class CreateFromYamlArgumentsTest(unittest.TestCase):

    def test_empty_yaml_objects_is_not_treated_as_missing(self):
        with mock.patch.object(
                create_from_yaml_module, 'create_from_yaml_single_item') as create:
            created = create_from_yaml_module.create_from_yaml(
                None, yaml_objects=[])
        self.assertEqual(created, [])
        create.assert_not_called()

    def test_missing_both_arguments_raises(self):
        with self.assertRaises(ValueError):
            create_from_yaml_module.create_from_yaml(None)


if __name__ == '__main__':
    unittest.main()
