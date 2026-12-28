# V1beta2CounterSetConsumption

CounterSetConsumption records one allocation's resolved valueFrom consumption from one counter set. The containing DeviceRequestAllocationResult identifies the allocated device and its pool.  For example, two allocations sharing a device may consume 2Gi and 3Gi from a \"memory\" counter. Each result records only its own amount; together they consume 5Gi. Releasing the first allocation leaves 3Gi charged. If the device also consumes one fixed \"slots\" counter, that charge is accounted for separately from current ResourceSlices. With unchanged slice definitions, the fixed charge remains until the last non-admin allocation is released.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**counter_set** | **str** | counterSet identifies a counter set in the pool named by the containing allocation result. |
**counters** | **Dict[str, str]** | counters records this allocation&#39;s resolved quantity for each counter in the set. The map contains at most 32 counters; each quantity must be non-negative. |

## Example

```python
from kubernetes.aio.client.models.v1beta2_counter_set_consumption import V1beta2CounterSetConsumption

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2CounterSetConsumption from a JSON string
v1beta2_counter_set_consumption_instance = V1beta2CounterSetConsumption.from_json(json)
# print the JSON string representation of the object
print(V1beta2CounterSetConsumption.to_json())

# convert the object into a dict
v1beta2_counter_set_consumption_dict = v1beta2_counter_set_consumption_instance.to_dict()
# create an instance of V1beta2CounterSetConsumption from a dict
v1beta2_counter_set_consumption_from_dict = V1beta2CounterSetConsumption.from_dict(v1beta2_counter_set_consumption_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
