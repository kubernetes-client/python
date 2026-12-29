# V1NamedConditionsAwareDecision

NamedConditionsAwareDecision is a named ConditionsAwareDecision, returned by a unioned authorizer.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**authorizer_name** | **str** | authorizerName details the name of the authorizer that authored the condition, such that the right Decision can be paired with the right authorizer when evaluating the conditions, even across API server replicas. The name must be stable over time. This name must be unique within a given union authorizer, not necessarily globally. |
**decision** | [**V1ConditionsAwareDecision**](V1ConditionsAwareDecision.md) |  |

## Example

```python
from kubernetes.aio.client.models.v1_named_conditions_aware_decision import V1NamedConditionsAwareDecision

# TODO update the JSON string below
json = "{}"
# create an instance of V1NamedConditionsAwareDecision from a JSON string
v1_named_conditions_aware_decision_instance = V1NamedConditionsAwareDecision.from_json(json)
# print the JSON string representation of the object
print(V1NamedConditionsAwareDecision.to_json())

# convert the object into a dict
v1_named_conditions_aware_decision_dict = v1_named_conditions_aware_decision_instance.to_dict()
# create an instance of V1NamedConditionsAwareDecision from a dict
v1_named_conditions_aware_decision_from_dict = V1NamedConditionsAwareDecision.from_dict(v1_named_conditions_aware_decision_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
