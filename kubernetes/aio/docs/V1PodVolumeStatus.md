# V1PodVolumeStatus

PodVolumeStatus represents the status of an individual volume used by a pod.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**health_status** | [**V1VolumeHealthStatus**](V1VolumeHealthStatus.md) |  | [optional]
**host_phase** | **str** | hostPhase represents the host-level preparation phase of the volume: Pending, HostMounted, Unmounting. Currently populated only for node-local ephemeral volume types supported for dynamic updates (configMap, secret, projected, emptyDir, and image). This is an alpha field and requires enabling the DynamicNodeLocalEphemeralVolumes feature gate. | [optional]
**name** | **str** | name matches an entry in pod.spec.volumes, or the name of a dynamically removed volume that is still unmounting on the node. |

## Example

```python
from kubernetes.aio.client.models.v1_pod_volume_status import V1PodVolumeStatus

# TODO update the JSON string below
json = "{}"
# create an instance of V1PodVolumeStatus from a JSON string
v1_pod_volume_status_instance = V1PodVolumeStatus.from_json(json)
# print the JSON string representation of the object
print(V1PodVolumeStatus.to_json())

# convert the object into a dict
v1_pod_volume_status_dict = v1_pod_volume_status_instance.to_dict()
# create an instance of V1PodVolumeStatus from a dict
v1_pod_volume_status_from_dict = V1PodVolumeStatus.from_dict(v1_pod_volume_status_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
