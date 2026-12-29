# V1alpha3PodGroupStatus

PodGroupStatus represents information about the status of a pod group.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**conditions** | [**List[MetaV1Condition]**](MetaV1Condition.md) | conditions represent the latest observations of the PodGroup&#39;s state.  Known condition types: - \&quot;PodGroupInitiallyScheduled\&quot;: Indicates whether the scheduling requirement has been satisfied.   Once this condition transitions to True, it serves as a terminal state and will never revert to False,   even if pods are subsequently evicted and group constraints are no longer met. - \&quot;DisruptionTarget\&quot;: Indicates whether the PodGroup is about to be terminated   due to disruption such as preemption.  Known reasons for the PodGroupInitiallyScheduled condition: - \&quot;Scheduled\&quot;: All required pods in the PodGroup have been successfully scheduled. - \&quot;Unschedulable\&quot;: The PodGroup cannot be scheduled due to resource constraints,   affinity/anti-affinity rules, or insufficient capacity for the gang. - \&quot;SchedulerError\&quot;: The PodGroup cannot be scheduled due to some internal error   that happened during scheduling, for example due to nodeAffinity parsing errors. - \&quot;PodGroupError\&quot;: The PodGroup cannot be scheduled due to an invalid group configuration   detected during runtime validation (such as conflicting scheduler names, or priority/preemption policy conflicts).  Known reasons for the DisruptionTarget condition: - \&quot;PreemptionByScheduler\&quot;: The PodGroup was preempted by the scheduler to make room for   higher-priority CompositePodGroups, PodGroups or Pods. | [optional]
**resource_claim_statuses** | [**List[V1alpha3PodGroupResourceClaimStatus]**](V1alpha3PodGroupResourceClaimStatus.md) | resourceClaimStatuses is status of resource claims. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1alpha3_pod_group_status import V1alpha3PodGroupStatus

# TODO update the JSON string below
json = "{}"
# create an instance of V1alpha3PodGroupStatus from a JSON string
v1alpha3_pod_group_status_instance = V1alpha3PodGroupStatus.from_json(json)
# print the JSON string representation of the object
print(V1alpha3PodGroupStatus.to_json())

# convert the object into a dict
v1alpha3_pod_group_status_dict = v1alpha3_pod_group_status_instance.to_dict()
# create an instance of V1alpha3PodGroupStatus from a dict
v1alpha3_pod_group_status_from_dict = V1alpha3PodGroupStatus.from_dict(v1alpha3_pod_group_status_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
