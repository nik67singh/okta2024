# CI Workflows

All workflow files live **flat** in this directory. GitHub Actions only discovers
workflows placed directly in `.github/workflows/` — files in subfolders are ignored
(never listed in the Actions UI, never triggered, never scheduled). This also applies
to reusable (`workflow_call`) workflows, which are referenced by hardcoded path
(`uses: ./.github/workflows/<file>.yml`). So teams are grouped by **filename prefix**,
not folders.

> Please don't move these into team subfolders — it silently breaks both triggering
> and the orchestrators' `uses:` calls.

## How each team runs

Each team has one **`*-regression.yml` orchestrator** — the front door. Trigger it
manually from the Actions UI ("Run workflow"); it exposes a **suite checklist** (a set
of `run_*` checkboxes). Leave them all checked to run everything, or uncheck a suite to
skip it. The checklist applies to **manual runs only** — scheduled nightly runs always
run every suite. A deselected suite reports as **⏩ Skipped** (not failed) in the run
summary and Slack. Each child suite also keeps its own `workflow_dispatch` (run it
standalone) and, where applicable, its own schedule.

### Okta One — `okta-one-*`
- `okta-one-regression.yml` — **orchestrator** (checklist: P0 Smoke / UI / Security)
- `okta-one-smoke.yml`
- `okta-one-ui-suites-1-9.yml`
- `okta-one-security-tests.yml`
- `okta-one-integration-tests.yml`
- `okta-one-workday-tests.yml`

### External CS — `external-cs-*`
- `external-cs-regression.yml` — **orchestrator** (checklist: Jailbreak Smoke / A2A Eval / Beacon UI / Security)
- `external-cs-jailbreak-smoke.yml`
- `external-cs-eval-tests.yml`
- `external-cs-beacon-ui-cases.yml`
- `external-cs-security-tests.yml`
- `external-cs-attack-tests.yml`
- `external-cs-prod-chat-smoke.yml`

### UDP — `udp-*`
- `udp-regression.yml` — **orchestrator** (checklist: P0 Studio RAG Smoke)
- `udp-smoke.yml`

### Okta One Studio — `okta-one-studio-*`
- `okta-one-studio-regression.yml` — **orchestrator** (checklist: P0 listing / Smoke), nightly 2:17 UTC. Matrixed over `test_env`: a **scheduled** run covers **dev + uat**, a manual dispatch runs just the env picked. One Slack message per environment
- `okta-one-studio-canary.yml` — P0 Expert Agents listing (`-m canary`). Also on its own **hourly** schedule (`:23`), where it fans out **Dev + UAT in parallel** (matrix)
- `okta-one-studio-smoke.yml` — everything marked `smoke` (`-m smoke`). Today that is the Expert Agents inventory walk plus the P0 listing check; **new Studio smoke tests join automatically** — mark them `@pytest.mark.smoke`, no YAML change needed

The canary being both a child of the orchestrator *and* independently scheduled is
deliberate, not a duplicate: hourly it covers both environments and Slacks only on state
change, while the orchestrator calls it for one environment and folds the result into its
combined message. One wrinkle behind that — a matrix job cannot expose a scalar
`report_url` (every leg writes the same output and the last to finish wins), so the
reusable path always resolves to a **single** environment. That is why `workflow_call`
takes `dev`/`uat` while `workflow_dispatch` also offers `both`.

Studio is the agent-authoring UI (`studio.one.{env}.atko.ai`). Four things about its
canary differ from the pattern above:

- **Slack posts only on state change** (pass→fail, fail→pass), not on every run. Hourly ×
  24h × 2 envs is 48 runs/day; posting each one would train everyone to mute the channel.
  Previous state is kept as a marker object per env under
  `s3://tdi-ai-regression-tests/_state/okta_one_studio/ui_canary/<env>.txt`. Manual
  `workflow_dispatch` runs post unconditionally. The CloudFront report is published every
  run either way.
- **Auth failures skip, they do not fail.** Studio uses Auth.js/NextAuth v5 over Okta
  OIDC (cookie `__Secure-authjs.session-token`, *not* the okta_one app's `okta1_session`),
  and the suite reuses the browserless login in `bot_tests/okta_one_udp/auth.py`. If a
  session can't be established the tests skip, and the canary leaves the state marker
  untouched rather than alerting — an IdP blip is not a Studio regression.
- **A pre-flight runs first.** `bot_tests/okta_one_studio/utils/preflight_check.py` is a
  ~6s browserless probe that checks host reachability → NextAuth/provider config →
  credentials loaded → login → session actually accepted, and emits a GitHub
  `::error::` naming the stage that broke. Diagnostic, not a gate (`continue-on-error`):
  it tells you *why* an hourly run is doomed without adding a second failure path.
  Run it standalone before a local session:
  `TEST_ENV=dev python -m bot_tests.okta_one_studio.utils.preflight_check`
- **Nav locators self-heal.** `StudioNav` resolves through
  `bot_tests/okta_one/self_healing` (cached selector → candidate list → Bedrock
  proposes one), with its own `pages/selector_cache.json`. A healed entry appearing in
  a PR diff means the selector in source is stale and a human should fix it — the heal
  is a stopgap, not the fix. Tests surface healed selectors on the report card so a
  silent heal never passes unnoticed.

The canary runs `-m canary` only. The inventory test is too slow for an hourly gate, so it
carries `smoke` + `regression` and runs in `okta-one-studio-smoke.yml` instead (nightly via
the orchestrator, or standalone). Locally:
`TEST_ENV=dev pytest bot_tests/okta_one_studio/ -m smoke -v`

**ArgoCD post-deploy gate** (not a GitHub workflow — run from the Docker image by the
post-sync hook, like `okta_one` / `okta_one_udp` / `external_cs`):

```
BOT_SUITE=okta_one_studio TEST_ENV=dev   # entrypoint derives the script
# or: TEST_ENV=dev python bot_tests/okta_one_studio/run_argo_pipeline_tests.py
```

Build the image first via **Build & Publish Docker Image to ECR** with
`bot_suite: okta_one_studio` — that dropdown entry is what makes the suite buildable at
all. The report bucket comes from the Dockerfile's `ENV S3_REPORT_BUCKET`
(`tdi-ai-regression-tests` for every suite), so nothing else needs passing at build time.
The hook then only needs to set `TEST_ENV`; uppercase (`DEV`/`UAT`) is fine, the runner
lower-cases it.

Exit 0 = promote, 1 = block. It runs the same `-m canary` scope as the hourly canary,
retries up to 3× for login/browser flakiness, and uploads to the same
`PROJECT/ENV/CATEGORY/TIMESTAMP/` key.

Two behaviours differ from the canary, both deliberate:
- **A skip-only run BLOCKS.** The suite's fixtures skip when a Studio session can't be
  established, and pytest exits 0 when everything skips — so an unreachable environment
  would otherwise report success and promote a broken build (observed while building
  this; see `_verified_something`). The gate requires ≥1 test to have actually *passed*.
  The canary keeps the opposite behaviour on purpose: there, a skip means "don't alert".
- **`NOTIFY_SLACK=false` suppresses the Slack post.** Unsetting `SLACK_CHANNEL_ID` does
  not work — `load_secrets_to_env()` repopulates it from the secret. The channel itself
  comes from `SLACK_CHANNEL_ID` in `Okta_One_Studio_{ENV}_Credentials`; those secrets are
  Studio-only (UDP has its own), so re-routing Studio's notifications is an AWS change,
  not a workflow change.

### Shared
- `build-and-publish-image.yml` — image build/publish (not team-specific)
