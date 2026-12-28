# V1UnconditionalDecision

UnconditionalDecision represents the data associated with an unconditional decision.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**evaluation_error** | **str** | evaluationError is an indication that some error occurred during the authorization check. It is entirely possible to get an error and be able to continue determine authorization status in spite of it. For instance, RBAC can be missing a role, but enough roles are still present and bound to reason about the request. | [optional]
**reason** | **str** | reason is optional. It indicates why a request was allowed or denied. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_unconditional_decision import V1UnconditionalDecision

# TODO update the JSON string below
json = "{}"
# create an instance of V1UnconditionalDecision from a JSON string
v1_unconditional_decision_instance = V1UnconditionalDecision.from_json(json)
# print the JSON string representation of the object
print(V1UnconditionalDecision.to_json())

# convert the object into a dict
v1_unconditional_decision_dict = v1_unconditional_decision_instance.to_dict()
# create an instance of V1UnconditionalDecision from a dict
v1_unconditional_decision_from_dict = V1UnconditionalDecision.from_dict(v1_unconditional_decision_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
