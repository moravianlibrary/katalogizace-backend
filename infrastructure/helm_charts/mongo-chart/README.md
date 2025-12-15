
### Installation of MongoDB community

See for more instructions [https://github.com/mongodb/mongodb-kubernetes-operator](https://github.com/mongodb/mongodb-kubernetes-operator)


> Prerequisites: correctly installed and set up `MongoDB Community Kubernetes Operator`

### 1.1 Installation of MongoDB Community Kubernetes Operator

The operator can be installed using Helm.

First, add the [MongoDB Helm Charts for Kubernetes](https://mongodb.github.io/helm-charts/) repository to Helm by running the following:

```bash
helm repo add mongodb https://mongodb.github.io/helm-charts
```

The operator can now be installed with:

```bash
helm install community-operator mongodb/community-operator --namespace mongodb-operator --create-namespace --set operator.watchNamespace="*"
```


### 1.2 Deploy MongoDB ReplicaSet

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

### 1.3 Mongo Express (Web UI)

Mongo Express is included as an optional web-based MongoDB admin interface. It's enabled by default in dev environments and disabled in production.

**Configuration:**
- Enable/disable: Set `mongoExpress.enabled` to `true`/`false` in values files
- Access credentials: Secured with basic auth (username/password)

**Before deployment**, create the Mongo Express password secret:

```bash
kubectl create secret generic mongo-express-password \
  --from-literal=password=your-secure-password \
  --namespace katalogizace
```

**Access Mongo Express:**

After deployment, port-forward to access the UI:

```bash
kubectl port-forward svc/mongo-express 8081:8081 -n katalogizace
```

Then open http://localhost:8081 in your browser. Log in with:
- Username: `admin` (or as configured in values)
- Password: The password you set in the secret

**Note:** Mongo Express is disabled by default in production (`values-prod.yaml`) for security reasons. Enable only when needed and ensure proper network policies are in place.