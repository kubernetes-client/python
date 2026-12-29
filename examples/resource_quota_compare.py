#!/usr/bin/env python3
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

"""Compare ResourceQuota limits and specs offline or against a cluster.

Run the offline examples with::

    python examples/resource_quota_compare.py

To also compare a desired spec with an existing quota using kubeconfig::

    python examples/resource_quota_compare.py --quota team-quota --namespace team-ns
"""

import argparse

from kubernetes import client, config
from kubernetes.utils import get_resource_list_diff, resource_quotas_equal


def print_diffs(diffs) -> None:
    for diff in diffs:
        print(f"  {diff}")


def demo_static_comparison() -> None:
    """Compare two ResourceLists offline to illustrate unit normalisation."""
    print("Offline ResourceList comparison")
    baseline = {"cpu": "1", "memory": "1Gi", "pods": "10"}
    target = {"cpu": "1000m", "memory": "1073741824", "pods": "20"}

    print("Differences:")
    print_diffs(get_resource_list_diff(baseline, target))
    print("All resources:")
    print_diffs(get_resource_list_diff(baseline, target, include_unchanged=True))


def desired_quota() -> client.V1ResourceQuota:
    return client.V1ResourceQuota(
        spec=client.V1ResourceQuotaSpec(hard={"cpu": "1", "memory": "1Gi"})
    )


def demo_equality_guard() -> None:
    """Check whether a reconciler would need to update the quota."""
    print("Offline ResourceQuota comparison")
    current = client.V1ResourceQuota(
        spec=client.V1ResourceQuotaSpec(hard={"cpu": "1000m", "memory": "1073741824"})
    )
    desired = desired_quota()
    if resource_quotas_equal(current, desired):
        print("  Specs are equivalent. No update needed.")

    desired.spec.hard["memory"] = "2Gi"
    if not resource_quotas_equal(current, desired):
        print("  After increasing the desired memory limit:")
        print_diffs(get_resource_list_diff(current.spec.hard, desired.spec.hard))


def demo_cluster_comparison(name: str, namespace: str) -> None:
    """Compare a live ResourceQuota with the desired spec."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()

    with client.ApiClient() as api_client:
        current = client.CoreV1Api(api_client).read_namespaced_resource_quota(
            name=name, namespace=namespace
        )
    if resource_quotas_equal(current, desired_quota()):
        print(f"{namespace}/{name} matches the desired spec.")
    else:
        print(f"{namespace}/{name} differs from the desired spec.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quota", help="Name of a live ResourceQuota to compare")
    parser.add_argument("--namespace", default="default")
    args = parser.parse_args()

    demo_static_comparison()
    demo_equality_guard()
    if args.quota:
        demo_cluster_comparison(args.quota, args.namespace)


if __name__ == "__main__":
    main()
