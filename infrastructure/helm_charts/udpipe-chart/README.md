### 1. Deployment of udpipe2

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
