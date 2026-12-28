# V1AttachedVolume

AttachedVolume describes a volume attached to a node

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**device_path** | **str** | devicePath represents the path where the attached volume is available on the node. On Linux nodes, this is the host block-device node (e.g. /dev/xvdX) that the kubelet uses to mount and format the volume. On Windows nodes there is no /dev device tree, so this carries the CSI VolumeID (the attach identity reported by the CSI driver) instead of a device path. |
**name** | **str** | name of the attached volume |

## Example

```python
from kubernetes.aio.client.models.v1_attached_volume import V1AttachedVolume

# TODO update the JSON string below
json = "{}"
# create an instance of V1AttachedVolume from a JSON string
v1_attached_volume_instance = V1AttachedVolume.from_json(json)
# print the JSON string representation of the object
print(V1AttachedVolume.to_json())

# convert the object into a dict
v1_attached_volume_dict = v1_attached_volume_instance.to_dict()
# create an instance of V1AttachedVolume from a dict
v1_attached_volume_from_dict = V1AttachedVolume.from_dict(v1_attached_volume_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
