# tdi-test-automation-portal

Self-service portal for TDI test automation — dashboard of past test runs plus
onboarding docs. See Confluence page `1108937653` for the Phase 1 plan.

**Current state: DPE-688 spike.** This repo currently holds a deliberately bare
Reflex hello-world whose only job is to answer one question — *does Reflex run on
ECS Fargate behind our internal ALB?* — before Sprint 21 builds the real
Dashboard on top of it. The Dashboard and Onboarding tabs are separate tickets.

## Verify it locally

Needs Docker running and Terraform installed. Creates nothing in AWS, costs
nothing:

```bash
./verify-local.sh
```

That builds the image, runs the container, and probes it. Expected: 11 passing
checks, ending with *"All local checks passed."*

To poke at it by hand instead:

```bash
./scripts/generate-okta-ca-bundle.sh   # okta-ca-bundle.crt is gitignored; regenerate it
# reflex.lock/ is gitignored too; `reflex export` resolves frontend packages when needed.
docker build -t tdi-test-automation-portal:local .
docker run --rm -p 3000:3000 tdi-test-automation-portal:local
# then, in another terminal:
open http://localhost:3000            # the page
curl localhost:3000/_health           # -> {"status":true}
```

`/_health` is the exact path the ALB target group probes, which is why the
script checks it explicitly.

### Running from a venv (no Docker)

Reflex must be installed through Artifactory's authenticated proxy — see the
finding below:

```bash
python3 -m venv .venv
ocm auth artifactory
source .venv/bin/activate
ocm shim pip install -r requirements.txt   # NOT bare `pip install`
reflex run --env prod                      # serves on :3000
```

### Testing roles locally

On ECS the ALB signs people in with Okta. Locally, `scripts/local_login_proxy.py`
stands in for it, so you can sign in as an Admin or a User, log out, and sign
in again as someone else. Two terminals, from the repo root, with the AWS
profile exported (`export AWS_PROFILE=okta-bt-ia-devprod-cicd`):

```bash
# 1. The portal: accepts the proxy's unsigned login and sends Log in / Log out
#    to it (local only, never on ECS)
TDI_ALLOW_UNSIGNED_DEV=1 TDI_LOCAL_LOGIN=1 REFLEX_API_URL=http://localhost:3200 \
  reflex run --env prod --single-port --frontend-port 3100

# 2. The login proxy. --seed gives the test users below their teams (run it once)
python scripts/local_login_proxy.py --seed
```

Then open **http://localhost:3200** (not :3100, which skips the login):

1. Click **Log in** (top right): the sign-in page opens.
2. Click a test user, or type any email and pick Admin or User:

   | Test user | Role | Sees |
   |---|---|---|
   | `admin@okta.com` | Admin | Every project, the Access tab |
   | `cs@okta.com` | User | External CS only |
   | `one@okta.com` | User | Okta One and Okta One Studio |
   | `new@okta.com` | User | "No projects to show yet" |

3. To switch user: open the user menu (top right) and click **Log out**. You're
   back on the sign-in page, signed out; pick the next user.

Another email works too: sign in as `admin@okta.com`, give it a team on the
Access tab, then log out and sign in with it. Users and teams are kept in the
local `tdi_portal.db` (or `TDI_DATABASE_URL`).

### Running the tests

Unit tests for the Dashboard state (pagination, Tests dropdown, report
loading, AI analysis) use made-up reports and fake S3, Bedrock and GitHub
calls, so they need no AWS access or running server:

```bash
ocm shim pip install -r requirements-dev.txt
python -m pytest
```

### Pages and shareable links

Each screen has its own URL: `/overview`, `/onboarding`, `/dashboard`,
`/metrics`, `/performance`, `/reports`, `/gitops`, `/accessibility`, and
the admin-only `/access` page. `/` redirects to `/overview`. The old
`/actions` and `/workflows` pages (and `/?tab=actions|workflows`) redirect to
`/gitops`, keeping their filters. Navigation links
support opening a new tab, refreshing, and browser Back/Forward.
Dashboard, Reports and Metrics are grouped under **Insights** in the navigation;
Accessibility and Performance are grouped under **Testing Tools**. The report
browser lives only on the dedicated Reports page, not inside Dashboard.

Examples (append to `https://tdi-devprod-portal.atko.ai`):

| Destination | Path |
|---|---|
| Report list | `/reports` |
| AxeScan run form | `/accessibility#axe-run` |
| AxeScan history | `/accessibility#axe-history` |
| Saved scan in the portal | `/accessibility?scan=123` |
| Standalone AxeScan HTML | `/reports/axescan_123.html` |
| CI HTML | `/reports/ci/{project}/{env}/{test}/{run}/{file}.html` |
| Performance HTML | `/reports/performance/{project}/{run-id}.html` |
| Filtered GitOps view | `/gitops?project=okta_one&days=7&branch=all` |

Report URLs require sign-in and the same owner/team/Admin access as the UI;
sharing a URL does not grant access. AxeScan HTML is rendered from saved scan
results. CI/performance report URLs check current access and redirect to a fresh
S3 URL on each visit, keeping report scripts on S3's separate origin. Share the
permanent portal URL, not the temporary S3 address. Embedded previews still use
signed S3 URLs.

Old `/?tab=...` links preserve their filters/scan selection through a redirect.
The legacy `/api/report?key=...` and `/api/axe-report/{scan_id}` endpoints remain
supported. Use normal single slashes in paths, not `//dashboard`.

### Viewing test reports (local run)

**Project access.** Each project belongs to a team (`roles.team_for_project`),
the same rule as the GitOps tab: an Admin sees every project, a User sees
only the projects of the teams an Admin gave them on the Access tab, and someone
not signed in sees none. The filter runs on the server (`ReportsState._rescope`):
the full S3 list stays in `_all_reports`, and everything on the page (banner,
coverage, charts, failures, AI analysis, the Reports table and its dropdowns) is
built from `_reports`, the user's projects only, so other projects' data never
reaches the browser. Access is re-read from the database on every load, so a
change on the Access tab applies without a reload. Opening a report checks the
same rule: **View** refuses another project's report, and the `/reports/ci/` endpoint (also `/api/report`) answers
401 when signed out and 404 for a project you can't see (the same as a missing
report). Triage needs an Admin or the project's team. The Overview lists every
project but shows the latest result only for yours ("No access" for the rest).
A User on no team, or anyone signed out, sees a notice instead of the Dashboard.
Until Okta sign-in is switched on (`has_cert`, `oidc_secret_name`), everyone on
the deployed portal is signed out, so the Dashboard shows the sign-in notice.

The page lists every HTML report under
`s3://tdi-ai-regression-tests/{project}/{env}/{test}/{run}/`, with Project, Env,
Test and Last x days dropdowns (default: last 24 hours). Each dropdown only
offers values that have reports under the ones to its left, and changing one
resets those to its right. The filters sit at the top of the page and stay
in view while scrolling; everything under them follows them, including the
banner's Pass rate, Reports, Failed and Avg duration, each with its change
against the window of the same length before (e.g. "▼ 3.2pp vs prior 24h").
The Frequent failures and Recent failures cards fold down to their header
from a chevron. **View** embeds the
report in the page through a presigned S3 URL that expires after 1 hour; the
report name and **Open in new tab** use a permanent `/reports/ci/...html` link,
which signs a fresh S3 URL on each click.

The `{test}` folder is one of five standard categories, shown under these
names: `pr_gate_test` (GitOps Deployment), `smoke_test` (Smoke), `ui_test` (UI),
`security_test` (Security, including jailbreak tests) and `openevals_test`
(Openevals). Any other folder name is shown with spaces for underscores.
Projects are shown as External CS, Okta One, Okta One Studio and Okta One UDP,
and envs in upper case (DEV, UAT, PROD).

**Status** and **Duration** are read from the summary block at the top of each
HTML file (only the first 64 KB is fetched), because the reports carry no S3
metadata or JSON sidecar with counts. Five report formats are recognised — stat
cards, key/value tables, pytest-html, eval reports (shown as *Scored* with the
agent score, no duration) and axe accessibility reports (violation count, no
duration). A report in any other format shows `—`. **Uploaded** (and the date
the Last x days filter and charts use) comes from the `generated_at_utc` object
metadata the tdi-sdet-ia uploader sets, falling back to S3's LastModified; it
is read from the same ranged request, so it adds no extra S3 calls. Unlike
LastModified, the metadata keeps its value when a report is copied to a new
folder.

**Frequent failures that need attention** lists test cases that failed in 2+
runs in the selected range, most failures first. Failing case names come from
the same 64 KB read: the `failed-list` block in stat-card reports, the
`data-jsonblob` in pytest-html reports, and failed test cards in the API smoke
reports. The beacon UI card report lists its cases after megabytes of
screenshots, so its names come from the pytest-html report in the same run
folder; each run counts once, and the **Latest report** link opens the
enhanced card report rather than the pytest-html one. That card shows **Eval score trend** instead
when the filters select only eval reports (e.g. external cs → openevals test).

**AI analysis.** Each Frequent failures row, and each failing test case in
Recent failures, has an **Analyze** button that expands a "Possible cause" panel
under it (several can be open at once). It sends Claude Sonnet 5.5 on Bedrock
(`BEDROCK_MODEL_ID`, default `global.anthropic.claude-sonnet-5-5`) three kinds
of input from the run's S3 folder, each cut down to the failing cases: the
HTML report (tracebacks where it has them), the pytest `.log` uploaded next to
it, and the failing test functions' code from `test_code/` (uploaded by the
test repo's `upload-test-code` action, as it was for that run). A run without
a log or code is still analysed; the panel says what was missing. The answer
comes back as structured JSON: a one-sentence summary, confidence, a triage
suggestion (product bug, test fix, flaky or unclear), and at most three short
points each of evidence, likely causes and next steps. Answers are cached per
set of reports. The task role needs `bedrock:InvokeModel` (terraform/iam.tf).

**Triage.** Each failing test case can be marked **Product bug**, **Test fix**
or **Flaky**, per project and env, so the mark carries over to the case's next
failures; clicking the current mark clears it. Marks are stored in the portal
database (`failure_triage`, see db.py) with who set them and when, and
everyone sees them. Only the team that owns the project (Access tab) or an
Admin can set them; the server checks this on every change. A failure nobody
has marked shows an orange **Triage ▾** button, which opens the choices; once
marked, the button shows the mark in its colour (red Product bug, amber Test
fix, grey Flaky) and the menu adds Clear. A mark clears itself once its test case passes
in its 3 newest runs after the mark was set (same project, env and test), so a
case that comes back later for a new reason shows Triage again. Only a run whose
report lists the case as **passed** counts: a case that was skipped, deselected
or not listed doesn't, and neither do unread results. Reports that name each
case's result (pytest-html, the card reports, the API smoke tables) can clear a
mark; reports that only give totals (e.g. the Studio UI and chat card reports
whose case names sit past the summary) never clear it on their own. A mark with a
linked JIRA ticket is never cleared automatically. People who can't triage
see the mark with a lock, and hovering says why (signed out, or another team's
project).

**Recent failures** lists failed *runs* (one per run folder; a run's reports,
such as a pytest-html report and its card report, are merged into one row).
Each run row says where it ran, how many of its tests failed and when ("1 of
5 tests failed · 2026-10-19 08:49 UTC"; a report without counts, such as axe,
gives its own summary), and links its report. Under it, a toggle ("2 failing
test cases · 1 of 2 triaged") folds its failing cases away: a run starts open
while any case needs triage and folded once all are triaged, and marking a
case never folds the list you are working in. Every failing test case has its
own line with its own **Triage ▾**, JIRA slot and **Analyze** button, because
triage and tickets belong to a test case and carry over to its next failures;
the line also says how often the case failed in the range. A run with several
failing cases also gets **Analyze run** (all its failing cases together,
including which share a cause); a run with one case doesn't, since it would
repeat the case's own. A run stays listed once all its cases are triaged.
A run whose report doesn't name its failing cases says so, and can only be
opened, not triaged.
A product bug shows a **Create JIRA** button. It files a Bug in the Jira project
set by `jira_project_key` (default `DPE`) with the failing case, where it ran,
how often it failed, the report link and the AI analysis if one has been run,
then saves the new key as the case's `jira_key`, which replaces the button with
a link to the ticket. Only the team that owns the project can create one; the
check is repeated on the server. Tickets are made as the portal's Jira service
account, whose email and API token live in Secrets Manager
(`jira_secret_arn`, `{"Jira_Username", "Jira_APIToken"}`) and are read at
runtime by the task role, never put in the environment. The token is rotated
every 90 days (last generated Oct 19, 2026). With `jira_secret_arn` empty the
button stays disabled. Locally, set `TDI_JIRA_SECRET_ARN`,
`TDI_JIRA_PROJECT_KEY` and `AWS_PROFILE`.

**Loading and caching.** The S3 fetch runs as a background task, so the page
stays usable while it runs: skeleton placeholders and a "Loading… reading
x / y reports" status show on first load, and Refresh keeps the current data
visible while it re-fetches. The report list is cached in memory for 5 minutes
and shared by every user and tab; only one fetch runs at a time, and anyone
arriving mid-fetch waits for it instead of starting another. Per-file
summaries are also cached by ETag, so a re-fetch only reads new or re-uploaded
files. Reading those summaries is the slow part (~12 s for ~1,700 reports;
listing the bucket takes ~2 s), so a load only reads the ones the selected
range needs: the range, the window of the same length before it (for the
banner's "vs prior" comparison), and each project/env/test folder's newest runs (for
the Overview's latest results and the Test coverage table). The rest are read
on a background thread, so a longer range is usually ready by the time it is
picked; picking it before then reads what's missing, with progress shown.
The server also loads the last 24 hours when it starts, so the first visitor
rarely waits. The table shows 50 rows per page (Previous, page numbers,
Next); charts use every report.

The cache only works across users because the container runs **one server
process** (`GRANIAN_WORKERS=1` in the Dockerfile). Reflex would otherwise start
`CPUs × 2 + 1` workers once Redis is configured, each with its own cache. Scale
with more ECS tasks, not more workers. If cold loads get too slow, the fix is
for the uploader to write status/duration into S3 metadata or an index file, so
the portal no longer has to read each report.

Reads use the standard AWS credential chain, so export the profile before
starting the server:

```bash
aws sso login --profile okta-bt-ia-devprod-cicd
export AWS_PROFILE=okta-bt-ia-devprod-cicd
export GRANIAN_WORKERS=1   # same as the container; one shared report cache
reflex run --env prod
```

With no credentials the page still loads and `/_health` stays green, but it
shows a "Could not list reports from S3" error instead of the table. The same
applies to the Docker image, which has no AWS credentials baked in.

### Performance: history and optional native execution

Performance defaults to **All time**. Its existing S3 history, filters and report
links work independently of native execution; Dashboard, Reports and GitOps keep
their own defaults. Like the Dashboard, its filter row stays under the top bar
while scrolling, a "Showing your team's projects" line appears for a User who
doesn't see every project, and someone with no team (or signed out) sees the lock
notice instead of the page. Tests are run from the **Run a load test** card below the
banner (a Dashboard-style card, not a banner button or pop-up): pick the project,
environment and load mode in one row, set the stages, and Start. The form and
the status panel are equal-height columns with **Start test** at the bottom of
the form. Only the project's team (or an Admin) sees its runner, live stats and
logs; starting, editing and resetting the form also need **Trigger jobs**. It polls
status every five seconds while the page is open and the browser tab is visible.
The status badge keeps the runner's own state names, coloured by phase: violet
while it is accepted, preparing or waiting, cyan when spawning, blue when running,
orange when stopping or finalizing, then green (completed), gray (stopped) or red
(failed or cancelled).

Each report is served by the portal (`/reports/performance/<project>/<run>.html`),
in the history table's preview and in a new tab, with the same team check every
time. Locust writes its report's **View in History** and **View Logs** links for
its own console; the portal rewrites just those two to
`/reports/performance/<project>/<run>/history` and
`/reports/performance/<project>/<run>/logs` (the run's saved `logs.json`, oldest
first). The history page is the portal's copy of the Locust console's run page,
drawn from the saved `results.json`: summary tiles, the stage table with
show/hide endpoint rows, the TTFT/Adjusted switch, hover tooltips, the response
breakdown per endpoint and the four charts. Its script and Locust's stylesheet
are `assets/locust/run_page.js` and `assets/locust/base.css` (copied from
`tdi-sdet-ia` `tdi_ai_testing/locust/web_ui/`; refresh them when that page
changes). Unlike the original, every value from the run record is escaped
before it reaches the page, there are no inline event handlers, and the CSP
allows only the portal's own script. Grafana and Splunk links come from the
run's saved report. `/performance/?run=<run>` still opens that run's row and
report on the tab, widening the date range if needed. The history table also has a **Logs** column with the same link. Another
team's run gives 404, and signed out gives 401, for both the report and its logs.

The header's single **Refresh** checks status, live stats and logs without
discarding form edits (it reloads configuration only when that is missing).
**Reset to defaults** restores the runner's saved settings in the form only.
The right-hand panel shows the run state, worker readiness, current-run details,
live totals (users, requests, success, p95, any low-success abort warning) and
the runner's safety settings, read-only. **Run logs** below shows the current or
last run's log lines (newest first, at most 200) with level, source and search
filters. Logs contain test queries and agent responses and are shown only to
users who can see that project. Older runners without these read-only routes
still start and stop normally; their panels say the data is unavailable.
The controls use the existing Locust engine: shared
masters on ECS, or isolated standalone engines for local dev verification (below).
They do not introduce a new load generator. Start requires the project's team and **Trigger jobs**
permission (or Admin). Through the portal, only the starter with current trigger
access or an Admin may stop a run; Admin intervention requires confirmation.
Switching project or leaving the page does not stop the run. Existing external-site operator
capabilities are not revoked by this portal policy.

A run that reaches its planned end finishes as **Completed**. The runner's
duration watchdog allows a 30-second grace beyond its maximum so a run planned
right up to the cap isn't misreported; only a genuine overrun shows as
**Stopped** ("Stopped at the runner's maximum duration").

Page URLs without a trailing slash (e.g. `/performance`) redirect relatively to
`/performance/`, so the redirect keeps the browser's scheme, host and port behind
the HTTPS ALB and the local login proxy.

Execution is optional and off by default. Configure **server-side**
`TDI_LOCUST_RUNNERS` as a JSON map, with only the projects being enabled:

```json
{
  "external_cs": {
    "url": "http://master.locust-external-cs.internal:8089",
    "secret_arn": "arn:aws:secretsmanager:us-west-2:000000000000:secret:tdi-locust-portal-external-cs-XXXXXX"
  },
  "okta_one": {
    "url": "http://master.locust-okta-one.internal:8089",
    "secret_arn": "arn:aws:secretsmanager:us-west-2:000000000000:secret:tdi-locust-portal-okta-one-XXXXXX"
  }
}
```

Replace the example ARNs with existing project-specific secrets, never with token
values. An absent map/project disables its execution controls with an explanation,
not its reports. The task role reads the raw Secrets Manager `SecretString` and
sends it as `Authorization: Bearer ...` to the native runner API. Tokens and
client cookies are never sent through the browser to a runner. `AWS_REGION`
selects the Secrets Manager region and must match the runner's setting.

**Configuration prepared, activation not performed.** Before a separately
approved rollout:

1. Securely provision **two distinct, high-entropy raw string token secrets**
   outside Terraform/state, source control, logs and shell history. These are not
   JSON objects, target-user credentials, cookie-refresh secrets, or ALB OIDC
   secrets. Use the default `aws/secretsmanager` key; a customer-managed KMS key
   needs separately reviewed `kms:Decrypt` grants/key policies before use.
2. Set portal Terraform `locust_runners` to the map above (HCL example in
   `terraform/terraform.tfvars.example`). Persist the same JSON in the portal
   repository's Actions variable **`PORTAL_LOCUST_RUNNERS`** before deploying:
   `.github/workflows/deploy.yml` passes it as `TF_VAR_locust_runners` on every
   infrastructure apply. The default is `{}`; hand-applied settings without the
   repository variable would be removed by a later CI apply. `skip_infra=true`
   cannot apply a changed map or IAM policy.
3. For **each runner stack** in `tdi-sdet-ia`, set `portal_secret_arn` to that
   project's same ARN and `portal_task_security_group_id` to this portal's
   **`task_security_group_id` output** — not its ALB or axe-runner SG. The runner
   receives `TDI_LOCUST_PORTAL_SECRET_ARN`. Both task roles get only
   `secretsmanager:GetSecretValue` on the corresponding control secret; runner
   target-cookie read/write locator lists must not contain it. Persist runner
   CI variables as described in that repo's `tdi_ai_testing/locust/SUMMARY.md`.
4. Separately validate the actual VPC associations, DNS resolution, routes,
   network ACLs and SGs from the portal task to both private masters on **8089**.
   Checked-in VPC configuration is not proof of deployed connectivity. These
   origins use private **HTTP**, not encrypted TLS: SG isolation restricts
   reachability but does not encrypt bearer-token traffic. Review/accept that
   transport boundary before activation; if encrypted transport is required,
   design it separately rather than silently using a public endpoint.
5. Deploy only with **no active run, accepted reservation, worker wait or report
   finalization**, including runs started on the external site. Runner master
   replacement is singleton **stop-first** (`desired_count=1`, healthy minimum
   `0`, maximum `100`), with an intentional availability gap. There is no HA or
   durable execution queue: a restart loses in-memory ownership/submission state.
   An uncertain start must be reconciled, never automatically resubmitted.
6. In a separately approved validation window, verify the real private
   transport, authentication failure/success and status/config reads without
   starting load. End-to-end load generation requires its own approval. No
   secret provisioning, AWS apply, deployment or live-runner calls were part of
   preparing this wiring.

**Trust boundary:** the exact portal task SG grant reaches the **entire legacy
8089 listener**, not just `/portal-api/*`. Native bearer tokens authenticate
native routes only and do not protect the legacy listener from a compromised
portal task. Treat the portal backend as a trusted service. Existing external
browser access stays behind the unchanged Okta-authenticated ALB; do not add an
unauthenticated public listener/rule, forward OIDC cookies, or expose private
runner origins as browser links.

#### Real local runners (dev smoke verification)

`scripts/local_locust_runners.py` launches **two real, idle standalone Locust
processes**. It never submits a test. This follows the framework's existing local
`tdi-locust run` path; it neither tunnels to nor controls deployed ECS masters.
Local success does not prove distributed capacity or AWS private connectivity.

Prerequisites:

- A compatible framework checkout containing the native API and
  `TDI_LOCUST_LOCAL_CONFIG_ONLY` support. Use the current framework dependencies;
  do not mix onboarding's old `tdi-ai-testing 0.2.0`/`combined` CLI with this source.
- Current AWS SSO credentials, an explicit `AWS_PROFILE` and `AWS_REGION`, and
  permissions for the dedicated control secrets, existing **dev** target secrets
  and project report buckets. Control secrets are raw strings, distinct per project.
- The portal's existing `TDI_LOCUST_RUNNERS` JSON map, but with distinct loopback
  origins (`http://127.0.0.1:18089` and `http://127.0.0.1:18090`) and the matching
  secret **ARN references**, never token values. Supply the same server-side map
  to this helper and the portal process. Reference-configuration writes require
  the appropriate local permissions; the helper does not provision secrets or
  update GitHub variables.
- Verified project assets. External CS uses
  `tdi-regression-tests-ai-agents/bot_tests/external_cs/locust/`. The available
  Okta One sample is **Dex**, under `locust-onboarding-test/_locust_okta_one/`,
  not UDP. Its query module must provide the current `send_query` interface.

From the portal repository, pass paths for your own checkouts/interpreter:

```bash
.venv/bin/python scripts/local_locust_runners.py \
  --framework-source "$FRAMEWORK_SOURCE" \
  --runner-python "$RUNNER_PYTHON" \
  --external-cs-profile "$EXTERNAL_CS_PROFILE" \
  --okta-one-profile "$OKTA_ONE_PROFILE"
```

The helper derives private **dev-only** profiles before engine initialization,
without changing the source YAML. In particular, it replaces the Okta One sample's
UAT base authentication with its explicit dev environment overrides before the
cookie refresher can start. Existing dev authentication may log in and refresh
its dev `SESSION_COOKIE` secret even before a load test starts; obtain approval
for that normal behavior. Never launch the original mixed dev/UAT profile blindly.

Derived defaults and caps are one user, spawn rate 1, 30 seconds, stress mode,
One-shot off and one standalone worker. IP-spoofing and Slack notifications are
disabled. Clean per-project working directories and a restricted child environment
prevent inherited auto-start/auth/dotenv overrides. `PYTHON_DOTENV_DISABLED=1`
and `AUTH_CACHE_FILE=/dev/null` prevent dotenv replacement and persistent cookie
cache files. An empty report bucket is **not** a substitute for local isolation:
schema defaults can repopulate it.

`TDI_LOCUST_LOCAL_CONFIG_ONLY=1` suppresses shared S3 config/query reads, seeds
and writes while keeping **real run results and HTML report uploads** enabled.
The helper logs its child PIDs and private runtime/log directory. It refuses
occupied ports and never kills an existing listener. Ctrl+C stops only its own
children after authenticated status confirms all runs are idle or terminal;
active runs/report finalization and unknown status prevent automatic shutdown.

Restart the portal with that same loopback map using the existing local-login
settings and `reflex run --env prod --single-port --frontend-port 3100`. Keep the
login proxy on 3200 unchanged and open `http://localhost:3200/performance`.
Verify dev configuration/readiness before starting approved load. Switching
project or leaving the page does not stop a run; an uncertain Start must be reconciled, not repeated.
Real runs appear under their run IDs in the existing S3 history/report viewer.

**Later manual dev rollout:** first merge/release the native-capable framework,
select an explicit compatible package version in the runner caller, perform the
idle-gated runner infrastructure deployment, then merge/manually deploy the
portal with infrastructure enabled. The shared workflow rejects installed
packages missing native API/Terraform support when native control is configured.
That guard only takes effect after its normal merge. Keep the canonical private
Cloud Map origins—not loopback—in deployed Actions variables. Neither this helper
nor a portal-only merge deploys or activates the shared masters. Do not add a
push-to-main deployment trigger or enable a disabled caller workflow.

### Metrics tab

**Insights → Metrics** (`/metrics`) shows how a project's services are doing on
the platform EKS clusters, from the metrics they already send to Grafana Cloud
(`oktatdi.grafana.net`, via the k8s-monitoring chart in
`bt-devprod-ai-platform-internal`). Pick a project, an environment
(DEV/UAT/PROD → `platform-pipeline-eks-cluster-{env}`) and a time range with
controls like Grafana's: the range button opens its quick ranges (last 5
minutes to last 7 days), « and » move the window back and forward by half its
length (» stops at now, where it follows the clock again), and zoom out widens
it to the next range around the same middle. A moved window is labelled with
its own times (UTC). Each chart has one line per service, so a rollout doesn't
add new lines; the six highest are drawn and the tables list them all. Five
tabs, as in Grafana's namespace view (switching tabs doesn't query again):

- **Overview**: headline numbers across the services (requests per second,
  the 5xx share of all requests, the slowest p95, CPU in use of requests,
  memory in use of limits, restarts, OOM-killed pods and autoscalers at their
  max, in red when worth a look), with the requests and CPU charts.
- **Traffic**: requests per second, 5xx error rate and p95 latency per service,
  counted at each service's Istio sidecar (`istio_requests_total`,
  `istio_request_duration_milliseconds_bucket`, `reporter="destination"` so a
  request isn't counted twice). The table adds p50 and p99.
- **CPU**: CPU and CPU throttled % per container, and the latest values against
  the CPU request (running pods only).
- **Memory**: memory per container against its limit, with restarts over the
  range and pods whose last stop was an OOM kill.
- **Scaling**: replicas per HorizontalPodAutoscaler over the range, and the
  latest count against its min and max ("At max" means more load queues
  instead of adding pods).

**Open in Grafana**, beside the tabs, opens the project's namespace in
Grafana's Kubernetes app (`grafana.k8s_app_url`) on the same cluster and time
range, at the tab's page there: Overview, CPU and Memory at theirs, Traffic at
Network, Scaling at the overview. It needs a Grafana login.

Projects map to namespaces in `grafana.NAMESPACES` (`okta_one` → `okta-one`,
`okta_one_studio` → `okta-one-studio`, `okta_one_udp` → `udp-rag`, from the
platform's `products.yaml`). External CS runs on the external clusters and
isn't covered yet. Access follows the Dashboard: a User sees their teams'
projects, an Admin all of them, re-checked in every handler.

The portal reads Grafana with a read-only (`metrics:read`) Grafana Cloud
access-policy token in one Secrets Manager secret (`grafana_secret_arn`, set
from the `PORTAL_GRAFANA_SECRET_ARN` repository variable on deploy):

```json
{"prometheus_url": "https://prometheus-prod-36-prod-us-west-0.grafana.net/api/prom",
 "user": "<Prometheus instance ID>", "token": "glc_..."}
```

With it empty the tab says it isn't set up. Locally, set
`TDI_GRAFANA_SECRET_ARN` and `AWS_PROFILE`. The PromQL is in
`grafana.queries()` (about 15 queries per load, run in parallel): Istio's
request metrics filtered on `destination_workload_namespace`; cAdvisor's CPU,
memory and CFS throttling and kube-state-metrics' requests, limits, restarts,
last-terminated reason and HPA replicas, filtered on `cluster` and `namespace`.

### Overview tab

The landing page (the tab the portal opens on). How to reach the team
(#tdi-devprod-support), who the team is and its mission, the projects it
handles with each one's latest Dashboard result, what the team owns (and what
it doesn't), what we offer, how to work with us, the team members and their
titles, the Slack channels, the roadmap and a short list of recent updates.

All of it lives in `overview_content.py` (plain data, like the Onboarding
content); `validate()` runs at import. Its offer cards open their step on the
Onboarding tab, clearing a path that would hide it and expanding the card. The
latest result per project is `ReportsState.latest_by_project`, read from the
Dashboard's already-loaded list, so the tab makes no S3 call of its own. Tab
switches go through `NavState.set_active_tab`, as a nav click does.

The team is reached through one channel, #tdi-devprod-support
(`onboarding_content.SUPPORT_CHANNEL`): a banner under the hero, the hero's
"Talk to us on Slack" button, a line under Meet the team, the top of Channels,
and Onboarding's Get help links. Team cards show a name and title only, with no
individual Slack links. To add someone, append to `TEAM`. Recent updates
(`UPDATES`) are edited by hand when something ships.

### Onboarding tab

A self-service guide: access (AWS form BTI-1079, SSO, JFrog), running tests
locally, finding reports, GitHub Actions, publishing the GitOps Deployment test image
(existing or new suite), and debugging with Grafana/Splunk. A path picker
("Start a project", "Run tests", …) shows only the steps for that task.

What changes most often lives in `onboarding_content.py`: links, AWS/ECR
constants, bots and their Slack channels, envs, the steps and paths, the
command blocks (`COMMANDS`, `RUN_COMMANDS`) and the tables (categories,
orchestrators, FAQ). Updating any of those needs no UI change. The
explanatory sentences inside each step are still written in
`pages/onboarding.py`, next to the layout they describe, so rewording a step's
prose does mean editing the page.

**Troubleshoot with AI** (bottom of the guide): pick a project and env, say
what's wrong, optionally paste the error or log. `tdi_portal/troubleshoot.py`
sends it to Claude on Bedrock (the same model and IAM grant as the Dashboard's
AI analysis) with the project knowledge built from `onboarding_content.py`
(accounts, secret names, bucket layout, orchestrators, run commands, Docker/ECR,
Grafana, and every Common problem), and shows likely causes, steps, commands
and whether the team needs to act. Signed-in only, with a daily allowance per
person (UTC day, counted in the `ai_questions` table so a reload or another
tab can't reset it): **10** for a User not yet in any team, **20** for a User
in a team, **50** for Admins (`TDI_AI_PER_DAY_NEW` / `_USER` / `_ADMIN`). The
card shows how many are left; a failed model call doesn't use one. Also one
question per session every few seconds; answers are cached in-process. Below it, **Common problems**
(`FAQ_GROUPS`) lists fixes that apply to every project, grouped by area.

To add a bot, append it to `BOTS`: the `.env`, report, Slack and ECR builders
pick it up. `validate()` runs at import, so a step referenced by a path that
doesn't exist fails the app at startup rather than rendering an empty card.

Envs: tests run and gates are built for `ENVS` (dev, uat), where the per-env
secrets exist. The reports picker also offers prod (`REPORT_ENVS`), since prod
reports exist and the Dashboard filters on them. Envs are shown upper case, as
on the Dashboard; the values stay lowercase because they are S3 folder names
and `TEST_ENV` values.

"Open Dashboard" applies the chosen project and env through the Dashboard's
own filter handlers, so its dependent dropdowns reset exactly as a click would,
and it resets the test filter to All tests (the Dashboard keeps it across
project changes).
Each step card collapses: marking a step done collapses it so the next one is
in view, the chevron opens or closes any card, "Collapse all steps" in the
sidebar does every visible step, and jumping to a step from the sidebar opens
it. Ticked and collapsed steps are kept in the browser's localStorage
(`tdi_onboarding_done`, `tdi_onboarding_collapsed`); nothing is stored
server-side.

"Start a project" says to request the repo in Terminus (repos can't be created
directly in GitHub), then copy the onboarding template's files into it.

### GitOps tab

Formerly "GitHub Actions"; it also replaces the Workflows tab. **Run
workflows** in the header lists the workflows of your teams' projects that can
be started by hand; picking one opens the run form (branch, inputs, presets,
confirmation), and the run shows under "Runs you started".

**Load time.** The runs are read from GitHub once per server process and shared:
at server start (`warm_github`), so the first visitor doesn't wait; after
that, an old cache is shown at once and refreshed in the background
(stale-while-revalidate), and Refresh still reads now. Pages are 50 runs
(GitHub's runs JSON is ~14 KB each, so 100-run pages are slow), fetched in
parallel. A finished run's job summary is read from GitHub once and kept in
the portal database (`run_jobs`), so a restart or deploy doesn't re-read
~900 runs' jobs (a minute of calls and a large part of the hourly quota).

Per-project CI health for the test repo's workflows: success rate, time to fix
a red pipeline, run time, queue wait, CI minutes, daily runs, triggers, slowest
jobs and failing workflows, plus a list of every workflow. Each workflow links
to its page on GitHub, and each run mark links to that run. Runs can be
started from the tab by users with the "Trigger jobs" permission.

**Data: live through the portal's GitHub App** (`tdi_portal/github_actions.py`).
The tab uses `tdi-devprod-portal-gh-app` (`TDI_GITHUB_APP_SECRET_ARN`, the
`github_app_secret_arn` Terraform variable): `github_app.installation_token()` mints and refreshes a
1-hour installation token, and every call uses it. There's no S3 snapshot or
scheduled job any more. The App is installed on
`atko-bt/tdi-regression-tests-ai-agents` only, with:

| Permission | Status | Used for |
|---|---|---|
| Actions: write | granted | reading runs and jobs, starting runs |
| Metadata: read | granted | the repo's default branch |
| Contents: read | **requested** (open task with the GitHub admins) | reading workflow files: triggers, schedules and dispatch inputs |

Until Contents: read is granted, the tab says so in a note. Triggers and
schedules come from the events the runs show, every tracked workflow gets a
Run button, and a run starts with the workflow's **default inputs**: the form
says so, sends no inputs, and GitHub fills in the defaults. To pick inputs
until then, use "Run on GitHub". Once it's granted, no code change is needed:
the next hourly re-read finds the files, and the form shows each workflow's
real inputs. The tab detects this with one call: a 403 or 404 on the first
workflow file skips the rest.

Locally without the App secret, `GITHUB_TOKEN` or your `gh` login is used
instead (your own permissions apply), and the badge says "Live · your GitHub
login". With neither, the tab says "GitHub isn't connected" and how to fix it.

Runs are shared by every user, like the S3 reports, and load the first time
the tab is opened, not on page load. 60 days are fetched so each range (24h, 7,
30 days) has a full previous period to compare against. Job details for
completed runs are cached for the life of the process, and the first
rate-limit response stops further job reads.

**Keeping it current (polling).** While the tab is open and the browser tab is
visible, the page polls about once a minute (`POLL_SECONDS`); it pauses while
the browser tab is hidden and stops when you switch to another portal tab.
Each poll (`github_actions.poll`) reads only the newest page of runs, sends the
ETag of the last answer, and merges what changed into the shared cache, so a
queued run turns into running and then passed/failed in place. When nothing
changed GitHub answers 304 Not Modified, which doesn't count against the rate
limit. Polls within a minute of each other (several people, several tabs)
share one call. A full re-read happens at most hourly (`FULL_REFRESH_SECONDS`),
to catch older runs that changed, or on Refresh. A failed poll keeps the data
on screen with the error, and the next poll tries again.

Measured on the real repo: a cold full read is ~675 calls once (mostly job
details), then each poll is one call. That's about 60 calls an hour per server
while anyone has the tab open, against the App's 15,000 an hour.

Metrics live in `github_metrics.py` (pure functions, no Reflex). "Time to fix
red" counts a run of consecutive failures once, from its first failure to the
next success. Cancelled and in-progress runs are left out of success rates.
Workflows are mapped to projects in `WORKFLOW_PROJECTS`; one not listed there
(PR checks, Copilot, Dependabot) is ignored.

How the numbers are scoped:

- **Range** is rolling (now − 24h / 7 / 30 days), stated on the page ("Runs
  since Sep 13 13:20 UTC"). The charts draw every UTC day or hour the range
  touches, including the partial first one, so bar totals equal the run count.
  GitHub's own date filter counts whole days, so it can differ by a run or two.
- **Branch**: health counts the repo's default branch (`main`) by default; the
  "All branches" toggle adds feature-branch, push and PR runs. The page says
  how many runs that hides.
- **Scheduled / Manual** comes from each workflow file's real `on:` triggers
  (read from the default branch, with the cron shown as "Daily 02:00 UTC"),
  not from which events happened to run.
- **Last run** is the newest run in the selected range; a workflow with none
  says "None in range · last 33d ago".
- **vs previous** compares only when both periods have at least 5 runs, and
  otherwise says why ("too few runs to compare", "no history for the previous
  period yet").

After a restart, a live fetch shows runs in a few seconds and reads job
details (~600 calls, ~50 s) in the background; a note says so, and queue
wait, CI minutes, slowest jobs, stage health and failed-job names fill in
when it's done. Workflow files and the default branch are re-read hourly.

**Starting runs.** Each workflow with a `workflow_dispatch` trigger has a
**Run** button. It opens a form with the branch and that workflow's real inputs
(choices, booleans, text, required flags, descriptions; only once Contents:
read is granted), plus the equivalent `gh workflow run` command and a "Run on
GitHub" link. "Start run" dispatches through the GitHub App, then opens the
new run on GitHub.

- **Who:** only users with the "Trigger jobs" permission (Access tab). The
  form says so to anyone else, and `start_run` checks it again on the server,
  so the button isn't the control.
- **Off switch:** `GITHUB_ACTIONS_DISPATCH=0` turns starting runs off.

`github_actions.validate_dispatch` only sends inputs the workflow declares,
requires the required ones, keeps choices to their options (resolving
prefix-style defaults such as `pii_masking` to the matching option) and sends
booleans as `true`/`false`; `dispatch` refuses untracked workflows and odd
branch names, and reports 403/422 in plain words. The input parser is checked
against a real YAML parse of every workflow in the test repo.

Also on the tab: **Recent failures** (newest first, the job that failed, who
ran it, a link to the run) and **Stage health** (pass rate per job, so an
orchestrator's breaking stage is visible). Run marks have a 14×26 hit area,
an accessible name, and a shape cue for failures; the project tabs follow the
WAI-ARIA tabs pattern (arrow keys, Home/End).

Local:

```bash
# Same as ECS: the GitHub App, with an AWS profile that can read its secret
TDI_GITHUB_APP_SECRET_ARN=<arn> AWS_PROFILE=okta-bt-ia-devprod-cicd reflex run --env prod
# Without the App secret: your own gh login
gh auth login && reflex run --env prod
```

### Accessibility tab

Ad-hoc axe-core scans in headless Chromium (`tdi_portal/axe_scan.py`), run by
the **axe runners**, never in the portal's own container. This is the same engine as the CI accessibility suite
(`axe-playwright-python`). Pick a project to load its standard pages (Okta One
uses the CI suite's Login, Landing and Chat With Messages), or add any https
URL, internal sites included. Then start the scan and follow it live. The results can be read
by rule or by page, and the report downloads as **HTML** (the CI report's
layout), **CSV** (one row per failing element) or **raw axe JSON**.

- **Runners:** the portal checks the request and queues it in Postgres
  (`axe_jobs`, `axe_store.py`). Each axe runner (`tdi_portal/axe_runner.py`,
  `Dockerfile.axe-runner`, its own ECS service in `terraform/axe_runner.tf`)
  claims one job at a time (`FOR UPDATE SKIP LOCKED`), writes its progress back
  every second and saves the report. The tab follows the job row, so a reload or
  a second portal task picks the scan up again. With every runner busy, the scan
  waits ("Waiting for a runner · 2 scans ahead"). A runner that dies mid-scan
  stops heartbeating, and another runner (idle or busy) fails that job within
  `TDI_AXE_STALE_AFTER_S` (120 s). While a runner holds a scan it turns on ECS
  task scale-in protection, so deploys and scale-downs wait for the scan to be
  saved rather than stopping the task part-way.
- **Scaling:** scans at once = runner tasks = `axe_runner_count` (repository
  variable `AXE_RUNNER_COUNT`, default 3; up to 10). To change it right away:
  `terraform output scale_axe_runners_command`. Each runner is 1 vCPU / 2 GB.
- **Sign-in:** the scan signs in as the project's test user, read from Secrets
  Manager (`Okta_One_<ENV>_Credentials`, `Okta_One_Studio_<ENV>_Credentials`;
  override with `TDI_AXE_SECRET_<PROJECT>_<ENV>`). The password is used only by
  the scan.
- **Credentials: test accounts only, never prod.** Anything that needs a login
  (the project's test user, or a pasted session cookie) runs only in **dev and
  uat**. Prod is public pages only, for every project, and that's enforced on
  the server, not just hidden in the form. *Do not use personal or
  administrative accounts. Use only a dedicated, low-privilege test account
  created for automated scanning.* A personal or admin session token in a scan
  is a security risk the portal doesn't take on: no test account for a site
  means scanning its public pages.
- **Access:** running a scan needs the **Run accessibility scans** permission,
  which an Admin grants per person on the Access tab (Admins hold it). Without
  it the tab is read-only: the scans you may see and their reports. Signing in
  as a project's test user, and seeing that project's scans, also needs that
  team (Admins see everything). All checked on the server.
- **Limits:** one queued or running scan per person, `TDI_AXE_MAX_QUEUED`
  (default 20) waiting overall, and up to 10 pages per scan. Any `https://` site can be
  scanned, internal ones included: the people with the scan permission are
  trusted to point it at the right thing. Set `TDI_AXE_ALLOWED_HOSTS`
  (comma-separated domains) to limit scans to those hosts again.
- **Outbound policy in the browser:** every request a scan makes, each redirect
  hop included, is checked before it's sent (Chromium's request interception,
  `guard_page` in `axe_scan.py`). It must be https, and the name must not
  resolve to loopback, link-local (the metadata and ECS credential endpoints),
  unspecified, multicast or reserved addresses, or to `TDI_AXE_BLOCKED_NETWORKS`:
  that part holds with or without a host list, so a scan can never reach the
  runner's own credentials. With `TDI_AXE_ALLOWED_HOSTS` set, pages must also be
  on those hosts and scripts/styles on those or `TDI_AXE_SUBRESOURCE_HOSTS`
  (default `oktacdn.com`). VPN-internal ranges stay
  reachable because the bots live there. DNS rebinding between the check and
  Chromium's own lookup isn't covered; on ECS the security group egress is the
  backstop. The Studio sign-in client applies the same policy to each hop.
- **Saved:** every scan is stored in the `axe_scans` table (`axe_store.py`), so
  its report can be downloaded again. "Compare with last scan" reports fixed,
  new and still-open elements against the previous scan of the same project and
  environment.
- **Pages behind their own login**: under Sign-in, "Use a session cookie" takes
  a cookie name and value for an added page's host, **from a dedicated test
  account only** (signed in in a private window). The form shows the warning
  above and won't take a cookie until the person ticks that it's from a
  dedicated, low-privilege test account, not their own or an admin's; the
  tick is checked again on the server and saved with the scan. Refused: any
  cookie in prod, and a cookie for a known production host (`one.atko.ai`,
  `studio.one.atko.ai`) whatever environment is picked. It's sent
  only to that host (host-only, https), wiped from the queue row as soon as a
  runner claims the scan, and never saved with the scan or report (only the
  name and host are). The value is backend-only state, never sent back to the
  browser. A page that still redirects to another host (a login) is reported
  as "the session cookie is missing, expired…" rather than scanned. The portal
  itself isn't scanned this way: it has no test account, only people's own
  Okta sessions, and its ALB doesn't admit the runners.
- **Saved sites (Admins only):** "Manage saved sites" next to the Project list
  saves a set of URLs as its own entry in that list: a name, a base URL per
  environment (dev / uat / prod; leave out the ones it doesn't have), and up
  to 10 pages as `Name | /path`. Picking it loads its pages for the chosen
  environment, like a built-in project. Stored in the `axe_sites` table, so no
  deploy is needed. Saved sites always scan signed out (prod public pages
  only, as everywhere). Only Admins see them in the list, can scan them, and
  can open their scans; that's checked on the server, and the pages are
  rebuilt from the database at start, not taken from the browser. Deleting
  one removes it from the list; its past scans stay in history.
- **Team activity:** below the results, every scan attempt (finished, failed,
  cancelled, queued, running), newest first: who ran it, the project and
  environment, the pages (and their host for custom URLs), the standard,
  whether it signed in as the test user or used a session cookie (name only),
  how long it took, and the outcome (violations, or the error). Same
  visibility as the scans: the person's teams' projects plus their own custom
  scans. Admins get an "Audit log · everyone" view that adds everyone's
  custom-URL scans. Built from the queue (`axe_jobs`), so failed attempts show
  too.
- **Share:** the Share menu copies a link instead of a file. `?tab=accessibility&scan=<id>`
  opens that scan in the tab (history, compare); `/api/axe-report/<id>` is the HTML
  report on its own page, for Slack or Jira. Both follow the same rule as the tab:
  the person who ran it, Admins and the project's team; anyone else gets a 404.
  The report page is served with a `default-src 'none'` CSP (it's self-contained)
  and `no-store`.

Local: `playwright install chromium` once (`pip install -r requirements-runner.txt`
adds the scan's packages). Without `TDI_DB_HOST` the portal runs one runner on a
thread (`TDI_AXE_EMBEDDED_RUNNER`, on by default locally), so nothing else
needs starting. To run it as production does, set `TDI_AXE_EMBEDDED_RUNNER=0`,
point the portal and one or more `docker run tdi-axe-runner` containers at the
same Postgres (`TDI_DATABASE_URL`). Signed-in scans need the VPN for the
`*.atko.ai` hosts and an AWS profile that can read the test-user secrets. The
secrets are in `us-west-2`, in the devprod account, which `okta-bt-ia-devprod-cicd`
can read:

```bash
aws sso login --profile okta-bt-ia-devprod-cicd
AWS_PROFILE=okta-bt-ia-devprod-cicd TDI_ALLOW_UNSIGNED_DEV=1 TDI_DEV_EMAIL=<you>@okta.com \
  TDI_DEV_GROUPS=tdi-devprod-portal-admin reflex run --env prod --single-port
```

Without credentials, signed-in pages fail with `NoCredentialsError`, while public
pages and custom URLs still scan. The secrets region is the profile's region
(override with `TDI_AXE_SECRETS_REGION`).

**On ECS** the test-user secrets are read by the runners' task role
(`tdi-test-automation-portal-axe-runner-task`), by name pattern:
`axe_test_user_secret_patterns`, default `["*_Credentials"]`. Every test user is
`<Project>_<ENV>_Credentials`, so a new one is readable as soon as it's created,
with no Terraform change or deploy; the portal's own secrets don't match. The
portal's role can't read them. Who may use them is the permission and team
check above. The
portal image carries no Chromium (about 945 MB); the runner image is about 1 GB.

## Findings from the spike so far

Three things broke and needed fixing. Each will affect the real Phase 1 build
too, so they are recorded rather than just patched:

1. **Artifactory needs auth for Reflex.** A bare `pip install reflex` returns
   401 and prompts for credentials, because `~/.config/pip/pip.conf` pins
   `index-url` to `artifactory.atko.biz`. It works through `ocm shim pip` after
   `ocm auth artifactory` — the shim injects the token. `eval "$(ocm handler
   init)"` alone is *not* enough: it only prepends PATH shims, which a
   direct `.venv/bin/pip` call bypasses. Reflex resolves fine from the
   `pypi-upstream` proxy once authenticated.
2. **Okta's TLS inspection breaks container builds.** Reflex downloads `bun` to
   build the frontend, and inside a stock container that fails with
   `SSL certificate problem: self-signed certificate in certificate chain` —
   the host trusts Okta's internal root CA, the container does not. Fixed by
   running `./scripts/generate-okta-ca-bundle.sh` (exports the CAs from the
   local macOS keychain to `okta-ca-bundle.crt`, gitignored — same pattern as
   `tdi-sdet-ia/scripts/docker/import-okta-certs.sh`, regenerate per machine
   rather than commit one laptop's export) before `docker build`, and pointing
   `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE` and `NODE_EXTRA_CA_CERTS` at the
   merged bundle. The Dockerfile copies the build context to a scratch dir and
   installs the bundle only `if [ -f ... ]`, so the step is **optional**: a
   Linux CI runner — where the generator cannot run, and which sits outside the
   inspecting proxy anyway — builds fine without the file instead of failing at
   `COPY`. See the trade-off note in the Dockerfile: that `COPY .` sits above
   the dependency layer, so any file change forces a full rebuild.
   `verify-local.sh` runs the generator automatically.
3. **`reflex run --env prod` needs Node at container start.** It recompiles the
   frontend on boot, and bun's `react-router build` shells out to `node`.
   Without it the container exits 127 *before binding port 3000*, so an ALB
   health check would never pass — it would look like an infra problem. Debian
   slim ships Node 20 and Reflex warns it wants ≥ 22; the build and runtime
   checks pass with Node 20. Revisit/pin Node 22+ when stabilising the Phase 1
   image, rather than adding another package source during this spike.

Confirmed working as documented: `reflex run --env prod` serves the static
frontend and the backend (event websocket, `/ping`, `/_upload`, `/_health`)
from a **single port 3000** — the property that lets this fit a one-container
Fargate task.

## Layout

```
tdi_portal/tdi_portal.py   app shell: top bar, tab switching, /api/report route
tdi_portal/nav.py          NavState: the active top-level tab, shared by every page
tdi_portal/pages/overview.py    Overview tab: the landing page (UI + OverviewState)
tdi_portal/overview_content.py  Overview text: team, offers, roadmap, updates (plain data)
tdi_portal/pages/dashboard.py   Dashboard tab: reports, trends, viewer (UI + state)
tdi_portal/pages/metrics.py     Metrics tab: traffic, resources, scaling per project (UI + MetricsState)
tdi_portal/grafana.py      Grafana Cloud (Prometheus API) queries for the Metrics tab (no Reflex)
tdi_portal/pages/onboarding.py  Onboarding tab: the guide's UI + OnboardingState, TroubleshootState
tdi_portal/troubleshoot.py   AI troubleshooting from project knowledge (Bedrock, no Reflex)
tdi_portal/onboarding_content.py  Onboarding text, links, commands, bots (plain data)
tdi_portal/pages/github_actions.py  GitOps tab: run workflows, CI health per project (UI + state)
tdi_portal/github_actions.py   GitHub runs and dispatch via the GitHub App, shared cache (no Reflex)
tdi_portal/github_metrics.py   CI metrics over those runs (pure functions)
tdi_portal/pages/accessibility.py  Accessibility tab: run axe scans, results, downloads (UI + AxeState)
tdi_portal/axe_scan.py     axe-core scans in headless Chromium, summaries, HTML/CSV/JSON reports (no Reflex)
tdi_portal/axe_store.py    saved scans (axe_scans) and the runner queue (axe_jobs)
tdi_portal/axe_runner.py   axe runner: claims queued scans and runs them (own ECS service, no Reflex)
tdi_portal/styles.py       CSS shared by more than one tab (hero, cards, colour classes)
tdi_portal/s3_reports.py   S3 listing + presigned URLs (plain boto3, no Reflex)
rxconfig.py                Reflex config
Dockerfile                 single-container, single-port, port 3000
Dockerfile.axe-runner      the axe runner image (Chromium, no Reflex, no port)
scripts/generate-okta-ca-bundle.sh  regenerates okta-ca-bundle.crt (gitignored)
verify-local.sh            local verification, no AWS
terraform/                 spike + Phase 1 infrastructure — NOT YET APPLIED
  terraform.tfvars.example    spike profile (copy to terraform.tfvars)
  phase1.tfvars.example       production overlay — see the table above
  redis.tf                    commented out; prerequisite for desired_count > 1
```

## Terraform (parked — nothing applied yet)

Adapted from the proven Locust module in
`tdi-sdet-ia/tdi_ai_testing/locust/terraform/`. **Reviewed and validated, but
deliberately not applied.** At spike defaults (no tfvars overrides) this is 18
resources, all named `tdi-test-automation-portal*` and tagged
`Ticket=DPE-688` so teardown is unambiguous.

What it changes from the Locust original:

| | Locust | Here | Why |
|---|---|---|---|
| Container port | 8089 | **3000** | Reflex's prod port |
| Health check | `/` | **`/_health`** | Reflex's backend health route |
| ALB idle timeout | default 60s | **300s** | 60s would cut Reflex's WebSocket |
| Stickiness | off | **on** (`lb_cookie`) | per-client WebSocket affinity |
| Tasks | master + workers | **one (scalable)** | no worker fleet, so `cloudmap.tf` dropped |
| Task IAM | `AmazonS3FullAccess` + Secrets Manager | **logs + read-only `reports_bucket` (+ SSM if Exec on)** | dashboard lists and reads one bucket; writes nothing |
| Deletion guards | `prevent_destroy`, deletion protection | **off by default, one flag away** | spike stays destroyable |
| CloudFront | `s3_cloudfront.tf` | **dropped** | serves no reports |

### Same module, two profiles

Every production-grade setting is gated by a variable with a spike-safe
default — `terraform.tfvars` alone stays cheap and disposable;
`phase1.tfvars.example` shows the production overlay:

| Variable | Spike default | Phase 1 |
|---|---|---|
| `desired_count` | `0` until image pushed, then `1` | `0` for bootstrap; set to `1` after the first image push. Scale beyond 1 only with Redis |
| `enable_autoscaling` | `false` | `false` initially; enable only with Redis |
| `enable_deletion_protection` | `false` | `true` (+ hand-edit `alb.tf`, see caveat) |
| `enable_execute_command` | `true` | `true` (reviewed once the portal is live) |
| `log_retention_days` | `7` | `30` |
| `db_multi_az` | `false` | `true` |
| `has_cert` / `oidc_secret_name` | unset | set once the ACM cert exists (Phase 2 SSO) |

**ALB access logs are deliberately deferred.** They are best-effort request
diagnostics (client IP, path, status, user-agent, trace ID), not a user-activity
audit: even with ALB OIDC enabled, they do not include the authenticated user's
email/identity. Until there is a concrete request-diagnostics need, this portal
keeps only its existing CloudWatch container logs. When user-level auditing is
required, design it after SSO so application events can record who did what.

Apply both together: `terraform apply -var-file=terraform.tfvars
-var-file=phase1.tfvars.example`. The second path above uses
`phase1.tfvars.example` directly; if you copy it to `phase1.tfvars`, use that
copy's name consistently.

### First ECS deployment: bootstrap the empty ECR repository

ECR starts empty, while the task definition points at an image in ECR. Creating
the ECS service with `desired_count > 0` before pushing the image makes the task
fail its image pull. Bootstrap in two stages:

1. Set `desired_count = 0` in the selected tfvars and apply the infrastructure.
   ECS creates an ACTIVE service but launches no tasks, so there is nothing to
   pull. The Terraform AWS provider v5.100 waiter checks service ACTIVE, one
   deployment, and `runningCount == desiredCount`; at zero, that can succeed
   without an ALB-healthy target. Keep `wait_for_steady_state = true` so an
   actual service-creation failure still fails the apply.
2. Build the image and push it to the ECR URL from `terraform output
   ecr_repository_url`. The Python install accepts an optional BuildKit secret
   `jfrog_pip_index` containing the authenticated Artifactory index URL; current
   `reflex==0.9.12` is public on PyPI so no secret is needed for this image.
3. Change `desired_count` to `1`, set `image_tag` to the pushed immutable tag
   (prefer a commit SHA over `latest`), and apply again. ECS starts the task,
   pulls the existing image, registers it with the target group, and Terraform
   waits for the service to become stable.

For later releases, push a new unique image tag first, then update `image_tag`
and apply. Do not depend on overwriting `latest` and reapplying the same task
definition — ECS may see no task-definition change and leave the old tasks
running.

## Not done yet

- **Terraform apply** — plan reviewed, parked pending sign-off.
- **Deploy pipeline** (`.github/workflows/`) — the `AWS_CONFIG_DATA` secret is
  in place; the workflow itself is not written yet.
- **The actual decision** on Reflex vs React+FastAPI. Steps 1–2 passed, but the
  load-bearing checks — ALB health check green, WebSocket surviving the idle
  timeout, VPN on/off gating — all require the deploy. Nothing is proven about
  Reflex behind a real ALB yet.
