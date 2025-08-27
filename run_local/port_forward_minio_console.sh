#!/bin/sh

kubectl port-forward service/myminio-console -n minio-tenant 9443:9443

