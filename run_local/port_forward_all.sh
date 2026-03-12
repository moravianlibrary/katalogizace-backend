#!/bin/sh

run_if_exists() {
  if [ -f "$1" ]; then
    sh "$1" &
  else
    echo "Skipping missing script: $1" >&2
  fi
}

run_if_exists "./port_forward_minio_svc.sh"
run_if_exists "./port_forward_fastapi.sh"
run_if_exists "./port_forward_hatchet_engine.sh"
run_if_exists "./port_forward_hatchet_proxy.sh"
run_if_exists "./port_forward_minio_console.sh"
run_if_exists "./port_forward_udpipe2.sh"
run_if_exists "./port_forward_postgres.sh"
run_if_exists "./port_forward_argocd.sh"
run_if_exists "./port_forward_seaweedfs.sh"
