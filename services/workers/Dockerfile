FROM ghcr.io/astral-sh/uv:python3.13-bookworm AS base

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONIOENCODING=utf-8

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY services/workers/ services/workers/
COPY services/shared/ services/shared/

RUN uv sync --frozen --no-dev --project services/workers


ENV PATH="/app/.venv/bin:${PATH}"
WORKDIR /app/services/workers

CMD ["python", "worker.py"]
