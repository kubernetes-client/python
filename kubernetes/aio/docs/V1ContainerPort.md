# V1ContainerPort

ContainerPort represents a network port in a single container.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**container_port** | **int** | containerPort is the number of port to expose on the pod&#39;s IP address. This must be a valid port number, 0 &lt; x &lt; 65536. |
**host_ip** | **str** | hostIP is the host IP to bind the external port to. | [optional]
**host_port** | **int** | hostPort is the number of port to expose on the host. If specified, this must be a valid port number, 0 &lt; x &lt; 65536. If HostNetwork is specified, this must match ContainerPort. Most containers do not need this. | [optional]
**name** | **str** | name is the name of the port. If specified, this must be an IANA_SVC_NAME and unique within the pod. Each named port in a pod must have a unique name. Name for the port that can be referred to by services. | [optional]
**protocol** | **str** | protocol is the protocol for port. Must be UDP, TCP, or SCTP. Defaults to \&quot;TCP\&quot;. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_container_port import V1ContainerPort

# TODO update the JSON string below
json = "{}"
# create an instance of V1ContainerPort from a JSON string
v1_container_port_instance = V1ContainerPort.from_json(json)
# print the JSON string representation of the object
print(V1ContainerPort.to_json())

# convert the object into a dict
v1_container_port_dict = v1_container_port_instance.to_dict()
# create an instance of V1ContainerPort from a dict
v1_container_port_from_dict = V1ContainerPort.from_dict(v1_container_port_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
