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

### Okta One Studio — TypeScript Playwright

- `okta-one-studio-playwright.yml` — Node-only CI on **Dev**. Runs the dashboard
  canary hourly at `:23` UTC, the full suite daily at `02:17` UTC, or either
  suite on manual dispatch. HTML/JUnit reports, screenshots, and traces are
  uploaded as GitHub Actions artifacts.

The project lives in [`studio-playwright/`](../../studio-playwright/README.md).
Its dedicated Dockerfile builds a Node image whose default command runs the
canary as a post-deploy gate. The other product suites retain their Python
workflows and Docker image.

### Shared
- `build-and-publish-image.yml` — image build/publish (not team-specific)
