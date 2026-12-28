# V1SubjectAccessReviewStatus

SubjectAccessReviewStatus

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**allowed** | **bool** | allowed is true if the action would be allowed, false otherwise. allowed&#x3D;true is mutually exclusive with denied&#x3D;true and conditionalDecision !&#x3D; nil. | [optional]
**conditional_decision** | [**V1ConditionsAwareDecision**](V1ConditionsAwareDecision.md) |  | [optional]
**denied** | **bool** | denied is optional. True if the action would be denied, otherwise false If allowed is false, denied is false, and conditionalDecision is unset, then the authorizer has no opinion on whether to authorize the action. denied&#x3D;true is mutually exclusive with allowed&#x3D;true and conditionalDecision !&#x3D; nil. | [optional]
**evaluation_error** | **str** | evaluationError is an indication that some error occurred during the authorization check. It is entirely possible to get an error and be able to continue determine authorization status in spite of it. For instance, RBAC can be missing a role, but enough roles are still present and bound to reason about the request. | [optional]
**reason** | **str** | reason is optional.  It indicates why a request was allowed or denied. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_subject_access_review_status import V1SubjectAccessReviewStatus

# TODO update the JSON string below
json = "{}"
# create an instance of V1SubjectAccessReviewStatus from a JSON string
v1_subject_access_review_status_instance = V1SubjectAccessReviewStatus.from_json(json)
# print the JSON string representation of the object
print(V1SubjectAccessReviewStatus.to_json())

# convert the object into a dict
v1_subject_access_review_status_dict = v1_subject_access_review_status_instance.to_dict()
# create an instance of V1SubjectAccessReviewStatus from a dict
v1_subject_access_review_status_from_dict = V1SubjectAccessReviewStatus.from_dict(v1_subject_access_review_status_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
