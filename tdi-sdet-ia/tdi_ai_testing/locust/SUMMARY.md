# Locust Infrastructure — Developer Summary

This document explains how the Locust load-testing infrastructure fits together,
for someone maintaining or extending it. It is **not** a how-to-run-a-load-test
guide.
This covers architecture, file responsibilities, and which files
are wired into which execution path.

## Mental model

There are three independent ways this framework gets exercised, and they don't
all use the same files:

1. **Local CLI** (`tdi-locust run`) — a thin dispatcher, everything runs
   in-process or as a subprocess on your machine.
2. **Distributed web UI** (Docker Compose locally, or ECS in AWS) — a
   master + worker Locust cluster behind a custom Flask UI, always the same
   Docker image.
3. **CI/CD deployment** — Terraform + Docker build/push + ECS service update,
   triggered by a reusable GitHub Actions workflow.

The core package lives in `tdi_ai_testing/locust/`. Per-bot configuration and
query implementations live in `bot_tests/<bot-name>/locust/`. The two are
connected through a single injection point (`config_loader.load_query_module`,
see below) — the core package never hardcodes a bot name.

## Core package: `tdi_ai_testing/locust/`

### Infrastructure

| File | Responsibility |
|---|---|
| [config_loader.py](config_loader.py) | Loads and validates `load_profile.yml` against `load_profile.schema.yml`, applies `.env.locust` overrides at import time, and resolves the active bot's `query_methods.py` into the registry. This is the one true config entry point — every other file gets config through it, never by reading YAML directly. |
| [query_strategies.py](query_strategies.py) | A small `register()`/`get()` registry keyed by bot slug, plus the type alias (`QueryFn`) that documents the interface a bot's `query_methods.py` must implement. |
| [auth.py](auth.py) | Pluggable cookie-based auth. The **master** node authenticates once and publishes `SESSION_COOKIE` to Secrets Manager; **workers** only read the cached cookie back. This split exists so N workers don't all hammer the login endpoint independently. The login itself is pluggable too: `login()` dispatches on the profile's `auth.login_flow` to `_LOGIN_FLOWS` — `dex` (Okta One) or `authjs` (Auth.js/NextAuth v5 apps such as Okta Studio). Only the app-side half differs; the Okta sessionToken exchange and authorize/callback follow are shared. Future auth methods can be implemented here. |
| [locust_user.py](locust_user.py) | `AuthenticatedUser(HttpUser)` — the base class every locustfile's `User` extends. Runs the auth strategy in `on_start` and fires a startup `[auth-check]`-tagged request that's excluded from reported stats. |
| [locustfile.py](locustfile.py) | The main file for launching Locust tests. Sets up the UI, tests, and Flask backend. |
| [http_status.py](http_status.py) | Status-code categorization and pass/fail aggregation helpers. Feeds the Stats/History pages and JSON API in `locustfile.py`. |
| [s3.py](s3.py) | S3-backed sync for test query data and config, with local-file fallback/seeding. Used by every locustfile so a run can pull the latest queries without a redeploy. |
| [load_profile.schema.yml](load_profile.schema.yml) | JSON Schema (draft-07) for `load_profile.yml`, including defaults. |
| [report_html.py](report_html.py) | Renders a self-contained HTML report (matplotlib charts inlined as base64 PNGs) from a run-record dict. It has no Flask/S3/Locust imports, which makes it independently unit-testable — but it's only ever *called* from `locustfile.py`'s `on_test_stop`. |

### Custom web UI: `web_ui/`

`home_page.html`, `test_page.html`, `stats_page.html`, `history_page.html`,
`history_detail_page.html`, `logs_page.html`, `no_workers_page.html`,
`test_running_page.html`, `troubleshoot_page.html` `charts.js`, `dialog.js`, 
`base.css`.

`locustfile.py` reads these off disk at import time and overrides Locust's
built-in Flask view functions (`environment.web_ui.app.view_functions["locust.index"]`,
etc.) to install `/tests`, `/stats`, `/history`, `/history/<run_id>`, `/logs`, `/troubleshoot`,
and a set of `/api/*` JSON routes, plus an `/assets/*` route for the CSS/JS.

### CLI, Docker, and deployment plumbing

| File | Responsibility |
|---|---|
| [cli.py](cli.py) | The `tdi-locust` console script. Dispatches: `run` → `locust.main.main()` on `locustfile.py`; `deploy` → `deploy-locust.sh`; `validate` → `config_loader.load_profile` in-process; `refresh-cookie` → `refresh_cookie.py`; `generate-files` → scaffolds `config_templates/` + `.env.locust.example` + the deploy-hook workflow into a *new* consuming repo. |
| [docker_compose.py](docker_compose.py) | Reads `load_profile.yml`, injects it as env vars, then shells out to `docker compose -f docker-compose.locust.yml`. This is the local equivalent of the ECS master+worker split. Instead of being executed directly, it's intended to be used by `tdi-locust run --distributed`. |
| [docker-compose.locust.yml](docker-compose.locust.yml) | Master+worker Compose file, same `Dockerfile.locust` image as ECS, master serves the UI at `--web-base-path /<AGENT_SLUG>`. |
| [Dockerfile.locust](Dockerfile.locust) | One image used for both master and worker, in both Compose and ECS. The build also bakes in the target bot's `load_profile.yml`, queries, and `query_methods.py`. |
| [deploy-locust.sh](deploy-locust.sh) | The actual deploy pipeline: resolve config → `terraform apply` → `docker build`/push to ECR → `refresh_cookie.py` (only if `auth.method == cookie`) → `aws ecs update-service --force-new-deployment` for both services. This is what `tdi-locust deploy` and the CI workflow both call — there's exactly one deploy implementation, not two. |
| [refresh_cookie.py](refresh_cookie.py) | Standalone script: pulls test-user creds from Secrets Manager, calls `auth.login()`, writes the fresh `SESSION_COOKIE` back to the secret. Covers the cold-start gap only — run as a deploy pre-step (so ECS workers don't come up before any cookie exists) and available as `tdi-locust refresh-cookie` for a manual refresh. A *running* instance needs neither: the master refreshes its own cookie on an interval and on any 401/403 (`locustfile._master_auth_refresh_loop`). |
| [locust-deploy-hook.yml](locust-deploy-hook.yml) | A **template**, not an active workflow — `tdi-locust generate-files` copies it into a consuming repo's `.github/workflows/`, where it calls back into this repo's reusable `locust-deploy.yml` via `workflow_call`. |
| [config_templates/](config_templates/) | Scaffolding for onboarding a new bot: a commented `query_methods.py` stub and a fully-commented `load_profile.yml`. Not imported by anything at runtime — copied, then edited. |

### CI/CD (`.github/workflows/`)

- `locust-deploy.yml` — the reusable workflow that `deploy-locust.sh` sits behind.

There is deliberately no scheduled cookie-refresh workflow: the running master
already keeps `SESSION_COOKIE` fresh, so a nightly job would only duplicate it.

Don't confuse `slack.py` (test-run result notifications, called from
`locustfile.py`) with the deploy pipeline's own Slack notifications —
those go through a separate module (`tdi_ai_testing.tools.slack_notify`) and
report CI status, not load-test results.

## Terraform (`terraform/*.tf`)

Per-bot infrastructure, parameterized by a slug suffix (`locals.tf`):

- **ecr.tf** — KMS-encrypted image repo (`tdi-locust[-<slug>]`).
- **ecs.tf** — Fargate cluster; a singleton, stop-first **master** task (ports
  8089 UI / 5557-5558 master-worker RPC) and a **worker** service (`desired_count = var.worker_count`,
  read-only root FS). Both run the same image with `command = ["-f",
  "locustfile.py", "--master"/"--worker"]`
- **alb.tf** — internal ALB → master target group; optional ACM-backed HTTPS
  listener for `<slug>.tdi-locust.atko.ai` and OIDC-gated listener rule
  when a certificate is provisioned for the domain.
- **cloudmap.tf** — private DNS (`master.locust[-<slug>].internal`) so workers
  find the master without hardcoded IPs.
- **s3_cloudfront.tf** — CloudFront (OAC + private S3 origin) in front of the
  reporting bucket; this is what `CLOUDFRONT_URL` (read by `locustfile.py`) and
  the report links in `locustfile.py`'s history UI point at.
- **iam.tf** — task role scoped to S3 + target Secrets Manager name patterns
  + CloudWatch Logs, plus a separate optional read-only portal control-secret
  policy; separate execution role for ECR pulls.
- **sg.tf** — ALB ingress from `allowed_cidr_blocks`; master accepts 8089 from
  the ALB and, optionally, the exact trusted portal task SG, plus 5557-5558 from
  workers; workers are egress-only.

The same Dockerfile.locust image serves both `docker-compose.locust.yml`
(local) and the ECS task definitions here — only the command args and env
differ. `deploy-locust.sh` is the only script that runs Terraform, so
infrastructure changes and application deploys are not decoupled: editing
`load_profile.yml` and running `tdi-locust deploy` can change both in the same
invocation.

## Optional native portal controls: configuration and rollout

The portal uses each existing master's `/portal-api/*` JSON facade over private
Cloud Map DNS. External browser access remains behind the existing Okta ALB;
no unauthenticated ALB exception is added. S3/HTML reporting and the external
operator UI remain available independently of this optional integration.

| Portal project key | Existing private origin |
|---|---|
| `external_cs` | `http://master.locust-external-cs.internal:8089` |
| `okta_one` | `http://master.locust-okta-one.internal:8089` |

All routes need the bearer token. `GET /portal-api/config` (form defaults, caps and
read-only `safety`: abort-on-low-success and its threshold) and `GET /portal-api/status`
are unchanged in shape apart from that field. Two read-only routes feed the portal's
status panel: `GET /portal-api/metrics` (current or last run totals from the engine's
own stage collector, plus any abort warning) and `GET /portal-api/logs` (at most 200
master/worker lines of the current or last run, 500 characters each, control
characters stripped). Neither changes runner state. Run logs contain test queries and
agent responses; the portal shows them only to users who can see the project. The
duration watchdog stops a portal run only after `max_duration` plus a 30-second grace,
so a run planned right up to the cap finishes as `completed`.

### References only; provision token values separately

Each project needs a **distinct high-entropy raw `SecretString` bearer token**
securely provisioned outside Terraform/state, source control, logs and shell
history. No secrets are created by this configuration. The token is not a JSON
object, a target-user credential/cookie secret or an ALB OIDC secret.

- Runner Terraform **`portal_secret_arn`** (default `""`) becomes the master's
  **`TDI_LOCUST_PORTAL_SECRET_ARN`** environment reference. The SDK uses existing
  `AWS_REGION`; the runtime task role reads the token and native routes verify
  `Authorization: Bearer ...`. Missing configuration or failed reads disable
  native API access, not the legacy UI/reports.
- The portal's **`TDI_LOCUST_RUNNERS`** JSON map contains the project key and
  `{ "url": "<private origin>", "secret_arn": "<same ARN>" }`. Its Terraform
  `locust_runners` map provides per-project read-only task-role policies.
- `task_role_portal_secret` grants **only `secretsmanager:GetSecretValue`** on
  that exact project's ARN, separately from `secret_name_locators`. **Never put
  the control secret in `secret_name_locators`**: those target login/cookie
  secrets permit `PutSecretValue`. The execution role does not inject tokens.
- Use the default `aws/secretsmanager` key. A customer-managed KMS key requires
  separately reviewed `kms:Decrypt` grants and a compatible key policy; these
  optional settings do not add those permissions.

### Preserve settings through deployments

For a local `tdi-locust deploy`, export the ARN/SG references (not token values):

```bash
export TDI_LOCUST_PORTAL_SECRET_ARN='<this project token secret ARN>'
export LOCUST_PORTAL_TASK_SECURITY_GROUP_ID='<exact portal task SG ID>'
```

`deploy-locust.sh` passes these as Terraform string arguments when present;
unset variables preserve tfvars settings and explicitly empty variables disable
the corresponding setting. Direct Terraform equivalents are `portal_secret_arn`
and `portal_task_security_group_id` (see `terraform/terraform.tfvars.example`).
A `--skip-infra` deploy cannot update environment/IAM/SG configuration.

Before activation, persist these **Actions repository variables in every
repository that deploys/calls the reusable workflow**, including consuming repos:

- **`LOCUST_PORTAL_SECRET_ARNS`**: a JSON map keyed by portal project/agent name,
  e.g. `{"external_cs":"<external CS token ARN>","okta_one":"<Okta One token ARN>"}`.
  A single-project calling repo needs only its own entry. Absent entries default
  to disabled; these are ARN references, never raw tokens.
- **`LOCUST_PORTAL_TASK_SECURITY_GROUP_ID`**: the portal Terraform
  **`task_security_group_id` output**, not its ALB SG, axe-runner SG, or a CIDR.

`.github/workflows/locust-deploy.yml` resolves the selected agent's ARN and
passes both references to the deploy script on every run, including reusable
workflow calls. Hand-applied configuration without those repository variables
would be disabled on the next CI infrastructure apply. The portal separately
persists its JSON map in **`PORTAL_LOCUST_RUNNERS`**. The workflow installs the
released `tdi-ai-testing` package, not this checkout: rollout requires a package
version containing these Terraform/script and facade changes (and an appropriate
`package_version` selection/pin in callers). No package was published here.
When native control is configured, the shared workflow inspects the installed
package for `portal_api.py` and the required native Terraform resources before
proceeding. An old release fails with package-version guidance instead of silently
deploying without native support. This guard is effective only after its normal
merge; keep deployment manual and select an explicit compatible release.

### Network trust and singleton operations

`portal_task_security_group_id` adds master TCP **8089** ingress from that **one
exact trusted portal task SG** in addition to the existing ALB grant. No broad
CIDR/worker ingress or ALB OIDC changes are needed. This grant reaches **legacy
routes on the same listener too**: `/portal-api/*` bearer authentication does
not secure the entire 8089 listener or defend it from a compromised portal task.
Portal starter/Admin stop policy applies only to portal controls and does not
revoke existing external-site operator capabilities.

Private HTTP is **not encrypted TLS**. DNS, actual VPC associations, routing,
ACLs, SG reachability and the bearer-token transport boundary must be separately
validated/accepted from the real portal task before activation. Checked-in VPC
IDs are not proof of deployed connectivity. If encrypted transport is required,
plan it separately; never substitute an unauthenticated public bypass.

The master is always **one task**, with **stop-first** deployment configuration
(`deployment_minimum_healthy_percent=0`, `deployment_maximum_percent=100`). The
deploy script enforces this during force-redeploy too, including `--skip-infra`.
There is an intentional availability gap, not HA/distributed locking.
**Do not deploy a runner while any portal or legacy run, accepted reservation,
worker wait, stopping operation or report finalization is active.** Replacement
loses the bounded in-memory submission/ownership state; the portal must show an
unknown/interrupted result rather than retry a start automatically.

Activation is a separate approved operation: provision tokens, persist both
repos' reference settings, deploy the idle singleton masters and portal, then
perform separately approved transport/authentication/status/config checks without
starting load. End-to-end load needs explicit approval. This implementation did
not create secrets, apply Terraform, deploy, or call a live runner/target.

### Isolated local dev configuration

The existing `tdi-locust run` command runs the real engine in standalone mode.
For a local portal smoke test, opt into **`TDI_LOCUST_LOCAL_CONFIG_ONLY=1`**:
shared S3 configuration/query reads, probes, first-use seeding, forced sync and
configuration/query saves are disabled. Per-run `results.json`, logs and HTML
report uploads remain enabled in the configured report bucket. Unset or any
other value retains the existing shared-store behavior. A blank bucket is not
an isolation mechanism because schema defaults can populate it.

Use clean working directories, explicit profile/query paths, loopback-only
listeners and verified `PYTHON_DOTENV_DISABLED=1` support. Resolve the selected
**dev** environment's host, login URL and secret into base config before startup;
the cookie refresher can authenticate/write its dev cookie before Start is
pressed. `AUTH_CACHE_FILE=/dev/null` avoids the normal plaintext disk cookie
cache. These settings do not bypass target authentication or native bearer auth.

The portal repository's `scripts/local_locust_runners.py` derives private,
dev-only one-user/30-second profiles and launches two idle engines. Its README
covers prerequisites and shutdown. It does not deploy ECS, provision secrets or
start tests. Use the current `send_query` contract, not an old installed
`combined` runner. Local standalone results are not evidence of deployed private
connectivity or distributed performance; real target runs still need approval.

## Per-bot layer: `bot_tests/<bot-name>/locust/`

This is where a specific bot (e.g. `external_cs`, `okta_one`) plugs into the
core framework. Nothing in `tdi_ai_testing/locust/` references a bot by name —
the connection point is entirely config-driven:

```
AGENT_NAME (env var, default "external_cs")
  → LOCUST_BASE_DIR = bot_tests/{AGENT_NAME}/locust
    → LOCUST_CONFIG_PATH = {LOCUST_BASE_DIR}/load_profile.yml
    → config["agent"]["query_methods"]  (relative path)
      → config_loader.load_query_module()  importlib-loads it
        → query_strategies.register(slug, module)
```

Every locustfile calls `query_strategies.get(slug)` at request time to invoke
`send_query`.

| File | Role |
|---|---|
| `query_methods.py` | Per-bot implementation of the interface documented in `query_strategies.py`'s docstring. This is the file you write when onboarding a new bot — everything else in the core package is bot-agnostic. |
| `load_profile.yml` | The actual config for this bot — RPS/stress shape, auth method, reporting/Slack settings, memory and CPU, etc. |
| `testdata/load_queries.json` | Local seed data, loaded via `config_loader.get_queries()` and reconciled against S3 by `s3.py`. |

This registry pattern (`register(slug, module)` / `get(slug)`) is the whole
reason the core package stays bot-agnostic. It's a variant of the plugin/strategy 
pattern: the core defines the *shape* of a query function via type
aliases, and `importlib` dynamically loads whatever module the config points
at, rather than the core package importing every bot's code directly. The
practical maintenance implication: if you add a third onboarded bot, you touch
zero files under `tdi_ai_testing/locust/` — you only add a new
`bot_tests/<name>/locust/` directory and point `AGENT_NAME` at it.

## Additional mode: `tdi-load-distributed`

Locust users share the same network identity.
While they can spoof IPs with `X-Forwarded-For`, some targeted agents may ignore
the header and still ratelimit the test users. As a solution, a separate, load
distributed testing mode, which uses ECS Fargate tasks with distinct IPs, is
present at [load_distributed.py](../performance/load_distributed.py). This
testing mode shares portions of the Locust load profile (agent slug and host,
authentication method, queries, reporting bucket) and infrastructure (cluster).
See the help portion of [cli.py](../performance/cli.py) for more details.

This mode may be deprecated, as it has a specific use case, and it may be
optimal to consolidate all load testing in Locust. Alternatively, it could be
expanded in the future to fully decouple it from the existing Locust infrastructure.
