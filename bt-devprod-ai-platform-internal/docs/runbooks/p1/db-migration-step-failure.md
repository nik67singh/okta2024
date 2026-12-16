# Runbook: DB migration step failure blocks backend

**Status:** Active
**Applies to:** External + Internal
**Owner / Triage:** shared
**Severity:** P1
**Related code:** deploy workflow `wait-for-migrations`, migrations ApplicationSet, Alembic Job

---

## Ownership & triage banner

> **Who fixes this:** the deploy pipeline runs DB migrations (Alembic) as a hook Job, then waits
> for it before rolling backends.
> **Triage rule:** if the migration **code** is broken (bad revision, conflicting schema) → the
> **app team** (okta-one / ai-agents-external). If the Job can't reach the DB or has the wrong
> target DB (IAM auth, RDS Proxy, `database:` resolution) → **DevProd** (manifests) / **SRE** (DB/IAM).

---

## Symptom

```
wait-for-migrations: migration Job <name> failed
```
The Alembic Job's ArgoCD Application is `Failed`/Degraded; backend pods are blocked from rolling.

---

## Quick triage

1. **Job logs:** `kubectl --context k-<x>-<env> -n <ns> logs job/<migration-job> --tail=100` — Alembic error (app) vs connection error (infra).
2. **Target DB correct?** Confirm the Job points at the intended database (internal multi-DB: `additionalDatabases` / `database:` in `products.yaml`).
3. **DB reachable:** connection refused / auth ⇒ RDS Proxy / IAM / secret.

---

## Root-cause classes

1. **Broken migration revision** — Alembic conflict/typo/irreversible step (app repo).
2. **Wrong target DB (internal multi-DB)** — `appset-plugin/main.py` `_resolve_migration_db_target`; a missing `database:` in `products.yaml` `additionalDatabases` sends the migration at the wrong RDS DB.
3. **DB connectivity / IAM auth** — RDS Proxy endpoint, IAM-auth token, or the DB secret (RB‑05).
4. **Migration Job ordering vs Image Updater** — Service Applications have automated ArgoCD sync on every env (including dev). The deploy template **builds and pushes migration images first**, runs `wait-for-migrations`, then **builds/pushes app images** (dev: SHA on ECR; UAT/prod: followed by semver `tag-app-services` / `promote-app-images`) so api/frontend/agent cannot roll before schema is ready. Migrations Applications have no auto-sync; the pipeline waits for Job completion after the migration image lands.

---

## Diagnosis

### 1. Read the Job logs
```bash
kubectl --context k-<x>-<env> -n <ns> logs job/<migration-job>
```
- Alembic `Can't locate revision` / SQL error ⇒ app team.
- `could not connect` / `password authentication failed` ⇒ infra (root cause 3).

### 2. Confirm the target DB (internal)
Check the migrations ApplicationSet row and `products.yaml` `additionalDatabases`/`database:` for the service.

### 3. Confirm secret + connectivity
Verify the DB ExternalSecret is `SecretSynced` (RB‑05) and the RDS Proxy endpoint resolves from the namespace.

---

## Fix options

### Option 1 — Fix the migration (Owner: app team)
Correct/repair the Alembic revision; re-run the deploy.

### Option 2 — Fix the DB target mapping (Owner: DevProd)
Add the missing `database:` to `products.yaml` so the migration runs against the right RDS DB.

### Option 3 — Restore DB connectivity / creds (Owner: shared)
Fix the DB ExternalSecret (RB‑05) / IAM auth; SRE for RDS Proxy / DB-side issues.

### Option 4 — Re-run after migrations complete (Owner: on-call)
If this was an ordering blip on a pipeline **before** split-tag sequencing landed, re-trigger; current pipelines gate app tags behind `wait-for-migrations`.

---

## Verification

- The migration Job completes; `wait-for-migrations` passes; backend pods roll and become Ready.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to app team for migration code; SRE for RDS/Proxy.
- Attach: Job logs, the resolved DB target, the ExternalSecret status.

---

## References

- External: `litellm-infra-external/k8s/base/argo-workflows-templates/ai-agents-external-pipeline-deploy.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-deploy.yaml`, `appset-plugin/main.py`, `products.yaml`, `k8s/overlays/tooling/manages-<env>/migrations-appset.yaml`
- Related runbooks: RB‑04 (wait-for-sync), RB‑05 (DB secret)
