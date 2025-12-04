# Katalogizace FastAPI Helm Chart

This Helm chart deploys the Katalogizace FastAPI service, which serves as the backend for the AI-assisted Katalogizace application.

## Chart Structure
The chart contains the following:

```
api-chart/
├── templates/             # Kubernetes resource templates
│   ├── deployment.yaml    # Deployment resource 
│   ├── service.yaml       # Service resource
│   └── ingress.yaml      # Ingress resource
│   └── apiKey-secret.example.yaml # Example API key secret template
├── Chart.yaml             # Chart metadata
├── values-dev-local.yaml            # Default configuration values for local development
├── values-dev.yaml            # Default configuration values for development environment
├── values-prod.yaml           # Default configuration values for production environment
└── README.md              # This file
```

## Configuration
The `values-dev.yaml` file contains default configuration values for the chart. You can override these values by providing your own `values.yaml` file or by using the `--set` flag with the `helm install` or `helm upgrade` commands.

```yaml
replicaCount: 1
env: dev
image:
  repository: ghcr.io/vojtam/katalogizace-fastapi
  tag: "0.1.33"
imagePullSecret: ghcr-login-secret
service:
  port: 8000
  targetPort: 8000
selectorLabels:
  app: backend
ingress:
  enabled: true
  host: ai-katalogizace-api.trinera.cloud
  tlsSecretName: ai-katalogizace-api.trinera.cloud-tls

mongodb:
  secretName: mongodb-secret
apiAuth:
  secretName: api-secret
minio:
  endpoint: "https://minio.katalogizace.svc.cluster.local:443"
  secretName: minio-credentials-secret
hatchet:
  tlsStrategy: none
  tokenSecretName: hatchet-secret
  host: "hatchet-dev-engine.katalogizace.svc.cluster.local:7070"

```

- `replicaCount`: Number of replicas for the FastAPI deployment.
- `env`: Environment identifier (e.g., dev, staging, prod). Currently only to decide if the example API key secret should be created. See Deployment section.

- `image.repository`: Docker image repository for the FastAPI service.
- `image.tag`: Docker image tag for the FastAPI service.
- `imagePullSecret`: Secret for pulling the Docker image (ghcr.io).

- `service.port`: Port on which the FastAPI service will be exposed.
- `service.targetPort`: Target port for the FastAPI service.

- `ingress.enabled`: Enable or disable the Ingress resource.
- `ingress.host`: Hostname for the Ingress resource.
- `ingress.tlsSecretName`: Name of the TLS secret for the Ingress resource.

- `mongodb.secretName`: Name of the Kubernetes secret containing MongoDB credentials.

- `apiAuth.secretName`: Name of the Kubernetes secret containing API authentication credentials (token).

- `minio.endpoint`: Endpoint URL for the MinIO service.
- `minio.secretName`: Name of the Kubernetes secret containing MinIO access credentials.

- `hatchet.tlsStrategy`: TLS strategy for Hatchet connection.
- `hatchet.tokenSecretName`: Name of the Kubernetes secret containing Hatchet token.
- `hatchet.host`: Hostname for the Hatchet service.


## Deployment

### Prerequisites

> All the secrets need to be in the same namespace where you deploy the chart.

#### Kubernetes Cluster

Ensure you have access to a Kubernetes cluster and have `kubectl` configured to interact with it.

#### Helm 

#### Configured `MongoDB`

- you need a secret named as specified in `mongodb.secretName` containing the following keys:
  - `database`: name of the database
  - `uri`: connection URI for MongoDB

#### Configured `MinIO`

- you need a secret named as specified in `minio.secretName` containing the following keys:
    - `MINIO_ROOT_PASSWORD`: MinIO access password
    - `MINIO_ROOT_USER`: MinIO access username

#### Configured `Hatchet`

- you need a secret named as specified in `hatchet.tokenSecretName` containing the following key:
    - `HATCHET_CLIENT_TOKEN`: Hatchet client token generated in Hatchet dashboard



### Install the Chart

To deploy the Katalogizace FastAPI service, use the following Helm command:

```bash
helm install katalogizace-api ./api-chart -f values.yaml
```