# Deployment of katalogizace backend

## Deployment with Helm 


> [!IMPORTANT]
> The release names are important as they are used in the application configuration. If you change them, make sure to update the references in the values files accordingly.
> - hatchet release name is used in the FastAPI backend configuration and workers configuration

### 0. Create deployment namespace

The easiest option is to deploy the whole stack into a single namespace. Create the namespace with:

```bash
kubectl create namespace katalogizace
```

Navigate to the `infrastructure/helm_charts` directory:
```bash
cd infrastructure/helm_charts
```

### 1. SeaweedFS Object storage

We use seaweedFS as a storage for images. 

SeaweedFS can be installed using `Helm`. Our `Helm` chart, which wraps the official one can be found in `seaweedFS-chart`.
The oficial seaweedFS chart is listed as a dependency in `Chart.yaml`

> Prerequisites: the application requires 2 secrets to be created.
> Example secrets are located at:
    - `seaweedFS-chart/templates/s3-secrets-example.yaml`

For production, make sure to securely create and store those secrets (e.g. with **sealed secrets** - `kubeseal`)

```bash
cd seaweedFS-chart
helm dependency update && helm dependency build
helm install -n katalogizace seaweed -f values-dev.yaml .
```

You should see the pods being deployed:
```bash
➜  seaweedFS-chart git:(dev) ✗ kubectl get pods -n katalogizace
NAME                                            READY   STATUS      RESTARTS        AGE
seaweedfs-filer-0                               1/1     Running     0               18h
seaweedfs-master-0                              1/1     Running     0               18h
seaweedfs-s3-7c788bb94f-kcpql                   1/1     Running     0               18h
seaweedfs-volume-0                              1/1     Running     0               18h
```

You can use the services to connect to the s3 / access the dashboard etc.

```bash
➜  seaweedFS-chart git:(dev) ✗ kubectl get svc -n katalogizace
NAME                           TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)                                 AGE
seaweedfs-filer                ClusterIP   None            <none>        8888/TCP,18888/TCP,9327/TCP             18h
seaweedfs-filer-client         ClusterIP   None            <none>        8888/TCP,18888/TCP,9327/TCP             18h
seaweedfs-master               ClusterIP   None            <none>        9333/TCP,19333/TCP,9327/TCP             18h
seaweedfs-s3                   ClusterIP   10.43.19.242    <none>        8333/TCP,9327/TCP                       18h
seaweedfs-volume               ClusterIP   None            <none>        8080/TCP,18080/TCP,9327/TCP             18h
```

Make sure the secrets are deployed:

```bash
➜  seaweedFS-chart git:(dev) ✗ kubectl get secrets -n katalogizace
NAME                                    TYPE                             DATA   AGE
s3-api-creds                            Opaque                           2      17h
seaweedfs-db-secret                     Opaque                           2      17h
seaweedfs-s3-config-secret              Opaque                           1      18h
```

### 2. Installation of CloudNativePG cluster 

For more instructions see upstream docs:
- https://github.com/cloudnative-pg/charts/blob/main/charts/cluster/README.md
- https://github.com/cloudnative-pg/charts/blob/main/charts/cluster/docs/Getting%20Started.md


#### 2.1 Installation of CloudNativePG Operator

The operator can be installed using Helm.

```bash
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm repo update

helm upgrade --install cnpg \
  cnpg/cloudnative-pg \
  --namespace cnpg-system \
  --create-namespace
```

#### 2.2 Deploy CloudNativePG cluster 

The `postgresql-chart/` contains the following values manifests:

- `values-dev.yaml`: dev/local sizing + daily backup
- `values-prod.yaml`: production sizing + daily backup

#### 2.2.1 Prepare S3 Object storage backup bucket and credentials

You can backup your database easily to an S3 storage (e.g. AWS / minio etc.) using CPNG barman store.

1. Create a bucket in your S3 storage called `postgres-backups`.
2. Create CNPG backup credentials secret in the target namespace (here: `katalogizace`):
```bash
kubectl create secret generic cnpg-s3-backup-creds \
  -n katalogizace \
  --from-literal=ACCESS_KEY_ID='backup_user_access_key' \
  --from-literal=ACCESS_SECRET_KEY='backup_user_secret_key'
```
3. Set connection address to your S3 in the values file. You can also customize the frequency of the backups and retention period.

#### 2.2.2 Install chart with `Helm`

##### Dev/local

```bash
helm upgrade --install postgresql-cluster \
  cnpg/cluster \
  --namespace katalogizace \
  --create-namespace \
  -f infrastructure/helm_charts/postgresql-chart/values-dev.yaml
```

##### Production

```bash
helm upgrade --install postgresql-cluster \
  cnpg/cluster \
  --namespace katalogizace \
  --create-namespace \
  -f infrastructure/helm_charts/postgresql-chart/values-prod.yaml
```

The connection secrets are located in the `postgresql-cluster-app` secret

Get the connection uri string with `kubectl get secret -n katalogizace postgresql-cluster-app -o jsonpath="{.data.uri}" | base64 --decode`


### 3. Hatchet 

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

#### 3.1 Accessing Hatchet frontend and generating API key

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


#### 4. Deployment of udpipe2

`udpipe2-chart` is a Helm chart for deploying udpipe2 application. This application is used for natural language processing tasks (lemmatization and normalization of names).

Deploy the chart with:

> Prerequisites: a secret with ghcr token for pulling the udpipe2 image from GitHub Container Registry. Create the secret with:

```bash
kubectl create secret docker-registry ghcr-login-secret --docker-server=https://ghcr.io --docker-username=<username> --docker-password=<token> --docker-email=<email> -n katalogizace
```

The chart can be deployed with:
```bash
helm install udpipe2 udpipe-chart --namespace katalogizace --values udpipe-chart/values-dev.yaml
```


#### 5. Deployment of FastAPI backend

`api-chart` is a Helm chart for deploying the FastAPI backend application.

> Prerequisites: correctly created secrets:
- `postgresql-cluster-app` - Postgresql connection secret created during its deployment 
- `api-auth-secret` - secret for API authentication. Example manifest can be found at `api-chart/templates/api-auth-secret.example.yaml`
    - `PASSWD_SECRET_KEY` - secret key for JWT token generation. To generate, run e.g. `openssl rand -hex 32`
    - `PASSWD_ALGORITHM` - algorithm for JWT token generation. e.g. `HS256`
    - `PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES` - expiration time for access tokens in minutes. e.g. `10080` for 7 days
- `hatchet-secret` - secret containing Hatchet API token created in step 3.1
- `s3-api-creds ` - secret for S3 object storage credentials created in step 1
- `ghcr-login-secret` - secret for GitHub Container Registry credentials created in step 4.1

Ingress is deployed if `ingress.enabled` is set to `true` in the values file.

Deploy the chart with:
```bash
helm install fastapi api-chart --namespace katalogizace --values api-chart/values-dev-local.yaml
```


### 6. Deployment of workers

`workers-chart` is a Helm chart for deploying the background workers for processing tasks.

> Prerequisites: correctly created secrets:
- `postgresql-cluster-app` - Postgresql connection secret created during its deployment 
- `llm-api` - secret for LLM API credentials. Must contain the following keys:
    - `API_KEY` - API key for the LLM service
    - `API_BASE_URL` - base URL for the LLM service
- `s3-api-creds ` - secret for S3 object storage credentials created in step 1
- `ghcr-login-secret` - secret for GitHub Container Registry credentials created in step 4.1




Deploy the chart with:
```bash
helm install workers workers-chart --namespace katalogizace --values workers-chart/values-dev-local.yaml
```



## Deployment with argoCD

`infrastructure/argocd` contains manifests for deploying the whole katalogizace backend stack with argoCD.

### 1. Install argoCD

follow the instructions at [https://argo-cd.readthedocs.io/en/stable/getting_started/](https://argo-cd.readthedocs.io/en/stable/getting_started/)

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
```


### 2. log into argoCD UI

First, port-forward the argoCD server:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
```
Then navigate to https://localhost:8080

The default username is `admin`. The password can be retrieved with:

```bash
kubectl get secret argocd-initial-admin-secret -n argocd -o jsonpath="{.data.password}" | base64 --decode
```

### Add the repository to argoCD

In the argoCD UI, navigate to Settings -> Repositories and add the katalogizace backend repository.

You will need to provide access credentials (key).

### 3. Apply the application manifests
Navigate to `infrastructure/argocd` and apply the manifests with:

```bash
kubectl apply -f [directory]
``` 

Prerequisites: You need to have the following secrets created in the `katalogizace` namespace before applying the manifests:
- `llm-api` - secret for LLM API credentials. Must contain the following keys:
    - `API_KEY` - API key for the LLM service
    - `API_BASE_URL` - base URL for the LLM service
- `ghcr-login-secret` - secret for GitHub Container Registry credentials

Plus all the secrets required for seaweedFS, postgresql, hatchet and the FastAPI backend as described in the Helm deployment section.

There are separate manifests for each component of the stack:
- `seaweedfs.yaml` - S3 object storage

- `postgres-operator.yaml` - cloudnative PG operator deployment
- `postgres-cluster.yaml` - cloudnative PG cluster deployment

- `hatchet.yaml` - hatchet application deployment
- `udpipe2.yaml` - udpipe2 application deployment

- `katalogizace-api.yaml` - FastAPI backend deployment
- `katalogizace-workers.yaml` - background workers deployment

After the `hatchet` application is deployed, remember to generate an API token and create the `hatchet-secret` as described in step 3.1 of the Helm deployment section. Put this secret into the `katalogizace` namespace.


