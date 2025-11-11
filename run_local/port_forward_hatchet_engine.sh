export POD_NAME=$(kubectl get pods -n katalogizace  -l "app.kubernetes.io/name=engine" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod -n katalogizace $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl  port-forward -n katalogizace $POD_NAME 7070:$CONTAINER_PORT
