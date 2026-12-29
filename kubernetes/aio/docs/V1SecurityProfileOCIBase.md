# V1SecurityProfileOCIBase

SecurityProfileOCIBase specifies the base profile of an OCI security profile.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**localhost_profile** | **str** | localhostProfile indicates a base profile defined in a file on the node should be used. The profile must be preconfigured on the node to work. Must be a non-empty descending path, relative to the kubelet&#39;s configured seccomp profile location, of at most 4096 characters. Must be set if type is \&quot;Localhost\&quot;. Must NOT be set for any other type. | [optional]
**type** | **str** | type indicates which kind of base profile will be applied. Valid options are:  Localhost - a profile defined in a file on the node should be used. RuntimeDefault - the container runtime default profile should be used. |

## Example

```python
from kubernetes.aio.client.models.v1_security_profile_oci_base import V1SecurityProfileOCIBase

# TODO update the JSON string below
json = "{}"
# create an instance of V1SecurityProfileOCIBase from a JSON string
v1_security_profile_oci_base_instance = V1SecurityProfileOCIBase.from_json(json)
# print the JSON string representation of the object
print(V1SecurityProfileOCIBase.to_json())

# convert the object into a dict
v1_security_profile_oci_base_dict = v1_security_profile_oci_base_instance.to_dict()
# create an instance of V1SecurityProfileOCIBase from a dict
v1_security_profile_oci_base_from_dict = V1SecurityProfileOCIBase.from_dict(v1_security_profile_oci_base_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
