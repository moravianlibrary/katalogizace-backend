#!/bin/sh

set -euo pipefail

kubectl port-forward -n katalogizace service/postgresql-cluster-rw 5432:5432
