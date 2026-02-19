# CloudNativePG deployment with Helm


Upstream docs:
- https://github.com/cloudnative-pg/charts/blob/main/charts/cluster/README.md
- https://github.com/cloudnative-pg/charts/blob/main/charts/cluster/docs/Getting%20Started.md

## Files

- `values-dev.yaml`: dev/local sizing + daily backup at 02:00 UTC
- `values-prod.yaml`: production sizing + daily backup at 01:00 UTC

Both values files are configured to back up to:
- endpoint: `https://minio.katalogizace.svc.cluster.local:443`
- region: `us-east-1` (required by chart validation for S3-compatible endpoints)
- bucket/prefix: `s3://postgres-backups/<env>`
- credentials secret: `cnpg-minio-backup-creds`
- encryption: disabled (MinIO without KMS)

## 1) Install CNPG operator

```bash
helm repo add cnpg https://cloudnative-pg.github.io/charts
helm repo update

helm upgrade --install cnpg \
  cnpg/cloudnative-pg \
  --namespace cnpg-system \
  --create-namespace
```

## 2) Prepare MinIO backup bucket and credentials

Create a bucket in MinIO called `postgres-backups`.

Create CNPG backup credentials secret in the target namespace (here: `katalogizace`):

```bash
kubectl create secret generic cnpg-minio-backup-creds \
  -n katalogizace \
  --from-literal=ACCESS_KEY_ID='miniokatalogizace' \
  --from-literal=ACCESS_SECRET_KEY='miniokatalogizacepassword123'
```

Create CA secret for MinIO TLS validation:

```bash
kubectl -n katalogizace create secret generic minio-ca \
  --from-file=ca.crt=<(kubectl -n katalogizace get configmap kube-root-ca.crt -o jsonpath='{.data.ca\.crt}')
```


## 3) Install CNPG cluster 

### Dev/local

```bash
helm upgrade --install postgresql-cluster \
  cnpg/cluster \
  --namespace katalogizace \
  --create-namespace \
  -f infrastructure/helm_charts/postgresql-chart/values-dev.yaml
```

### Production

```bash
helm upgrade --install postgresql-cluster \
  cnpg/cluster \
  --namespace katalogizace \
  --create-namespace \
  -f infrastructure/helm_charts/postgresql-chart/values-prod.yaml
```

## 4) Verify backups

```bash
kubectl get backup -n katalogizace
kubectl get scheduledbackup -n katalogizace
kubectl describe scheduledbackup postgresql-cluster-daily -n katalogizace
```
