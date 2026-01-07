#!/usr/bin/env bash


if [[ "${1:-}" == "--port-forward" ]]; then
	sh run_local/port_forward_all.sh
fi

# lms server start



set -euo pipefail

source ".env_local"
export API_BASE_URL=${API_BASE_URL}
export API_KEY=${API_KEY}
export API_MODEL=${API_MODEL}
export PASSWD_ALGORITHM=${PASSWD_ALGORITHM}
export PASSWD_SECRET_KEY=${PASSWD_SECRET_KEY}
export PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES=${PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES}
export HATCHET_CLIENT_HOST=${HATCHET_CLIENT_HOST}
export MINIO_ACCESS_KEY=${MINIO_ACCESS_KEY}
export MINIO_SECRET_KEY=${MINIO_SECRET_KEY}
export POSTGRES_URI=${POSTGRES_URI}
export HATCHET_CLIENT_TLS_STRATEGY=${HATCHET_CLIENT_TLS_STRATEGY:-none}
export UDPIPE_SERVICE_URL=${UDPIPE_SERVICE_URL:-http://localhost:8001}
export MINIO_ENDPOINT=${MINIO_ENDPOINT}
uvx watchfiles --filter python \
  'uv run python -m app.workflows.worker'
   

