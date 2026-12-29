# V1beta2CapacityRequestPolicy

CapacityRequestPolicy defines how requests consume device capacity and how devices consume counters.  It is used by DeviceCapacity.RequestPolicy and Counter.ConsumptionPolicy. For counter consumption, capacity means the available counter value, and a request means the device's required counter amount. Both use the same default selection, rounding and range arithmetic, including the DRAFractionalCapacityRange feature gate and the rules described by CapacityRequestPolicyRange.  Must not set more than one ValidRequestValues.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**default** | **str** | default specifies how much of this capacity is consumed by a request that does not contain an entry for it in DeviceRequest&#39;s Capacity. | [optional]
**valid_range** | [**V1beta2CapacityRequestPolicyRange**](V1beta2CapacityRequestPolicyRange.md) |  | [optional]
**valid_values** | **List[str]** | validValues defines a set of acceptable quantity values in consuming requests.  Must not contain more than 10 entries. Must be sorted in ascending order.  If this field is set, Default must be defined and it must be included in ValidValues list.  If the requested amount does not match any valid value but smaller than some valid values, the scheduler calculates the smallest valid value that is greater than or equal to the request. That is: min(ceil(requestedValue) ∈ validValues), where requestedValue ≤ max(validValues).  If the requested amount exceeds all valid values, the request violates the policy, and this device cannot be allocated. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_capacity_request_policy import V1beta2CapacityRequestPolicy

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2CapacityRequestPolicy from a JSON string
v1beta2_capacity_request_policy_instance = V1beta2CapacityRequestPolicy.from_json(json)
# print the JSON string representation of the object
print(V1beta2CapacityRequestPolicy.to_json())

# convert the object into a dict
v1beta2_capacity_request_policy_dict = v1beta2_capacity_request_policy_instance.to_dict()
# create an instance of V1beta2CapacityRequestPolicy from a dict
v1beta2_capacity_request_policy_from_dict = V1beta2CapacityRequestPolicy.from_dict(v1beta2_capacity_request_policy_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
