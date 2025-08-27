#!/usr/bin/env bash


if [[ "${1:-}" == "--port-forward" ]]; then
	sh run_local/port_forward_all.sh
fi

lms server start


set -euo pipefail
export HATCHET_CLIENT_HOST=${HATCHET_CLIENT_HOST:-127.0.0.1:7070}
export MINIO_ACCESS_KEY=${MINIO_ACCESS_KEY:-minio}
export MINIO_SECRET_KEY=${MINIO_SECRET_KEY:-minio123}
export HATCHET_CLIENT_TLS_STRATEGY=${HATCHET_CLIENT_TLS_STRATEGY:-none}
export HATCHET_CLIENT_TOKEN="eyJhbGciOiJFUzI1NiIsICJraWQiOiJxbXJiaHcifQ.eyJhdWQiOiJodHRwOi8vbG9jYWxob3N0OjgwODAiLCAiZXhwIjo0OTA5MTE4MzI3LCAiZ3JwY19icm9hZGNhc3RfYWRkcmVzcyI6ImxvY2FsaG9zdDo3MDcwIiwgImlhdCI6MTc1NTUxODMyNywgImlzcyI6Imh0dHA6Ly9sb2NhbGhvc3Q6ODA4MCIsICJzZXJ2ZXJfdXJsIjoiaHR0cDovL2xvY2FsaG9zdDo4MDgwIiwgInN1YiI6IjcwN2QwODU1LTgwYWItNGUxZi1hMTU2LWYxYzQ1NDZjYmY1MiIsICJ0b2tlbl9pZCI6IjkzNjJmMmM0LTFkYjQtNGQ0Yy05MzNiLWQzNDc0Y2Y0ZTBiOCJ9._lNbEeWQ7hsqxOUhamzf8S8GgYxAj28F-g6ADn2ZtP1ef099QSZMeDbelWlfksBBgQXWqJMdyEl7SuTLmyTaHg"
export MINIO_ENDPOINT=${MINIO_ENDPOINT:-https://localhost:9000}
uvx watchfiles --filter python \
  'uv run -m services.workers.worker' \
  services/workers services/shared
