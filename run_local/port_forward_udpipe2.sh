#!/bin/sh

set -euo pipefail

kubectl port-forward -n katalogizace svc/udpipe2 8001:8001
