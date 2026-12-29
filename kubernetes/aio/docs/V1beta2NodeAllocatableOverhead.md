# V1beta2NodeAllocatableOverhead

NodeAllocatableOverhead defines auxiliary resource overheads incurred when allocating a device. Overheads can be specified as a fixed cost per pod referencing the claim, a variable cost per container reference, or both. The scheduler records the overhead in the pod's `status.extraNodeAllocatableResources`, as described for perContainer.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**per_container** | **str** | perContainer is applied per container reference to the claim. This models overhead scaling linearly with the number of containers actively using the device. When both PerPod and PerContainer are specified, the total overhead allocated for each pod referencing the claim is computed as: Quantity &#x3D; PerPod + (PerContainer * NumReferences) The scheduler records this overhead in the pod&#39;s &#x60;status.extraNodeAllocatableResources&#x60;: - The pod level entry (requests and limits) gets PerPod + (PerContainer * NumReferences).   PerContainer of a non-restartable init container counts towards the pod&#39;s peak resource   calculation (see Pod &#x60;spec.initContainers&#x60;), not for the pod&#39;s entire duration. - The container entry of each referencing container gets PerContainer in its requests,   and PerPod + PerContainer in its limits. This allows any single container to use the pod level overhead, while the pod level entry caps the total usage to account for PerPod exactly once. | [optional]
**per_pod** | **str** | perPod is overhead applied once per pod referencing the claim on this node. This is a flat overhead incurred for every pod referencing the claim. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_node_allocatable_overhead import V1beta2NodeAllocatableOverhead

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2NodeAllocatableOverhead from a JSON string
v1beta2_node_allocatable_overhead_instance = V1beta2NodeAllocatableOverhead.from_json(json)
# print the JSON string representation of the object
print(V1beta2NodeAllocatableOverhead.to_json())

# convert the object into a dict
v1beta2_node_allocatable_overhead_dict = v1beta2_node_allocatable_overhead_instance.to_dict()
# create an instance of V1beta2NodeAllocatableOverhead from a dict
v1beta2_node_allocatable_overhead_from_dict = V1beta2NodeAllocatableOverhead.from_dict(v1beta2_node_allocatable_overhead_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
