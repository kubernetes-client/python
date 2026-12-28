# V1CounterRequirement

CounterRequirement describes how much of a counter a device consumes.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**value** | **str** | value defines the statically consumed amount.  Exactly one of value or valueFrom must be specified. | [optional]
**value_from** | [**V1CounterValueFrom**](V1CounterValueFrom.md) |  | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_counter_requirement import V1CounterRequirement

# TODO update the JSON string below
json = "{}"
# create an instance of V1CounterRequirement from a JSON string
v1_counter_requirement_instance = V1CounterRequirement.from_json(json)
# print the JSON string representation of the object
print(V1CounterRequirement.to_json())

# convert the object into a dict
v1_counter_requirement_dict = v1_counter_requirement_instance.to_dict()
# create an instance of V1CounterRequirement from a dict
v1_counter_requirement_from_dict = V1CounterRequirement.from_dict(v1_counter_requirement_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
