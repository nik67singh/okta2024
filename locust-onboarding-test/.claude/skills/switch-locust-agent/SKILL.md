---
name: switch-locust-agent
description: This skill should be used when the user asks to "switch to okta_one", "switch to external_cs", "activate the okta_one load test", "point locust at external_cs", "reset locust to blank", "reset the active agent", or otherwise wants the active ./locust folder repointed at a different bot's sample config. Runs scripts/switch_agent.sh, which replaces the previous manual copy-edit-revert cycle.
---

## How to trigger this skill

Say any of:
- `"switch to okta_one"`
- `"switch to external_cs"`
- `"activate the okta_one load test"`
- `"point locust at external_cs"`
- `"reset locust to blank"`
- `"reset the active agent"`

Or manually invoke with: `/switch-locust-agent okta_one`

## What this does

Copies one of the `_locust_<name>/` sample directories (`load_profile.yml`,
`query_methods.py`, `testdata/load_queries.json`) into the active `./locust/`
folder, updates `AGENT_NAME`/`LOCUST_BASE_DIR` in `.env.locust`, and runs
`tdi-locust validate` against the result.

## Steps

1. Identify which agent the user wants: an existing `_locust_<name>/` sample,
   or `template` to reset `./locust/` back to the blank starting scaffold.
2. Run:
   ```bash
   scripts/switch_agent.sh <name>
   ```
3. Report the script's output as-is — it already prints the resolved slug,
   auth method, and validation result. If validation fails, surface the error
   rather than retrying blindly; a failing `tdi-locust validate` after a clean
   switch usually means the sample's schema predates the installed
   `tdi-ai-testing` version (see the `locust-preflight` skill).
4. If the user names an agent with no matching `_locust_<name>/` directory,
   run `scripts/switch_agent.sh` with no arguments to show the available list
   rather than guessing at a spelling.
