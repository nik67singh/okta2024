# =============================================================================
# okta-one agent — production runtime
# =============================================================================
# Multi-stage. Mirrors ai-agents-external/backend/Dockerfile (the external AI
# platform's reference pattern):
#
#   - `base` (default target, what the platform pipeline kaniko-builds)
#       FROM langchain/langgraph-api:<pinned-wolfi-tag>. The base image
#       provides the production langgraph-api server (uvicorn + ASGI app)
#       AND its own ENTRYPOINT, so this stage intentionally has NO CMD
#       override — the base image's prod entrypoint is what runs.
#       Code lives at /api/, registered with the runtime via the
#       LANGSERVE_GRAPHS / LANGGRAPH_AUTH / LANGGRAPH_HTTP env vars.
#
#   - `local` (developers only)
#       Adds langgraph-cli[inmem] for `langgraph dev` workflows on a
#       laptop. Not deployed by the platform pipeline; used by the agent
#       team for `make chat`, `make eval-*`, etc.
#
# Why FROM langchain/langgraph-api (not python:slim + langgraph-cli):
#   This is what `langgraph build` produces today (the temporary GH Actions
#   stopgap calls `langgraph build` and pushes the resulting image to
#   LangSmith). Matching the base image keeps the runtime environment
#   identical to today's deploy when we cut over to the platform's
#   in-cluster K8s deployment — same uvicorn server, same auth loading,
#   same graph spec resolution. Only the runtime host changes (LangSmith
#   → our EKS).
#
# Build context: REPO ROOT (set by platform pipeline). All source paths
# are relative to repo root, so `libs/python/observability` and
# `backend/agent/...` work without any --build-context shenanigans.
# =============================================================================

# Base image pulled directly from Docker Hub for the initial buildout.
# Move to a tooling-ECR mirror (`414348678967.dkr.ecr.us-west-2.amazonaws.com/
# langchain/langgraph-api:0.16.9-py3.12-wolfi`) before deploying to the
# internal cluster — Kyverno's `restrict-image-registries` policy blocks
# Docker Hub pulls for workload pods. Override the FROM via
# --build-arg BASE_IMAGE=<ecr-path> at that point.
#
# Pinned to py3.12 to match the GitHub Actions stopgap CI's interpreter
# (.github/workflows/agent.yml uses python-version: 3.12 for `uv sync` /
# pytest). Once platform CI runs lint+tests inside this same Dockerfile
# (mirrors external's `make ci` pattern — see
# bt-devprod-ai-platform-internal/docs/tickets/platform-pr-pipeline-unit-tests.md),
# the version skew goes away and we can reconsider bumping to 3.13.
#
# Rebuild trigger 2026-06-08: forces the platform deploy pipeline to
# rebuild this image alongside cicd/ci.yaml's new modelCaches block
# (see PR), so the resulting okta-one/agent image includes
# /storage/entrypoint.sh from the langgraph-api base + the
# fastembed_cache + spacy_cache dirs staged by stage-model-caches.
# Replaces the stale abc1880-tagged image (python:3.12-slim base, no
# /storage/entrypoint.sh) that's currently in CrashLoopBackOff on dev.
ARG BASE_IMAGE=langchain/langgraph-api:0.16.9-py3.12-wolfi
FROM ${BASE_IMAGE} AS base

# ----- Install Python dependencies --------------------------------------------
# `--ignore-installed` matches external. The base image's wolfi distro
# pre-installs some Python packages at the OS level (apk-managed); pip would
# otherwise see them as "already satisfied" and skip them, leaving versions
# that aren't reliably importable at runtime.
# `-c /api/constraints.txt` keeps our requirements.txt installs compatible
# with the base image's pinned langgraph-* / langchain-core / langsmith
# versions; without it, transitive deps from langchain-aws / langchain-openai
# could clobber those and break the runtime.
COPY backend/agent/requirements.txt /api/agent-requirements.txt
RUN pip install --no-cache-dir --ignore-installed -c /api/constraints.txt -r /api/agent-requirements.txt

# ----- Shared observability lib (local package) -------------------------------
COPY libs/python/observability /api/observability
RUN pip install --no-cache-dir /api/observability

# ----- Shared feature-flags lib (local package) -------------------------------
# Mirrors observability. langgraph.json also lists this under `dependencies`
# for the `langgraph build` path (GH Actions stopgap); this hand-written
# Dockerfile doesn't run `langgraph build`, so install it explicitly here to
# keep the platform image in parity — feature_flags is importable at runtime.
COPY libs/python/feature-flags /api/feature-flags
RUN pip install --no-cache-dir /api/feature-flags

# ----- Model caches (baked in: HF Hub blocked by corporate firewall) ----------
# fastembed + spaCy models are committed to backend/agent/{fastembed_cache,
# spacy_cache} (gitignored locally; the platform pipeline pre-stages them
# from S3 before kaniko, mirroring backend/agent/scripts/build.sh).
# /api/.cache matches ai-agents-external/backend/Dockerfile's convention.
# --chown is required so the runtime UID (65532, set by the chart) can read.
COPY --chown=65532:65532 backend/agent/fastembed_cache /api/.cache/fastembed
COPY --chown=65532:65532 backend/agent/spacy_cache     /api/.cache/spacy

# ----- Agent code -------------------------------------------------------------
# Layout under /api/ matches external's convention. LANGSERVE_GRAPHS below
# references /api/graph.py:compiled_graph; the base image's startup uses
# that env var to find + import the graph.
COPY backend/agent/graph.py        /api/graph.py
COPY backend/agent/auth.py         /api/auth.py
COPY backend/agent/agent_core/     /api/agent_core/
COPY backend/agent/langgraph.json  /api/langgraph.json

# ----- Runtime configuration --------------------------------------------------
# The base image's entrypoint reads these env vars at startup:
#   LANGSERVE_GRAPHS  — graph spec dict (name → import-path:variable)
#   LANGGRAPH_AUTH    — custom auth handler (./auth.py:auth)
#   LANGGRAPH_HTTP    — HTTP middleware ordering
# Mirrors what `langgraph build` emits from langgraph.json into the image
# environment (see `langgraph dockerfile` output as ground truth).
# Cache discovery is per-library. FASTEMBED_CACHE_PATH, HF_HOME, and
# SPACY_MODEL_PATH are each load-bearing — the libs have no Path.home()
# fallback. HOME=/api covers the next lib someone adds (transformers,
# datasets, etc.) that DOES use Path.home(). SENTENCE_TRANSFORMERS_HOME +
# SPACY_HOME track ai-agents-external/backend/Dockerfile's naming.
ENV HOME=/api \
    FASTEMBED_CACHE_PATH=/api/.cache/fastembed \
    HF_HOME=/api/.cache/huggingface \
    SENTENCE_TRANSFORMERS_HOME=/api/.cache \
    SPACY_HOME=/api/.cache/spacy \
    SPACY_MODEL_PATH=/api/.cache/spacy/en_core_web_md \
    HF_HUB_OFFLINE=1 \
    LANGGRAPH_AUTH='{"path": "/api/auth.py:auth", "disable_studio_auth": true}' \
    LANGGRAPH_HTTP='{"middleware_order": "auth_first"}' \
    LANGSERVE_GRAPHS='{"okta-one-orchestrator": "/api/graph.py:compiled_graph"}'

# Validate model caches load offline as the runtime UID. HF_HUB_OFFLINE=1
# (set above) blocks fastembed's HF Hub download path so a missing or
# unreadable cache fails the build instead of silently at first request.
# Reset to root so the `local` stage's `pip install` to system site-packages
# still works under `docker build --target local`.
USER 65532
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('sentence-transformers/all-MiniLM-L6-v2')" \
 && python -c "import os, spacy; spacy.load(os.environ['SPACY_MODEL_PATH'])"
USER root

EXPOSE 8000

# NO CMD / ENTRYPOINT here — the base image's production entrypoint runs.

# =============================================================================
# Local development stage. Build with: docker build --target local ...
# Adds the langgraph CLI dev wrapper for `langgraph dev` workflows.
# =============================================================================
FROM base AS local
# langgraph-cli[inmem] pulls langgraph-api and langgraph-runtime-inmem. Install
# under the base constraints so it cannot replace the server the base image
# ships (cli 0.4.27 required langgraph-api<0.10 and would downgrade it).
RUN pip install --no-cache-dir -c /api/constraints.txt \
    "langgraph-cli[inmem]==0.4.40" "langgraph-api==0.16.9"
ENTRYPOINT ["langgraph", "dev", "--no-browser", "--host", "0.0.0.0", "--port", "8000"]
