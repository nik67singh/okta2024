# =============================================================================
# API - AI Agent HTTP Interface
# =============================================================================
# Runtime only. Lint and test stages live in cicd/Dockerfile.
# Build context is the repo root so that common/ shared modules are accessible.
# =============================================================================

# LangChain Core still refs Pydantic V1 which is incompatible with Python 3.14

FROM public.ecr.aws/docker/library/python:3.13-slim AS base

WORKDIR /app

COPY common/requirements.txt ./common-requirements.txt
COPY api/requirements.txt ./api-requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r common-requirements.txt \
    && pip install --no-cache-dir -r api-requirements.txt

COPY common/src/ .
COPY api/src/ .

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app


FROM base AS runtime

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid appuser --shell /bin/bash --create-home appuser

USER appuser

EXPOSE 8001

CMD ["uvicorn", "okta.tdi.external.api.endpoint:app", "--host", "0.0.0.0", "--port", "8001"]
