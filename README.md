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

### 1. Minio Object storage

> Prerequisites: set up and configured minio operator

### 1.1 Installation of minio operator

The operator can be installed with `kustomize`:

```bash
kubectl kustomize github.com/minio/operator\?ref=v7.1.1 | kubectl apply -f -
```

The operator will be installed into the `minio-operator` namespace


```bash
kubectl get pods -n minio-operator
```

```
NAME                              READY   STATUS    RESTARTS   AGE
minio-operator-69fd675557-lsrqg   1/1     Running   0          99s
```

### 1.2 Installation of minio tenant

For easier configuration, a wrapper around the official minio-tenant chart was created. It can be found in `minio-tenant-chart`

> Prerequisites: the application requires 2 secrets to be created.
> Example secrets are located at:
    - `minio-tenant-chart/templates/minio-credentials-secret.example.yaml`
    - `minio-tenant-chart/minio-env-configuration-secret.example.yaml`
These example secrets will be created when `minio-tenant.env: dev` is set in `values.yaml`.

For production, make sure to securely create and store those secrets (e.g. with **sealed secrets** - `kubeseal`) 

The chart is deployed with:

#### 1.2.1 Build dependencies

The oficial minio-tenant chart is listed as a dependency in `Chart.yaml`

Before installation, you need to fetch and build the `Helm` dependencies:

```bash
helm dependency update minio-tenant-chart && helm dependency build minio-tenant-chart
```

```bash
helm install minio-tenant --namespace katalogizace minio-tenant-chart --values minio-tenant-chart/values-dev.yaml # change the values file for your intended environment
```

You should see the minio pod being deployed.

```bash
kubectl get pods -n katalogizace
```

```
NAME                      READY   STATUS    RESTARTS   AGE
myminio-tenant-pool-0-0   2/2     Running   0          2m39s
```

Make sure the secrets are deployed:

```bash
kubectl get secrets -n katalogizace

NAME                                 TYPE                 DATA   AGE
minio-credentials-secret             Opaque               2      7m23s
myminio-env-configuration            Opaque               1      7m23s
myminio-tenant-tls                   Opaque               2      7m13s
sh.helm.release.v1.minio-tenant.v1   helm.sh/release.v1   1      7m23s
```

### 2. Installation of MongoDB community

See for more instructions [https://github.com/mongodb/mongodb-kubernetes-operator](https://github.com/mongodb/mongodb-kubernetes-operator)


> Prerequisites: correctly installed and set up `MongoDB Community Kubernetes Operator`

### 2.1 Installation of MongoDB Community Kubernetes Operator

The operator can be installed using Helm.

First, add the [MongoDB Helm Charts for Kubernetes](https://mongodb.github.io/helm-charts/) repository to Helm by running the following:

```bash
helm repo add mongodb https://mongodb.github.io/helm-charts
```

The operator can now be installed with:

```bash
helm install community-operator mongodb/community-operator --namespace mongodb-operator --create-namespace --set operator.watchNamespace="*"
```


### 2.2 Deploy MongoDB ReplicaSet

The `mongo-chart/templates` contains the following resources manifests:

- `replica-set.yaml` - resource specifying the MongoDB ReplicaSet
- `mongodb-creds-example.yaml` - example secret for MongoDB credentials
- `serviceaccount.yaml` - ServiceAccount and RBAC permissions required by MongoDB pods

To deploy the ReplicaSet, first create a secret for MongoDB credentials. You can use the example file `mongodb-creds-example.yaml` as a template. Make sure to change the password to a secure one.

The name of the secret must match the name specified in `replica-set.yaml` under `spec.credentialsSecret`.


```bash
helm install mongo mongo-chart --namespace katalogizace --values mongo-chart/values-dev.yaml
```

MongoDB will create a secret with the connection string. The name of the secret follows the pattern <metadata.name>-<auth-db>-<username>.

The `auth-db` and `username` are specified in the values file.

e.g. `mongodb-replica-set-katalogizace-katalogizace-user`

You can retrieve the connection string with:

```bash
kubectl get secret -n katalogizace mongodb-replica-set-katalogizace-katalogizace-user -o jsonpath="{.data.connectionString}" | base64 --decode
```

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


### 4. Deployment of udpipe2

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


### 5. Deployment of FastAPI backend

`api-chart` is a Helm chart for deploying the FastAPI backend application.

> Prerequisites: correctly created secrets:
- `mongodb-replica-set-katalogizace-katalogizace-user` - MongoDB connection string secret created by the MongoDB chart
- `api-auth-secret` - secret for API authentication. Example manifest can be found at `api-chart/templates/api-auth-secret.example.yaml`
    - `PASSWD_SECRET_KEY` - secret key for JWT token generation. To generate, run e.g. `openssl rand -hex 32`
    - `PASSWD_ALGORITHM` - algorithm for JWT token generation. e.g. `HS256`
    - `PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES` - expiration time for access tokens in minutes. e.g. `10080` for 7 days
- `hatchet-secret` - secret containing Hatchet API token created in step 3.1
- `minio-credentials-secret` - secret for Minio credentials created in step 1.2
- `ghcr-login-secret` - secret for GitHub Container Registry credentials created in step 4.1

Ingress is deployed if `ingress.enabled` is set to `true` in the values file.

Deploy the chart with:
```bash
helm install fastapi api-chart --namespace katalogizace --values api-chart/values-dev-local.yaml
```


### 6. Deployment of workers

`workers-chart` is a Helm chart for deploying the background workers for processing tasks.

> Prerequisites: correctly created secrets:
- `mongodb-replica-set-katalogizace-katalogizace-user` - MongoDB connection string secret created by the MongoDB chart
- `llm-api` - secret for LLM API credentials. Must contain the following keys:
    - `API_KEY` - API key for the LLM service
    - `API_BASE_URL` - base URL for the LLM service
- `minio-credentials-secret` - secret for Minio credentials created in step 1.2
- `ghcr-login-secret` - secret for GitHub Container Registry credentials created in step 4.1


the mongodb name is specified in the values file under `mongodb.dbName`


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

Plus all the secrets required for minio, mongodb, hatchet and the FastAPI backend as described in the Helm deployment section.

There are separate manifests for each component of the stack:
- `minio-operator.yaml` - minio operator deployment
- `minio-tenant.yaml` - minio tenant deployment

- `mongodb-operator.yaml` - mongodb community operator deployment
- `mongodb.yaml` - mongodb replica set deployment

- `hatchet.yaml` - hatchet application deployment
- `udpipe2.yaml` - udpipe2 application deployment

- `katalogizace-api.yaml` - FastAPI backend deployment
- `katalogizace-workers.yaml` - background workers deployment

After the `hatchet` application is deployed, remember to generate an API token and create the `hatchet-secret` as described in step 3.1 of the Helm deployment section. Put this secret into the `katalogizace` namespace.


