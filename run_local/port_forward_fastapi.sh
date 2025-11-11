#!/bin/sh

POD_NAME=$(kubectl get pods --n katalogizace -l "app=backend" -o jsonpath="{.items[0].metadata.name}")

kubectl port-forward $POD_NAME 8000:8000
