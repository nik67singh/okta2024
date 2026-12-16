# =============================================================================
# MCP Server — Unified server exposing all KB and Salesforce tools
# =============================================================================
# Runtime only. Lint and test stages live in cicd/Dockerfile.
# Build context is the repo root so that common/ shared modules are accessible.
# =============================================================================

FROM public.ecr.aws/docker/library/python:3.13-slim AS base

WORKDIR /app

COPY common/requirements.txt ./common-requirements.txt
COPY mcp/requirements.txt ./mcp-requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r common-requirements.txt \
    && pip install --no-cache-dir -r mcp-requirements.txt

COPY common/src/ .
COPY mcp/src/ .

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app


FROM base AS runtime

RUN groupadd --gid 1001 appuser \
    && useradd --uid 1001 --gid appuser --shell /bin/bash --create-home appuser

USER appuser

EXPOSE 8004

CMD ["python", "-c", "from okta.tdi.external.mcp.server import main; main()"]
