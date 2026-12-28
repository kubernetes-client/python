# V1DeviceAttribute

DeviceAttribute must have exactly one field set.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**bool** | **bool** | bool is a true/false value. | [optional]
**bools** | **List[bool]** | bools is a non-empty list of true/false values.  This is a beta field and requires enabling the DRAListTypeAttributes feature gate (enabled by default). | [optional]
**int** | **int** | int is a number. | [optional]
**ints** | **List[int]** | ints is a non-empty list of numbers.  This is a beta field and requires enabling the DRAListTypeAttributes feature gate (enabled by default). | [optional]
**string** | **str** | string is a string. Must not be longer than 64 characters. | [optional]
**strings** | **List[str]** | strings is a non-empty list of strings. Each string must not be longer than 64 characters.  This is a beta field and requires enabling the DRAListTypeAttributes feature gate (enabled by default). | [optional]
**version** | **str** | version is a semantic version according to semver.org spec 2.0.0. Must not be longer than 64 characters. | [optional]
**versions** | **List[str]** | versions is a non-empty list of semantic versions according to semver.org spec 2.0.0. Each version string must not be longer than 64 characters.  This is a beta field and requires enabling the DRAListTypeAttributes feature gate (enabled by default). | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_device_attribute import V1DeviceAttribute

# TODO update the JSON string below
json = "{}"
# create an instance of V1DeviceAttribute from a JSON string
v1_device_attribute_instance = V1DeviceAttribute.from_json(json)
# print the JSON string representation of the object
print(V1DeviceAttribute.to_json())

# convert the object into a dict
v1_device_attribute_dict = v1_device_attribute_instance.to_dict()
# create an instance of V1DeviceAttribute from a dict
v1_device_attribute_from_dict = V1DeviceAttribute.from_dict(v1_device_attribute_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
