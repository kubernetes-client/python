# V1beta2CounterRequirement

CounterRequirement describes how much of a counter a device consumes.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**value** | **str** | value defines the statically consumed amount.  Exactly one of value or valueFrom must be specified. | [optional]
**value_from** | [**V1beta2CounterValueFrom**](V1beta2CounterValueFrom.md) |  | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_counter_requirement import V1beta2CounterRequirement

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2CounterRequirement from a JSON string
v1beta2_counter_requirement_instance = V1beta2CounterRequirement.from_json(json)
# print the JSON string representation of the object
print(V1beta2CounterRequirement.to_json())

# convert the object into a dict
v1beta2_counter_requirement_dict = v1beta2_counter_requirement_instance.to_dict()
# create an instance of V1beta2CounterRequirement from a dict
v1beta2_counter_requirement_from_dict = V1beta2CounterRequirement.from_dict(v1beta2_counter_requirement_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
