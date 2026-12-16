# syntax=docker/dockerfile:1.7
# =============================================================================
# Studio web — Next.js 15 (yarn workspaces / turbo monorepo)
# =============================================================================
# Path-touch for CD change detection (Studio/apps/web/) — no behavior change.
# Build context: Studio/ (the yarn workspaces root).
# Run from repo root:
#   docker build -f Studio/apps/web/Dockerfile -t okta-one-studio-web Studio/

# Node base image — referenced in deps/builder/runner stages so they stay
# in lockstep. Bump together when upgrading.
ARG NODE_IMAGE=public.ecr.aws/docker/library/node:22.23.4-alpine

# -----------------------------------------------------------------------------
# Stage 1 — install workspace deps
# -----------------------------------------------------------------------------
# Yarn 3.x is installed from `@yarnpkg/cli-dist` via npm (the bare `yarn`
# package on npm is yarn-classic v1.x; Berry releases ship under the scoped
# package). Two reasons we don't use corepack here:
#   1. corepack fetches yarn binaries from yarnpkg.com, which 404s through
#      the build environment's proxy.
#   2. `npm install -g` uses registry.npmjs.org and works.
# This route also avoids `apk add curl tar` — that path trips the kaniko +
# musl libz collision on Alpine 3.21+ where kaniko leaks a glibc-built
# libz.so.1 into the alpine fs, causing musl-linked curl to fail with
# `Error relocating libz.so.1: __snprintf_chk: symbol not found`.
FROM ${NODE_IMAGE} AS deps
WORKDIR /app
ENV HUSKY=0 \
    YARN_ENABLE_GLOBAL_CACHE=false

# Yarn Berry version is INLINED, not an ARG, because node:22.23.4-alpine exports
# `ENV YARN_VERSION=<classic-version>` (currently 1.22.22) tracking the
# bundled yarn classic. Kaniko expands `${YARN_VERSION}` in RUN against
# that ENV — not against a Dockerfile ARG — so an ARG with a default of
# 3.5.1 silently loses to the base image's ENV at build time. Inlining
# the version dodges the collision entirely. Bump in place when upgrading.
#
# node:22.23.4-alpine ships yarn classic (1.x) at /usr/local/bin/yarn — we need
# to replace it with yarn 3.x. `@yarnpkg/cli-dist` doesn't declare a `bin`
# field, so npm doesn't auto-create the symlink, and won't overwrite the
# existing classic binary; remove it first, then install + link manually.
RUN rm -f /usr/local/bin/yarn /usr/local/bin/yarnpkg \
 && npm install --global @yarnpkg/cli-dist@3.5.1 \
 && ln -sf "$(npm root -g)/@yarnpkg/cli-dist/bin/yarn.js" /usr/local/bin/yarn \
 && chmod +x /usr/local/bin/yarn \
 && yarn --version

COPY package.json yarn.lock .yarnrc.yml turbo.json ./
COPY apps/web/package.json ./apps/web/
COPY .yarn/patches ./.yarn/patches
RUN yarn install --immutable

# -----------------------------------------------------------------------------
# Stage 2 — build the Next.js app (standalone output)
# -----------------------------------------------------------------------------
# NEXT_PUBLIC_* vars are inlined into the JS bundle at `next build` time —
# they MUST come through kaniko --build-arg flags driven by
# Studio/cicd/ci.yaml's envOverrides.<env>.buildArgs block, NOT runtime env.
# Defaulting to localhost so a vanilla `docker build` without --build-arg
# still produces a runnable dev image instead of one that redirects to the
# wrong env's hostname.
FROM deps AS builder
ARG NEXT_PUBLIC_BASE_URL=http://localhost:3000
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXT_PUBLIC_BASE_URL=${NEXT_PUBLIC_BASE_URL}

COPY apps/web ./apps/web
# Vendored shared TS libs. Context is Studio/, so repo-root libs/ and
# npm_libs/ are unreachable; apps/web/tsconfig.json path-aliases @okta-one/*
# to ./vendor first (this dir), then the repo-root source as a local-dev
# fallback. The platform pipeline's stage-shared-libs step populates
# Studio/vendor from ci.yaml `stageLibs` before the build. For a manual
# local image build, first run:
#   cp -R libs/typescript/feature-flags Studio/vendor/feature-flags
#   cp -R npm_libs/conversation Studio/vendor/conversation
COPY vendor ./vendor
RUN yarn workspace @open-agent-platform/web build:internal

# -----------------------------------------------------------------------------
# Stage 3 — runtime: standalone server, non-root
# -----------------------------------------------------------------------------
# `next build` with output: 'standalone' produces a self-contained server
# at .next/standalone with only the node_modules Next.js traced as required.
# Same NODE_IMAGE base as deps/builder so musl semantics stay consistent.
FROM ${NODE_IMAGE} AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000

RUN addgroup --system --gid 1001 nodejs \
 && adduser --system --uid 1001 nextjs

COPY --from=builder --chown=nextjs:nodejs /app/apps/web/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=builder --chown=nextjs:nodejs /app/apps/web/public ./apps/web/public

USER nextjs
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
