FROM ghcr.io/vojtam/katalogizace-base:0.2 AS base

COPY app /src/app/

# Create a non-root user
RUN useradd -m -u 1000 appuser
RUN chown -R appuser:appuser /src/.venv

USER appuser

WORKDIR /src
















