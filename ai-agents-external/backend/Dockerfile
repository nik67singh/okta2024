# =============================================================================
# BACKEND - LangGraph Agent Worker
# =============================================================================
# Runtime only. Lint and test stages live in cicd/Dockerfile.
# Based on the official langchain/langgraph-api image which bundles
# langgraph-runtime-postgres (not available on PyPI).
# Build context is the repo root so that common/ shared modules are accessible.
# =============================================================================

FROM langchain/langgraph-api:0.8.5-py3.13-wolfi AS base

# Wolfi apk pre-installs many Python packages (aiohttp, jmespath, psycopg, etc.)
# at the OS level, so pip sees them as "already satisfied" and skips them —
# leaving apk-managed versions that aren't reliably importable at runtime.
# --ignore-installed forces pip to own every package we declare.
COPY common/requirements.txt /api/common-requirements.txt
RUN pip install --no-cache-dir --ignore-installed -r /api/common-requirements.txt

COPY backend/requirements.txt /api/backend-requirements.txt
RUN pip install --trusted-host download.pytorch.org --trusted-host download-r2.pytorch.org --no-cache-dir --ignore-installed -r /api/backend-requirements.txt

COPY common/src/ /api/
COPY backend/src/ /api/
COPY backend/resources/ /api/resources/
COPY backend/langgraph.json /api/langgraph.json

COPY support/src/ /support/
COPY support/resources/ /support/resources/

ENV LOG_HANDLERS=inherit \
    SENTENCE_TRANSFORMERS_HOME=/api/st_cache \
    SPACY_HOME=/api/spacy_cache \
    HF_HUB_DISABLE_PROGRESS_BARS=true \
    LANGSERVE_GRAPHS='{"cs_agent_external":"./okta/tdi/external/backend/agent.py:agent_graph"}' \
    LANGGRAPH_HTTP='{"app":"./okta/tdi/external/backend/endpoint.py:app"}'


FROM base AS local

RUN pip install --no-cache-dir "langgraph-cli[inmem]==0.4.24"

COPY local/prisma_certificates.pem /api/prisma_certificates.pem
ENV SSL_CERT_FILE=/api/prisma_certificates.pem \
    SENTENCE_TRANSFORMERS_HOME=/tmp/st_cache \
    SPACY_HOME=/tmp/spacy_cache

EXPOSE 8002

ENTRYPOINT ["langgraph", "dev", "--no-browser", "--host", "0.0.0.0", "--port", "8002"]
