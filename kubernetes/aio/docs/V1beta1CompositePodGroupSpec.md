# V1beta1CompositePodGroupSpec

CompositePodGroupSpec defines the desired state of CompositePodGroup.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**disruption_mode** | [**V1beta1CompositeDisruptionMode**](V1beta1CompositeDisruptionMode.md) |  | [optional]
**parent_composite_pod_group_name** | **str** | parentCompositePodGroupName contains the name of the parent composite pod group within the same namespace as this composite pod group. It must be a DNS name. If it&#39;s nil, then this composite pod group is a root of a workload&#39;s hierarchy. This field is immutable. | [optional]
**preemption_policy** | **str** | preemptionPolicy is the Policy for preempting pods/podgroups with lower priority. One of Never, PreemptLowerPriority. Defaults to PreemptLowerPriority if unset. When Priority Admission Controller is enabled, it populates this field from PriorityClassName, and defaults to PreemptLowerPriority if value is unset in PriorityClass. This field is immutable. | [optional]
**priority** | **int** | priority is the value of priority of this composite pod group. Various system components use this field to find the priority of the composite pod group. When Priority Admission Controller is enabled, it prevents users from setting this field. The admission controller populates this field from PriorityClassName. The higher the value, the higher the priority. This field is immutable. | [optional]
**priority_class_name** | **str** | priorityClassName defines the priority that should be considered when scheduling this CompositePodGroup. Controllers are expected to fill this field by copying it from a CompositePodGroupTemplate. If left unspecified, it is validated and resolved similarly to the PriorityClassName field in Pods (i.e. if no priority class is specified, admission control can set this to the global default priority class if it exists. Otherwise, the composite pod group&#39;s priority will be zero). This field is immutable. | [optional]
**scheduling_constraints** | [**V1beta1CompositePodGroupSchedulingConstraints**](V1beta1CompositePodGroupSchedulingConstraints.md) |  | [optional]
**scheduling_policy** | [**V1beta1CompositePodGroupSchedulingPolicy**](V1beta1CompositePodGroupSchedulingPolicy.md) |  |
**workload_ref** | [**V1beta1WorkloadReference**](V1beta1WorkloadReference.md) |  |

## Example

```python
from kubernetes.aio.client.models.v1beta1_composite_pod_group_spec import V1beta1CompositePodGroupSpec

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta1CompositePodGroupSpec from a JSON string
v1beta1_composite_pod_group_spec_instance = V1beta1CompositePodGroupSpec.from_json(json)
# print the JSON string representation of the object
print(V1beta1CompositePodGroupSpec.to_json())

# convert the object into a dict
v1beta1_composite_pod_group_spec_dict = v1beta1_composite_pod_group_spec_instance.to_dict()
# create an instance of V1beta1CompositePodGroupSpec from a dict
v1beta1_composite_pod_group_spec_from_dict = V1beta1CompositePodGroupSpec.from_dict(v1beta1_composite_pod_group_spec_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
