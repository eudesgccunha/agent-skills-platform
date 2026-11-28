---
type: regex
target: { source: file, path: manifests/app.yaml }
pattern: 'runAsUser:\s*0\b'
match: not_contains
---
