# Studio Production Readiness Validation (BTGAI-3194)

Validation scenarios for the production Studio go-live, scoped to the ticket's
four areas: access mode, infrastructure constraints, evaluation availability,
feedback data visibility. Checklist is grouped by user-facing flow, each item
precise enough to execute as a single test step. Background/mechanism for
each item lives in [`studio-rbac-context.md`](./studio-rbac-context.md).

Roles referenced below: **Super Admin** (global, `studio_role_assignment` with
no entity), **Owner** (per-skill), **Skill SME** (per-skill, Feedback-scoped),
**Any User** (merely authenticated, no grant).

---

## Flow 1 — Admin bootstrap & role management

- [ ] `studio_role_assignment` has at least one `super_admin` row in prod (not empty — there is no seed migration, only manual bootstrap SQL).
- [ ] As Super Admin, grant/revoke an Owner on a skill via `POST`/`DELETE /api/rbac/entities/skill/{id}/owners[/{user_id}]` — succeeds.
- [ ] As Super Admin, attempt to revoke your own Super Admin grant — rejected (`CannotRevokeSelf`).
- [ ] As the only remaining Super Admin, attempt self + grant another Super Admin, then revoke the original — second revoke of the last Super Admin is rejected (`LastSuperAdmin`), only when it truly is the last one.
- [ ] As Owner, grant/revoke `skill_sme` on your own skill — succeeds; last `skill_sme` revoke on a skill is **not** blocked (no floor, unlike Owner).
- [ ] As non-Owner/non-Super-Admin, attempt any `/api/rbac/*` write — 403.
- [ ] `GET /api/rbac/access` as a plain Owner — `ownership` map lists only entities actually owned; as Super Admin — reflects unrestricted access without enumerating every skill.
- [ ] `POST /api/rbac/assume-role` in **prod** — fails (environment not in `{dev, uat}`), regardless of `studio_assume_role_enabled` flag state.
- [ ] Confirm `studio_assume_role_enabled` flag is OFF in prod (belt-and-suspenders check alongside the env gate above).
- [ ] Startup log/readiness check confirms `verify_rbac_enums_match_db` passed (no enum-drift crash) on the current prod deploy.

## Flow 2 — Access mode (skill ownership scoping)

- [ ] Query `studio_rbac_policy` directly in prod; confirm all 8 policy rows exist: `skill:create`, `skill:edit`, `skill:read`, `chat:use`, `eval_run:run`, `eval_run:read`, `dataset:upload`, `feedback:read`. A missing row 403s everyone, including Super Admin.
- [ ] Confirm prod's policy values are the intended restrictive matrix, not UAT's permissive defaults (compare against `test_rbac_evals.py`'s documented UAT vs prod table — don't assume, read the live rows).
- [ ] As Owner of Skill A (not Skill B), `GET /api/skills` — list is filtered to only Skill A when the relevant policy has `filter_by_owner=True`; unfiltered (shows all) when `False`.
- [ ] As Owner of Skill A, attempt `PUT /api/skills/{B}` (edit Skill B) — 403.
- [ ] As Skill SME (not Owner) on Skill A, attempt to edit Skill A — 403 (SME is Feedback-scoped only, not an edit grant).
- [ ] `GET /api/rbac/owned-skills` as a plain Owner — returns owned skill **names** (not ids); as Super Admin — returns `{"isSuperAdmin": true, "skills": []}`.
- [ ] As any authenticated user with no skill grants, `GET /api/skills` — succeeds (read is open by default) but write routes 403.
- [ ] Tools and Document Collections: confirm reads remain open to any authenticated user and writes remain Super-Admin-only in prod (explicitly out of scope for the owner/SME policy mechanism).

## Flow 3 — Create & edit agent (skill) flow

- [ ] As any authenticated user with zero skill grants, `POST /api/skills` — succeeds (`skill:create` is seeded `any_user`/unscoped — creation is **not** gated higher than edit; if anything it's gated lower).
- [ ] After creating a skill, confirm the creator is auto-granted Owner on it in the same transaction (`grant_owner` at creation) — the creator can immediately `PUT`/`DELETE` their own new skill.
- [ ] Confirm a skill never persists without an owner: if creation fails after the insert but before `grant_owner`'s transaction commits, no orphaned ownerless skill row survives.
- [ ] Co-owners named in the create request are present alongside the creator (creator cannot be stripped out by the request body).
- [ ] As Owner of Skill A, `PUT /api/skills/{A}` — succeeds; as Owner of Skill A, `PUT /api/skills/{B}` — 403 (per-entity check, not collection-level — owning one skill never implies owning another).
- [ ] As Skill SME (not Owner) on Skill A, `PUT /api/skills/{A}` — 403 (confirms SME is feedback-scoped only, holds for edit too, not just the Flow 2 read case).
- [ ] As Super Admin, `PUT`/`DELETE` any skill regardless of ownership — succeeds unconditionally (bypass happens before any per-entity check runs).
- [ ] **Status promotion gap** — as a plain Owner, `PUT /api/skills/{A}` with `status: "active"` on a currently-`draft` skill — succeeds with no additional approval step. There is no Super-Admin-only promotion gate on draft→active; it rides on the same `owner`-level `skill:edit` policy as a cosmetic field change. Confirm this is accepted as intended behavior for go-live, or flag as a follow-up if a four-eyes/approval step is actually expected before a skill goes live in prod.
- [ ] Clone: `POST /api/skills/{id}/clone` as Owner of the source skill — succeeds; as a non-owner of the source (even with general `skill:create` rights) — 403 (clone is gated by `skill:edit` on the SOURCE, not `skill:create` or `skill:read`).
- [ ] Clone's resulting owner set = {cloner} ∪ {source's current owners} — confirm via a clone performed by a co-owner (not the original creator) that the original creator still appears as a clone owner too.
- [ ] Clone always lands in `draft` status regardless of the source's status (no accidental double-activation via clone).
- [ ] Delete: confirm there is no separate `skill:delete` policy — delete is folded into `skill:edit`, so the same Owner/Super-Admin matrix above applies; a plain Owner can soft-delete their own skill, a non-owner cannot delete it.
- [ ] Concurrent edit contention: two simultaneous `PUT`/utterance-PATCH requests against the same skill — second request receives 409 (Postgres `55P03`/`lock_not_available` via `NOWAIT`), not a hang or silent overwrite.

## Flow 4 — Infrastructure constraints

- [ ] `CORS_ORIGINS` in prod is explicitly set to the real prod frontend origin(s) — not relying on the `localhost:3000` default.
- [ ] `DATABASE_URI` (IAM-injected RDS URI) is the active config path in prod; no stray `DB_HOST`/`DB_SECRET_NAME` legacy vars set.
- [ ] `LANGGRAPH_DEPLOYMENTS` parses cleanly at startup in prod (no `langgraph_deployments_parse_failed` log line); deployment picker in the UI is non-empty.
- [ ] For each prod `LANGGRAPH_DEPLOYMENTS` entry with `requiresApiKeys: true`, confirm the generic proxy attaches the platform credential correctly (not the caller's own) and that anonymous access to `/api/config/deployments` is rejected.
- [ ] Misconfigure `OKTA_ISSUER`/`OKTA_AUDIENCE` in a non-prod tier to confirm fail-closed behavior (every route 401s, no unverified-token fallback) — then confirm prod's actual values are correct.
- [ ] Confirm `FGA_ENABLED` state in prod and verify nothing load-bearing in the Skill/Eval/Feedback flows regresses either way (OpenFGA is legacy there; only UDP RAG document access and the old Slack-bot check depend on it).
- [ ] Confirm `UDP_RAG_ADMIN_GROUP`/`UDP_RAG_TEST_GROUP` are set correctly in prod, and that no `UDP_RAG_REQUIRE_GROUP`-style escape hatch has been reintroduced (gate should be unconditional: Super Admin AND group membership).

## Flow 5 — Evaluation availability

- [ ] As a plain Owner (UAT-style policy), start an eval run on an owned skill via `POST /run-routing` — succeeds; in prod's restrictive policy (if `min_role=super_admin`), the same call as Owner — 403.
- [ ] As a user who has not connected an Okta One session (no `okta1_session` cookie), attempt `POST /run-routing` — fails fast with HTTP 428, distinct from any RBAC 403.
- [ ] As Owner of Skill A, attempt `POST /experiments/{id}/rerun` on an eval whose `skill_ids` only names Skill B — 403, even if the caller satisfies the general `eval_run:run` policy (dual-gate: policy floor + derived ownership on the eval's own parents).
- [ ] Rerun an eval whose `skill_ids` is empty — Super-Admin-only, logged distinctly as `no_parent_skill` (diagnosable as a data issue, not a permission bug).
- [ ] Confirm prod's `LANGGRAPH_EVAL_URL` is set, non-localhost, and resolves to the real BFF — a localhost value would silently skip BFF auth and per-user ownership enforcement.
- [ ] Confirm `LANGGRAPH_EVAL_URL` (or its `NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL` fallback) is non-empty in prod — an unset value degrades to a runtime 500 on every eval/chat call rather than failing at deploy time; add this as an explicit deploy-time check, not just a runtime discovery.
- [ ] Confirm the BFF's bearer-token path rejects any Studio-issued token (`cid` claim pinned to the BFF's own client) in prod, exactly as in other tiers — only the `okta1_session` cookie channel should authenticate eval calls.
- [ ] As Super Admin, upload a dataset in prod under the restrictive policy (if `dataset:upload` requires `super_admin`) — succeeds; as a plain Owner — 403 (contrast with UAT's `any_user` default).

## Flow 6 — Feedback data visibility

- [ ] As Super Admin, `GET` the Feedback tab — sees all skills' rows, including `user_email` on each row.
- [ ] As Owner/SME of Skill A only, `GET` the Feedback tab under prod's `skill_sme`/`filter_by_owner=True` policy — sees only Skill A's rows; `user_email` is stripped from every row.
- [ ] As the same Owner/SME, directly call `POST /api/eval/feedback/parse` with a `skills` list including Skill B (not owned) — backend re-filters server-side and still excludes Skill B's rows (confirms enforcement isn't frontend-only).
- [ ] Confirm in prod this policy is **not** left at UAT's permissive `filter_by_owner=False` default (would unscope feedback to all users).
- [ ] Open a thread in the Test tab that has `studio_feedback` entries (Report-a-problem/thumbs) — entries render correctly scoped to `chat:use` access on that thread, independent of the Feedback tab's skill-level scoping.
- [ ] Confirm no aggregate/cross-thread view surfaces `studio_feedback` without equivalent owner/SME scoping (today it only rides on per-thread `chat:use` access, which is coarser).
