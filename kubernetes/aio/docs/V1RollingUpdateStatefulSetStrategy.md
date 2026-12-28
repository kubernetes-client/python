# V1RollingUpdateStatefulSetStrategy

RollingUpdateStatefulSetStrategy is used to communicate parameter for RollingUpdateStatefulSetStrategyType.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**max_unavailable** | **Union[int, str]** | maxUnavailable is the maximum number of pods that can be unavailable during the update. Value can be an absolute number (ex: 5) or a percentage of pods in the update range (ex: 10%). Absolute number is calculated from percentage by rounding down. This can not be 0. Defaults to 1. This field is beta-level and is enabled by default. The field applies only to pods in the update range (ordinals greater than or equal to Partition, up to Replicas-1). Unavailable pods below Partition are not counted towards MaxUnavailable. When MaxUnavailable is a percentage, it is calculated from the number of pods in that update range (Replicas - Partition), not from all replicas. This setting might not be effective for the OrderedReady podManagementPolicy. That policy ensures pods are created and become ready one at a time. | [optional]
**partition** | **int** | partition indicates the ordinal at which the StatefulSet should be partitioned for updates. During a rolling update, all pods from ordinal Replicas-1 to Partition are updated. All pods from ordinal Partition-1 to 0 remain untouched. This is helpful in being able to do a canary based deployment. The default value is 0. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_rolling_update_stateful_set_strategy import V1RollingUpdateStatefulSetStrategy

# TODO update the JSON string below
json = "{}"
# create an instance of V1RollingUpdateStatefulSetStrategy from a JSON string
v1_rolling_update_stateful_set_strategy_instance = V1RollingUpdateStatefulSetStrategy.from_json(json)
# print the JSON string representation of the object
print(V1RollingUpdateStatefulSetStrategy.to_json())

# convert the object into a dict
v1_rolling_update_stateful_set_strategy_dict = v1_rolling_update_stateful_set_strategy_instance.to_dict()
# create an instance of V1RollingUpdateStatefulSetStrategy from a dict
v1_rolling_update_stateful_set_strategy_from_dict = V1RollingUpdateStatefulSetStrategy.from_dict(v1_rolling_update_stateful_set_strategy_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
