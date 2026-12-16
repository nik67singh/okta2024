"""Overview tab content: who the team is, what it owns and offers, who to talk
to and what's next. Plain data, no Reflex, like onboarding_content.py.

validate() runs at import: an offer pointing at a step that doesn't exist, a
duplicate team member or a bot without a nightly entry fails the app at
startup instead of rendering a dead card.
"""

from tdi_portal import onboarding_content as onboarding

# Wording note: the tests run after each GitOps Deployment and report the result.
# Holding a promotion on that result depends on the CICD side, so nothing here
# claims the tests gate or block a release.

HERO_STATS = [
    {"value": str(len(onboarding.BOTS)), "label": "bots covered", "icon": "layers", "color": "blue"},
    {"value": "19", "label": "CI workflows", "icon": "play", "color": "violet"},
    {"value": "Nightly", "label": "regression runs", "icon": "calendar", "color": "teal"},
    {"value": "5 min", "label": "GitOps Deployment check", "icon": "shield-check", "color": "amber"},
]

MISSION = ("Let every AI agent team ship with confidence. Tests are written as development starts, "
           "run on every deploy, and every result is one click away.")

PRINCIPLES = [
    {"title": "Shift left", "desc": "Teams start testing on day one, without waiting for QA to automate manual scripts.",
     "icon": "zap", "color": "blue"},
    {"title": "Check every deployment", "desc": "P0 smoke tests run after each deploy and report the result.",
     "icon": "shield-check", "color": "amber"},
    {"title": "Visible by default", "desc": "Every run lands on the Dashboard and in Slack, with the report attached.",
     "icon": "eye", "color": "teal"},
]

# What each bot's nightly orchestrator runs, keyed by BOTS["id"].
NIGHTLY = {bot: (time, runs) for bot, _, time, runs in onboarding.ORCHESTRATORS}

OWNS = [
    {"title": "Test framework", "desc": "tdi-ai-testing (tdi-sdet-ia), published to JFrog.", "icon": "layers", "color": "green",
     "items": ["UI (Playwright), API, eval and security tests", "LangSmith OpenEvals integration", "Report upload and Slack summaries"]},
    {"title": "Regression suites", "desc": "tdi-regression-tests-ai-agents, one folder per bot.", "icon": "git-branch", "color": "violet",
     "items": ["P0 smoke, UI, integration, security", "Jailbreak and eval suites", "Test users and secrets per env"]},
    {"title": "CI pipelines", "desc": "GitHub Actions in the test repo.", "icon": "play", "color": "blue",
     "items": ["Nightly orchestrators per bot", "On-demand suite workflows", "Slack summary per run"]},
    {"title": "GitOps Deployment", "desc": "A post-deploy test image per bot in ECR.", "icon": "package", "color": "amber",
     "items": ["P0 smoke after each deploy, 5-minute cap", "Results on the Dashboard and in Slack", "Build and publish workflow"]},
    {"title": "Reporting", "desc": "Every report in S3, on the Dashboard and in Slack.", "icon": "chart-column", "color": "teal",
     "items": ["Run history, pass/fail, frequent failures", "One Slack channel per bot group", "Signed report links"]},
    {"title": "This portal", "desc": "TDI Devprod Portal, VPN-only.", "icon": "target", "color": "pink",
     "items": ["Onboarding, Dashboard, Workflows", "Role-based access with Okta SSO", "Accessibility scans; Secrets and Locust next"]},
]

NOT_OURS = ("The bots themselves and their environments (each product team), AWS accounts, buckets and CloudFront "
            "(Terraform / BT SRE), and the deployment Job manifests (platform team). We'll point you to the right owner.")

# "go" is an Onboarding step id (opens that step) or "tab:<name>". Offers
# without "go" are coming-soon cards and aren't clickable.
OFFERS = [
    {"title": "Regression repo template", "desc": "A ready-made test repo layout for your project.", "icon": "folder-plus", "color": "blue", "go": "start"},
    {"title": "Python test framework", "desc": "tdi-ai-testing from JFrog for UI, API, eval and security tests.", "icon": "layers", "color": "green", "go": "local"},
    {"title": "GitHub Actions runners", "desc": "Scheduled and on-demand suites with Slack summaries.", "icon": "play", "color": "violet", "go": "ci"},
    {"title": "GitOps Deployment", "desc": "A smoke test image in ECR that runs after each deploy and reports the result.", "icon": "package", "color": "amber", "go": "ecr"},
    {"title": "Test users & secrets", "desc": "View, add and remove project secrets in the portal.", "icon": "key-round", "color": "pink", "soon": "Coming as a tab"},
    {"title": "Performance (Locust)", "desc": "Start and watch load tests in the portal.", "icon": "gauge", "color": "orange", "soon": "Coming as a tab"},
    {"title": "Axe accessibility scan", "desc": "Scan any page live and view the WCAG report.", "icon": "accessibility", "color": "teal", "go": "tab:accessibility"},
    {"title": "AI test generation", "desc": "Generate test cases from your app or test plan.", "icon": "sparkles", "color": "indigo", "soon": "Phase 3"},
]

WORK_WITH_US = [
    {"title": "Reach out", "desc": "Post in #tdi-devprod-support. Tell us the bot, environments and dates.",
     "when": "Day 0", "color": "blue"},
    {"title": "Intake & kickoff", "desc": "We agree on scope: test types, P0 flows, test users, and who writes what.",
     "when": "~1 week", "color": "violet"},
    {"title": "First suite in CI", "desc": "Repo from Terminus and the template, smoke tests running nightly, reports on the Dashboard.",
     "when": "~2 weeks", "color": "teal"},
    {"title": "GitOps Deployment checks live", "desc": "P0 smoke tests run after each deploy, with results on the Dashboard and in Slack.",
     "when": "~3 weeks", "color": "amber"},
]

# Shown as cards with each person's title. Nobody is linked individually: the
# team is reached through #tdi-devprod-support (onboarding_content.SUPPORT_CHANNEL).
TEAM = [
    {"name": "Saravanan Paramasivan", "role": "Manager", "color": "plum"},
    {"name": "Vi Dao", "role": "Staff Software Engineer", "color": "blue"},
    {"name": "Himanshu Tiwari", "role": "Senior Software Engineer", "color": "teal"},
    {"name": "Nikhil Singh", "role": "Senior Software Engineer", "color": "violet"},
    {"name": "Joseph Hauter", "role": "Associate Software Engineer", "color": "amber"},
]
# Short descriptions for the reports channels, keyed by the BOTS that post there.
CHANNEL_DESCS = {
    "okta_one": "Nightly and GitOps Deployment results for Okta One and Studio",
    "okta_one_udp": "UDP smoke results",
    "external_cs": "Jailbreak, eval, Beacon UI and security results",
}

ROADMAP = [
    ("Phase 1", "Dashboard of every run, the onboarding guide, GitHub Actions visibility, VPN-only access", "In progress"),
    ("New portal tabs", "Secrets (test users and secrets per project, limited by role) and Performance (Locust "
     "with Grafana and Splunk)", "Planned"),
    ("Phase 2", 'Trigger runs from the portal with Okta SSO roles, Jira bug tracking, one-click intake, a test user and '
     'environment "vending machine"', "Planned"),
    ("Phase 3", "AI test case generation", "Planned"),
]

# Newest first; edited by hand when something ships.
UPDATES = [
    ("Oct 16", "Dashboard triage and AI analysis", "Mark each failing test as a product bug, test fix or flaky, and see an AI summary of the likely cause."),
    ("Oct 13", "Role-based access", "Admin and User roles from Okta, with team permissions set on the Access tab."),
    ("Oct 13", "Dashboard paging", "Long report histories split into pages."),
    ("Oct 12", "Onboarding guide", "Step by step from access to your first GitOps Deployment check, filtered by what you want to do."),
    ("Oct 6", "Reports Dashboard", "Every CI and GitOps Deployment report from S3 in one place, with pass rate and run history."),
]


def initials(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper()


def validate() -> None:
    for o in OFFERS:
        go = o.get("go", "")
        if go and not go.startswith("tab:") and go not in onboarding.STEP_IDS:
            raise ValueError(f"offer {o['title']!r} points at unknown onboarding step {go!r}")
    names = [t["name"] for t in TEAM]
    if len(set(names)) != len(names):
        raise ValueError("duplicate team member")
    missing = set(onboarding.BOT_IDS) - set(NIGHTLY)
    if missing:
        raise ValueError(f"bots without a nightly orchestrator: {sorted(missing)}")
    unknown = set(CHANNEL_DESCS) - set(onboarding.BOT_IDS)
    if unknown:
        raise ValueError(f"channel descriptions for unknown bots: {sorted(unknown)}")


validate()
