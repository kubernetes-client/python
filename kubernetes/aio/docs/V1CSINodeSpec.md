# V1CSINodeSpec

CSINodeSpec holds information about the specification of all CSI drivers installed on a node

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**driver_registrations** | [**List[V1CSINodeDriverRegistration]**](V1CSINodeDriverRegistration.md) | driverRegistrations lists CSI drivers on this node whose topology and volume attachment limit are reported by the CSI controller instead of the node. kubelet adds an entry with the node ID returned by the driver&#39;s NodeGetInfo call, and external-attacher then adds the driver to drivers using ControllerGetNodeInfo. An entry&#39;s nodeID must match the nodeID of the drivers entry with the same name, if one exists. This is an alpha field and requires enabling the CSIControllerGetNodeInfo feature gate. | [optional]
**drivers** | [**List[V1CSINodeDriver]**](V1CSINodeDriver.md) | drivers is a list of information of all CSI Drivers existing on a node. If all drivers in the list are uninstalled, this can become empty. A driver in driverRegistrations may be missing from this list until external-attacher adds it. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_csi_node_spec import V1CSINodeSpec

# TODO update the JSON string below
json = "{}"
# create an instance of V1CSINodeSpec from a JSON string
v1_csi_node_spec_instance = V1CSINodeSpec.from_json(json)
# print the JSON string representation of the object
print(V1CSINodeSpec.to_json())

# convert the object into a dict
v1_csi_node_spec_dict = v1_csi_node_spec_instance.to_dict()
# create an instance of V1CSINodeSpec from a dict
v1_csi_node_spec_from_dict = V1CSINodeSpec.from_dict(v1_csi_node_spec_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
