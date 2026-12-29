# V1ConditionsAwareDecision

ConditionsAwareDecision represents one authorizer's decision. It is an enum type, with variants described in ConditionsAwareDecisionType, plus a reason and error.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**allow** | [**V1UnconditionalDecision**](V1UnconditionalDecision.md) |  | [optional]
**conditions_map** | [**V1ConditionsMap**](V1ConditionsMap.md) |  | [optional]
**deny** | [**V1UnconditionalDecision**](V1UnconditionalDecision.md) |  | [optional]
**no_opinion** | [**V1UnconditionalDecision**](V1UnconditionalDecision.md) |  | [optional]
**type** | **str** | type describes the type of the decision, and acts as an enum discriminator. |
**union** | [**List[V1NamedConditionsAwareDecision]**](V1NamedConditionsAwareDecision.md) | union forms an ordered tree of decisions, where the union decision is represented by an internal node, and all other decision types are leaf nodes. During evaluation, the leaf decisions are evaluated in depth-first order, until an Allow or Deny decision is found. The order of the decisions should match the order of the authorizers in the union authorizer for interpretability, but the authorizerName is the map key. At least one of the leaves must be of type ConditionsMap, as otherwise the union could be trivially reduced to just a single Allow/Deny/NoOpinion.  Must have at least one element when type &#x3D;&#x3D; \&quot;Union\&quot;, otherwise this field must be unset. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_conditions_aware_decision import V1ConditionsAwareDecision

# TODO update the JSON string below
json = "{}"
# create an instance of V1ConditionsAwareDecision from a JSON string
v1_conditions_aware_decision_instance = V1ConditionsAwareDecision.from_json(json)
# print the JSON string representation of the object
print(V1ConditionsAwareDecision.to_json())

# convert the object into a dict
v1_conditions_aware_decision_dict = v1_conditions_aware_decision_instance.to_dict()
# create an instance of V1ConditionsAwareDecision from a dict
v1_conditions_aware_decision_from_dict = V1ConditionsAwareDecision.from_dict(v1_conditions_aware_decision_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
