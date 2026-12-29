# V1ExtraNodeAllocatableResource

ExtraNodeAllocatableResource describes node allocatable resources that are added to the resources of a pod or of one of its containers.  A list that is not empty must satisfy:   - It has exactly one pod entry (empty containerName).   - Each container entry names an init or regular container.   - No two entries have the same containerName.   - In each entry, requests must not exceed limits for the resources that have both.   - The sum of the requests of the regular and sidecar container entries must not exceed the     pod entry's requests.   - The limits of each regular and sidecar container entry must not exceed the pod entry's limits     for the resources that the pod entry limits.  Non-restartable init container entries are not checked against the pod entry, because the spec of the containers that run after them may already cover them.  For DRA, the scheduler fills the entries from the `nodeAllocatableResources` of the devices allocated to the pod's claims:   - Each container entry, summed over the devices that the container uses:     `overhead.perContainer` in requests, and `mapping` + `overhead.perPod` +     `overhead.perContainer` in limits.   - The pod entry: `mapping` + `overhead.perPod`, summed over all devices, plus what the     container entries' requests add to the peak of the spec requests and limits.  A container can use all the resources of its devices, while the pod entry caps the extra resources that the containers use together.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**container_name** | **str** | containerName is the name of the init or regular container that these resources are added to. An empty name marks the pod entry, whose requests and limits apply to the entire pod. |
**limits** | **Dict[str, str]** | limits are added to the limits of the pod or container, as described in containerName. The kubelet applies them as follows: - Pod cgroup: the limits of the pod entry are added to the aggregate of the containers&#39; spec   limits when they are set, unless the pod level resources (&#x60;spec.resources&#x60;) set the resource.   That value is then used as is and must already include the extra resources. - Container cgroup: the limits of the container entry are added to the container&#39;s spec limits.   For cpu and memory only when the container spec sets a limit; for hugepages also when it does   not, unless the pod level resources (&#x60;spec.resources&#x60;) set a hugepages limit. - Ephemeral-storage is not enforced through cgroups. The limits are added to the container&#39;s   and the pod&#39;s limits that kubelet eviction uses, when the spec sets one. |
**requests** | **Dict[str, str]** | requests are added to the requests of the pod or container, as described in containerName. A resource that is missing from requests counts as zero; it is not defaulted from limits. The kubelet applies them as follows: - Pod cgroup: the requests of the pod entry are added to the aggregate of the containers&#39;   spec requests, unless the pod level resources (&#x60;spec.resources&#x60;) set the resource. That value   is then used as is and must already include the extra resources. - Container cgroup: the requests of the container entry are added to the container&#39;s spec   requests. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_extra_node_allocatable_resource import V1ExtraNodeAllocatableResource

# TODO update the JSON string below
json = "{}"
# create an instance of V1ExtraNodeAllocatableResource from a JSON string
v1_extra_node_allocatable_resource_instance = V1ExtraNodeAllocatableResource.from_json(json)
# print the JSON string representation of the object
print(V1ExtraNodeAllocatableResource.to_json())

# convert the object into a dict
v1_extra_node_allocatable_resource_dict = v1_extra_node_allocatable_resource_instance.to_dict()
# create an instance of V1ExtraNodeAllocatableResource from a dict
v1_extra_node_allocatable_resource_from_dict = V1ExtraNodeAllocatableResource.from_dict(v1_extra_node_allocatable_resource_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
