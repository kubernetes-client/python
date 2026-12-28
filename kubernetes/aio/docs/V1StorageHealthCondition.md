# V1StorageHealthCondition

StorageHealthCondition represents a health condition reported by a CSI driver for its storage backend on a node.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**access_mode** | **str** | accessMode is the access mode affected. Nil means all access modes are affected. | [optional]
**last_transition_time** | **datetime** | lastTransitionTime is when this condition first appeared at its current state. lastTransitionTime remains unchanged when only the message changes. | [optional]
**message** | **str** | message is a human-readable description. Maximum permitted length of a message is 1024 bytes. | [optional]
**reason** | **str** | reason is a brief CamelCase machine-parseable reason. Maximum permitted length of a reason is 256 bytes. |
**status** | **str** | status is the health status category. Possible values are: - \&quot;StorageHealthUnknown\&quot;: the driver reported an unknown health status, or a status Kubernetes does not recognize; the backend must not be considered healthy. - \&quot;StorageUnreachable\&quot;: the storage backend is unreachable. - \&quot;StorageDegraded\&quot;: the storage backend is functioning with reduced capability. - \&quot;StorageHealthy\&quot;: the storage backend is healthy as seen from this node.  Additional values may be introduced as the CSI specification evolves. Writers that do not recognize a status may classify it as StorageHealthUnknown. Readers that do not recognize a status must use it only for health reporting and observability. |
**volume_mode** | **str** | volumeMode is the volume mode affected. Nil means both are affected. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_storage_health_condition import V1StorageHealthCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1StorageHealthCondition from a JSON string
v1_storage_health_condition_instance = V1StorageHealthCondition.from_json(json)
# print the JSON string representation of the object
print(V1StorageHealthCondition.to_json())

# convert the object into a dict
v1_storage_health_condition_dict = v1_storage_health_condition_instance.to_dict()
# create an instance of V1StorageHealthCondition from a dict
v1_storage_health_condition_from_dict = V1StorageHealthCondition.from_dict(v1_storage_health_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
