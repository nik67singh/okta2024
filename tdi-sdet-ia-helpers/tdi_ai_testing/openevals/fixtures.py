"""Reusable OpenEvals pytest fixtures and runtime helpers."""

from __future__ import annotations

import os
from typing import Any

import pytest


def configure_openevals_runtime(test_config: Any) -> None:
    """Apply shared runtime environment variables from a test config object."""
    langsmith_api_key = os.environ.get("LANGSMITH_API_KEY") or os.environ.get("LANGCHAIN_API_KEY", "")
    langsmith_endpoint = getattr(test_config, "langsmith_endpoint", "")

    if langsmith_api_key:
        os.environ["LANGCHAIN_API_KEY"] = langsmith_api_key
        os.environ["LANGSMITH_API_KEY"] = langsmith_api_key

    if langsmith_endpoint:
        os.environ["LANGCHAIN_ENDPOINT"] = langsmith_endpoint
        os.environ["LANGSMITH_ENDPOINT"] = langsmith_endpoint
        os.environ["LANGCHAIN_API_URL"] = langsmith_endpoint

    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_PROJECT"] = getattr(test_config, "langsmith_project", "openevals")
    # Only set AWS_PROFILE when explicit session credentials (from CI/CD or
    # manual export) are NOT present.  If AWS_ACCESS_KEY_ID is already set,
    # boto3 should use those credentials directly.
    if not os.getenv("AWS_ACCESS_KEY_ID"):
        resolved_profile = getattr(test_config, "aws_profile", "")
        if resolved_profile:
            os.environ["AWS_PROFILE"] = resolved_profile
        else:
            os.environ.pop("AWS_PROFILE", None)
    os.environ["AWS_DEFAULT_REGION"] = getattr(test_config, "aws_region", "us-west-2")
    os.environ["USE_BEDROCK"] = "true"


@pytest.fixture
def skip_if_no_api_key(test_config):
    import boto3

    try:
        sts = boto3.client("sts", region_name=test_config.aws_region)
        sts.get_caller_identity()
    except Exception as exc:
        pytest.skip(f"AWS credentials not available: {exc}")


_RPT_CSS = (
    '<style scoped>'
    '.ed{margin:8px 0;padding:14px;border:1px solid #dee2e6;border-radius:6px;background:#f8f9fa;'
    'font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:13px}'
    '.ed h4{margin:0 0 10px;color:#212529;border-bottom:2px solid #0d6efd;padding-bottom:6px;font-size:14px}'
    '.ed table{width:100%;border-collapse:collapse;margin:8px 0}'
    '.ed th{background:#212529;color:#fff;padding:8px 10px;text-align:left;font-size:12px}'
    '.ed td{padding:7px 10px;border-bottom:1px solid #dee2e6;font-size:12px}'
    '.ed tr:nth-child(even){background:#e9ecef}'
    '.ed .shi{color:#198754;font-weight:700}'
    '.ed .smd{color:#e67e22;font-weight:700}'
    '.ed .slo{color:#dc3545;font-weight:700}'
    '.ed .bp{background:#198754;color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;display:inline-block}'
    '.ed .bf{background:#dc3545;color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;display:inline-block}'
    '.ed pre{background:#1e1e1e;color:#d4d4d4;padding:12px;border-radius:4px;font-family:monospace;'
    'font-size:11px;overflow-x:auto;white-space:pre-wrap;max-height:500px;overflow-y:auto}'
    '.ed .kv{display:grid;grid-template-columns:180px 1fr;gap:4px 12px;margin:8px 0}'
    '.ed .kv .k{font-weight:600;color:#495057}'
    '.ed .kv .v{color:#212529;word-break:break-word}'
    '</style>'
)


def _sc(value):
    if isinstance(value, bool):
        value = 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        css = "shi" if value >= 0.8 else "smd" if value >= 0.6 else "slo"
        return f'<span class="{css}">{value:.2f}</span>'
    return str(value)


def _badge(ok, label=None):
    if ok:
        text = label if label else "✅ PASS"
        return f'<span class="bp">{text}</span>'
    text = label if label else "❌ FAIL"
    return f'<span class="bf">{text}</span>'


def _html_detail(node, title, *, meta=None, table=None, json_data=None):
    import html as _html
    import json as _json

    html = _RPT_CSS + f'<div class="ed"><h4>{title}</h4>'

    if meta:
        html += '<div class="kv">'
        for key, value in meta:
            html += f'<div class="k">{_html.escape(str(key))}</div><div class="v">{value}</div>'
        html += '</div>'

    if table:
        headers, rows = table
        html += '<table><thead><tr>'
        html += ''.join(f'<th>{_html.escape(str(h))}</th>' for h in headers)
        html += '</tr></thead><tbody>'
        for row in rows:
            html += '<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>'
        html += '</tbody></table>'

    if json_data is not None:
        raw = _json.dumps(json_data, indent=2, default=str)
        html += f'<pre>{_html.escape(raw)}</pre>'

    html += '</div>'
    node.user_properties.append(("html", html))


class HtmlReporter:
    sc = staticmethod(_sc)
    badge = staticmethod(_badge)

    def __init__(self, node):
        self._node = node

    def detail(self, title, *, meta=None, table=None, json_data=None):
        _html_detail(self._node, title, meta=meta, table=table, json_data=json_data)


@pytest.fixture
def html_report(request):
    return HtmlReporter(request.node)
