# Runbook: Query LangSmith model & token usage from ClickHouse

**Status:** Active
**Applies to:** Internal only (self-hosted LangSmith on workload clusters: dev / uat / prod)
**Owner / Triage:** DevProd
**Severity:** P1
**Updated:** 2026-07-01
**Related code:** `k8s/overlays/{dev,uat,prod}/langchain/clickhouse-system-log-config.yaml`, `k8s/overlays/{dev,uat,prod}/addons/langsmith-values.yaml`

---

## Ownership & triage banner

> **Who fixes this:** DevProd (platform) for access/runbook; product team if `user_id` metadata is missing on traces.
> **Triage rule:** if ClickHouse pod/PVC unhealthy → treat as LangSmith platform incident; if queries return empty → check project/env and trace ingestion first.

---

## Symptom

An operator needs **model + token usage** for self-hosted LangSmith — typically **by day** and/or **by okta-one end-user**, sometimes broken down by **LangGraph node** and **Bedrock model ID**. The LangSmith UI **Usage** view shows org-level model/token trends but **does not break down by user** or by agent node. They ask whether ClickHouse can supply that data.

---

## What is (and is not) in ClickHouse

| Data | In ClickHouse? | Notes |
|---|---|---|
| LangSmith LLM runs, tokens, models | **Yes** — `default.runs`, `runs_metadata_kv`, … | Same data backing the UI usage charts |
| Per-user token usage (okta-one) | **Yes, when present** — join `runs` ↔ `runs_metadata_kv` where `key = 'user_id'` | Verified on dev 2026-07-01; values look like Okta IDs (`00u…`) |
| Per-user × LangGraph node × Bedrock model | **Yes** — metadata keys `langgraph_node` + `ls_model_name` on LLM runs | Verified on UAT 2026-07-01; see §7 |
| LangSmith **project** | **Yes** — `runs.session_id` (UUID); export as **`project_id`** | One value per LangSmith project (e.g. `okta-one-uat`); **not** a chat session |
| LangGraph **conversation thread** | **Yes** — `runs_metadata_kv` where `key = 'thread_id'` | Multi-turn conversation ID; see §7 / §10 |
| Single **request / turn** | **Yes** — `runs.trace_id` (UUID) | One trace = one user turn; see §7 / §10 |
| User email | **No** in ClickHouse | Only Okta `user_id`; map to email via Okta admin or §8 anonymized alias |
| ClickHouse internal `query_log` / `trace_log` | **No** — disabled | `clickhouse-system-log-config` removes system telemetry to save PVC space; unrelated to LangSmith traces |

---

## Prerequisites

- VPN + AWS SSO (see [`../platform-parameters.md`](../platform-parameters.md)).
- **Preferred:** read/exec on namespace `langchain` on the target workload cluster (`k-int-dev`, `k-int-uat`, `k-int-prod`).
- **Fallback:** if personal RBAC denies `langchain`, use the **tooling-cluster access path** in §Access paths below (borrows `argocd-{env}-application-controller` cluster-manager credentials — platform ops only).

Pod: `langsmith-clickhouse-0`, container: `clickhouse`, namespace: `langchain`.

---

## Access paths

### Path A — direct (if you have `langchain` RBAC)

```bash
kubectl --context k-int-dev exec -n langchain langsmith-clickhouse-0 -c clickhouse -- \
  clickhouse-client --query "SELECT 1"
```

Replace `k-int-dev` with `k-int-uat` / `k-int-prod` as needed.

### Path B — via tooling cluster (platform ops)

Use when `kubectl --context k-int-dev … -n langchain` returns `Forbidden`.

```bash
# 1) From tooling — mint a short-lived EKS token (ExecCredential JSON → .status.token)
CREDS=$(kubectl --context k-int-tooling exec -n argocd-dev \
  argocd-dev-application-controller-0 -- sh -c \
  'AWS_REGION=us-west-2 argocd-k8s-auth aws --cluster-name platform-pipeline-eks-cluster-dev')

TOKEN=$(python3 -c "import json,sys; print(json.load(sys.stdin)['status']['token'])" <<< "$CREDS")

# 2) Build a temporary kubeconfig (dev example)
EKS_ENDPOINT=$(AWS_PROFILE=okta-bt-bt-sre-platform-dev aws eks describe-cluster \
  --name platform-pipeline-eks-cluster-dev --region us-west-2 --query cluster.endpoint --output text)
CA_B64=$(AWS_PROFILE=okta-bt-bt-sre-platform-dev aws eks describe-cluster \
  --name platform-pipeline-eks-cluster-dev --region us-west-2 \
  --query cluster.certificateAuthority.data --output text)

cat > /tmp/langsmith-ch.kubeconfig <<EOF
apiVersion: v1
kind: Config
clusters:
- name: dev
  cluster:
    server: ${EKS_ENDPOINT}
    certificate-authority-data: ${CA_B64}
contexts:
- name: dev
  context:
    cluster: dev
    user: argocd-controller
current-context: dev
users:
- name: argocd-controller
  user:
    token: ${TOKEN}
EOF
chmod 600 /tmp/langsmith-ch.kubeconfig

# 3) Run queries
kubectl --kubeconfig /tmp/langsmith-ch.kubeconfig exec -n langchain langsmith-clickhouse-0 -c clickhouse -- \
  clickhouse-client --multiquery < queries.sql

rm -f /tmp/langsmith-ch.kubeconfig
```

For UAT/prod: swap `argocd-dev` → `argocd-uat` / `argocd-prod`, controller pod name, cluster name, and AWS profile per [`../platform-parameters.md`](../platform-parameters.md).

---

## Verified queries (dev, 2026-07-01)

All queries below were run successfully against `platform-pipeline-eks-cluster-dev`. Use `FORMAT PrettyCompact` (or `CSV`) on the client.

Helper — wrap any query:

```bash
CH='kubectl --context k-int-dev exec -n langchain langsmith-clickhouse-0 -c clickhouse -- clickhouse-client --query'
# or: CH='kubectl --kubeconfig /tmp/langsmith-ch.kubeconfig exec ...'
```

### 1. Model + tokens by day (org-level — mirrors UI usage shape)

```sql
SELECT
    toDate(start_time) AS day,
    name AS model,
    sum(total_tokens) AS total_tokens,
    sum(prompt_tokens) AS prompt_tokens,
    sum(completion_tokens) AS completion_tokens,
    count() AS llm_calls
FROM runs
WHERE run_type = 'llm'
  AND start_time >= now() - INTERVAL 14 DAY
  AND is_deleted = 0
GROUP BY day, model
ORDER BY day DESC, total_tokens DESC
LIMIT 20;
```

**Expected (dev sample):** dominant model `ChatBedrockConverse`; daily totals in the millions of tokens during active dev usage.

### 2. Check whether per-user metadata exists

`runs_metadata_kv` uses columns **`key`** and **`value`** (not `metadata_key`).

```sql
SELECT key, count() AS cnt
FROM runs_metadata_kv
WHERE key IN ('user_id', 'user_sub', 'langgraph_auth_user_id')
GROUP BY key
ORDER BY cnt DESC;
```

**Expected (dev sample):** hundreds of thousands of rows per key when okta-one agent tags traces.

### 3. Tokens by day + user + model (primary per-user report)

Join LLM runs to metadata. Values are JSON-encoded strings — strip quotes:

```sql
SELECT
    toDate(r.start_time) AS day,
    trim(BOTH '"' FROM m.value) AS user_id,
    r.name AS model,
    sum(r.total_tokens) AS total_tokens,
    sum(r.prompt_tokens) AS prompt_tokens,
    sum(r.completion_tokens) AS completion_tokens,
    count() AS llm_calls
FROM runs AS r
INNER JOIN runs_metadata_kv AS m
    ON r.id = m.run_id
WHERE r.run_type = 'llm'
  AND m.key = 'user_id'
  AND r.start_time >= now() - INTERVAL 7 DAY
  AND m.is_deleted = 0
  AND r.is_deleted = 0
GROUP BY day, user_id, model
ORDER BY day DESC, total_tokens DESC
LIMIT 50;
```

**Expected (dev sample):** rows like `2026-07-01 | 00uygfrp18QpJL8xD1d7 | ChatBedrockConverse | 2720130 | …`.

> **Note:** `runs.name` on LLM spans is the LangChain wrapper name (e.g. `ChatBedrockConverse`), **not** the Bedrock model ID. For `us.anthropic.claude-sonnet-4-6` / `us.amazon.nova-2-lite-v1:0`, use §7 (`ls_model_name` metadata).

### 4. Daily token totals by user (rollup)

```sql
SELECT
    toDate(r.start_time) AS day,
    trim(BOTH '"' FROM m.value) AS user_id,
    sum(r.total_tokens) AS total_tokens,
    count() AS llm_calls
FROM runs AS r
INNER JOIN runs_metadata_kv AS m
    ON r.id = m.run_id
WHERE r.run_type = 'llm'
  AND m.key = 'user_id'
  AND r.start_time >= now() - INTERVAL 30 DAY
  AND m.is_deleted = 0
  AND r.is_deleted = 0
GROUP BY day, user_id
ORDER BY day DESC, total_tokens DESC;
```

### 5. Sanity — PVC / table size

```sql
SELECT formatReadableSize(sum(bytes_on_disk)) AS runs_tables_on_disk
FROM system.parts
WHERE database = 'default' AND table LIKE 'runs%' AND active;
```

**Expected (dev sample):** ~2–3 GiB active runs data on a 100Gi PVC (low utilization after system-log disable).

### 6. Optional — LangSmith platform user column (`ls_user_id`)

Some runs also populate `runs.ls_user_id` (LangSmith account user, not always the okta-one end user). On dev, most LLM runs had zero UUID; prefer metadata `user_id` for product users.

```sql
SELECT
    ls_user_id = toUUID('00000000-0000-0000-0000-000000000000') AS is_empty,
    count() AS llm_runs,
    sum(total_tokens) AS total_tokens
FROM runs
WHERE run_type = 'llm'
  AND start_time >= now() - INTERVAL 14 DAY
GROUP BY is_empty;
```

---

## Verified queries — per-user × node × model export (UAT, 2026-07-01)

Use these when the requested output shape is **`Email | project_id | thread_id | trace_id | node | model | first_day | last_day | in_tok | out_tok`** (one row per user × LangSmith project × LangGraph thread × trace × node × model; `first_day` / `last_day` show the earliest and latest contributing run dates for that row).

### Key fields (okta-one agent)

LangSmith overloads **“session”** — use the column names below in exports to avoid confusion.

| Source | Export column | Meaning | Example |
|---|---|---|---|
| `runs.session_id` | **`project_id`** | LangSmith tracing **project** (container for all traces in `okta-one-uat`, etc.) | `df7fdce8-89eb-4b84-b006-31deabdf9c59` |
| `runs_metadata_kv` (`thread_id`) | **`thread_id`** | LangGraph **conversation thread** (multi-turn) | `019ef0d6-1f66-7811-8add-7faf054d61be` |
| `runs.trace_id` | **`trace_id`** | Single **request / turn** (one trace) | `019ef0d6-23c2-7c10-bf73-73615a8a77d5` |
| `runs_metadata_kv` (`user_id`) | (via `Email` alias) | End-user Okta ID | `00u104xohnp8bB6zL1d7` |
| `runs_metadata_kv` (`langgraph_node`) | `node` | Agent graph node | `model_node`, `intent_check` |
| `runs_metadata_kv` (`ls_model_name`) | `model` | Bedrock model ID | `us.anthropic.claude-sonnet-4-6` |

All metadata keys must exist on the **same run** (`run_type = 'llm'` for §7; tool runs for §10). Values are JSON-encoded strings — use `trim(BOTH '"' FROM value)`. Resolve `project_id` → project name in the LangSmith UI or API.

### 7. Export — user × node × model (CSV)

**Lifetime totals** over all retained data, with `first_day` / `last_day` on each row. Add `AND r.start_time >= …` to bound the window; for one row per calendar day use §9 instead.

```sql
WITH base AS (
    SELECT
        toString(r.session_id) AS project_id,
        trim(BOTH '"' FROM mt.value) AS thread_id,
        toString(r.trace_id) AS trace_id,
        trim(BOTH '"' FROM mu.value) AS user_id,
        trim(BOTH '"' FROM mn.value) AS node,
        trim(BOTH '"' FROM mm.value) AS model,
        toDate(r.start_time) AS day,
        r.prompt_tokens AS in_tok,
        r.completion_tokens AS out_tok
    FROM runs AS r
    INNER JOIN runs_metadata_kv AS mu ON r.id = mu.run_id AND mu.key = 'user_id'
    INNER JOIN runs_metadata_kv AS mt ON r.id = mt.run_id AND mt.key = 'thread_id'
    INNER JOIN runs_metadata_kv AS mn ON r.id = mn.run_id AND mn.key = 'langgraph_node'
    INNER JOIN runs_metadata_kv AS mm ON r.id = mm.run_id AND mm.key = 'ls_model_name'
    WHERE r.run_type = 'llm'
      AND r.is_deleted = 0
      AND mu.is_deleted = 0
      AND mt.is_deleted = 0
      AND mn.is_deleted = 0
      AND mm.is_deleted = 0
      -- Optional: single LangSmith project (runs.session_id)
      -- AND r.session_id = toUUID('df7fdce8-89eb-4b84-b006-31deabdf9c59')
      -- Optional: single conversation thread
      -- AND trim(BOTH '"' FROM mt.value) = '019ef0d6-1f66-7811-8add-7faf054d61be'
      -- Optional: single trace / turn
      -- AND r.trace_id = toUUID('019ef0d6-23c2-7c10-bf73-73615a8a77d5')
      AND mn.value IN (
          '"followup_check"', '"intent_check"', '"model_node"', '"postprocess"',
          '"reasoner_think"', '"load_skill"', '"fallback"'
      )
      -- Optional date bound:
      -- AND r.start_time >= toDateTime('2026-06-01 00:00:00', 'UTC')
),
user_map AS (
    SELECT
        user_id,
        concat('user_', lpad(toString(row_number() OVER (ORDER BY user_id)), 3, '0')) AS email
    FROM (SELECT DISTINCT user_id FROM base)
)
SELECT
    um.email AS Email,
    b.project_id AS project_id,
    b.thread_id AS thread_id,
    b.trace_id AS trace_id,
    b.node AS node,
    b.model AS model,
    min(b.day) AS first_day,
    max(b.day) AS last_day,
    sum(b.in_tok) AS in_tok,
    sum(b.out_tok) AS out_tok
FROM base AS b
INNER JOIN user_map AS um ON b.user_id = um.user_id
GROUP BY um.email, b.user_id, b.project_id, b.thread_id, b.trace_id, b.node, b.model
ORDER BY um.email, b.project_id, b.thread_id, b.trace_id, b.node, b.model
FORMAT CSVWithNames;
```

**Run from tooling (UAT example):**

```bash
# Build /tmp/langsmith-ch.kubeconfig per §Path B — use argocd-uat + platform-pipeline-eks-cluster-uat

kubectl --kubeconfig /tmp/langsmith-ch.kubeconfig exec -n langchain langsmith-clickhouse-0 -c clickhouse -- \
  clickhouse-client --query "<paste query 7>" \
  > uat-token-usage-by-user-node-model.csv
```

**Expected (UAT sample, 2026-06-12 → 2026-07-01):** ~23k rows, ~191 users, ~1.9k threads; most rows use project `df7fdce8-89eb-4b84-b006-31deabdf9c59`. Roll up by dropping `trace_id` and/or `thread_id` from `GROUP BY` for coarser reports.

### 8. User ID map (de-anonymize `user_NNN`)

Companion to query §7 / §10 when `Email` uses anonymized aliases. Includes each user's first and last LLM run dates (with `user_id` metadata):

```sql
WITH users AS (
    SELECT
        trim(BOTH '"' FROM mu.value) AS user_id,
        toDate(r.start_time) AS day
    FROM runs AS r
    INNER JOIN runs_metadata_kv AS mu ON r.id = mu.run_id AND mu.key = 'user_id'
    WHERE r.run_type = 'llm'
      AND r.is_deleted = 0
      AND mu.is_deleted = 0
),
user_map AS (
    SELECT
        user_id,
        concat('user_', lpad(toString(row_number() OVER (ORDER BY user_id)), 3, '0')) AS email
    FROM (SELECT DISTINCT user_id FROM users)
)
SELECT
    um.email AS Email,
    um.user_id AS okta_user_id,
    min(u.day) AS first_day,
    max(u.day) AS last_day
FROM users AS u
INNER JOIN user_map AS um ON u.user_id = um.user_id
GROUP BY um.email, um.user_id
ORDER BY um.email
FORMAT CSVWithNames;
```

Map `okta_user_id` → corporate email in Okta Admin (ClickHouse does not store email).

### 9. Same export, with daily breakdown

Add `toDate(r.start_time) AS day` to the `base` CTE select list and to `GROUP BY`:

```sql
-- In the base CTE, add:
toDate(r.start_time) AS day,

-- In the final SELECT, add day as the first column and include it in GROUP BY / ORDER BY
```

### 10. MCP tool calls — token usage (attributed)

LangSmith stores MCP / agent tools as **`run_type = 'tool'`** rows. Tool spans **never carry tokens** (`total_tokens = 0` on tool rows). The tool name is in **`runs.name`** (e.g. `KendraSearch`, `prepare_hr_case`, `submit_hr_case`).

To estimate tokens **caused by** each tool call, attribute the **next `model_node` LLM span** in the same trace that starts within **30 seconds** after the tool `start_time`. This matches okta-one’s graph: tool execution → model turn that consumes tool output.

**Org-level rollup:**

```sql
WITH tool_events AS (
    SELECT
        tool.id AS tool_run_id,
        tool.name AS tool_name,
        sum(llm.prompt_tokens) AS in_tok,
        sum(llm.completion_tokens) AS out_tok
    FROM runs AS tool
    INNER JOIN runs AS llm
        ON tool.trace_id = llm.trace_id
        AND llm.run_type = 'llm'
        AND llm.is_deleted = 0
        AND llm.start_time >= tool.start_time
        AND llm.start_time <= tool.start_time + INTERVAL 30 SECOND
    INNER JOIN runs_metadata_kv AS mn
        ON llm.id = mn.run_id
        AND mn.key = 'langgraph_node'
        AND trim(BOTH '"' FROM mn.value) = 'model_node'
    WHERE tool.run_type = 'tool'
      AND tool.is_deleted = 0
    GROUP BY tool_run_id, tool_name
)
SELECT
    tool_name,
    count() AS tool_calls,
    sum(in_tok) AS in_tok,
    sum(out_tok) AS out_tok
FROM tool_events
GROUP BY tool_name
ORDER BY tool_calls DESC
FORMAT PrettyCompact;
```

**Per-user export (`Email | project_id | thread_id | trace_id | tool_name | first_day | last_day | tool_calls | in_tok | out_tok`):**

```sql
WITH tool_events AS (
    SELECT
        toString(tool.session_id) AS project_id,
        trim(BOTH '"' FROM mt.value) AS thread_id,
        toString(tool.trace_id) AS trace_id,
        trim(BOTH '"' FROM mu.value) AS user_id,
        tool.id AS tool_run_id,
        tool.name AS tool_name,
        toDate(tool.start_time) AS day,
        sum(llm.prompt_tokens) AS in_tok,
        sum(llm.completion_tokens) AS out_tok
    FROM runs AS tool
    INNER JOIN runs_metadata_kv AS mu
        ON tool.id = mu.run_id AND mu.key = 'user_id'
    INNER JOIN runs_metadata_kv AS mt
        ON tool.id = mt.run_id AND mt.key = 'thread_id'
    INNER JOIN runs AS llm
        ON tool.trace_id = llm.trace_id
        AND llm.run_type = 'llm'
        AND llm.is_deleted = 0
        AND llm.start_time >= tool.start_time
        AND llm.start_time <= tool.start_time + INTERVAL 30 SECOND
    INNER JOIN runs_metadata_kv AS mn
        ON llm.id = mn.run_id
        AND mn.key = 'langgraph_node'
        AND trim(BOTH '"' FROM mn.value) = 'model_node'
    WHERE tool.run_type = 'tool'
      AND tool.is_deleted = 0
      AND mu.is_deleted = 0
      AND mt.is_deleted = 0
      -- Optional: single LangSmith project
      -- AND tool.session_id = toUUID('df7fdce8-89eb-4b84-b006-31deabdf9c59')
    GROUP BY project_id, thread_id, trace_id, user_id, tool_run_id, tool_name, day
),
user_map AS (
    SELECT
        user_id,
        concat('user_', lpad(toString(row_number() OVER (ORDER BY user_id)), 3, '0')) AS email
    FROM (SELECT DISTINCT user_id FROM tool_events)
)
SELECT
    um.email AS Email,
    te.project_id AS project_id,
    te.thread_id AS thread_id,
    te.trace_id AS trace_id,
    te.tool_name AS tool_name,
    min(te.day) AS first_day,
    max(te.day) AS last_day,
    count() AS tool_calls,
    sum(te.in_tok) AS in_tok,
    sum(te.out_tok) AS out_tok
FROM tool_events AS te
INNER JOIN user_map AS um ON te.user_id = um.user_id
GROUP BY um.email, te.user_id, te.project_id, te.thread_id, te.trace_id, te.tool_name
ORDER BY um.email, te.project_id, te.thread_id, te.trace_id, te.tool_name
FORMAT CSVWithNames;
```

**Run from tooling (UAT example):**

```bash
kubectl --kubeconfig /tmp/langsmith-ch.kubeconfig exec -n langchain langsmith-clickhouse-0 -c clickhouse -- \
  clickhouse-client --query "<paste query §10 per-user export>" \
  > uat-mcp-tool-token-usage.csv
```

**Expected (UAT sample, 2026-06-12 → 2026-07-01):** ~4.2k rows across ~191 users. Top tools by call volume: `KendraSearch`, `prepare_hr_case`, `submit_hr_case`. Use query §8 to de-anonymize `user_NNN`.

### 11. MCP tools — daily breakdown

Add `toDate(tool.start_time) AS day` to the `tool_events` CTE in query §10 and include `day` in the final `SELECT`, `GROUP BY`, and `ORDER BY`.

---

## Caveats

1. **Not all runs have `user_id` metadata** — LLM calls without the join under-report totals. Compare query §1 (all LLM runs) vs §3 (tagged only).
2. **`user_id` is an Okta-style ID**, not email. Query §8 produces a stable `user_NNN` alias; map `okta_user_id` to email in Okta Admin.
3. **`runs.name` ≠ Bedrock model ID** on LLM spans — use `ls_model_name` metadata (§7), not `runs.name` (§3).
4. **MCP tool tokens are attributed, not stored** — tool rows have zero tokens (§10). The 30-second `model_node` join is a heuristic; tools followed by a different node, multiple model turns, or delayed LLM calls may be under- or over-counted.
5. **`runs.session_id` ≠ chat session** — LangSmith stores the tracing **project** in `runs.session_id`. Export it as **`project_id`**. Conversation threads use metadata **`thread_id`**; single turns use **`trace_id`**. Do not use `runs.session_id` to group multi-turn chats.
6. **Read-only** — do not run mutations / `ALTER DELETE` on production ClickHouse without an explicit change window (LangSmith docs warn about mutation cost).
7. **Granular Usage API** (`/api/v1/orgs/current/billing/granular-usage?group_by=user`) counts **traces**, not tokens/models, and is a separate billing pipeline — not enabled in our Helm values today.

---

## Alternative: LangSmith API (no ClickHouse shell)

For scripted export without cluster access:

```python
from langsmith import Client

client = Client(
    api_url="https://langsmith.dev.atko.ai/api/v1",
    api_key="<org-admin-or-service-key>",
)

for run in client.list_runs(
    project_name="okta-one-dev",
    run_type="llm",
    # filter='and(eq(metadata_key, "user_id"), eq(metadata_value, "00u…"))',
):
    print(run.start_time, run.name, run.total_tokens, run.extra.get("metadata"))
```

---

## Verification

- Query §1 returns recent days with plausible token totals.
- Query §2 shows `user_id` metadata keys present.
- Query §3 returns multiple distinct `user_id` values when okta-one traffic is active.
- Query §7 returns rows with distinct `project_id`, `thread_id`, and `trace_id` values, plus `node`, `model`, and plausible `first_day` / `last_day`.
- Query §8 row count matches distinct users in §7; `first_day` / `last_day` span each user's activity window.
- Query §10 returns MCP tool names with `project_id`, `thread_id`, `trace_id`, non-zero attributed tokens, and per-row date bounds.

---

## References

- Internal: `k8s/overlays/dev/langchain/clickhouse-system-log-config.yaml` (system logs off)
- Internal: `k8s/base/addons/langsmith-values.yaml` (embedded ClickHouse)
- LangSmith: [Export traces](https://docs.langchain.com/langsmith/export-traces), [Granular usage API](https://docs.langchain.com/langsmith/granular-usage)
- Related: [LangSmith prompt pull 404](../langsmith-prompt-pull-404-self-hosted.md)
