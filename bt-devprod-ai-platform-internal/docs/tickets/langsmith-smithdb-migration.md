# LangSmith ClickHouse → SmithDB migration (internal + external)

**Status:** Published to Confluence — [LangSmith: ClickHouse → SmithDB Migration (internal + external)](https://oktainc.atlassian.net/wiki/spaces/tdieng/pages/1064010709). No Helm flags should be enabled until SRE infra exists **and** LangChain support is engaged.
**Date:** 2026-08-21 (rev 2 — historical backfill is **required**, not optional)
**Type:** Platform + SRE workstream (follows the 0.16 chart bump; is not the same ticket)
**Applies to:** all six self-hosted LangSmith installs (internal + external × dev / uat / prod)

| Side | Platform repo | App repo |
|---|---|---|
| External | `litellm-infra-external` (`atko-bt/litellm-infra-external`) | `ai-agents-external` |
| Internal | `bt-devprod-ai-platform-internal` (`atko-bt/bt-devprod-ai-platform-internal`) | `okta-one` |

**Related**
- Chart-only 0.16 bump (ClickHouse stays): [`langsmith-0.16-upgrade.md`](langsmith-0.16-upgrade.md)
- License key (independent): [`langsmith-license-renewal.md`](langsmith-license-renewal.md)

**Vendor sources**
- Changelog (0.16): https://docs.langchain.com/langsmith/self-hosted-changelog#langsmith-0-16-0
- Self-hosted upgrade (one major at a time): https://docs.langchain.com/langsmith/self-host-upgrades
- SmithDB intro: https://www.langchain.com/blog/introducing-smithdb
- Install sequence (required order): https://mirror-feeling-d80.notion.site/Installing-LangSmith-with-SmithDB-3a0808527b1780c39e2ee362c9114214
- Supporting infra: https://mirror-feeling-d80.notion.site/SmithDB-Supporting-Infrastructure-39f808527b1780ac9129f24984814e76
- Scale tiers: https://mirror-feeling-d80.notion.site/Configuring-for-Scale-3a0808527b1780f78cedd120676e2f3f
- Historical migration / TaskDB: https://mirror-feeling-d80.notion.site/Migration-Operation-Guide-389808527b1780dfb052e701c0069dbb
- Disable or reset SmithDB: https://mirror-feeling-d80.notion.site/Disable-or-reset-SmithDB-3a7808527b1781708ae2f7cb7317d02d
- SDK methods: https://docs.langchain.com/langsmith/smithdb-sdk-migration
- Early-access waitlist: https://www.langchain.com/smithdb-early-access-waitlist

---

## Why this is a joint workstream

SmithDB is LangChain’s purpose-built replacement for ClickHouse as the run/trace query engine (object storage + Postgres metastore + stateless ingest/query/compaction). In Helm chart **0.16.x** it is **opt-in beta**. The public changelog still says they do **not** recommend customers standing it up alone — join the waitlist and run this sequence **with LangChain support**.

ClickHouse **cannot be removed in 0.16**. Query load drops after SmithDB query cutover, but the datastore stays until LangChain recommends removal after **v17**. Legacy SDK query methods keep working while ClickHouse is on; they stop when ClickHouse is later disabled (optional in v17, required in v18).

This is **not** the same change as pinning chart `0.16.5`. That bump can (and should) land first with `smithdb.enabled: false`.

---

## Metastore vs TaskDB (do not confuse these)

LangChain’s supporting-infra page says SmithDB needs PostgreSQL 18+ for “the metastore” and that “the SmithDB migration Job owns its schema.” That is **not** a temporary RDS for copying ClickHouse.

| | **SmithDB metastore** | **TaskDB** |
|---|---|---|
| What | Catalog of SmithDB segments (locations, time bounds, delete vectors). Object storage holds the bytes; this Postgres tells query/ingest/compaction where they are. | Coordinator for the one-shot ClickHouse → SmithDB history copy (progress, resume). That copy is **mandatory** for us, so TaskDB will exist. |
| Lifetime | **Permanent.** Required whenever `smithdb.enabled: true`. | **Temporary but not optional.** Droppable only once migrate-all is `Complete`. |
| Which Job | **metastore-migrate** — creates SmithDB’s own schema on an empty DB (same idea as today’s PG/CH migration Jobs). | **migrate-all** — copies historical runs from ClickHouse. Helm flag `smithdb.langsmith.migration.enabled`. |
| Postgres | Dedicated **empty** PostgreSQL **18+**. Aurora is an allowed engine (also RDS, AlloyDB, Cloud SQL). **Not** today’s `langsmith` DB. | Default: in-cluster chart StatefulSet (port 5433). Optional external Postgres. **Not** the metastore and **not** LangSmith Aurora. |
| Source | Notion [Supporting Infrastructure](https://mirror-feeling-d80.notion.site/SmithDB-Supporting-Infrastructure-39f808527b1780ac9129f24984814e76) — **not** `docs.langchain.com`. Public LangSmith Postgres docs still say **≥ 14** for the *operational* DB. Confirm PG 18 with LangChain support (beta Notion guidance). | Notion [Migration Operation Guide](https://mirror-feeling-d80.notion.site/Migration-Operation-Guide-389808527b1780dfb052e701c0069dbb) |

---

## Architecture (what we are adding)

SmithDB sits **beside** ClickHouse during migration:

| Component | Role | Durable? |
|---|---|---|
| Ingestion service | Accepts new writes; flushes segments | Cache on local SSD; durable copy in S3 |
| Query service | `/v2/*` run/trace/thread/stats queries; NVMe SSD cache | Cache only |
| Compaction scheduler | Plans segment rewrites | No local SSD required |
| Compaction worker | Compacts segments; needs local SSD | Cache only |
| Cluster manager | Assigns key ranges / sticky routing | No local SSD required |
| Postgres **metastore** | Segment catalog / coordination | **Net-new, keep.** Dedicated empty PG 18+ DB (Aurora OK) |
| Object storage | Durable trace data | **Dedicated S3 bucket** |
| TaskDB Postgres | Historical backfill coordinator only | **Required, then drop.** Needed for the mandatory backfill; delete once migrate-all is `Complete`. Separate from metastore **and** LangSmith Aurora; chart-managed STS by default |

LangSmith blob storage (today’s `langchain-artifacts-*` buckets) stays. It is **not** the SmithDB object store. During historical migration the SmithDB ServiceAccount also needs **read/list** on the artifacts bucket.

---

## Vendor sequence (do not skip or reorder)

Apply each stage separately. Validate before the next flag flip.

| Stage | Helm intent | Owner of the work |
|---|---|---|
| **0. Vendor + 0.16** | Chart ≥ `0.16.3` (we pin `0.16.5`). `smithdb.enabled: false`. ClickHouse unchanged. | DevProd (chart). SRE unblocks only if 0.16 itself needs infra. |
| **1. Supporting infra** | Still `smithdb.enabled: false`. Record bucket, metastore Secret keys, SA identity, nodepool labels. | **SRE** |
| **2. Deploy SmithDB services** | `smithdb.enabled: true`; `langsmith.ingestion/query/migration` all **false**. | DevProd Helm. Depends on stage 1. |
| **3. Observability (recommended)** | Scrapes / dashboards before dual ingest. | DevProd (Alloy). SRE if new metrics quotas. |
| **4. Dual ingestion** | `ingestion.enabled: true`; query + migration still **false**. New writes go to **both** ClickHouse and SmithDB. | DevProd |
| **5. Historical data** | Run the Migration Operation Guide. **Not skippable** — all historical ClickHouse traces must reach SmithDB before cutover. | Joint — see TaskDB section |
| **6. Query cutover** | `query.enabled: true`; ingestion stays on; migration **false**. | DevProd, after stages 4 **and** 5 |

**Hard vendor rules**
- Do not enable LangSmith integration flags until SmithDB pods are Ready, the **metastore-migrate Job** has Completed (schema on the new PG 18 DB — not ClickHouse copy), pods can reach metastore + S3, and cache pods scheduled onto local-SSD nodes.
- Do not enable `query` until dual ingest is healthy **and** the historical **migrate-all** Job is `Complete`.
- Do **not** disable or delete ClickHouse after query cutover. In-cluster and external ClickHouse configs stay as they are. Removal is a **v17+** follow-up.
- Chart will fail render if neither ClickHouse nor SmithDB ingestion/query is on. Keep ClickHouse enabled throughout.
- Do not use removed keys `smithdb.langsmith.dualIngest` or `smithdb.langsmith.frontend.useSmithDBEndpoints` (0.16.5 fails if they are `true`). Use `ingestion.enabled` and `query.enabled`.
- SmithDB is opt-in and can be disabled; follow LangChain’s disable/reset page. Resetting metastore or object store **also requires resetting TaskDB**.

---

## What we have today vs what SmithDB needs

| Need | Today | Gap |
|---|---|---|
| LangSmith app Postgres | **Shared** Aurora PostgreSQL Serverless v2 cluster (`ai-platform-{internal,external}-{env}`). Logical DB `langsmith`, user `langsmith`, IAM auth, **no RDS Proxy** (writer endpoint; Proxy cannot take `lock_timeout`). Live engine: **internal 17.7**, **external 17.9**. Cluster’s initial DB is `postgres` (internal) / `litellm` (external) — `langsmith` is a second database on the same cluster. | Notion SmithDB guide: **dedicated empty PostgreSQL 18+ metastore**. Aurora is allowed. **Do not** reuse `langsmith` or bump the shared 17.x cluster just to host the metastore. Confirm 18 with LangChain support (`docs.langchain.com` does not say 18). |
| Trace analytics | In-cluster ClickHouse STS, `pool: platform` (m7g on-demand), gp3 PVC | Keep. Dual-run then query-cutover. Do not delete. |
| Blob / attachments | S3 `*-langchain-artifacts-{env}-{account}`, Pod Identity on `langsmith-app` / `langsmith-sa` | **New dedicated SmithDB bucket.** Artifacts bucket gets extra **read/list** for migration. |
| Compute | `platform` NodePool = m7g xlarge/2xlarge, Bottlerocket ARM64, **no instance store** | Query / ingestion / compaction-worker / migration need **local NVMe as kubelet ephemeral-storage** (`emptyDir`). m7g cannot provide that. |
| Identity | Pod Identity on LangSmith app SA | New SA `smithdb.serviceAccount` (chart default `<release>-smithdb`) + Pod Identity to SmithDB bucket (and artifacts read). |
| Network | langchain ns: default-deny + intra-ns + 443 + 5432 + Pod Identity + Istio (external; internal injects sidecars on LangSmith pods) | SG on the **new metastore** (5432 from EKS pods) + confirm S3 Gateway VPC endpoint. Istio sidecar on SmithDB gRPC is a DevProd check. |
| Images | `docker.io/langchain/*` (external via ECR pull-through) | Add `docker.io/langchain/smithdb:0.16.37`. |
| SDK | `ai-agents-external`: `langsmith==0.7.31`. `okta-one` Studio: `langsmith>=0.8.0` | SmithDB-backed methods need Python `>=0.10.15` (TS `>=0.8.9`). Tracing ingest is not the same as query APIs; still bump before ClickHouse-off. |

**Recommended scale starting point:** vendor **Small** tier (10 ingest / 10 query QPS) unless LangChain support says otherwise after they see our volume.

Small (per replica requests): ingestion 1× 4 CPU / 8 Gi / 100 Gi ephemeral; query 1× 4 CPU / 8 Gi / 200 Gi ephemeral; compaction 1× 2 CPU / 4 Gi; compaction worker 1× 8 CPU / 16 Gi / 100 Gi ephemeral; cluster manager 1× 250m / 256 Mi. Metastore starting shape: 2 vCPU / 16 GiB.

---

## Joint gated sequence (RACI)

Order is the vendor order. Dev = canary on both platforms, then uat, then prod. Internal and external can proceed in parallel once SRE has env-specific infra.

| Gate | SRE | DevProd | Exit criteria |
|---|---|---|---|
| A. LangChain support + waitlist | Informed | Accountable | Support call booked; they confirm 0.16.5 + this sequence for our license |
| B. Chart 0.16.5, SmithDB **off** | Informed | Accountable | `/api/info` 0.16.x; ClickHouse healthy; see 0.16 ticket |
| C. Infra per env | Accountable | Consulted (SA names, labels, secret keys) | PG 18 metastore empty; SmithDB bucket; NVMe NodePool; Pod Identity; SM secret |
| D. SmithDB services only | Consulted (nodes schedule) | Accountable | SmithDB Deployments Ready; metastore-migrate Job Complete; S3 + PG reachable |
| E. Dual ingest | Informed | Accountable | New traces in ClickHouse **and** SmithDB ingest logs clean |
| F. Historical migrate (**required**) | Capacity — NVMe nodes for N migration pods / artifacts-bucket read / external TaskDB if chosen | Accountable (Helm Job) | migrate-all Job `Complete` in **all six** envs; no pre-cutover traces left ClickHouse-only; TaskDB retained only if diagnosing |
| G. Query cutover | Informed | Accountable | UI + API traces/filters/threads on SmithDB; ClickHouse still up |
| H. SDK `/v2` in app repos | — | Accountable (with app owners) | Pins ≥ min versions; query call sites migrated |
| I. ClickHouse removal | Future (v17+) | Future | **Out of scope now** |

---

## SRE tasks

Do these **before** DevProd sets `smithdb.enabled: true`. Repeat per env (dev → uat → prod) on **both** account sets.

### C1. Dedicated PostgreSQL 18+ metastore (permanent — not the ClickHouse backfill)

This is the catalog DB SmithDB keeps running. It is **not** TaskDB and **not** a scratch instance that goes away after cutover.

1. Confirm **PostgreSQL 18+** is available in `us-west-2` as **Aurora** or RDS (vendor lists both). Today’s shared platform clusters are **internal 17.7 / external 17.9** — wrong major, and already hosting `langsmith` plus other tenants. Do not put the metastore there.
2. Provision a **dedicated empty** database (suggested name `smithdb_metastore`). The **metastore-migrate** Job creates the schema; do not pre-load tables.
3. Size from Small: ~2 vCPU / 16 GiB (nearest Serverless v2 or provisioned shape). Private subnets; SG inbound **5432 from EKS pod SG only**.
4. Auth: password in Secrets Manager **or** IAM auth. Chart supports `iamAuthProvider` **only if** `useSsl: true`. If IAM: document the DB user and `rds-db:connect` ARN for the SmithDB role.
5. Do not put LangSmith operational data or TaskDB on this instance. Confirm the PG 18 floor with LangChain support (Notion-only today).

Suggested SM path (mirror existing convention; final path agreed with DevProd):

| Side | Secret ID (suggested) |
|---|---|
| External | `litellm-external-{env}/langsmith/smithdb-metastore` |
| Internal | `ai-platform-internal/{env}/langchain/smithdb-metastore` |

JSON properties DevProd will map: host, database, username, password (and port if not 5432).

### C2. Dedicated S3 bucket (SmithDB object store)

6. New bucket per env, **not** the artifacts bucket. Suggested: `{project}-smithdb-{env}-{account}` (KMS, versioning, block public access — same bar as `langchain-artifacts`).
7. **No independent lifecycle expiry** on live prefixes. SmithDB owns TTL; deleting objects out of band makes traces unavailable.
8. Confirm **S3 Gateway VPC endpoint** on the cluster private route tables (vendor: keep SmithDB off NAT).
9. Grant the SmithDB IAM role: `s3:ListBucket` + location, and object get/put/delete/multipart on this bucket.

### C3. Artifacts-bucket read for historical migration

10. When blob storage is on (it is, both platforms), grant the **same** SmithDB role `s3:ListBucket` + `s3:GetObject` on `*-langchain-artifacts-{env}-*`. The backfill is **mandatory**, so this grant is on the critical path — do it here in C rather than re-opening IAM later.

### C4. Local-SSD Karpenter NodePool

11. Add a NodePool (suggested name `smithdb` / label `pool: smithdb-ssd`) whose instance families have **NVMe instance store** (ARM64 to match Bottlerocket — e.g. `i8g` / `i7g`, size from Small ephemeral: query wants **200 Gi** allocatable ephemeral-storage per pod plus headroom). Size for the steady-state pods **and** the **N concurrent migration pods** the mandatory backfill needs — see the capacity section.
12. **Critical:** instance store must be formatted and mounted as **kubelet / container-runtime ephemeral-storage**, not a raw block volume. SmithDB uses `emptyDir`. Vendor warning: custom AMIs (we use **Bottlerocket**) must bootstrap this. Validate with `kubectl describe node` that `ephemeral-storage` allocatable is hundreds of Gi, not the tiny EBS root leftover.
13. Labels + taints matching Helm `nodeSelector` / `tolerations` DevProd will set. On-demand only (cache loss on spot is painful even though durable data is in S3).
14. Place **query, ingestion, compaction-worker, migration** on this pool. **Compaction scheduler + cluster manager** stay on general compute (`platform` is fine). Leave **metastore-migration** Job unpinned (pre-install hook).
15. Confirm platform NodePool CPU/memory limits still have room for cluster-manager + compaction scheduler (tiny) plus existing ClickHouse.

### C5. IAM + Pod Identity

16. Role per env (suggested `…-LangSmithSmithDB-{env}`). Trust EKS Pod Identity.
17. Bind to namespace `langchain`, SA name agreed with DevProd (chart default `langsmith-smithdb` if release is `langsmith`).
18. Policies: SmithDB bucket (C2), artifacts read (C3), KMS on those keys, optional `rds-db:connect` if metastore is IAM.

### C6. Secrets + network leftovers

19. Create/populate the metastore SM secret (C1). DevProd owns the ExternalSecret → K8s Secret `smithdb-secret` (or whatever `existingSecretName` we pick).
20. TaskDB **will** exist — the backfill is mandatory. For chart-managed TaskDB, DevProd will need a K8s Secret `smithdb-migration-taskdb` with key `postgres_password`. Either SRE puts that password in SM and DevProd syncs it, or DevProd generates it into SM with SRE creating the empty secret. **Do not** put the password in Helm values / git.
21. If migration `parallelism > 4` — **likely at prod history sizes** — either raise chart TaskDB `max_connections` (DevProd) **or** SRE provides a **third** small Postgres (external TaskDB). Never the LangSmith DB, never the metastore.
22. Metastore SG + (if new CIDR) confirm langchain NetworkPolicy `allow-egress-aurora` (port 5432, already present on external) covers the new endpoint.

### C7. HPA / metrics

23. SmithDB query / ingestion / compaction-worker HPAs default **on**. Confirm metrics.k8s.io works (`kubectl get --raw /apis/metrics.k8s.io/v1beta1`).

---

## DevProd tasks

Do **not** combine SmithDB enablement with the first 0.16.5 PR. Keep ClickHouse blocks untouched.

### B. Chart 0.16 with SmithDB off

1. Land [`langsmith-0.16-upgrade.md`](langsmith-0.16-upgrade.md) on dev → uat → prod (both platforms). `smithdb.enabled` remains false / unset.
2. Join waitlist / book LangChain support before stage D.

### D. Helm + GitOps for SmithDB services (ingest/query/migration still false)

3. Image: `docker.io/langchain/smithdb` tag matching app (`0.16.37` on chart 0.16.5). Confirm ECR pull-through (external) / Kyverno `langchain` ns exclusion (internal).
4. ExternalSecret → K8s Secret with keys matching:

```yaml
smithdb:
  enabled: true
  config:
    existingSecretName: smithdb-secret   # name TBD; must exist
    metastore:
      hostSecretKey: smithdb_metastore_db_host
      databaseSecretKey: smithdb_metastore_db_name
      usernameSecretKey: smithdb_metastore_db_username
      passwordSecretKey: smithdb_metastore_db_password
      # iamAuthProvider + useSsl: true only if SRE chose IAM
    objectStore:
      type: s3
      bucket: "<sre bucket>"
      s3:
        region: us-west-2
        accessKeyIdSecretKey: ""      # Pod Identity
        secretAccessKeySecretKey: ""
  serviceAccount:
    create: true   # or create: false + name if SRE bound a pre-created SA
    name: ""       # default <release>-smithdb
  langsmith:
    ingestion:
      enabled: false
    migration:
      enabled: false
    query:
      enabled: false
```

5. Apply Small-tier (or LangChain-agreed) replica/resource/emptyDir sizes. Set `emptyDir.sizeLimit` to the ephemeral request.
6. `nodeSelector` / `tolerations`: SSD pool for query, ingestion, compactionWorker; `pool: platform` for compaction + clusterManager; **no** pin on `metastoreMigration`.
7. Labels `owner` / `environment` on all SmithDB workloads (Kyverno). Shorten Job TTLs where PDB drain is a risk; **do not** shorten historical migrate-all below vendor’s 7-day default (`604800`) until that Job has been inspected.
8. NetworkPolicy: intra-namespace already allows SmithDB ↔ LangSmith. Confirm 443 (S3) and 5432 (metastore). Internal: equivalent egress if not already blanket.
9. Istio: `langchain` is meshed. Confirm SmithDB gRPC (query 8080, ingestion 8082, etc.) works with sidecars; if the mesh breaks health/gRPC, exclude SmithDB pods or add DestinationRules — **test on dev** before dual ingest.
10. ArgoCD: new Deployments/Jobs/STS (TaskDB only when migration on). Keep existing ClickHouse `ignoreDifferences` on volumeClaimTemplates. Metastore-migrate is a Job — sync-wave before workloads.
11. Sync **only** services. Verify: SmithDB pods Ready; `langsmith-smithdb-metastore-migrate` (name may vary) **Complete**; logs show metastore + S3 OK; SSD pods on the new NodePool with the expected ephemeral-storage.

### E. Dual ingestion

12. Set `smithdb.langsmith.ingestion.enabled: true`. Leave query + migration false.
13. Tail SmithDB **ingestion** logs. Confirm new traces still land in ClickHouse (UI still on CH). Fix sustained ingest errors before stage F/G.

### F. Historical migration (see next section)

14. **Required** — runs in every env and blocks query cutover. All pre-cutover ClickHouse traces must be queryable on SmithDB.

### G. Query cutover

15. After dual ingest is healthy **and** migrate-all is `Complete`: `smithdb.langsmith.query.enabled: true`. Migration flag **false**.
16. Validate UI + API: traces, projects, filters, threads, time ranges. Watch ingest + query errors.
17. **Leave ClickHouse enabled.** File a v17 ticket later for removal.

### H. SDK / app repos (can start after B; must finish before ClickHouse-off)

18. `ai-agents-external/backend`: bump `langsmith==0.7.31` → `>=0.10.15` and migrate query call sites per https://docs.langchain.com/langsmith/smithdb-sdk-migration
19. `okta-one` Studio API (`langsmith>=0.8.0`) and agent image: same min version + method migration.
20. Tracing **ingest** to the frontend/ingress URL stays; this work is **query** APIs (`/v2/*`). Deprecated methods die when ClickHouse is disabled.

### Observability

21. Before dual ingest: scrape SmithDB `/health` (and metrics if LangChain’s observability page says so) into Grafana Cloud via Alloy. Needed to validate migration and HPA.

---

## Historical migration (TaskDB) — required, both teams

Source: [Migration Operation Guide](https://mirror-feeling-d80.notion.site/Migration-Operation-Guide-389808527b1780dfb052e701c0069dbb).

**When:** after stages 1–4 (infra, 0.16, SmithDB services, dual ingest), and **before** query cutover — a hard prerequisite, not a conditional one.

> **This stage is mandatory.** Every historical ClickHouse trace must be migrated into SmithDB; leaving pre-cutover traces ClickHouse-only is not an acceptable end state. Consequences: TaskDB, the artifacts-bucket read grant, and NVMe capacity for the migration pods are all **required**, and **migrate-all blocks query cutover** in all six envs.

This is still the **ClickHouse history copy**, distinct from the metastore schema Job.

### What TaskDB is

A **third** Postgres used only for the one-shot migrate-all Job: work queue, progress, resume after interruption. Migrated bytes go to the **SmithDB S3 bucket**; metastore is updated after validation. TaskDB is **not** the LangSmith Aurora DB and **not** the SmithDB metastore. It is short-lived, but not optional.

Default: chart-managed Postgres StatefulSet in `langchain` (port **5433**), database `smithdb_migration`. Password from K8s Secret `smithdb-migration-taskdb` key `postgres_password`.

### Capacity (DevProd estimates, SRE provisions nodes)

Formula (vendor):

```text
estimated allocated vCPUs = historical_run_count / 5_000_000 / target_duration_days
starting memory GiB     = estimated allocated vCPUs × 2
```

Chart default pod is 8 vCPU / 16 GiB. Example: 100 million runs in one day ≈ 20 vCPU / 40 GiB **across** Job pods, not per pod.

DevProd: **mandatory before sizing** — count runs in ClickHouse (`langsmith-clickhouse-0`) on each env before choosing `smithdb.migration.job.parallelism` and `smithdb.migration.deployment.resources`. Single worker is allowed (TaskDB checkpoints) but large histories will take too long.

If `parallelism > 4`: raise chart-managed `max_connections` (default 100) **or** SRE provides external TaskDB. Monitor TaskDB CPU/memory/connections.

Migration pods schedule on the **local SSD** pool (ephemeral cache). SRE must have enough NVMe nodes for `parallelism`.

### Enable (DevProd)

Keep ClickHouse on. Keep `query.enabled: false`. Dual ingest stays on.

```yaml
smithdb:
  enabled: true
  langsmith:
    ingestion:
      enabled: true
    migration:
      enabled: true
    query:
      enabled: false
  migration:
    taskdb:
      postgres:
        auth:
          existingSecretName: "smithdb-migration-taskdb"
          passwordSecretKey: "postgres_password"
```

Apply via ArgoCD. Chart creates TaskDB + a one-shot Job that: init TaskDB → discover tenants → process queue → validate → sync metastore → promote → exit.

### Wait (DevProd)

- Queries stay **disabled** until the Job has Kubernetes condition **Complete**.
- Finished Jobs remain **7 days** (`ttlSecondsAfterFinished: 604800`) for logs. That is intentional; do not drop to 30s like CH migrations.
- Logs are diagnostic; Complete is the signal. Keep TaskDB only if debugging.

Then return to query cutover (`query.enabled: true`, `migration.enabled: false`).

### Failure handling

| Situation | What to do | Who |
|---|---|---|
| Under-provisioned (slow / OOM) | Raise `job.parallelism` **and** `deployment.resources`. **Preserve TaskDB.** Delete **only** the migration Job; re-sync Helm. In-flight S3 objects may orphan; Job resumes from TaskDB. | DevProd; SRE if more SSD nodes needed |
| Validation / unknown failure | **Stop.** Keep `query: false`, `migration: true`. Preserve failed Job, TaskDB, metastore, object store. LangChain Support Portal — do not wipe. | DevProd + LangChain |
| Disable/reset SmithDB | Reset TaskDB too. Chart-managed TaskDB PVC is deleted when SmithDB is disabled. External/retained TaskDB must be cleared manually or later migration **skips work**. | DevProd (+ SRE if external TaskDB) |

`backoffLimit` defaults to **3**.

### SRE extras for this stage only

- Artifacts bucket read already granted (C3).
- Capacity for N migration pods on the SSD pool for the planned window.
- External TaskDB if we refuse another in-cluster Postgres STS (decision 6; gp3 PVC, platform vs SSD scheduling). If in-cluster: gp3 StorageClass already exists; ClickHouse-style `ignoreDifferences` may be needed on TaskDB VCT.

---

## Decisions to record on the Confluence page

1. **LangChain support engaged?** (changelog: do not self-serve)
2. **Scale tier:** Small vs Medium (Medium is 16–28 CPU per ingest/query replica — needs much larger NVMe nodes)
3. **Backfill target duration.** Settled: we migrate **all** history — no longer a yes/no. The open value is `target_duration_days`, which sets `job.parallelism`, migration pod resources, and how many NVMe nodes SRE provisions
4. **Metastore:** dedicated Aurora PG 18 vs RDS PG 18 (if Aurora 18 is not offered). Confirm 18 with LangChain — public docs do not state it.
5. **Metastore auth:** password vs IAM
6. **TaskDB location** (it **will** exist — mandatory backfill): chart-managed STS vs SRE external Postgres; external gets likelier if `parallelism > 4`
7. **SmithDB SA:** chart-created + Pod Identity vs SRE pre-created SA (`create: false`)
8. **Bottlerocket + instance-store ephemeral-storage:** proven on a scratch node before prod

---

## Suggested Confluence / Jira breakdown

**Epic:** Migrate self-hosted LangSmith from ClickHouse to SmithDB (internal + external)

**SRE story:** SmithDB supporting infra (PG 18 metastore, S3 bucket, NVMe NodePool, Pod Identity, artifacts read) × 6 envs

**DevProd story:** Staged Helm enablement (services → dual ingest → query) on chart 0.16.5; Istio/netpol/ESO; keep ClickHouse

**DevProd + SRE story:** Historical backfill (TaskDB + migrate-all) × 6 envs — **mandatory**, long-running, needs SRE NVMe capacity for the chosen `parallelism`, and **blocks query cutover**

**DevProd/app story:** LangSmith SDK ≥ 0.10.15 + SmithDB query method migration (`ai-agents-external`, `okta-one`)

**Follow-up (v17+):** Disable in-cluster ClickHouse after vendor recommends removal

---

## Acceptance criteria (workstream)

- LangChain support has signed off on our 0.16.5 + staged flags
- All six envs: SmithDB services Ready; dual ingest healthy
- migrate-all `Complete` in **all six** envs; no pre-cutover traces left ClickHouse-only; TaskDB handled per reset rules
- Query cutover: UI/API traces, filters, threads work; `/v2` in use
- ClickHouse still running; no CH PVC/STS deleted
- App repos on min SDK versions **or** a dated follow-up ticket exists
- ClickHouse **removal** is explicitly **not** done
