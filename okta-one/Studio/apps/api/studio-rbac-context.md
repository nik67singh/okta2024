# Studio API — rbac context

Every route in `Studio/apps/api`, what it requires, and what it does. Grouped by router module.

## Legend

| Permission | Meaning |
| --- | --- |
| **Authenticated** | Any active, signed-in Okta user. No role or ownership required (`require_authenticated`). |
| **Owner (X) or Super Admin** | Caller must hold a live `owner` grant on the named entity, unless they're a Super Admin (Super Admin always bypasses — §5.3 step 2 of `middleware/rbac.py`). |
| **Super Admin** | Caller must hold the global `super_admin` role. Nothing else qualifies. |
| **Owner of ≥1 named skill (ANY)** | Caller must own at least one of the `skill_ids` in the request — not all of them. |
| **Owner of any skill** | Caller must own at least one Expert Agent, of any kind — the specific one doesn't matter. |
| **UDP ONLY FGA `can_read`** | A completely different system (Okta FGA), checked per-document, on top of Authenticated. |
| **UDP ONLY Okta group** | A different system again — Okta group membership from the JWT `groups` claim (`middleware/rbac.is_udp_rag_admin`), not `studio_role_assignment`. |

---

## Expert Agents / Skills — `skills/routes.py`

Router-level floor: **Authenticated** on every route (default-deny; per-route guards below tighten it).

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/api/skills` | **Database policy (`skill:read`)** | List all active skills with tools, utterances, owners. No path skill_id, so a `filter_by_owner` policy restricts the returned rows to qualifying skills instead of resolving a target. |
| GET `/api/skills/categories` | Authenticated | List skill categories. |
| POST `/api/skills/categories` | Authenticated | Create a skill category (categories have no owner concept). |
| POST `/api/skills/compare` | Authenticated | LLM semantic comparison of generated vs. existing skills. |
| POST `/api/skills/check-collisions` | Authenticated | Vector-similarity check for utterance/description collisions at save time. |
| POST `/api/skills/generate-prompt` | Authenticated | Generate a system prompt via Bedrock. |
| GET/POST `/api/skills/generate-utterances` | Authenticated | Generate sample utterances via Bedrock. |
| POST `/api/skills/generate` | Authenticated | Generate a full skill draft. |
| POST `/api/skills/extract-pdf` | Authenticated | Extract text from an uploaded PDF. |
| POST `/api/skills/parse-document` | Authenticated | Parse an uploaded doc into skill fields. |
| GET `/api/skills/{skill_id}` | **Database policy (`skill:read`, target-scoped)** | Get one skill. A `filter_by_owner` policy requires the caller's qualifying role to apply to THIS skill, not just any skill. |
| POST `/api/skills` | Authenticated | Create a skill; creator is granted `owner` in the same transaction. |
| POST `/api/skills/{skill_id}/clone` | **Database policy (`skill:edit`)** | Clone an existing skill into a new draft. |
| PUT `/api/skills/{skill_id}` | **Database policy (`skill:edit`)** | Update a skill; also where co-owners are added/removed via the `owners` field. |
| PATCH/DELETE `/api/skills/{skill_id}/utterances/{utterance_id}` | **Database policy (`skill:edit`)** | Edit or delete one utterance. |
| POST `/api/skills/{skill_id}/utterances/bulk-delete` | **Database policy (`skill:edit`)** | Delete multiple utterances. |
| DELETE `/api/skills/{skill_id}` | **Database policy (`skill:edit`)** | Soft-delete a skill. |
| GET `/api/skills/{skill_id}/tools` | Authenticated | List tools connected to a skill. |
| POST `/api/skills/{skill_id}/tools` | **Database policy (`skill:edit`)** | Connect a tool to a skill. |
| DELETE `/api/skills/{skill_id}/tools/{tool_id}` | **Database policy (`skill:edit`)** | Disconnect a tool from a skill. |
| GET `/api/skills/{skill_id}/prompt` | Authenticated | Pull current prompt content from LangSmith. |
| POST `/api/skills/generate-utterances/stream` | Authenticated | SSE-streamed utterance generation. |
| POST `/api/skills/generate-prompt/stream` | Authenticated | SSE-streamed prompt generation. |
| POST `/api/skills/{skill_id}/convert-escalation-rules/stream` | **Database policy (`skill:edit`)** | SSE-streamed legacy guardrail → escalation-rule conversion for one skill. |
| POST `/api/expert-agents/convert-escalation-rules/stream` | Authenticated | Same conversion, standalone (no skill yet — used by the create form). |

---

## Evals — `eval_routes.py` (prefix `/api/eval`)

Router-level floor: **Authenticated** on every route. Evals have no owner rows of their own — permission is derived live from the parent Expert Agent(s) named in `skill_ids`.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/datasets` | Authenticated | List LangSmith datasets. |
| POST `/datasets` | **Super Admin** | Create an empty LangSmith dataset. |
| POST `/datasets/upload` | **Database policy (`dataset:upload`)** | Upload a CSV to create a dataset + examples. |
| PUT `/datasets/{dataset_id}/examples` | **Super Admin** | Replace/append a dataset's examples from a CSV. |
| GET `/datasets/{dataset_id}/experiments` | Authenticated | List experiments linked to a dataset. |
| GET `/experiments/{session_id}/results` | Authenticated | Aggregate metrics (accuracy, feedback stats) for an experiment. |
| POST `/run-routing` | **Database policy (`eval_run:run`)** | Start a routing-accuracy eval in the background. |
| POST `/cancel/{eval_id}` | **Owner of ≥1 of the eval's parent skills (ANY) or Super Admin** | Cancel a running eval. An eval naming zero parents is Super-Admin-only. |
| GET `/summary` | Authenticated | Dashboard summary (dataset/experiment counts, latest accuracy). |
| GET `/status/{eval_id}` | **Database policy (`eval_run:read`)** | Poll job status; response includes a `permissions` block (`canCancel`, `isOwner`) so the UI knows whether to render Cancel. |
| GET `/experiments/{session_id}/detailed-results` | **Database policy (`eval_run:read`)** | Per-run detail (question, routed skill, correctness, citations). |

---

## RBAC administration — `rbac_routes.py` (prefix `/api/rbac`)

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/access` | Authenticated | Capability check for the caller: `isSuperAdmin`, `effectiveRole` (`super_admin`/`owner`/`skill_sme`/`any_user` — `any_user` means signed in with no Studio role, which the UI renders as "access required"), and their real ownership inventory. Not admin-gated — this is how the UI decides what to render. |
| GET `/owned-skills` | Authenticated | Names of the Expert Agents the caller owns (Super Admins get `isSuperAdmin: true` and an empty list). |
| POST `/role-assumption` | **Real caller is a Super Admin** (404 if role assumption is disabled) | Start assuming `owner`, `skill_sme` or `any_user` (anything else, including `super_admin`, is rejected). Checked against the real actor, not the assumed role. An assumed `owner` can act only on entities the real user owns; `skill_sme` and `any_user` are strict simulations that ignore the real user's grants and own nothing. While assuming, `isSuperAdmin` is false. |
| DELETE `/role-assumption` | **Real caller is a Super Admin** (404 if role assumption is disabled) | Stop assuming a role. |
| GET `/super-admins` | **Super Admin** | List every live Super Admin. |
| POST `/super-admins` | **Super Admin** | Promote someone to Super Admin by email (provisions their identity if they've never signed in). |
| DELETE `/super-admins/{user_id}` | **Super Admin** | Demote a Super Admin (soft revoke). Refuses self-revoke and revoking the last one. |
| PUT `/policies/{resource}/{action}` | **Super Admin** | Create or overwrite the `studio_rbac_policy` floor for a resource/action. |
| GET `/users?q=` | **Super Admin** | Typeahead search over known users, for the promote picker. |
| GET `/entities/{entity_type}/{entity_id}/owners` | **Owner (entity) or Super Admin** | List everyone who owns an entity. |
| POST `/entities/{entity_type}/{entity_id}/owners` | **Owner (entity) or Super Admin** | Add a co-owner by email. |
| DELETE `/entities/{entity_type}/{entity_id}/owners/{user_id}` | **Owner (entity) or Super Admin** | Remove a co-owner (soft revoke). Self-removal allowed; last active owner is refused. |

`entity_type` must be a type this app has wired up (currently only `skill` — see the note at the bottom). Anything else 400s before any of the above runs.

---

## Tools — `tools.py`

Tools carry no ownership concept — Super Admin is the entire permission matrix for writes.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/api/tools` | Authenticated | List all tools. |
| POST `/api/tools/discover` | Authenticated | Probe an MCP server's `tools/list` endpoint (SSRF-guarded). |
| POST `/api/tools` | **Super Admin** | Register a new MCP tool; stores secrets in AWS Secrets Manager. |
| PUT `/api/tools/{tool_id}` | **Super Admin** | Update a tool. |
| DELETE `/api/tools/{tool_id}` | **Super Admin** | Soft-delete a tool. |
| GET `/api/tools/healthcheck` | Authenticated | Proxy a health-check to an allow-listed MCP host. |

---

## Document collections — `document_collections.py`

Router-level floor: **Authenticated**. Collections carry no ownership concept — Super Admin gates every write.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/api/collections` | Authenticated | List collections with their data sources (merges Kendra-derived + user-managed). |
| GET `/api/collections/{collection_id}` | Authenticated | Get one collection. |
| POST `/api/collections` | **Super Admin** | Create a collection. |
| PATCH `/api/collections/{collection_id}` | **Super Admin** | Update a collection. |
| DELETE `/api/collections/{collection_id}` | **Super Admin** | Delete a collection and its details. |
| GET `/api/datatypemappings` | Authenticated | Reference list of datasource-type field mappings. |

---

## LangGraph config/proxy — `langgraph_config.py`

Router-level floor: **Authenticated** on every route — identity only, no ownership concept exists for a deployment.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/api/config/deployments` | Authenticated | List configured LangGraph deployments. |
| GET/POST/PUT/PATCH/DELETE `/api/langgraph/{path}` | Authenticated | Proxy to the upstream LangGraph deployment named by the `x-deployment-id` header (attaches the platform's own credentials). Only the thread, run and assistant operations the UI uses are forwarded (`langgraph_proxy.ALLOWED_OPERATIONS`); crons, store and everything else return 403. |

---

## UDP data platform — `rag/routes.py` (prefix `/api/rag`)

Router-level floor: **Authenticated** (`_require_rag_db_available` + `require_authenticated(strict=True)`). `udp_data_source` / `udp_data_collection` aren't yet registered with the generic `require_owner`/`require_entity_owner` machinery, so ownership here is checked by hand (`_check_ownership_and_get_row`, inline `is_owner` calls) — same 404-before-403 order, just not the shared helper.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/connectors` | Authenticated | List connector configs. |
| GET `/data-sources` | Authenticated | List data sources (`?mine=true` filters to the caller's). |
| GET `/data-sources/{ds_id}` | Authenticated | Get one data source. |
| POST `/data-sources` | Authenticated | Create a data source (draft); creator becomes an owner. |
| PATCH `/data-sources/{ds_id}` | **Owner (row) or Super Admin** | Edit a draft data source. Only drafts are editable. |
| DELETE `/data-sources/{ds_id}` | **Owner (row) or Super Admin** | Archive a data source. |
| POST `/data-sources/{ds_id}/transition` | **Super Admin** for `approved`/`rejected`; **Owner or Super Admin** for any other transition | Move a data source through its status workflow. |
| GET `/collections` | Authenticated | List UDP data collections. |
| GET `/collections/{collection_id}` | Authenticated | Get one collection. |
| POST `/collections` | Authenticated | Create a collection (draft); creator becomes an owner. |
| PATCH `/collections/{collection_id}` | **Owner (row) or Super Admin** | Edit a draft in place, or fork a new version if past draft. |
| POST `/collections/{collection_id}/transition` | **Super Admin** for `approved`/`rejected`; **Owner or Super Admin** for any other transition | Move a collection through its status workflow. |
| GET `/consumer-bindings` | Authenticated | List agent/skill → collection bindings. |
| PUT `/consumer-bindings` | **Super Admin** | Upsert a binding. |
| DELETE `/consumer-bindings/{consumer_kind}/{consumer_external_id}` | **Super Admin** | Remove a binding. |
| GET `/data-sources/{ds_id}/documents` | Authenticated | List ingested documents + pipeline state for a data source. |
| GET `/documents/{source_item_id}/chunks` | Authenticated + **FGA `can_read`** on the document | Fetch OpenSearch chunks for a document. |
| GET `/documents/{source_item_id}/permissions` | Authenticated + **FGA `can_read`** on the document | Show current FGA grants for a document. |

---

## User identity — `user_routes.py`

| Method & path | Permission | What it does |
| --- | --- | --- |
| POST `/api/users/sync` | Any valid Okta token (self only — identity comes from the token, never a param) | Create/refresh the caller's own `studio_user` row. Called once per sign-in. |
| GET `/api/users/search` | Authenticated | People-directory lookup against Okta's Users API (not `studio_user`). |

---

## Test-RAG proxy — `rag_admin.py`

**Admin-only, one rule for the whole feature:** `UDP_RAG_ADMIN_GROUP` Okta group membership (`rag_proxy.require_rag_admin`). Super Admin role is not required for Test RAG. The gate is declared once on the router, so a newly added route inherits it. There is no per-route tier and no flag that relaxes it — a flag that did (`UDP_RAG_REQUIRE_GROUP`, defaulted `false` everywhere) is what BTGAI-2787 reported. `UDP_RAG_TEST_GROUP` grants nothing here; it gates the separate UDP data platform above. Confusingly shares the `/api/rag/...` URL prefix with that platform, but they are unrelated systems.

| Method & path | Permission | What it does |
| --- | --- | --- |
| GET `/api/rag/access` | None (public probe) | Tells the frontend whether RAG is configured and whether the caller is a RAG admin. Booleans only. |
| POST `/api/rag/search` | `UDP_RAG_ADMIN_GROUP` | Hybrid BM25+kNN search, FGA-filtered per caller. |
| POST `/api/rag/ask` | `UDP_RAG_ADMIN_GROUP` | Full retrieve-synthesize-cite RAG answer. |
| POST `/api/rag/ask-stream` | `UDP_RAG_ADMIN_GROUP` | Same, streamed token-by-token (SSE). |
| GET/POST/DELETE `/api/rag/prompts` | `UDP_RAG_ADMIN_GROUP` | List/save/delete the caller's saved Prompt Playground prompts. |
| POST `/api/rag/sources` | `UDP_RAG_ADMIN_GROUP` | Exact chunks + FGA decisions behind a past query (audit/time-travel). |
| POST `/api/rag/fga-check` | `UDP_RAG_ADMIN_GROUP` | Check a subject's FGA relation on an object. |
| POST `/api/rag/fga-tuples` | `UDP_RAG_ADMIN_GROUP` | Browse raw FGA relationship tuples. |
| GET `/api/rag/audit` | `UDP_RAG_ADMIN_GROUP` | Recent RAG queries across all users. |
| GET `/api/rag/stats` | `UDP_RAG_ADMIN_GROUP` | Ingestion overview (per-source, per-index chunk counts). |

---

## Studio page-read policies (BTGAI-3773)

`studio_rbac_policy` also holds one row per Studio page that decides only whether that page
renders for a caller — `GET /api/rbac/access` reports each as `policies["<key>"].allowed`, and the
web app's `RequireStudioRole` gate shows an access-required state when it is `false`. No API route
calls `require_policy()` with the page-only resources, so changing them never changes what
the API allows.

| Page | Policy | Seeded `min_role` |
| --- | --- | --- |
| Dashboard | `dashboard:read` | `skill_sme` |
| Coworker Skills | `skill:read` | `any_user` |
| Tools | `tools:read` | `skill_sme` |
| Data / UDP Data | `data:read` | `skill_sme` |
| Digital Coworkers | `coworkers:read` | `any_user` |
| Chat with coworker skills | `chat:use` | `skill_sme` |
| Datasets & experiments | `eval_run:read` | `any_user` |
| Observability | `feedback:read` | `owner` |

To open a page to users without a Studio role, set its row's `min_role` to `any_user` with
`PUT /api/rbac/policies/{resource}/{action}` (Super Admin); it takes effect on the caller's next
`/access` request. `dashboard`, `tools` and `data` were added to `studio_rbac_resource` by migration
`202610190000`, and `coworkers` by `202610210002`.

---

## Notes worth knowing

- **Only `skill` is a fully wired entity type** for the generic `require_owner`/`require_entity_owner` machinery, even though the DB enum (`studio_entity_type`) also has `tool`, `document_collection`, `udp_data_collection`, `udp_data_source`. Those last two are ownership-checked by hand in `rag/routes.py` instead (see that section above); `tool` and `document_collection` currently have no ownership concept at all — Super Admin gates every write on them.
- **Super Admin always bypasses ownership**, everywhere "Owner or Super Admin" appears above — it's never an either/or the caller has to satisfy on their own merits.
- **Reads are open.** In UAT, nearly every GET only requires being signed in — ownership gates writes, not visibility.

---

## Troubleshooting

### Splunk logs query:


```
index=tdi-ai-okta-one-uat
    cluster_name=platform-pipeline-eks-cluster-uat
    k8s_namespace_name=okta-one-studio
    k8s_pod_name=okta-one-studio-api*
    k8s_container_name=okta-one-studio-api
    <insert endpoint/logger-message here>
```

Every allow/deny decision from `middleware/rbac.py` is logged as a single structured line —
`{"message": "rbac_decision", "decision": "allow"|"deny", "reason": "...", "route": "...", "user": "...", "entity": "..."}`.
Filtering logs on `message = "rbac_decision"` and `decision = "deny"` is the fastest way to see
why a specific call was refused.

| Symptom | Likely cause | Fix / next step |
| --- | --- | --- |
| 401 `NOT_AUTHENTICATED` for a token that looks valid | `OKTA_ISSUER`/`OKTA_AUDIENCE` unset or mismatched for this env — `auth.py` fails closed, no unverified fallback | Look for `"OKTA_ISSUER / OKTA_AUDIENCE not configured"` in logs; diff the token's `iss`/`aud` against this env's `config.py` values |
| 401 `USER_DEACTIVATED` | `studio_user.status != 'active'` for that email | `UPDATE studio_user SET status = 'active' WHERE email = ...`. Note: the 60s identity cache can delay a reactivation being visible |
| 401 `NO_EMAIL_CLAIM` | Token verifies fine but carries no usable `email` claim | Okta authorization-server policy issue (missing `email` scope/claim) — not fixable in code |
| 403 `not_owner`, but the person insists they're the owner | Their grant was **revoked**, not missing | Check `studio_role_assignment` for that user + entity; look at the most recent row's `revoked_at`/`revoked_by` |
| 403 `no_parent_skill` on an eval action | `eval_jobs.skill_ids` is `[]` for that eval — a data problem, not a permission one | Super-Admin-only by design; there's no owner grant to fix since the eval names no parent |
| 500 `NotImplementedError: no existence check registered for entity_type=...` | Some route calls `require_owner`/`entity_exists` for a type not in `_ENTITY_EXISTS` (today, only `skill` is registered) | Add the type to `_ENTITY_EXISTS` / `_LIVE_ENTITY_IDS` — `entity_exists` raises on purpose rather than guessing |
| 400 `UNSUPPORTED_ENTITY_TYPE` on `/api/rbac/entities/...` | `entity_type` isn't in `owner_managed_entity_types()` (only `skill` today) | Expected for `tool`, `document_collection`, `udp_data_source`, `udp_data_collection` — not wired into the generic co-ownership routes yet |
| Nobody can reach any admin route in a fresh environment | No `STUDIO_BOOTSTRAP_ADMINS` floor — `studio_role_assignment` starts empty | Run the bootstrap `INSERT` in `rbac_routes.py`'s module docstring. Requires the target person to have signed in at least once first (their `studio_user` row must exist) |
| Every Super Admin got revoked (total lockout) | Shouldn't happen via the API — `revoke_super_admin` refuses to remove the last one — so this means direct SQL bypassed it | Same bootstrap `INSERT` as above is the designed recovery path |
| "I just granted/revoked a role and it didn't take effect" | Roles are **never cached** — `is_owner`/`has_global_role` hit the DB fresh every request, so this should be instant. Suspect something else (wrong env/DB, load balancer to a stale replica) | Only `status` (active/deactivated) rides the 60s identity cache — a role grant itself should never lag |
| An entity has no owner at all ("ownerless") | Normal for anything created before the RBAC migration (`202607310003`) shipped — its tables started empty and nothing was backfilled | Grant one via `POST /api/rbac/entities/{type}/{id}/owners` as a Super Admin |

