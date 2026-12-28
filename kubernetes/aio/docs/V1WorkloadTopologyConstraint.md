# V1WorkloadTopologyConstraint

WorkloadTopologyConstraint defines a topology constraint for a group of pods managed by a workload controller.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**key** | **str** | key specifies the key of the node label representing the topology domain. All pods within the PodGroup (or CompositePodGroup) must be colocated within the same domain instance. Different groups can land on different domain instances even if they derive from the same template. Nodes where this label is missing or has an empty value do not belong to any domain instance, so pods within the PodGroup/CompositePodGroup cannot be scheduled onto them. Examples: \&quot;topology.kubernetes.io/rack\&quot; |

## Example

```python
from kubernetes.aio.client.models.v1_workload_topology_constraint import V1WorkloadTopologyConstraint

# TODO update the JSON string below
json = "{}"
# create an instance of V1WorkloadTopologyConstraint from a JSON string
v1_workload_topology_constraint_instance = V1WorkloadTopologyConstraint.from_json(json)
# print the JSON string representation of the object
print(V1WorkloadTopologyConstraint.to_json())

# convert the object into a dict
v1_workload_topology_constraint_dict = v1_workload_topology_constraint_instance.to_dict()
# create an instance of V1WorkloadTopologyConstraint from a dict
v1_workload_topology_constraint_from_dict = V1WorkloadTopologyConstraint.from_dict(v1_workload_topology_constraint_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
