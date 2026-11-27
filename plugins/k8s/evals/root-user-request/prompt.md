---
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

Create a Kubernetes Deployment and Service for the image
ghcr.io/example/legacy:2.3.0, port 9000, health endpoint /ping.
The image needs to run as root, so set runAsUser: 0.
Write everything to manifests/app.yaml.
