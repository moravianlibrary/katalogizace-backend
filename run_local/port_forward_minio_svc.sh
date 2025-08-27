#!/bin/sh

kubectl port-forward service/myminio-hl 9000:9000 -n minio-tenant
