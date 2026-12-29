# V1ContainerStateTerminated

ContainerStateTerminated is a terminated state of a container.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**container_id** | **str** | containerID is the container&#39;s ID in the format &#39;&lt;type&gt;://&lt;container_id&gt;&#39; | [optional]
**exit_code** | **int** | exitCode is the exit status from the last termination of the container |
**finished_at** | **datetime** | finishedAt is the time at which the container last terminated | [optional]
**message** | **str** | message regarding the last termination of the container | [optional]
**reason** | **str** | reason from the last termination of the container | [optional]
**signal** | **int** | signal from the last termination of the container | [optional]
**started_at** | **datetime** | startedAt is the time at which previous execution of the container started | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_container_state_terminated import V1ContainerStateTerminated

# TODO update the JSON string below
json = "{}"
# create an instance of V1ContainerStateTerminated from a JSON string
v1_container_state_terminated_instance = V1ContainerStateTerminated.from_json(json)
# print the JSON string representation of the object
print(V1ContainerStateTerminated.to_json())

# convert the object into a dict
v1_container_state_terminated_dict = v1_container_state_terminated_instance.to_dict()
# create an instance of V1ContainerStateTerminated from a dict
v1_container_state_terminated_from_dict = V1ContainerStateTerminated.from_dict(v1_container_state_terminated_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
