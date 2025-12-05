#!/bin/sh

kubectl port-forward service/myminio-tenant-hl -n katalogizace 9000:9000
