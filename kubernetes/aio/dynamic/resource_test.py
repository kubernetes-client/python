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
