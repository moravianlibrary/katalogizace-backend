

kubectl -n sw-test-ns port-forward svc/sw-test-seaweedfs-master 9334:9333 &
kubectl -n sw-test-ns port-forward svc/sw-test-seaweedfs-filer 8889:8888 &
kubectl -n sw-test-ns port-forward svc/sw-test-seaweedfs-s3 8334:8333 &
