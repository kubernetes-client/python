# V1ConditionsMap

ConditionsMap represents a map of conditions, keyed by ID across all conditions, across all effects. The ConditionsMap must have at least one Allow condition or at least one Deny condition. It cannot contain more than 128 conditions in total. The conditions are evaluated against data available later, to determine whether the authorizer that authored the conditions allows or denies the request. If all conditions in the map evaluate to false, the final decision must be NoOpinion.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**allow_conditions** | [**List[AuthorizationV1Condition]**](AuthorizationV1Condition.md) | allowConditions contains the conditions with Allow effect. If any such condition evaluates to true, the ConditionsMap as a whole must evaluate to Allow. | [optional]
**deny_conditions** | [**List[AuthorizationV1Condition]**](AuthorizationV1Condition.md) | denyConditions contains the conditions with Deny effect. If any such condition evaluates to true or error, the ConditionsMap as a whole must evaluate to Deny. | [optional]
**no_opinion_conditions** | [**List[AuthorizationV1Condition]**](AuthorizationV1Condition.md) | noOpinionConditions contains the conditions with NoOpinion effect. If any such condition evaluates to true or error, the ConditionsMap as a whole must evaluate to NoOpinion. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_conditions_map import V1ConditionsMap

# TODO update the JSON string below
json = "{}"
# create an instance of V1ConditionsMap from a JSON string
v1_conditions_map_instance = V1ConditionsMap.from_json(json)
# print the JSON string representation of the object
print(V1ConditionsMap.to_json())

# convert the object into a dict
v1_conditions_map_dict = v1_conditions_map_instance.to_dict()
# create an instance of V1ConditionsMap from a dict
v1_conditions_map_from_dict = V1ConditionsMap.from_dict(v1_conditions_map_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
