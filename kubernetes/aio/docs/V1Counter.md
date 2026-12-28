# V1Counter

Counter describes a quantity that is available in a counter set.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**consumption_policy** | [**V1CapacityRequestPolicy**](V1CapacityRequestPolicy.md) |  | [optional]
**value** | **str** | value defines how much of a certain device counter is available. |

## Example

```python
from kubernetes.aio.client.models.v1_counter import V1Counter

# TODO update the JSON string below
json = "{}"
# create an instance of V1Counter from a JSON string
v1_counter_instance = V1Counter.from_json(json)
# print the JSON string representation of the object
print(V1Counter.to_json())

# convert the object into a dict
v1_counter_dict = v1_counter_instance.to_dict()
# create an instance of V1Counter from a dict
v1_counter_from_dict = V1Counter.from_dict(v1_counter_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
