# V1Container

A single application container that you want to run within a pod.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**args** | **List[str]** | args are the arguments to the entrypoint. The container image&#39;s CMD is used if this is not provided. Variable references $(VAR_NAME) are expanded using the container&#39;s environment. If a variable cannot be resolved, the reference in the input string will be unchanged. Double $$ are reduced to a single $, which allows for escaping the $(VAR_NAME) syntax: i.e. \&quot;$$(VAR_NAME)\&quot; will produce the string literal \&quot;$(VAR_NAME)\&quot;. Escaped references will never be expanded, regardless of whether the variable exists or not. Cannot be updated. More info: https://kubernetes.io/docs/tasks/inject-data-application/define-command-argument-container/#running-a-command-in-a-shell | [optional]
**command** | **List[str]** | command is the entrypoint array. Not executed within a shell. The container image&#39;s ENTRYPOINT is used if this is not provided. Variable references $(VAR_NAME) are expanded using the container&#39;s environment. If a variable cannot be resolved, the reference in the input string will be unchanged. Double $$ are reduced to a single $, which allows for escaping the $(VAR_NAME) syntax: i.e. \&quot;$$(VAR_NAME)\&quot; will produce the string literal \&quot;$(VAR_NAME)\&quot;. Escaped references will never be expanded, regardless of whether the variable exists or not. Cannot be updated. More info: https://kubernetes.io/docs/tasks/inject-data-application/define-command-argument-container/#running-a-command-in-a-shell | [optional]
**env** | [**List[V1EnvVar]**](V1EnvVar.md) | env is the list of environment variables to set in the container. Cannot be updated. | [optional]
**env_from** | [**List[V1EnvFromSource]**](V1EnvFromSource.md) | envFrom is the list of sources to populate environment variables in the container. The keys defined within a source may consist of any printable ASCII characters except &#39;&#x3D;&#39;. When a key exists in multiple sources, the value associated with the last source will take precedence. Values defined by an Env with a duplicate key will take precedence. Cannot be updated. | [optional]
**host_cgroup_namespace** | **bool** | hostCgroupNamespace specifies whether the container uses the host&#39;s cgroup namespace. If true, the container shares the cgroup namespace with the host, so cgroups other than the container&#39;s own cgroup are visible to the container. If false, a new cgroup namespace rooted at the container&#39;s own cgroup is created for the container. If unset, the container runtime selects the behavior. Must not be set to true when the pod uses user namespaces (spec.hostUsers is false). Must not be set to true with securityContext.cgroupOptions.mountMode set to ReadWrite, unless securityContext.privileged is true. Must not be set when spec.os.name is windows. The runtime handler must support cgroup namespaces, otherwise the container will fail to start. Cannot be updated. | [optional]
**image** | **str** | image is the container image name. More info: https://kubernetes.io/docs/concepts/containers/images This field is optional to allow higher level config management to default or override container images in workload controllers like Deployments and StatefulSets. | [optional]
**image_pull_policy** | **str** | imagePullPolicy is the image pull policy. One of Always, Never, IfNotPresent. Defaults to Always if :latest tag is specified, or IfNotPresent otherwise. Cannot be updated. More info: https://kubernetes.io/docs/concepts/containers/images#updating-images | [optional]
**lifecycle** | [**V1Lifecycle**](V1Lifecycle.md) |  | [optional]
**liveness_probe** | [**V1Probe**](V1Probe.md) |  | [optional]
**name** | **str** | name of the container specified as a DNS_LABEL. Each container in a pod must have a unique name (DNS_LABEL). Cannot be updated. |
**ports** | [**List[V1ContainerPort]**](V1ContainerPort.md) | ports is the list of ports to expose from the container. Not specifying a port here DOES NOT prevent that port from being exposed. Any port which is listening on the default \&quot;0.0.0.0\&quot; address inside a container will be accessible from the network. Modifying this array with strategic merge patch may corrupt the data. For more information See https://github.com/kubernetes/kubernetes/issues/108255. Cannot be updated. | [optional]
**readiness_probe** | [**V1Probe**](V1Probe.md) |  | [optional]
**resize_policy** | [**List[V1ContainerResizePolicy]**](V1ContainerResizePolicy.md) | resizePolicy is the resize policy for the container. This field cannot be set on ephemeral containers. | [optional]
**resources** | [**V1ResourceRequirements**](V1ResourceRequirements.md) |  | [optional]
**restart_policy** | **str** | restartPolicy defines the restart behavior of individual containers in a pod. This overrides the pod-level restart policy. When this field is not specified, the restart behavior is defined by the Pod&#39;s restart policy and the container type. Additionally, setting the RestartPolicy as \&quot;Always\&quot; for the init container will have the following effect: this init container will be continually restarted on exit until all regular containers have terminated. Once all regular containers have completed, all init containers with restartPolicy \&quot;Always\&quot; will be shut down. This lifecycle differs from normal init containers and is often referred to as a \&quot;sidecar\&quot; container. Although this init container still starts in the init container sequence, it does not wait for the container to complete before proceeding to the next init container. Instead, the next init container starts immediately after this init container is started, or after any startupProbe has successfully completed. | [optional]
**restart_policy_rules** | [**List[V1ContainerRestartRule]**](V1ContainerRestartRule.md) | restartPolicyRules represents a list of rules to be checked to determine if the container should be restarted on exit. The rules are evaluated in order. Once a rule matches a container exit condition, the remaining rules are ignored. If no rule matches the container exit condition, the Container-level restart policy determines the whether the container is restarted or not. Constraints on the rules: - At most 20 rules are allowed. - Rules can have the same action. - Identical rules are not forbidden in validations. When rules are specified, container MUST set RestartPolicy explicitly even it if matches the Pod&#39;s RestartPolicy. | [optional]
**security_context** | [**V1SecurityContext**](V1SecurityContext.md) |  | [optional]
**startup_probe** | [**V1Probe**](V1Probe.md) |  | [optional]
**stdin** | **bool** | stdin indicates whether this container should allocate a buffer for stdin in the container runtime. If this is not set, reads from stdin in the container will always result in EOF. Default is false. | [optional]
**stdin_once** | **bool** | stdinOnce indicates whether the container runtime should close the stdin channel after it has been opened by a single attach. When stdin is true the stdin stream will remain open across multiple attach sessions. If stdinOnce is set to true, stdin is opened on container start, is empty until the first client attaches to stdin, and then remains open and accepts data until the client disconnects, at which time stdin is closed and remains closed until the container is restarted. If this flag is false, a container processes that reads from stdin will never receive an EOF. Default is false | [optional]
**termination_message_path** | **str** | terminationMessagePath is the optional path at which the file to which the container&#39;s termination message will be written is mounted into the container&#39;s filesystem. Message written is intended to be brief final status, such as an assertion failure message. Will be truncated by the node if greater than 4096 bytes. The total message length across all containers will be limited to 12kb. Defaults to /dev/termination-log. Cannot be updated. | [optional]
**termination_message_policy** | **str** | terminationMessagePolicy indicates how the termination message should be populated. File will use the contents of terminationMessagePath to populate the container status message on both success and failure. FallbackToLogsOnError will use the last chunk of container log output if the termination message file is empty and the container exited with an error. The log output is limited to 2048 bytes or 80 lines, whichever is smaller. Defaults to File. Cannot be updated. | [optional]
**tty** | **bool** | tty indicates whether this container should allocate a TTY for itself, also requires &#39;stdin&#39; to be true. Default is false. | [optional]
**volume_devices** | [**List[V1VolumeDevice]**](V1VolumeDevice.md) | volumeDevices is the list of block devices to be used by the container. | [optional]
**volume_mounts** | [**List[V1VolumeMount]**](V1VolumeMount.md) | volumeMounts are the pod volumes to mount into the container&#39;s filesystem. Cannot be updated. | [optional]
**working_dir** | **str** | workingDir is the Container&#39;s working directory. If not specified, the container runtime&#39;s default will be used, which might be configured in the container image. Cannot be updated. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_container import V1Container

# TODO update the JSON string below
json = "{}"
# create an instance of V1Container from a JSON string
v1_container_instance = V1Container.from_json(json)
# print the JSON string representation of the object
print(V1Container.to_json())

# convert the object into a dict
v1_container_dict = v1_container_instance.to_dict()
# create an instance of V1Container from a dict
v1_container_from_dict = V1Container.from_dict(v1_container_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
