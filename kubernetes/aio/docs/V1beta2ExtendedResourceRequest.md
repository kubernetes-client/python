# V1beta2ExtendedResourceRequest

ExtendedResourceRequest defines fields which the scheduler copies onto the device request it synthesizes for an extended resource.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**capacity** | [**V1beta2CapacityRequirements**](V1beta2CapacityRequirements.md) |  | [optional]

## Example

```python
from kubernetes.aio.client.models.v1beta2_extended_resource_request import V1beta2ExtendedResourceRequest

# TODO update the JSON string below
json = "{}"
# create an instance of V1beta2ExtendedResourceRequest from a JSON string
v1beta2_extended_resource_request_instance = V1beta2ExtendedResourceRequest.from_json(json)
# print the JSON string representation of the object
print(V1beta2ExtendedResourceRequest.to_json())

# convert the object into a dict
v1beta2_extended_resource_request_dict = v1beta2_extended_resource_request_instance.to_dict()
# create an instance of V1beta2ExtendedResourceRequest from a dict
v1beta2_extended_resource_request_from_dict = V1beta2ExtendedResourceRequest.from_dict(v1beta2_extended_resource_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
