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
export S3_ACCESS_KEY=${S3_ACCESS_KEY}
export S3_SECRET_KEY=${S3_SECRET_KEY}
export POSTGRES_URI=${POSTGRES_URI}
export HATCHET_CLIENT_TLS_STRATEGY=${HATCHET_CLIENT_TLS_STRATEGY:-none}
export UDPIPE_SERVICE_URL=${UDPIPE_SERVICE_URL:-http://localhost:8001}
export S3_ENDPOINT_INTERNAL=${S3_ENDPOINT_INTERNAL}
uvx watchfiles --filter python \
  'uv run python -m app.workflows.worker'
   
