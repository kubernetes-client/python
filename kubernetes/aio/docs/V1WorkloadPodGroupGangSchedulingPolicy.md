# V1WorkloadPodGroupGangSchedulingPolicy

WorkloadPodGroupGangSchedulingPolicy defines the parameters for gang (all-or-nothing) scheduling.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**min_count** | **int** | minCount is the minimum number of pods that must be scheduled at the same time for the scheduler to admit the entire group. This field is optional. If it is not specified, the controller should inject a context-specific sane default (e.g., parallelism for a Job). If set, it must be a positive integer. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_workload_pod_group_gang_scheduling_policy import V1WorkloadPodGroupGangSchedulingPolicy

# TODO update the JSON string below
json = "{}"
# create an instance of V1WorkloadPodGroupGangSchedulingPolicy from a JSON string
v1_workload_pod_group_gang_scheduling_policy_instance = V1WorkloadPodGroupGangSchedulingPolicy.from_json(json)
# print the JSON string representation of the object
print(V1WorkloadPodGroupGangSchedulingPolicy.to_json())

# convert the object into a dict
v1_workload_pod_group_gang_scheduling_policy_dict = v1_workload_pod_group_gang_scheduling_policy_instance.to_dict()
# create an instance of V1WorkloadPodGroupGangSchedulingPolicy from a dict
v1_workload_pod_group_gang_scheduling_policy_from_dict = V1WorkloadPodGroupGangSchedulingPolicy.from_dict(v1_workload_pod_group_gang_scheduling_policy_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
