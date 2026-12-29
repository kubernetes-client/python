# AuthorizationV1Condition

Condition represents a single authorization condition to be evaluated against data available later in the request chain, e.g. objects available in admission.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**condition** | **str** | condition returns a string encoding of the condition to be evaluated. It is a pure, deterministic function from ConditionsData to a boolean (or error). Might or might not be human-readable. Optional, if the ID alone is enough for the authorizer to know how to evaluate the condition. | [optional]
**description** | **str** | description is an optional human-friendly description that can be shown as an error message or for debugging. Optional. | [optional]
**id** | **str** | id uniquely identifies this condition within the scope of the authorizer that authored it and ConditionsMap it is part of. Validated as a Kubernetes label key. Any domain of form *.k8s.io or *.kubernetes.io is reserved for Kubernetes use. |
**type** | **str** | type describes the type of the condition, if there are multiple possibilities. Should be formatted as a Kubernetes label key. Any domain of form *.k8s.io or *.kubernetes.io is reserved for Kubernetes use. authorizer.kubernetes.io/cel is a conditions type for CEL, handled by kube-apiserver. Optional. Can be omitted if the authorizer already knows how to evaluate the condition. | [optional]

## Example

```python
from kubernetes.aio.client.models.authorization_v1_condition import AuthorizationV1Condition

# TODO update the JSON string below
json = "{}"
# create an instance of AuthorizationV1Condition from a JSON string
authorization_v1_condition_instance = AuthorizationV1Condition.from_json(json)
# print the JSON string representation of the object
print(AuthorizationV1Condition.to_json())

# convert the object into a dict
authorization_v1_condition_dict = authorization_v1_condition_instance.to_dict()
# create an instance of AuthorizationV1Condition from a dict
authorization_v1_condition_from_dict = AuthorizationV1Condition.from_dict(authorization_v1_condition_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
