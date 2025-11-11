#!/bin/sh

export POD_NAME=$(kubectl get pods  -n katalogizace -l "app=caddy" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod -n katalogizace  $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl port-forward -n katalogizace $POD_NAME 8080:$CONTAINER_PORT
