# V1PriorityLevelConfigurationCondition

PriorityLevelConfigurationCondition defines the condition of priority level.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_transition_time** | **datetime** | lastTransitionTime is the last time the condition transitioned from one status to another. | [optional]
**message** | **str** | message is a human-readable message indicating details about last transition. | [optional]
**reason** | **str** | reason is a unique, one-word, CamelCase reason for the condition&#39;s last transition. | [optional]
**status** | **str** | status is the status of the condition. Should be specified and set to one of True, False, Unknown. | [optional]
**type** | **str** | type is the type of the condition. Required. |

## Example

```python
from kubernetes.aio.client.models.v1_priority_level_configuration_condition import V1PriorityLevelConfigurationCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1PriorityLevelConfigurationCondition from a JSON string
v1_priority_level_configuration_condition_instance = V1PriorityLevelConfigurationCondition.from_json(json)
# print the JSON string representation of the object
print(V1PriorityLevelConfigurationCondition.to_json())

# convert the object into a dict
v1_priority_level_configuration_condition_dict = v1_priority_level_configuration_condition_instance.to_dict()
# create an instance of V1PriorityLevelConfigurationCondition from a dict
v1_priority_level_configuration_condition_from_dict = V1PriorityLevelConfigurationCondition.from_dict(v1_priority_level_configuration_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
