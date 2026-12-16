"""Custom HTML report generator for Playwright UI tests.

Produces a self-contained HTML dashboard with:
  - Summary cards (total, passed, failed, duration)
  - Per-test rows with inline screenshots (no click to expand)
  - Failure details: full-page screenshot + trace link
  - Metadata: URL, browser, viewport
"""

from __future__ import annotations

import base64
import datetime
import json
from pathlib import Path
from typing import Any


class UITestReport:
    """Accumulate test results and render a rich HTML report."""

    def __init__(self, *, title: str = "UI Test Report", output_dir: str = "reports"):
        self.title = title
        self.output_dir = Path(output_dir)
        self._results: list[dict[str, Any]] = []
        self._start_time = datetime.datetime.now(datetime.timezone.utc)

    def add_result(
        self,
        *,
        name: str,
        passed: bool,
        duration_s: float,
        url: str = "",
        browser: str = "chromium",
        error: str = "",
        screenshot_png: bytes | None = None,
        full_page_screenshot_png: bytes | None = None,
        trace_path: str | None = None,
        assertions: list[dict] | None = None,
    ) -> None:
        self._results.append({
            "name": name,
            "passed": passed,
            "duration_s": round(duration_s, 2),
            "url": url,
            "browser": browser,
            "error": error,
            "screenshot_b64": base64.b64encode(screenshot_png).decode() if screenshot_png else None,
            "full_screenshot_b64": base64.b64encode(full_page_screenshot_png).decode() if full_page_screenshot_png else None,
            "trace_path": trace_path,
            "assertions": assertions or [],
        })

    def write(self, filename: str | None = None) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        fname = filename or "ui_report.html"
        path = self.output_dir / fname
        path.write_text(self._render(), encoding="utf-8")
        return path

    @staticmethod
    def _esc(text: str) -> str:
        return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _render(self) -> str:
        total = len(self._results)
        passed = sum(1 for r in self._results if r["passed"])
        failed = total - passed
        total_dur = sum(r["duration_s"] for r in self._results)
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%d-%b-%Y %H:%M:%S UTC")

        rows_html = ""
        for i, r in enumerate(self._results, 1):
            status_cls = "pass" if r["passed"] else "fail"
            status_label = "PASS" if r["passed"] else "FAIL"

            # -- Assertions table (what the test checked) --------------------------
            assertions_html = ""
            checks = r.get("assertions", [])
            if checks:
                rows_a = ""
                for c in checks:
                    rows_a += (
                        f'<tr><td class="check-icon">&#10003;</td>'
                        f'<td class="check-label">{self._esc(c["check"])}</td>'
                        f'<td class="check-actual">{self._esc(c.get("actual", ""))}</td></tr>'
                    )
                assertions_html = f'<table class="assertions">{rows_a}</table>'

            # -- Screenshot (always, thumbnail for pass; large for fail) ---------
            screenshot_html = ""
            if r["screenshot_b64"]:
                img_cls = "screenshot" if not r["passed"] else "screenshot thumb"
                screenshot_html = (
                    f'<img src="data:image/png;base64,{r["screenshot_b64"]}" '
                    f'class="{img_cls}" alt="screenshot" />'
                )

            # -- Failure extras (error, full-page screenshot, trace) -------------
            failure_html = ""
            if not r["passed"]:
                if r["error"]:
                    failure_html += (
                        f'<div class="error-box"><strong>Error:</strong><br>'
                        f'<pre>{self._esc(r["error"][:2000])}</pre></div>'
                    )
                if r["full_screenshot_b64"]:
                    failure_html += (
                        '<div class="extra-label">Full-page screenshot (scrolled)</div>'
                        f'<img src="data:image/png;base64,{r["full_screenshot_b64"]}" '
                        'class="screenshot full" alt="full page" />'
                    )
                if r["trace_path"]:
                    failure_html += (
                        f'<div class="trace-box">'
                        f'<strong>Trace:</strong> <code>{self._esc(r["trace_path"])}</code><br>'
                        f'<small>Debug: <code>playwright show-trace {self._esc(r["trace_path"])}</code></small>'
                        f'</div>'
                    )

            rows_html += f"""
        <div class="test-card {status_cls}">
          <div class="test-header">
            <span class="badge {status_cls}">{status_label}</span>
            <span class="test-name">{self._esc(r["name"])}</span>
            <span class="test-meta">{r["duration_s"]}s &nbsp;|&nbsp; {self._esc(r["browser"])} &nbsp;|&nbsp; {self._esc(r["url"])}</span>
          </div>
          <div class="test-body">
            {f'<div class="assertions-container">{assertions_html}</div>' if assertions_html else ''}
            {f'<div class="screenshot-container">{screenshot_html}</div>' if screenshot_html else ''}
          </div>
          {failure_html}
        </div>"""

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{self._esc(self.title)}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #f0f2f5; color: #1a1a2e; padding: 24px;
    }}
    .header {{
      background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
      color: #fff; padding: 28px 32px; border-radius: 12px;
      margin-bottom: 24px; box-shadow: 0 4px 12px rgba(0,0,0,.15);
    }}
    .header h1 {{ font-size: 22px; font-weight: 700; }}
    .header .subtitle {{ font-size: 13px; color: #a0aec0; margin-top: 4px; }}

    .summary {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 16px; margin-bottom: 28px;
    }}
    .card {{
      background: #fff; border-radius: 10px; padding: 20px;
      box-shadow: 0 2px 8px rgba(0,0,0,.06); text-align: center;
    }}
    .card .num {{ font-size: 32px; font-weight: 800; line-height: 1; }}
    .card .label {{ font-size: 12px; color: #718096; margin-top: 6px; text-transform: uppercase; letter-spacing: 0.5px; }}
    .card.pass-card .num {{ color: #38a169; }}
    .card.fail-card .num {{ color: #e53e3e; }}
    .card.total-card .num {{ color: #2b6cb0; }}
    .card.time-card .num {{ color: #805ad5; font-size: 24px; }}

    .test-card {{
      background: #fff; border-radius: 10px; margin-bottom: 16px;
      box-shadow: 0 2px 8px rgba(0,0,0,.06); overflow: hidden;
      border-left: 4px solid #e2e8f0;
    }}
    .test-card.pass {{ border-left-color: #38a169; }}
    .test-card.fail {{ border-left-color: #e53e3e; }}

    .test-header {{
      padding: 16px 20px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    }}
    .badge {{
      display: inline-block; padding: 4px 12px; border-radius: 6px;
      font-size: 11px; font-weight: 700; letter-spacing: 0.5px; text-transform: uppercase;
    }}
    .badge.pass {{ background: #c6f6d5; color: #22543d; }}
    .badge.fail {{ background: #fed7d7; color: #742a2a; }}
    .test-name {{ font-weight: 600; font-size: 14px; flex: 1; }}
    .test-meta {{ font-size: 12px; color: #a0aec0; }}

    .screenshot-container {{ padding: 0 20px 16px; }}
    .screenshot {{
      max-width: 100%; border: 1px solid #e2e8f0; border-radius: 8px;
      box-shadow: 0 2px 8px rgba(0,0,0,.08);
    }}
    .screenshot.full {{ margin-top: 12px; }}

    .error-box {{
      margin: 0 20px 12px; padding: 12px 16px; background: #fff5f5;
      border: 1px solid #feb2b2; border-radius: 8px; font-size: 13px;
    }}
    .error-box pre {{
      margin-top: 8px; font-size: 12px; white-space: pre-wrap;
      word-break: break-word; color: #742a2a; max-height: 200px; overflow: auto;
    }}
    .trace-box {{
      margin: 0 20px 16px; padding: 12px 16px; background: #fffff0;
      border: 1px solid #ecc94b; border-radius: 8px; font-size: 13px;
    }}
    .trace-box code {{ background: #f7fafc; padding: 2px 6px; border-radius: 4px; font-size: 12px; }}
    .test-body {{
      display: flex; gap: 20px; padding: 0 20px 16px; align-items: flex-start; flex-wrap: wrap;
    }}
    .assertions-container {{ flex: 1; min-width: 300px; }}
    .assertions {{
      width: 100%; font-size: 13px; border-collapse: collapse;
    }}
    .assertions td {{ padding: 6px 8px; border-bottom: 1px solid #edf2f7; vertical-align: top; }}
    .assertions tr:last-child td {{ border-bottom: none; }}
    .check-icon {{ color: #38a169; font-weight: 700; width: 20px; text-align: center; }}
    .check-label {{ font-weight: 500; color: #2d3748; }}
    .check-actual {{ color: #718096; font-family: "SF Mono", Consolas, monospace; font-size: 12px; word-break: break-word; }}
    .screenshot-container {{ flex-shrink: 0; }}
    .screenshot.thumb {{ max-width: 360px; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 2px 8px rgba(0,0,0,.06); }}
    .extra-label {{ padding: 4px 20px 0; font-size: 12px; font-weight: 600; color: #718096; }}

    .logs-section {{
      margin: 0 20px 16px; font-size: 13px;
    }}
    .logs-section summary {{
      cursor: pointer; font-weight: 600; color: #4a5568; padding: 8px 0;
      user-select: none;
    }}
    .logs-section summary:hover {{ color: #2b6cb0; }}
    .log-badge {{
      display: inline-block; padding: 2px 8px; border-radius: 10px;
      font-size: 11px; font-weight: 600; margin-left: 6px;
    }}
    .log-badge-error {{ background: #fed7d7; color: #742a2a; }}
    .log-badge-warn {{ background: #fefcbf; color: #744210; }}
    .log-badge-info {{ background: #e2e8f0; color: #4a5568; }}
    .log-container {{
      max-height: 300px; overflow: auto; background: #1a202c; border-radius: 8px;
      padding: 12px; margin-top: 8px;
    }}
    .log-line {{
      font-family: "SF Mono", "Fira Code", Consolas, monospace;
      font-size: 12px; padding: 3px 0; line-height: 1.5;
      border-bottom: 1px solid rgba(255,255,255,.05);
    }}
    .log-info {{ color: #a0aec0; }}
    .log-warn {{ color: #ecc94b; }}
    .log-error {{ color: #fc8181; }}

    .footer {{
      text-align: center; font-size: 12px; color: #a0aec0; margin-top: 24px; padding: 16px;
    }}
  </style>
</head>
<body>

<div class="header">
  <h1>{self._esc(self.title)}</h1>
  <div class="subtitle">Generated {now}</div>
</div>

<div class="summary">
  <div class="card total-card"><div class="num">{total}</div><div class="label">Total Tests</div></div>
  <div class="card pass-card"><div class="num">{passed}</div><div class="label">Passed ({round(passed/total*100) if total else 0}%)</div></div>
  <div class="card fail-card"><div class="num">{failed}</div><div class="label">Failed</div></div>
  <div class="card time-card"><div class="num">{total_dur:.1f}s</div><div class="label">Total Duration</div></div>
</div>

{rows_html}

<div class="footer">Playwright UI Test Report &mdash; AI Testing Framework</div>

</body>
</html>"""
