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

from kubernetes import client

from ..leaderelectionrecord import LeaderElectionRecord
from .configmaplock import ConfigMapLock


def make_lock():
    with mock.patch.object(client, 'CoreV1Api'):
        return ConfigMapLock('lock', 'default', 'candidate')


class ConfigMapLockTest(unittest.TestCase):

    def test_leader_transitions_survive_a_write_and_read(self):
        lock = make_lock()
        record = LeaderElectionRecord('candidate', '17', '2026-08-29 01:02:03',
                                      '2026-08-29 01:02:03', 5)

        lock_dict = lock.get_lock_dict(record)
        self.assertEqual(5, lock_dict['leaderTransitions'])

        read_back = lock.get_lock_object(dict(lock_dict))
        self.assertEqual(record.__dict__, read_back.__dict__)

    def test_annotation_without_transitions_reads_as_zero(self):
        lock = make_lock()
        annotation = {'holderIdentity': 'candidate',
                      'leaseDurationSeconds': '17',
                      'acquireTime': '2026-08-29 01:02:03',
                      'renewTime': '2026-08-29 01:02:03'}

        self.assertEqual(0, lock.get_lock_object(annotation).leader_transitions)


    def _lock_with(self, annotations):
        lock = make_lock()
        configmap = client.V1ConfigMap(
            metadata=client.V1ObjectMeta(name='lock', annotations=annotations))
        lock.api_instance.read_namespaced_config_map = mock.Mock(
            return_value=configmap)
        return lock, configmap

    def test_get_keeps_the_other_annotations(self):
        # update() writes this object back with replace, so replacing the
        # annotation dict here would delete every other annotation.
        lock, configmap = self._lock_with({'owner': 'team-a'})

        found, record = lock.get('lock', 'default')

        self.assertTrue(found)
        self.assertIsNone(record)
        self.assertEqual(
            {'owner': 'team-a', lock.leader_electionrecord_annotationkey: ''},
            configmap.metadata.annotations)

    def test_update_writes_the_other_annotations_back(self):
        lock, configmap = self._lock_with({'owner': 'team-a'})
        lock.api_instance.replace_namespaced_config_map = mock.Mock()
        lock.get('lock', 'default')

        updated = lock.update(
            'lock', 'default',
            LeaderElectionRecord('candidate', '17', '2026-08-29 01:02:03',
                                 '2026-08-29 01:02:03', 1))

        self.assertTrue(updated)
        body = lock.api_instance.replace_namespaced_config_map.call_args.kwargs['body']
        self.assertEqual('team-a', body.metadata.annotations['owner'])
        self.assertIn(lock.leader_electionrecord_annotationkey,
                      body.metadata.annotations)

    def test_get_keeps_the_other_annotations_when_the_record_is_corrupt(self):
        lock, configmap = self._lock_with(
            {'owner': 'team-a', 'control-plane.alpha.kubernetes.io/leader': 'not json'})

        found, record = lock.get('lock', 'default')

        self.assertTrue(found)
        self.assertIsNone(record)
        self.assertEqual('team-a', configmap.metadata.annotations['owner'])

    def test_get_without_any_annotation_still_sets_the_key(self):
        lock, configmap = self._lock_with(None)

        found, record = lock.get('lock', 'default')

        self.assertTrue(found)
        self.assertIsNone(record)
        self.assertEqual({lock.leader_electionrecord_annotationkey: ''},
                         configmap.metadata.annotations)

if __name__ == '__main__':
    unittest.main()
