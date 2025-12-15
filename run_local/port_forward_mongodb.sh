#!/bin/sh

kubectl port-forward -n katalogizace svc/mongodb-replica-set-svc 27017:27017
