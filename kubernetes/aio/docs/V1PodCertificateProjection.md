# V1PodCertificateProjection

PodCertificateProjection provides a private key and X.509 certificate in the pod filesystem.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**certificate_chain_path** | **str** | certificateChainPath is the path to write the certificate chain at this path in the projected volume.  Most applications should use credentialBundlePath.  When using keyPath and certificateChainPath, your application needs to check that the key and leaf certificate are consistent, because it is possible to read the files mid-rotation. | [optional]
**credential_bundle_path** | **str** | credentialBundlePath is the path to write the credential bundle at in the projected volume.  The credential bundle is a single file that contains multiple PEM blocks. The first PEM block is a PRIVATE KEY block, containing a PKCS#8 private key.  The remaining blocks are CERTIFICATE blocks, containing the issued certificate chain from the signer (leaf and any intermediates).  Using credentialBundlePath lets your Pod&#39;s application code make a single atomic read that retrieves a consistent key and certificate chain.  If you project them to separate files, your application code will need to additionally check that the leaf certificate was issued to the key. | [optional]
**key_path** | **str** | keyPath is the path to write the key at in the projected volume.  Most applications should use credentialBundlePath.  When using keyPath and certificateChainPath, your application needs to check that the key and leaf certificate are consistent, because it is possible to read the files mid-rotation. | [optional]
**key_type** | **str** | keyType is the type of keypair Kubelet will generate for the pod.  Valid values are \&quot;RSA3072\&quot;, \&quot;RSA4096\&quot;, \&quot;ECDSAP256\&quot;, \&quot;ECDSAP384\&quot;, \&quot;ECDSAP521\&quot;, \&quot;ED25519\&quot;, \&quot;MLDSA44\&quot;, \&quot;MLDSA65\&quot;, and \&quot;MLDSA87\&quot;.  MLDSA key types are only allowed when the PodCertificateMLDSA feature gate is enabled. |
**max_expiration_seconds** | **int** | maxExpirationSeconds is the maximum lifetime permitted for the certificate.  Kubelet copies this value verbatim into the PodCertificateRequests it generates for this projection.  If omitted, kube-apiserver will set it to 86400(24 hours). kube-apiserver will reject values shorter than 3600 (1 hour).  The maximum allowable value is 7862400 (91 days).  The signer implementation is then free to issue a certificate with any lifetime *shorter* than MaxExpirationSeconds, but no shorter than 3600 seconds (1 hour).  This constraint is enforced by kube-apiserver. &#x60;kubernetes.io&#x60; signers will never issue certificates with a lifetime longer than 24 hours. | [optional]
**signer_name** | **str** | signerName is the name of the signer. Kubelet&#39;s generated CSRs will be addressed to this signer. |
**user** | **int** | user is Optional: The owner UID of the created file. If specified, the item-level user field takes precedence over defaultUser. (Beta) This field requires the AtomicWriteVolumeUserFields feature gate to be enabled. | [optional]
**user_annotations** | **Dict[str, str]** | userAnnotations allow pod authors to pass additional information to the signer implementation.  Kubernetes does not restrict or validate this metadata in any way.  These values are copied verbatim into the &#x60;spec.unverifiedUserAnnotations&#x60; field of the PodCertificateRequest objects that Kubelet creates.  Entries are subject to the same validation as object metadata annotations, with the addition that all keys must be domain-prefixed. No restrictions are placed on values, except an overall size limitation on the entire field.  Signers should document the keys and values they support. Signers should deny requests that contain keys they do not recognize. | [optional]

## Example

```python
from kubernetes.aio.client.models.v1_pod_certificate_projection import V1PodCertificateProjection

# TODO update the JSON string below
json = "{}"
# create an instance of V1PodCertificateProjection from a JSON string
v1_pod_certificate_projection_instance = V1PodCertificateProjection.from_json(json)
# print the JSON string representation of the object
print(V1PodCertificateProjection.to_json())

# convert the object into a dict
v1_pod_certificate_projection_dict = v1_pod_certificate_projection_instance.to_dict()
# create an instance of V1PodCertificateProjection from a dict
v1_pod_certificate_projection_from_dict = V1PodCertificateProjection.from_dict(v1_pod_certificate_projection_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)
