

kubectl -n katalogizace port-forward svc/seaweedfs-master 9333:9333 &
kubectl -n katalogizace port-forward svc/seaweedfs-filer 8888:8888 &
kubectl -n katalogizace port-forward svc/seaweedfs-s3 8333:8333 &
