# V1AuthorizationOptions

AuthorizationOptions contains options for specifying the client's authorization abilities.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**handled_decision_types** | **List[str]** | handledDecisionTypes specifies what decision types the client can handle in the context it is in. Currently valid values are: - [Allow, Deny, NoOpinion] (for conditions-unaware clients) or - [Allow, Deny, NoOpinion, ConditionsMap, Union, ...] (for conditions-aware clients) If the authorizer would like to return conditions, but the client does not opt in to handle those here,   the authorizer must fail closed to a safe unconditional decision   (Deny if any Deny conditions were present, otherwise NoOpinion). Order does not matter in this slice; set semantics should be used. The server does not reject unrecognized decision types, but focuses on whether the client supports a mode that the server does. All clients must support \&quot;classic\&quot;, conditions-unaware authorization. |

## Example

```python
from kubernetes.aio.client.models.v1_authorization_options import V1AuthorizationOptions

# TODO update the JSON string below
json = "{}"
# create an instance of V1AuthorizationOptions from a JSON string
v1_authorization_options_instance = V1AuthorizationOptions.from_json(json)
# print the JSON string representation of the object
print(V1AuthorizationOptions.to_json())

# convert the object into a dict
v1_authorization_options_dict = v1_authorization_options_instance.to_dict()
# create an instance of V1AuthorizationOptions from a dict
v1_authorization_options_from_dict = V1AuthorizationOptions.from_dict(v1_authorization_options_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
