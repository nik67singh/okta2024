#!/usr/bin/env python3
"""
Analyze a failing test with an LLM and produce a short root-cause summary.

Intended to run as an "always()" step after a test job fails, before the
Slack failure notification is sent. Feeds any available test report(s),
execution log(s), and the related test source file(s) to a Bedrock-hosted
Claude model and asks it to point at the likely source of failure. The
resulting message is meant to be appended to the existing Slack failure
notification, not to replace it.

Example:

    python -m tdi_ai_testing.tools.analyze_test_failure \
        --reports reports/prod_smoke_report.html \
        --logs reports/run.log \
        --test-files .github/workflows/external-cs-prod-chat-smoke.yml \
        --context "This is a quick smoke test sending 1-2 messages to public endpoints." \
        --output-file reports/failure_analysis.txt

Exit codes:
    0  — always, including when the LLM call fails (best-effort helper;
         a fallback message is written/printed instead so a failed analysis
         never blocks the Slack notification step that consumes it)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")
DEFAULT_REGION = os.getenv("AWS_REGION", "us-west-2")
DEFAULT_MAX_CHARS_PER_FILE = 8000
FALLBACK_MESSAGE = "LLM failure analysis unavailable"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tdi_ai_testing.tools.analyze_test_failure",
        description="Ask an LLM to analyze a failing test's report(s), logs, and source for the likely cause of failure.",
    )
    parser.add_argument(
        "--reports",
        action="append",
        default=[],
        dest="reports",
        help="Path to a test report file (HTML/JSON/text). Repeatable. Missing files are skipped.",
    )
    parser.add_argument(
        "--logs",
        action="append",
        default=[],
        dest="logs",
        help="Path to a test execution log file (stdout/stderr capture). Repeatable. Missing files are skipped.",
    )
    parser.add_argument(
        "--test-files",
        action="append",
        default=[],
        dest="test_files",
        help="Path to a related test source file, or a directory (all .py files within are "
        "included). Repeatable. Missing paths are skipped.",
    )
    parser.add_argument(
        "--context",
        default="",
        help="Extra context about what the test does, inserted into the prompt (e.g. "
        "'the test is a quick smoke test sending 1-2 messages to public endpoints').",
    )
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID, help="Bedrock model id to use for analysis.")
    parser.add_argument("--region", default=DEFAULT_REGION, help="AWS region for the Bedrock runtime client.")
    parser.add_argument("--max-tokens", type=int, default=400, help="Max tokens for the LLM response.")
    parser.add_argument(
        "--max-chars-per-file",
        type=int,
        default=DEFAULT_MAX_CHARS_PER_FILE,
        help="Truncate each report/test file to this many characters before sending to the LLM.",
    )
    parser.add_argument("--output-file", help="Write the resulting analysis message (plain text) to this path.")
    return parser


MAX_FILES_PER_DIR = 5
MAX_TOTAL_CHARS = 40_000  # overall budget across all reports+logs+test_files combined

# pytest anchors the actual failure output under these section headers, always near
# the END of a run's log. Used to focus a truncated log on the failure, not the setup.
_LOG_SECTION_RE = re.compile(r"^=+ (FAILURES|ERRORS) =+$", re.MULTILINE)

# HTML report noise that burns the char budget without adding diagnostic signal.
# Base64-embedded screenshots (see _reporting.py's card renderer) are the worst
# offender — a truncated base64 blob is pure noise the model can't use.
_BASE64_IMG_RE = re.compile(r"data:image/[^;]+;base64,[A-Za-z0-9+/=]+")
_STYLE_SCRIPT_RE = re.compile(r"<(style|script)\b[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")

# Keys worth keeping from a structured JSON result row (see _reporting.py sidecars).
_JSON_ROW_KEYS = ("name", "outcome", "passed", "error", "reason", "question")


def _head_tail(text: str, max_chars: int, head_frac: float = 0.35) -> str:
    """Keep the beginning and (larger) end of text, dropping the middle. The tail
    holds the traceback/summary; the head holds the first failure — the middle of a
    long log is the least diagnostic part, so that's what we drop."""
    if len(text) <= max_chars:
        return text
    marker = "\n\n…[middle truncated]…\n\n"
    budget = max_chars - len(marker)
    if budget <= 0:
        return text[-max_chars:]
    head = int(budget * head_frac)
    tail = budget - head
    return text[:head] + marker + text[-tail:]


def _focus_log(text: str, max_chars: int) -> tuple[str, bool]:
    """Return the most failure-relevant slice of a log, biased toward the END.

    Head-truncation (the old behaviour) reliably drops the traceback — which lives
    at the end of a run — leaving the model to guess and often wrongly blame the
    test code. Instead: anchor on pytest's FAILURES/ERRORS section when present
    (that block runs through the tracebacks to the summary at the very end), else
    keep a head+tail window of a generic log. Returns (text, truncated).
    """
    if len(text) <= max_chars:
        return text, False

    match = _LOG_SECTION_RE.search(text)
    if match:
        region = text[match.start():]  # tracebacks + trailing summary
        if len(region) <= max_chars:
            return region, True
        return _head_tail(region, max_chars), True

    # No pytest failure section — keep the tail (plus a little head) of the raw log.
    return _head_tail(text, max_chars), True


def _clean_report(path: Path, text: str) -> str:
    """Reduce a report to its diagnostic core before truncation.

    - Structured JSON sidecars (_reporting.py): keep only failed rows and just the
      fields that matter, so the budget is spent on failures, not passing noise.
    - HTML: strip <style>/<script>, base64 image blobs, and tags down to text.
    Anything else is returned unchanged.
    """
    name = path.name.lower()

    if name.endswith(".json"):
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return text
        if isinstance(data, list) and any(isinstance(r, dict) and "passed" in r for r in data):
            failed = [r for r in data if isinstance(r, dict) and "passed" in r and not r.get("passed")]
            rows = failed or [r for r in data if isinstance(r, dict)]
            compact = [{k: r[k] for k in _JSON_ROW_KEYS if k in r} for r in rows]
            if compact:
                return json.dumps(compact, indent=2, default=str)
        return text

    if name.endswith((".html", ".htm")) or "<html" in text[:1000].lower():
        text = _BASE64_IMG_RE.sub("[base64 image omitted]", text)
        text = _STYLE_SCRIPT_RE.sub(" ", text)
        text = _TAG_RE.sub(" ", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    return text


def _iter_input_files(raw_path: str) -> List[Path]:
    path = Path(raw_path)
    if path.is_dir():
        files = sorted(p for p in path.rglob("*.py") if p.is_file())
        # Prioritize actual test files over fixtures/boilerplate (conftest.py, __init__.py) so
        # the cap below doesn't crowd out the file most likely to contain the failing test.
        ordered = sorted(files, key=lambda p: (not p.name.startswith("test_"), p.name))
        if len(ordered) > MAX_FILES_PER_DIR:
            logger.warning(
                "%s has %d .py files — using %d (test_*.py prioritized), skipping %d",
                path, len(ordered), MAX_FILES_PER_DIR, len(ordered) - MAX_FILES_PER_DIR,
            )
        return ordered[:MAX_FILES_PER_DIR]
    if path.is_file():
        return [path]
    return []


def _read_files(paths: List[str], max_chars: int, kind: str = "report") -> List[dict]:
    """Read + trim input files. ``kind`` selects the trimming strategy:

    - ``"log"``    → focus on the failure (tail-biased; see _focus_log)
    - ``"report"`` → strip HTML/base64, filter JSON to failures (see _clean_report),
                     then head-truncate (report structure is at the top)
    - ``"test_file"`` → plain head-truncate (source; imports/signatures at the top)
    """
    contents = []
    for raw_path in paths:
        files = _iter_input_files(raw_path)
        if not files:
            logger.warning("Skipping missing file/dir: %s", raw_path)
            continue
        for path in files:
            raw = path.read_text(encoding="utf-8", errors="replace")
            if kind == "log":
                text, truncated = _focus_log(raw, max_chars)
            else:
                if kind == "report":
                    raw = _clean_report(path, raw)
                truncated = len(raw) > max_chars
                text = raw[:max_chars]
            contents.append(
                {
                    "path": str(path),
                    "text": text,
                    "truncated": truncated,
                }
            )
    return contents


def _build_prompts(
    context: str, reports: List[dict], logs: List[dict], test_files: List[dict]
) -> tuple[str, str]:
    context_sentence = f" {context.strip()}" if context.strip() else ""
    system_prompt = (
        "You are an expert QA engineer analyzing a failing test."
        f"{context_sentence} Your task: Analyze the test reports, execution logs, and the test "
        "code for the potential source of failure. If the source of failure is evident, state "
        "it. If the source of failure is uncertain, list at least 2 possibilities for the cause.\n"
        "Logs and reports may be truncated to fit the context window. If you cannot see an "
        "explicit error message or traceback, state that the root cause is undetermined from the "
        "available output and recommend checking the full logs — do NOT attribute the failure to "
        "the test code merely because the relevant output is missing.\n"
        "Be as concise as possible. Respond with no more than 5 sentences, and only with raw text. "
        "Do not use markdown or formatting. Focus ONLY on the potential source of test failure."
    )

    lines: List[str] = []
    if reports:
        lines.append("=== Test Report(s) ===")
        for report in reports:
            suffix = " (truncated)" if report["truncated"] else ""
            lines.append(f"--- {report['path']}{suffix} ---")
            lines.append(report["text"])
        lines.append("")

    if logs:
        lines.append("=== Test Execution Log(s) ===")
        for log in logs:
            suffix = " (truncated)" if log["truncated"] else ""
            lines.append(f"--- {log['path']}{suffix} ---")
            lines.append(log["text"])
        lines.append("")

    if test_files:
        lines.append("=== Related Test Source ===")
        for test_file in test_files:
            suffix = " (truncated)" if test_file["truncated"] else ""
            lines.append(f"--- {test_file['path']}{suffix} ---")
            lines.append(test_file["text"])
        lines.append("")

    if not reports and not logs and not test_files:
        lines.append("No test reports, logs, or test source files were available to analyze.")

    return system_prompt, "\n".join(lines)


def _invoke_llm(system_prompt: str, user_prompt: str, model_id: str, region: str, max_tokens: int) -> str:
    import boto3

    bedrock_runtime = boto3.client(service_name="bedrock-runtime", region_name=region)
    response = bedrock_runtime.invoke_model(
        modelId=model_id,
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": 0,
            }
        ),
    )
    response_body = json.loads(response["body"].read())
    return response_body["content"][0]["text"].strip()


def _apply_total_char_budget(
    report_contents: List[dict], log_contents: List[dict], test_file_contents: List[dict],
    max_total_chars: int = MAX_TOTAL_CHARS,
) -> List[dict]:
    """Trim test_file_contents (least directly tied to the actual failure) so that
    reports + logs + test files together stay within max_total_chars — a workflow
    passing many test files (e.g. a whole performance suite) shouldn't blow up the
    prompt size/cost of what's meant to be a short root-cause summary.
    """
    budget = max_total_chars - sum(len(r["text"]) for r in report_contents + log_contents)
    kept = []
    for test_file in test_file_contents:
        if len(test_file["text"]) > budget:
            logger.warning(
                "Total input char budget (%d) reached — dropping %s and %d remaining test file(s)",
                max_total_chars, test_file["path"], len(test_file_contents) - len(kept),
            )
            break
        kept.append(test_file)
        budget -= len(test_file["text"])
    return kept


def analyze_test_failure(
    reports: List[str] | None = None,
    logs: List[str] | None = None,
    test_files: List[str] | None = None,
    context: str = "",
    model_id: str = DEFAULT_MODEL_ID,
    region: str = DEFAULT_REGION,
    max_tokens: int = 400,
    max_chars_per_file: int = DEFAULT_MAX_CHARS_PER_FILE,
) -> dict:
    """Analyze a failing test's report(s)/log(s)/source with an LLM. Never raises.

    Returns a dict with ``success``, ``message`` (the analysis, or a fallback
    string if analysis wasn't possible), ``error``, and the file paths used.
    """
    report_contents = _read_files(reports or [], max_chars_per_file, kind="report")
    log_contents = _read_files(logs or [], max_chars_per_file, kind="log")
    test_file_contents = _read_files(test_files or [], max_chars_per_file, kind="test_file")
    test_file_contents = _apply_total_char_budget(report_contents, log_contents, test_file_contents)

    result = {
        "success": False,
        "model_id": model_id,
        "reports_used": [r["path"] for r in report_contents],
        "logs_used": [log["path"] for log in log_contents],
        "test_files_used": [t["path"] for t in test_file_contents],
        "message": FALLBACK_MESSAGE,
        "error": None,
    }

    if not report_contents and not log_contents and not test_file_contents:
        logger.warning("No reports, logs, or test files found — skipping LLM analysis.")
        result["error"] = "No reports, logs, or test files were available to analyze."
        result["message"] = FALLBACK_MESSAGE + " (" + result["error"] + ")"
        return result

    system_prompt, user_prompt = _build_prompts(context, report_contents, log_contents, test_file_contents)
    try:
        message = _invoke_llm(system_prompt, user_prompt, model_id, region, max_tokens)
        if message:
            result["success"] = True
            result["message"] = message
        else:
            result["error"] = "LLM returned an empty response."
            result["message"] = FALLBACK_MESSAGE + " (" + result["error"] + ")"
    except Exception as exc:
        logger.error("LLM analysis failed: %s", exc)
        result["error"] = str(exc)
        result["message"] = FALLBACK_MESSAGE + " (" + result["error"] + ")"

    return result


def main() -> int:
    args = build_parser().parse_args()

    result = analyze_test_failure(
        reports=args.reports,
        logs=args.logs,
        test_files=args.test_files,
        context=args.context,
        model_id=args.model_id,
        region=args.region,
        max_tokens=args.max_tokens,
        max_chars_per_file=args.max_chars_per_file,
    )

    if args.output_file:
        out_path = Path(args.output_file)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(result["message"] + "\n", encoding="utf-8")

    print(result["message"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
