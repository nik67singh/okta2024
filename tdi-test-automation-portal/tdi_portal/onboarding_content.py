"""Onboarding guide content: paths, steps, bots and links. Plain data, no Reflex.

Kept apart from pages/onboarding.py the way s3_reports.py is kept apart from the
dashboard: editing the guide (a link, a command, a channel) never touches UI code.
validate() runs at import: a step referenced by a path that doesn't exist, a bot
missing a field (id, secret, slack, color) or a duplicate bot/path/step id fails the app at
startup instead of rendering a blank card or raising once someone picks it.
pages/onboarding.py additionally checks every step has a builder.
"""

REPO = "atko-bt/tdi-regression-tests-ai-agents"
REPO_URL = f"https://github.com/{REPO}"
FRAMEWORK_URL = "https://github.com/atko-bt/tdi-sdet-ia"
TEMPLATE_REPO = "atko-bt/tdi-devprod-automation-onboarding"
PUBLISH_WORKFLOW = "build-and-publish-image.yml"
PUBLISH_WORKFLOW_URL = f"{REPO_URL}/actions/workflows/{PUBLISH_WORKFLOW}"

AWS_ACCOUNT = "020125249763"
AWS_PROFILE = "okta-bt-ia-devprod-cicd"
AWS_REGION = "us-west-2"
ECR_REGISTRY = f"{AWS_ACCOUNT}.dkr.ecr.{AWS_REGION}.amazonaws.com"
ECR_NAMESPACE = "tdi-regression-tests-ai-agents"
REPORT_BUCKET = "tdi-ai-regression-tests"

AWS_ACCESS_FORM = "https://oktainc.atlassian.net/jira/core/projects/BTI/form/1079"
AWS_ACCESS_GUIDE = (
    "https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/807835072/"
    "BT+AWS+-+Account+Access+or+New+Account+Requests"
)
JFROG_GUIDE = (
    "https://oktainc.atlassian.net/wiki/spaces/~712020568f4bb943304ee19c5a123ae40922f8/"
    "pages/1037075137/Pulling+tdi-ai-testing+from+TDI+Artifactory+JFrog+Local+Setup"
)
GRAFANA_URL = "https://oktatdi.grafana.net/dashboards"
SLACK_ARCHIVE = "https://okta.enterprise.slack.com/archives/"
# The team's common channel for questions, intake and access problems.
SUPPORT_CHANNEL = {"name": "#tdi-devprod-support", "id": "C0C934BB5TP"}
SUPPORT_URL = SLACK_ARCHIVE + SUPPORT_CHANNEL["id"]

# Where tests are run and new checks are built: the per-env secrets and the GitOps Deployment
# gate only exist for dev and uat. Reports are viewable for prod too (e.g. the
# External CS prod chat smoke), matching the Dashboard's DEV/UAT/PROD.
ENVS = ["dev", "uat"]
REPORT_ENVS = ["dev", "uat", "prod"]

# One entry per bot under test. "id" is the S3 project folder the Dashboard
# filters on, so "Open Dashboard" lands on a filter that exists. No display
# label here: the page uses the Dashboard's PROJECT_LABELS so the two always
# agree. "slack" is the reports channel ID; Okta One and Studio share one, and
# the help links are built from these, so a channel lives in one place only.
BOTS = [
    {"id": "okta_one", "secret": "Okta_One", "slack": "C0ATV65UZV1", "color": "blue"},
    {"id": "okta_one_studio", "secret": "Okta_One_Studio", "slack": "C0ATV65UZV1", "color": "violet"},
    {"id": "okta_one_udp", "secret": "Okta_One_UDP", "slack": "C0C2BBPG8SX", "color": "teal"},
    {"id": "external_cs", "secret": "External_CS", "slack": "C0BTC6EMAR3", "color": "pink"},
]
BOT_FIELDS = ("id", "secret", "slack", "color")
BOT_IDS = [b["id"] for b in BOTS]

# Paths filter the steps; a step belongs to every path listed in its "paths".
# "order" overrides page order where a task is done in a different sequence.
PATHS = [
    {"id": "new", "label": "Start a project", "desc": "New team or bot, from intake to the first GitOps Deployment check", "icon": "folder-plus", "color": "blue"},
    {"id": "run", "label": "Run tests", "desc": "Run suites locally or in GitHub Actions", "icon": "terminal", "color": "violet"},
    {"id": "view", "label": "View results", "desc": "Find reports on the Dashboard and in Slack", "icon": "chart-column", "color": "teal"},
    {"id": "ship", "label": "Ship to GitOps Deployment", "desc": "Build and publish the post-deploy test image", "icon": "package", "color": "amber"},
    {
        "id": "debug",
        "label": "Debug failures",
        "desc": "Read the report, check Grafana and Splunk, then rerun locally",
        "icon": "activity",
        "color": "pink",
        "order": ["reports", "observe", "local"],
    },
]

STEPS = [
    {"id": "start", "title": "Start a new project", "nav": "Start a project", "icon": "folder-plus", "color": "blue", "time": "Day 1",
     "desc": "Begin writing tests as soon as development starts, without waiting for QA to automate manual scripts.",
     "paths": ["new"]},
    {"id": "access", "title": "Get access", "nav": "Get access", "icon": "cloud", "color": "indigo", "time": "~1 day approval",
     "desc": "AWS for secrets, reports and images. JFrog for the framework package. GitHub for running workflows.",
     "paths": ["new", "run", "view", "ship"]},
    {"id": "local", "title": "Run tests locally", "nav": "Run tests locally", "icon": "terminal", "color": "violet", "time": "~15 min",
     "desc": "Install the framework, choose your bot's secret and run any suite with pytest.",
     "paths": ["new", "run", "debug"]},
    {"id": "reports", "title": "Find your reports", "nav": "Find your reports", "icon": "chart-column", "color": "teal", "time": "~2 min",
     "desc": "Every CI and GitOps Deployment run uploads its report to S3. It shows up on the Dashboard, and Slack gets a message with signed links.",
     "paths": ["run", "view", "debug"]},
    {"id": "ci", "title": "Run in GitHub Actions", "nav": "Run in CI", "icon": "play", "color": "green", "time": "~5 min",
     "desc": "Every suite can be run on demand. The orchestrators run nightly and post one combined Slack summary.",
     "paths": ["new", "run"]},
    {"id": "ecr", "title": "Publish the test image for GitOps Deployment", "nav": "GitOps Deployment", "icon": "package", "color": "amber", "time": "~10 min",
     "desc": "Each bot has its own image in ECR. GitOps Deployment runs it after every deploy and reports the result.",
     "paths": ["new", "ship"]},
    {"id": "observe", "title": "Debug with Grafana & Splunk", "nav": "Debug with logs", "icon": "activity", "color": "pink", "time": "~5 min",
     "desc": "A report shows what failed. Grafana shows whether the environment was healthy, and Splunk shows the backend error.",
     "paths": ["debug"]},
]
STEP_IDS = [s["id"] for s in STEPS]

# The guide itself, not the team (the Overview's stats are about the team).
HERO_STATS = [
    {"value": str(len(STEPS)), "label": "setup steps", "icon": "list-checks", "color": "blue"},
    {"value": str(len(PATHS)), "label": "paths to pick from", "icon": "route", "color": "violet"},
    {"value": "Day 1", "label": "first test run", "icon": "rocket", "color": "teal"},
    {"value": "AI", "label": "troubleshooter for errors", "icon": "bot", "color": "amber"},
]

# Non-Slack help links. The Slack report channels are added by the page, one
# per distinct BOTS["slack"], labelled with the bots that share it.
HELP_LINKS = [
    {"label": SUPPORT_CHANNEL["name"], "href": SUPPORT_URL, "icon": "life-buoy", "color": "plum"},
    {"label": "Request AWS access", "href": AWS_ACCESS_FORM, "icon": "key-round", "color": "amber"},
    {"label": "Regression tests repo", "href": REPO_URL, "icon": "git-branch", "color": "violet"},
    {"label": "Framework (tdi-sdet-ia)", "href": FRAMEWORK_URL, "icon": "layers", "color": "indigo"},
]

TEST_CATEGORIES = [
    ("pr_gate_test", "Tests that run only in the GitOps Deployment post-deploy check"),
    ("smoke_test", "Small, fast sets in GitHub Actions"),
    ("ui_test", "Playwright UI tests"),
    ("security_test", "Security and jailbreak probes"),
    ("openevals_test", "LangSmith OpenEvals with a dataset"),
]

# Fixed command blocks shown by the guide. The interactive ones (.env, ECR,
# new-suite scaffold) are built from BOTS and the constants above, in the page state.
COMMANDS = {
    # Terminus creates the GitHub repo empty; the template's files are copied in.
    "template": (
        "git clone https://github.com/atko-bt/<project>-regression-tests.git\n"
        "cd <project>-regression-tests\n"
        f"git clone --depth 1 https://github.com/{TEMPLATE_REPO}.git /tmp/tdi-template\n"
        "rsync -a --exclude .git /tmp/tdi-template/ . && rm -rf /tmp/tdi-template\n"
        'git add . && git commit -m "Start from the TDI onboarding template"\n'
        "git push -u origin main"
    ),
    "aws_sso": (
        f"aws sso login --profile {AWS_PROFILE}\n"
        f"aws sts get-caller-identity --profile {AWS_PROFILE}   # expect {AWS_ACCOUNT}"
    ),
    "jfrog": 'ocm auth artifactory\neval "$(ocm handler init)"',
    "clone": (
        f"git clone {REPO_URL}.git\ncd {REPO.split('/')[1]}\n"
        "python3 -m venv .venv && source .venv/bin/activate\n"
        "pip install -r requirements.txt     # installs tdi-ai-testing from JFrog\n"
        "playwright install chromium"
    ),
    "env_copy": "cp config/.env.example config/.env   # then paste the values above",
    "local_reports": (
        "open reports/okta_one_p0_ui_report.html        # P0 UI smoke (screenshots embedded)\n"
        "open reports/okta_one_api_smoke_report.html    # unauth API smoke"
    ),
}

# (bot id, orchestrator, schedule UTC, what it runs). The Overview tab reads
# these by bot id, so every bot in BOTS has one.
ORCHESTRATORS = [
    ("okta_one", "Okta One – Daily Regression", "02:00", "Smoke → UI suites 1–9 → Security"),
    ("okta_one_udp", "UDP – Daily Regression", "02:07", "P0 Smoke"),
    ("okta_one_studio", "Studio – Daily Regression", "02:17", "Canary + Smoke"),
    ("external_cs", "External CS – Daily Regression", "03:00", "Jailbreak, Eval, Beacon UI, Security"),
]

# (tab label, command block) for "Run a suite".
RUN_COMMANDS = [
    ("Okta One",
     "pytest bot_tests/okta_one/smoke/ -v -s                # P0 smoke\n"
     "pytest bot_tests/okta_one/ui_tests/ -m ui -v -s       # UI suites 1–9\n"
     "pytest bot_tests/okta_one/servicenow_tests/hr/ -v -s\n"
     "pytest bot_tests/okta_one/integration/ -v -s\n"
     "pytest bot_tests/okta_one/security/ -v -s"),
    ("Studio",
     "pytest bot_tests/okta_one_studio/ui_tests/ -v -s\n"
     "pytest bot_tests/okta_one_studio/ -m canary -v -s     # hourly canary set"),
    ("UDP", "pytest bot_tests/okta_one_udp/smoke/ -v -s"),
    ("External CS", "pytest bot_tests/external_cs/regression/ -v -s"),
    ("By marker",
     "pytest -m p0 -v                       # must pass for promotion\n"
     'pytest -m "smoke and not slow" -v\n'
     'pytest -m "security or hallucination" -v'),
    ("GitOps Deployment", "TEST_ENV=uat python bot_tests/okta_one/run_argo_pipeline_tests.py"),
]

GRAFANA_FOLDERS = [
    ("AI Platform", "Okta One tests fail: check API 5xx and latency", True),
    ("CS External AI Agent", "External CS failures or eval scores drop", False),
    ("Synthetics · integrations-kubernetes", "Deciding between a real bug and an environment flake", False),
]

# Common problems, valid for every project (bot). Grouped by area; each fix
# uses only names and commands this guide documents. The page groups them by
# the first item; the AI troubleshooter also gets all of them as known fixes.
FAQ_GROUP_STYLE = {
    "Access and credentials": ("key-round", "amber"),
    "Running tests locally": ("terminal", "violet"),
    "Reports and the Dashboard": ("chart-column", "teal"),
    "Docker, ECR and GitOps Deployment": ("package", "blue"),
}
FAQ_GROUPS = [
    ("Access and credentials", [
        ("Token has expired / NoCredentialsError / Unable to locate credentials",
         f"Your AWS SSO session ended. Run aws sso login --profile {AWS_PROFILE}, then check with "
         f"aws sts get-caller-identity --profile {AWS_PROFILE} (it should show account {AWS_ACCOUNT})."),
        ("AccessDenied reading the test user secret",
         f"Your role can't read <Project>_<ENV>_Credentials in {AWS_REGION}. Check SECRET_NAME_LOCATOR matches the "
         f"project and env (e.g. Okta_One_UAT_Credentials). If the name is right, ask in {SUPPORT_CHANNEL['name']} for access."),
        ("I don't have the AWS account in my SSO portal",
         "Submit the BT AWS access form (Request AWS access). Once it's approved, the account appears in your AWS SSO portal."),
    ]),
    ("Running tests locally", [
        ("pip can't find tdi-ai-testing (No matching distribution found)",
         'The framework comes from JFrog. Run ocm auth artifactory, then eval "$(ocm handler init)" in the same shell, '
         "then pip install -r requirements.txt inside the project's venv."),
        ("Executable doesn't exist / Playwright browser not installed",
         "Run playwright install chromium in the same venv as pytest. Re-run it after upgrading playwright."),
        ("Login, MFA or redirect problems in UI tests",
         "Set PLAYWRIGHT_HEADLESS=0 to watch the browser. Check TEST_ENV and SECRET_NAME_LOCATOR in config/.env point "
         "at the same env (dev with a _DEV_ secret, uat with a _UAT_ one)."),
        ("Tests pass locally but fail in CI",
         "Compare TEST_ENV and the secret: CI reads the env's own secret. Then open the CI run's report on the "
         "Dashboard and its job log on GitHub; timing-only failures usually mean a flaky wait, not a product bug."),
    ]),
    ("Reports and the Dashboard", [
        ("My run isn't on the Dashboard",
         "Local runs aren't uploaded. For CI runs, check the S3 key starts with {project}/{env}/, then press "
         "Refresh: the list is cached for 5 minutes."),
        ('Status shows "—" on the Dashboard',
         "The report format isn't recognised. Use pytest-html, stat cards or the standard eval/Axe reports."),
        ("AI analysis says there's no log or test code",
         "Upload the pytest .log next to the report and the test files under test_code/ in the same run folder; "
         "the analysis then reads them too."),
    ]),
    ("Docker, ECR and GitOps Deployment", [
        ("ProfileNotFound inside the Docker container",
         "Don't bake AWS_PROFILE into the image. Locally, run_test_docker.sh passes it with -e and mounts ~/.aws read-only."),
        ("The image fails on my Intel Mac",
         "Images are built for arm64. Add --platform linux/arm64; the helper script does this automatically."),
        ("The GitOps Deployment check fails right after a deploy",
         "Compare the failing run's log with the last passing one: the same test failing on bot answers points at the "
         "deploy; login, secret or image errors point elsewhere. Check Grafana for the environment's health at that time. "
         "Rerunning the image locally (bash scripts/docker/run_test_docker.sh with SECRET_NAME_LOCATOR, BOT_SUITE, "
         "TEST_ENV and IMAGE_TAG) helps rule out the CI runner, but a failure there too isn't proof the bot changed."),
    ]),
]
FAQ = [qa for _, items in FAQ_GROUPS for qa in items]


def bot(bot_id: str) -> dict:
    return next((b for b in BOTS if b["id"] == bot_id), BOTS[0])


def secret_name(prefix: str, env: str) -> str:
    return f"{prefix}_{env.upper()}_Credentials"


def secret_prefix(suite: str) -> str:
    """Suggested secret prefix for a new suite: each word capitalised, so
    payments_bot -> Payments_Bot. Existing bots keep their own (BOTS["secret"]),
    which upper-case acronyms (Okta_One_UDP, External_CS); this can't guess
    acronyms, so the page lets the user edit the prefix and says the gate must
    read exactly that name."""
    return "_".join(part.capitalize() for part in suite.split("_") if part)


def ecr_image(suite: str, tag: str) -> str:
    return f"{ECR_REGISTRY}/{ECR_NAMESPACE}/{suite}:{tag}"


def steps_for(path_id: str) -> list[str]:
    """Step ids shown for a path, in the order the task is done. "" = every step."""
    if not path_id:
        return STEP_IDS
    path = next((p for p in PATHS if p["id"] == path_id), None)
    if path is None:
        return STEP_IDS
    ids = [s["id"] for s in STEPS if path_id in s["paths"]]
    order = path.get("order", [])
    return sorted(ids, key=lambda i: order.index(i) if i in order else len(order) + STEP_IDS.index(i))


def validate() -> None:
    for b in BOTS:
        missing = [f for f in BOT_FIELDS if not b.get(f)]
        if missing:
            raise ValueError(f"bot {b.get('id', '?')!r} is missing {missing}")
    if len(set(BOT_IDS)) != len(BOT_IDS):
        raise ValueError("duplicate bot ids")
    # Cardinality first: a set would silently merge two paths with one id, and
    # both cards would then share one selection while steps_for() used the first.
    all_path_ids = [p["id"] for p in PATHS]
    if len(set(all_path_ids)) != len(all_path_ids):
        raise ValueError(f"duplicate path ids: {sorted({i for i in all_path_ids if all_path_ids.count(i) > 1})}")
    path_ids = set(all_path_ids)
    for s in STEPS:
        unknown = set(s["paths"]) - path_ids
        if unknown:
            raise ValueError(f"step {s['id']!r} lists unknown paths {sorted(unknown)}")
    for p in PATHS:
        missing = set(p.get("order", [])) - set(STEP_IDS)
        if missing:
            raise ValueError(f"path {p['id']!r} orders unknown steps {sorted(missing)}")
        if not steps_for(p["id"]):
            raise ValueError(f"path {p['id']!r} has no steps")
    if len(set(STEP_IDS)) != len(STEP_IDS):
        raise ValueError(f"duplicate step ids: {sorted({i for i in STEP_IDS if STEP_IDS.count(i) > 1})}")
    if not set(ENVS) <= set(REPORT_ENVS):
        raise ValueError("every run env must also be a report env")


validate()
