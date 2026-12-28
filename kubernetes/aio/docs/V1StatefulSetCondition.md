# V1StatefulSetCondition

StatefulSetCondition describes the state of a statefulset at a certain point.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_transition_time** | **datetime** | lastTransitionTime is the last time the condition transitioned from one status to another. | [optional]
**message** | **str** | message is a human readable string indicating details about the transition. | [optional]
**reason** | **str** | reason for the condition&#39;s last transition. | [optional]
**status** | **str** | status of the condition, one of True, False, Unknown. | [optional]
**type** | **str** | type of statefulset condition. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_stateful_set_condition import V1StatefulSetCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1StatefulSetCondition from a JSON string
v1_stateful_set_condition_instance = V1StatefulSetCondition.from_json(json)
# print the JSON string representation of the object
print(V1StatefulSetCondition.to_json())

# convert the object into a dict
v1_stateful_set_condition_dict = v1_stateful_set_condition_instance.to_dict()
# create an instance of V1StatefulSetCondition from a dict
v1_stateful_set_condition_from_dict = V1StatefulSetCondition.from_dict(v1_stateful_set_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
