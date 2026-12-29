# V1alpha3CompositePodGroupStatus

CompositePodGroupStatus represents information about the status of a composite pod group.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**conditions** | [**List[MetaV1Condition]**](MetaV1Condition.md) | conditions represent the latest observations of the CompositePodGroup&#39;s state.  Known condition types: - \&quot;CompositePodGroupInitiallyScheduled\&quot;: Indicates whether the overall scheduling requirement   for the subtree under this CompositePodGroup has been satisfied. Once this condition   transitions to True, it serves as a terminal state and will never revert to False,   even if pods are subsequently deleted and group constraints are no longer met. - \&quot;DisruptionTarget\&quot;: Indicates whether the CompositePodGroup is about to be terminated   due to disruption such as preemption.  Known reasons for the CompositePodGroupInitiallyScheduled condition: - \&quot;Scheduled\&quot;: All required child groups and pods under this CompositePodGroup have been successfully scheduled. - \&quot;Unschedulable\&quot;: The CompositePodGroup&#39;s subtree could not be placed, for example due to unmet   minGroupCount, placement constraints, or insufficient capacity for its child groups. - \&quot;SchedulerError\&quot;: The CompositePodGroup cannot be scheduled due to some internal error   that occurred during scheduling. - \&quot;CompositePodGroupError\&quot;: The CompositePodGroup cannot be scheduled due to an invalid group layout   detected during runtime validation. The &#x60;message&#x60; field details the specific layout violation (such as   a detected cycle, exceeding the maximum depth of 5, or referencing multiple distinct Workloads).  Known reasons for the DisruptionTarget condition: - \&quot;PreemptionByScheduler\&quot;: The CompositePodGroup was preempted by the scheduler to make room for   higher-priority CompositePodGroups, PodGroups or Pods. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1alpha3_composite_pod_group_status import V1alpha3CompositePodGroupStatus

# TODO update the JSON string below
json = "{}"
# create an instance of V1alpha3CompositePodGroupStatus from a JSON string
v1alpha3_composite_pod_group_status_instance = V1alpha3CompositePodGroupStatus.from_json(json)
# print the JSON string representation of the object
print(V1alpha3CompositePodGroupStatus.to_json())

# convert the object into a dict
v1alpha3_composite_pod_group_status_dict = v1alpha3_composite_pod_group_status_instance.to_dict()
# create an instance of V1alpha3CompositePodGroupStatus from a dict
v1alpha3_composite_pod_group_status_from_dict = V1alpha3CompositePodGroupStatus.from_dict(v1alpha3_composite_pod_group_status_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
