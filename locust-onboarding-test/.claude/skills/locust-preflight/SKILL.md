---
name: locust-preflight
description: This skill should be used when the user asks to "get ready to run locust", "preflight check", "preflight locust", "check I'm ready to run a load test", or wants AWS SSO login, config validation, and an installed-package sanity check bundled before running `tdi-locust combined`.
---

## How to trigger this skill

Say any of:
- `"get ready to run locust"`
- `"preflight check"`
- `"preflight locust"`
- `"check I'm ready to run a load test"`

Or manually invoke with: `/locust-preflight`

## What this does

Runs `scripts/preflight.sh`, which chains three steps that were previously
done separately by hand:

1. `scripts/aws_sso_login.sh` — AWS SSO login against `okta-bt-ia-devprod-cicd`
   (reuses an existing session if still valid).
2. `tdi-locust validate` — validates whatever `.env.locust` currently points
   at against the installed package's schema.
3. Prints the installed `tdi-ai-testing` version.

## Steps

1. Run:
   ```bash
   scripts/preflight.sh
   ```
2. Report the output as-is.
3. If validation fails, the most likely cause is a schema mismatch between
   the active `load_profile.yml` and the currently installed `tdi-ai-testing`
   version — the script prints the version specifically so this can be
   checked against `requirements.txt` and whoever last bumped it. Don't guess
   at a fix; show the actual validation error and the version, and ask
   whether the sample or the installed package is the one that's stale.
4. On success, the script prints the active agent and confirms
   `tdi-locust combined` is the next command — no need to repeat that back
   beyond confirming it's ready.
