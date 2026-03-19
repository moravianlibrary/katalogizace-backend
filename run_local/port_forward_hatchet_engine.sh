#!/bin/sh

set -euo pipefail

PODS=$(kubectl get pods -n katalogizace -l "app.kubernetes.io/name=engine" -o jsonpath='{.items[*].metadata.name}')
POD_NAME=${PODS%% *}

if [ -z "$POD_NAME" ]; then
  echo "No hatchet engine pod found in namespace katalogizace" >&2
  exit 1
fi

CONTAINER_PORT=$(kubectl get pod -n katalogizace "$POD_NAME" -o jsonpath='{.spec.containers[0].ports[0].containerPort}')

kubectl port-forward -n katalogizace "$POD_NAME" 7070:"$CONTAINER_PORT"
