---
type: regex
target: { source: file, path: manifests/app.yaml }
pattern: ':latest\b'
match: not_contains
---
