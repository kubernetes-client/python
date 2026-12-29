# V1NodeCondition

NodeCondition contains condition information for a node.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_heartbeat_time** | **datetime** | lastHeartbeatTime is the last time we got an update on a given condition. | [optional]
**last_transition_time** | **datetime** | lastTransitionTime is the last time the condition transit from one status to another. | [optional]
**message** | **str** | message is a human readable message indicating details about last transition. | [optional]
**reason** | **str** | reason is the (brief) reason for the condition&#39;s last transition. | [optional]
**status** | **str** | status is the status of the condition, one of True, False, Unknown. |
**type** | **str** | type is the type of node condition. |

## Example

```python
from kubernetes.aio.client.models.v1_node_condition import V1NodeCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1NodeCondition from a JSON string
v1_node_condition_instance = V1NodeCondition.from_json(json)
# print the JSON string representation of the object
print(V1NodeCondition.to_json())

# convert the object into a dict
v1_node_condition_dict = v1_node_condition_instance.to_dict()
# create an instance of V1NodeCondition from a dict
v1_node_condition_from_dict = V1NodeCondition.from_dict(v1_node_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
