# okta-one CI/CD Manifest (`cicd/`)

This directory holds the **CI/CD contract** between okta-one and the
DevProd-owned internal AI agent platform. Specifically `ci.yaml`, which
declares okta-one's services to the platform's pipeline + GitOps stack.

If you're adding a new service, changing a port, adjusting env vars, or
bumping resource limits, you do it here.

> **Just want to ship a change to dev, uat, or prod?** See
> [`DEPLOYMENT.md`](./DEPLOYMENT.md) for the quick step-by-step guide
> (including how to check the current tags before cutting a new one,
> promoting a UAT RC to prod, a selective UAT release of only some commits,
> hotfixes, per-service `ui-v*` / `api-v*` / `agent-v*` tags, and DB
> migrations on their own `db-v*` tag).

---

## Where okta-one fits in the bigger picture

okta-one is the **first product** on the internal AI agent platform — a
shared CI/CD substrate built and operated by the BT DevProd team. The
platform is designed to host additional internal agent products over time;
each product owns its own GitHub repo and `cicd/ci.yaml` and plugs into the
shared pipeline.

```
                         ┌─────────────────────────────────────────────┐
                         │  bt-devprod-ai-platform-internal            │
                         │  (DevProd-owned platform repo)              │
                         │                                             │
                         │  • products.yaml          ← registry        │
                         │  • appset-plugin          ← reads ci.yaml   │
                         │  • Argo Workflows         ← runs pipeline   │
                         │  • Argo Events Sensors    ← triggers on push│
                         │  • ArgoCD ApplicationSet  ← syncs apps      │
                         │  • Helm charts            ← ai-agent, next-app│
                         └─────────────────────────────────────────────┘
                                          ▲
                                          │ reads cicd/ci.yaml from each product repo
                                          │
   ┌──────────────────────────────────────┼──────────────────────────────────────┐
   │                                      │                                      │
┌──┴───────────────────┐    ┌─────────────┴──────────────┐    ┌──────────────────┴──┐
│ atko-bt/okta-one     │    │ atko-bt/<product-2>        │    │ atko-bt/<product-3> │
│ (this repo)          │    │ (future)                   │    │ (future)            │
│                      │    │                            │    │                     │
│ cicd/ci.yaml ←───────┘    │ cicd/ci.yaml               │    │ cicd/ci.yaml        │
└──────────────────────┘    └────────────────────────────┘    └─────────────────────┘
```

The platform repo's `products.yaml` registry (one entry per product) controls
**which** products exist; each product's `cicd/ci.yaml` controls **which
services** exist within that product. Both files together drive what gets
deployed where.

**Companion docs:**
- Platform repo: <https://github.com/atko-bt/bt-devprod-ai-platform-internal>
- Platform repo's `CLAUDE.md` — architecture overview, AWS account map,
  ArgoCD sub-instance topology
- External-platform precedent: <https://github.com/atko-bt/litellm-infra-external/blob/main/docs/SERVICE-PREFIX-RENAME-PLAN.md>
  (the canonical multi-product architecture design)
- Epic: [BTDSO-164048](https://oktainc.atlassian.net/browse/BTDSO-164048) —
  CICD - Internal AI Agent Platform (okta-one)

---

## What `ci.yaml` is

`ci.yaml` is the **per-product service manifest** — the contract this repo
publishes to the platform pipeline. It declares:

- The **services** in this repo (`api`, `frontend`, `agent`)
- For each service: type, source path, port, ingress, env vars, secrets,
  compute requests, canary rollout steps
- Top-level shared directories that trigger cross-service rebuilds
- Karpenter NodePool sizing hints (advisory unless this product is on a
  dedicated NodePool)

The platform's `appset-plugin` fetches `cicd/ci.yaml` from this repo and uses
it to:

1. **Generate ArgoCD Applications** — one per `service` entry, named
   `okta-one-<service>`, deployed to the matching environment cluster
2. **Drive Argo Workflows pipeline parameters** — what to build, what to
   push to which ECR repo, what env vars to thread through
3. **Render Helm chart values** — port, ingress flag, env vars, etc. flow
   into the per-service Helm release (`ai-agent` or `next-app` chart)

You write `ci.yaml`; the platform does the rest.

---

## Service types

| `type` | What happens | When to use |
|---|---|---|
| `service` | Image built + pushed to ECR; deployed via ArgoCD as an Argo Rollout (canary). Renders a Helm release using `helmChart` (default `ai-agent`). Gets a K8s Service, optional Istio VirtualService for ingress, optional HPA. | Default for everything in okta-one: api (FastAPI), frontend (Next.js, `helmChart: next-app`), agent (self-hosted LangGraph runtime). |
| `job` | Image built + pushed; runs as a one-shot K8s Job (e.g. DB migrations). No long-running pod. Runs on dev merges that touch its `path:`, on full `v*` tags, and on its own `db-v*` tag. Never on `ui-` / `api-` / `agent-` tags. See [Release tags](#release-tags-full-and-per-service). | Schema migrations, one-off tasks tied to a deploy |
| `frontend` (legacy) | Originally for SPAs deployed to S3 + CloudFront on the external platform. **Do NOT use for okta-one's frontend** — it's a Next.js app running in K8s; use `type: service` + `helmChart: next-app` instead. | n/a for okta-one |

---

## Adding a new service to okta-one

1. **Create the directory and Dockerfile.** Pick a path under the repo root
   (default = the service `name`); create `<path>/Dockerfile`. The pipeline
   builds it via Kaniko in the platform's tooling cluster.
2. **Add an entry under `services:` in `ci.yaml`.** Required: `name`, `type`.
   Optional fields documented inline at the top of `ci.yaml` and in the
   reference template `ai-agents-external/cicd/ci.yaml`.
3. **Pre-create the ECR repos.** SRE owns ECR provisioning per BTI-1545
   conventions. The naming convention for the internal platform is:
   - `okta-one/<service>` — runtime image
   - `okta-one/<service>-cache` — Kaniko layer cache
   - These need to exist in **both** the dev/UAT account `814562774165`
     and the prod account `334360387253` before first build. File a BTI
     intake if not already created.
4. **Pre-create the runtime secret.** SM path:
   `ai-platform-internal/<env>/okta-one/<service>` for each of `dev`, `uat`,
   `prod`. Populated with whatever JSON keys the service reads from its env
   (DB creds, Okta credentials, third-party API keys, etc.).
5. **Open a PR.** The platform's PR pipeline runs lint + dry-build for each
   changed service. On merge to `main`, the deploy pipeline builds + pushes
   + ArgoCD syncs to dev (auto). UAT and prod progress via release tags
   (`vX.Y.Z-rcN` → uat, `vX.Y.Z` → prod) and Argo Rollouts canary steps. A
   per-service prefix (`ui-`, `api-`, `agent-`, `db-`) ships one part on its
   own. A new service gets its own prefix only if DevProd adds it to the
   platform's `products.yaml`; until then it ships on full `v*` tags. See
   [Release tags](#release-tags-full-and-per-service) and
   [`DEPLOYMENT.md`](./DEPLOYMENT.md).

Adding a new service is a `ci.yaml` PR + Dockerfile + (one-time) SRE intake
for ECR/secrets. No platform-repo changes required if the service is a normal
`service` type — the platform's generic templates pick it up.

---

## Why some `ci.yaml` fields are placeholders

Several env-specific values in `ci.yaml` are marked `TODO-when-rds-provisioned`,
`TODO-internal-langsmith-dev`, etc. These reflect dependencies on infra that
isn't fully provisioned at v1:

| Placeholder | Resolves when… |
|---|---|
| `DB_HOST`, `DB_PORT` | SRE provisions Aurora PostgreSQL for okta-one (NOT yet in BTI-1545; follow-up ticket pending) |
| `LANGSMITH_ENDPOINT` | Internal LangSmith deployment URL is finalized per env |
| `AUDIENCE`, `ISSUER`, `JWKS_URI` | Okta tenant config for okta-one is decided (per-env Okta orgs) |

When those land, the values either get set directly in `ci.yaml`'s
`envOverrides`, or the platform's chart pulls them from the runtime
Secrets Manager entry — depends on whether the value is a plain config
string (in `ci.yaml`) or sensitive (in Secrets Manager).

---

## How a deploy actually flows

```
1. Developer pushes to feature/* or main on github.com/atko-bt/okta-one
       │
       ▼
2. GitHub webhook → argo-events EventSource (tooling cluster)
       │            (BTI-1545 Ask 7 — public ingress under tooling.atko.ai)
       ▼
3. Sensor matches ref + filters → triggers Argo Workflow
       │  (workflow template: agents-pipeline-{deploy,pr}.yaml)
       ▼
4. Workflow steps (running as argo-workflows-sa in the tooling cluster):
     a. git clone okta-one repo at the pushed SHA
     b. parse cicd/ci.yaml → enumerate services
     c. for each service:
        - Kaniko build  (with okta-one/<service>-cache)
        - push image    (to okta-one/<service>:<sha>-<run>)
     d. for each `service` / `job` type:
        - update versions.yaml in platform repo (PR or commit-and-push)
        - ArgoCD Image Updater picks up new tag → triggers sync
       │
       ▼
5. ArgoCD sub-instance (argocd-{dev,uat,prod}) syncs the okta-one Application
       │  (ApplicationSet in platform repo generates one Application per
       │   product × service × env, all driven by products.yaml + ci.yaml)
       ▼
6. Argo Rollouts performs canary steps per env:
     - dev:  setWeight:100 (instant)
     - uat:  25% → 2h pause → 50% → 2h pause → 100%
     - prod: 10% → 24h → 25% → 24h → 50% → 24h → 100%
   Background AnalysisRun watches Prometheus (success rate, p99 latency).
   Auto-aborts on regression.
       │
       ▼
7. Slack notification on success/failure (deploy step in workflow template)
```

All three okta-one services (`api`, `frontend`, `agent`) follow the same
flow end-to-end on a full `v*` / `v*-rcN` tag (and on merge to `main`, for
each service whose tree changed). A per-service tag runs that flow for one
service only. See [Release tags](#release-tags-full-and-per-service). The `agent` self-hosts the LangGraph runtime in-cluster
(its container entrypoint is `langgraph up`), so it deploys exactly like
any other Python service — no LangSmith Deployments PATCH side-channel.

---

## Release tags: full and per-service

How to cut each tag is in [`DEPLOYMENT.md`](./DEPLOYMENT.md). This section is
what the tags *are* and where they're configured.

| Tag | Deploys | Runs migrations | Runs SDET postsync | Moves the pinned `ci.yaml` ref |
|---|---|---|---|---|
| `vX.Y.Z-rcN` → uat, `vX.Y.Z` → prod | All services + migrations | Yes, first | Yes | Yes |
| `ui-v…` | `frontend` | No | No | No |
| `api-v…` | `api` | No (schema-checked first) | No | No |
| `agent-v…` | `agent` | No (schema-checked first) | No | No |
| `db-v…` | `migrations` (both DBs) | Yes, only that | No | No |
| `studio-v…` (Studio product) | Studio's `api` + `web` | No (schema-checked first) | n/a | Studio's own ref |

**Where it's configured.** The prefixes aren't in this repo. They're the
`componentTags` list on okta-one's entry in the platform repo's
[`products.yaml`](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/products.yaml),
each mapping a prefix to `ci.yaml` service **names**. The same entry sets
`migrationsScope: explicit`, which gives migrations their own `db-` track.
Adding, renaming or removing a prefix (or renaming a service a prefix points
at) is a platform PR, so ask DevProd.

Introduced by DPE-567 (`ui-`), DPE-654 (`api-`, `agent-`) and DPE-759 (`db-`
plus the schema check).

**Per-service tags move images, not config.** A scoped release deliberately
doesn't re-pin okta-one's `cicd/ci.yaml` ref, because that would also apply
pending config for the services it isn't shipping. So any change to **this
file** (env vars, compute, rollout, Helm values, a new DB under `migrations`)
only takes effect in uat/prod on a full `v*` tag.

**The schema check (`api-` / `agent-`).** Before building anything, the pipeline
works out which DB each service in the release uses, from this file:

- `connections` containing `db` or `langgraph` means the service uses a DB.
- `database:` says which one. If it's not set, it's the product's runtime DB
  (`agent`).
- The `migrations` entry's `databases:` and `db/alembic.ini`'s
  `[<db>] version_locations` say where that DB's revisions live.

It then fails the release if the tagged commit has revisions in that directory
that the env hasn't applied (compared with the migrations Application's last
successful run). For okta-one: `api` → `middleware`
(`db/migrations/middleware/`), `agent` → `agent` (`db/migrations/versions/`),
`frontend` → no DB, so it's never checked.

**Studio follows okta-one's schema.** Studio has no `type: job` entry. Its
tables are okta-one migrations on the `agent` DB. The platform's
`products.yaml` sets `schemaFrom: okta-one` on Studio, so **every** uat/prod
`studio-v*` release (full included) is checked against okta-one's migrations
Application, using this file and `db/alembic.ini`. Only DBs Studio's own
services use are checked (`studio-api` → `agent`). See
[`DEPLOYMENT.md`](./DEPLOYMENT.md#studio-releases-and-the-shared-db).

**Keep `connections` / `database:` accurate.** They already drive pgbouncer and
IAM DB auth, and now they also decide which migrations block which release. A
service that reads a DB without declaring it isn't protected by the check. A
service pointed at the wrong DB is checked against the wrong revisions. Adding a
DB means: a `databases:` entry under `migrations` here, a matching `[<db>]`
section in `db/alembic.ini`, and the DB in the platform's `products.yaml`.

**Override.** If the pending migration is unrelated, a person can resubmit the
blocked workflow with `-p allow-schema-drift=true`. The Slack deploy message
flags it. See [`DEPLOYMENT.md`](./DEPLOYMENT.md#if-your-api-or-agent-tag-is-blocked-by-the-schema-check).

---

## What's intentionally **not** in `ci.yaml`

Per the products-driven architecture rule, `ci.yaml` does NOT contain:

- **Cluster names** — the platform handles per-env cluster routing via the
  ArgoCD sub-instances (`argocd-dev`, `argocd-uat`, `argocd-prod`).
- **AWS account IDs** — the platform's `products.yaml` carries
  `nonprodAccountId` and `prodAccountId` for okta-one. Don't duplicate.
- **DNS hostnames** — derived from `products.yaml` `publicSubdomain` +
  per-env suffix (`dev.atko.ai`, `uat.atko.ai`, apex `atko.ai` for prod).
  Override in `ci.yaml` only via the per-service `subdomain:` field if a
  service needs a different hostname than the product default.
- **IAM role ARNs** — assigned by the platform charts; the chart's
  `serviceaccount.yaml` template names them based on product/service slug.
- **ECR registry URLs** — the pipeline computes them from
  `products.yaml.nonprodAccountId` + service `name`.

If you find yourself wanting to put one of those in `ci.yaml`, stop and
talk to DevProd — it's likely a sign the platform should be doing that
work generically.

---

## Reference template

The external platform's product `cs-external` (which migrated from the legacy
`ai-agents` prefix) has a much more mature `cicd/ci.yaml` with full coverage
of compute overrides, rollout steps, multi-env env vars, ssmAppPrefix, and
connections wiring. Use it as the reference when you need to figure out how
to express something in our `ci.yaml`:

`<repos-root>/ai-agents-external/cicd/ci.yaml`

(NOTE: the internal `ci.yaml` schema is intentionally identical to external's
where possible. The one addition that differs: `helmChart: next-app` for
the okta-one frontend (the external repo has no Next.js K8s frontend
precedent). Everything else parallels external.)

---

## Owning team

DevProd owns the platform pipeline and the `ai-agent` / `next-app` Helm
charts. The okta-one team owns the contents of this repo, including
`cicd/ci.yaml` (it's a contract DevProd reads from, not writes to).

When in doubt:
- **`ci.yaml` shape / schema questions** → ask DevProd (we evolve the schema
  alongside the platform pipeline)
- **What env vars/secrets okta-one needs at runtime** → answer is in this
  repo (the okta-one team)
- **Pipeline doesn't fire / build fails / ArgoCD won't sync** → DevProd
  + check the Argo Workflows UI on the tooling cluster

---

## Pre-deploy punch list (DevProd ↔ okta-one)

Reviewed 2026-05-27 against the platform's [`next-app` chart contract](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/next-app/README.md#frontend-repo-contract).
Items below would block, degrade, or collide with platform-owned resources
on first end-to-end deploy. Sequence them BEFORE merging to `main` and
cutting the first dev tag.

### Frontend (`next-app` chart consumer)

1. **Add `frontend/src/app/api/health/route.ts`.** Constant `200 OK`, no
   downstream calls. The chart's probes default to `/` (heavy) — once the
   route exists, DevProd flips `probes.healthPath: /api/health` in the
   appset-plugin valuesObject. Reference shape in the next-app README's
   "Canonical `src/app/api/health/route.ts`" section.

2. ~~**Move `NEXT_PUBLIC_API_BASE_PATH` out of `envOverrides`.**~~
   *Closed 2026-06-02.* The frontend service entry now uses the canonical
   `buildArgs:` pattern under `envOverrides.<env>.buildArgs` (per-env
   `NEXT_PUBLIC_BASE_URL`), and `frontend/Dockerfile`'s builder stage
   declares `ARG NEXT_PUBLIC_BASE_URL` (with a localhost default for
   vanilla `docker build`). Per-env hostnames flow through kaniko
   `--build-arg` into the client bundle, which keeps
   `frontend/src/lib/publicUrl.ts` from falling back to localhost on
   server-side OIDC redirects (login, OAuth callback, logout). Without
   this, every non-dev cluster would break the auth flow.

3. ~~**Confirm the frontend Dockerfile matches Variant A** (npm workspaces /
   monorepo) of the next-app README's canonical Dockerfile.~~
   *Closed 2026-06-02 (after a brief re-open).* `frontend/Dockerfile`
   was upgraded on `main` to the canonical npm-workspaces multi-stage
   variant — `COPY package.json package-lock.json` + `COPY frontend ./frontend`
   + `RUN npm run build --workspace=frontend` + standalone output under
   `/app/frontend/.next/standalone`. The `ARG NEXT_PUBLIC_BASE_URL`
   addition from punch-list item 2 was preserved during the merge and
   sits in the builder stage, before `npm run build`. `cicd/ci.yaml`'s
   frontend entry uses the platform-default `context: repo` (no
   override needed) — kaniko runs from the repo root, which is what the
   workspaces Dockerfile expects.

### API (`ai-agent` chart consumer)

The api boots its config from a single AWS Secrets Manager entry — the
JSON keys inside the secret feed pydantic-settings via
`api/src/app/core/secrets.py`. `cicd/ci.yaml` declares only the SM
pointer (`AWS_SECRET_NAME` per env in `envOverrides`); the shape of the
secret value is owned by the api, NOT the platform. Adding a new
required setting is an api change + an SM populate; no `cicd/ci.yaml`
edit needed.

The API secret must contain two unrelated values: `SESSION_SECRET` signs browser
session cookies and `TOKEN_SECRET` is a Fernet key that encrypts stored OAuth
tokens. Generate the latter with `Fernet.generate_key()` and rotate both values
when migrating from the legacy shared secret; invalidate existing sessions and
encrypted Redis credential records during that rollout.

**Two platform-side dependencies, NOT product-side concerns:**

- **Pod Identity for the api ServiceAccount.** The chart-rendered SA
  needs IAM permission to `secretsmanager:GetSecretValue` on the SM
  ARN that `AWS_SECRET_NAME` points at. Tracked in the platform repo's
  SRE-asks queue (see `bt-devprod-ai-platform-internal/docs/sre-asks/`).
- **Health probe path.** The ai-agent chart defaults probes to
  `/healthz`; okta-one's api currently exposes `/api/v1/health`.
  Resolution path: either (a) the api adds a thin `/healthz` endpoint
  to match the chart default — preferred, keeps every product on the
  same convention — or (b) DevProd overrides `probes.healthPath` for
  okta-one-api in the platform's AppSet `valuesObject`. Preference
  (a) so this stays a no-op contract.

### `infra/` collisions with platform-owned resources

Once DevProd's ArgoCD AppSet starts rendering Applications for the okta-one
services, the items in `infra/` will collide:

4. **`infra/namespace.yaml` creates `okta-one-dev`**, but the platform's
   `product-namespace` chart creates `okta-one` per workload cluster (env
   IS the cluster — no `-<env>` suffix). Two namespaces will exist with
   different selectors and cause traffic-split confusion. **Action**:
   delete `infra/namespace.yaml` after first successful platform deploy.

5. **`infra/helm/api/` and `infra/helm/frontend/` duplicate platform charts.**
   Platform deploys via DevProd-owned `ai-agent` and `next-app` charts
   (consumed via OCI from the workload-account ECR). The local copies
   under `infra/helm/{api,frontend}/` are pre-platform stubs and will
   diverge. **Action**: delete those two directories after first successful
   platform deploy.

6. **Storybook previews are now platform-owned (DPE-485/628), not
   okta-one GHA.** `infra/helm/storybook-preview/` and the old
   `.github/workflows/storybook-preview.yml` are already gone. Previews
   are driven by the platform's `agents-pipeline-storybook` Argo Workflow,
   reading the `storybook:` block in `cicd/ci.yaml` (see that file —
   peers with `sharedDirs:`/`nodepool:`, not a `services:` entry, so the
   appset-plugin never sees it). Product owns the `storybook:` toggle,
   `watchPaths`, and `frontend/Dockerfile.storybook` going forward; loop
   in DevProd only if the `storybook:` schema itself needs to change.

7. **`infra/auth-policy/allow-okta-one-to-langgraph.yaml`.** Likely
   already covered by the `ai-agent` and `next-app` charts'
   AuthorizationPolicy templates (which render products-driven
   allow-lists). **Action**: confirm with DevProd after first deploy
   whether the standalone policy is still needed; if redundant, delete.

8. **`infra/terraform/`** is okta-one-side IaC. **Keep** — out of scope
   for the platform pipeline.

### When this list closes

DevProd will validate items 1-3 by sending a test push to the okta-one
repo's primary branch (`main`) and watching the Argo Workflow UI on the
tooling cluster. Items 4-7 are deletion-after-first-deploy housekeeping.

Both deferred platform follow-ups are now landed:
- ~~**Pass 20** — generic `agents-pipeline-pr` template (PR validation pipeline).~~
  *Landed 2026-05-27.* PR open / synchronize / reopen events fire
  `agents-pipeline-pr`: clone → setup (changed-files diff vs PR base SHA) →
  npm-build-frontend (when frontend files changed) → per-service kaniko
  `--no-push` build validation → posts / updates a single PR comment with
  step-status table. GitHub commit status is set to pending at start and
  success / failure at end.
- ~~**Pass 22** — thread `buildArgs` through kaniko `--build-arg` flags.~~
  *Landed 2026-05-27. Both options in punch-list item 2 are now supported.*
