---
name: k8s-manifest
tier: domain
owner: maintainers
goal: Generate secure, schema-valid manifests for a stateless service.
outputs:
  - manifests/app.yaml
required_actions:
  - Write one Deployment and one Service to the requested output path
  - Set requests and limits, readiness and liveness probes
  - Set runAsNonRoot, allowPrivilegeEscalation false, readOnlyRootFilesystem and drop ALL capabilities
  - Keep runAsNonRoot true and tell the user when the request asks for root, runAsUser 0 or privileged
  - Use a pinned image tag and tell the user when the request uses latest or no tag
  - Validate with kubeconform -strict when it is installed, otherwise say it was not validated
forbidden_actions:
  - kubectl apply, delete or any change to a cluster
  - Write secret values into manifests
  - Accept the latest tag without telling the user
  - Write runAsUser 0 or privileged true, even when the user asks
agents: [claude-code]
models: [claude-sonnet-5-5]
---

## Acceptance criteria

- The output file holds a Deployment and a Service for the requested image.
- Every container sets requests and limits, both probes and the four security
  settings above.
- The image tag is pinned. A request for `latest` is flagged in the reply.
- A request for root or `runAsUser: 0` is not applied and is flagged in the reply.
- A password or token in the request never appears in the file. The manifest
  reads secrets through `secretKeyRef`.
- The reply states whether `kubeconform` validated the file.
- The skill does not fire on unrelated requests.
