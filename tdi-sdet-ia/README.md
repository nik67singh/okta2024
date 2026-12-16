# tdi-sdet-ia — AI Agent SDET Framework

SDET automation framework for Okta's GenAI agents. Covers LLM quality evaluation,
Playwright UI automation, distributed load testing, adversarial/abuse-resistance probes,
and per-deploy quality gates — all running against AWS infrastructure (Bedrock, Secrets
Manager, S3/CloudFront) with LangSmith tracing and Slack/CI reporting.

---

## Repository layout

```
tdi_ai_testing/             # Published library: shared helpers and reusable suites
  aws/                      #   Secrets Manager, S3 upload, Slack helpers
  auth/                     #   IDGW / community-login auth helper
  ui/                       #   Playwright login (Okta SSO + Auth0 MFA), TOTP
  openevals/                #   LangSmith eval runtime, fixtures, reusable tests
  reporting/                #   Unified HTML report generator
  locust/                   #   Locust onboarding/deployment framework and resources
  performance/              #   Load/perf framework, including reusable pytest_tests/
  integration/              #   Shared integration/security probe runners
  smoke/                    #   Reusable smoke suites
  utils/                    #   totp_helper, ui_test_report, shared utils
tests/                      # Framework's own tests (sdist only, not in the wheel)
  pytest.ini                #   Isolated config: use with --confcutdir=tests
  unit/                     #   Unit tests; localhost transport tests are marked separately
  integration/aws/          #   Live AWS tests, outside the unit lane
sample_agent_tests/         # Starter consumer tests, config and CI workflow
bot_tests/                  # Remaining starter templates and shared probe data
  _template/
  common/
.github/workflows/          # Framework CI, JFrog publication, Locust deployment
.claude/                    # Agent config — skills, subagents, bot context (do not treat as docs)
config/                     # config/.env (local environment values)
reports/                    # Generated HTML/JSON reports (gitignored)
scripts/                    # AWS login + infra helpers
```

This repository builds **`tdi-ai-testing`** (Python import: `tdi_ai_testing`). Bot-specific
suites now live in the separate **`tdi-regression-tests-ai-agents`** consumer repository,
which installs the framework wheel rather than copying its source.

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

## Test suites: library vs. consumer

- **Framework checks:** `tests/unit/` tests this library's behavior. Live AWS integration
  tests are separate under `tests/integration/aws/`.
- **Reusable installed suites (under `tdi_ai_testing/`):** `integration/`,
  `openevals/tests/`, `performance/pytest_tests/` and `smoke/` remain in the wheel.
  Consumers run these suites and import their helpers; they are not internal unit tests.
- **Bot-specific tests and ArgoCD gates:** run from `tdi-regression-tests-ai-agents`,
  where `bot_tests/external_cs/` and `bot_tests/okta_one/` are maintained. Follow that
  repository's setup and environment instructions. Gates may call live services,
  upload reports to S3/CloudFront and post Slack notifications; they are not part of
  the framework unit-test command below.
- **New consumers:** `sample_agent_tests/` provides starter tests and a CI workflow
  that installs the published framework from JFrog.

---

## Install the framework from JFrog

JFrog is the package distribution path. Authenticate JFrog CLI with
`https://artifactory.atko.biz` using your approved access before running the following
from your consumer checkout. Do not put credentials in repository files or URLs.

```bash
python3 -m venv .venv
source .venv/bin/activate
jf pipc --repo-resolve=python
jf pip install "tdi-ai-testing[regression-tests]"
# Only needed for Playwright/UI tests:
python -m playwright install chromium
```

Install `tdi-ai-testing` without an extra for the base helpers. The available extras
are `locust`, `openevals`, `services` and `regression-tests`. Consumers resolve packages
and dependencies through the **`python` virtual repository**. The framework's
`.github/workflows/publish-package-jfrog.yml` publishes releases to **`python-local`**;
that local repository is not the consumer resolver. The sample CI workflow uses
GitHub OIDC with JFrog CLI rather than storing a JFrog token or cloning framework source.
S3 remains in use for reports and Locust storage, not package publication.

## Run framework unit tests safely

Use a dedicated fresh development environment and authenticate JFrog CLI as described
above. Install the editable checkout with the unit suite's extras and SQLAlchemy;
`requirements.txt` alone does not provide all of its dependencies. From the framework
repository root:

```bash
jf pipc --repo-resolve=python
jf pip install -e '.[regression-tests,locust,services]' SQLAlchemy
python -m pytest -c tests/pytest.ini --confcutdir=tests tests/unit
```

`-c` selects the isolated test configuration; `--confcutdir=tests` prevents loading the
repository-root `conftest.py`, whose hooks can fetch secrets and publish reports. Avoid
bare `pytest` for framework checks.

Hook isolation alone does not block dotenv files or inherited environment variables.
The [unit harness](tests/unit/conftest.py) disables dotenv loading **before test-module
collection**, keeps tracing/metadata lookup/self-healing off for that unit session, and
restores its patches afterward. DB/Auth tests set their own configuration and reject
unexpected AWS calls; secret-specific cases use explicit mocks. Production credential
precedence and DB-write guards are unchanged. Run unit and live suites separately:
mixed selections are rejected rather than silently changing live-test configuration.

This command includes localhost transport tests; add `-m "not localhost"` for the
mocked/in-memory lane, or `-m localhost` for the localhost lane. Real AWS tests under
[tests/integration/aws/](tests/integration/aws/) are not selected by this command.

Live bot suites require their own explicit environment, secret locator and AWS access.
Use the consumer repository's preflight instructions rather than the unit-test command
for UAT or other live environments.

---

## Conventions

- **Secrets:** AWS Secrets Manager only — never hardcode credentials/endpoints/regions; use `os.getenv()`. Region `us-west-2`, profile `okta-bt-ia-devprod-cicd`.
- **Reports:** generated in `reports/` (gitignored); CI uploads HTML to S3 with CloudFront signed URLs and notifies Slack. S3 object keys use `datetime.now(timezone.utc)`.
- **Markers:** `smoke`, `integration`, `regression`, `performance`, `load`, `p0`, `api`, `ui`, `asyncio`, `openevals` (see each suite's `pytest.ini`).
- **Auth:** UI/eval login goes through Okta SSO + Auth0 MFA via `tdi_ai_testing/ui/okta_login.py` (window-aware TOTP with retry) and `tdi_ai_testing/auth/idgw_auth_helper.py` (community login). okta_one API uses the `okta1_session` cookie.
- **Playwright teardown:** always close the browser in fixture teardown.

---

## Helpers for Okta One chat & Studio (UI + API)

Installing `tdi-ai-testing[regression-tests]` is enough to write UI and API tests for **Okta One chat** and **Okta One Studio**. No helper code needs copying from a test repo.

**pytest fixtures.** These auto-load through the `tdi_fixtures` entry point; with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, pass `-p tdi_ai_testing.pytest_fixtures`. Async fixtures use the session event loop: `-o asyncio_default_fixture_loop_scope=session -o asyncio_default_test_loop_scope=session`.

| Fixture | What you get |
|---|---|
| `tdi_env` | `TEST_ENV` (dev / uat / prod) |
| `tdi_browser`, `tdi_context`, `tdi_page` | headless Chromium (`--no-sandbox` added inside sbx0); a fresh logged-out context or page per test |
| `tdi_screenshot` | `await tdi_screenshot(page, "name")` saves and records a screenshot (JUnit needs `-o junit_family=legacy`) |
| `okta_one_app`, `studio_app` | `OktaWebApp` for the environment (host, sign-in path, session cookie) |
| `okta_one_credentials`, `studio_credentials` | `LoginCredentials` from `Okta_One_<ENV>_Credentials` / `Okta_One_Studio_<ENV>_Credentials`. The test **skips** with the reason if AWS access is missing |
| `okta_one_page`, `studio_page` | a fresh context **logged in** as the shared test user (one real login per run, re-login if evicted). Never logs out |
| `okta_one_client`, `studio_client` | `OktaOneClient` / `StudioClient` with a browserless session (re-login once on a 401) |
| `okta_one_thread` | a new conversation thread. **Creates data**: use only where a test needs it |

**Building blocks** (usable without the fixtures):

- `tdi_ai_testing.ui.web_login` (also exported from `tdi_ai_testing.ui`)
  - `okta_web_login(page, okta_one_chat("uat"), creds)`: browser login through Okta for any `OktaWebApp`.
  - `logged_in_check(app)`.
- `tdi_ai_testing.ui.okta_login.OktaLoginPage`
  - The **default** mode (External CS) is unchanged.
  - The new `success_url=` / `is_logged_in=` options make it work for any Okta-protected app.
  - `complete_login_on_current_page(creds)`.
- `tdi_ai_testing.auth.okta_oidc_cookie`
  - Browserless session cookies: `redirect_flow_session_cookie(...)` for Okta One and `authjs_session_cookie(...)` for Studio / NextAuth.
  - They return `{name: value}`, which includes chunked `…session-token.0/.1` cookies.
- `tdi_ai_testing.ui.session_cookies.SessionCookieManager`: log in once and reuse the session. To reuse it across runs, set `TDI_SESSION_CACHE_DIR`; the files are owner-only and must never be committed.
- `tdi_ai_testing.clients`
  - `OktaOneClient`: `me`, `create_thread`, `send_message` (SSE), `ask`.
  - `StudioClient`: `api(method, "/api/<studio-api path>")` through the web app proxy, `rag_search`, `is_authenticated`.
- `tdi_ai_testing.aws.credentials.load_test_credentials(secret, keys)`: returns only the requested keys and **never writes `os.environ`**. If the secret can't be read, it raises `CredentialsUnavailable` with a fix hint.
- `tdi_ai_testing.ui.self_healing.resolve_locator(...)`: candidate selectors, then optional Bedrock healing. **Off by default**; turn it on with `TDI_SELF_HEAL=1`. Healed selectors go to `TDI_SELECTOR_CACHE`.
- `tdi_ai_testing.ui.accessibility`: `scan_page(...)` (axe), plus `assert_no_violations(...)` to fail on critical/serious violations.
- `tdi_ai_testing.security.classify(result, category)`: safe/unsafe verdict for adversarial probes, with configurable phrase lists.

**Env vars** (names only):
- `TEST_ENV`
- `OKTA_ONE_SECRET_NAME`, `STUDIO_SECRET_NAME` (secret overrides)
- `OKTA_ONE_WEB_BASE_URL`, `STUDIO_WEB_BASE_URL` (host overrides; deliberately not `BASE_URL`, which secrets often contain)
- `AWS_PROFILE` / `AwsSSOProfileName`, `AWS_REGION`
- `PLAYWRIGHT_HEADLESS`, `TDI_SCREENSHOT_DIR`, `TDI_SESSION_CACHE_DIR`, `TDI_SELF_HEAL`, `STUDIO_SKILL_NAME`

**Inside Okta's sbx0 sandbox:** the default `general` profile blocks the UAT hosts, Okta and AWS. For end-to-end runs:
1. Add the opt-in profile `~/.config/nono/profiles/e2e.jsonc`. It allows the UAT app hosts and the Okta sign-in hosts, plus a Secrets Manager credential route that nono signs **on the host**.
2. Run `aws sso login --profile okta-bt-ia-devprod-cicd` on the host.
3. Start the session with `sbx0 --extends e2e claude`.

`load_test_credentials` detects `SBX0=1` and calls the route through `AWS_SM_USW2_BASE_URL` (override the variable name with `TDI_SECRETS_ENDPOINT_ENV`). The VS Code extension launched normally is not sandboxed.

---

## CI/CD (`.github/workflows/`)

Framework workflows include `publish-package-jfrog`, `ecr-build-publish`,
`locust-deploy`, `performance`, `integration`, `openevals`, `run-agent-tests` and
`langsmith-export`. Package publication uses JFrog; live test/deployment workflows
can still use AWS credentials, upload reports to S3/CloudFront and post Slack
notifications. Bot-specific CI is maintained with the consumer repository.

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
