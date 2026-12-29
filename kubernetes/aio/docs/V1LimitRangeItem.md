# V1LimitRangeItem

LimitRangeItem defines a min/max usage limit for any resource that matches on kind.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**default** | **Dict[str, str]** | default specifies resource limit values by resource name. These are applied to containers which do not specify their own limits for those resources. | [optional]
**default_request** | **Dict[str, str]** | defaultRequest specifies resource request values by resource name. These are applied to containers which do not specify their own requests for those resources. | [optional]
**max** | **Dict[str, str]** | max usage constraints on this kind by resource name. | [optional]
**max_limit_request_ratio** | **Dict[str, str]** | maxLimitRequestRatio if specified, the named resource must have a request and limit that are both non-zero where limit divided by request is less than or equal to the enumerated value; this represents the max burst for the named resource. | [optional]
**min** | **Dict[str, str]** | min usage constraints on this kind by resource name. | [optional]
**type** | **str** | type of resource that this limit applies to. |

## Example

```python
from kubernetes.aio.client.models.v1_limit_range_item import V1LimitRangeItem

# TODO update the JSON string below
json = "{}"
# create an instance of V1LimitRangeItem from a JSON string
v1_limit_range_item_instance = V1LimitRangeItem.from_json(json)
# print the JSON string representation of the object
print(V1LimitRangeItem.to_json())

# convert the object into a dict
v1_limit_range_item_dict = v1_limit_range_item_instance.to_dict()
# create an instance of V1LimitRangeItem from a dict
v1_limit_range_item_from_dict = V1LimitRangeItem.from_dict(v1_limit_range_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
