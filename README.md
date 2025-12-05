# Kubernetes deployment

## 0. start minikube (for local deployment)

```bash
minikube start
```

## 1. Hatchet deployment

To deploy hatchet, run:
```bash
helm repo add hatchet https://hatchet-dev.github.io/hatchet-charts
helm install hatchet-stack hatchet/hatchet-stack --set caddy.enabled=true
```

To see frontend dashboard, run:

```bash
export NAMESPACE=default # TODO: replace with your namespace
export POD_NAME=$(kubectl get pods --namespace $NAMESPACE -l "app=caddy" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod --namespace $NAMESPACE $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl --namespace $NAMESPACE port-forward $POD_NAME 8080:$CONTAINER_PORT
```

then navigate to `localhost:8080` to see the frontend

credentials:
```
Email: admin@example.com
Password: Admin123!!
```

### 1.2. Generate an API Token

To generate an API token, navigate to the `Settings` tab in the Hatchet frontend and click on the `API Tokens` tab. Click the `Generate API Token` button to create a new token.

create a secret:

```bash
kubectl create secret generic hatchet-secret --from-literal HATCHET_CLIENT_TOKEN=secret_from_frontend
```

```
export POD_NAME=$(kubectl get pods -l "app.kubernetes.io/name=engine" -o jsonpath="{.items[0].metadata.name}")
export CONTAINER_PORT=$(kubectl get pod $POD_NAME -o jsonpath="{.spec.containers[0].ports[0].containerPort}")
kubectl  port-forward $POD_NAME 7070:$CONTAINER_PORT
```


## 2. Deploy minio


#### 2.1 install operator via kustomize

```bash
kubectl kustomize github.com/minio/operator\?ref=v7.1.1 | kubectl apply -f -
```

```bash
kubectl get pods -n minio-operator
```

```
NAME                              READY   STATUS    RESTARTS   AGE
minio-operator-69fd675557-lsrqg   1/1     Running   0          99s
```

#### 2.2 create a new namespace for tenant

minio allows maximum of **one** tenant per namespace

```bash
kubectl create namespace minio-tenant
```



#### 2.3. Create a local copy of the Helm `values.yaml` for modification

```
curl -sLo values.yaml https://raw.githubusercontent.com/minio/operator/master/helm/tenant/values.yaml
```


#### 2.4. add minio-operator helm repo

```bash
helm repo add minio-operator https://operator.min.io
```
#### 2.5. Deploy the Tenant

```
helm install \
--namespace minio-tenant
--values values.yaml \
TENANT-NAME minio-operator/tenant
```


#### 2.6 Create secret 

- minio-secret
default values:

```
 kubectl create secret generic minio-secret \
--from-literal accesskey=minio \
--from-literal secretkey=minio123
```


Check the installation:

```bash
watch kubectl get all -n minio-tenant
```


## 3. fastAPI deployment

you need:
- ghcr.io docker secret (github token)
- minio secret


ghcr secret:
```
kubectl create secret docker-registry ghcr-login-secret \
  --docker-server=https://ghcr.io \
  --docker-username=GITHUB_USERNAME \
  --docker-password=GITHUB_TOKEN \
  --docker-email=GITHUB_EMAIL

```

#### 3.1 deploy with helm

`cd infrastructure/helm_charts/api`
`helm install api .`



## 4. Hatchet worker

You need a long-running python process that communicates with the hatchet engine and runs the workflows.

The code files for this worker are in `services/workers`, there is a dockerfile for building an image with the worker.

### 4.1 Build and push the worker image

For GKE (or any cloud deployment), build for amd64 architecture:

```bash
docker build --platform linux/amd64 \
  -t ghcr.io/vojtam/hatchet-worker:VERSION \
  -f services/workers/Dockerfile .
  
docker push ghcr.io/vojtam/hatchet-worker:VERSION
```

Or for multi-platform support (amd64 + arm64):

```bash
docker buildx create --name multiplatform --use

docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t ghcr.io/vojtam/hatchet-worker:VERSION \
  -f services/workers/Dockerfile \
  --push \
  .
```

### 4.2 Deploy with helm

The worker can be deployed using helm, the chart is in:
`infrastructure/helm_charts/workers`


