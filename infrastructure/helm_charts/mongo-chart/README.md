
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