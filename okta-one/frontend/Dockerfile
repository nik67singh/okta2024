# syntax=docker/dockerfile:1.7
# Build context: monorepo root (npm workspaces).
# Run from repo root:  docker build -f frontend/Dockerfile -t okta-one-frontend .

# Stage 1: install workspace deps from the committed lockfile.
FROM public.ecr.aws/docker/library/node:22.23.4-alpine AS deps
WORKDIR /app
ENV HUSKY=0
COPY package.json package-lock.json ./
COPY frontend/package.json ./frontend/
COPY .npmrc ./
RUN npm ci --no-audit --no-fund --ignore-scripts \
 && rm -f .npmrc

# Stage 2: build the Next.js app (standalone output).
FROM public.ecr.aws/docker/library/node:22.23.4-alpine AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/frontend/node_modules ./frontend/node_modules
COPY package.json package-lock.json ./
COPY frontend ./frontend
# Shared TS libs (feature-flags) live outside the frontend/ workspace.
# frontend/tsconfig.json path-aliases @okta-one/feature-flags → ../libs/... and
# next.config.ts transpilePackages it. The files must exist in the build
# context (repo root) or `next build` fails the moment a component imports it.
# Copy only libs/typescript (the alias target) — not repo-root libs/python — to
# keep this Node image's context lean. No-op while unimported; required before adoption.
COPY libs/typescript ./libs/typescript

# NEXT_PUBLIC_* vars are inlined into the client bundle at build time. The
# platform pipeline (bt-devprod-ai-platform-internal) threads per-env values
# through kaniko --build-arg flags from cicd/ci.yaml's frontend buildArgs
# block (Pass 22 in the platform repo). The ARG must be declared HERE in the
# builder stage (after FROM, before `npm run build`) for kaniko's --build-arg
# to take effect; ENV exports it into the env Next.js reads. Defaulting to
# localhost so a vanilla `docker build` without --build-arg still produces a
# usable dev image — without this, server-side OIDC redirects (login,
# OAuth callback, logout) would fall back to localhost in non-dev clusters
# and break the auth flow. See frontend/src/lib/publicUrl.ts.
ARG NEXT_PUBLIC_BASE_URL=http://localhost:3000
ENV NEXT_PUBLIC_BASE_URL=${NEXT_PUBLIC_BASE_URL}

# Slack app ID for the "Return to Slack" deep link on /slack/connected — the
# installed Slack app differs per env, so this can't be hardcoded. See
# frontend/src/app/slack/connected/page.tsx.
ARG NEXT_PUBLIC_SLACK_APP_ID=A0C1WL5HPRS
ENV NEXT_PUBLIC_SLACK_APP_ID=${NEXT_PUBLIC_SLACK_APP_ID}

RUN npm run build --workspace=frontend

# Stage 3: minimal runtime.
FROM public.ecr.aws/docker/library/node:22.23.4-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs \
 && adduser --system --uid 1001 nextjs

# Standalone output mirrors the monorepo layout under .next/standalone,
# so the entrypoint lives at /app/frontend/server.js.
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/static ./frontend/.next/static
COPY --from=builder --chown=nextjs:nodejs /app/frontend/public ./frontend/public
# Ship the committed dev-cluster env file alongside server.js. NEXT_PUBLIC_*
# vars are already inlined at build time; non-public vars (e.g. API_INTERNAL_URL)
# are read from this file by Next.js at server start.
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.env.production ./frontend/.env.production

USER nextjs
EXPOSE 3000
ENV PORT=3000
CMD ["node", "frontend/server.js"]
