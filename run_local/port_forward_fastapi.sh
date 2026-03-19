#!/bin/sh

set -euo pipefail

PODS=$(kubectl get pods -n katalogizace -l "app=backend" -o jsonpath='{.items[*].metadata.name}')
POD_NAME=${PODS%% *}

if [ -z "$POD_NAME" ]; then
  echo "No backend pod found in namespace katalogizace" >&2
  exit 1
fi

kubectl port-forward -n katalogizace "$POD_NAME" 8000:8000
