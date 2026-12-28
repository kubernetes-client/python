# V1beta2ExactDeviceRequest

ExactDeviceRequest is a request for one or more identical devices.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**admin_access** | **bool** | adminAccess indicates that this is a claim for administrative access to the device(s). Claims with AdminAccess are expected to be used for monitoring or other management services for a device.  They ignore all ordinary claims to the device with respect to access modes and any resource allocations.  This is an alpha field and requires enabling the DRAAdminAccess feature gate. Admin access is disabled if this field is unset or set to false, otherwise it is enabled. | [optional]
**allocation_mode** | **str** | allocationMode and its related fields define how devices are allocated to satisfy this request. Supported values are:  - ExactCount: This request is for a specific number of devices.   This is the default. The exact number is provided in the   count field.  - All: This request is for all of the matching devices in a pool.   At least one device must exist on the node for the allocation to succeed.   Allocation will fail if some devices are already allocated,   unless adminAccess is requested.  If AllocationMode is not specified, the default mode is ExactCount. If the mode is ExactCount and count is not specified, the default count is one. Any other requests must specify this field.  More modes may get added in the future. Clients must refuse to handle requests with unknown modes. | [optional]
**capacity** | [**V1beta2CapacityRequirements**](V1beta2CapacityRequirements.md) |  | [optional]
**count** | **int** | count is used only when the count mode is \&quot;ExactCount\&quot;. Must be greater than zero. If AllocationMode is ExactCount and this field is not specified, the default is one. | [optional]
**derived_attributes** | [**List[V1beta2DeviceDerivedAttribute]**](V1beta2DeviceDerivedAttribute.md) | derivedAttributes defines a set of virtual attributes computed via CEL expressions for each candidate device. These virtual attributes can be referenced in &#x60;.devices.constraints&#x60; to align and match different devices (e.g., co-allocating a GPU and a NIC on the same NUMA node) even if their drivers publish different attributes. Derived attributes are not available via &#x60;device.attributes&#x60; in the CEL environment when evaluating selector expressions.  Derived attributes allow you to extract, transform, or normalize topology information (such as extracting a NUMA index from a complex topology string or renaming a vendor-specific attribute) into a common virtual attribute name at scheduling time. The scheduler then evaluates these virtual attributes exactly like static attributes when matching constraints.  Every derived attribute defined in this list must be referenced by at least one MatchAttribute or DistinctAttribute constraint in the &#x60;.devices.constraints&#x60; list.  The maximum number of derived attributes is 32.  This is an alpha field and requires enabling the DRADerivedAttributes feature gate. | [optional]
**device_class_name** | **str** | deviceClassName references a specific DeviceClass, which can define additional configuration and selectors to be inherited by this request.  A DeviceClassName is required.  Administrators may use this to restrict which devices may get requested by only installing classes with selectors for permitted devices. If users are free to request anything without restrictions, then administrators can create an empty DeviceClass for users to reference. |
**selectors** | [**List[V1beta2DeviceSelector]**](V1beta2DeviceSelector.md) | selectors define criteria which must be satisfied by a specific device in order for that device to be considered for this request. All selectors must be satisfied for a device to be considered. | [optional]
**tolerations** | [**List[V1beta2DeviceToleration]**](V1beta2DeviceToleration.md) | tolerations if specified, the request&#39;s tolerations.  Tolerations for NoSchedule are required to allocate a device which has a taint with that effect. The same applies to NoExecute.  In addition, should any of the allocated devices get tainted with NoExecute after allocation and that effect is not tolerated, then all pods consuming the ResourceClaim get deleted to evict them. The scheduler will not let new pods reserve the claim while it has these tainted devices. Once all pods are evicted, the claim will get deallocated.  The maximum number of tolerations is 16.  This is a beta field and requires enabling the DRADeviceTaints feature gate. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_exact_device_request import V1beta2ExactDeviceRequest

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2ExactDeviceRequest from a JSON string
v1beta2_exact_device_request_instance = V1beta2ExactDeviceRequest.from_json(json)
# print the JSON string representation of the object
print(V1beta2ExactDeviceRequest.to_json())

# convert the object into a dict
v1beta2_exact_device_request_dict = v1beta2_exact_device_request_instance.to_dict()
# create an instance of V1beta2ExactDeviceRequest from a dict
v1beta2_exact_device_request_from_dict = V1beta2ExactDeviceRequest.from_dict(v1beta2_exact_device_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
