# =============================================================================
# CI/CD lint + test image — bounded by Studio GH Actions PR gates today
# =============================================================================
# api-test is what `make ci-api` builds. In CI the docker-shim routes that
# build through kaniko. web-test is a local `docker build --target web-test`.
# CI runs `make ci-web` in node:22.23.4-alpine instead, so Kaniko does not
# snapshot node_modules. Keep this stage's web RUN steps in step with that
# target. build:internal stays in apps/web/Dockerfile only — the PR image
# validation is the compile gate.
#
# This Dockerfile matches the existing GH Actions stopgaps 1:1 — no more
# strict, no less. Build context is the repo root (one level above Studio/),
# so libs/python/{observability,feature-flags} (siblings of Studio/) are
# reachable via COPY. All other COPY paths below are prefixed with Studio/.
#
# Coverage map:
# +---------------------+-------------------------------+----------------------+
# | Stopgap             | Gated steps                   | Stage in this image  |
# +=====================+===============================+======================+
# | studio-api.yml      | pip install reqs + test reqs; | api-test             |
# |                     | pytest tests/ [blocking]      |   (stage 1)          |
# +---------------------+-------------------------------+----------------------+
# | studio-web.yml      | yarn install --immutable;     | web-test             |
# |                     | format:check; lint            |   (stage 2)          |
# |                     | next build (build:internal)   | apps/web/Dockerfile  |
# +---------------------+-------------------------------+----------------------+
# | studio-web-e2e.yml  | Playwright feature coverage   | Separate GH check    |
# +---------------------+-------------------------------+----------------------+
#
# Yarn install uses @yarnpkg/cli-dist (NOT corepack) — same kaniko-safe
# path as Studio/apps/web/Dockerfile. corepack fetches yarnpkg.com which
# 404s through the build proxy.
# =============================================================================

# Node base for web-test — declared before any FROM so FROM ${NODE_IMAGE}
# can see it (Docker global-ARG rule). Same pin as Studio/apps/web/Dockerfile;
# bump both when upgrading.
ARG NODE_IMAGE=public.ecr.aws/docker/library/node:22.23.4-alpine

# -----------------------------------------------------------------------------
# Stage 1: Python — studio-api pytest (blocking)
# -----------------------------------------------------------------------------
FROM public.ecr.aws/docker/library/python:3.11-slim AS api-test

WORKDIR /repo
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# No apt-get — kaniko build pods only have HTTPS egress; deb.debian.org
# is HTTP :80. All deps publish manylinux wheels via PyPI HTTPS.
COPY Studio/apps/api/requirements.txt Studio/apps/api/requirements-test.txt ./apps/api/
RUN pip install --no-cache-dir \
        -r apps/api/requirements.txt \
        -r apps/api/requirements-test.txt

COPY libs/python/feature-flags ./libs/python/feature-flags
RUN pip install --no-cache-dir ./libs/python/feature-flags && rm -rf ./libs/python/feature-flags

COPY libs/python/observability ./libs/python/observability
RUN pip install --no-cache-dir ./libs/python/observability && rm -rf ./libs/python/observability

COPY Studio/apps/api/ ./apps/api/
WORKDIR /repo/apps/api

RUN python -m pytest tests/ -v --tb=short

# -----------------------------------------------------------------------------
# Stage 2: Node — studio-web format + lint + smoke build (all gating)
# -----------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS web-test

WORKDIR /repo
ENV HUSKY=0 \
    CI=true \
    NEXT_TELEMETRY_DISABLED=1 \
    YARN_ENABLE_GLOBAL_CACHE=false

# Yarn Berry version is INLINED (not an ARG): node:22.23.4-alpine exports
# ENV YARN_VERSION=<classic> and kaniko expands ${YARN_VERSION} in RUN
# against that ENV, not a Dockerfile ARG. Same dodge as apps/web/Dockerfile.
RUN rm -f /usr/local/bin/yarn /usr/local/bin/yarnpkg \
 && npm install --global @yarnpkg/cli-dist@3.5.1 \
 && ln -sf "$(npm root -g)/@yarnpkg/cli-dist/bin/yarn.js" /usr/local/bin/yarn \
 && chmod +x /usr/local/bin/yarn \
 && yarn --version

COPY Studio/package.json Studio/yarn.lock Studio/.yarnrc.yml Studio/turbo.json ./
COPY Studio/apps/web/package.json ./apps/web/
COPY Studio/.yarn/patches ./.yarn/patches
RUN yarn install --immutable

COPY Studio/apps/web ./apps/web

# Vendored shared TS libs — this stage's build context is the repo root (see
# header comment), so npm_libs/ is reachable directly, unlike the production
# apps/web/Dockerfile (context: Studio/) which needs ci.yaml's `stageLibs`
# step to populate Studio/vendor/ first. Land it at the same ./vendor/<name>
# path apps/web/tsconfig.json's path alias expects either way, so both
# Dockerfiles resolve @okta-one/* imports identically.
COPY npm_libs/conversation ./vendor/conversation

# Same default `make ci-web` exports. format/lint do not bake it; the
# production image does, via apps/web/Dockerfile build args.
ARG NEXT_PUBLIC_BASE_URL=http://localhost:3000
ENV NEXT_PUBLIC_BASE_URL=${NEXT_PUBLIC_BASE_URL}

RUN yarn workspace @open-agent-platform/web format:check
RUN yarn workspace @open-agent-platform/web lint
