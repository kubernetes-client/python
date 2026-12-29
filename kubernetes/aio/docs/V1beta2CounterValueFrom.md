# V1beta2CounterValueFrom

CounterValueFrom looks up the requested capacity value in a ResourceClaim via the capacity name.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**capacity_name** | **str** | capacityName is the name of a capacity that can be requested in a ResourceClaim. The counter value then defines a capacity that is shared between devices, in contrast to the per-device capacity defined in the device&#39;s capacity map. Typically a capacity is either shared or per-device, but it is also valid to use the same capacity name in both places. Requests then need to be satisfied by both.  If this name has no domain prefix, the driver name from the ResourceSlice is used as the domain when matching against capacity requests. |

## Example

```python
from kubernetes.aio.client.models.v1beta2_counter_value_from import V1beta2CounterValueFrom

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2CounterValueFrom from a JSON string
v1beta2_counter_value_from_instance = V1beta2CounterValueFrom.from_json(json)
# print the JSON string representation of the object
print(V1beta2CounterValueFrom.to_json())

# convert the object into a dict
v1beta2_counter_value_from_dict = v1beta2_counter_value_from_instance.to_dict()
# create an instance of V1beta2CounterValueFrom from a dict
v1beta2_counter_value_from_from_dict = V1beta2CounterValueFrom.from_dict(v1beta2_counter_value_from_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
