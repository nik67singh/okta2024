# feature_flags (shared Python client)

Provider-agnostic feature-flag client backed by the **AWS AppConfig Agent**
sidecar (`localhost:2772`). Reusable across every Okta One Python service —
`api`, `backend/agent`, `Studio/apps/api`, and udp-rag services.

Mirrors the shared-library convention of `libs/python/observability`.

## Usage

```python
from feature_flags import flags

if flags().is_enabled("new_checkout_flow", default=False):   # fail-CLOSED, all users
    ...

# tuning value carried on an enabled flag:
timeout = flags().get_value("slow_path_tuning", "timeout_seconds", default=30)
```

`default` is the **fail-open / fail-closed** choice, decided per flag by the
caller. The client **never raises** — on agent-unreachable, timeout, non-200,
missing key, or malformed payload it returns your default and logs a warning.
This is what makes it safe to adopt before the AppConfig infra is live: every
flag simply reads as its default until the agent starts serving real values.

## Target audience / ramp (context)

AppConfig delivers one JSON blob per product/env. **Cohort targeting is
evaluated in this client** from attributes on each flag plus an optional
request `context` (identity from your auth layer).

Ramp over time by editing flag JSON (git → AppConfig), not by redeploying:

1. Admins only → `"allowed_okta_groups": ["admins"]`
2. Beta → `["admins", "beta-users"]`
3. Everyone → remove audience fields (or set `rollout_percent` to `100`)

```python
# Pass request identity every time you need cohort-aware evaluation
ctx = {
    "groups": request_user.groups,       # or okta_groups
    "email": request_user.email,
    "user_id": request_user.id,          # or sub — used for rollout_percent
}

if flags().is_enabled("new_search", default=False, context=ctx):
    ...
```

Example flag JSON in AppConfig:

```json
{
  "new_search": {
    "enabled": true,
    "allowed_okta_groups": ["admins", "beta-users"],
    "allowed_emails": [],
    "rollout_percent": 10
  },
  "experimental_tool": {
    "enabled": false
  }
}
```

| Flag attribute | Context key(s) | Behavior |
|---|---|---|
| *(none of the below)* | — | Global on/off via `enabled` only |
| `allowed_okta_groups` / `allowed_groups` | `groups` / `okta_groups` | Match if any overlap (string array or CSV) |
| `allowed_emails` | `email` | Case-insensitive match (string array or CSV) |
| `rollout_percent` (0–100) | `user_id` / `sub` / `email` | Stable hash bucket |

On an AWS AppConfig **Feature Flags** profile, define those as flag attributes
(`string array` for groups/emails, `number` for `rollout_percent`). The agent
serves a flat `{ flagKey: { enabled, ...attrs } }` object — that is what this
client reads. Empty allowlists are treated as “no rule” (global when `enabled`).

If the flag has audience rules and `context` is empty / does not match → **off**
(fail closed for targeted flags). Matching is OR across the rules that are set.

`get_value(..., context=ctx)` uses the same audience gate before returning an
attribute.

## Config (env — injected by the platform charts)

When `appconfig.enabled` is set on a service, the `ai-agent` / `next-app` charts
inject these into the app container (via `appconfig-agent.appEnv`). No manual
wiring needed at runtime.

| Env var | Meaning | Default |
|---|---|---|
| `APPCONFIG_APPLICATION` | AppConfig Application name | *(required)* |
| `APPCONFIG_ENVIRONMENT` | `dev` / `uat` / `prod` | *(required)* |
| `APPCONFIG_CONFIGURATION` | flag Configuration Profile | *(required)* |
| `APPCONFIG_AGENT_URL` | agent base URL | `http://localhost:2772` |

For tests / local runs, pass config explicitly:

```python
from feature_flags import FeatureFlags, AppConfigAgentProvider
ff = FeatureFlags(AppConfigAgentProvider(
    application="okta-one", environment="dev", configuration="okta-one-flags"))
```

## Consuming this package (per service)

- **`api`** (root, uv): add `"feature-flags"` to `[project].dependencies` and
  `feature-flags = { path = "../libs/python/feature-flags" }` under
  `[tool.uv.sources]` — same as `observability`. *(wired)*
- **`backend/agent`** (LangGraph): add `"../../libs/python/feature-flags/"` to
  `langgraph.json` `dependencies` — same as `observability`. *(wired)*
- **`Studio/apps/api`**: its Docker build context is `Studio/apps/api`, so a
  repo-root path dependency isn't reachable at build time as-is. Adopt by one of:
  (a) build from the repo root and `COPY libs/python/feature-flags` + `pip install`
  it (matches how root services vendor `observability`), or (b) `pip install -e`
  the path in local dev. **This is the one integration step the Studio API build
  must choose — not changed here to avoid touching the Studio Docker build blindly.**

## Provider-agnostic

`is_enabled` / `get_value` (with optional `context`) are the only surface call
sites use. Swapping AWS AppConfig for LaunchDarkly / Unleash later means adding
a new `FlagProvider` — **call sites keep the same API**.

## Guardrails

- **Never call AWS AppConfig APIs directly** from app replicas — metered cost
  scales with pod count. Always read the local agent.
- **Always pass a default** and treat "flag off" as a tested path.
- **Not a kill switch** — propagation is agent-poll + this client's TTL (~seconds).
- **Map identity → context in the app** — this library does not call Okta/FGA.
