#!/bin/sh

kubectl port-forward -n katalogizace service/myminio-tenant-console 9444:9443

