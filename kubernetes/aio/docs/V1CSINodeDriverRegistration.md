# V1CSINodeDriverRegistration

CSINodeDriverRegistration holds the node ID of a CSI driver whose topology and volume attachment limit are reported by the CSI controller.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**name** | **str** | name is the name of the CSI driver. This MUST be the same name returned by the CSI GetPluginInfo() call for that driver. This field is required. |
**node_id** | **str** | nodeID is the ID of the node from the driver&#39;s point of view, as returned by the driver&#39;s NodeGetInfo call. This field is required. |

## Example

```python
from kubernetes.aio.client.models.v1_csi_node_driver_registration import V1CSINodeDriverRegistration

# TODO update the JSON string below
json = "{}"
# create an instance of V1CSINodeDriverRegistration from a JSON string
v1_csi_node_driver_registration_instance = V1CSINodeDriverRegistration.from_json(json)
# print the JSON string representation of the object
print(V1CSINodeDriverRegistration.to_json())

# convert the object into a dict
v1_csi_node_driver_registration_dict = v1_csi_node_driver_registration_instance.to_dict()
# create an instance of V1CSINodeDriverRegistration from a dict
v1_csi_node_driver_registration_from_dict = V1CSINodeDriverRegistration.from_dict(v1_csi_node_driver_registration_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
