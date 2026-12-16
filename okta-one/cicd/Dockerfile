# =============================================================================
# CI/CD lint + test image — bounded by what .github/workflows/*.yml gate today
# =============================================================================
# Two stages, both consumed by `make ci`. The platform PR pipeline
# (agents-pipeline-pr.yaml in bt-devprod-ai-platform-internal) runs
# `make ci` inside an argo-ci container; the docker-shim there routes
# `docker build` calls to kaniko. Each stage's RUN steps execute at
# BUILD TIME — any blocking RUN exit ≠ 0 aborts the build, aborts the
# workflow task, and the PR bot surfaces the last 100 lines of
# `ci-output.txt` in a <details> block.
#
# This Dockerfile matches the existing GH Actions stopgaps 1:1 — no more
# strict, no less. Anything they don't gate today, this doesn't gate.
# The wire-through plan when retiring the stopgaps is "swap runners,
# keep gates" — not "swap runners + tighten gates simultaneously".
#
# Coverage map:
# +-----------+-------------------------------+----------------------+
# | Stopgap   | Gated steps                   | Stage in this image  |
# +===========+===============================+======================+
# | api.yml   | uv sync; pytest [non-         | unified-base         |
# |           |   blocking, continue-on-error]|   (stage 1)          |
# +-----------+-------------------------------+----------------------+
# | agent.yml | uv venv + uv pip install      | unified-base         |
# |           |   (deps validated); pytest    |   (stage 1)          |
# |           |   commented out — skipped     |                      |
# +-----------+-------------------------------+----------------------+
# | frontend  | prettier --check; eslint;     | frontend-test        |
# |   .yml    | tsc --noEmit; jest [all       |   (stage 2)          |
# |           |   gated, no continue-on-error]|                      |
# +-----------+-------------------------------+----------------------+
# | studio-*  | Studio CI lives in            | api: Studio/cicd/    |
# |           | Studio/Makefile. API is       | Dockerfile api-test. |
# |           | docker build; web is          | Web: `make ci-web`.  |
# |           | `make ci-web` on Node 22.     |                      |
# +-----------+-------------------------------+----------------------+
#
# Things deliberately NOT gated here (reasoning + how to add later):
#   - ruff lint. The repo has 1200+ pre-existing violations from rules
#     selected in api/pyproject.toml; CI never previously enforced them.
#     Re-enable per-tree as the relevant team does cleanup passes.
#   - api pytest blocking. Today api.yml uses `continue-on-error: true`,
#     so test failures surface as warnings but don't gate. We mirror.
#     Remove the `|| echo ...` pattern to start blocking.
#   - agent pytest. agent.yml has it commented out (TODO: 4 broken tests
#     on the kendra-rag-fix branch). Re-enable once those land.
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Python — api (uv sync + pytest signal) + agent (uv pip install)
# -----------------------------------------------------------------------------
FROM public.ecr.aws/docker/library/python:3.12-slim AS unified-base

# Install uv — matches astral-sh/setup-uv@v5 in api.yml + agent.yml.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /repo

# api's pyproject.toml declares observability + feature-flags as
# [tool.uv.sources] path deps (`{ path = "../libs/python/<lib>" }`). uv sync
# resolves them locally — copy both libs first so they're present when sync
# runs (else uv aborts with "Distribution not found at: .../libs/python/...").
COPY libs/python/observability ./libs/python/observability
COPY libs/python/feature-flags ./libs/python/feature-flags

# api: uv sync (matches api.yml). --frozen ensures we install exactly
# what uv.lock pins, no resolution surprises.
COPY api/pyproject.toml api/uv.lock api/README.md ./api/
RUN cd api && uv sync --frozen

# api: tests + source. Separate COPY so source-only changes don't
# invalidate the dep-install layer above.
COPY api/src   ./api/src
COPY api/tests ./api/tests

# api pytest. Matches api.yml `continue-on-error: true` — runs tests,
# logs output, does NOT gate. Existing tests have fakeredis/redis-py
# version drift (~50 of 165 fail) that pre-dates this Dockerfile and is
# out of scope for the CI bootstrap. The api team should fix the env
# (likely a fakeredis pin in pyproject.toml) before flipping this to
# blocking.
RUN cd api && uv run pytest tests/unit -v --tb=short \
    || echo "::warning:: api pytest reported failures (matches api.yml continue-on-error)"

# agent: uv venv + uv pip install — matches agent.yml. Validates that
# requirements.txt resolves into a working install; pytest is NOT run
# (agent.yml has it commented out for the kendra-rag-fix tests).
#
# `uv venv --clear` (vs plain `uv venv`) makes this RUN idempotent against
# stale kaniko-cache layers in tooling ECR. We hit this on 2026-06-09 — a
# cached layer for the preceding COPY had `backend/agent/.venv` baked in
# (provenance unclear; tooling/kaniko-cache is shared across builds), and
# `uv venv` aborts when the directory already exists. `--clear` deletes any
# pre-existing .venv before recreating; no-op on a fresh build.
COPY backend/agent/requirements.txt ./backend/agent/
RUN cd backend/agent && uv venv --clear && uv pip install -r requirements.txt

# -----------------------------------------------------------------------------
# Stage 2: Node — frontend prettier + eslint + tsc + jest (all gating)
# -----------------------------------------------------------------------------
# Mirrors frontend.yml exactly. No `continue-on-error` on any of the four
# steps in the stopgap, so each is a full gate here too — any failure
# aborts the build and fails the PR.
# -----------------------------------------------------------------------------
FROM public.ecr.aws/docker/library/node:22.23.4-alpine AS frontend-test

WORKDIR /repo
ENV HUSKY=0 \
    CI=true \
    NEXT_TELEMETRY_DISABLED=1

# npm workspaces — package-lock.json at the repo root pins everything.
# npm_libs/* packages (e.g. npm_libs/conversation) are workspaces too; npm ci
# needs each one's package.json present to resolve/link the workspace, and
# frontend imports their source directly (e.g.
# SharedFeedbackWidget.test.tsx importing from
# ../../../../npm_libs/conversation/src/...), so both must be copied here —
# omitting either breaks `npx tsc --noEmit` below with a "Cannot find
# module" error.
COPY package.json package-lock.json ./
COPY frontend/package.json ./frontend/
COPY npm_libs/conversation/package.json ./npm_libs/conversation/
RUN npm ci --include=dev --no-audit --no-fund \
    && node -v \
    && npm -v \
    && pwd \
    && npm config get omit \
    && npm config get registry \
    && npm ls eslint --depth=0 || true \
    && npm ls prettier --depth=0 || true \
    && ls -la node_modules/.bin || true \
    && ls -la node_modules/.bin | grep -E 'eslint|prettier' || true \
    && node -p "require.resolve('eslint/package.json')" || true \
    && node node_modules/eslint/bin/eslint.js --version || true \
    && cd frontend && pwd && node ../node_modules/eslint/bin/eslint.js --version || true \
    && cd /repo \
    && npx --yes prettier --version || true \
    && true

COPY npm_libs ./npm_libs
COPY frontend ./frontend
WORKDIR /repo/frontend

RUN npx prettier --check .
RUN npx eslint@9 .
RUN npx tsc --noEmit
RUN npx jest --passWithNoTests
