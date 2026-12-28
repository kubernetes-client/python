# V1CgroupOptions

CgroupOptions defines options for cgroup filesystem access.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**mount_mode** | **str** | mountMode controls how the cgroup filesystem is mounted in the container. Valid values are \&quot;ReadOnly\&quot; and \&quot;ReadWrite\&quot;. If not specified, the container runtime&#39;s default mount mode is used. The kubelet refuses to create a container with an unrecognized value. \&quot;ReadOnly\&quot; cannot be set when the container&#39;s privileged field is true. \&quot;ReadWrite\&quot; cannot be set when spec.hostNetwork is true and spec.hostUsers is false. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_cgroup_options import V1CgroupOptions

# TODO update the JSON string below
json = "{}"
# create an instance of V1CgroupOptions from a JSON string
v1_cgroup_options_instance = V1CgroupOptions.from_json(json)
# print the JSON string representation of the object
print(V1CgroupOptions.to_json())

# convert the object into a dict
v1_cgroup_options_dict = v1_cgroup_options_instance.to_dict()
# create an instance of V1CgroupOptions from a dict
v1_cgroup_options_from_dict = V1CgroupOptions.from_dict(v1_cgroup_options_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
