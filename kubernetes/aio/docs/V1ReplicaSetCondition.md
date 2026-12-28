# V1ReplicaSetCondition

ReplicaSetCondition describes the state of a replica set at a certain point.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_transition_time** | **datetime** | lastTransitionTime is the last time the condition transitioned from one status to another. | [optional]
**message** | **str** | message is a human readable string indicating details about the transition. | [optional]
**reason** | **str** | reason for the condition&#39;s last transition. | [optional]
**status** | **str** | status of the condition, one of True, False, Unknown. | [optional]
**type** | **str** | type of replica set condition. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_replica_set_condition import V1ReplicaSetCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1ReplicaSetCondition from a JSON string
v1_replica_set_condition_instance = V1ReplicaSetCondition.from_json(json)
# print the JSON string representation of the object
print(V1ReplicaSetCondition.to_json())

# convert the object into a dict
v1_replica_set_condition_dict = v1_replica_set_condition_instance.to_dict()
# create an instance of V1ReplicaSetCondition from a dict
v1_replica_set_condition_from_dict = V1ReplicaSetCondition.from_dict(v1_replica_set_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
