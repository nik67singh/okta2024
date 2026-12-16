"""Render one self-contained HTML report from a blueprint JSON and pytest JUnit XML files.

    python render_report.py --blueprint <blueprint.json> --out <report.html>

The blueprint lists the runs; each run that executed names its JUnit XML file
(relative to the blueprint's folder). Standard library only. The page has no
external CSS, JS or fonts, so it can be opened offline, attached to a ticket or
stored in S3 as-is. Layout follows tdi-sdet-ia's pytest_card_report.py.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REQ_IN_NAME = re.compile(r"REQ-\d{2,}")
REQ_IN_FUNC = re.compile(r"test_req(\d{2,})_")
MAX_ERROR_CHARS = 3000
MAX_SCREENSHOT_BYTES = 1_500_000
MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def requirement_of(test_name: str) -> str:
    """REQ id from a parametrize id (REQ-02-...) or a function name (test_req02_...)."""
    match = REQ_IN_NAME.search(test_name)
    if match:
        return match.group(0)
    match = REQ_IN_FUNC.search(test_name)
    return f"REQ-{match.group(1)}" if match else ""


def read_junit(path: Path, run_label: str) -> list[dict]:
    """One dict per <testcase>: name, file, outcome, duration, message, details."""
    results = []
    for case in ET.parse(path).getroot().iter("testcase"):
        outcome, message, details = "passed", "", ""
        for tag in ("failure", "error", "skipped"):
            node = case.find(tag)
            if node is not None:
                outcome = "skipped" if tag == "skipped" else "failed"
                message = node.get("message", "")
                details = (node.text or "").strip()
                break
        name = case.get("name", "")
        # Tests attach screenshots with record_property("screenshot", <path relative to report_dir>).
        screenshots = [
            prop.get("value", "")
            for prop in case.iter("property")
            if prop.get("name") == "screenshot" and prop.get("value")
        ]
        results.append({
            "name": name,
            "classname": case.get("classname", ""),
            "outcome": outcome,
            "duration_s": round(float(case.get("time", 0) or 0), 3),
            "message": message,
            "details": details,
            "requirement": requirement_of(name),
            "run": run_label,
            "screenshots": screenshots,
        })
    return results


def collect_results(blueprint: dict, base_dir: Path) -> list[dict]:
    results = []
    for run in blueprint.get("runs", []):
        junit = run.get("junit")
        if run.get("status") == "ran" and junit and (base_dir / junit).exists():
            results += read_junit(base_dir / junit, run.get("label", ""))
    return results


def requirement_rows(blueprint: dict, results: list[dict]) -> list[dict]:
    disagreeing = {d.get("req_id") for d in blueprint.get("disagreements", [])}
    rows = []
    for req in blueprint.get("requirements", []):
        mine = [r for r in results if r["requirement"] == req.get("id")]
        passed = sum(r["outcome"] == "passed" for r in mine)
        failed = sum(r["outcome"] == "failed" for r in mine)
        skipped = sum(r["outcome"] == "skipped" for r in mine)
        if req.get("id") in disagreeing:
            verdict = "disagreement"
        elif req.get("status") == "blocked" and not passed:
            # Environment problem (e.g. missing dependency): not evidence about the code.
            verdict = "blocked"
        elif failed:
            verdict = "fail"
        elif mine and passed == len(mine):
            verdict = "pass"
        elif mine:
            verdict = "skip"
        elif req.get("status") == "already covered":
            verdict = "covered"
        else:
            verdict = "not run"
        rows.append({**req, "passed": passed, "failed": failed, "skipped": skipped, "verdict": verdict})
    return rows


VERDICT_CLASS = {
    "pass": "b-pass", "fail": "b-fail", "skip": "b-skip", "disagreement": "b-fail",
    "covered": "b-info", "not run": "b-skip", "blocked": "b-skip",
}
OUTCOME_CLASS = {"passed": "b-pass", "failed": "b-fail", "skipped": "b-skip"}


def render_screenshots(paths: list[str], base_dir: Path | None) -> str:
    """Inline PNG/JPEG screenshots as base64 so the report stays one self-contained file."""
    parts = []
    for rel in paths:
        path = (base_dir / rel) if base_dir else Path(rel)
        mime = MIME_TYPES.get(path.suffix.lower())
        if not mime or not path.is_file():
            parts.append(f'<div class="shot-missing">screenshot not found: {esc(rel)}</div>')
            continue
        data = path.read_bytes()
        if len(data) > MAX_SCREENSHOT_BYTES:
            parts.append(f'<div class="shot-missing">screenshot too large to embed: {esc(rel)}</div>')
            continue
        encoded = base64.b64encode(data).decode("ascii")
        parts.append(
            f'<details class="shot"><summary>Screenshot: {esc(path.name)}</summary>'
            f'<img alt="{esc(path.name)}" src="data:{mime};base64,{encoded}"></details>'
        )
    return "".join(parts)


def render_card(result: dict, index: int, base_dir: Path | None = None) -> str:
    error = ""
    if result["outcome"] != "passed" and (result["message"] or result["details"]):
        text = result["details"] or result["message"]
        if len(text) > MAX_ERROR_CHARS:
            text = text[:MAX_ERROR_CHARS] + "\n... (truncated)"
        label = "Skip reason" if result["outcome"] == "skipped" else "Failure"
        error = (
            f'<details class="err" open><summary>{label}: {esc(result["message"][:200])}</summary>'
            f"<pre>{esc(text)}</pre></details>"
        )
    req = result["requirement"] or "existing / unmapped"
    return (
        f'<div class="card" id="card-{index}" data-outcome="{esc(result["outcome"])}">'
        f'<div class="card-top"><span class="badge {OUTCOME_CLASS[result["outcome"]]}">{esc(result["outcome"].upper())}</span>'
        f'<span class="tname">{esc(result["name"])}</span>'
        f'<span class="pill">{esc(req)}</span><span class="pill">{esc(result["run"])}</span>'
        f'<span class="dur">{result["duration_s"]:.3f}s</span></div>'
        f'<div class="cls">{esc(result["classname"])}</div>{error}'
        f'{render_screenshots(result.get("screenshots", []), base_dir)}</div>'
    )


def render(blueprint: dict, results: list[dict], generated_at: str, base_dir: Path | None = None) -> str:
    total = len(results)
    passed = sum(r["outcome"] == "passed" for r in results)
    failed = sum(r["outcome"] == "failed" for r in results)
    skipped = sum(r["outcome"] == "skipped" for r in results)
    duration = sum(r["duration_s"] for r in results)
    pass_pct = f"{100 * passed / total:.0f}%" if total else "-"
    rows = requirement_rows(blueprint, results)
    disagreements = blueprint.get("disagreements", [])

    ticket = blueprint.get("ticket", {}) or {}
    ticket_text = esc(ticket.get("key") or "no ticket")
    url = str(ticket.get("url", ""))
    if url.startswith("https://"):
        ticket_text = f'<a href="{esc(url)}">{ticket_text}</a>'
    dev = blueprint.get("dev_repo", {}) or {}
    meta = " &middot; ".join(esc(x) for x in [
        f"Project: {blueprint.get('project', '-')}",
        f"Environment: {str(blueprint.get('environment', '-')).upper()}",
        f"Dev repo: {dev.get('path', '-')} @ {dev.get('commit', '-')}",
        f"Generated {generated_at}",
    ])

    if disagreements:
        banner = f'<div class="banner b-bad">&#9888; {len(disagreements)} intake/source disagreement(s) - see below</div>'
    elif failed:
        banner = f'<div class="banner b-bad">&#9888; {failed} failed test(s)</div>'
    elif total:
        banner = '<div class="banner b-good">&#9989; All executed tests passed</div>'
    else:
        banner = '<div class="banner b-warn">No tests were executed</div>'

    req_table = "".join(
        f'<tr><td>{esc(r.get("id"))}</td><td>{esc(r.get("type"))}{" / " + esc(r["api_mode"]) if r.get("api_mode") else ""}</td>'
        f'<td>{esc(r.get("scenario"))}</td><td>{esc(r.get("expected"))}</td><td>{esc(r.get("status"))}</td>'
        f'<td>{r["passed"]} / {r["failed"]} / {r["skipped"]}</td>'
        f'<td><span class="badge {VERDICT_CLASS[r["verdict"]]}">{esc(r["verdict"].upper())}</span></td></tr>'
        for r in rows
    )
    run_table = "".join(
        f'<tr><td>{esc(run.get("label"))}</td><td>{esc(run.get("kind"))}</td><td>{esc(run.get("status"))}</td>'
        f'<td>{esc(run.get("reason", ""))}</td><td><code>{esc(run.get("command", ""))}</code></td></tr>'
        for run in blueprint.get("runs", [])
    )
    dis_list = "".join(
        f'<li><strong>{esc(d.get("req_id"))}</strong>: intake expects {esc(d.get("intake_expects"))}; '
        f'source does {esc(d.get("source_does"))}</li>'
        for d in disagreements
    )
    obs_list = "".join(f"<li>{esc(o)}</li>" for o in blueprint.get("observations", []))
    nd_list = "".join(f"<li>{esc(o)}</li>" for o in blueprint.get("not_demonstrated", []))
    failed_links = "".join(
        f'<li><a href="#card-{i}">{esc(r["name"])}</a></li>'
        for i, r in enumerate(results) if r["outcome"] == "failed"
    )
    cards = "".join(render_card(r, i, base_dir) for i, r in enumerate(results))

    def section(title: str, body: str) -> str:
        return f'<div class="section"><h2>{title}</h2>{body}</div>' if body else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{esc(blueprint.get("title") or blueprint.get("intake_id", "Test report"))}</title>
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f0f2f5; color: #1a1a2e; padding: 24px; }}
.header {{ background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); color: #fff; padding: 28px 32px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 12px rgba(0,0,0,.15); }}
.header h1 {{ font-size: 22px; font-weight: 700; }}
.header .sub {{ font-size: 13px; color: #a0aec0; margin-top: 6px; }}
.header a {{ color: #90cdf4; }}
.label {{ margin-top: 10px; font-size: 12px; color: #fbd38d; }}
.stats {{ display: flex; gap: 14px; margin-bottom: 18px; flex-wrap: wrap; }}
.stat {{ background: #fff; border-radius: 10px; padding: 14px 20px; min-width: 120px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
.stat .v {{ font-size: 24px; font-weight: 700; }}
.stat .k {{ font-size: 12px; color: #718096; text-transform: uppercase; letter-spacing: .5px; }}
.v.ok {{ color: #2f855a; }} .v.bad {{ color: #c53030; }} .v.warn {{ color: #b7791f; }}
.banner {{ padding: 12px 18px; border-radius: 8px; font-weight: 600; margin-bottom: 18px; }}
.b-good {{ background: #c6f6d5; color: #22543d; }} .b-bad {{ background: #fed7d7; color: #742a2a; }} .b-warn {{ background: #fefcbf; color: #744210; }}
.section {{ background: #fff; border-radius: 10px; padding: 18px 20px; margin-bottom: 18px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
.section h2 {{ font-size: 15px; margin-bottom: 12px; }}
.section li {{ margin: 4px 0 4px 18px; font-size: 13px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
th, td {{ text-align: left; padding: 8px; border-bottom: 1px solid #edf2f7; vertical-align: top; }}
th {{ background: #f7fafc; font-size: 12px; color: #4a5568; }}
code {{ font-size: 11px; word-break: break-all; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 700; }}
.b-pass {{ background: #c6f6d5; color: #22543d; }} .b-fail {{ background: #fed7d7; color: #742a2a; }}
.b-skip {{ background: #fefcbf; color: #744210; }} .b-info {{ background: #bee3f8; color: #2a4365; }}
.filters {{ margin-bottom: 12px; display: flex; gap: 8px; }}
.filter-btn {{ border: 1px solid #cbd5e0; background: #fff; border-radius: 16px; padding: 5px 14px; cursor: pointer; font-size: 13px; }}
.filter-btn.active {{ background: #1a1a2e; color: #fff; border-color: #1a1a2e; }}
.card {{ background: #fff; border-radius: 8px; padding: 10px 14px; margin-bottom: 8px; border-left: 4px solid #cbd5e0; }}
.card[data-outcome="passed"] {{ border-left-color: #38a169; }} .card[data-outcome="failed"] {{ border-left-color: #e53e3e; }} .card[data-outcome="skipped"] {{ border-left-color: #d69e2e; }}
.card-top {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
.tname {{ font-family: Menlo, monospace; font-size: 12px; font-weight: 600; }}
.pill {{ background: #edf2f7; border-radius: 10px; padding: 1px 8px; font-size: 11px; color: #4a5568; }}
.dur {{ margin-left: auto; font-size: 11px; color: #718096; }}
.cls {{ font-size: 11px; color: #a0aec0; margin-top: 3px; }}
.err summary {{ cursor: pointer; font-size: 12px; color: #c53030; margin-top: 6px; }}
.err pre {{ background: #1a202c; color: #fed7d7; padding: 10px; border-radius: 6px; font-size: 11px; overflow-x: auto; white-space: pre-wrap; margin-top: 6px; }}
.shot summary {{ cursor: pointer; font-size: 12px; color: #2b6cb0; margin-top: 6px; }}
.shot img {{ max-width: 100%; border: 1px solid #e2e8f0; border-radius: 6px; margin-top: 6px; }}
.shot-missing {{ font-size: 11px; color: #b7791f; margin-top: 4px; }}
.footer {{ text-align: center; font-size: 11px; color: #a0aec0; margin-top: 24px; }}
</style>
</head>
<body>
<div class="header">
  <h1>{esc(blueprint.get("title") or blueprint.get("intake_id", "Test report"))}</h1>
  <div class="sub">Ticket: {ticket_text}{" &middot; " + esc(ticket.get("summary")) if ticket.get("summary") else ""}</div>
  <div class="sub">{meta}</div>
  {f'<div class="label">{esc(blueprint["label"])}</div>' if blueprint.get("label") else ""}
</div>
<div class="stats">
  <div class="stat"><div class="v">{total}</div><div class="k">Tests run</div></div>
  <div class="stat"><div class="v ok">{passed}</div><div class="k">Passed ({pass_pct})</div></div>
  <div class="stat"><div class="v bad">{failed}</div><div class="k">Failed</div></div>
  <div class="stat"><div class="v warn">{skipped}</div><div class="k">Skipped</div></div>
  <div class="stat"><div class="v">{len(rows)}</div><div class="k">Requirements</div></div>
  <div class="stat"><div class="v">{duration:.2f}s</div><div class="k">Duration</div></div>
</div>
{banner}
{section("Disagreements between intake and source", f"<ul>{dis_list}</ul>" if dis_list else "")}
{section("Failed tests", f"<ul>{failed_links}</ul>" if failed_links else "")}
{section("Requirement coverage", f"<table><tr><th>ID</th><th>Type</th><th>Scenario</th><th>Expected</th><th>Blueprint status</th><th>Pass / Fail / Skip</th><th>Result</th></tr>{req_table}</table>" if req_table else "")}
{section("Runs", f"<table><tr><th>Run</th><th>Kind</th><th>Status</th><th>Reason</th><th>Command</th></tr>{run_table}</table>" if run_table else "")}
<div class="section">
  <h2>Tests</h2>
  <div class="filters">
    <button class="filter-btn active" data-filter="all" onclick="filterTests('all')">All ({total})</button>
    <button class="filter-btn" data-filter="passed" onclick="filterTests('passed')">Passed ({passed})</button>
    <button class="filter-btn" data-filter="failed" onclick="filterTests('failed')">Failed ({failed})</button>
    <button class="filter-btn" data-filter="skipped" onclick="filterTests('skipped')">Skipped ({skipped})</button>
  </div>
  {cards or "<p>No tests were executed.</p>"}
</div>
{section("Source observations (reported, not asserted)", f"<ul>{obs_list}</ul>" if obs_list else "")}
{section("Not demonstrated", f"<ul>{nd_list}</ul>" if nd_list else "")}
<div class="footer">Generated by tdi-test-gen &middot; {esc(blueprint.get("intake_id", ""))}</div>
<script>
function filterTests(kind) {{
  document.querySelectorAll('.filter-btn').forEach(function (b) {{ b.classList.toggle('active', b.dataset.filter === kind); }});
  document.querySelectorAll('.card').forEach(function (c) {{ c.style.display = (kind === 'all' || c.dataset.outcome === kind) ? '' : 'none'; }});
}}
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--blueprint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--generated-at", default=None, help="timestamp text; default: now (UTC)")
    args = parser.parse_args(argv)

    blueprint = json.loads(args.blueprint.read_text(encoding="utf-8"))
    base_dir = args.blueprint.resolve().parent
    results = collect_results(blueprint, base_dir)
    generated_at = args.generated_at or datetime.datetime.now(datetime.timezone.utc).strftime("%d-%b-%Y %H:%M UTC")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(blueprint, results, generated_at, base_dir), encoding="utf-8")

    failed = sum(r["outcome"] == "failed" for r in results)
    skipped = sum(r["outcome"] == "skipped" for r in results)
    print(f"report: {args.out} ({len(results) - failed - skipped} passed, {failed} failed, {skipped} skipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
