# tdi-sdet-ia — AI Agent SDET Framework

SDET automation framework for Okta's GenAI agents. Covers LLM quality evaluation,
Playwright UI automation, distributed load testing, adversarial/abuse-resistance probes,
and per-deploy quality gates — all running against AWS infrastructure (Bedrock, Secrets
Manager, S3/CloudFront) with LangSmith tracing and Slack/CI reporting.

---

## Repository layout

```
bot_tests/                  # Per-bot test suites (the bots under test)
  external_cs/              #   Project Beacon — Okta CS external support agent
  okta_one/                 #   Okta One — internal employee (HR/IT/Travel) agent
  common/                   #   Shared probe data
tdi_ai_testing/             # Shared, bot-agnostic framework code
  aws/                      #   Secrets Manager, S3 upload, Slack helpers
  auth/                     #   IDGW / community-login auth helper
  ui/                       #   Playwright login (Okta SSO + Auth0 MFA), TOTP
  openevals/                #   LangSmith eval runtime, consolidated report
  reporting/                #   Unified HTML report generator
  locust/                   #   Locust onboarding/deployment framework
  performance/              #   Load/perf test framework
  integration/              #   Shared integration/security probe runners
  utils/                    #   totp_helper, ui_test_report, shared utils
.github/workflows/          # CI (manual + scheduled GitHub Actions)
.claude/                    # Agent config — skills, subagents, bot context (do not treat as docs)
config/                     # config/.env (local environment values)
reports/                    # Generated HTML/JSON reports (gitignored)
scripts/                    # AWS login + infra helpers
```

> `.claude/` and the `CLAUDE.md` files are **operating configuration** (skills, subagents,
> bot context, project instructions), not documentation — keep them.

---

## Bots under test

| Bot | What it is | dev | uat | prod |
|-----|------------|-----|-----|------|
| **external_cs** (Project Beacon) | Customer-support deflection agent on the Okta Support/Community portal | `support.clouditude.com` | `support.trexcloud.com` | `support.okta.com` |
| **okta_one** | Internal employee assistant (HR / IT / Travel + ServiceNow ticketing) | `one.dev.atko.ai` | `one.uat.atko.ai` | `one.atko.ai` |

Per-env credentials live in AWS Secrets Manager: `External_CS_{DEV,UAT}_Credentials`,
`Okta_One_{DEV,UAT}_Credentials` (test-user email/password, TOTP seeds, BASE_URL,
S3/Slack config, ServiceNow creds).

---

## Test suites

### external_cs (`bot_tests/external_cs/`)
- `openevals/` — LangSmith eval (5-metric A2A judge over a dataset) + consolidated HTML report
- `ui_tests/` — Playwright chat-widget suite (`test_beacon_ui_cases.py`, guest + authenticated
  cases). `test_external_cs_login_chat.py` is the single login → chat journey used as the
  ArgoCD gate's UI stage by `run_argo_pipeline_tests.py`
- `smoke/` — security/jailbreak smoke probes
- `regression/` — functional/quality/security regression
- `attack_tests/` — abuse resistance: session isolation, rate limit, token bomb, stream overload
- `performance/`, `locust/` — load testing

### okta_one (`bot_tests/okta_one/`)
- `smoke/` — P0 flows (auth/session, new-chat, multi-turn) + unauth API smoke (ArgoCD gate)
- `ui_tests/` — suites 1–9 (auth, landing, streaming, history, feedback, nav, connectors, errors, a11y)
- `integration/` — single/multi-turn, routing, guardrails, escalation, personalization
- `servicenow_tests/` — ServiceNow ticket-creation flows (HITL approval via UI)
- `security/` — jailbreak/security probe suite (BTDSO-164120)
- `attack_tests/` — abuse resistance (DPE-132): session isolation, rate limit, token bomb, stream overload
- `bugbash/` — targeted bug-finding probes (source-link integrity, long-conversation stability, multi-intent, ticket-claim integrity, behavioural)
- `locust/` — load testing + AWS/ECS deploy (terraform)

---

## ArgoCD quality gates

Each bot has a standalone orchestrator the ArgoCD post-sync hook runs via the Docker image.
It runs the gate steps in parallel, uploads enhanced HTML reports to S3/CloudFront, posts a
Slack summary, and exits non-zero to block promotion.

```bash
# external_cs — UI E2E + 10-question LangSmith eval + jailbreak smoke
TEST_ENV=dev python bot_tests/external_cs/run_argo_pipeline_tests.py

# okta_one — P0 UI flows + unauth API smoke (eval/jailbreak intentionally out of this lane)
TEST_ENV=uat SECRET_NAME_LOCATOR=Okta_One_UAT_Credentials \
  python bot_tests/okta_one/run_argo_pipeline_tests.py
```

The external_cs eval **pre-authenticates once** (community login) and shares the session
cookies with the eval step so it isn't subject to the unauthenticated free-rounds/rate
limit; a free-rounds wall is treated as **inconclusive**, not a failure.

---

## Quick start

```bash
# 1. AWS SSO
aws sso login --profile okta-bt-ia-devprod-cicd
export AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_DEFAULT_REGION=us-west-2

# 2. Environment
python3 -m venv refactor && source refactor/bin/activate
pip install -r requirements.txt
playwright install chromium --with-deps     # for UI/Playwright suites
cp config/.env.example config/.env           # then edit values

# 3. Run a suite (examples)
TEST_ENV=dev pytest bot_tests/external_cs/ui_tests/test_external_cs_login_chat.py --profile=sa -v -s
TEST_ENV=dev pytest bot_tests/okta_one/smoke/ -m "p0 and smoke" -v -s
TEST_ENV=dev python bot_tests/external_cs/openevals/run_langsmith_eval.py --limit 10
```

### Running against UAT — important `SECRET_NAME_LOCATOR` note

The root `conftest.py` auto-loads the secret named by `SECRET_NAME_LOCATOR` at session
start. The default (`External_CS_DEV_Credentials`) carries a `TEST_ENV=DEV` key that
**overrides** a command-line `TEST_ENV=uat`. The `Okta_One_*` secrets have no `TEST_ENV`
key, so to actually run okta_one against UAT set the locator explicitly:

```bash
TEST_ENV=uat SECRET_NAME_LOCATOR=Okta_One_UAT_Credentials \
  OKTA_ONE_BASE_URL=https://one.uat.atko.ai \
  pytest bot_tests/okta_one/<suite>/ -v -s
```

---

## Conventions

- **Secrets:** AWS Secrets Manager only — never hardcode credentials/endpoints/regions; use `os.getenv()`. Region `us-west-2`, profile `okta-bt-ia-devprod-cicd`.
- **Reports:** generated in `reports/` (gitignored); CI uploads HTML to S3 with CloudFront signed URLs and notifies Slack. S3 object keys use `datetime.now(timezone.utc)`.
- **Markers:** `smoke`, `integration`, `regression`, `performance`, `load`, `p0`, `api`, `ui`, `asyncio`, `openevals` (see each suite's `pytest.ini`).
- **Auth:** UI/eval login goes through Okta SSO + Auth0 MFA via `tdi_ai_testing/ui/okta_login.py` (window-aware TOTP with retry) and `tdi_ai_testing/auth/idgw_auth_helper.py` (community login). okta_one API uses the `okta1_session` cookie.
- **Playwright teardown:** always close the browser in fixture teardown.

---

## CI/CD (`.github/workflows/`)

Manual (`workflow_dispatch`) and scheduled jobs, e.g.:
`external-cs-eval-tests`, `external-cs-beacon-ui-cases`, `okta-one-smoke`, `okta-one-ui-tests`,
`okta-one-regression`, `okta-one-security-tests`, `okta-one-attack-tests`, `performance`,
`integration`, `locust-deploy`, `ecr-build-publish`, `publish-package-s3`,
`langsmith-export`. Most use the `aws_config_data` profile, upload reports to S3/CloudFront,
and post Slack notifications.

---

## Tech stack

| Component | Technology |
|-----------|------------|
| Language / Runner | Python 3.10+ · pytest |
| UI automation | Playwright (Chromium) |
| LLM eval | LangSmith experiments · A2A 5-metric judge · AWS Bedrock (Claude) |
| Load testing | Locust on AWS ECS (terraform) |
| AWS | Bedrock, Secrets Manager, S3, CloudFront |
| Reporting | unified HTML generator · pytest-html · Plotly |
| CI/CD | GitHub Actions · ArgoCD post-sync gates · Docker/ECR |

---

Internal Okta use only.
