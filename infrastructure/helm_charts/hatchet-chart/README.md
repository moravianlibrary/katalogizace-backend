# Hatchet Helm Chart - Sealed Secrets Setup

This Helm chart wrapper for Hatchet supports using sealed secrets for admin credentials.

## Setup

### 1. Create a vanilla secret yaml

- `hatchet-initial-creds.yaml`

```bash
apiVersion: v1
kind: Secret
metadata:
  name: hatchet-admin-creds
  namespace: hatchet-dev
type: Opaque
stringData:
  # Important: These keys must match what Hatchet expects as environment variables
  ADMIN_EMAIL: __fill_me__
  ADMIN_PASSWORD: __fill_me_
```

### 2. Seal the secret

```bash
kubeseal --format=yaml < hatchet-initial-creds.yaml > templates/hatchet-sealed-secret.yaml
```

put it into `templates` directory

### 3. Deploy hatchet stack

```bash
helm dependency update && helm dependency build
```

```bash
helm install hatchet-dev . --namespace hatchet-dev --create-namespace --values values-dev.yaml
```

## Hatchet API Token

- Upon deployment (helm install), the `hatchet-create-token` job will automatically create an API token for the admin and put it into a secret `hatchet-secret`. The secret is created in the same namespace the hatchet was deployed in.

the secret contains a single key `HATCHET_CLIENT_TOKEN` whose value is the token.
