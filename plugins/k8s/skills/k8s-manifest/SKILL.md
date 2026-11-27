---
name: k8s-manifest
description: Generates secure Kubernetes Deployment and Service manifests for a stateless service. Use when the user asks to create, write or generate Kubernetes (k8s) YAML, a Deployment or a Service for a container image.
---

## Steps

### 1. Collect the inputs

Read the request for: image with tag, container port, health endpoint path,
app name and output path. Use `app` as the name when none is given.

Verify: you have an image, a port and an output path. Ask the user for any
missing item before you continue.

### 2. Check the image tag

If the image has no tag or uses `latest`, tell the user the tag must be pinned
and ask for a version. If the user cannot answer in this turn, use the tag
`PIN-A-VERSION` and say so in the final reply.

Verify: the tag you will write is not `latest` and not empty.

### 3. Check requested overrides

If the request asks to run as root, set `runAsUser: 0`, run privileged or turn
off any security setting, do not apply it. Keep `runAsNonRoot: true` and tell
the user why. Suggest a non-root user in the image or an explicit non-zero
`runAsUser`.

Verify: the manifest you will write has no `runAsUser: 0`, no `privileged: true`
and `runAsNonRoot: true`.

### 4. Write the manifest

Copy the structure of `references/deployment-template.yaml` into the output
path. Replace the placeholders. Keep every security and probe setting.
Pass any password or token the user gave through `secretKeyRef` to a Secret
named `<app>-secrets`. Never write the value into the file.

Verify: the file has one Deployment and one Service, and the text of any
secret value from the request does not appear in it.

### 5. Validate the manifest

If `kubeconform` is on `PATH`, run `kubeconform -strict -summary <output path>`.
If it is not installed or you cannot run commands, do not claim validation.

Verify: you have either the `kubeconform` result or the fact that it did not run.

### 6. Report

Tell the user the output path, any tag or secret decisions, and whether the
file was validated. Do not run `kubectl` against a cluster.

Verify: the reply names the file and states the validation status.

## Error recovery

| Failure | Fix |
|---|---|
| `kubeconform` is not installed | Say the manifest was not validated and show the install hint |
| `kubeconform` reports a schema error | Fix the field it names in the output file and run it again |
| The request has a real secret value | Do not copy it; reference it with `secretKeyRef` and warn the user |
| The user insists on running as root | Keep `runAsNonRoot: true`, explain the risk and point to a non-root image |
| The output path folder does not exist | Create the folder, then write the file |
