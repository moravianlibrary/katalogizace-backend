
FROM ghcr.io/astral-sh/uv:python3.12-bookworm AS base

# Install ca-certificates and openssl for SSL/TLS connections
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    openssl \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

WORKDIR /app

COPY pyproject.toml uv.lock ./

COPY services/shared services/shared
COPY services/api services/api

RUN uv sync --frozen --no-dev --project services/api


ENV PATH="/app/.venv/bin:${PATH}"
WORKDIR /app/services/api

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]