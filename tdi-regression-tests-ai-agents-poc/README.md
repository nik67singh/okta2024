# tdi-regression-tests-ai-agents

Regression test content for the **Okta One** AI agent, extracted from the
framework repo [`tdi-sdet-ia`](https://github.com/atko-bt/tdi-sdet-ia). The
framework package (`tdi-ai-testing`) stays in `tdi-sdet-ia` and is consumed here
as an installed dependency — this repo holds only the okta_one test suites, their
CI workflows, and the Docker/ArgoCD scaffolding.

Repo shape follows the onboarding template
[`tdi-devprod-automation-onboarding`](https://github.com/atko-bt/tdi-devprod-automation-onboarding).

## What's in here

| Piece | Where |
|---|---|
| Okta One test suites | `bot_tests/okta_one/` — smoke, ui_tests (9 suites + Axe), servicenow_tests, integration, security, attack_tests, workday_tests, performance, locust |
| Shared fixtures / API client | `bot_tests/okta_one/conftest.py`, `_reporting.py` |
| ArgoCD post-deploy gate | `bot_tests/okta_one/run_argo_pipeline_tests.py` — P0 UI + unauth API smoke, run in parallel with a 5-min cap |
| Framework install | `requirements.txt` (installs `tdi-ai-testing` from JFrog) |
| Pytest config / markers | `pytest.ini` |
| Env template | `config/.env.example` |
| Docker image → ECR | `Dockerfile` + `.github/workflows/build-and-publish-image.yml` |
| CI workflows | `.github/workflows/okta-one-*.yml` (see map below) |
| Reusable composite actions | `.github/actions/{setup-okta-one,publish-okta-one-report,llm-failure-analysis}/` |

## Access setup (one-time)

- **AWS account** — request access to `okta-bt-ia-devprod-cicd` (`020125249763`).
  `ReadOnly` role is enough to start a test run; upgrade to `PowerUser` later if
  you need to maintain AWS Secrets. File the request in the **BT-SRE** channel:
  [BT AWS - Account Access or New Account Requests](https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/807835072/BT+AWS+-+Account+Access+or+New+Account+Requests).
- **JFrog** — set up Artifactory access locally (`ocm auth artifactory` — see step 2).

## Quick start

```bash
# 1. Authenticate to AWS (shared devprod account) — needed to read the
#    Okta_One_{ENV}_Credentials secret (helper: scripts/aws_sso_login.sh)
aws sso login --profile okta-bt-ia-devprod-cicd

# 2. Authenticate to the internal JFrog index (one-time local setup — see Setup doc:
#   https://oktainc.atlassian.net/wiki/spaces/~712020568f4bb943304ee19c5a123ae40922f8/pages/1037075137/Pulling+tdi-ai-testing+from+TDI+Artifactory+JFrog+Local+Setup
ocm auth artifactory
eval "$(ocm handler init)"
pip install -r requirements.txt
playwright install chromium          

# 3. Copy the env template (real credentials come from AWS Secrets Manager),
#    then set SECRET_NAME_LOCATOR to the right secret for your suite:
#      Okta One Dex       → Okta_One_UAT_Credentials / Okta_One_DEV_Credentials
#      Okta One UDP → Okta_One_UDP_UAT_Credentials / Okta_One_UDP_DEV_Credentials
#      Okta One Studio → Okta_One_Studio_UAT_Credentials / Okta_One_Studio_DEV_Credentials
#      External CS        → External_CS_UAT_Credentials / External_CS_DEV_Credentials
cp config/.env.example config/.env

# 4. Run a suite (examples)
pytest bot_tests/okta_one/smoke/ -v -s
pytest bot_tests/okta_one/ui_tests/ -m ui -v -s
pytest bot_tests/okta_one/servicenow_tests/hr/ -v -s
```

Internal imports (`from bot_tests.okta_one.X import Y`) resolve via
`pythonpath = .` in `pytest.ini` — always run pytest from the repo root.

## CI workflow map

The nightly orchestrator calls the reusable child workflows and posts one
combined Slack message; each child is also runnable standalone via
`workflow_dispatch`.

| Workflow | Role |
|---|---|
| `okta-one-regression.yml` | Nightly orchestrator (2 AM UTC) — calls smoke → ui-suites-1-9 → security, one combined summary |
| `okta-one-smoke.yml` | Fast P0 smoke (reusable / standalone) |
| `okta-one-ui-suites-1-9.yml` | The 9 UI suites + Axe accessibility report |
| `okta-one-security-tests.yml` | Security / jailbreak probes |
| `okta-one-integration-tests.yml` | API integration suite |
| `okta-one-workday-tests.yml` | Workday probe batches |
| `okta-one-ui-tests.yml` | Full UI + ServiceNow/catalog rotation (own 4 AM schedule) |
| `build-and-publish-image.yml` | Build linux/arm64 Docker image, push to ECR (for ArgoCD) |
| `portal-github-actions-snapshot.yml` | Every 15 min: publish this repo's workflow runs to `s3://tdi-ai-regression-tests/_portal/github_actions.json` for the TDI portal's GitHub Actions tab. Uses the job's built-in token (`actions: read`); delete once the portal has its own GitHub token. Script: `scripts/portal/github_actions_snapshot.py` |

## Docker / ArgoCD

ArgoCD's post-sync hook runs the image with `TEST_ENV` set and no arguments,
which invokes `bot_tests/okta_one/run_argo_pipeline_tests.py`: it loads the
per-env secret, runs the P0 UI + unauth API smoke in parallel, uploads reports to
S3/CloudFront, posts to Slack, and **exits non-zero if the tests fail** — the
signal a promotion gates on.

```bash
docker build -t tdi-regression-tests-ai-agents .

# How ArgoCD invokes it (no args — the gate is the default)
docker run --rm \
  -e TEST_ENV=uat \
  -v $(pwd)/reports:/app/reports \
  -v ~/.aws:/root/.aws:ro \
  tdi-regression-tests-ai-agents

# Or run the gate directly
TEST_ENV=uat python bot_tests/okta_one/run_argo_pipeline_tests.py

# Ad-hoc pytest selection instead of the gate (any non-.py args go to pytest)
docker run --rm ... tdi-regression-tests-ai-agents \
  bot_tests/okta_one/smoke/ --html=reports/report.html --self-contained-html
```

## CONFIGURE-ME

- **AWS secret** `Okta_One_{ENV}_Credentials` (per env: `DEV` / `UAT` / `PROD`)
  must contain at least `TEST_USER_EMAIL`, `TEST_USER_PASSWORD`, and `BASE_URL`;
  it may also hold `SLACK_CHANNEL_ID`, `S3_REPORT_*` keys, etc. The gate and the
  `client` fixture derive the secret name from `TEST_ENV`.
- **`BASE_URL` convention:** `https://one.{env}.atko.ai/` (`prod` drops the env
  segment → `https://one.atko.ai/`).
- **`OKTA_ONE_SESSION`** — optional local-dev override of the `okta1_session`
  cookie; otherwise the client logs in via Playwright using the secret's creds.
- **`ECR_REPOSITORY`** (`build-and-publish-image.yml`) — set to
  `tdi-regression-tests-ai-agents`.
- **`aws_config_data` GitHub Actions secret** — this repo's Settings → Secrets →
  Actions must contain the `~/.aws/config` for `okta-bt-ia-devprod-cicd` before
  any workflow can authenticate to AWS. One-time repo setup, not a code change.
- Creating the ArgoCD Application/Job manifest that runs the image is owned by
  the platform/ArgoCD team, not this repo.

