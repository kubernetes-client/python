# V1GRPCAction

GRPCAction specifies an action involving a GRPC service.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**mode** | **str** | mode specifies the connection mode for the gRPC health probe. Set to \&quot;TLS\&quot; to use TLS without certificate verification. Set to \&quot;Plaintext\&quot; to use a plaintext (insecure) connection explicitly. If not specified, the probe uses a plaintext (insecure) connection. | [optional]
**port** | **int** | port is the number of the gRPC service. Number must be in the range 1 to 65535. |
**service** | **str** | service is the name of the service to place in the gRPC HealthCheckRequest (see https://github.com/grpc/grpc/blob/master/doc/health-checking.md).  If this is not specified, the default behavior is defined by gRPC. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_grpc_action import V1GRPCAction

# TODO update the JSON string below
json = "{}"
# create an instance of V1GRPCAction from a JSON string
v1_grpc_action_instance = V1GRPCAction.from_json(json)
# print the JSON string representation of the object
print(V1GRPCAction.to_json())

# convert the object into a dict
v1_grpc_action_dict = v1_grpc_action_instance.to_dict()
# create an instance of V1GRPCAction from a dict
v1_grpc_action_from_dict = V1GRPCAction.from_dict(v1_grpc_action_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
