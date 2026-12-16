"""AI troubleshooting for the Onboarding tab. Plain boto3, no Reflex.

Someone picks a project and environment, says what's wrong and can paste an
error, log lines or a traceback. Claude on Bedrock answers from what the
portal knows about our projects (PROJECT_KNOWLEDGE: bots, environments, secret
names, the S3 report layout, CI orchestrators, run commands, Docker/ECR,
Grafana and the known problems), the same facts the Onboarding guide shows,
built from the same values so the two can't drift.

Same model, client and structured-output call as failure_analysis.py; the
answer has a fixed JSON shape (ANSWER_SCHEMA) so the page can show it as short
sections. Nothing is read from S3: this is for "how do I / why does this"
questions; a failed run's own cause is the Dashboard's AI analysis.
"""

import json
import re
import threading

import boto3
from botocore.config import Config

from tdi_portal import onboarding_content as c
from tdi_portal.failure_analysis import MODEL_ID, REGION

MAX_QUESTION = 2000
MAX_DETAILS = 12000  # pasted error / log: the end is kept, where the error usually is
CATEGORIES = {
    "access": "Access and credentials",
    "local": "Running tests locally",
    "ci": "CI / GitHub Actions",
    "reports": "Reports and the Dashboard",
    "docker": "Docker, ECR and GitOps Deployment",
    "test": "A failing test",
    "other": "Something else",
}

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "likely_causes": {"type": "array", "items": {"type": "string"}},
        "steps": {"type": "array", "items": {"type": "string"}},
        "commands": {"type": "array", "items": {"type": "string"}},
        "escalate": {"type": "boolean"},
        "escalate_reason": {"type": "string"},
    },
    "required": ["summary", "category", "confidence", "likely_causes", "steps", "commands", "escalate",
                 "escalate_reason"],
    "additionalProperties": False,
}

# Same question, project and details: the same answer, without another call.
_cache: dict[tuple, dict] = {}
_cache_lock = threading.Lock()
MAX_CACHE = 200


def project_knowledge() -> str:
    """What the portal knows about our projects, as plain text for the prompt."""
    bots = "\n".join(
        f"- {b['id']}: test users in Secrets Manager as {c.secret_name(b['secret'], 'dev')} / "
        f"{c.secret_name(b['secret'], 'uat')}; reports go to Slack channel {b['slack']}"
        for b in c.BOTS
    )
    nightly = "\n".join(f"- {bot}: '{name}' at {when} UTC runs {what}" for bot, name, when, what in c.ORCHESTRATORS)
    runs = "\n".join(f"{label}:\n{cmd}" for label, cmd in c.RUN_COMMANDS)
    grafana = "\n".join(f"- {folder}: {use}" for folder, use, _ in c.GRAFANA_FOLDERS)
    faq = "\n".join(f"- {q}: {a}" for q, a in c.FAQ)
    return f"""Team: TDI DevProd test automation for Okta's AI agents. Support channel: {c.SUPPORT_CHANNEL['name']}.
Projects (bots), each a folder in the test repo and in the report bucket:
{bots}
Environments: tests run on {', '.join(c.ENVS)}; reports exist for {', '.join(c.REPORT_ENVS)}. Prod: public pages only for UI scans.
Test repo: {c.REPO} (pytest + Playwright; tests under bot_tests/<project>/). Framework: tdi-ai-testing from {c.FRAMEWORK_URL}, installed from JFrog.
Local setup: Python venv, `pip install -r requirements.txt` (needs JFrog: `ocm auth artifactory` then `eval "$(ocm handler init)"`), `playwright install chromium`, config/.env with TEST_ENV, AWS_PROFILE={c.AWS_PROFILE}, SECRET_NAME_LOCATOR, PLAYWRIGHT_HEADLESS.
AWS: account {c.AWS_ACCOUNT}, region {c.AWS_REGION}, profile {c.AWS_PROFILE} (aws sso login --profile {c.AWS_PROFILE}; check with aws sts get-caller-identity). Access is requested with the BT AWS access form.
Reports: S3 bucket {c.REPORT_BUCKET}, keys <project>/<env>/<test type>/<run>/...; the portal Dashboard lists them (cached 5 minutes, Refresh reloads). Recognised formats: pytest-html, stat cards, the standard eval and Axe reports.
CI: GitHub Actions in {c.REPO}; nightly orchestrators:
{nightly}
Docker / GitOps Deployment: the post-deploy test image is built by {c.PUBLISH_WORKFLOW} and pushed to ECR {c.ECR_REGISTRY}/{c.ECR_NAMESPACE}; images are arm64. Locally run_test_docker.sh passes AWS_PROFILE with -e and mounts ~/.aws read-only.
Run commands:
{runs}
Grafana ({c.GRAFANA_URL}) folders:
{grafana}
Known problems and their fixes:
{faq}"""


def build_prompts(project: str, env: str, question: str, details: str) -> tuple[str, str]:
    system = (
        "You are the TDI DevProd test automation team's troubleshooting assistant. You help engineers "
        "fix problems running, debugging and shipping the team's tests. Use the project knowledge below; "
        "it is the source of truth for names, accounts, buckets, commands and conventions. When the "
        "answer depends on something it doesn't cover, say so instead of guessing, and suggest how to "
        "check.\n"
        "Be brief and specific: no preamble, no generic advice. Plain text, no markdown. Only use "
        "commands, names and values that appear in the project knowledge or in the user's input. Never "
        "ask for or repeat passwords, tokens or session cookies; if the user pasted one, tell them to "
        "rotate it. Answer in the JSON shape you are given:\n"
        "- summary: one sentence, at most 30 words: the most likely problem and the fix.\n"
        "- category: which area this is.\n"
        "- confidence: high only when the input shows the cause; low when it's a guess.\n"
        "- likely_causes: 1-3 items, most likely first (at least 2 when unsure), each at most 15 words.\n"
        "- steps: 1-5 concrete steps in order, each at most 25 words.\n"
        "- commands: 0-4 shell commands to run, exactly as typed, from the project knowledge.\n"
        "- escalate: true when the team must act (access grants, infra, a product bug in the bot, "
        "something the knowledge says only the team does).\n"
        "- escalate_reason: at most 20 words, or empty.\n\n"
        "PROJECT KNOWLEDGE\n" + project_knowledge()
    )
    lines = [f"Project: {project or 'not chosen'}", f"Environment: {env or 'not chosen'}", "", "Problem:",
             question.strip()[:MAX_QUESTION]]
    if details.strip():
        lines += ["", "Error / log / traceback (may be cut to its last part):", details.strip()[-MAX_DETAILS:]]
    return system, "\n".join(lines)


def ask(project: str, env: str, question: str, details: str = "") -> dict:
    """The model's answer (ANSWER_SCHEMA). Raises BotoCoreError/ClientError
    when Bedrock fails and ValueError when the answer isn't usable."""
    key = (project, env, question.strip()[:MAX_QUESTION], details.strip()[-MAX_DETAILS:])
    with _cache_lock:
        if key in _cache:
            return _cache[key]
    answer = _invoke(*build_prompts(project, env, question, details))
    with _cache_lock:
        if len(_cache) >= MAX_CACHE:
            _cache.pop(next(iter(_cache)))
        _cache[key] = answer
    return answer


def _invoke(system_prompt: str, user_prompt: str) -> dict:
    # One attempt, long read timeout: a retry would re-send (and re-bill) a slow call.
    bedrock = boto3.client("bedrock-runtime", region_name=REGION,
                           config=Config(read_timeout=120, retries={"total_max_attempts": 1}))
    response = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 8000,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "output_config": {"format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
        }),
    )
    body = json.loads(response["body"].read())
    if body.get("stop_reason") == "refusal":
        raise ValueError("the model declined to answer")
    if body.get("stop_reason") == "max_tokens":
        raise ValueError("the model's answer was cut off")
    text = "".join(b["text"] for b in body.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise ValueError("the model returned an empty answer")
    try:
        answer = json.loads(text)
    except ValueError:
        raise ValueError("the model's answer wasn't in the expected format") from None
    tidy = lambda t: re.sub(r"(\\n|\s)+", " ", t).strip() if isinstance(t, str) else t  # noqa: E731
    # Commands keep their own line breaks; everything else is one line of text.
    return {k: (v if k == "commands" else [tidy(x) for x in v]) if isinstance(v, list) else tidy(v)
            for k, v in answer.items()}
