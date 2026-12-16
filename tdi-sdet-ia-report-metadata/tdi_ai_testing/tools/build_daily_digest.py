"""
build_daily_digest — build the single consolidated Slack message for the
Okta One daily test rotation (ServiceNow rotation + HITL form verification +
edge cases rotation), replacing the 3 separate per-suite Slack posts that used
to fire at 3 different times.

Input is a JSON file describing each suite's result (see --suites-json), of
the shape a CI job would assemble from its own step/job outputs:

    {
      "title": "Okta One Tests — Daily Rotation",
      "environment": "uat",
      "date": "2026-07-21",
      "run_url": "https://github.com/.../actions/runs/123",
      "suites": [
        {
          "name": "ServiceNow Daily Rotation",
          "tests": 30, "passed": 29, "failures": 1, "errors": 0, "skipped": 0,
          "links": [["View Report", "https://cloudfront.../report.html"]]
        },
        ...
      ]
    }

A suite with tests == 0 and no other counts is rendered as "not reported"
rather than silently omitted — a suite that failed to report (crash, timeout)
should be visible, not hidden.

Prints the built message to stdout. Pair with slack_notify to actually send —
capture into a variable rather than piping, since the message is multi-line
and this script does not NUL-terminate its output for xargs -0:

    MESSAGE=$(python -m tdi_ai_testing.tools.build_daily_digest --suites-json digest.json)
    python -m tdi_ai_testing.tools.slack_notify --channel-id "$SLACK_CHANNEL_ID" --message "$MESSAGE"
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tdi_ai_testing.tools.build_daily_digest",
        description="Build the consolidated Okta One daily digest Slack message from a suites JSON file.",
    )
    parser.add_argument(
        "--suites-json", required=True,
        help="Path to a JSON file describing the digest title/environment/date/run_url and per-suite results.",
    )
    return parser


def _is_reported(suite: Dict[str, Any]) -> bool:
    """True unless the suite is explicitly flagged unreported, or looks like
    the zeroed-out fallback a caller writes when it couldn't load real counts
    (e.g. a missing/corrupt summary file) — that shape has no signal of its
    own, so an absent "reported" key is inferred from whether any count is
    nonzero. Pass "reported": true explicitly for a suite that legitimately
    had 0 tests today, to distinguish it from a suite that failed to report.
    """
    explicit = suite.get("reported")
    if explicit is not None:
        return bool(explicit)
    return any(suite.get(k, 0) for k in ("tests", "passed", "failures", "errors", "skipped"))


def _render_suite(suite: Dict[str, Any]) -> str:
    name = suite.get("name", "Unnamed suite")
    if not _is_reported(suite):
        return f"*{name}*\n:warning: not reported"

    tests = suite.get("tests", 0)
    passed = suite.get("passed", 0)
    failures = suite.get("failures", 0)
    errors = suite.get("errors", 0)
    skipped = suite.get("skipped", 0)
    emoji = "✅" if failures == 0 and errors == 0 else "❌"

    line = f"*{name}*\n{emoji} {passed}/{tests} passed"
    if failures:
        line += f" | *{failures}* failed"
    if errors:
        line += f" | *{errors}* errors"
    if skipped:
        line += f" | *{skipped}* skipped"

    links = suite.get("links") or []
    if links:
        if len(links) == 1:
            label, url = links[0]
            line += f"\n<{url}|{label}>"
        else:
            line += "\n" + " · ".join(f"<{url}|{label}>" for label, url in links)
    return line


def build_message(digest: Dict[str, Any]) -> str:
    title = digest.get("title", "Okta One Tests — Daily Rotation")
    environment = digest.get("environment", "uat").upper()
    date = digest.get("date", "")
    suites: List[Dict[str, Any]] = digest.get("suites", [])

    reported = [s for s in suites if _is_reported(s)]
    failing = sum(1 for s in reported if s.get("failures", 0) or s.get("errors", 0))
    overall_emoji = ":large_green_circle:" if failing == 0 and len(reported) == len(suites) else ":red_circle:"

    header = f"*{title} [{environment}] — {date}*" if date else f"*{title} [{environment}]*"
    summary_line = f"{overall_emoji} {len(reported)}/{len(suites)} suites reported, {failing} failing"

    # Tag on the same signal that flips overall_emoji red — a suite that never
    # reported at all is just as worth paging on as one with real failures.
    if overall_emoji == ":red_circle:":
        slack_tag = os.environ.get("SLACK_TAG", "")
        if slack_tag:
            summary_line += f"\ncc: {slack_tag}"

    # A single merged report covering all suites (e.g. write_report_from_results()
    # combining every suite's rows into one HTML) — shown once, right under the
    # summary, instead of a per-suite link under each section.
    report_url = digest.get("report_url")
    if report_url:
        summary_line += f"\n<{report_url}|View Report>"

    sections = [_render_suite(s) for s in suites]

    parts = [header, summary_line, ""]
    parts.append("\n\n".join(sections))

    run_url = digest.get("run_url")
    if run_url:
        parts.append(f"\n<{run_url}|Workflow Run>")

    return "\n".join(parts)


def main() -> int:
    args = build_parser().parse_args()
    with open(args.suites_json, encoding="utf-8") as f:
        digest = json.load(f)
    sys.stdout.write(build_message(digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
