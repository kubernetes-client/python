# V1ExtendedResourceRequest

ExtendedResourceRequest defines fields which the scheduler copies onto the device request it synthesizes for an extended resource.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**capacity** | [**V1CapacityRequirements**](V1CapacityRequirements.md) |  | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_extended_resource_request import V1ExtendedResourceRequest

# TODO update the JSON string below
json = "{}"
# create an instance of V1ExtendedResourceRequest from a JSON string
v1_extended_resource_request_instance = V1ExtendedResourceRequest.from_json(json)
# print the JSON string representation of the object
print(V1ExtendedResourceRequest.to_json())

# convert the object into a dict
v1_extended_resource_request_dict = v1_extended_resource_request_instance.to_dict()
# create an instance of V1ExtendedResourceRequest from a dict
v1_extended_resource_request_from_dict = V1ExtendedResourceRequest.from_dict(v1_extended_resource_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
