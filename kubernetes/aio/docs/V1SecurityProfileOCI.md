# V1SecurityProfileOCI

SecurityProfileOCI references a security profile stored as an artifact in an OCI registry, with an optional base profile.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**base_profile** | [**V1SecurityProfileOCIBase**](V1SecurityProfileOCIBase.md) |  | [optional]
**ref** | **str** | ref is the OCI reference of the profile. It must be a digest-pinned reference in canonical form, registry/repository@&lt;algorithm&gt;:&lt;digest&gt;, with the registry spelled out (for example docker.io/library/profile, not profile or docker.io/profile). Tags are rejected. The digest algorithm must be sha256, sha384, or sha512. The maximum length is 1024 characters. Pull secrets are assembled in the same way as for the container image by looking up node credentials, service account image pull secrets, and pod spec image pull secrets. |

## Example

```python
from kubernetes.aio.client.models.v1_security_profile_oci import V1SecurityProfileOCI

# TODO update the JSON string below
json = "{}"
# create an instance of V1SecurityProfileOCI from a JSON string
v1_security_profile_oci_instance = V1SecurityProfileOCI.from_json(json)
# print the JSON string representation of the object
print(V1SecurityProfileOCI.to_json())

# convert the object into a dict
v1_security_profile_oci_dict = v1_security_profile_oci_instance.to_dict()
# create an instance of V1SecurityProfileOCI from a dict
v1_security_profile_oci_from_dict = V1SecurityProfileOCI.from_dict(v1_security_profile_oci_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
