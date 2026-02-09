FROM ghcr.io/astral-sh/uv:python3.13-bookworm AS base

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

WORKDIR /src
COPY uv.lock* pyproject.toml /src/
RUN uv sync --locked --no-dev

FROM base AS runner

COPY app /src/app/
COPY scripts /src/scripts/seed_cities_marc_lookup_table.py
COPY data /src/data/cities_marc_lookup_expanded.csv

# Create a non-root user
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /src

USER appuser
WORKDIR /src

# The command is defined in the Helm chart / Deployment
















