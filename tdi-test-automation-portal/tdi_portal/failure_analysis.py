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
    ran, as they were for that run),
  * the failing case's screenshots, which UI suites embed in its card in the
    report: the last few are sent as images, the page as it was when it failed.
The log, the code and the screenshots are optional: when a run has none, the
analysis runs without them and says so.

The model answers in a fixed JSON shape (ANSWER_SCHEMA), so the Dashboard can
show it as short sections, and suggests whether the failure is a product bug,
needs a test fix or is flaky. The system prompt keeps the CI step's rules
about uncertain causes and missing output.
"""

import ast
import base64
import html
import json
import os
import re
import textwrap
import threading
from datetime import datetime, timezone

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import github_actions, s3_reports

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
# 64 KB summary. Each card's screenshots push the later cards further in: in a
# UI report of 12 MB, a failing card can start 7 MB in. 32 MB reads all but the
# largest 0.3% of reports (Nov 2026: p99 25 MB, max 73 MB). Base64 images are
# stripped from the text before anything is sent.
MAX_REPORT_BYTES = 32_000_000
# pytest prints failures at the end of its log, so the log's last part is read.
MAX_LOG_BYTES = 400_000
MAX_CHARS_PER_LOG = 8000
# Test code: where suites upload it in the run folder, and how much is sent.
CODE_FOLDER = "test_code/"
MAX_CODE_BYTES = 300_000
MAX_FUNCTIONS = 3
MAX_CHARS_PER_FUNCTION = 4000
# Besides the tests themselves: the helpers in their tracebacks (page objects
# and the like) and the fixtures they take, from the same uploaded files.
MAX_HELPERS = 4
MAX_CHARS_PER_HELPER = 3000
# Screenshots sent per analysis, shared between the failing cases (or runs).
MAX_IMAGES = 3
# Bedrock's limits for one image: 5 MB of base64 and 8000 px a side. A larger
# one would fail the whole call, so it's left out and listed as a gap.
MAX_IMAGE_CHARS = 5_000_000
MAX_IMAGE_SIDE = 8000
# PNG is the one type the report generators write, and the one checked
# properly (_image_fits); any other type is left out and listed as a gap.
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Every PNG ends with this chunk (no data, so its checksum is always the same).
_PNG_END = b"IEND\xaeB`\x82"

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
# A whole screenshot: its data must end at the attribute's closing quote, so
# one cut off at MAX_REPORT_BYTES isn't taken.
_SCREENSHOT_RE = re.compile(r"data:(image/(?:png|jpeg|gif|webp));base64,([A-Za-z0-9+/=]+)(?=[\"'])")
_STYLE_SCRIPT_RE = re.compile(r"<(style|script)\b[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
# Where each case's card starts in a card or table report: <div class="card fail" …>
# (pytest_card_report) or <div class="test-card test-failed"> (API smoke).
# "card-header" and the like don't match: the class must be "card" or "test-card".
_CARD_START_RE = re.compile(r'<div class="(?:test-)?card[ "]')
# A card's own case name, in its heading: <span class="test-name"> (pytest_card_report,
# ui_test_report) or <div class="test-name"> (the Workday and ServiceNow reports).
_CARD_NAME_RE = re.compile(r'class="test-name"[^>]*>([^<]*)<')
# pytest log: the FAILURES/ERRORS section, and each case's "____ test_x[a] ____" block in it.
_LOG_SECTION_RE = re.compile(r"^=+ (FAILURES|ERRORS) =+$", re.MULTILINE)
_LOG_BLOCK_RE = re.compile(r"^_{3,} (.+?) _{3,}$", re.MULTILINE)
# GitHub Actions logs: each line starts with a timestamp, and pytest's colours stay in.
_GH_TIMESTAMP_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ", re.MULTILINE)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# Credentials GitHub doesn't mask (it masks only registered secrets): keys,
# tokens and "password: ..." style values.
_SECRET_RE = re.compile(
    r"-----BEGIN (?:[A-Z ]*PRIVATE KEY)-----|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    r'''(?i:(?:api[_-]?key|client[_-]?secret|password|access[_-]?token|secret[_-]?key)["']?\s*[:=]\s*["'][^"'\r\n]{8,}["'])'''
)
# A credential's name and its value. The name may end a longer one
# (OPENAI_API_KEY, OKTA_CLIENT_SECRET, AWS_SECRET_ACCESS_KEY, SLACK_BOT_TOKEN):
# "not after a letter or digit" rather than \b, which counts "_" as a letter.
_LOG_SECRET_RE = re.compile(
    r'''(?i)((?<![a-z0-9])(?:authorization|api[_-]?key|client[_-]?secret|password|passwd|'''
    r'''secret[_-]?(?:access[_-]?)?key|access[_-]?token|secret|token)["']?[ \t]*[:=][ \t]*)'''
    r'''(?:(?:bearer|basic)[ \t]+)?'''
    r'''(?:"(?:\\[^\r\n]|[^"\\\r\n])*"|'(?:\\[^\r\n]|[^'\\\r\n])*'|[^\s,"'<>]+)'''
)
# Where a test lives, as pytest prints it: "path.py::test_x", "path.py::TestY::test_x"
# or a traceback's "path.py:118: in test_x".
_TEST_PATH_RE = re.compile(r"([\w./-]+?\.py)(?:::(?:\w+::)?|:\d+: in )(test_\w+)")
# Any traceback frame, as --tb=short (the suites' setting) prints it: "path.py:88: in send_message".
_FRAME_RE = re.compile(r"([\w./-]+?\.py):(\d+): in (\w+)")


def analyze(name: str, context: str, report_keys: list[str]) -> dict:
    """Likely cause of one test case's failures, from its failed reports
    (newest first), their runs' CI logs and the test's code.

    Returns the model's answer (ANSWER_SCHEMA) plus "sources" (what it was
    given) and "gaps" (what it couldn't be given, and why). Raises
    BotoCoreError/ClientError when S3 or Bedrock fails, and ValueError when the
    model gives no usable answer.
    """
    def ask():
        pages = [(key, s3_reports.read_text(key, MAX_REPORT_BYTES)) for key in report_keys]
        reports = [(key, case_text(page, name)) for key, page in pages]
        # Labelled with the run: the folder the report is in.
        shots = [(f"{name} in {key.rsplit('/', 1)[0].rsplit('/', 1)[-1]}", case_images(page, name)) for key, page in pages]
        return _ask(context, reports, report_keys, [name], shots)

    return _cached(("case", name, tuple(report_keys)), ask)


def analyze_run(context: str, report_key: str, failed_tests: list[str]) -> dict:
    """Likely cause of one failed run, from its report, CI log and failing
    tests' code. failed_tests are the failing case names read from the report's
    summary ([] when not known). Returns and raises like analyze()."""
    def ask():
        page = s3_reports.read_text(report_key, MAX_REPORT_BYTES)
        shots = [(name, case_images(page, name)) for name in failed_tests[:MAX_CASES_PER_RUN]]
        return _ask(context, [(report_key, run_text(page, failed_tests))], [report_key], failed_tests, shots)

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
    if (card := _case_card(page, name)) is not None:
        return _clean(card)
    # From the case's last mention on, which is its card or row with the error.
    # The first mention is often the "Failed tests" list at the top. Not found:
    # the whole report, as the CI step sends it.
    text = _clean(page)
    start = text.rfind(name)
    if start < 0 and "[" in name:
        start = text.rfind(name.split("[")[0])
    return text[start:] if start >= 0 else text


def _cards(page: str) -> list[str]:
    """Each case's card in a card or table report, as HTML, cut off where the
    next one starts, so another case's error never reads as this one's."""
    starts = [m.start() for m in _CARD_START_RE.finditer(page)]
    return [page[a:b] for a, b in zip(starts, starts[1:] + [len(page)])]


def _case_card(page: str, name: str) -> str | None:
    """The case's own card, or None: the card headed with its name (see
    _named_card), else the last card that mentions it. A parametrised case
    (test_x[guest]) may be shown as just test_x."""
    if (card := _named_card(page, name)) is not None:
        return card
    bare = name.split("[")[0]
    cards = _cards(page)
    return next((c for c in reversed(cards) if _mentions(html.unescape(c), name)), None) or next(
        (c for c in reversed(cards) if bare != name and _mentions(html.unescape(c), bare)), None)


def _named_card(page: str, name: str) -> str | None:
    """The card whose heading is this case's name, or None. A retried case's
    last card. A parametrised case (test_x[guest]) shown as just test_x only
    when exactly one card is headed test_x: with two (guest and member, say),
    which one is this case's can't be told."""
    named = [(html.unescape(m[1]).strip(), card) for card in _cards(page) if (m := _CARD_NAME_RE.search(card))]
    if exact := [card for heading, card in named if heading == name]:
        return exact[-1]
    bare = name.split("[")[0]
    loose = [card for heading, card in named if bare != name and heading == bare]
    return loose[0] if len(loose) == 1 else None


def case_images(page: str, name: str) -> tuple[list[tuple[str, str]], int]:
    """The case's screenshots from its card: ([(media type, base64)], oldest
    first) and how many couldn't be sent. Only from the card headed with the
    case's name (_named_card): a card that only mentions it (say, in another
    case's traceback), a report without cards (pytest-html) or an ambiguous
    parametrised name gives none, as the screenshots could be another case's."""
    card = _named_card(page, name)
    if card is None:
        return [], 0
    # Some reports show a screenshot twice ("Key moments", then all of them in
    # order): each is kept once, where it last appears, which keeps the order.
    seen: dict[str, str] = {}
    for m in _SCREENSHOT_RE.finditer(card):
        seen.pop(m[2], None)
        seen[m[2]] = m[1]
    images = [(media, data) for data, media in seen.items() if _image_fits(media, data)]
    return images, len(seen) - len(images)


def _image_fits(media: str, data: str) -> bool:
    """Whether Bedrock will take this image (a bad one fails the whole call):
    a whole PNG within its size limits. Other types aren't checked, so aren't sent."""
    if media != "image/png" or len(data) > MAX_IMAGE_CHARS:
        return False
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        return False
    # The signature, then the IHDR header chunk (bytes 12-16 name it; its width
    # and height are bytes 16-24), and the IEND chunk last.
    if not (raw.startswith(_PNG_SIGNATURE) and raw[12:16] == b"IHDR" and raw.endswith(_PNG_END)):
        return False
    width, height = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    return 0 < width <= MAX_IMAGE_SIDE and 0 < height <= MAX_IMAGE_SIDE


def _pick_images(shots) -> list[tuple[str, tuple[str, str]]]:
    """Up to MAX_IMAGES (label, image) from shots, [(label, (images, skipped))]
    for each case or run. Taken in turns from the end of each, so every case's
    last screenshot comes before any case's second-to-last; returned case by
    case, oldest first."""
    counts = [0] * len(shots)
    total = 0
    while total < MAX_IMAGES and any(n < len(images) for n, (_, (images, _)) in zip(counts, shots)):
        for i, (_, (images, _)) in enumerate(shots):
            if counts[i] < len(images) and total < MAX_IMAGES:
                counts[i] += 1
                total += 1
    return [(label, image) for n, (label, (images, _)) in zip(counts, shots) for image in images[len(images) - n:]]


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
    job_logs, gaps = _job_logs(report_keys, names)
    logs += job_logs
    if not logs:
        gaps.append("CI log: this suite doesn't upload one")
    if not code_files:
        return logs, [], gaps + ["Test code: this suite doesn't upload it yet"]
    texts = texts + [text for _, text in logs]
    sources: dict[str, str] = {}  # S3 key -> text, shared so a file is read once
    try:
        code, missing = _code(code_files, names, texts, sources)
        helpers, helper_gaps = _helpers(code_files, code, texts, sources)
    except (BotoCoreError, ClientError) as e:
        # e.g. a file deleted since it was listed: analyse without the code.
        return logs, [], gaps + [f"Test code: couldn't be read from S3 ({e})"]
    if missing:
        gaps.append(f"Test code: not found for {', '.join(missing)}")
    return logs, code + helpers, gaps + helper_gaps


def _job_logs(report_keys: list[str], names: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """(logs, gaps): the GitHub Actions log of the job that uploaded each run's
    report, cut down to the failing cases. Read through the portal's GitHub
    App, from the run and job the tdi-sdet-ia uploader records in the report's
    S3 metadata. A report uploaded before it did has no run recorded: it's
    analysed as before, with no gap of its own."""
    logs, gaps = [], []
    # One report per run folder (its jobs are the same), newest run first as in report_keys.
    per_run: dict[str, str] = {}
    for k in report_keys:
        per_run.setdefault(k.rsplit("/", 1)[0], k)
    for key in per_run.values():
        run = key.rsplit("/", 2)[-2] if key.count("/") >= 2 else key
        try:
            meta = s3_reports.metadata(key)
        except (BotoCoreError, ClientError):
            continue  # the report itself was just read; a failed HEAD only loses the job log
        repo, run_id, attempt = meta.get("github_repository"), meta.get("github_run_id", ""), meta.get("github_run_attempt", "1")
        if not (repo and run_id.isdigit() and attempt.isdigit()):
            continue
        try:
            jobs = github_actions.run_jobs(repo, int(run_id), int(attempt))
            job = report_job(jobs, meta.get("generated_at_utc", ""), meta.get("github_job", ""))
            if job is None:
                gaps.append(f"CI job log ({run}): couldn't tell which of the run's {len(jobs)} jobs uploaded the report")
                continue
            text = job_log_text(github_actions.job_log(repo, int(job["id"]), MAX_LOG_BYTES), names)
        except (github_actions.NotConnected, github_actions.GitHubError) as e:
            gaps.append(f"CI job log ({run}): couldn't be read from GitHub ({e})")
            continue
        except httpx.HTTPError as e:
            # Its type only: httpx's message carries the URL it was fetching.
            gaps.append(f"CI job log ({run}): couldn't be read from GitHub ({type(e).__name__})")
            continue
        # With the run: one case analysed across runs of the same job has a log from each.
        logs.append((f"GitHub job: {job.get('name', job['id'])} ({run})", text))
    return logs, gaps


def report_job(jobs: list[dict], uploaded_at: str, job_key: str) -> dict | None:
    """The job that uploaded a report: the one running when it was uploaded.
    Jobs running side by side (a matrix, an orchestrator's children) are told
    apart by the job's key from the workflow file, then by having failed. None
    when that still leaves more than one, or none."""
    if len(jobs) == 1:
        return jobs[0]
    try:
        when = datetime.fromisoformat(uploaded_at)
    except ValueError:
        return None
    if when.tzinfo is None:  # the uploader writes UTC
        when = when.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)

    def ran_then(job):
        try:
            started = datetime.fromisoformat(job["started_at"])
            ended = datetime.fromisoformat(job["completed_at"]) if job.get("completed_at") else now
        except (KeyError, TypeError, ValueError):
            return False
        return started <= when <= ended

    candidates = [j for j in jobs if ran_then(j)]
    for narrower in (
        # A job's name is its key unless the workflow names it; a matrix job
        # adds " (values)", and a called workflow's job is "caller / name".
        lambda j: re.search(rf"(^|/ ){re.escape(job_key)}( \(|$)", j.get("name", "")) if job_key else True,
        lambda j: j.get("conclusion") in ("failure", "timed_out"),
    ):
        if len(candidates) > 1:
            candidates = [j for j in candidates if narrower(j)] or candidates
    return candidates[0] if len(candidates) == 1 else None


def job_log_text(log: str, names: list[str]) -> str:
    """A GitHub Actions job log cut down like a pytest log (log_text), with
    GitHub's per-line timestamps and colour codes removed and recognisable
    credentials redacted. With no pytest failures in it (e.g. setup failed),
    its part up to the first error GitHub marked, where the failing step ended."""
    log = _redact(_ANSI_RE.sub("", _GH_TIMESTAMP_RE.sub("", log)))
    if not _LOG_SECTION_RE.search(log) and (m := re.search(r"^##\[error\].*$", log, re.MULTILINE)):
        return log[: m.end()][-MAX_CHARS_PER_LOG:]
    return log_text(log, names)


def _redact(text: str) -> str:
    """Best-effort redaction of credentials GitHub didn't mask (it masks only
    registered secrets), before a log is sent to the model. Not a secret scanner."""
    text = re.sub(r"-----BEGIN ([A-Z ]*PRIVATE KEY)-----.*?-----END \1-----", "[private key redacted]", text, flags=re.DOTALL)
    text = _LOG_SECRET_RE.sub(lambda m: m[1] + "[redacted]", text)
    return _SECRET_RE.sub("[redacted]", text)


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


def _code(code_files: list[str], names: list[str], texts: list[str],
          sources: dict[str, str] | None = None) -> tuple[list[tuple[str, str]], list[str]]:
    """("path::function", source) for the failing test functions, from the
    test_code/ files the run uploaded, and the functions not found. The file
    pytest printed for a test is tried first, then the rest. sources caches
    the files read (S3 key -> text)."""
    printed: dict[str, str] = {}
    for text in texts:
        for path, function in _TEST_PATH_RE.findall(text):
            printed.setdefault(function, path)
    # "test_x[guest]" is test_x run with a parameter.
    wanted = list(dict.fromkeys(n.split("[")[0] for n in names)) or list(printed)
    sources = {} if sources is None else sources  # so a shared file is read once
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


def _helpers(code_files: list[str], code, texts: list[str], sources: dict[str, str]):
    """(helpers, gaps): up to MAX_HELPERS ("path::function", source) for the
    code the failing tests ran besides themselves. First the functions in their
    tracebacks, innermost first (where the error was raised), then the fixtures
    the tests take, looked up in the test's file and the conftest.py files above
    it. Gaps name traceback functions whose code wasn't uploaded."""
    uploaded = {key.split(f"/{CODE_FOLDER}", 1)[-1]: key for key in code_files}
    helpers, not_uploaded, framework = [], [], []
    # What's been sent, by file and source: two same-named methods in one file
    # (ChildPage.send calling BasePage.send) are both sent, one method's frames once.
    sent: set[tuple[str, str]] = set()

    def find(path: str, function: str, line: int = 0, fixture: bool = False) -> str:
        """The function's whole source in an uploaded file, or ""."""
        if path not in uploaded:
            return ""
        if uploaded[path] not in sources:
            sources[uploaded[path]] = s3_reports.read_text(uploaded[path], MAX_CODE_BYTES)
        source = _function_source(sources[uploaded[path]], function, line)
        if fixture and "fixture" not in source.split("def ", 1)[0]:
            return ""  # a plain function that happens to share a fixture's name
        return source

    def send(path: str, function: str, source: str) -> None:
        if (path, source) in sent or len(helpers) >= MAX_HELPERS:
            return
        sent.add((path, source))
        label = f"{path}::{function}"
        if any(existing == label for existing, _ in helpers):
            # Another function of that name in the file: say which by its line.
            text = sources[uploaded[path]]
            line = text[: text.find(source)].count("\n") + 1
            label += f" (line {line})"
        helpers.append((label, source[:MAX_CHARS_PER_HELPER]))

    # Frames are printed outermost first; the innermost ones say most.
    frames = [frame for text in texts for frame in _FRAME_RE.findall(text)]
    for path, line, function in reversed(frames):
        if function.startswith("test_"):
            continue  # the tests themselves are already sent
        if "tdi_ai_testing/" in path:
            framework.append(function)
            continue
        if "bot_tests/" not in path:
            continue  # libraries (Playwright, pytest): not the suites' code
        path = path[path.index("bot_tests/"):]
        # A file that wasn't uploaded is a gap whatever the budget; only sending is limited.
        if path not in uploaded:
            not_uploaded.append(f"{path.rsplit('/', 1)[-1]}::{function}")
        elif len(helpers) < MAX_HELPERS and (source := find(path, function, int(line))):
            send(path, function, source)

    for label, _ in code:
        test_path, test_name = label.rsplit("::", 1)
        # The arguments from the test's whole source: the excerpt sent may be cut mid-expression.
        try:
            args = ast.parse(textwrap.dedent(find(test_path, test_name))).body[0].args
        except (SyntaxError, ValueError, IndexError, AttributeError):
            continue
        # The test's own file first, then each conftest.py from its folder up.
        folders = test_path.split("/")[:-1]
        places = [test_path] + ["/".join(folders[:i] + ["conftest.py"]) for i in range(len(folders), 0, -1)]
        for arg in [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs if a.arg not in ("self", "cls")]:
            if len(helpers) >= MAX_HELPERS:
                break
            for place in places:  # the nearest definition is the one pytest uses
                if source := find(place, arg, fixture=True):
                    send(place, arg, source)  # already sent for another test: still this one's
                    break

    gaps = []
    if not_uploaded:
        gaps.append(f"Test code: not uploaded for {', '.join(dict.fromkeys(not_uploaded))}")
    if framework:
        gaps.append(f"Framework code (tdi_ai_testing): not included ({', '.join(list(dict.fromkeys(framework))[:3])})")
    return helpers, gaps


def _function_source(source: str, function: str, line: int = 0) -> str:
    """One function's source, from its decorators to the end of its body, or "".
    With line (from a traceback), the function of that name containing it: a
    file can have several (e.g. click() on two page classes)."""
    lines = source.splitlines()
    # Python's own parser knows where a function ends, whatever its signature
    # looks like (e.g. parameters on their own lines and "):" under the def).
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        tree = None  # e.g. a file cut off at MAX_CODE_BYTES: fall back to indentation
    if tree is not None:
        nodes = [node for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
        node = next((n for n in nodes if n.lineno <= line <= n.end_lineno), nodes[0] if nodes else None)
        if node is None:
            return ""
        start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
        return "\n".join(lines[start:node.end_lineno]).rstrip()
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


def _ask(context: str, reports, report_keys: list[str], names: list[str], shots=()) -> dict:
    """shots: (label, case_images()) for each failing case or run."""
    logs, code, gaps = _run_inputs(report_keys, names, [text for _, text in reports])
    images = _pick_images(shots)
    answer = _invoke(*build_prompts(context, reports, logs, code), images)
    sources = [f"{len(reports)} report" + ("s" if len(reports) > 1 else "")]
    # An S3 log by its file name; a GitHub job log by its job's name, which may hold a "/".
    sources += [f"CI log ({key if key.startswith('GitHub job: ') else key.rsplit('/', 1)[-1]})"
                for key in dict.fromkeys(key for key, _ in logs)]
    sources += [f"test code ({name.rsplit('/', 1)[-1]})" for name, _ in code]
    if images:
        sources.append(f"{len(images)} screenshot" + ("s" if len(images) > 1 else ""))
    if skipped := sum(n for _, (_, n) in shots):
        gaps.append(f"Screenshots: {skipped} too large or unreadable to send")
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
        "Screenshots, when given, are the failing case's last captured screens, oldest first, each "
        "labelled with its case. Use what they visibly show (an error banner, a login or blank page, "
        "the wrong page, a missing element) as evidence alongside the text; don't infer what they "
        "don't show.\n"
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


def _invoke(system_prompt: str, user_prompt: str, images=()) -> dict:
    """images: (label, (media type, base64)), sent before the text, each after
    a line saying which case it is. Without images the message is just the text."""
    content = user_prompt
    if images:
        content = []
        for i, (label, (media, data)) in enumerate(images, 1):
            content += [{"type": "text", "text": f"Screenshot {i}: {label}"},
                        {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}}]
        content.append({"type": "text", "text": user_prompt})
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
                "messages": [{"role": "user", "content": content}],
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
