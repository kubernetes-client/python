# V1beta2CapacityRequirements

CapacityRequirements defines the capacity requirements for a specific device request.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**requests** | **Dict[str, str]** | requests represent individual device capacity requests for distinct resources. Each requested name must be defined as a device capacity and/or a shared capacity (referenced by a device through consumesCounters).  For a per-device capacity, this value is used as an additional filtering condition against the available capacity on the device. This is semantically equivalent to a CEL selector with &#x60;device.capacity[&lt;domain&gt;].&lt;name&gt;.compareTo(quantity(&lt;request quantity&gt;)) &gt;&#x3D; 0&#x60;. For example, device.capacity[&#39;test-driver.cdi.k8s.io&#39;].counters.compareTo(quantity(&#39;2&#39;)) &gt;&#x3D; 0.  With DRASharedConsumableCapacity enabled, a requested capacity may be provided as a shared capacity instead of a per-device capacity. If it is defined as both, the request must be satisfied by both independently.  The domain prefix can be omitted, in which case it defaults to the driver of the device under evaluation. For example, \&quot;bandwidth: 1Gi\&quot; is equivalent to \&quot;&lt;driver&gt;/bandwidth: 1Gi\&quot; for a device published by driver \&quot;&lt;driver&gt;\&quot;, regardless of which other, differently-domained \&quot;bandwidth\&quot; capacities that device might also have. To request one of those, the domain must be given explicitly, for example \&quot;example.com/bandwidth\&quot;. Requesting the same driver capacity with and without the driver name as domain, for example \&quot;bandwidth: 1Gi\&quot; and \&quot;&lt;driver&gt;/bandwidth: 2Gi\&quot;, is ambiguous and causes scheduling to fail with an error. For the sake of consistency there&#39;s no exception for such a conflict where the value is the same - that is still an error.  When a requestPolicy is defined, the requested amount is adjusted upward to the nearest valid value based on the policy. If the requested amount cannot be adjusted to a valid value—because it exceeds what the requestPolicy allows— the device is considered ineligible for allocation.  For any capacity that is not explicitly requested: - If no requestPolicy is set, the default consumed capacity is equal to the full device capacity   (i.e., the whole device is claimed). - If a requestPolicy is set, the default consumed capacity is determined according to that policy.  If the device allows multiple allocation, the aggregated amount across all requests must not exceed the capacity value. The consumed capacity, which may be adjusted based on the requestPolicy if defined, is recorded in the resource claim’s status.devices[*].consumedCapacity field.  Requests may have at most 32 entries. The values must not be negative. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_capacity_requirements import V1beta2CapacityRequirements

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2CapacityRequirements from a JSON string
v1beta2_capacity_requirements_instance = V1beta2CapacityRequirements.from_json(json)
# print the JSON string representation of the object
print(V1beta2CapacityRequirements.to_json())

# convert the object into a dict
v1beta2_capacity_requirements_dict = v1beta2_capacity_requirements_instance.to_dict()
# create an instance of V1beta2CapacityRequirements from a dict
v1beta2_capacity_requirements_from_dict = V1beta2CapacityRequirements.from_dict(v1beta2_capacity_requirements_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
