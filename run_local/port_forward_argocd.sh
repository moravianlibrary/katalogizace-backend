#!/bin/sh

set -euo pipefail

kubectl port-forward svc/argocd-server -n argocd 8083:443
