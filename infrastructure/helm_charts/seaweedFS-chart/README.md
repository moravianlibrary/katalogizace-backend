# SeaweedFS

[Blog post about deploying seaweedfs on k8s](https://itnext.io/minio-alternative-seaweedfs-41fe42c3f7be)
[https://github.com/seaweedfs/seaweedfs](https://github.com/seaweedfs/seaweedfs)


## 1. add helm repo

```
helm repo add seaweedfs https://seaweedfs.github.io/seaweedfs/helm
```


## 2. Create a custom values.yaml file

Example values.yaml file.
```
$ cat custom-values.yaml
master:
  enabled: true
  replicas: 3
  volumeSizeLimitMB: 30000
  data:
    type: "persistentVolumeClaim"
    size: "30G"
    storageClass: "local-path"

volume:
  enabled: true
  replicas: 3
  dataDirs:
    - name: data
      size: 30Gi
      type: "persistentVolumeClaim"
      storageClass: "local-path"
      maxVolumes: 100

filer:
  enabled: true
  replicas: 3
  enablePVC: true
  data:
    type: "persistentVolumeClaim"
    size: "10G"
    storageClass: "local-path"

s3:
  enabled: true
  replicas: 3
  port: 8333
  enableAuth: true

ingress:
  enabled: false

persistence:
  enabled: true
```

## 3. Install seaweedfs

```
helm install --values=custom-values.yaml seaweedfs seaweedfs/seaweedfs
kubectl -n seaweedfs get pods
```

