# Runbook: LangSmith `/commits/.../latest` returns 404 in self-hosted

**Status:** ✅ RESOLVED — root cause was a misconfigured `LANGSMITH_ENDPOINT` pointing at the **backend** ClusterIP, which bypasses the frontend nginx proxy that serves `/commits`. Confirmed by LangChain support (Gethin Dibben, 2026-06-30). Fixed by pointing the endpoint at the ingress/frontend.
**Affected:** dev + uat workload clusters (any product pulling prompts from in-cluster self-hosted LangSmith)
**Updated:** 2026-06-30
**Related code:** `okta-one/backend/agent/agent_core/services/prompts.py`; the `LANGSMITH_ENDPOINT` env wiring for the agent

---

## Symptom

The agent emits `LangSmith prompt pull failed` for every prompt fetch:

```
Resource not found for /commits/-/ask-bt-system-prompt/latest.
HTTPError('404 Client Error: Not Found for url:
http://langsmith-backend.langchain.svc.cluster.local:1984/api/v1/commits/-/ask-bt-system-prompt/latest')
```

System prompts fall back to a hardcoded `DEFAULT_SYSTEM_PROMPT` (degraded quality). The tone prompt has **no fallback** — its absence silently strips voice/style guidance from every reply.

---

## Root cause (CONFIRMED by LangChain)

`LANGSMITH_ENDPOINT` was set to the **backend** ClusterIP service:

```
LANGSMITH_ENDPOINT = http://langsmith-backend.langchain.svc.cluster.local:1984/api/v1   # ← WRONG
```

Self-hosted LangSmith routes certain API paths — **including `/commits`** — through a **frontend nginx proxy** that rewrites and forwards them to the correct internal service. Pointing the SDK directly at `langsmith-backend:1984` bypasses that proxy entirely, so those routes return **404**. The backend ClusterIP is an internal service and is **not** a valid SDK endpoint.

> LangChain support (Gethin Dibben): *"LANGSMITH_ENDPOINT should always point at the LangSmith frontend service (or your ingress URL), not directly at the backend service. Internally, LangSmith routes certain API paths including `/commits` through a frontend nginx proxy which rewrites and forwards those requests to the correct internal service. Pointing directly at `langsmith-backend:1984` bypasses that proxy entirely, so those routes return 404. … The direct backend ClusterIP is an internal service and is not intended to be used as the SDK endpoint."*

It is **not** a network/auth/RBAC issue, and it is **not** the prompt data — both are healthy. The requests simply weren't reaching the proxy layer that serves `/commits`.

---

## Fix (APPLIED)

Point `LANGSMITH_ENDPOINT` at the **frontend / ingress**, never the backend:

```
# Option A — fully-qualified ingress URL (used; confirmed working)
LANGSMITH_ENDPOINT = https://langsmith.<env>.atko.ai

# Option B — in-cluster frontend ClusterIP (keeps traffic in-cluster, avoids the LB round-trip)
LANGSMITH_ENDPOINT = http://langsmith-frontend.langchain.svc.cluster.local:<port>
```

Both route through the nginx proxy that handles `/commits`. **Do not** use `langsmith-backend.langchain.svc.cluster.local:1984` as the SDK endpoint.

> Note on the `/api/v1` suffix: the SDK appends `/api/v1` itself. With the ingress (`https://langsmith.<env>.atko.ai`) pass the bare host; don't double-append `/api/v1`. (The chart previously carried a trailing `/api/v1` that the SDK de-duplicated — harmless, but the host was the real problem.)

---

## ⚠️ Superseded hypothesis (kept so the next responder doesn't re-chase it)

An earlier version of this runbook hypothesized the 404 was the `/commits/.../latest` **environment-alias resolver** requiring a commit to be "promoted" to a default environment, and proposed a code-side **list-commits + pull-by-hash** workaround (former "Option 0"). **That hypothesis was wrong.** The data layer and the alias were fine; requests simply weren't hitting the frontend proxy that serves `/commits`. Any apparent "the list endpoint works / `/latest` doesn't" signal during that investigation was an artifact of which paths happened to be (mis)handled when bypassing the proxy. **No code workaround is needed** — the fix is purely the endpoint host. If you see references to environment promotion, commit-hash pinning, or `list_prompt_commits` shims for this issue, disregard them.

---

## Related agent-side config (`prompts.py`)

Two earlier coordinated changes remain in `okta-one/backend/agent/agent_core/services/prompts.py` and are still fine, with one caveat now that the endpoint is correct:

1. **Workspace prefix** — `_qualify_prompt_name()` prepends `default/` (configurable via `LANGSMITH_PROMPT_OWNER`) so the prompt identifier is `default/<name>`. Still correct.
2. **Endpoint-gated SDK guard bypass** — `_is_trusted_langsmith_endpoint()` allowlists hosts for which `dangerously_pull_public_prompt=True` is set. **Make sure the allowlist matches the host now in use:** `langsmith.*.atko.ai` is already allowlisted (Option A). If you switch to the in-cluster frontend (Option B), add `langsmith-frontend.*.svc.cluster.local`. The old `langsmith-backend...:1984` allowlist entry is now moot — that host must no longer be the endpoint.

---

## Verification

```bash
POD=$(kubectl --context=k-int-dev get pod -n okta-one \
  -l app.kubernetes.io/name=okta-one-agent -o name | head -1 | cut -d/ -f2)

# With LANGSMITH_ENDPOINT now on the ingress/frontend, this returns the prompt (was 404):
kubectl --context=k-int-dev exec -n okta-one "$POD" -c okta-one-agent -- python -c '
from langsmith import Client
print(Client().pull_prompt("default/ask-bt-system-prompt", dangerously_pull_public_prompt=True))'
```

- **istio-proxy access logs:** `/commits/...` requests now end in `→ 200` (pre-fix: `→ 404`). Note the `authority` will be the ingress/frontend host, not `langsmith-backend`.
- **CloudWatch** `OktaOne/Agent → LangSmithPromptFailure` drops to zero datapoints (emitted only on failure).

---

## Hostnames + identifiers

| Resource | Value | Use as SDK endpoint? |
|---|---|---|
| Self-hosted LangSmith — **ingress** (dev) | `https://langsmith.dev.atko.ai` | ✅ **Yes** (confirmed working) |
| Self-hosted LangSmith — **ingress** (uat) | `https://langsmith.uat.atko.ai` | ✅ **Yes** |
| Self-hosted LangSmith — **frontend** ClusterIP | `http://langsmith-frontend.langchain.svc.cluster.local:<port>` | ✅ Yes (in-cluster alt; confirm port) |
| Self-hosted LangSmith — **backend** ClusterIP | `http://langsmith-backend.langchain.svc.cluster.local:1984` | ❌ **No** — internal only; bypasses the proxy → 404 on `/commits` |
| Cloud LangSmith (do NOT trust for guard bypass) | `https://smith.langchain.com` | n/a |
| Org / Workspace | `Default` / `Workspace 1` | |
| Tenant ID | `eb01f118-450b-4ea0-b4a2-9b99082f64e4` | |
| API key (Service, Workspace 1) | K8s secret `okta-one-agent-secrets/langsmith_api_key` | |
| Affected prompts (under `default/`) | `ask-bt-system-prompt`, `pops-bot-system-prompt`, `okta-one-tone-prompt`, `okta-one-self-awareness-prompt`, `expense-bot-system-prompt` | |
| langsmith Python SDK on agent pod | `0.8.15` | |

---

## References

- LangChain support thread confirming the root cause (frontend proxy vs backend ClusterIP), 2026-06-30.
- Code: `okta-one/backend/agent/agent_core/services/prompts.py` (`_qualify_prompt_name`, `_is_trusted_langsmith_endpoint`).
- Related: LangSmith internal divergences (self-hosted requires `basicAuth.enabled: true`; no IAM DB auth).
