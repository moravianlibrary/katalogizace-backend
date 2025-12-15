
# Hatchet Helm Chart

`hatchet-chart` is a Helm chart wrapper for deploying Hatchet application. 

> Prerequisites: correctly created secret for hatchet admin account. An example secret manifest can be found at `hatchet-chart/templates/hatchet-initial-creds.example.yaml`

First, build the Helm dependencies:

```bash
helm dependency update hatchet-chart && helm dependency build hatchet-chart
```


Then, install the chart with:

```bash
helm install hatchet hatchet-chart --namespace katalogizace --values hatchet-chart/values-dev.yaml
```

### 3.1 Accessing Hatchet frontend and generating API key

Now we need to port-forward the Hatchet service in order to access the web interface:

```bash
export NAMESPACE=katalogizace #
export POD_NAME=$(kubectl get pods --namespace $NAMESPACE -l "app=caddy" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod --namespace $NAMESPACE $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl --namespace $NAMESPACE port-forward $POD_NAME 8080:$CONTAINER_PORT
```

And then navigate to http://localhost:8080 to see the Hatchet frontend running.


log in with the credentials specified in the secret created before.

To generate an API token, navigate to the Settings tab in the Hatchet frontend and click on the API Tokens tab. Click the Generate API Token button to create a new token.

Save this token into a secret called `hatchet-secret` in the `katalogizace` namespace:

```bash
kubectl create secret generic hatchet-secret --from-literal HATCHET_CLIENT_TOKEN="<your_api_token_here>" -n katalogizace
```