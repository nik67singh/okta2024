# LiteLLM runtime patches

`litellm_entrypoint.py` replaces the `litellm` CLI in the proxy container and
installs the patches below before `run_server()`. The directory ships as the
`litellm-patches` ConfigMap (see `../kustomization.yaml`) and mounts at
`/app/patches`, so every module resolves off `sys.path[0]`. `README.md` is NOT in
the ConfigMap.

Every patch is **advisory**: it logs `[litellm-patch] ...` and returns when its
target has moved. A raise here CrashLoops all 24 replicas, which is strictly
worse than the behaviour the patch restores.

Two things follow from that and are easy to get wrong:

- **Match the buggy shape, not the fixed one.** A guard written against the
  patch's own output reports an already-fixed upstream as incompatible. This
  crashed every replica on the v1.97.0 bump.
- **`apply_all()` runs twice** — at entrypoint import and in each gunicorn
  worker's `post_fork`. A module sets its `_applied` flag only where the patch
  installed or proved unnecessary, so an import that failed at startup retries
  in the worker.

## Live patches

Pinned dest-dev ARM64 image is `1.105.0-enterprise` (package version `1.105.0`; prod overlays remain `v1.103.2`). The router schema patch allows `1.100.1`, `1.101.0`, `1.102.1`, `1.103.2`, `1.104.1`, `1.104.2`, and `1.105.0`. The original five patches install,
plus MCP routing UTF-8 guards, router schema fields, Gunicorn drain, and Claude
stream/deadline handling. Isolated checks cover TLS flags, suffix allowlisting, scoped JWT membership,
ID-JAG discovery, and identity headers on the real MCP client constructor.
The email fallback patch has separate pinned-image regression tests documented below.
The wrapped MCP signatures and JWT sync implementation are unchanged from
`v1.99.1`; the upstream ID-JAG discovery gap remains.

| module | what it fixes | drop when |
|---|---|---|
| `patch_ssl_trust.py` | Python 3.13 `VERIFY_X509_STRICT` rejects internal Okta CAs that set `CA:TRUE` without the critical flag, breaking httpx to `*.saasure.net` | the Okta CAs re-issue with critical Basic Constraints |
| `patch_url_allowlist.py` | `user_url_allowed_hosts` is exact-match, so `.svc.cluster.local` never matches an MCP server host and the SSRF guard 400s every `/register` | `_is_host_allowlisted` grows suffix support |
| `patch_kb_resource_names.py` | Bedrock RAG auto-create hardcodes `litellm-kb-{8hex}`; prefix with `LITELLM_KB_ENV` so dest IAM can stay `litellm-kb-dev-*` / `litellm-kb-prod-*` | upstream accepts a resource-name prefix |
| `patch_jwt_team_sync.py` | upstream reconciles the user's *whole* team list against the JWT claim, dropping SCIM/manually managed teams | upstream scopes reconciliation |
| `patch_jwt_email_fallback.py` | accepts email-first/sub-fallback identity during the access-token to ID-token migration, including existing virtual-key mappings | all clients use ID tokens and identity/key mappings have migrated to native email fields |
| `patch_mcp_oauth_discovery.py` | dest admits `oauth2_id_jag` and names LiteLLM JWT issuers (`_jwt_auth_issuers()`). Does **not** import genai `patch_okta_id_jag` | `grep oauth2_id_jag discoverable_endpoints.py` returns a hit |
| `patch_mcp_oauth_limits.py` / `oauth_rate_limit.py` | opt-in shared Redis token throttling for delegated Zoom/Slack/Atlassian OAuth, plus sampled credential-free challenge diagnostics | native limiter exists; dest ships enabled=`false` like genai |
| `patch_mcp_identity.py` | forwards `X-Litellm-User-Token` / `X-Litellm-User-Email` to allowlisted MCP servers — a local feature, not an upstream bug | never (unless LiteLLM adds per-user identity forwarding) |
| `patch_mcp_routing.py` | both JSON parses of the 4096-byte MCP routing preview raise `UnicodeDecodeError` when a UTF-8 character straddles the cap | native parses handle encoding errors |
| `patch_mcp_cold_routing.py` | opt-in authenticated discovery when a worker has no managed-tool mapping (`LITELLM_MCP_COLD_ROUTING_ENABLED=true`) | native discovery covers unmapped workers |
| `patch_mcp_stream_drain.py` / `mcp_asgi_bridge.py` | canary-only MCP SSE shutdown framing; no-op unless `LITELLM_MCP_STREAM_DRAIN_ENABLED=true` | native transport drains SSE on SIGTERM |
| `patch_router_config.py` | admin schema ignores stream_timeout / default_litellm_params / max_fallbacks on 1.100.1 / 1.101.0 / 1.102.1 / 1.103.2 / 1.104.1 / 1.104.2 / 1.105.0 | native schema accepts those fields |
| `patch_gunicorn_drain.py` | custom Gunicorn loader keeps 30s graceful / 2s keepalive; sets 1950s drain and 75s keepalive | runner exposes equivalent drain controls |
| `patch_claude_transport.py` / `inference_stream.py` | bounds uploads/inference and owns cancellation across Anthropic, Chat and Responses streams | upstream covers the same boundaries |
| `patch_claude_observability.py` | request-local stages, loop lag, remaining-deadline clamp | native observability exists |
| `user_attribution.py` | callback (not a monkey-patch): copies JWT `manager` / `cost_center_id` into spend logs | native profile sync exists |

## Not installed yet (come back at genai sunset)

STS / direct ID-JAG stay off until dest is the live MCP gateway. Do not copy
these in a version catch-up without dest secrets and the MCP hostname rewrite
(`*.llm.atko.ai`). This is **not** DPE-646 (`litellm-mcp` FastMCP).

| genai module | why dest waits |
|---|---|
| `patch_okta_id_jag.py` | per-server login issuer on ID-JAG discovery |
| `patch_okta_oauth_sts.py` / `okta_oauth_sts.py` | Okta OAuth STS brokerage to MCP servers |

## Removed patches

Kept here so the same fix is not re-added. Each was verified dead against the
v1.99.1 image, not assumed.

| patch | upstream fix |
|---|---|
| MCP `str \| int` progressToken source rewrite | `mcp_server/server.py` already guards `host_token is None` and logs `str(host_token)[:8]` (landed v1.97.0) |
| `LiteLLM_TeamMembership.litellm_budget_table` optional | `litellm/models/team_membership.py` declares it `\| None = None` |
| `/key/update` budget null-clear | `key_management_endpoints.prepare_key_update_data` clears `budget_duration` + `budget_reset_at` and writes `json.dumps(None)` for `budget_limits`. The patch then **overwrote** that with a Python `None` into a `Json?` column |
| named MCP OAuth issuer scoping (RFC 8414) | `_build_oauth_authorization_server_response` sets `issuer = f"{base}/{name}"` when a server name is present, which every named route supplies |
| MCP auth status preservation | `mcp_server/server.py::_proxy_exception_to_http_exception` plus the RFC 9728 `WWW-Authenticate` challenge in `auth/user_api_key_auth_mcp.py`. The patch was lossier — it clamped codes and emitted a bare `Bearer` |
| user budget on team keys (`patch_user_budget.py`) | `general_settings.apply_user_budget_to_team_keys: true`, now set in `../config.yaml`. See below — this one was a behaviour change, not a straight swap |

### `patch_user_budget.py` → `apply_user_budget_to_team_keys`

The patch existed because upstream ignores a user's personal `max_budget` on a
team-scoped key (BerriAI/litellm 12905). v1.99.0 added a native flag covering
**three** call sites; the patch wrapped only two of them
(`_PROXY_MaxBudgetLimiter.async_pre_call_hook` and
`budget_reservation._get_budget_counters`, but not
`auth_checks._user_max_budget_check`).

The switch is deliberately not behaviour-preserving. The reservation wrapper also
stripped the `Team` and `TeamMember` counters, so a user with a personal budget
had their team's budget silently ignored. Under the flag both are enforced and
whichever cap is hit first rejects — the intended behaviour.

## Changing a patch

### JWT email migration

`LITELLM_JWT_EMAIL_FALLBACK=true` enables `patch_jwt_email_fallback.py`.
For the three user identity fields and virtual-key lookup configured as `sub`,
it prefers a non-empty string `email`, falling back to `sub` for an absent,
null, or empty email. Non-string and whitespace-only email claims are rejected.
Other configured claim paths, disabled fields, and issuer-normalized identity
overrides retain upstream behavior. The verified JWT claims are not mutated;
signature/expiry validation, role/team extraction, and forwarded tokens retain
their existing behavior. Virtual-key database/cache lookups remain keyed by
`sub` with the selected identity value, preserving existing email-valued mappings.

The old access-token `sub` must equal the new ID-token `email` exactly; this
patch does not merge accounts or normalize email case. ID tokens must still
carry the required roles/team claims and pass the configured JWT validation.
Finish the Deployment rollout and verify the `Installed JWT email-first/sub-fallback
identity and virtual-key lookups` startup log in each new pod before switching clients.
Workers inherit installed wrappers; the post-fork hook retries installation if needed.
Like other patches, an incompatible upstream target logs and skips installation;
a healthy pod alone does not establish migration readiness.

Disable the environment flag and roll out to undo the patch (switch clients
back to access tokens first). Do not change `virtual_key_claim_field` to `email`
without separately migrating existing key mappings from the `sub` namespace.

Run regression tests with the pinned image (or its equivalent ECR image):

```sh
docker run --rm -v "$PWD:/workspace:ro" -w /workspace --entrypoint python \
  ghcr.io/berriai/litellm:v1.100.0 scripts/test_litellm_jwt_email_fallback.py
```

### Rollout timing

The ConfigMap carries a name-suffix hash, so any edit here rolls the Deployment.
At 24 replicas with `maxSurge: 1` / `maxUnavailable: 0` that is a ~35-40 minute
serial restart. Budget it.
