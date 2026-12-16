# Playbook: Onboarding a new UDP RAG connector or MCP server

**Tracked under:** DPE-484
**Audience:** whoever picks up the next "add a new connector" or "add a new MCP
server" request for UDP RAG, after go-live.

**Read this first:** the framework already exists. `udp-rag-connectors` already
runs a baseline of 15 jobs in uat/prod (dev typically runs a few more — new
connectors land there first via temporary bridge jobs before graduating to
the shared baseline; check the `jobs:` list in each env's `udp-rag-apps.yaml`
for the current count rather than trusting a number here). `retrieval` is
already a live, proven MCP server in dev and UAT.
You are not building a pattern — you are filling in an already-scaffolded slot.
If this takes more than a day of actual work, something below was skipped.

---

## Which path do you need?

| | Path A — New Connector | Path B — New MCP Server |
|---|---|---|
| Example | `okta_group_sync` (DPE-544) | `retrieval` (already live) |
| Chart | `cronjob` (already deployed) | `mcp-server` (already deployed) |
| New Application needed? | **No** — one entry in an existing job list | **Yes** — one new Application block, but in an *existing* file |
| New ServiceAccount/PIA? | **No** — reuses `udp-rag-connector-sa` | **Yes** — new SA, new PIA |
| Typical effort | Under an hour of actual work | A few hours, once prerequisites are confirmed |

---

## Path A — New Connector

No new chart, no new Application, no new SA. You're adding one entry to the
`jobs:` list inside the existing `udp-rag-connectors` Application
(`manages-{env}/udp-rag-apps.yaml`).

### What you need from the product team
1. The exact command (module invocation) — e.g. `python -m src.connectors.<x>`
2. The desired schedule (cron expression — not "any time slot," an actual one)
3. Whether it needs a *new* secret, or reuses something that already exists

### What you do
1. Add one entry to the `jobs:` array, mirroring the existing 15 exactly —
   same `command:`/`schedule:`/`suspend:` shape.
2. Start it `suspend: true` if the secret/config isn't ready yet — flip to
   `false` once confirmed, same staged pattern used for the original 15.
3. No chart change, no new Application, no SRE ask — unless step 3 above
   surfaced a genuinely new secret requirement.

### What SRE needs to do
Nothing, in the common case. Only if a brand-new secret is required that
doesn't already exist under the platform's Secrets Manager convention.

---

## Path B — New MCP Server

You're adding a new service *alongside* `retrieval`, in an environment where
the MCP framework is already proven. `oktaone-mcp-apps.yaml` already has
commented-out template blocks for `kendra`, `kendra-v2`, `servicenow`,
`websearch`, `workday` sitting right next to `retrieval`'s live block — those
were scaffolded when the file was first written. For a new service, either
adapt one of those templates or copy `retrieval`'s block as your starting
point. You are not writing this pattern from scratch.

### Step-by-step

1. **Confirm the ECR repo exists for the new service's image, per account.**
   Dev/UAT share account `814562774165`; prod has its own copy in
   `334360387253` — confirm both if promoting to prod, don't assume one
   covers the other. *(SRE)*

2. **Confirm the Pod Identity Association is bound to the exact ServiceAccount
   name, before first deploy.** The `mcp-server` chart auto-creates the SA as
   `<name>-sa` from whatever `name:` value you set. Tell SRE the exact name in
   advance — the PIA must already exist when the first pod starts, or the pod
   never gets AWS credentials. *(SRE)*

3. **Confirm the Secrets Manager entry exists** at
   `ai-platform-internal/{env}/udp-rag/<service>`. Depending on the service,
   this is either SRE-created or product-team-populated once the path is
   given — confirm which, don't assume.

4. **Confirm `udp-rag-namespace-resources-{env}` is already synced.** In an
   environment where `retrieval` already runs, this already exists — just
   verify it, don't skip the check because it seems obvious. If this is the
   *first* MCP service ever deployed to a brand-new environment, this
   Application needs to be created first (see `k8s/base/namespace-resources/udp-rag/`).

5. **Add the new Application block to the existing `oktaone-mcp-apps.yaml`**
   for that environment — adapt one of the disabled templates or copy
   `retrieval`'s block. Two things the chart default gets wrong if you don't
   override them:
   - `image.tag` defaults to `latest`, which never exists in ECR. Bootstrap
     with a real, already-pushed SHA.
   - `rollout.analysis.enabled` defaults to `true`, but this platform's
     convention for internal services is `false` (instant `setWeight: 100`).
     Leaving the default in means the Rollout silently gets stuck mid-canary
     the first time it tries to promote — this is exactly what happened to
     `retrieval` and `webhook` before it was caught and fixed. Set both
     explicitly:
     ```yaml
     rollout:
       steps:
         - setWeight: 100
       analysis:
         enabled: false
     ```
   - Confirm `additionalAllowedNamespaces` includes whatever consumer
     namespaces need access (e.g. `okta-one-studio`).

6. **No new file registration needed if adding to an existing environment** —
   `oktaone-mcp-apps.yaml` is already in that env's `kustomization.yaml`. Only
   check this if you're deploying to a brand-new environment for the first
   time (this was missed for prod initially — the file existed but was never
   added to `kustomization.yaml`).

7. **Add an Image Updater CR entry** so RC-tag promotion works for this
   service going forward — mirror the existing `retrieval` entry in
   `image-updater-cr.yaml` for that environment.

8. **Only if this is the first-ever deploy to a brand-new environment/account:**
   confirm Aurora extensions (`uuid-ossp`, `pgcrypto`) are pre-created on that
   environment's cluster before assuming migrations will just work. This was
   never asked about explicitly in any SRE ticket for UAT — it was discovered
   the hard way when the migration Job failed on its very first DDL statement.

---

## Pitfalls — symptom → what was actually skipped

| Symptom | Root cause | Which step |
|---|---|---|
| Rollout stuck `Degraded`, ArgoCD shows `RolloutAborted` referencing a missing Grafana secret | `analysis.enabled` left at chart default (`true`) instead of explicitly `false` | Step 5 |
| Migration Job fails: `serviceaccount "X" not found` | `namespace-resources` Application was never synced in this environment | Step 4 |
| Migration fails on its very first statement: `permission denied to create extension` | Aurora extensions never pre-created — nobody asked SRE explicitly | Step 8 |
| Pod `ImagePullBackOff` on a tag that "was deleted / never pushed" | Image Updater wrote a stale tag pointing at an image that no longer exists in ECR; revert to a known-good SHA or re-check the RC promotion | Step 1 / general image hygiene |
| Job hook stuck, ArgoCD error: `field is immutable` on a Job's `spec.template` | A Kyverno label-mutation policy touched the Job's pod template after creation — Jobs can never tolerate a post-creation template change. Not something this playbook's steps prevent directly; flag to whoever owns cluster-wide Kyverno policies if it recurs | N/A — platform-wide risk, not service-specific |
| Everything deploys fine in dev/UAT but pod can't reach AWS | PIA bound to the wrong SA name, or bound in the wrong account | Step 2 |

---

## Who owns what (quick reference)

| | DevProd | SRE | Product team |
|---|---|---|---|
| Application manifest / chart values | ✅ | | |
| ECR repo creation | | ✅ | |
| Pod Identity Association | | ✅ | |
| Secrets Manager entry (creation) | | Usually ✅ | Sometimes, depends on the secret |
| Secrets Manager entry (populating values) | | | ✅ |
| `connector_configs`/`secrets_map` row data | | | ✅ |
| Aurora extensions (`uuid-ossp`, `pgcrypto`) | | ✅ | |
| Job command / schedule decision | | | ✅ |
