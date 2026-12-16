# Runbook: Aurora CloudWatch alarm firing (CPU / capacity / latency / connections)

**Status:** Active
**Applies to:** External only (for now) — internal parity not yet verified; see note below
**Owner / Triage:** shared
**Severity:** P1
**Updated:** 2026-07-31
**Related code:** `litellm-infra-external/infra/stacks/litellm/cloudwatch_alarms.tf`, `litellm-infra-external/infra/stacks/litellm/pagerduty-notifications.tf`
**Related PRs:** [litellm-infra-external#39](https://github.com/atko-bt/litellm-infra-external/pull/39)

---

## Ownership & triage banner

> **Who fixes this:** these are early-warning CloudWatch alarms on the Aurora Serverless v2
> cluster backing LiteLLM/LangSmith/n8n on external, meant to catch degradation before it
> becomes an outage.
> **Triage rule:** if the cause is genuine sustained load outgrowing configured capacity, or a
> misconfigured connection pool → **SRE** owns the fix (capacity/threshold tuning, RDS Proxy). If
> the cause is an inefficient or runaway query, a missing index, or a connection leak in
> application code → **app team** (`ai-agents-external`) owns the fix.

---

## Symptom

A PagerDuty alert on `BT SRE - External AI Platform Non-Prod` or `...Prod` naming one of:

```
litellm-external-rds-high-cpu-<env>
litellm-external-rds-high-acu-utilization-<env>
litellm-external-rds-high-read-latency-<env>
litellm-external-rds-high-write-latency-<env>
litellm-external-rds-high-connections-<env>
```

> **Internal parity not yet verified.** This runbook was authored alongside the external-only
> alarms added in litellm-infra-external#39. Nobody has confirmed whether the internal platform's
> Aurora cluster (infra in `bt-sre-platform-pipeline`) has equivalent alarms. If you're triaging
> an internal DB alert, check there first — the alarm names and thresholds in this runbook are
> external-specific.

---

## Quick triage

1. **Which alarm fired?** The name tells you the stressed dimension — CPU, `ServerlessDatabaseCapacity` (ACUs), read/write latency, or connection count. Narrows root-cause classes below immediately.
2. **Spike or sustained?** Pull the CloudWatch metric graph for the alarm's metric over the last few hours. A brief spike during a deploy/migration/backfill is a different problem than an hours-long climb.
3. **Correlate with a deploy or backfill.** Check whether a migration Job (RB‑13) or a known batch job started around the same time — Aurora Serverless v2 capacity alarms can fire during a legitimate scale-up transient before ACUs catch up.

---

## Root-cause classes

1. **Sustained load outgrowing `db_max_capacity`** — `litellm-infra-external/infra/environments/<env>/variables.tf` — real growth, needs a capacity increase.
2. **Alarm miscalibrated, not a real problem** — `litellm-infra-external/infra/stacks/litellm/variables.tf` (`db_acu_alarm_threshold_ratio`, default 0.875) — threshold too sensitive for this environment's traffic pattern.
3. **Inefficient or missing-index query** — application code in `ai-agents-external` — shows up as CPU or latency alarms without a corresponding connection-count spike.
4. **Connection leak or undersized pool** — RDS Proxy (`enable_rds_proxy`) or pgbouncer config — shows up as the connections alarm, often alongside rising latency as the pool saturates.
5. **One-off batch job or migration backfill** — expected transient; confirm against deploy history before treating as a real capacity problem.

---

## Diagnosis

### 1. Check the alarm's history and current state
AWS Console → CloudWatch → Alarms, or:
```bash
aws cloudwatch describe-alarm-history --alarm-name <alarm-name> --profile <ACCT profile>
```
Confirms whether this is a first-time trip or a recurring flap (recurring flaps point more toward root-cause class 2).

### 2. Check RDS Performance Insights for top SQL
AWS Console → RDS → the Aurora cluster → Performance Insights. Sort by DB load; look for a single query dominating (points to class 3) versus broadly elevated load across many queries (points to class 1).

### 3. Check active connections by source
```sql
SELECT application_name, count(*) FROM pg_stat_activity GROUP BY application_name ORDER BY 2 DESC;
```
A single application/service holding most connections points to class 4 in that service, not a platform-wide capacity issue.

### 4. Check for a concurrent deploy or migration
Cross-reference the alarm's start time against recent ArgoCD syncs / migration Jobs (RB‑13) for the environment.

---

## Fix options

### Option 1 — Raise `db_max_capacity` (Owner: SRE)
If load has genuinely grown, raise `db_max_capacity` in `litellm-infra-external/infra/environments/<env>/variables.tf` and apply. The ACU alarm threshold scales automatically with it (`db_max_capacity * db_acu_alarm_threshold_ratio`).

### Option 2 — Retune the alarm threshold (Owner: SRE)
If the alarm is real but poorly calibrated for this environment's actual traffic, adjust `db_acu_alarm_threshold_ratio` (or the hardcoded latency/connection thresholds) in `litellm-infra-external/infra/stacks/litellm/cloudwatch_alarms.tf`.

### Option 3 — Fix the offending query (Owner: app team)
Add a missing index, fix an N+1, or add pagination/limits to a runaway query identified via Performance Insights.

### Option 4 — Fix the connection pool (Owner: SRE, sometimes shared)
Enable or resize RDS Proxy (`enable_rds_proxy`), or fix a connection leak in the offending service's DB client configuration.

---

## Verification

- The CloudWatch alarm returns to `OK`.
- The corresponding PagerDuty incident on the alarm's service auto-resolves.
- If a threshold or capacity change was made, confirm via a fresh `tofu plan` that no other unexpected drift was introduced before applying.

---

## Escalation / handoff

- Page: `BT SRE On Call` for infra-side triage (capacity, threshold, connection pool).
- Hand to app team (`ai-agents-external`) for query-level fixes, with the Performance Insights top-SQL evidence attached.
- Attach: which alarm fired, the CloudWatch graph, Performance Insights top-SQL screenshot, and whether a deploy/migration correlated.

---

## References

- External: `litellm-infra-external/infra/stacks/litellm/cloudwatch_alarms.tf`, `litellm-infra-external/infra/stacks/litellm/pagerduty-notifications.tf`, `litellm-infra-external/infra/stacks/litellm/variables.tf`
- Related runbooks: RB‑13 (DB migration step failure)
- Related tickets: BTSRE-3675
