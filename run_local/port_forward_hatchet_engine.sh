export POD_NAME=$(kubectl get pods  -l "app.kubernetes.io/name=engine" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod  $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl  port-forward $POD_NAME 7070:$CONTAINER_PORT