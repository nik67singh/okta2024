# Developer Database Access

Read-only access to Aurora PostgreSQL via RDS Proxy + IAM auth — works with any DB IDE (DataGrip, DBeaver, TablePlus, psql, etc.).

Developers connect with short-lived IAM tokens — no shared password is ever distributed.
Onboarding/offboarding is done entirely in IAM Identity Center (add/remove from PowerUser).

## How it works

```
Developer (VPN)
  → scripts/db-token.sh <env>   (assumes developer-db-access role, generates 15-min token)
  → RDS Proxy  (iam_auth=REQUIRED; holds the real DB password internally)
  → Aurora PostgreSQL  (developer_readonly role: SELECT only on public + cs_external)
```

The real DB password lives only in Secrets Manager and is read exclusively by the proxy.
Developers never see it and nothing goes in `~/.aws/config`.

---

## Prerequisites

1. **Corporate VPN** connected (`172.24.0.0/16`)
2. **AWS CLI** installed
3. Any PostgreSQL client / DB IDE
4. **SSO access** to the relevant AWS account (PowerUser or equivalent)
   - Dev + UAT: account `334602727034`
   - Prod: account `322533970781`

---

## Connection details

| | Dev | UAT | Prod |
|---|---|---|---|
| **Proxy host** | `ai-agents-external-langgraph-config-proxy-dev.proxy-cbewm6g4mxol.us-west-2.rds.amazonaws.com` | `ai-agents-external-langgraph-config-proxy-uat.proxy-cbewm6g4mxol.us-west-2.rds.amazonaws.com` | `ai-agents-external-langgraph-config-proxy-prod.proxy-cxo6ausg0s71.us-west-2.rds.amazonaws.com` |
| **Port** | `5432` | `5432` | `5432` |
| **Database** | `langgraph_config` | `langgraph_config` | `langgraph_config` |
| **Username** | `developer_readonly` | `developer_readonly` | `developer_readonly` |
| **SSL** | required | required | required |

---

## Connecting

### Step 1 — Generate a token

```bash
scripts/db-token.sh dev    # or uat / prod
```

The script handles authentication automatically via `local/ada.sh`:
- If no active session exists, it prompts you to authenticate.
- If you're targeting **prod** but are authenticated to the dev/uat account, it detects
  the mismatch and re-prompts so you can select the prod account.

After authenticating it assumes the `developer-db-access` IAM role and prints the token.
**Copy only the token** — the last line of output (the connection details above it are just for reference).

The token is valid for 15 minutes. The proxy keeps active connections alive past expiry —
you only need a fresh token when your IDE reconnects from scratch.

### Step 2 — Create the connection in your DB IDE

Use these connection details:

| Field | Value |
|---|---|
| Host | *(proxy host from the table above)* |
| Port | `5432` |
| Database | `langgraph_config` |
| Username | `developer_readonly` |
| Password | *(paste the token from Step 1)* |
| SSL mode | `require` |

### Refreshing the token after reconnect

```bash
scripts/db-token.sh dev
```

Paste the new token into your IDE's connection password field. No need to recreate the connection.

---

## Sandbox databases (dev only)

Sandbox databases (`sandbox_pr_N`) are created per pull request in the same dev cluster.
Use the dev connection with the database name changed to your PR number:

```
Database: sandbox_pr_42   (replace 42 with your PR number)
```

The `developer_readonly` role has SELECT access on all sandbox databases, granted automatically
by the sandbox pipeline after each migration run.

---

## Schemas available

| Schema | Contents |
|---|---|
| `public` | LangGraph runtime tables, alembic migration history |
| `cs_external` | Skill/tool catalog (`skill`, `tool`, `skill_category`, …) |

Access is `SELECT` only. `INSERT`, `UPDATE`, `DELETE`, and DDL are blocked.
