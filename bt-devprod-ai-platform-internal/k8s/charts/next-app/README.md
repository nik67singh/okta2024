# next-app

Generic Helm chart for **Next.js 20+ App Router (standalone output)** services
on the internal AI agent platform. Sister chart to `ai-agent`; same shape, but
tailored for Next.js — no LangGraph wiring, port 3000 default, build-time vs
runtime env separation.

## Use case

Use `next-app` when a product's `cicd/ci.yaml` declares a service like:

```yaml
- name: frontend
  type: service
  helmChart: next-app
  port: 3000
  ingress: true
```

okta-one's `frontend` is the first consumer; future products with Next.js
frontends use the same chart by setting `helmChart: next-app` in their
`ci.yaml`.

## Products-driven, never hardcoded

Every resource name in this chart derives from `.Values.name` (set by the
appset-plugin from `<product>-<service>`) and `.Values.namespace` (defaults
to product slug). The chart **never** hardcodes `okta-one`, `frontend`, or
any other product/service slug. Products onboarded later get the same chart
with different values.

## What this chart renders

| Resource | Purpose | When |
|---|---|---|
| `Namespace` | Per-product namespace with `agents-platform: "true"` label + `istio-injection: enabled` | If `createNamespace: true` (default) |
| `ServiceAccount` | Pod identity (no IAM annotation — Pod Identity Association handled at platform level) | Always |
| `Rollout` (Argo) | Canary deployment with optional Istio traffic-shifting | Always |
| `Service` (stable + canary) | ClusterIP services, port 3000 | Always |
| `VirtualService` (Istio) | Public ingress at `.ingress.host` OR mesh-only routing | If `ingress.enabled` or `rollout.istio.enabled` |
| `ExternalSecret` | Pulls runtime secrets from AWS Secrets Manager via ESO | If `extraSecretKeys` non-empty or `database.enabled` |
| `HorizontalPodAutoscaler` | CPU + memory based scaling | If `hpa.enabled` |
| `PodDisruptionBudget` | Min-availability guard for voluntary disruptions | If `pdb.enabled` |
| `PeerAuthentication` (Istio) | Strict mTLS within the namespace | If `peerAuthentication.enabled` |
| `AuthorizationPolicy` (Istio) | Mesh access control — products-driven allowed-namespaces list | Always |
| AppConfig Agent sidecar + `emptyDir` cache | AWS AppConfig feature flags (DPE-437), port 2772, via the shared [`appconfig-agent`](../appconfig-agent/README.md) library (`file://` dependency). Per-service opt-in (`cicd/ci.yaml` `appconfig: true`); 443 egress already allowed by `product-namespace` | If `appconfig.enabled` |
| `NetworkPolicy` (10 rules) | L3/L4 backstop: deny-all + targeted allows | If `networkPolicy.enabled` |
| `AnalysisTemplate` (Argo Rollouts) | Background success-rate + p99 latency check during canary | If `rollout.analysis.enabled` and ingress/Istio routing is on |

## Key differences from `ai-agent`

| Concern | `ai-agent` | `next-app` |
|---|---|---|
| Default port | 8000 | 3000 |
| Default health path | `/healthz` | `/` (Next.js home page; override via `probes.healthPath`) |
| LangGraph env vars | Injected by chart | Not injected (frontends don't talk to LLMs directly) |
| Redis sidecar | Optional (`langgraph.enabled`) | Not present |
| PgBouncer / RDS auth init container | Optional | Not present |
| `ExternalSecret` | Always rendered | Only if `extraSecretKeys` or `database.enabled` |
| KEDA queue-depth scaling | Supported | Skipped — Next.js apps don't have a queue metric |
| Default rollout latency threshold | 30s (LLM workloads tolerate slow) | 1s (Next.js SSR should be fast) |
| `readOnlyRootFilesystem` | true | false (Next.js writes `.next/cache` for ISR) |
| `runAsUser` / `runAsGroup` | 65532 (nonroot) | 1001 (matches Next.js Dockerfile-recommended `nextjs` user) |

## Build-time vs runtime env

Next.js distinguishes:

- **`NEXT_PUBLIC_*`** — substituted into the JS bundle at **build time**.
  Changing them requires a new image build. Set in the okta-one `Dockerfile`
  build args + the platform's build pipeline; they do **not** flow through
  this chart's `env` values.
- **Everything else** (`NODE_ENV`, custom `NEXT_PRIVATE_*`, OAuth secrets,
  database creds) — read at **runtime**. Set via this chart's `env` and
  `extraSecretKeys` values.

Don't put `NEXT_PUBLIC_*` in this chart's `env`; you'll waste bytes on a
no-op pod env var while the actual baked-in value comes from build time.

## Values you'll usually override

Set per service via the appset-plugin valuesObject. Required:

```yaml
name: okta-one-frontend          # appset-plugin sets from <product>-<service>
namespace: okta-one              # appset-plugin sets from products.yaml.namespace
image:
  repository: 814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one/frontend
  tag: sha-abc1234-42
ingress:
  enabled: true
  host: one.dev.atko.ai          # set per env
  gateway: istio-ingress/agents-gateway
cluster: platform-pipeline-eks-cluster-dev   # for AnalysisRun queries
```

Optional per-service:

```yaml
hpa:
  minReplicas: 2
  maxReplicas: 10
extraSecretKeys:
  - envVar: NEXT_PRIVATE_OAUTH_CLIENT_SECRET
    secretKey: oauth_client_secret
    smProperty: OAUTH_CLIENT_SECRET
secretKey: ai-platform-internal/dev/okta-one/frontend
additionalAllowedNamespaces:
  # Add cross-product callers if SSR fetches a sibling product's API directly.
  - other-product
```

## Frontend repo contract — the canonical Dockerfile + ci.yaml shape

The platform pipeline (`agents-platform-workflow-templates`) and this chart
together impose a contract on every product repo's frontend service. Follow
the patterns below verbatim unless you have a specific reason to deviate;
divergence has historically been the source of subtle build/deploy
mismatches that don't surface until the first prod-tag push.

### Contract — non-negotiable

1. **The Dockerfile MUST be self-contained, multi-stage Next.js standalone.**
   The pipeline's `npm-build-frontend` step runs `npm ci && npm run build` on
   the workspace volume for fast-fail validation, but the kaniko
   `docker-build-service` step that produces the deployed image does NOT
   read the workspace's `.next/`. The image must build everything inside
   the Dockerfile. If your Dockerfile expects a pre-built `.next/` on the
   build context, the deploy is racy and will eventually break.
2. **`output: 'standalone'` in `next.config.js`.** The chart's runtime
   container expects `node server.js` from `/app/.next/standalone/`. Without
   the standalone build, the image runs `next start` which the chart isn't
   sized for and which doesn't work in read-mostly filesystems.
3. **Listen on `0.0.0.0:3000`** at runtime. Chart defaults `service.port: 3000`
   and pod `env.HOSTNAME: 0.0.0.0`; matching that in the image keeps the
   chart values honest.
4. **`/api/health` route returns 200 OK as soon as the server boots.**
   Chart probes default to `/` (always 200 from a Next.js app) but route
   `/` is heavy — switch `probes.healthPath: /api/health` once the route
   exists. Implement it as `src/app/api/health/route.ts` with a constant
   `200 OK` body so it doesn't depend on downstream services.
5. **`NEXT_PUBLIC_*` env vars are build args.** Pass them to `docker build`
   via `--build-arg`. Do NOT put them in the chart's `.Values.env` — Next.js
   bakes them into the JS bundle at build time, and a runtime pod env var
   with the same name is a wasted byte that doesn't affect the bundle.

### Canonical `frontend/Dockerfile` — pick A or B based on repo layout

Two Dockerfile shapes are supported. **Pick A or B based on whether the repo
uses npm workspaces (monorepo) or a single-package frontend.** The chart
honors whatever `CMD` the image sets, so both work end-to-end as long as the
image listens on `:3000`.

#### Variant A — npm workspaces / monorepo (okta-one's actual shape)

When the frontend is one of several workspaces under a repo-root
`package.json` with `"workspaces": ["frontend", ...]`, Next.js's standalone
tracer puts `server.js` under `/app/<workspace-name>/`, NOT `/app/`. The
runtime stage and `CMD` reflect this. The build context is the repo root so
sibling workspaces (e.g. `libs/`) and the root lockfile are visible.

```dockerfile
# syntax=docker/dockerfile:1.7
# Build context: monorepo root.
# Build:  docker build -f frontend/Dockerfile -t okta-one-frontend .
#
# Stage 1: install workspace deps from the committed lockfile.
FROM node:20-alpine AS deps
WORKDIR /app
ENV HUSKY=0
COPY package.json package-lock.json ./
COPY frontend/package.json ./frontend/
# Add additional workspace package.json files here when the repo grows
# (e.g.   COPY libs/some-shared-pkg/package.json ./libs/some-shared-pkg/  )
# so npm ci sees the full dependency graph.
RUN npm ci --no-audit --no-fund --ignore-scripts

# Stage 2: build the Next.js app (standalone output).
FROM node:20-alpine AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# NEXT_PUBLIC_* must arrive as build args — they bake into the JS bundle.
# Add an ARG for every NEXT_PUBLIC_ var the app reads at build time. The
# platform pipeline threads ci.yaml's `buildArgs` block (top-level merged
# with `envOverrides.<env>.buildArgs`) through kaniko's --build-arg flags
# in both the no-push validation build AND the push run that produces the
# deployed image.
ARG NEXT_PUBLIC_API_BASE_PATH
ENV NEXT_PUBLIC_API_BASE_PATH=${NEXT_PUBLIC_API_BASE_PATH}
COPY --from=deps /app/node_modules           ./node_modules
COPY --from=deps /app/frontend/node_modules  ./frontend/node_modules
COPY package.json package-lock.json ./
COPY frontend ./frontend
# Sibling workspaces the frontend imports from must be COPYed in too:
# COPY libs ./libs
RUN npm run build --workspace=frontend

# Stage 3: minimal runtime.
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

# uid 1001 matches chart's runAsUser/runAsGroup. Group name is convention.
RUN addgroup --system --gid 1001 nodejs \
 && adduser  --system --uid 1001 --ingroup nodejs nextjs

# Standalone output mirrors the monorepo layout under .next/standalone,
# so the entrypoint lives at /app/frontend/server.js.
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/frontend/.next/static     ./frontend/.next/static
COPY --from=builder --chown=nextjs:nodejs /app/frontend/public           ./frontend/public

USER 1001:1001
EXPOSE 3000
CMD ["node", "frontend/server.js"]
```

> **Alternative — committed `.env.production`.**
> If a product prefers to manage public env vars via a committed file rather
> than `cicd/ci.yaml`'s `buildArgs:`, you can omit the ARGs and instead
> commit a `frontend/.env.production` file that the Dockerfile COPYs into
> the runtime stage. Next.js inlines `NEXT_PUBLIC_*` from `.env.production`
> at build time, and reads non-public vars (e.g. `API_INTERNAL_URL`) from
> it at server start. Tradeoff: `NEXT_PUBLIC_*` values are identical across
> dev/uat/prod (since the file ships with the image). Workable when the
> only public vars are env-agnostic; the `buildArgs:` path is the right
> answer when they need to differ per env. Add a `COPY --from=builder
> --chown=nextjs:nodejs /app/frontend/.env.production
> ./frontend/.env.production` line in the runtime stage to enable.

#### Variant B — single-package frontend repo

When `frontend/` is the entire repo (no monorepo), `server.js` lands at
`/app/server.js`:

```dockerfile
# syntax=docker/dockerfile:1.7
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:20-alpine AS builder
WORKDIR /app
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup --system --gid 1001 nodejs \
 && adduser  --system --uid 1001 --ingroup nodejs nextjs
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static     ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public           ./public
USER 1001:1001
EXPOSE 3000
CMD ["node", "server.js"]
```

### Canonical `next.config.ts` (BFF pattern — recommended)

okta-one's production architecture uses Next.js API routes as a
Backend-For-Frontend: each `src/app/api/<route>/route.ts` calls FastAPI
**server-side** via `process.env.API_INTERNAL_URL`. The browser only ever
talks to Next.js; FastAPI never gets a public ingress.

The dev-time rewrite below proxies `/api/v1/*` straight to FastAPI for
debugging without writing a BFF route per endpoint, but production has no
runtime rewrite — every browser-facing path under `/api/*` is a real
Next.js route handler.

```ts
import path from 'node:path';
import type { NextConfig } from 'next';

const isDev = process.env.NODE_ENV === 'development';

const nextConfig: NextConfig = {
  output: 'standalone',     // REQUIRED for the chart's runtime image shape

  // Required for npm workspaces (Variant A above): point Next at the
  // monorepo root so the standalone tracer picks up hoisted node_modules.
  // Drop this line for single-package repos (Variant B).
  outputFileTracingRoot: path.join(__dirname, '..'),

  // Dev-only: proxy /api/v1/* directly to FastAPI without going through a
  // BFF route. In production, Next.js BFF routes (src/app/api/<route>/
  // route.ts) call FastAPI server-side over API_INTERNAL_URL — the browser
  // never hits the internal network directly.
  async rewrites() {
    if (!isDev) return [];
    return [
      {
        source: '/api/v1/:path*',
        destination: `${process.env.API_INTERNAL_URL ?? 'http://localhost:8000'}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
```

`API_INTERNAL_URL` is a **runtime** env var (it differs per env: dev/uat/prod
api `Service`'s ClusterIP DNS), wired through this chart's `.Values.env`
or `cicd/ci.yaml`'s `env:` block. The api `Service` is internal-only —
NEVER expose it via ingress.

#### Canonical `next.config.js` — single-package alternative

For Variant B (single-package), drop `outputFileTracingRoot` and use plain JS:

```js
/** @type {import('next').NextConfig} */
module.exports = {
  output: 'standalone',
  reactStrictMode: true,
};
```

### Canonical `src/app/api/health/route.ts`

```ts
// Lightweight health probe for k8s readiness/liveness. Constant 200 OK —
// must NOT depend on downstream services (calling api/db here defeats the
// purpose; downstream issues would cascade into pod restarts).
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET() {
  return new Response('OK', { status: 200, headers: { 'content-type': 'text/plain' } });
}
```

Once this route exists, set `probes.healthPath: /api/health` in the
appset-plugin valuesObject for the frontend service.

### Canonical `cicd/ci.yaml` entry for the frontend

```yaml
services:
  - name: frontend
    type: frontend             # drives setup's frontend-changes detection
    helmChart: next-app        # selects this chart in services-appset
    path: frontend             # Dockerfile + npm context (relative to repo root)
    port: 3000
    subdomain: one             # → one.dev.atko.ai / one.uat.atko.ai / one.atko.ai
    ingress: true
    rollout:
      istio:
        enabled: true          # mesh-routed canary (matches ingress.enabled flow)
    # Build args — Next.js NEXT_PUBLIC_* values per env. The platform
    # pipeline reads buildArgs and threads them through kaniko's
    # --build-arg flags. Per-env overrides via envOverrides.<env>.
    buildArgs:
      NEXT_PUBLIC_API_URL: https://one.dev.atko.ai/api
      NEXT_PUBLIC_BASE_URL: https://one.dev.atko.ai
    envOverrides:
      uat:
        buildArgs:
          NEXT_PUBLIC_API_URL: https://one.uat.atko.ai/api
          NEXT_PUBLIC_BASE_URL: https://one.uat.atko.ai
      prod:
        buildArgs:
          NEXT_PUBLIC_API_URL: https://one.atko.ai/api
          NEXT_PUBLIC_BASE_URL: https://one.atko.ai
    # Runtime env vars — read at request-handling time. Don't put
    # NEXT_PUBLIC_* here.
    env:
      API_INTERNAL_URL: http://okta-one-api.okta-one.svc.cluster.local:8000
    extraSecretKeys:
      - envVar: NEXTAUTH_SECRET
        secretKey: nextauth_secret
        smProperty: NEXTAUTH_SECRET

sharedDirs:
  - libs                       # changes to libs/ trigger frontend rebuild

```

> **`buildArgs` semantics:** the platform pipeline's `setup` template resolves
> `.buildArgs` (top-level) merged with `.envOverrides.<env>.buildArgs` per env
> (`envOverrides` wins on key collision — same precedence as the existing
> `env` + `envOverrides` runtime-env merge). The merged map is threaded
> through kaniko as `--build-arg KEY=VALUE` flags in both
> `docker-build-service` (no-push validation build) and `docker-push-service`
> (the run that produces the deployed image). Any `ARG NAME` declared in
> the Dockerfile picks up the value from this map.

### Canonical `package.json` scripts

**Workspace `frontend/package.json` (Variant A or B — same shape):**

```json
{
  "name": "frontend",
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "lint": "eslint --fix"
  }
}
```

**Repo-root `package.json` (Variant A only — monorepo):**

```json
{
  "name": "okta-one",
  "workspaces": ["api", "frontend"],
  "scripts": {
    "dev": "concurrently -n api,web -c cyan,magenta -k \"make -C api start\" \"npm run dev -w frontend\""
  }
}
```

The pipeline's `npm-build-frontend` template invokes
`npm run build --workspace=frontend` (Variant A) or `npm run build`
(Variant B) — both resolve to `next build`. Everything else is for local
dev.

## Testing locally

```bash
helm template okta-one-frontend k8s/charts/next-app \
  --set name=okta-one-frontend \
  --set namespace=okta-one \
  --set image.repository=test/okta-one-frontend \
  --set image.tag=test \
  --set ingress.enabled=true \
  --set ingress.host=one.dev.atko.ai \
  --set ingress.gateway=istio-ingress/agents-gateway \
  --set cluster=platform-pipeline-eks-cluster-dev
```

## Tickets

- BTDSO-164054 — initial chart authoring (this PR)
- BTDSO-164048 — parent epic (okta-one CI/CD platform)
