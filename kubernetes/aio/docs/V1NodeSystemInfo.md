# V1NodeSystemInfo

NodeSystemInfo is a set of ids/uuids to uniquely identify the node.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**architecture** | **str** | architecture reported by the node. |
**boot_id** | **str** | bootID reported by the node. |
**container_runtime_version** | **str** | containerRuntimeVersion reported by the node through runtime remote API (e.g. containerd://1.4.2). |
**kernel_version** | **str** | kernelVersion is kernel Version reported by the node from &#39;uname -r&#39; (e.g. 3.16.0-0.bpo.4-amd64). |
**kube_proxy_version** | **str** | kubeProxyVersion reported by the node, deprecated. |
**kubelet_version** | **str** | kubeletVersion reported by the node. |
**machine_id** | **str** | machineID reported by the node. For unique machine identification in the cluster this field is preferred. Learn more from man(5) machine-id: http://man7.org/linux/man-pages/man5/machine-id.5.html |
**operating_system** | **str** | operatingSystem reported by the node. |
**os_image** | **str** | osImage reported by the node from /etc/os-release (e.g. Debian GNU/Linux 7 (wheezy)). |
**running_in_user_namespace** | **bool** | runningInUserNamespace indicates whether the node is running in a user namespace. | [optional]
**swap** | [**V1NodeSwapStatus**](V1NodeSwapStatus.md) |  | [optional]
**system_uuid** | **str** | systemUUID reported by the node. For unique machine identification MachineID is preferred. This field is specific to Red Hat hosts https://access.redhat.com/documentation/en-us/red_hat_subscription_management/1/html/rhsm/uuid |

## Example

```python
from kubernetes.aio.client.models.v1_node_system_info import V1NodeSystemInfo

# TODO update the JSON string below
json = "{}"
# create an instance of V1NodeSystemInfo from a JSON string
v1_node_system_info_instance = V1NodeSystemInfo.from_json(json)
# print the JSON string representation of the object
print(V1NodeSystemInfo.to_json())

# convert the object into a dict
v1_node_system_info_dict = v1_node_system_info_instance.to_dict()
# create an instance of V1NodeSystemInfo from a dict
v1_node_system_info_from_dict = V1NodeSystemInfo.from_dict(v1_node_system_info_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
