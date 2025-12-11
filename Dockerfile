FROM ghcr.io/vojtam/katalogizace-base:0.1 AS base

COPY app /src/app/

# Create a non-root user
RUN useradd -m -u 1000 appuser
USER appuser