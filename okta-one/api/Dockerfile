# =============================================================================
# Stage 1: builder — installs dependencies into an isolated virtual environment
# =============================================================================
FROM public.ecr.aws/docker/library/python:3.12-slim AS builder

WORKDIR /app/api

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY libs/python/observability/ /app/libs/python/observability/
COPY libs/python/feature-flags/ /app/libs/python/feature-flags/

COPY api/pyproject.toml api/uv.lock api/README.md ./
RUN uv sync --frozen --no-cache --no-dev

# =============================================================================
# Stage 2: runtime — minimal production image
# =============================================================================
FROM public.ecr.aws/docker/library/python:3.12-slim AS runtime

WORKDIR /app/api

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY --from=builder --chown=appuser:appgroup /app/api/.venv /app/api/.venv

COPY --chown=appuser:appgroup api/src/ src/

ENV PATH="/app/api/.venv/bin:$PATH" \
    PYTHONPATH="/app/api/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
