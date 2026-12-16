FROM public.ecr.aws/docker/library/python:3.11-slim

WORKDIR /app

# Path-touch for CD change detection (Studio/apps/api/) — no behavior change.
# No apt-get — kaniko build pods in argo-workflows only have egress to :443
# (bt-devprod-ai-platform-internal:
#  k8s/base/argo-workflows/network-policies.yaml allow-egress-https).
# deb.debian.org uses HTTP :80, so apt fails in-cluster. All requirements.txt
# deps publish manylinux wheels; pip install over PyPI (HTTPS) is sufficient.
# postgresql-client is not needed — DB access is via asyncpg/IAM, not psql.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Shared feature-flags lib (repo-root libs/python/feature-flags). Build context
# is apps/api/, so the platform pipeline's stage-shared-libs step (ci.yaml
# stageLibs) copies it to vendor/feature-flags before kaniko. Local manual
# builds must stage the same path first — see Studio/cicd/ci.yaml.
COPY vendor/feature-flags /tmp/feature-flags
RUN pip install --no-cache-dir /tmp/feature-flags && rm -rf /tmp/feature-flags

# Shared observability lib (repo-root libs/python/observability) — structured
# logging + CloudWatch EMF metrics. Staged the same way as feature-flags above.
COPY vendor/observability /tmp/observability
RUN pip install --no-cache-dir /tmp/observability && rm -rf /tmp/observability

# Pre-bake the fastembed model into /app/.cache/fastembed so HuggingFace Hub
# is never contacted at runtime (build pods have HTTPS egress; prod pods may not).
# FASTEMBED_CACHE_PATH is set as an ENV so it persists to the running container.
ENV FASTEMBED_CACHE_PATH=/app/.cache/fastembed
ARG EMBEDDING_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('${EMBEDDING_MODEL_NAME}')"

# Create non-root user and hand the fastembed cache to them so runtime
# writes (lock files, metadata) don't fail with a permission error.
RUN adduser --disabled-password --gecos '' appuser && \
    chown -R appuser:appuser /app/.cache

# Copy application code
COPY . .

# Switch to non-root user
# nosemgrep: dockerfile.security.missing-user.missing-user
USER appuser

# Expose port
EXPOSE 8000

# Default CMD for docker-compose local dev (--reload). K8s overrides via
# serverCommand in Studio/cicd/ci.yaml (no --reload in cluster).
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
