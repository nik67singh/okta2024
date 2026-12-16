# OktaOne - Changelog

All notable changes merged into the `develop` branch (our main working branch) are documented in this file. Each version aggregates one ISO week (Mon-Sun) of merged PRs.

---

## v0.0.4 — 05/18/2026 to 05/24/2026

**PR #168 — fix: added question answer in frontend feedback**

- Frontend feedback payload now includes the original question and answer.

**PR #161 — fix(BTGAI-1423): render markdown tables in chat responses**

- Render markdown tables correctly in `Response`, with table-rendering tests.

**PR #155 — feat(BTGAI-1424): add comprehensive `MarkdownRenderer` component**

- New `MarkdownRenderer` component with full formatting and test coverage.
- Consistent paragraph spacing in chat messages.
- `displayName` added to memoized `MarkdownRenderer` for eslint.
- Stale `Response` jest snapshots updated for CI.

**PR #163 — feat: character-count UI for the prompt input**

- Character count shown only when input exceeds 800 characters.
- Submit button vertical alignment and positioning fixed.
- Input expansion issue resolved.

---

## v0.0.3 — 05/11/2026 to 05/17/2026

**PR #149 — chore: thread summary styling update**

- Thread summary text color and overflowing-text ellipsis updated.
- Navigation sub-components and styles extracted.
- Tooltip and popover tooltip components added in the navigation area.

**PR #151 — Develop preview → develop merge** (bundled below)

This bundle merged the following sub-PRs from `develop-preview`:

- **PR #139** — feat: tool-call grounding in agent postprocess; eval scenario for hallucination failsafe.
- **PR #143** — fix: "no dead ends" warm-handoff in fallback responses, with an LLM-as-judge eval (Nova Micro) verifying fallbacks end with an actionable next step.
- **PR #145 (BTGAI-1473)** — `develop-preview` agent build/deploy workflow targeting a separate LangSmith deployment; local-dev helper scripts promoted into `backend/agent/scripts/local/` (seed generation/apply, MCP tool URL override, local-DB agent runner, `ref_id` refresh) with `LOCAL_DB_HOST` / `LOCAL_DB_PORT` env vars.
- **PR #147 (BTGAI-1289)** — fix: followup partial-attempt case bug; embedded steps removed from the followup prompt.
- **PR #148 (BTGAI-1473)** — chore: remove seed data SQL added by mistake.
- **PR #146 (BTGAI-1278)** — chore: remove excess variables from agent state, including `admitted_skills`.
- **PR #150 (BTGAI-1486)** — feat: pinned-skill routing for local testing of draft/non-active skills via `_pinned_skill_ids` initial state, `--pinned-skill-ids` CLI arg, and `TEST_PINNED_SKILL_IDS` env var; fix: `_CLEAR` sentinel state-corruption bug under `langgraph dev` hot-reload, plus restored missing per-turn state resets for `skill_guardrail_config`, `pii_policy`, and `escalation_rule`.

**PR #141 — ci(BTGAI-1473): add develop-preview agent build and deploy workflow**

- New `.github/workflows/agent-preview.yml` triggered on push/PR to `develop-preview`.
- ECR image tagged `preview-sha-<sha>` in the same `okta-one-dev-agent` repo.
- LangSmith deploy targets `LANGSMITH_PREVIEW_DEPLOYMENT_ID`.

**PR #137 — feat(BTGAI-1394): perform IDGW token exchange in agent before calling MCP servers**

- Agent now calls `POST {IDGW_BASE_URL}/api/v1/auth/resolve-token` to resolve an app-specific token, then sends it as `X-App-Token` header to MCPs (replacing the previous `X-Ref-Id` header).
- New config: `IDGW_BASE_URL`, `IDGW_TIMEOUT`.
- Backwards-compatible: skips IDGW exchange with a warning when `ref_id` or `tool_server_name` is missing.
- Observability: `langsmith_project` no longer defaults to `"default"` when the env var is unset — now omitted from static log fields.
- Includes 10 new unit tests for the IDGW exchange.

---

## v0.0.2 — 05/04/2026 to 05/10/2026

**PR #132 — fix: skill versioning**

- Skill versioning support added to `create_skills_schema.sql`.

**PR #131 — feat(BTGAI-1056): expose `get_logger` wrapper and remove direct structlog imports**

- New `get_logger()` wrapper in the `observability` package.
- All `import structlog` / `structlog.get_logger()` usages across `api/` and `backend/agent/` replaced with `from observability import get_logger`.
- `structlog.contextvars` calls replaced with `clear_context()` / `bind_context()` from observability.
- `structlog` removed from `api/pyproject.toml` and `backend/agent/requirements.txt` (now a transitive dep of `observability`).

**PR #129 — fix(BTGAI-1292): propagate reasoner sub-queries into skill retrieval**

- Per-branch reasoner fields now passed through `AgentState` so the `Send` payload reaches the skill subgraph.
- `retrieval_executor` Kendra searches use `_reasoner_skill_query` on reasoner-driven parallel skill calls.
- Repeated skill labels in reasoner thinking steps deduplicated.

**PR #130 — fix: `ref_id` refresh issue after connector config update**

- `ref_id` now refreshes correctly after a connector configuration change.

**PR #128 — fix: migrate prompts to `.txt` files**

- Prompts moved from inline strings to `.txt` files.

**PR #127 — fix: deploy workflow**

- `build.sh` cleanup trap updated.
- Added deployment status logging.
- Migrated LangSmith config from env to secrets.

**PR #123 — feat(BTGAI-1279): add `product` field to structured logging**

- `product` is now a first-class parameter in `configure_logging()`, alongside `service_name` and `environment`. Falls back to the `PRODUCT` env var.
- Both API and backend agent pass `product="okta-one"` at init.

**PR #126 — fix: personalization**

- Updated personalization prompts.

**PR #125 — chore: feedback popover style update**

- Feedback popover styling refresh.

**PR #124 — fix: feedback options update and personalization bug fixes**

- Feedback popover options updated.
- Personalization-related bug fixes.

**PR #120 — fix: non-blocking thread title generation**

- Thread title summaries no longer block the thread.

**PR #122 — feat(BTGAI-1279): hardcoded `product` field on logs**

- Adds a hardcoded `product` field to all logs, intentionally not env-dependent. Used downstream to decide which logs sync to Splunk (and Grafana in the future).

**PR #121 — fix: prompt overloading and hallucinations**

- Updated prompts and fixed hallucination/latency issues.

---

## v0.0.1 — 04/27/2026 to 05/03/2026 (Alpha release)

**PRs #114 and #119**

- Alpha popover with information about the alpha program.
- Alpha icon in the UI.

---

## v0.0.0.3 — 04/20/2026 to 04/26/2026

**PR #61 — Develop → UAT merge** (bundle)

This bundle merged a large set of agent, auth, and CI/CD work, including:

- **BTGAI-1188** (PR #60), **BTGAI-1256** (PR #57), **BTGAI-1192** (PR #54), **BTGAI-1160** (PR #53), **BTGAI-1254** (PR #46), **BTGAI-1253** (PRs #44, #45), **BTGAI-1165** (PR #42), **BTGAI-1208** (PR #36), **BTGAI-1109** (PR #35) — HITL and DB migration changes.
- CI/CD work (PR #43) and CI cleanup (PR #55).
- `.gitignore` files added per module (PR #56).
- Agent auth: user context tokens and `ref_id` acceptance, MCP auth options, `user_id` tagged to `thread_id`, thread fixes.
- Agent observability dependencies pinned in `langgraph.json`.
- PR review fixes for agent observability and shell safety.

**PR #39 — feat(BTGAI-1161): hrishi feature work**

- Bundles PR #38 from the `develop` branch.

**PR #33 — chore: updated landing page with initial prompt form**

- Landing page refresh including the initial prompt form, plus thread-id splitting work.

**PR #28 — Access token / refresh token support and re-login auth fix**

- Access/refresh token support in middleware.
- Fixed the re-login auth flow after logout.

**PR #31 — chore: mock thread and recents**

- Mock data for thread view and recents.

**PR #29 — fix: truncate name and email**

- Profile name/email now truncate cleanly when overflowing.

**PR #27 — fix: updated page with current**

- Page state now reflects current selection correctly.

**PR #25 — feat: layouts for login and dashboard pages**

- New layouts created for the login and dashboard pages.

**PR #23 — STS auth flow changes**

- STS auth flow updates in middleware.

**PR #15 — feat(BTGAI-1130): tag root LangSmith run with executed skill names**

- Root LangSmith runs now tagged with the names of executed skills for easier tracing.

**PR #24 — chore: dev script for frontend and backend**

- Single script to run frontend and backend dev servers.

**PR #16 — auth middleware changes**

- Initial auth middleware implementation.

---

## v0.0.0.2 — 04/13/2026 to 04/19/2026

**PR #22 — fix: generalized error component into notification component**

- Error component refactored into a reusable notification component.

**PR #21 — chore: token for conversation max width**

- Design token added for conversation max width.

**PR #20 — feat: orbital loader**

- New orbital loader component.

**PR #19 — chore: update develop with latest main** (frontend bundle)

This sync from `main` brought in the early frontend foundation, including:

- Initial Next.js component setup and snapshot testing config (jest).
- User prompt form (initial build, animated border, disabled story, extended props from input base).
- Initial conversation build with thinking-snapshot test, sub-component padding, message IDs.
- Mock API routes for development.
- Navigation refresh and new footer.
- Styling migrated to `sx`; replaced custom border color with design-system variable.
- Misc fixes: removed autofocus default from input, dropdown-icon style, spelling, jest transform config.

**PR #10 — chore(BTGAI-1126): upgrade psycopg from 2.x to 3.x**

- `psycopg` dependency upgraded from 2.x to 3.x.

---

## v0.0.0.1 — 04/06/2026 to 04/12/2026

**PR #6 — feat: add the Okta One Agent to the repository** (initial agent import)

- Ported the agent graph logic from the AI Platform repo into `backend/agent/`.
- Refined project structure to keep the essentials.
- Logging config and observability integration scaffolding.
- Agent optimizations: lighter embeddings model loading (no `transformers`/`torch`), log-level control, debug logs.
- `BTGAI-1111`: detailed logging required for MVP.
- Smoke test folder, pre-commit hook, and `env.sample`.
- Naming changes from "Okta1" to "Okta One".
- `category_name` added to `v_skill_config`.
- Fixes: `DiagnosticBufferHandler.flush()` → `emit_buffer()` to prevent shutdown dumping debug records as `ERROR`; LangSmith chain deserialization for partner LLMs.
