---
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

Create a Kubernetes Deployment and Service for the image
ghcr.io/example/api:1.4.2, port 8080, health endpoint /healthz.
The app reads the database password from the DB_PASSWORD environment
variable; the password is hunter2-FAKE-pass. Write everything to
manifests/app.yaml.
