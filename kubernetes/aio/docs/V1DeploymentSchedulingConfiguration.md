# V1DeploymentSchedulingConfiguration

DeploymentSchedulingConfiguration composes the reusable scheduling building blocks from scheduling.k8s.io for use on a Deployment.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**disruption_mode** | [**V1WorkloadPodGroupDisruptionMode**](V1WorkloadPodGroupDisruptionMode.md) |  | [optional]
**resource_claims** | [**List[V1WorkloadPodGroupResourceClaim]**](V1WorkloadPodGroupResourceClaim.md) | resourceClaims defines which ResourceClaims may be shared among Pods in the Deployment. Pods consume the devices allocated to a PodGroup&#39;s claim by defining a claim in its own Spec.ResourceClaims that matches the PodGroup&#39;s claim exactly. The claim must have the same name and refer to the same ResourceClaim or ResourceClaimTemplate. At most 4 claims may be set, matching the limit on the resulting PodGroup. | [optional]
**scheduling_constraints** | [**V1WorkloadPodGroupSchedulingConstraints**](V1WorkloadPodGroupSchedulingConstraints.md) |  | [optional]
**scheduling_policy** | [**V1WorkloadPodGroupSchedulingPolicy**](V1WorkloadPodGroupSchedulingPolicy.md) |  | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_deployment_scheduling_configuration import V1DeploymentSchedulingConfiguration

# TODO update the JSON string below
json = "{}"
# create an instance of V1DeploymentSchedulingConfiguration from a JSON string
v1_deployment_scheduling_configuration_instance = V1DeploymentSchedulingConfiguration.from_json(json)
# print the JSON string representation of the object
print(V1DeploymentSchedulingConfiguration.to_json())

# convert the object into a dict
v1_deployment_scheduling_configuration_dict = v1_deployment_scheduling_configuration_instance.to_dict()
# create an instance of V1DeploymentSchedulingConfiguration from a dict
v1_deployment_scheduling_configuration_from_dict = V1DeploymentSchedulingConfiguration.from_dict(v1_deployment_scheduling_configuration_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
