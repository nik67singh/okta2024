"""AI analysis of failing tests, for the Dashboard. Plain boto3, no Reflex.

Two kinds: one frequently failing test case across its latest failed runs
(analyze), and one failed run across all its failing cases (analyze_run).

Same idea as the Slack failure summary the CI orchestrators post
(tdi-sdet-ia: tdi_ai_testing/tools/analyze_test_failure.py), with the same
three kinds of input, each cut down to the failing cases and all read from the
run's S3 folder ({project}/{env}/{test}/{run}/):
  * the HTML report (tracebacks where the report has them),
  * the pytest .log, which some suites upload next to the report,
  * the test code, which suites upload under test_code/ (the files the job
    ran, as they were for that run).
The log and the code are optional: when a run has none, the analysis runs
without them and says so.

The model answers in a fixed JSON shape (ANSWER_SCHEMA), so the Dashboard can
show it as short sections, and suggests whether the failure is a product bug,
needs a test fix or is flaky. The system prompt keeps the CI step's rules
about uncertain causes and missing output.
"""

import ast
import html
import json
import os
import re
import threading

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import s3_reports

# BEDROCK_MODEL_ID overrides the model, the same variable the CI step reads.
# An inference profile, not the bare model ID: this account has no on-demand
# throughput for Sonnet 5.5, so "anthropic.claude-sonnet-5-5" is rejected with a
# 400. "global." routes to any region's capacity at no premium ("us." keeps
# requests in US regions for 10% more).
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "global.anthropic.claude-sonnet-5-5")
REGION = os.getenv("AWS_REGION", s3_reports.REGION)

# Latest failed runs sent per test-case analysis, and how much of each report is kept.
MAX_RUNS = 3
MAX_CHARS_PER_REPORT = 8000
# Failing cases sent from one run; they share that report's budget.
MAX_CASES_PER_RUN = 5
# Card reports put a case's error after its screenshots, so read well past the
# 64 KB summary. Base64 images are stripped before anything is sent.
MAX_REPORT_BYTES = 2_000_000
# pytest prints failures at the end of its log, so the log's last part is read.
MAX_LOG_BYTES = 400_000
MAX_CHARS_PER_LOG = 8000
# Test code: where suites upload it in the run folder, and how much is sent.
CODE_FOLDER = "test_code/"
MAX_CODE_BYTES = 300_000
MAX_FUNCTIONS = 3
MAX_CHARS_PER_FUNCTION = 4000

# Triage suggestions; the Dashboard's triage buttons use the same values.
TRIAGE_KINDS = {"product_bug": "Product bug", "test_fix": "Test fix", "flaky": "Flaky", "unclear": "Unclear"}

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "triage": {"type": "string", "enum": list(TRIAGE_KINDS)},
        "triage_reason": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
        "likely_causes": {"type": "array", "items": {"type": "string"}},
        "next_steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "confidence", "triage", "triage_reason", "evidence", "likely_causes", "next_steps"],
    "additionalProperties": False,
}

# Keyed by what was analysed (a case and its report keys, or a run's report key):
# the same failed reports always get the same answer, so a second click (or a
# second user) doesn't pay for another call.
_cache: dict[tuple, dict] = {}
# One lock per cache key, so concurrent asks for the same answer make one call.
_locks: dict[tuple, threading.Lock] = {}
_locks_guard = threading.Lock()

_BASE64_IMG_RE = re.compile(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+")
_STYLE_SCRIPT_RE = re.compile(r"<(style|script)\b[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
# Where each case's card starts in a card or table report: <div class="card fail" …>
# (pytest_card_report) or <div class="test-card test-failed"> (API smoke).
# "card-header" and the like don't match: the class must be "card" or "test-card".
_CARD_START_RE = re.compile(r'<div class="(?:test-)?card[ "]')
# pytest log: the FAILURES/ERRORS section, and each case's "____ test_x[a] ____" block in it.
_LOG_SECTION_RE = re.compile(r"^=+ (FAILURES|ERRORS) =+$", re.MULTILINE)
_LOG_BLOCK_RE = re.compile(r"^_{3,} (.+?) _{3,}$", re.MULTILINE)
# Where a test lives, as pytest prints it: "path.py::test_x", "path.py::TestY::test_x"
# or a traceback's "path.py:118: in test_x".
_TEST_PATH_RE = re.compile(r"([\w./-]+?\.py)(?:::(?:\w+::)?|:\d+: in )(test_\w+)")


def analyze(name: str, context: str, report_keys: list[str]) -> dict:
    """Likely cause of one test case's failures, from its failed reports
    (newest first), their runs' CI logs and the test's code.

    Returns the model's answer (ANSWER_SCHEMA) plus "sources" (what it was
    given) and "gaps" (what it couldn't be given, and why). Raises
    BotoCoreError/ClientError when S3 or Bedrock fails, and ValueError when the
    model gives no usable answer.
    """
    def ask():
        reports = [(key, case_text(s3_reports.read_text(key, MAX_REPORT_BYTES), name)) for key in report_keys]
        return _ask(context, reports, report_keys, [name])

    return _cached(("case", name, tuple(report_keys)), ask)


def analyze_run(context: str, report_key: str, failed_tests: list[str]) -> dict:
    """Likely cause of one failed run, from its report, CI log and failing
    tests' code. failed_tests are the failing case names read from the report's
    summary ([] when not known). Returns and raises like analyze()."""
    def ask():
        page = s3_reports.read_text(report_key, MAX_REPORT_BYTES)
        return _ask(context, [(report_key, run_text(page, failed_tests))], [report_key], failed_tests)

    return _cached(("run", report_key), ask)


def _cached(cache_key: tuple, ask) -> dict:
    """The cached answer for cache_key, asking for it if there's none. Two users
    asking for the same uncached answer at once share one model call: the second
    waits for the first. Different answers don't wait on each other, and a
    failed call caches nothing, so whoever asks next tries again."""
    with _locks_guard:
        lock = _locks.setdefault(cache_key, threading.Lock())
    with lock:
        if cache_key not in _cache:
            _cache[cache_key] = ask()
        return _cache[cache_key]


# ---- reports ----


def run_text(page: str, failed_tests: list[str]) -> str:
    """The parts of a report about its failing cases, each given an equal share
    of the report's budget. With no case names known, the whole report."""
    names = failed_tests[:MAX_CASES_PER_RUN]
    if not names:
        return _clean(page)
    share = MAX_CHARS_PER_REPORT // len(names)
    return "\n\n".join(f"[{name}]\n{case_text(page, name)[:share]}" for name in names)


def case_text(page: str, name: str) -> str:
    """The part of a report about one test case: its traceback where the report has one."""
    # pytest-html: each test's log (traceback plus captured output) is in the
    # data-jsonblob. The test id ("path.py::test_x") is kept: it says where the test lives.
    if m := re.search(r'data-jsonblob="([^"]*)"', page):
        try:
            tests = json.loads(html.unescape(m[1])).get("tests", {})
        except ValueError:
            tests = {}
        logs = [
            f"{tid}\n{html.unescape(run.get('log', ''))}"
            for tid, runs in tests.items()
            if tid.split("::")[-1] == name
            for run in runs
            if run.get("result") in ("Failed", "Error")
        ]
        if logs:
            return "\n\n".join(logs)
    # Card and table reports: the case's own card, cut off where the next case's
    # card starts, so another case's error never reads as this one's. A
    # parametrised case (test_x[guest]) may be shown as just test_x.
    bare = name.split("[")[0]
    starts = [m.start() for m in _CARD_START_RE.finditer(page)]
    if starts:
        cards = [page[a:b] for a, b in zip(starts, starts[1:] + [len(page)])]
        card = next((c for c in reversed(cards) if _mentions(html.unescape(c), name)), None) or next(
            (c for c in reversed(cards) if bare != name and _mentions(html.unescape(c), bare)), None)
        if card is not None:
            return _clean(card)
    # From the case's last mention on, which is its card or row with the error.
    # The first mention is often the "Failed tests" list at the top. Not found:
    # the whole report, as the CI step sends it.
    text = _clean(page)
    start = text.rfind(name)
    if start < 0 and "[" in name:
        start = text.rfind(bare)
    return text[start:] if start >= 0 else text


def _mentions(text: str, name: str) -> bool:
    # test_a mustn't match test_ab's card; test_a does match "test_a[guest]".
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def _clean(page: str) -> str:
    # Same clean-up as the CI step: drop screenshots, styles, scripts and tags.
    text = _BASE64_IMG_RE.sub("[base64 image omitted]", page)
    text = _STYLE_SCRIPT_RE.sub(" ", text)
    text = html.unescape(_TAG_RE.sub(" ", text))
    text = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ---- CI logs and test code, from the run folders ----


def _run_inputs(report_keys: list[str], names: list[str], texts: list[str]):
    """(logs, code, gaps) from the run folders of these reports: each CI log
    cut down to the failing cases, the failing test functions' source, and why
    either is missing."""
    logs, code_files = [], []
    try:
        for run_folder in dict.fromkeys(key.rsplit("/", 1)[0] for key in report_keys):
            files = s3_reports.run_files(run_folder)
            for key in files:
                if key.endswith(".log") and key.count("/") == run_folder.count("/") + 1:
                    logs.append((key, log_text(s3_reports.read_text(key, MAX_LOG_BYTES, tail=True), names)))
            if not code_files:  # the newest run's copy of the code is enough
                code_files = [k for k in files if k.startswith(f"{run_folder}/{CODE_FOLDER}") and k.endswith(".py")]
    except (BotoCoreError, ClientError) as e:
        return logs, [], [f"CI log and test code: couldn't be read from S3 ({e})"]
    gaps = [] if logs else ["CI log: this suite doesn't upload one"]
    if not code_files:
        return logs, [], gaps + ["Test code: this suite doesn't upload it yet"]
    try:
        code, missing = _code(code_files, names, texts + [text for _, text in logs])
    except (BotoCoreError, ClientError) as e:
        # e.g. a file deleted since it was listed: analyse without the code.
        return logs, [], gaps + [f"Test code: couldn't be read from S3 ({e})"]
    if missing:
        gaps.append(f"Test code: not found for {', '.join(missing)}")
    return logs, code, gaps


def log_text(log: str, names: list[str]) -> str:
    """The part of a pytest log about the failing cases: each one's block in the
    FAILURES/ERRORS section; else the whole section, as the CI step sends it;
    else the log's end."""
    m = _LOG_SECTION_RE.search(log)
    if not m:
        return log[-MAX_CHARS_PER_LOG:]
    section = log[m.start():]
    heads = list(_LOG_BLOCK_RE.finditer(section))
    blocks = [
        # A block runs to the next case's header, or to the end of the log.
        section[head.start(): heads[i + 1].start() if i + 1 < len(heads) else len(section)]
        for i, head in enumerate(heads)
        # "test_x[guest]" or "ERROR at setup of test_x[guest]"; test_1 mustn't match test_14.
        if any(re.search(rf"\b{re.escape(n)}(?!\w)", head[1]) for n in names)
    ]
    if not blocks:
        return section[:MAX_CHARS_PER_LOG]
    share = MAX_CHARS_PER_LOG // len(blocks)
    return "\n".join(block[:share] for block in blocks)


def _code(code_files: list[str], names: list[str], texts: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """("path::function", source) for the failing test functions, from the
    test_code/ files the run uploaded, and the functions not found. The file
    pytest printed for a test is tried first, then the rest."""
    printed: dict[str, str] = {}
    for text in texts:
        for path, function in _TEST_PATH_RE.findall(text):
            printed.setdefault(function, path)
    # "test_x[guest]" is test_x run with a parameter.
    wanted = list(dict.fromkeys(n.split("[")[0] for n in names)) or list(printed)
    sources: dict[str, str] = {}  # S3 key -> text, so a shared file is read once
    code, missing = [], []
    for function in wanted[:MAX_FUNCTIONS]:
        hint = printed.get(function, "")
        ordered = sorted(code_files, key=lambda k: not (hint and k.endswith("/" + hint.lstrip("./"))))
        for key in ordered:
            if key not in sources:
                sources[key] = s3_reports.read_text(key, MAX_CODE_BYTES)
            if source := _function_source(sources[key], function):
                path = key.split(f"/{CODE_FOLDER}", 1)[-1]
                code.append((f"{path}::{function}", source[:MAX_CHARS_PER_FUNCTION]))
                break
        else:
            missing.append(function)
    return code, missing


def _function_source(source: str, function: str) -> str:
    """One function's source, from its decorators to the end of its body, or ""."""
    lines = source.splitlines()
    # Python's own parser knows where a function ends, whatever its signature
    # looks like (e.g. parameters on their own lines and "):" under the def).
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        tree = None  # e.g. a file cut off at MAX_CODE_BYTES: fall back to indentation
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function:
                start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
                return "\n".join(lines[start:node.end_lineno]).rstrip()
        return ""
    for i, line in enumerate(lines):
        if m := re.match(rf"(\s*)(?:async\s+)?def {re.escape(function)}\(", line):
            indent = len(m[1])
            start = i
            while start > 0 and lines[start - 1].strip().startswith("@"):
                start -= 1
            end = i + 1
            # The body: blank lines, anything indented deeper than the def, and
            # the "):" that closes a signature split over several lines.
            while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > indent
                                        or lines[end].strip().startswith(")")):
                end += 1
            return "\n".join(lines[start:end]).rstrip()
    return ""


# ---- the model ----


def _ask(context: str, reports, report_keys: list[str], names: list[str]) -> dict:
    logs, code, gaps = _run_inputs(report_keys, names, [text for _, text in reports])
    answer = _invoke(*build_prompts(context, reports, logs, code))
    sources = [f"{len(reports)} report" + ("s" if len(reports) > 1 else "")]
    sources += [f"CI log ({key.rsplit('/', 1)[-1]})" for key in dict.fromkeys(key for key, _ in logs)]
    sources += [f"test code ({name.rsplit('/', 1)[-1]})" for name, _ in code]
    return {**answer, "sources": sources, "gaps": gaps}


def build_prompts(context: str, reports, logs=(), code=()) -> tuple[str, str]:
    """(system, user) prompts. reports and logs are (S3 key, text); code is
    ("path::function", source)."""
    context_sentence = f" {context.strip()}" if context.strip() else ""
    # The rules about uncertain causes and missing output are the CI step's
    # (analyze_test_failure._build_prompts in tdi-sdet-ia), word for word.
    system_prompt = (
        "You are an expert QA engineer analyzing a failing test."
        f"{context_sentence} Your task: Analyze the test reports, execution logs, and the test "
        "code for the potential source of failure. If the source of failure is evident, state "
        "it. If the source of failure is uncertain, list at least 2 possibilities for the cause.\n"
        "Logs and reports may be truncated to fit the context window. If you cannot see an "
        "explicit error message or traceback, state that the root cause is undetermined from the "
        "available output and recommend checking the full logs — do NOT attribute the failure to "
        "the test code merely because the relevant output is missing.\n"
        "Readers scan this on a dashboard: be brief and specific. No preamble, no restating the "
        "question, no generic advice (such as \"check the logs\" when you already have them). "
        "Plain text, no markdown. Answer in the JSON shape you are given:\n"
        "- summary: one sentence, at most 30 words: what failed and the most likely cause.\n"
        "- confidence: high only when an explicit error message or traceback points at the cause; "
        "low when the output doesn't show the error.\n"
        "- triage: product_bug if the product under test misbehaved; test_fix if the test, its "
        "data, selectors or setup are wrong; flaky if it looks intermittent or timing-related "
        "with no product or test defect shown; unclear if the output can't tell.\n"
        "- triage_reason: at most 15 words.\n"
        "- evidence: 1-3 short quotes or facts from the inputs, such as the error line.\n"
        "- likely_causes: most likely first, 1-3 items (at least 2 when uncertain), each at most "
        "15 words.\n"
        "- next_steps: 1-3 concrete actions, each at most 15 words.\n"
        "Focus ONLY on the potential source of test failure."
    )
    lines = _section("Test Report(s)", reports, MAX_CHARS_PER_REPORT)
    lines += _section("CI Execution Log(s)", logs, MAX_CHARS_PER_LOG)
    lines += _section("Test Code (as uploaded with the run)", code, MAX_CHARS_PER_FUNCTION)
    return system_prompt, "\n".join(lines)


def _section(title: str, items, limit: int) -> list[str]:
    if not items:
        return []
    lines = [f"=== {title} ==="]
    for name, text in items:
        lines += [f"--- {name}{' (truncated)' if len(text) > limit else ''} ---", text[:limit]]
    return lines + [""]


def _invoke(system_prompt: str, user_prompt: str) -> dict:
    # One attempt with a long read timeout: botocore's default 60 s timeout and
    # automatic retries would re-send (and re-bill) a slow call several times.
    # A failed call shows its error in the panel, with Try again.
    bedrock = boto3.client(
        "bedrock-runtime", region_name=REGION, config=Config(read_timeout=180, retries={"total_max_attempts": 1})
    )
    response = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                # Room for the model's thinking as well as the answer.
                "max_tokens": 16000,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                # Structured output: the answer is JSON matching ANSWER_SCHEMA.
                "output_config": {"format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
                # No "temperature": the CI step sends 0, but Sonnet 5.5 rejects
                # any sampling setting other than the default.
            }
        ),
    )
    body = json.loads(response["body"].read())
    if body.get("stop_reason") == "refusal":
        raise ValueError("the model declined to analyse this failure")
    if body.get("stop_reason") == "max_tokens":
        raise ValueError("the model's answer was cut off")
    # Thinking blocks come before the answer, so content[0] isn't always the text.
    text = "".join(block["text"] for block in body.get("content", []) if block.get("type") == "text").strip()
    if not text:
        raise ValueError("the model returned an empty answer")
    try:
        answer = json.loads(text)
    except ValueError:
        raise ValueError("the model's answer wasn't in the expected format") from None
    # Quotes from a report can carry escaped newlines ("found\\n\\nTry"): show them as spaces.
    tidy = lambda t: re.sub(r"(\\n|\s)+", " ", t).strip() if isinstance(t, str) else t  # noqa: E731
    return {k: [tidy(x) for x in v] if isinstance(v, list) else tidy(v) for k, v in answer.items()}
