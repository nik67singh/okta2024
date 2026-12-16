"""
Shared smoke-test report writer.

Produces a structured JSON + HTML report for smoke-test runs, capturing
HTTP status codes, response times, session continuity, and message content.

Usage
-----
    from tdi_ai_testing.smoke.smoke_report import SmokeReportWriter

    writer = SmokeReportWriter(bot_name="external_cs", env="dev", endpoint=BASE_URL)

    # Inside each test:
    writer.add_row(
        test_name="test_chat_wait_1_question",
        endpoint="/v1/chat/wait",
        method="POST",
        question="What is Okta?",
        http_status=200,
        session_id="abc-123",
        response_messages=["Okta is ..."],
        response_time_ms=1234.5,
        passed=True,
    )

    # After all tests:
    report_path = writer.write()
"""

from __future__ import annotations

import datetime
import json
from collections import Counter
from pathlib import Path
from typing import Any


class SmokeReportWriter:
    """Accumulates per-request smoke-test data and writes a JSON + HTML report."""

    def __init__(
        self,
        *,
        bot_name: str,
        env: str,
        endpoint: str,
        output_dir: str | Path = "reports",
    ) -> None:
        self.bot_name = bot_name
        self.env = env
        self.endpoint = endpoint.rstrip("/")
        self.output_dir = Path(output_dir)
        self._rows: list[dict[str, Any]] = []

    def has_rows(self) -> bool:
        """Return True if at least one row has been recorded."""
        return bool(self._rows)

    # ------------------------------------------------------------------ #
    # Reproduce payload helpers
    # ------------------------------------------------------------------ #

    def _curl_equivalent(self, row: dict) -> dict:
        """Build a curl-like reproduce payload for a smoke request."""
        body: dict[str, Any] = {"message": row["question"]}
        if row.get("session_id"):
            body["session_id"] = row["session_id"]
        return {
            "method": row["method"],
            "url": f"{self.endpoint}{row['endpoint']}",
            "headers": {"Content-Type": "application/json"},
            "body": body,
        }

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def add_row(
        self,
        *,
        test_name: str,
        endpoint: str,
        method: str = "POST",
        question: str = "",
        http_status: int | None = None,
        session_id: str = "",
        response_messages: list[str] | None = None,
        response_time_ms: float | None = None,
        passed: bool,
        error: str = "",
        logs: str = "",
    ) -> None:
        self._rows.append({
            "test_name": test_name,
            "endpoint": endpoint,
            "method": method,
            "question": question,
            "http_status": http_status,
            "session_id": session_id,
            "response_messages": response_messages or [],
            "response_time_ms": round(response_time_ms, 1) if response_time_ms is not None else None,
            "passed": passed,
            "error": error,
            "logs": logs,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })

    def write(self, filename: str | None = None) -> Path:
        """Write JSON + HTML reports to *output_dir* and return the JSON path."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

        fname = filename or f"smoke_report_{self.bot_name}.json"
        path = self.output_dir / fname

        passed = sum(1 for r in self._rows if r["passed"])
        failed = len(self._rows) - passed
        times = [r["response_time_ms"] for r in self._rows if r["response_time_ms"] is not None]
        avg_time = round(sum(times) / len(times), 1) if times else None
        status_counts = dict(Counter(r["http_status"] for r in self._rows if r["http_status"] is not None))

        report = {
            "meta": {
                "bot_name": self.bot_name,
                "env": self.env,
                "endpoint": self.endpoint,
                "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat() + "Z",
            },
            "summary": {
                "total_tests": len(self._rows),
                "passed": passed,
                "failed": failed,
                "avg_response_time_ms": avg_time,
                "status_codes": status_counts,
            },
            "rows": self._rows,
        }

        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        html_path = path.with_suffix(".html")
        html_path.write_text(self._render_html(report), encoding="utf-8")

        return path

    # ------------------------------------------------------------------ #
    # HTML rendering
    # ------------------------------------------------------------------ #

    @staticmethod
    def _esc(text: str) -> str:
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    def _render_html(self, report: dict) -> str:
        meta = report["meta"]
        summary = report["summary"]
        rows = report["rows"]

        pass_pct = round(summary["passed"] / summary["total_tests"] * 100) if summary["total_tests"] else 0
        avg_time = summary["avg_response_time_ms"] or 0

        _uid = [0]

        def _expandable(text: str, preview: int = 120) -> str:
            if len(text) <= preview:
                return self._esc(text)
            _uid[0] += 1
            uid = f"ex{_uid[0]}"
            cut = text.rfind(" ", 0, preview)
            if cut == -1:
                cut = preview
            head = text[:cut]
            return (
                f'<span id="h-{uid}">{self._esc(head)} '
                f'<a href="javascript:void(0)" onclick="exToggle(\'{uid}\',true)" '
                f'style="color:#2980b9;font-size:11px;text-decoration:none">more</a></span>'
                f'<span id="f-{uid}" style="display:none">{self._esc(text)} '
                f'<a href="javascript:void(0)" onclick="exToggle(\'{uid}\',false)" '
                f'style="color:#2980b9;font-size:11px;text-decoration:none">less</a></span>'
            )

        # Status code breakdown chips
        status_chips = ""
        for code, count in sorted(summary.get("status_codes", {}).items()):
            color = "#27ae60" if code == 200 else "#e74c3c"
            status_chips += (
                f'<div class="card"><div class="num" style="color:{color}">{count}</div>'
                f'<div class="label">HTTP {code}</div></div>'
            )

        row_html = ""
        for idx, r in enumerate(rows, start=1):
            status_color = "#27ae60" if r["passed"] else "#e74c3c"
            status_label = "PASS" if r["passed"] else "FAIL"
            http_badge = ""
            if r["http_status"] is not None:
                hc = "#27ae60" if r["http_status"] == 200 else "#e74c3c"
                http_badge = (
                    f'<span style="background:{hc};color:#fff;padding:2px 8px;'
                    f'border-radius:3px;font-size:12px">{r["http_status"]}</span>'
                )
            time_display = f'{r["response_time_ms"]:.0f} ms' if r["response_time_ms"] is not None else "—"
            messages_str = " | ".join(str(m) for m in r["response_messages"]) if r["response_messages"] else "—"
            error_cell = f'<span style="color:#e74c3c;font-size:12px">{self._esc(r["error"])}</span>' if r["error"] else "—"
            reproduce_json = self._esc(json.dumps(self._curl_equivalent(r), indent=2))

            logs_cell = _expandable(r.get("logs", "") or "", preview=80) if r.get("logs") else "—"

            row_html += f"""
        <tr>
          <td style="text-align:center">{idx}</td>
          <td><span style="background:{status_color};color:#fff;padding:2px 8px;border-radius:3px;font-size:12px">{status_label}</span></td>
          <td>{self._esc(r["test_name"])}</td>
          <td style="text-align:center">{http_badge}</td>
          <td style="text-align:center">{time_display}</td>
          <td style="font-size:12px">{self._esc(r.get("session_id", "") or "")}</td>
          <td>{_expandable(r.get("question", "") or "")}</td>
          <td>{_expandable(messages_str)}</td>
          <td style="font-size:12px;white-space:pre-wrap">{logs_cell}</td>
          <td>{error_cell}</td>
          <td>
            <details>
              <summary style="cursor:pointer;color:#2980b9;font-size:12px">curl</summary>
              <pre style="background:#f4f4f4;padding:8px;font-size:11px;overflow:auto;max-height:200px">{reproduce_json}</pre>
            </details>
          </td>
        </tr>"""

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Smoke Report — {self._esc(self.bot_name)}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; padding: 20px; background: #f9f9f9; color: #333; }}
    h1 {{ font-size: 20px; margin-bottom: 4px; }}
    .meta {{ font-size: 13px; color: #666; margin-bottom: 20px; }}
    .meta span {{ margin-right: 16px; }}
    .summary {{ display: flex; gap: 16px; margin-bottom: 24px; flex-wrap: wrap; }}
    .card {{ background: #fff; border-radius: 8px; padding: 16px 24px; box-shadow: 0 1px 4px rgba(0,0,0,.1); min-width: 120px; }}
    .card .num {{ font-size: 28px; font-weight: 700; }}
    .card .label {{ font-size: 12px; color: #888; margin-top: 2px; }}
    .pass {{ color: #27ae60; }}
    .fail {{ color: #e74c3c; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.1); font-size: 13px; }}
    th {{ background: #2c3e50; color: #fff; padding: 10px 12px; text-align: left; font-weight: 600; font-size: 12px; text-transform: uppercase; letter-spacing: .5px; }}
    td {{ padding: 10px 12px; vertical-align: top; border-bottom: 1px solid #eee; }}
    tr:last-child td {{ border-bottom: none; }}
    tr:hover td {{ background: #fafafa; }}
    details summary::-webkit-details-marker {{ display: none; }}
  </style>
  <script>
    function exToggle(id, expand) {{
      document.getElementById('h-' + id).style.display = expand ? 'none' : '';
      document.getElementById('f-' + id).style.display = expand ? ''     : 'none';
    }}
  </script>
</head>
<body>
  <h1>Smoke Report — {self._esc(self.bot_name)}</h1>
  <div class="meta">
    <span><strong>Bot:</strong> {self._esc(self.bot_name)}</span>
    <span><strong>Env:</strong> {self._esc(self.env)}</span>
    <span><strong>Endpoint:</strong> {self._esc(self.endpoint)}</span>
    <span><strong>Generated:</strong> {self._esc(meta["generated_at"])}</span>
  </div>

  <div class="summary">
    <div class="card"><div class="num">{summary["total_tests"]}</div><div class="label">Total requests</div></div>
    <div class="card"><div class="num pass">{summary["passed"]}</div><div class="label">Passed ({pass_pct}%)</div></div>
    <div class="card"><div class="num fail">{summary["failed"]}</div><div class="label">Failed</div></div>
    <div class="card"><div class="num" style="color:#2980b9">{avg_time:.0f} ms</div><div class="label">Avg response time</div></div>
    {status_chips}
  </div>

  <table>
    <thead>
      <tr>
        <th>#</th><th>Status</th><th>Test</th><th>HTTP</th><th>Time</th>
        <th>Session ID</th><th>Question</th><th>Response</th>
        <th>Logs</th><th>Error</th><th>Reproduce</th>
      </tr>
    </thead>
    <tbody>{row_html}
    </tbody>
  </table>
</body>
</html>"""
