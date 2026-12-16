---
name: onboard-locust-agent
description: This skill should be used when the user asks to "onboard a new agent to locust", "add load testing for [bot]", "set up locust for a new bot", "create a new locust sample", or wants a new _locust_<name>/ directory scaffolded following the existing external_cs / okta_one conventions. Ends with scripts/onboard_agent.sh generating a starting-point sample, then helps fill in the real details conversationally.
---

## How to trigger this skill

Say any of:
- `"onboard a new agent to locust"`
- `"add load testing for [bot-name]"`
- `"set up locust for a new bot"`
- `"create a new locust sample"`

Or manually invoke with: `/onboard-locust-agent`

## What this does

Scaffolds a new `_locust_<name>/` sample directory (`load_profile.yml`,
`query_methods.py`, `testdata/load_queries.json`) by reusing the stage/worker/
infra conventions already shared by `_locust_external_cs` and
`_locust_okta_one`, and templating only the parts that genuinely vary by bot:
host, endpoints, auth block, and scale knobs.

## Steps — ask before scaffolding

1. **Get the agent name.** Lowercase, letters/digits/underscores only (it
   becomes `_locust_<name>/` and the YAML `slug` is derived from it).

2. **Ask whether it needs auth**, since this is the one decision that changes
   the shape of every generated file:
   - **No auth** (`none`) — a public endpoint, single request/response. Model:
     `_locust_external_cs` — one POST, no session state.
   - **Cookie auth** (`cookie`) — an internal agent behind an Okta session
     cookie. Model: `_locust_okta_one` — create-thread-then-SSE-stream, with
     the cookie itself handled entirely by the framework
     (`tdi_ai_testing.locust.locust_user.AuthenticatedUser`), never by the
     generated `query_methods.py`.
   If the user isn't sure, ask whether the agent is public (no login) or
   internal (behind Okta auth) — that maps directly to the two options.

3. **Run the scaffold:**
   ```bash
   scripts/onboard_agent.sh <name> <none|cookie>
   ```

4. **Walk through the TODOs the script prints**, don't just leave them:
   - Ask for the real dev host and endpoint paths; fill them into
     `_locust_<name>/load_profile.yml` directly.
   - For cookie auth, ask for the real `secret_name`/`cookie_name`/
     `auth_base_url`/`login_url`, and flag clearly that the corresponding
     secret must still be created in AWS Secrets Manager — this skill can
     edit the YAML but cannot create the secret.
   - Ask for a handful of real example queries to replace the placeholder
     `testdata/load_queries.json` entries.
   - Note that `query_methods.py` is a *starting point* modeled on the
     matching existing bot — it will very likely need adjusting to the new
     agent's actual request/response shape before it's meaningful, not just
     before it validates.

5. **Do not silently invent** a host, secret name, or endpoint path — those
   are exactly the fields the script marks `TODO` because they're specific to
   the real agent and unknown to the framework. Ask rather than guess, per
   this project's own instruction to prefer one clarifying question over
   writing confident-looking wrong config.

6. Once the real values are filled in, hand off to the `switch-locust-agent`
   skill (`scripts/switch_agent.sh <name>`) to activate it locally, then
   confirm with `tdi-locust validate`.
