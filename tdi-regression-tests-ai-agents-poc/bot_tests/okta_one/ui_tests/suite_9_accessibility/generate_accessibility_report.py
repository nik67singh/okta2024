#!/usr/bin/env python3
"""Consolidated axe-core HTML report for Okta One accessibility scans.

Reads every "<page_name>.json" written by pages/axe_helper.py under
reports/accessibility/ and renders one HTML report: a violations table up
front (the thing the business actually needs to review), a detailed "Failed"
breakdown per violation, and the passed/incomplete counts collapsed at the
bottom so they don't compete for attention.

Run standalone with:
    python3 bot_tests/okta_one/ui_tests/suite_9_accessibility/generate_accessibility_report.py
"""

from __future__ import annotations

import json
import os
import re
from html import escape
from pathlib import Path
from typing import Dict, List

_REPO_ROOT = Path(__file__).resolve().parents[4]
_RESULTS_DIR = _REPO_ROOT / "reports" / "accessibility"

_WCAG_LEVEL_RE = re.compile(r"^wcag(\d)(\d?)(a+)$")
_WCAG_SC_RE = re.compile(r"^wcag(\d)(\d?)(\d+)$")


def _humanize_wcag_tag(tag: str) -> str | None:
    """Turn an axe-core wcag tag into the "WCAG 2 Level A" / "WCAG 4.1.2" style."""
    m = _WCAG_LEVEL_RE.match(tag)
    if m:
        major, minor, level = m.groups()
        version = f"{major}.{minor}" if minor else major
        return f"WCAG {version} Level {level.upper()}"
    m = _WCAG_SC_RE.match(tag)
    if m:
        first, second, rest = m.groups()
        return f"WCAG {first}.{second or rest[0]}.{rest if second else rest[1:] or rest}"
    return None


def _wcag_summary(tags: List[str]) -> str:
    labels = [_humanize_wcag_tag(t) for t in tags]
    labels = [l for l in labels if l]
    return ", ".join(labels) if labels else "—"


def _load_page_results() -> List[Dict]:
    if not _RESULTS_DIR.exists():
        return []
    pages = []
    for path in sorted(_RESULTS_DIR.glob("*.json")):
        pages.append(json.loads(path.read_text()))
    return pages


def _violation_row(index: int, violation: Dict) -> str:
    return f"""
        <tr>
          <td>{index}</td>
          <td>{escape(violation.get('description', ''))}</td>
          <td>{escape(violation.get('id', ''))}</td>
          <td>{escape(_wcag_summary(violation.get('tags', [])))}</td>
          <td class="impact-{escape(violation.get('impact') or 'minor')}">{escape(violation.get('impact') or 'minor')}</td>
          <td>{len(violation.get('nodes', []))}</td>
        </tr>"""


def _violation_detail(index: int, violation: Dict) -> str:
    fixes = set()
    node_blocks = []
    for n, node in enumerate(violation.get("nodes", []), start=1):
        target = ", ".join(node.get("target", []))
        snippet = escape(node.get("html", ""))
        for item in node.get("all", []) + node.get("any", []) + node.get("none", []):
            msg = item.get("message")
            if msg:
                fixes.add(msg)
        node_blocks.append(f"""
          <div class="node-block">
            <p><strong>Element location ({n})</strong></p>
            <pre class="selector">{escape(target)}</pre>
            <p><strong>Element source</strong></p>
            <pre class="snippet">{snippet}</pre>
          </div>""")

    fix_list = "".join(f"<li>{escape(f)}</li>" for f in sorted(fixes)) or f"<li>{escape(violation.get('help', 'See axe-core documentation.'))}</li>"

    return f"""
    <div class="violation-detail">
      <h3>{index}. {escape(violation.get('description', ''))}</h3>
      <p class="rule-id">{escape(violation.get('id', ''))}
        <a href="{escape(violation.get('helpUrl', '#'))}" target="_blank" class="learn-more">Learn more</a>
      </p>
      <p class="help-text">{escape(violation.get('help', ''))}</p>
      <div class="detail-columns">
        <div class="left-col">{''.join(node_blocks)}</div>
        <div class="right-col">
          <p><strong>To solve this violation, you need to...</strong></p>
          <ul>{fix_list}</ul>
        </div>
      </div>
    </div>"""


def _page_section(page: Dict) -> str:
    violations = page.get("violations", [])
    passes = page.get("passes", [])
    incomplete = page.get("incomplete", [])
    page_name = page.get("page_name", "unknown_page")
    page_url = page.get("page_url", "")

    if violations:
        badge_class = "badge-fail"
        badge_text = f"{len(violations)} violation{'s' if len(violations) != 1 else ''}"
    else:
        badge_class = "badge-pass"
        badge_text = "0 violations"

    rows = "".join(_violation_row(i, v) for i, v in enumerate(violations, start=1))
    details = "".join(_violation_detail(i, v) for i, v in enumerate(violations, start=1))

    table_html = "" if not violations else f"""
      <table class="violations-table">
        <thead>
          <tr><th>#</th><th>Description</th><th>Axe rule ID</th><th>WCAG</th><th>Impact</th><th>Count</th></tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
      <h2 class="failed-heading">Failed</h2>
      {details}"""

    anchor = escape(page_name)
    return f"""
    <section class="page-section" id="{anchor}">
      <h1>Axe-core&reg; Accessibility Results — {escape(page_name.replace('_', ' ').title())}</h1>
      <p class="page-url">Page URL: <a href="{escape(page_url)}" target="_blank">{escape(page_url)}</a></p>
      <p>axe-core found <span class="badge {badge_class}">{badge_text}</span></p>
      {table_html}
      <details class="collapsible">
        <summary>axe returned {len(passes)} passed axe checks. Expand details on click</summary>
        <ul>{''.join(f"<li>{escape(p.get('id', ''))} — {escape(p.get('description', ''))}</li>" for p in passes)}</ul>
      </details>
      <details class="collapsible">
        <summary>axe returned {len(incomplete)} incomplete checks. Expand details on click</summary>
        <ul>{''.join(f"<li>{escape(i.get('id', ''))} — {escape(i.get('description', ''))}</li>" for i in incomplete)}</ul>
      </details>
    </section>"""


_STYLE = """
body { font-family: -apple-system, Arial, sans-serif; max-width: 1100px; margin: 40px auto; color: #1a1a2e; }
h1 { font-size: 1.8em; }
.page-url { color: #555; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 4px; font-weight: bold; color: #fff; }
.badge-fail { background: #d97706; }
.badge-pass { background: #16a34a; }
table.violations-table { width: 100%; border-collapse: collapse; margin: 16px 0; }
table.violations-table th, table.violations-table td { border: 1px solid #ddd; padding: 8px; text-align: left; font-size: 0.9em; }
table.violations-table th { background: #f3f4f6; }
.impact-critical { color: #b91c1c; font-weight: bold; }
.impact-serious { color: #c2410c; font-weight: bold; }
.impact-moderate { color: #b45309; }
.impact-minor { color: #6b7280; }
.failed-heading { border-bottom: 2px solid #1a1a2e; padding-bottom: 4px; }
.violation-detail { border: 1px solid #ddd; border-radius: 6px; padding: 16px; margin: 12px 0; }
.rule-id { color: #6b21a8; font-family: monospace; }
.learn-more { float: right; }
.detail-columns { display: flex; gap: 24px; }
.left-col, .right-col { flex: 1; }
pre.selector, pre.snippet { background: #f3f4f6; padding: 8px; border-radius: 4px; overflow-x: auto; white-space: pre-wrap; }
.collapsible { margin: 10px 0; background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 4px; padding: 8px 12px; }
.page-section { margin-bottom: 48px; border-bottom: 4px solid #e5e7eb; padding-bottom: 24px; }
.report-index { margin-bottom: 40px; padding-bottom: 24px; border-bottom: 4px solid #1a1a2e; }
.index-list { list-style: none; padding: 0; }
.index-list li { padding: 8px 0; border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between; }
.index-list a { font-weight: bold; color: #1a1a2e; text-decoration: none; }
.index-list a:hover { text-decoration: underline; }
"""


def _index_block(pages: List[Dict]) -> str:
    rows = []
    for page in pages:
        page_name = page.get("page_name", "unknown_page")
        title = page_name.replace("_", " ").title()
        count = len(page.get("violations", []))
        badge_class = "badge-fail" if count else "badge-pass"
        badge_text = f"{count} violation{'s' if count != 1 else ''}"
        rows.append(f"""
        <li>
          <a href="#{escape(page_name)}">Axe-core&reg; Accessibility Results — {escape(title)}</a>
          <span class="badge {badge_class}">{badge_text}</span>
        </li>""")
    return f"""
    <section class="report-index">
      <h1>Okta One — Accessibility Report</h1>
      <p>Pages scanned:</p>
      <ul class="index-list">{''.join(rows)}</ul>
    </section>"""


def generate_report(report_name: str | None = None) -> Path:
    pages = _load_page_results()
    if pages:
        index = _index_block(pages)
        sections = index + "".join(_page_section(p) for p in pages)
    else:
        sections = "<p>No accessibility scan results found.</p>"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Okta One — Accessibility Report</title>
  <style>{_STYLE}</style>
</head>
<body>
  {sections}
</body>
</html>"""

    report_name = report_name or os.environ.get("TEST_REPORT_NAME", "okta_one")
    output_path = _REPO_ROOT / "reports" / f"{report_name}_accessibility.html"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html)
    print(f"Accessibility report written to {output_path}")
    return output_path


if __name__ == "__main__":
    generate_report()
