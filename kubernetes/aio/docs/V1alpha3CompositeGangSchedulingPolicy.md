# V1alpha3CompositeGangSchedulingPolicy

CompositeGangSchedulingPolicy indicates that the groups belonging to the composite group should be scheduled using all-or-nothing semantics.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**min_group_count** | **int** | minGroupCount is the minimum number of child groups that must be schedulable or scheduled at the same time for the scheduler to admit the entire group. It must be a positive integer. This field is mutable to support workload scaling.  Note that the scheduler operates on an eventually consistent model. Updates to minGroupCount may not be immediately reflected in scheduling decisions due to propagation delays. If minGroupCount is updated while a scheduling cycle is in progress for that group, the new value may not take effect until the next cycle. Moreover, minGroupCount is only enforced during scheduling, meaning that modifications to this field do not affect already-scheduled pods, applying only to those evaluated in future cycles. |

## Example

```python
from kubernetes.aio.client.models.v1alpha3_composite_gang_scheduling_policy import V1alpha3CompositeGangSchedulingPolicy

# TODO update the JSON string below
json = "{}"
# create an instance of V1alpha3CompositeGangSchedulingPolicy from a JSON string
v1alpha3_composite_gang_scheduling_policy_instance = V1alpha3CompositeGangSchedulingPolicy.from_json(json)
# print the JSON string representation of the object
print(V1alpha3CompositeGangSchedulingPolicy.to_json())

# convert the object into a dict
v1alpha3_composite_gang_scheduling_policy_dict = v1alpha3_composite_gang_scheduling_policy_instance.to_dict()
# create an instance of V1alpha3CompositeGangSchedulingPolicy from a dict
v1alpha3_composite_gang_scheduling_policy_from_dict = V1alpha3CompositeGangSchedulingPolicy.from_dict(v1alpha3_composite_gang_scheduling_policy_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
