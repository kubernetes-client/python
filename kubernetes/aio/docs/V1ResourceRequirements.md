# V1ResourceRequirements

ResourceRequirements describes the compute resource requirements.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**claims** | [**List[CoreV1ResourceClaim]**](CoreV1ResourceClaim.md) | claims lists the names of resources, defined in spec.resourceClaims, that are used by this container.  This field is immutable. It can only be set for containers. | [optional]
**limits** | **Dict[str, str]** | limits describes the maximum amount of compute resources allowed. For kubelet cgroup enforcement: - cpu and memory: a limit of 0 is treated the same as an unspecified limit. If   neither the container nor the pod specifies a limit, the resource is not limited. - hugepages: an unspecified limit is treated the same as a limit of 0. More details: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/ | [optional]
**requests** | **Dict[str, str]** | requests describes the minimum amount of compute resources required. If Requests is omitted for a container, it defaults to Limits if that is explicitly specified, otherwise to an implementation-defined value. Requests cannot exceed Limits. More info: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/ | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_resource_requirements import V1ResourceRequirements

# TODO update the JSON string below
json = "{}"
# create an instance of V1ResourceRequirements from a JSON string
v1_resource_requirements_instance = V1ResourceRequirements.from_json(json)
# print the JSON string representation of the object
print(V1ResourceRequirements.to_json())

# convert the object into a dict
v1_resource_requirements_dict = v1_resource_requirements_instance.to_dict()
# create an instance of V1ResourceRequirements from a dict
v1_resource_requirements_from_dict = V1ResourceRequirements.from_dict(v1_resource_requirements_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
