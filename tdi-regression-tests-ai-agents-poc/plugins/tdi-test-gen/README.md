# tdi-test-gen: `generate-tests` skill (v0.2, preview)

A Claude Code skill that turns a plain request into runnable, framework-based tests. Ask Claude Code something like:

> generate test cases for okta one
> write UI test cases for https://one.uat.atko.ai/
> create API tests for the Studio API

Claude picks up the `generate-tests` skill by itself and walks you through:

```
request ─► preflight ─► questions ─► coverage map ─► requirements ─► tests ─► run locally or export ─► report
           (framework,   (env, URLs,   (whole repo;    (you confirm     (unit/API/UI,  (HTML report / .zip + .patch)
            AWS access)   auth, where)  you pick areas)  each expectation) tdi-ai-testing)
```

## Add it to a repo (dev repo or QA repo)

**Option 1 (now): copy the skill into the repo.**

```bash
mkdir -p <your-repo>/.claude/skills
cp -R plugins/tdi-test-gen/skills/generate-tests <your-repo>/.claude/skills/
```

Copy only the `generate-tests` folder, not `.claude-plugin/`. Commit it if your team wants it too. Start a **new** Claude Code session in the repo and ask for tests. The first time, Claude asks you to approve using the skill. You can also call it directly with `/generate-tests <request>`.

**Option 2 (later): install the plugin** from Okta's internal `ai-gallery` marketplace, once it's published there. For now, a plugin can be loaded locally with `claude --plugin-dir plugins/tdi-test-gen` (the skill is then `/tdi-test-gen:generate-tests`). Don't enable both options in the same repo, or the skill shows up twice.

## What it needs (preflight checks it and tells you what's missing)

| Need | Why | If missing |
|---|---|---|
| `tdi-ai-testing` ≥ 0.9.0 (TDI framework, from JFrog) in the interpreter that runs the tests | generated tests use it for secrets, API helpers and runs | **stops** and shows the install steps (`skills/generate-tests/references/setup.md`) |
| AWS account `okta-bt-ia-devprod-cicd` + `aws sso login` | test secrets (shared test user for logged-in UI, API tokens) | highlighted; those tests are generated but not run |
| `playwright install chromium` | UI tests | UI runs are skipped |
| Network to the environment | live API/UI tests | inside the sbx0 `general` sandbox, UAT/AWS/Okta hosts are blocked; run live tests outside it |

Preflight is read-only: it never installs anything, never reads credentials, and makes no network calls.

## What it produces

| Test type | Generated | Runs |
|---|---|---|
| Unit (real code, no network) | `test_<id>_unit.py` | automatically |
| API in-process (app inside the test) | `test_<id>_api.py` | automatically |
| API live (deployed environment) | `test_<id>_api_live.py` | only after you confirm |
| UI (Playwright), logged-out and logged-in | `test_<id>_ui_live.py` + a folder `conftest.py` | only after you confirm; logged-in tests need your `aws sso login` |
| Performance, security probes, LLM evals | not yet | - |

When the tests are ready, you choose:
- **Run locally:** a self-contained `report.html`: requirement coverage, per-test cards with failures and embedded screenshots, and the exact commands.
- **Export:**
  - `<id>.zip`: unzip at the repo root.
  - `<id>.patch`: `git apply` at the repo root.
  - Both include `RUN_TESTS.md` (prerequisites + commands) and `requirements-tests.txt`.

Everything is written into `tests/generated/<id>/` (or the folder you pick) and `reports/test-gen/<id>/`. It never changes developer code, existing tests or configs, and never commits.

## Headless / portal use

`claude -p` can't ask questions. Pass a complete intake file instead: `claude -p "/generate-tests --intake path/to/intake.json"`. The skill then reports `BLOCKED: ...` instead of asking, and never runs live tests. The intake format is `skills/generate-tests/intake.schema.json`; this is also the hand-off point for the TDI portal later.

## Developing the skill

```bash
cd plugins/tdi-test-gen
python3 -m pytest tests -q -p no:cacheprovider     # scripts: preflight, validate_intake, render_report, export_bundle
claude plugin validate .
```
