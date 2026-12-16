# =============================================================================
# IDGW - Identity Gateway
# =============================================================================
# Runtime only. Lint and test stages live in cicd/Dockerfile.
# Build context is the repo root.
# =============================================================================

# TODO we may want to revisit chainguard 3.13 access and see if running chainguard images is a hard requirement
FROM public.ecr.aws/docker/library/python:3.13-slim AS base

WORKDIR /app

COPY common/requirements.txt ./common-requirements.txt
COPY idgw/requirements.txt ./idgw-requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r common-requirements.txt \
    && pip install --no-cache-dir -r idgw-requirements.txt

COPY common/src/ .
COPY idgw/src/ .

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

FROM base AS runtime

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid appuser --shell /bin/bash --create-home appuser

USER appuser

EXPOSE 8003

CMD ["uvicorn", "okta.tdi.external.idgw.main:app", "--host", "0.0.0.0", "--port", "8003"]
