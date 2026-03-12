

kubectl -n katalogizace port-forward svc/sw-test-seaweedfs-master 9333:9333 &
kubectl -n katalogizace port-forward svc/sw-test-seaweedfs-filer 8888:8888 &
kubectl -n katalogizace port-forward svc/sw-test-seaweedfs-s3 8333:8333 &
