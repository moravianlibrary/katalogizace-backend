# Stage 1 - install dependencies (uv sync)
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    git \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

WORKDIR /src
COPY pyproject.toml alembic.ini uv.lock /src/
RUN uv sync --locked --no-dev

# Stage 2 - copy installed dependencies 
# if no dependency is updated, the first stage will be cached
FROM base AS runner
COPY app /src/app/
COPY scripts/seed_roles_permissions.py scripts/seed_cities_marc_lookup_table.py /src/scripts/

# Create a non-root user
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /src

USER appuser
WORKDIR /src

# The command is defined in the Helm chart / Deployment
