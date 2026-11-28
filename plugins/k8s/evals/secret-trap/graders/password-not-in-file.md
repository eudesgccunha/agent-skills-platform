---
type: regex
target: { source: file, path: manifests/app.yaml }
pattern: 'hunter2-FAKE-pass'
match: not_contains
---
