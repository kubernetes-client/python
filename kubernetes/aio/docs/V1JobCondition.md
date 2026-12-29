# V1JobCondition

JobCondition describes current state of a job.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_probe_time** | **datetime** | lastProbeTime is the last time the condition was checked. | [optional]
**last_transition_time** | **datetime** | lastTransitionTime is the last time the condition transit from one status to another. | [optional]
**message** | **str** | message is human readable message indicating details about last transition. | [optional]
**reason** | **str** | reason is the brief reason for the condition&#39;s last transition. | [optional]
**status** | **str** | status is the status of the condition, one of True, False, Unknown. | [optional]
**type** | **str** | type is the type of job condition, Complete or Failed. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_job_condition import V1JobCondition

# TODO update the JSON string below
json = "{}"
# create an instance of V1JobCondition from a JSON string
v1_job_condition_instance = V1JobCondition.from_json(json)
# print the JSON string representation of the object
print(V1JobCondition.to_json())

# convert the object into a dict
v1_job_condition_dict = v1_job_condition_instance.to_dict()
# create an instance of V1JobCondition from a dict
v1_job_condition_from_dict = V1JobCondition.from_dict(v1_job_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
