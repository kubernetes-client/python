# V1Taint

The node this Taint is attached to has the \"effect\" on any pod that does not tolerate the Taint.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**effect** | **str** | effect is the effect of the taint on pods that do not tolerate the taint. Required. Valid effects are NoSchedule, PreferNoSchedule and NoExecute. |
**key** | **str** | key is the taint key to be applied to a node. Required. The taint key to be applied to a node. |
**time_added** | **datetime** | timeAdded represents the time at which the taint was added. | [optional]
**value** | **str** | value is the taint value corresponding to the taint key. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_taint import V1Taint

# TODO update the JSON string below
json = "{}"
# create an instance of V1Taint from a JSON string
v1_taint_instance = V1Taint.from_json(json)
# print the JSON string representation of the object
print(V1Taint.to_json())

# convert the object into a dict
v1_taint_dict = v1_taint_instance.to_dict()
# create an instance of V1Taint from a dict
v1_taint_from_dict = V1Taint.from_dict(v1_taint_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
