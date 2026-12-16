"""
Human-readable HTML test report for a single Locust run.

generate_html_report() is called from locustfile.py's on_test_stop once a
run_record is fully built (see StageStatsCollector.to_json() for the shape of
run_record["results"]) and CONFIG["reporting"]["generate_reports"] is enabled.
The returned string is a single self-contained HTML document — charts are
rendered server-side with matplotlib and embedded as base64 PNGs — so it can
be uploaded to S3 and opened directly with no external assets.

This module has no Flask/S3/locust imports, matching slack.py's style, so it
can be unit tested by calling generate_html_report() with a plain dict.
"""
import base64
import html
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from tdi_ai_testing.locust.http_status import summarize as summarize_status_counts, summarize_by_endpoint

_BASE_CSS_PATH = Path(__file__).parent / "web_ui" / "base.css"


def _load_theme_colors(css_path: Path = _BASE_CSS_PATH) -> dict:
    """Parse the `:root { --name: #hex; ... }` custom-property block out of the web UI's
    base.css so this module's colors stay pinned to that single source of truth instead of
    drifting as an independently hardcoded copy."""
    root_block = re.search(r":root\s*\{(.*?)\}", css_path.read_text(), re.DOTALL)
    if not root_block:
        return {}
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]+)\s*;", root_block.group(1)))


_THEME = _load_theme_colors()
_BG = _THEME["bg"]
_BG_CARD = _THEME["bg-card"]
_RPS = _THEME["rps"]
_BG_RPS = _THEME["bg-rps"]
_STRESS = _THEME["stress"]
_BG_STRESS = _THEME["bg-stress"]
_BORDER = _THEME["border"]
_ACCENT = _THEME["accent"]
_BG_ACCENT = _THEME["bg-accent"]
_WARNING = _THEME["warning"]
_DANGER = _THEME["danger"]
_BG_DANGER = _THEME["bg-danger"]
_TEXT = _THEME["text"]
_TEXT_DIM = _THEME["text-dim"]
_TEXT_FAINT = _THEME["text-faint"]
_TEXT_MUTED = _THEME["text-muted"]
_PURPLE = _THEME["purple"]

_STAGE_TS_FORMAT = "%Y-%m-%d %H:%M:%S UTC"


def _parse_stage_ts(ts: str):
    """Parse a StageStatsCollector.to_json() timestamp string (e.g. "2026-01-01
    00:00:00 UTC"). Returns None for placeholder values ("-", "pending", "running")."""
    if not ts:
        return None
    try:
        return datetime.strptime(ts, _STAGE_TS_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _iso(ts: str) -> str:
    dt = _parse_stage_ts(ts)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z") if dt else ""


def _format_duration(results: list) -> str:
    starts = [d for d in (_parse_stage_ts(r.get("start_time")) for r in results) if d]
    ends = [d for d in (_parse_stage_ts(r.get("end_time")) for r in results) if d]
    if not starts or not ends:
        return "—"
    seconds = int((max(ends) - min(starts)).total_seconds())
    if seconds < 0:
        return "—"
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _status_breakdown_rows(breakdown: list) -> str:
    rows = []
    for row in breakdown:
        pill_class = "pass" if row["pass"] else "fail"
        pill_text = "PASS" if row["pass"] else "FAIL"
        rows.append(
            "<tr>"
            f"<td>{html.escape(row['code'])}</td>"
            f"<td>{html.escape(row['label'])}</td>"
            f'<td><span class="pill {pill_class}">{pill_text}</span></td>'
            f"<td>{row['count']}</td>"
            f"<td>{row['pct']}%</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _incomplete_by_endpoint(results: list) -> dict[str, int]:
    """Sum each stage's per-endpoint in_progress count across the whole run — these
    requests started but never got a logged response (success or failure) before the
    run ended, so they never show up in status_counts/summarize_by_endpoint at all."""
    totals: dict[str, int] = {}
    for r in results:
        for name, e in (r.get("endpoints") or {}).items():
            totals[name] = totals.get(name, 0) + e.get("in_progress", 0)
    return totals


def _endpoint_breakdown_sections(breakdown_by_endpoint: list, incomplete_by_endpoint: dict,
                                  endpoint_display_names: dict) -> str:
    """One <h3>{endpoint}</h3><table> per endpoint, plus a trailing "Incomplete" row for
    requests still in flight when the run stopped — these have no status code, so
    http_status.summarize_by_endpoint() never sees them. Percentages are
    recomputed against a grand total that includes the incomplete count, so every row in
    a section (status codes + incomplete) still sums to 100%."""
    breakdown_by_name = {
        endpoint_display_names.get(entry["endpoint"], entry["endpoint"]): entry["breakdown"]
        for entry in breakdown_by_endpoint
    }
    names = sorted(set(breakdown_by_name) | {n for n, c in incomplete_by_endpoint.items() if c})
    if not names:
        return "<p>No response data.</p>"
    sections = []
    for name in names:
        breakdown = breakdown_by_name.get(name, [])
        incomplete = incomplete_by_endpoint.get(name, 0)
        grand_total = sum(row["count"] for row in breakdown) + incomplete
        rows = [
            {**row, "pct": round(row["count"] / grand_total * 100, 1) if grand_total else 0}
            for row in breakdown
        ]
        rows_html = _status_breakdown_rows(rows)
        if incomplete:
            incomplete_pct = round(incomplete / grand_total * 100, 1) if grand_total else 0
            rows_html += (
                "<tr>"
                "<td>—</td>"
                "<td>Incomplete — started but did not finish within the run</td>"
                '<td><span class="pill incomplete">INCOMPLETE</span></td>'
                f"<td>{incomplete}</td>"
                f"<td>{incomplete_pct}%</td>"
                "</tr>"
            )
        sections.append(
            f"<h3>{html.escape(name)}</h3>"
            '<table class="status-breakdown-table">'
            "<thead><tr><th>Code</th><th>Description</th><th>Type</th>"
            "<th>Count</th><th>% of Total</th></tr></thead>"
            f"<tbody>{rows_html}</tbody>"
            "</table>"
        )
    return "\n".join(sections)


def _external_links(run_record: dict, environments: list | None) -> str | None:
    if not environments:
        return None, None
    host = run_record.get("host") or ""
    env_match = next((e for e in environments if e.get("host") and e["host"] in host), None)
    if not env_match:
        return None, None
    results = run_record.get("results") or []
    if not results:
        return None, None
    start_iso = _iso(results[0].get("start_time"))
    end_iso = _iso(results[-1].get("end_time"))
    if not start_iso or not end_iso:
        return None, None
    grafana_link = ""
    splunk_link = ""
    if env_match.get("grafana"):
        grafana_link = f"{env_match['grafana']}?orgId=1&from={start_iso}&to={end_iso}&timezone=utc"
    if env_match.get("splunk"):
        earliest = datetime.fromisoformat(start_iso).timestamp()
        latest = datetime.fromisoformat(end_iso).timestamp()
        splunk_link = f"{env_match['splunk']}?form.time_range.earliest={earliest}&form.time_range.latest={latest}"
    return grafana_link, splunk_link


def _fig_to_data_uri(fig) -> str:
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _style_axes(ax):
    ax.set_facecolor(_BG_CARD)
    ax.figure.set_facecolor(_BG_CARD)
    ax.tick_params(colors=_TEXT_DIM, labelsize=8)
    ax.xaxis.label.set_color(_TEXT_DIM)
    ax.yaxis.label.set_color(_TEXT_DIM)
    ax.title.set_color(_TEXT)
    for spine in ax.spines.values():
        spine.set_color(_BORDER)
    ax.grid(True, color=_BORDER, linewidth=0.6, alpha=0.6)


def _stage_positions(results: list):
    """Numeric x positions + string tick labels — plotting numbers instead of the
    stage-number strings directly avoids matplotlib treating the axis as categorical
    (which logs a noisy "Using categorical units..." INFO line per chart)."""
    return list(range(len(results))), [str(r.get("stage")) for r in results]


def _chart_rps(results: list, mode: str) -> str:
    xs, labels = _stage_positions(results)
    target = [r.get("rps_target") or 0 for r in results]
    actual = [r.get("actual_rps") or 0 for r in results]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.plot(xs, actual, marker="o", color=_ACCENT, label="Actual RPS")
    ax.set_xticks(xs, labels)
    ax.set_xlabel("Stage")
    ax.set_ylabel("RPS")

    if mode =="rps":
        ax.set_title("Target vs Actual RPS")
        ax.plot(xs, target, marker="o", color=_TEXT_DIM, linestyle="--", label="Target RPS")
    else:
        ax.set_title("Actual RPS")

    ax.legend(facecolor=_BG_CARD, labelcolor=_TEXT, fontsize=8, framealpha=0.4)
    _style_axes(ax)
    return _fig_to_data_uri(fig)


def _chart_success_rate(results: list, failure_threshold: float) -> str:
    xs, labels = _stage_positions(results)
    success_rate = [r.get("success_rate") or 0 for r in results]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.plot(xs, success_rate, marker="o", color=_ACCENT, label="Success rate")
    ax.axhline(failure_threshold, color=_DANGER, linestyle="--", linewidth=1,
               label=f"Fail below {failure_threshold:.0f}%")
    ax.set_xticks(xs, labels)
    ax.set_xlabel("Stage")
    ax.set_ylabel("Success %")
    ax.set_ylim(0, 105)
    ax.set_title("Success Rate per Stage")
    ax.legend(facecolor=_BG_CARD, labelcolor=_TEXT, fontsize=8, framealpha=0.4)
    _style_axes(ax)
    return _fig_to_data_uri(fig)


def _chart_latency(results: list) -> str:
    xs, labels = _stage_positions(results)
    avg_ms = [r.get("avg_ms") or 0 for r in results]
    p95_ms = [r.get("p95_ms") or 0 for r in results]
    p99_ms = [r.get("p99_ms") or 0 for r in results]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.plot(xs, avg_ms, marker="o", color=_ACCENT, label="Avg")
    ax.plot(xs, p95_ms, marker="o", color=_WARNING, label="P95")
    ax.plot(xs, p99_ms, marker="o", color=_DANGER, label="P99")
    ax.set_xticks(xs, labels)
    ax.set_xlabel("Stage")
    ax.set_ylabel("Response time (ms)")
    ax.set_title("Latency per Stage (successful requests)")
    ax.legend(facecolor=_BG_CARD, labelcolor=_TEXT, fontsize=8, framealpha=0.4)
    _style_axes(ax)
    return _fig_to_data_uri(fig)


_WHY_IT_MATTERS = """
Load testing measures whether the agent can keep serving correct, timely
responses as concurrent traffic and request rate increase — not just whether
it works for a single request. A stage-by-stage ramp shows the point where
latency starts climbing, error rates start rising, or throughput plateaus
below what was requested, which is exactly the information needed to know
if the agent is ready for a real traffic spike (a product launch, a
marketing push, a downstream retry storm) before it happens in production
instead of during it.
"""


def _stat_tile(label: str, value: str, extra_class: str = "") -> str:
    return (
        f'<div class="stat-tile {extra_class}">'
        f'<div class="stat-label">{html.escape(label)}</div>'
        f'<div class="stat-value">{value}</div>'
        f"</div>"
    )


def _endpoint_stage_table(endpoints: dict) -> str:
    """Per-endpoint stats breakdown for one stage (RPS/requests/latency), keyed by the
    friendly name from CONFIG["endpoints"] (e.g. "thread", "stream") — see
    StageStatsCollector._endpoint_breakdown() in locustfile.py for the shape.
    Returns "" for stages with no endpoint data — old history records predate
    per-endpoint tracking (see generate_html_report's backwards-compatibility note)."""
    if not endpoints:
        return ""
    rows = []
    for name, e in endpoints.items():
        requests = e.get("requests", 0)
        failures = e.get("failures", 0)
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(name))}</td>"
            f"<td>{e.get('actual_rps', 0)}</td>"
            f"<td>{requests}</td>"
            f"<td>{requests - failures}</td>"
            f"<td>{failures}</td>"
            f"<td>{e.get('success_rate', 0)}%</td>"
            f"<td>{e.get('avg_ms', 0)}</td>"
            f"<td>{e.get('p95_ms', 0)}</td>"
            f"<td>{e.get('p99_ms', 0)}</td>"
            f"<td>{e.get('all_avg_ms', 0)}</td>"
            f"<td>{e.get('all_p95_ms', 0)}</td>"
            f"<td>{e.get('all_p99_ms', 0)}</td>"
            f"<td>{e.get('ttft_avg_ms', 0)}</td>"
            f"<td>{e.get('ttft_p95_ms', 0)}</td>"
            f"<td>{e.get('ttft_p99_ms', 0)}</td>"
            "</tr>"
        )
    return (
        '<tr class="endpoint-details-row"><td colspan="10">'
        "<details><summary>Endpoint breakdown</summary>"
        '<table class="endpoint-table"><thead><tr>'
        "<th>Endpoint</th><th>RPS</th><th>Requests</th><th>OK</th><th>Failures</th><th>Success %</th>"
        "<th>Avg (200)</th><th>P95 (200)</th><th>P99 (200)</th>"
        "<th>Avg (all)</th><th>P95 (all)</th><th>P99 (all)</th>"
        "<th>Avg (TTFT)</th><th>P95 (TTFT)</th><th>P99 (TTFT)</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        "</details></td></tr>"
    )


def _stage_rows(results: list) -> str:
    rows = []
    for r in results:
        target = f"{r.get('rps_target')} rps" if r.get("rps_target") is not None else f"{r.get('target_users')} users"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(r.get('stage')))}</td>"
            f"<td>{html.escape(str(r.get('label', '')))}</td>"
            f"<td>{html.escape(target)}</td>"
            f"<td>{r.get('actual_rps', 0)}</td>"
            f"<td>{r.get('requests', 0)}</td>"
            f"<td>{r.get('failures', 0)}</td>"
            f"<td>{r.get('success_rate', 0)}%</td>"
            f"<td>{r.get('avg_ms', 0)}</td>"
            f"<td>{r.get('p95_ms', 0)}</td>"
            f"<td>{r.get('p99_ms', 0)}</td>"
            "</tr>"
        )
        endpoint_table = _endpoint_stage_table(r.get("endpoints") or {})
        if endpoint_table:
            rows.append(endpoint_table)
    return "\n".join(rows)


def generate_html_report(run_record: dict, environments: list | None = None,
                          failure_threshold: float = 20) -> str:
    """Render a self-contained HTML report for one Locust run.

    run_record is the same dict on_test_stop builds/uploads as results.json —
    see StageStatsCollector.to_json() for the exact shape of run_record["results"].
    """
    results = run_record.get("results") or []

    total_sent = run_record.get("total_sent", 0)
    total_ok = run_record.get("total_ok", 0)
    total_failures = run_record.get("total_failures", 0)
    total_incomplete = max(total_sent - total_ok - total_failures, 0)
    resolved = total_ok + total_failures
    success_rate_pct = (total_ok / resolved * 100) if resolved else 0
    failed = success_rate_pct < failure_threshold

    status_breakdown = summarize_status_counts(results)
    breakdown_by_endpoint = summarize_by_endpoint(results)
    incomplete_by_endpoint = _incomplete_by_endpoint(results)
    endpoint_display_names = {v: k for k, v in (run_record.get("endpoints") or {}).items()}
    pass_count = sum(row["count"] for row in status_breakdown if row["pass"])
    fail_count = sum(row["count"] for row in status_breakdown if not row["pass"])
    breakdown_total = pass_count + fail_count
    pass_pct = (pass_count / breakdown_total * 100) if breakdown_total else 0
    fail_pct = (fail_count / breakdown_total * 100) if breakdown_total else 0
    duration = _format_duration(results)
    grafana_link, splunk_link = _external_links(run_record, environments)

    agent = run_record.get("agent", "unknown")
    environment_label = run_record.get("environment") or run_record.get("host", "—")
    history_url = run_record.get("history_url", "")
    mode = run_record.get("mode", "unknown")
    timestamp = run_record.get("timestamp", "—").replace("T", " ")[:19]

    chartable_results = [r for r in results if r.get("chartable")]

    charts_html = ""
    if chartable_results:
        charts_html = f"""
        <div class="charts-grid">
          <img src="{_chart_rps(chartable_results, mode)}" alt={("Target vs actual " if mode == "rps" else "" ) + "RPS per stage"}>
          <img src="{_chart_success_rate(chartable_results, failure_threshold)}" alt="Success rate per stage">
          <img style="grid-column: 2 / span 2; justify-self: center;" src="{_chart_latency(chartable_results)}" alt="Latency per stage">
        </div>"""

    if grafana_link:
        grafana_html = f'<a href="{html.escape(grafana_link)}" target="_blank" rel="noopener noreferrer">View Grafana Dashboard ↗</a>'
    else:
        grafana_html = '<span class="stat-value" style="color:var(--text-faint);">N/A</span>'

    if splunk_link:
        splunk_html = f'<a href="{html.escape(splunk_link)}" target="_blank" rel="noopener noreferrer">View Splunk Dashboard ↗</a>'
    else:
        splunk_html = '<span class="stat-value" style="color:var(--text-faint);">N/A</span>'

    history_link_html = (
        f'<a href="{html.escape(history_url)}" target="_blank" rel="noopener noreferrer">View in History ↗</a>'
        if history_url else "—"
    )

    logs_url = run_record.get("logs_url", "")
    logs_link_html = (
        f'<a href="{html.escape(logs_url)}" target="_blank" rel="noopener noreferrer">View Logs ↗</a>'
        if logs_url else "—"
    )

    status_class = "red" if failed else "green"
    status_text = "FAILED" if failed else "PASSED"

    one_shot = "on" if run_record.get("one_shot", False) else "off"
    one_shot_tag = "green" if run_record.get("one_shot", False) else "red"

    auth_method = run_record.get("auth_method", "unknown")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Load Test Report — {html.escape(str(run_record.get('run_id', '')))}</title>
<style>
  :root {{
    --bg: {_BG}; --bg-card: {_BG_CARD}; --border: {_BORDER};
    --accent: {_ACCENT}; --danger: {_DANGER}; --text: {_TEXT}; --text-dim: {_TEXT_DIM};
    --bg-accent: {_BG_ACCENT}; --bg-danger: {_BG_DANGER}; --text-faint: {_TEXT_FAINT};
    --text-muted: {_TEXT_MUTED}; --rps: {_RPS}; --bg-rps: {_BG_RPS}; --stress: {_STRESS};
    --bg-stress: {_BG_STRESS}; --purple: {_PURPLE}; --warning: {_WARNING};
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: var(--bg); color: var(--text); font-family: -apple-system, Segoe UI, Roboto, sans-serif;
          padding: 2rem; max-width: 960px; margin: 0 auto; }}
  h1 {{ font-size: 1.4rem; margin-bottom: .25rem; }}
  h2 {{ font-size: 1.05rem; color: var(--accent); margin: 1.75rem 0 .75rem; }}
  h3 {{ font-size: .95rem; color: var(--text); margin: 1.25rem 0 .5rem; }}
  p {{ color: var(--text-dim); line-height: 1.6; }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .pass {{ background: var(--bg-accent); color: var(--accent); border: 1px solid var(--accent); }}
  .fail {{ background: var(--bg-danger); color: var(--danger); border: 1px solid var(--danger); }}
  .incomplete {{ background: rgba(196, 143, 224, .15); color: var(--warning); border: 1px solid var(--warning); }}
  .pill {{ display: inline-block; padding: .15rem .55rem; border-radius: 4px; font-size: .72rem; font-weight: 700; }}
  .stats-bar {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1rem 0; }}
  .stat-tile {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px;
                padding: .6rem .9rem; flex: 1 1 150px; }}
  .stat-label {{ font-size: .68rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: .05em; margin-bottom: .35rem; }}
  .stat-value {{ font-size: .9rem; font-weight: 600; overflow-wrap: anywhere; }}
  .tag {{ display: inline-block; padding: .2rem .6rem; border-radius: 4px;
            font-size: .75rem; font-weight: 600; }}
  .tag-rps {{ background: var(--bg-rps); color: var(--rps); border: 1px solid var(--rps); }}
  .tag-stress {{ background: var(--bg-stress); color: var(--stress); border: 1px solid var(--stress); }}
  .tag-green {{ background: var(--bg-accent); color: var(--accent); border: 1px solid var(--accent); }}
  .tag-red {{ background: var(--bg-danger); color: var(--danger); border: 1px solid var(--danger); }}
  table {{ width: 100%; border-collapse: collapse; background: var(--bg-card); border-radius: 8px;
           overflow: hidden; margin-bottom: 1rem; }}
  th {{ background: var(--border); padding: .5rem .2rem; text-align: left; font-size: .75rem; color: var(--accent); }}
  td {{ padding: .45rem .7rem; font-size: .82rem; border-bottom: 1px solid var(--border); }}
  .charts-grid {{ display: grid; grid-template-columns: repeat(4, 1fr);  gap: 1rem; align-items: center; }}
  .charts-grid img {{ max-width: 100%; grid-column: span 2; border-radius: 8px; background: var(--bg-card); }}
  .endpoint-details-row td {{ background: transparent; border-bottom: none; padding: 0 0 .5rem 0.2rem; }}
  .endpoint-details-row details {{ background: var(--bg-card); border: 1px solid var(--border);
                                    border-radius: 8px; padding: .3rem .7rem; }}
  .endpoint-details-row summary {{ cursor: pointer; font-size: .78rem; color: var(--text-dim);
                                    padding: .3rem 0; }}
  .endpoint-details-row .endpoint-table {{ margin: .5rem 0 .3rem; }}
  .status-breakdown-table {{ table-layout: fixed; }}
  .status-breakdown-table th:nth-child(1), .status-breakdown-table td:nth-child(1) {{ width: 10%; }}
  .status-breakdown-table th:nth-child(2), .status-breakdown-table td:nth-child(2) {{
    width: 45%; overflow-wrap: break-word;
  }}
  .status-breakdown-table th:nth-child(3), .status-breakdown-table td:nth-child(3) {{ width: 15%; }}
  .status-breakdown-table th:nth-child(4), .status-breakdown-table td:nth-child(4) {{ width: 15%; }}
  .status-breakdown-table th:nth-child(5), .status-breakdown-table td:nth-child(5) {{ width: 15%; }}
</style>
</head>
<body>
  <h1>Load Test Report</h1>
  <p>Run <code>{html.escape(str(run_record.get('run_id', '')))}</code></p>

  <div class="stats-bar">
    {_stat_tile("Status", f'<span class="tag tag-{status_class}">{status_text}</span>')}
    {_stat_tile("Mode", f'<span class="tag tag-{run_record.get("mode", "rps")}">{html.escape(mode).upper()}</span>')}
    {_stat_tile("One Shot", f'<span class="tag tag-{one_shot_tag}">{one_shot.upper()}</span>')}
    {_stat_tile("Auth Method", html.escape(str(auth_method)).upper())}
    {_stat_tile("Environment / Host", html.escape(str(environment_label)))}
    {_stat_tile("Timestamp", html.escape(str(timestamp)))}
    {_stat_tile("Success Rate", f"{success_rate_pct:.1f}%")}
    {_stat_tile("Agent", html.escape(str(agent)))}
    {_stat_tile("Duration", html.escape(duration))}
    {_stat_tile("History", history_link_html)}
    {_stat_tile("Logs", logs_link_html)}
    {_stat_tile("Grafana", grafana_html)}
    {_stat_tile("Splunk", splunk_html)}
  </div>

  <h2>Why this test matters</h2>
  <p>{_WHY_IT_MATTERS.strip()}</p>

  <h2>Totals</h2>
  <div class="stats-bar">
    {_stat_tile("Total Requests", str(total_sent))}
    {_stat_tile("Successes", str(total_ok))}
    {_stat_tile("Failures", str(total_failures))}
  </div>

  <div class="stats-bar">
    {_stat_tile("Passing Requests (2xx/3xx)", f"{pass_count} ({pass_pct:.1f}%)", "pass")}
    {_stat_tile("Failing Requests (4xx/5xx)", f"{fail_count} ({fail_pct:.1f}%)", "fail")}
    {_stat_tile("Incomplete Requests", str(total_incomplete), "incomplete")}
  </div>

  <p>
    <strong>Total Requests, Successes, and Failures</strong> reflect how each response was
    counted, which is defined by the test runner.
    <strong>Passing Requests and Failing Requests</strong> reflect the exact status
    returned from each response. A mismatch of these fields may reflect an issue with how
    responses are being counted as fails or successes: check how queries are sent for
    signs of incorrect response tracking.
  </p>

  <h2>Response Breakdown</h2>
  {_endpoint_breakdown_sections(breakdown_by_endpoint, incomplete_by_endpoint, endpoint_display_names)}

  <h2>Stages</h2>
  <table>
    <thead><tr>
      <th>Stage</th><th>Label</th><th>Target</th><th>Actual RPS</th><th>Requests</th>
      <th>Failures</th><th>Success %</th><th>Avg (ms)</th><th>P95 (ms)</th><th>P99 (ms)</th>
    </tr></thead>
    <tbody>{_stage_rows(results)}</tbody>
  </table>

  <h2>Charts</h2>
  {charts_html}
</body>
</html>"""
