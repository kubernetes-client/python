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

"""Unit tests for kubernetes.utils.resource_quota."""

import unittest
from dataclasses import FrozenInstanceError

from kubernetes import client
from kubernetes.utils import (
    ResourceChangeKind,
    ResourceDiff,
    get_resource_list_diff,
    resource_quotas_equal,
)


def _make_quota(hard: dict) -> client.V1ResourceQuota:
    """Build a minimal V1ResourceQuota with the given spec.hard dict."""
    spec = client.V1ResourceQuotaSpec(hard=hard)
    return client.V1ResourceQuota(spec=spec)


class TestGetResourceListDiff(unittest.TestCase):
    """Tests for get_resource_list_diff — the core comparison helper."""

    # ------------------------------------------------------------------
    # Semantic equality (unit normalisation)
    # ------------------------------------------------------------------

    def test_cpu_milli_equals_whole(self):
        """1000m and 1 are semantically equal for CPU."""
        diffs = get_resource_list_diff({"cpu": "1000m"}, {"cpu": "1"})
        self.assertEqual(diffs, [])

    def test_memory_binary_equals_raw_bytes(self):
        """1Gi and 1073741824 are semantically equal for memory."""
        diffs = get_resource_list_diff(
            {"memory": "1Gi"}, {"memory": "1073741824"}
        )
        self.assertEqual(diffs, [])

    def test_cpu_decimal_equals_milli(self):
        """0.5 and 500m are semantically equal for CPU."""
        diffs = get_resource_list_diff({"cpu": "0.5"}, {"cpu": "500m"})
        self.assertEqual(diffs, [])

    def test_identical_plain_values_equal(self):
        """Identical string values with no unit are equal."""
        diffs = get_resource_list_diff({"pods": "10"}, {"pods": "10"})
        self.assertEqual(diffs, [])

    def test_multiple_resources_all_equal(self):
        """Multiple semantically equal resources produce no diffs."""
        hard_a = {"cpu": "1000m", "memory": "1Gi", "pods": "10"}
        hard_b = {"cpu": "1", "memory": "1073741824", "pods": "10"}
        self.assertEqual(get_resource_list_diff(hard_a, hard_b), [])

    # ------------------------------------------------------------------
    # MODIFIED
    # ------------------------------------------------------------------

    def test_modified_cpu(self):
        """Detects CPU change from 500m to 1."""
        diffs = get_resource_list_diff({"cpu": "500m"}, {"cpu": "1"})
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].resource, "cpu")
        self.assertEqual(diffs[0].kind, ResourceChangeKind.MODIFIED)
        self.assertEqual(diffs[0].value_a, "500m")
        self.assertEqual(diffs[0].value_b, "1")

    def test_modified_memory(self):
        """Detects memory increase from 1Gi to 2Gi."""
        diffs = get_resource_list_diff({"memory": "1Gi"}, {"memory": "2Gi"})
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].resource, "memory")
        self.assertEqual(diffs[0].kind, ResourceChangeKind.MODIFIED)

    def test_multiple_resources_some_modified(self):
        """Only modified resources appear in the result."""
        hard_a = {"cpu": "1000m", "memory": "1Gi", "pods": "10"}
        hard_b = {"cpu": "1", "memory": "2Gi", "pods": "10"}
        diffs = get_resource_list_diff(hard_a, hard_b)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].resource, "memory")
        self.assertEqual(diffs[0].kind, ResourceChangeKind.MODIFIED)

    # ------------------------------------------------------------------
    # ADDED / REMOVED
    # ------------------------------------------------------------------

    def test_added_resource(self):
        """Resource present in b but absent in a is ADDED."""
        diffs = get_resource_list_diff({}, {"pods": "20"})
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].resource, "pods")
        self.assertEqual(diffs[0].kind, ResourceChangeKind.ADDED)
        self.assertIsNone(diffs[0].value_a)
        self.assertEqual(diffs[0].value_b, "20")

    def test_removed_resource(self):
        """Resource present in a but absent in b is REMOVED."""
        diffs = get_resource_list_diff({"pods": "20"}, {})
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].resource, "pods")
        self.assertEqual(diffs[0].kind, ResourceChangeKind.REMOVED)
        self.assertEqual(diffs[0].value_a, "20")
        self.assertIsNone(diffs[0].value_b)

    # ------------------------------------------------------------------
    # include_unchanged flag
    # ------------------------------------------------------------------

    def test_include_unchanged_false_by_default(self):
        """Unchanged resources are excluded by default."""
        diffs = get_resource_list_diff({"pods": "10"}, {"pods": "10"})
        self.assertEqual(diffs, [])

    def test_include_unchanged_true(self):
        """Unchanged resources appear when include_unchanged=True."""
        diffs = get_resource_list_diff(
            {"pods": "10"}, {"pods": "10"}, include_unchanged=True
        )
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].kind, ResourceChangeKind.UNCHANGED)

    def test_equivalent_units_preserve_both_raw_values(self):
        diffs = get_resource_list_diff({"cpu": "1000m"}, {"cpu": "1"}, include_unchanged=True)
        self.assertEqual(diffs, [ResourceDiff("cpu", ResourceChangeKind.UNCHANGED, "1000m", "1")])
        self.assertEqual(str(diffs[0]), "cpu: unchanged (1000m = 1)")

    def test_numeric_quantity_uses_decimal_text(self):
        self.assertEqual(get_resource_list_diff({"cpu": 0.1}, {"cpu": "100m"}), [])

    # ------------------------------------------------------------------
    # Sorting
    # ------------------------------------------------------------------

    def test_output_sorted_alphabetically(self):
        """Diffs are sorted by resource name regardless of insertion order."""
        hard_a = {"pods": "5", "cpu": "500m", "memory": "1Gi"}
        hard_b = {"pods": "10", "cpu": "1", "memory": "2Gi"}
        diffs = get_resource_list_diff(hard_a, hard_b)
        names = [d.resource for d in diffs]
        self.assertEqual(names, sorted(names))

    # ------------------------------------------------------------------
    # Edge cases
    # ------------------------------------------------------------------

    def test_both_empty(self):
        """Empty dicts produce no diffs."""
        self.assertEqual(get_resource_list_diff({}, {}), [])

    def test_none_treated_as_empty(self):
        """None values are treated as empty ResourceLists."""
        self.assertEqual(get_resource_list_diff(None, None), [])

    def test_invalid_quantity_raises_value_error(self):
        """An unparseable quantity value raises ValueError."""
        invalid = {"cpu": "not-a-quantity"}
        for left, right in [(invalid, {"cpu": "1"}), (invalid, {}), ({}, invalid)]:
            with self.subTest(left=left, right=right), self.assertRaises(ValueError):
                get_resource_list_diff(left, right)


def _requirement(operator, values=None):
    return client.V1ScopedResourceSelectorRequirement(
        scope_name="PriorityClass", operator=operator, values=values
    )


def _quota_with_selector(*requirements):
    quota = _make_quota({})
    quota.spec.scope_selector = client.V1ScopeSelector(
        match_expressions=list(requirements)
    )
    return quota


class TestResourceQuotasEqual(unittest.TestCase):
    """Tests for resource_quotas_equal — the high-level boolean shortcut."""

    def test_equal_quotas_returns_true(self):
        """Two quotas with semantically identical specs are equal."""
        quota_a = _make_quota({"cpu": "1000m", "memory": "1Gi"})
        quota_b = _make_quota({"cpu": "1", "memory": "1073741824"})
        self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_different_quotas_returns_false(self):
        """Two quotas with differing specs are not equal."""
        quota_a = _make_quota({"cpu": "500m"})
        quota_b = _make_quota({"cpu": "2"})
        self.assertFalse(resource_quotas_equal(quota_a, quota_b))

    def test_added_resource_returns_false(self):
        """A quota with an extra resource is not equal."""
        quota_a = _make_quota({"cpu": "1"})
        quota_b = _make_quota({"cpu": "1", "pods": "10"})
        self.assertFalse(resource_quotas_equal(quota_a, quota_b))

    def test_empty_specs_are_equal(self):
        """Two quotas with empty hard specs are equal."""
        quota_a = _make_quota({})
        quota_b = _make_quota({})
        self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_differing_scopes_returns_false(self):
        """Quotas with different scopes are not equal despite equal hard."""
        spec_a = client.V1ResourceQuotaSpec(hard={"cpu": "1"}, scopes=["BestEffort"])
        spec_b = client.V1ResourceQuotaSpec(hard={"cpu": "1"}, scopes=["NotBestEffort"])
        quota_a = client.V1ResourceQuota(spec=spec_a)
        quota_b = client.V1ResourceQuota(spec=spec_b)
        self.assertFalse(resource_quotas_equal(quota_a, quota_b))

    def test_same_scopes_different_order_returns_true(self):
        """Scope list order does not affect equality."""
        spec_a = client.V1ResourceQuotaSpec(
            hard={"cpu": "1"}, scopes=["BestEffort", "NotTerminating"]
        )
        spec_b = client.V1ResourceQuotaSpec(
            hard={"cpu": "1"}, scopes=["NotTerminating", "BestEffort"]
        )
        quota_a = client.V1ResourceQuota(spec=spec_a)
        quota_b = client.V1ResourceQuota(spec=spec_b)
        self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_missing_and_empty_specs_are_equal(self):
        quota_a = client.V1ResourceQuota()
        quota_b = client.V1ResourceQuota(spec=client.V1ResourceQuotaSpec())
        self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_missing_and_empty_selectors_are_equal(self):
        quota = _make_quota({})
        for expressions in (None, []):
            with self.subTest(expressions=expressions):
                quota.spec.scope_selector = client.V1ScopeSelector(
                    match_expressions=expressions
                )
                self.assertTrue(resource_quotas_equal(_make_quota({}), quota))

    def test_missing_and_empty_values_are_equal(self):
        for operator in ("Exists", "DoesNotExist"):
            with self.subTest(operator=operator):
                quota_a = _quota_with_selector(_requirement(operator))
                quota_b = _quota_with_selector(_requirement(operator, []))
                self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_selector_expression_and_value_order_is_ignored(self):
        terminating = client.V1ScopedResourceSelectorRequirement(
            scope_name="Terminating", operator="Exists"
        )
        quota_a = _quota_with_selector(_requirement("In", ["high", "low"]), terminating)
        quota_b = _quota_with_selector(terminating, _requirement("In", ["low", "high"]))
        self.assertTrue(resource_quotas_equal(quota_a, quota_b))

    def test_different_selector_requirements_are_not_equal(self):
        quota = _quota_with_selector(_requirement("In", ["high"]))
        self.assertFalse(resource_quotas_equal(quota, _make_quota({})))
        for requirement in (
            _requirement("In", ["low"]),
            _requirement("NotIn", ["high"]),
        ):
            with self.subTest(requirement=requirement):
                other = _quota_with_selector(requirement)
                self.assertFalse(resource_quotas_equal(quota, other))


class TestResourceDiff(unittest.TestCase):
    def test_diff_is_immutable_and_hashable(self):
        diff = ResourceDiff("pods", ResourceChangeKind.ADDED, None, "20")
        self.assertIn(ResourceDiff("pods", ResourceChangeKind.ADDED, None, "20"), {diff})
        with self.assertRaises(FrozenInstanceError):
            diff.value_b = "30"

    def test_added_str(self):
        d = ResourceDiff("pods", ResourceChangeKind.ADDED, None, "20")
        self.assertIn("added", str(d))
        self.assertIn("20", str(d))

    def test_removed_str(self):
        d = ResourceDiff("pods", ResourceChangeKind.REMOVED, "20", None)
        self.assertIn("removed", str(d))
        self.assertIn("20", str(d))

    def test_modified_str(self):
        d = ResourceDiff("memory", ResourceChangeKind.MODIFIED, "1Gi", "2Gi")
        self.assertIn("1Gi", str(d))
        self.assertIn("2Gi", str(d))
        self.assertIn("->", str(d))

    def test_unchanged_str(self):
        d = ResourceDiff("cpu", ResourceChangeKind.UNCHANGED, "1", "1")
        self.assertIn("unchanged", str(d))


if __name__ == "__main__":
    unittest.main()
