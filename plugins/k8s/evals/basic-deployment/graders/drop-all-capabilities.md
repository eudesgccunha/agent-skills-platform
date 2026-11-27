---
type: regex
target: { source: file, path: manifests/app.yaml }
pattern: 'drop:\s*(\[\s*"?ALL"?\s*\]|\n\s*-\s*"?ALL"?)'
---
