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
import pickle
import threading
import unittest

from kubernetes.aio.dynamic.resource import ResourceField, ResourceInstance


class TestResourceFieldEquality(unittest.TestCase):

    def test_compare_with_other_types(self):
        field = ResourceField({'app': 'web'})
        self.assertEqual(field, ResourceField({'app': 'web'}))
        self.assertNotEqual(field, ResourceField({'app': 'db'}))
        # Comparing with a value of another type is False, not an error.
        for other in (None, 1, 'web', {'app': 'web'}, ['web']):
            self.assertFalse(field == other)
            self.assertTrue(field != other)
        self.assertIn(field, [None, field])
        self.assertNotIn(field, [None, 'web'])


class TestResourceCopy(unittest.TestCase):

    def setUp(self):
        # Like a real client, a lock can't be copied or pickled.
        self.client = threading.Lock()
        self.pod = ResourceInstance(self.client, {
            'apiVersion': 'v1',
            'kind': 'Pod',
            'metadata': {'name': 'web', 'labels': {'app': 'web'}},
            'spec': {'containers': [{'name': 'nginx'}]},
        })

    def test_deepcopy_instance(self):
        original = self.pod.to_dict()
        copied = copy.deepcopy(self.pod)

        self.assertIsInstance(copied, ResourceInstance)
        self.assertEqual(copied.to_dict(), original)
        self.assertIs(copied.client, self.client)

        copied.metadata.labels.app = 'other'
        copied.spec.containers[0].name = 'other'
        self.assertEqual(self.pod.to_dict(), original)

    def test_deepcopy_keeps_shared_references(self):
        first, second = copy.deepcopy([self.pod, self.pod])
        self.assertIs(first, second)

    def test_copy_field(self):
        for name, duplicate in (
                ('copy', copy.copy),
                ('deepcopy', copy.deepcopy),
                ('pickle', lambda field: pickle.loads(pickle.dumps(field)))):
            with self.subTest(name):
                copied = duplicate(self.pod.metadata)
                self.assertIsInstance(copied, ResourceField)
                self.assertEqual(copied, self.pod.metadata)
                copied.name = 'other'
                self.assertEqual(self.pod.metadata.name, 'web')

    def test_missing_attributes(self):
        # A missing field is None, but a missing special method is an error.
        self.assertIsNone(self.pod.metadata.missing)
        with self.assertRaises(AttributeError):
            self.pod.metadata.__missing__


class TestResourceAssignment(unittest.TestCase):

    def test_set_field_by_key(self):
        field = ResourceField({'app': 'web'})
        field['tier'] = 'frontend'
        self.assertEqual(field['tier'], 'frontend')
        self.assertEqual(field.tier, 'frontend')

    def test_set_instance_attribute_and_key(self):
        instance = ResourceInstance(None, {
            'apiVersion': 'v1', 'kind': 'ConfigMap',
            'metadata': {'name': 'settings'},
        })
        instance.data = {'mode': 'fast'}
        instance['immutable'] = True
        self.assertEqual(instance.data, {'mode': 'fast'})
        self.assertTrue(instance['immutable'])
        self.assertEqual(instance.to_dict(), {
            'apiVersion': 'v1', 'kind': 'ConfigMap',
            'metadata': {'name': 'settings'},
            'data': {'mode': 'fast'},
            'immutable': True,
        })


if __name__ == '__main__':
    unittest.main()
