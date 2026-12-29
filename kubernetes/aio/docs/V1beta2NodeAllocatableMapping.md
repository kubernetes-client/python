# V1beta2NodeAllocatableMapping

NodeAllocatableMapping defines how a DRA allocation directly translates into a node allocatable resource quantity. The mapping can be derived from either the count of allocated devices (via deviceMultiplier) or the specific capacity consumed (via capacityKey and capacityMultiplier). These options are mutually exclusive. The scheduler records the mapped quantity in the pod's `status.extraNodeAllocatableResources`: once in the requests and limits of the pod level entry, and in the limits of the container entry of each container referencing the claim, so that each of these containers can use all of it while the pod level entry caps their total usage.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**capacity_key** | **str** | capacityKey references a capacity name defined as a key in the &#x60;spec.devices[*].capacity&#x60; map. When this field is set, the value associated with this key in the &#x60;status.allocation.devices.results[*].consumedCapacity&#x60; map (for a specific claim allocation) determines the base quantity for the node allocatable resource. &#x60;capacityMultiplier&#x60; must also be set and is multiplied with the base quantity.  For example, if &#x60;spec.devices[*].capacity&#x60; has an entry \&quot;dra.example.com/memory\&quot;: \&quot;128Gi\&quot;, and this field is set to \&quot;dra.example.com/memory\&quot;, then for a claim allocation that consumes { \&quot;dra.example.com/memory\&quot;: \&quot;4Gi\&quot; } the base quantity for the node allocatable resource mapping will be \&quot;4Gi\&quot;. The final node allocatable resource amount is &#x60;consumedCapacity[capacityKey]&#x60; * &#x60;capacityMultiplier&#x60;.  In this example, \&quot;dra.example.com/memory\&quot; is a fictional standardized capacity name. For driver-specific capacities the driver name can be omitted. As defined for consumedCapacity, the capacity consumption may be recorded there with or without the driver name. | [optional]
**capacity_multiplier** | **str** | capacityMultiplier is used as a multiplier for the allocated capacity consumed. It is only valid if &#x60;capacityKey&#x60; is set. The final node allocatable resource amount is &#x60;consumedCapacity[capacityKey]&#x60; * &#x60;capacityMultiplier&#x60;. For example, if a Device&#39;s capacity \&quot;dra.example.com/cores\&quot; is consumed, and each \&quot;core\&quot; provides 2 \&quot;cpu\&quot;s, the mapping would be: {ResourceName: \&quot;cpu\&quot;, capacityKey: \&quot;dra.example.com/cores\&quot;, capacityMultiplier: \&quot;2\&quot;}. If a claim consumes 8 \&quot;dra.example.com/cores\&quot;, the CPU footprint is 8 * 2 &#x3D; 16. | [optional]
**device_multiplier** | **str** | deviceMultiplier is used as a multiplier for the allocated device count in the claim. The final node allocatable resource amount is &#x60;deviceCount&#x60; * &#x60;deviceMultiplier&#x60;. For example, a DRA driver representing each cache complex (CCX) as a device would have {ResourceName: \&quot;cpu\&quot;, deviceMultiplier: \&quot;8\&quot;} in its &#x60;nodeAllocatableResources&#x60;. If 2 devices (CCX) are allocated to the claim, 2 * 8 &#x3D; 16 CPUs would be considered as allocated. It is only valid when &#x60;capacityKey&#x60; and &#x60;capacityMultiplier&#x60; are not set. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_node_allocatable_mapping import V1beta2NodeAllocatableMapping

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2NodeAllocatableMapping from a JSON string
v1beta2_node_allocatable_mapping_instance = V1beta2NodeAllocatableMapping.from_json(json)
# print the JSON string representation of the object
print(V1beta2NodeAllocatableMapping.to_json())

# convert the object into a dict
v1beta2_node_allocatable_mapping_dict = v1beta2_node_allocatable_mapping_instance.to_dict()
# create an instance of V1beta2NodeAllocatableMapping from a dict
v1beta2_node_allocatable_mapping_from_dict = V1beta2NodeAllocatableMapping.from_dict(v1beta2_node_allocatable_mapping_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
