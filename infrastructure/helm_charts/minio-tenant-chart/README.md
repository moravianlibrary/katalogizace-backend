# Minio tenant

This is a wrapper helm chart for minio tenant. It deploys minio tenant with predefined configuration. Minio is used as object storage for images in AI-assisted Katalogizace application.

it uses the official minio tenant helm chart as a dependency in `Chart.yaml`.


## Chart Structure
The chart contains the following:

```
minio-tenant-chart/
├── templates/                 # Kubernetes resource templates
│   └── minio-credentials-secret.example.yaml # Example Minio credentials secret template
├── charts/                    # Directory for chart dependencies (minio tenant chart)
├── Chart.yaml                 # Chart metadata
|── values-default.yaml                # Default configuration values for the minio tenant
|── values-dev.yaml                    # Development configuration values for the minio tenant
|── values-dev-hetzner.yaml          # Development configuration values for Hetzner Cloud
|── values-prod.yaml                   # Production configuration values for the minio tenant
└── README.md                    # This file
```

Example `values-dev.yaml`

```yaml
minio-tenant:
  env: dev
  enabled: true
  tenant:
    name: myminio-tenant
    mountPath: /export
    subPath: "/data"

    certificate:
      requestAutoCert: true

    metrics:
      enabled: false
      port: 9000
      protocol: http

    image:
      repository: quay.io/minio/minio
      tag: RELEASE.2025-04-08T15-41-24Z
      pullPolicy: IfNotPresent

    configuration:
      name: myminio-env-configuration

    configSecret:
      name: myminio-env-configuration
      existingSecret: true

    securityContext:
      runAsUser: 1000
      runAsGroup: 1000
      fsGroup: 1000
      fsGroupChangePolicy: "OnRootMismatch"
      runAsNonRoot: true

    pools:
      - servers: 1
        name: pool-0
        volumesPerServer: 1
        size: 2Gi
        storageClassName: standard # Adjust according to your cluster's storage class
                                    # For Hetzner Cloud use "hcloud-volumes"

        securityContext:
          runAsUser: 1000
          runAsGroup: 1000
          fsGroup: 1000
          fsGroupChangePolicy: "OnRootMismatch"
          runAsNonRoot: true

        containerSecurityContext:
          runAsUser: 1000
          runAsGroup: 1000
          runAsNonRoot: true
          allowPrivilegeEscalation: false
          capabilities:
            drop:
              - ALL
          seccompProfile:
            type: RuntimeDefault
    features:
      bucketDNS: false

    requestAutoCert: true
```





## Deployment

### Prerequisites

#### Kubernetes Cluster

Ensure you have access to a Kubernetes cluster and have `kubectl` configured to interact with it.

#### Helm

#### Minio Operator installed

operator can be installed with: `kubectl kustomize github.com/minio/operator\?ref=v7.1.1 | kubectl apply -f -`

### Install the Chart

To deploy the Minio tenant, use the following Helm command:

```bash
helm install minio-tenant ./minio-tenant-chart -f values-dev.yaml -n my-namespace
```


