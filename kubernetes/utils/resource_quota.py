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

"""Compare ResourceQuota specs and resource lists.

Quantities are compared using parse_quantity so equivalent representations
such as "1000m" and "1" compare equal.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from kubernetes.utils.quantity import parse_quantity

if TYPE_CHECKING:
    from kubernetes import client
    from kubernetes.aio import client as aio_client


# ---------------------------------------------------------------------------
# Public data structures
# ---------------------------------------------------------------------------


class ResourceChangeKind(str, Enum):
    """The kind of change detected for a single resource entry."""

    ADDED = "added"
    REMOVED = "removed"
    MODIFIED = "modified"
    UNCHANGED = "unchanged"


@dataclass(frozen=True)
class ResourceDiff:
    """Describes a semantic difference for a single resource within a ResourceList.

    Attributes:
        resource: The resource name (e.g. ``"cpu"``, ``"memory"``, ``"pods"``).
        kind: The :class:`ResourceChangeKind` of the detected change.
        value_a: Raw quantity string from the first (baseline) ResourceList,
            or ``None`` when the resource was absent.
        value_b: Raw quantity string from the second (target) ResourceList,
            or ``None`` when the resource was absent.
    """

    resource: str
    kind: ResourceChangeKind
    value_a: str | None = None
    value_b: str | None = None

    def __str__(self) -> str:
        if self.kind == ResourceChangeKind.ADDED:
            return f"{self.resource}: added ({self.value_b})"
        if self.kind == ResourceChangeKind.REMOVED:
            return f"{self.resource}: removed ({self.value_a})"
        if self.kind == ResourceChangeKind.MODIFIED:
            return f"{self.resource}: {self.value_a} -> {self.value_b}"
        if self.value_a != self.value_b:
            return f"{self.resource}: unchanged ({self.value_a} = {self.value_b})"
        return f"{self.resource}: unchanged ({self.value_a})"


# ---------------------------------------------------------------------------
# Core comparison helpers
# ---------------------------------------------------------------------------


def get_resource_list_diff(
    resource_list_a: Mapping[str, str | int | float | Decimal] | None,
    resource_list_b: Mapping[str, str | int | float | Decimal] | None,
    *,
    include_unchanged: bool = False,
) -> list[ResourceDiff]:
    """Return semantic differences between two Kubernetes ResourceList dicts.

    A *ResourceList* is the ``dict[str, str]`` mapping found in
    ``ResourceQuota.spec.hard``, ``ResourceQuota.status.hard``, and
    ``ResourceQuota.status.used``.  Values are Kubernetes quantity strings
    such as ``"500m"``, ``"1Gi"``, or ``"10"``.

    Comparison is performed by :func:`~kubernetes.utils.quantity.parse_quantity`
    so that semantically equal values expressed in different units (e.g.
    ``"1"`` and ``"1000m"`` for CPU) are correctly treated as equal.

    Args:
        resource_list_a: Baseline ResourceList (treated as the *left* side),
            or ``None`` (treated as an empty mapping).
        resource_list_b: Target ResourceList (treated as the *right* side),
            or ``None`` (treated as an empty mapping).
        include_unchanged: When ``True``, resources that are semantically equal
            are also included in the output as
            :attr:`ResourceChangeKind.UNCHANGED` entries.  Defaults to
            ``False``.

    Returns:
        A list of :class:`ResourceDiff` objects, one per resource key that
        differs (or per key overall when *include_unchanged* is ``True``).
        The list is sorted alphabetically by resource name for deterministic
        output.

    Raises:
        ValueError: If any quantity string cannot be parsed.

    Example::

        from kubernetes.utils.resource_quota import get_resource_list_diff

        hard_a = {"cpu": "1000m", "memory": "1Gi", "pods": "10"}
        hard_b = {"cpu": "1",     "memory": "2Gi", "pods": "10"}

        diffs = get_resource_list_diff(hard_a, hard_b)
        # -> [ResourceDiff(resource="memory", kind=MODIFIED, value_a="1Gi", value_b="2Gi")]
        # "cpu" is omitted because 1000m == 1 (semantic equality).
    """
    resource_list_a = resource_list_a or {}
    resource_list_b = resource_list_b or {}

    all_keys = sorted(set(resource_list_a) | set(resource_list_b))
    diffs: list[ResourceDiff] = []

    for resource in all_keys:
        value_a = str(resource_list_a[resource]) if resource in resource_list_a else None
        value_b = str(resource_list_b[resource]) if resource in resource_list_b else None
        parsed_a = parse_quantity(value_a) if value_a is not None else None
        parsed_b = parse_quantity(value_b) if value_b is not None else None

        if parsed_a is None:
            kind = ResourceChangeKind.ADDED
        elif parsed_b is None:
            kind = ResourceChangeKind.REMOVED
        elif parsed_a != parsed_b:
            kind = ResourceChangeKind.MODIFIED
        elif include_unchanged:
            kind = ResourceChangeKind.UNCHANGED
        else:
            continue
        diffs.append(ResourceDiff(resource, kind, value_a, value_b))

    return diffs


def _selector_requirements(
    selector: client.V1ScopeSelector | aio_client.V1ScopeSelector | None,
) -> set[tuple[str, str, frozenset[str]]]:
    """Compare requirements and their values as unordered sets."""
    if selector is None:
        return set()
    return {
        (expr.scope_name, expr.operator, frozenset(expr.values or []))
        for expr in selector.match_expressions or []
    }


def resource_quotas_equal(
    quota_a: client.V1ResourceQuota | aio_client.V1ResourceQuota,
    quota_b: client.V1ResourceQuota | aio_client.V1ResourceQuota,
) -> bool:
    """Return whether two ResourceQuota specs are semantically equal.

    Hard limits are compared by quantity. The order of scopes, selector
    requirements and their values does not matter. Missing fields are
    equivalent to empty ones, including the spec and scope selector.

    Accepts both synchronous and asynchronous client models. Metadata
    and status are ignored.
    """
    spec_a = quota_a.spec
    spec_b = quota_b.spec

    hard_a = spec_a.hard if spec_a else None
    hard_b = spec_b.hard if spec_b else None
    if get_resource_list_diff(hard_a, hard_b):
        return False

    scopes_a = set(spec_a.scopes or []) if spec_a else set()
    scopes_b = set(spec_b.scopes or []) if spec_b else set()
    if scopes_a != scopes_b:
        return False

    selector_a = spec_a.scope_selector if spec_a else None
    selector_b = spec_b.scope_selector if spec_b else None
    return _selector_requirements(selector_a) == _selector_requirements(selector_b)
