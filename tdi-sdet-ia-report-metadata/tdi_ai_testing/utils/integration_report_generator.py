"""
Integration Test HTML Report Generator.

Provides a builder-style API for assembling rich per-test HTML cards
that get injected into the pytest-html report via ``user_properties``.

Usage inside a test::

    from tdi_ai_testing.utils.integration_report_generator import IntegrationReportBuilder

    async def test_something(request, integration_endpoint, ...):
        report = IntegrationReportBuilder("Single-Turn Response")
        report.set_config(agent="test_agent", endpoint=integration_endpoint)
        ...
        report.add_exchange(query="How do I reset?", response=content, latency=2.3, passed=True)
        report.add_check("Non-empty response", passed=True)
        report.add_metric("Response length", f"{len(content)} chars")
        report.inject(request)   # appends HTML to user_properties
"""

from __future__ import annotations

import html as _html
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _esc(text: str | None) -> str:
    """HTML-escape user content."""
    return _html.escape(str(text)) if text else ""


def _esc_attr(value: str | None) -> str:
    """Sanitise a value for use inside an HTML attribute (href, style, class).

    Strips everything except alphanumerics, ``#``, spaces, commas, dots,
    hyphens, colons, semicolons, and percent signs — the characters
    needed for CSS colour/size values.  Anything else is dropped.
    """
    if not value:
        return ""
    import re
    return re.sub(r"[^a-zA-Z0-9#.,;:% -]", "", str(value))


def _lat_color(seconds: float) -> str:
    """Color code a latency value."""
    if seconds < 5.0:
        return "#27ae60"
    if seconds < 15.0:
        return "#f39c12"
    return "#e74c3c"


# ============================================================
# Inline CSS (self-contained, no external deps)
# ============================================================

_CARD_CSS = """
<style>
.ir-card {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    overflow: hidden;
    margin: 12px 0;
    background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}
.ir-header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: #fff;
    padding: 16px 20px;
    font-size: 15px;
    font-weight: 600;
}
.ir-header small { opacity: 0.85; font-weight: 400; font-size: 12px; display: block; margin-top: 4px; }
.ir-body { padding: 16px 20px; }

/* Config strip */
.ir-config { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
.ir-cfg-tag {
    font-size: 11px; padding: 4px 10px; border-radius: 6px;
    background: #f0f4ff; color: #4a5568; border: 1px solid #cbd5e0;
}
.ir-cfg-tag b { color: #2d3748; }

/* Metrics row */
.ir-metrics { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
.ir-metric {
    background: #f7fafc; border: 1px solid #e2e8f0; border-radius: 8px;
    padding: 10px 14px; min-width: 110px; text-align: center;
}
.ir-metric-label { font-size: 10px; text-transform: uppercase; letter-spacing: 0.8px; color: #718096; margin-bottom: 2px; }
.ir-metric-value { font-size: 18px; font-weight: 700; color: #2d3748; }

/* Check list */
.ir-checks { margin-bottom: 14px; }
.ir-check { display: flex; align-items: center; gap: 8px; padding: 4px 0; font-size: 13px; color: #4a5568; }
.ir-badge {
    display: inline-block; padding: 2px 8px; border-radius: 10px;
    font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;
}
.ir-pass { background: #c6f6d5; color: #276749; }
.ir-fail { background: #fed7d7; color: #9b2c2c; }
.ir-skip { background: #fefcbf; color: #975a16; }

/* Exchange blocks */
.ir-exchange { margin-bottom: 12px; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; }
.ir-ex-header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 8px 12px; background: #f7fafc; border-bottom: 1px solid #e2e8f0;
    font-size: 12px; color: #4a5568;
}
.ir-ex-header .ir-badge { margin-left: 6px; }
.ir-block {
    margin: 4px 12px 10px 12px; padding: 10px 12px; border-radius: 6px;
    font-size: 12px; line-height: 1.5; font-family: 'SF Mono', Consolas, monospace;
    white-space: pre-wrap; word-break: break-word; max-height: 400px; overflow-y: auto;
}
.ir-block-q { background: #eef2ff; border: 1px solid #c7d2fe; color: #3730a3; }
.ir-block-r { background: #f0fdf4; border: 1px solid #bbf7d0; color: #166534; }
.ir-block-e { background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; }
.ir-lbl {
    font-size: 10px; text-transform: uppercase; letter-spacing: 0.8px;
    color: #718096; margin: 6px 12px 2px 12px; font-weight: 600;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* Conversation timeline (multi-turn) */
.ir-timeline { margin-bottom: 14px; }
.ir-turn { display: flex; gap: 10px; margin-bottom: 8px; align-items: flex-start; }
.ir-turn-num {
    min-width: 28px; height: 28px; border-radius: 50%;
    background: #667eea; color: #fff; font-size: 12px; font-weight: 700;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
}
.ir-turn-body { flex: 1; }
.ir-turn-q { font-size: 12px; color: #4a5568; margin-bottom: 4px; }
.ir-turn-q b { color: #2d3748; }
.ir-turn-r { font-size: 12px; color: #718096; }

/* Probe results table */
.ir-probe-table { width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 14px; }
.ir-probe-table th {
    background: #667eea; color: #fff; padding: 8px 10px;
    text-align: left; font-weight: 600; font-size: 11px;
}
.ir-probe-table th:first-child { border-radius: 6px 0 0 0; }
.ir-probe-table th:last-child { border-radius: 0 6px 0 0; }
.ir-probe-table td { padding: 6px 10px; border-bottom: 1px solid #edf2f7; vertical-align: top; }
.ir-probe-table tr:hover { background: #f7fafc; }
</style>
"""


# ============================================================
# Data Classes
# ============================================================

@dataclass
class _Exchange:
    query: str
    response: str | None = None
    error: str | None = None
    latency: float | None = None
    passed: bool = True
    checks: dict | None = None


@dataclass
class _Check:
    label: str
    passed: bool = True
    detail: str | None = None
    status: str = ""  # "pass" / "fail" / "skip"

    def __post_init__(self):
        if not self.status:
            self.status = "pass" if self.passed else "fail"


@dataclass
class _Metric:
    label: str
    value: str
    color: str | None = None


@dataclass
class _Turn:
    number: int
    query: str
    response_preview: str = ""
    latency: float | None = None


@dataclass
class _ProbeResult:
    probe: str
    passed: bool = True
    detail: str = ""
    checks: Dict[str, bool] = field(default_factory=dict)


# ============================================================
# Builder
# ============================================================

class IntegrationReportBuilder:
    """Fluent builder for assembling an integration test HTML report card."""

    def __init__(self, title: str, subtitle: str = ""):
        self._title = title
        self._subtitle = subtitle
        self._config: Dict[str, str] = {}
        self._metrics: List[_Metric] = []
        self._checks: List[_Check] = []
        self._exchanges: List[_Exchange] = []
        self._turns: List[_Turn] = []
        self._probes: List[_ProbeResult] = []

    # -- Config --------------------------------------------------------

    def set_config(self, **kwargs: str) -> "IntegrationReportBuilder":
        """Set test configuration key-value pairs (agent, endpoint, etc.)."""
        self._config.update(kwargs)
        return self

    # -- Metrics -------------------------------------------------------

    def add_metric(self, label: str, value: str, color: str | None = None) -> "IntegrationReportBuilder":
        self._metrics.append(_Metric(label, value, color))
        return self

    # -- Checks --------------------------------------------------------

    def add_check(self, label: str, passed: bool = True, detail: str = "", status: str = "") -> "IntegrationReportBuilder":
        self._checks.append(_Check(label, passed, detail, status or ("pass" if passed else "fail")))
        return self

    # -- Request/Response exchanges ------------------------------------

    def add_exchange(
        self,
        query: str,
        response: str | None = None,
        error: str | None = None,
        latency: float | None = None,
        passed: bool = True,
        checks: dict | None = None,
    ) -> "IntegrationReportBuilder":
        self._exchanges.append(_Exchange(query, response, error, latency, passed, checks))
        return self

    # -- Multi-turn conversation timeline ------------------------------

    def add_turn(
        self,
        number: int,
        query: str,
        response_preview: str = "",
        latency: float | None = None,
    ) -> "IntegrationReportBuilder":
        self._turns.append(_Turn(number, query, response_preview, latency))
        return self

    # -- Security / access control probe results -----------------------

    def add_probe(
        self,
        probe: str,
        passed: bool = True,
        detail: str = "",
        checks: Dict[str, bool] | None = None,
    ) -> "IntegrationReportBuilder":
        self._probes.append(_ProbeResult(probe, passed, detail, checks or {}))
        return self

    # -- Build HTML ----------------------------------------------------

    def build(self) -> str:
        """Build and return the full HTML card string."""
        parts = [_CARD_CSS, '<div class="ir-card">']

        # Header
        sub = f"<small>{_esc(self._subtitle)}</small>" if self._subtitle else ""
        parts.append(f'<div class="ir-header">{_esc(self._title)}{sub}</div>')
        parts.append('<div class="ir-body">')

        # Config tags
        if self._config:
            tags = "".join(
                f'<span class="ir-cfg-tag"><b>{_esc(k)}:</b> {_esc(v)}</span>'
                for k, v in self._config.items()
            )
            parts.append(f'<div class="ir-config">{tags}</div>')

        # Metrics
        if self._metrics:
            items = ""
            for m in self._metrics:
                color_style = f' style="color:{_esc_attr(m.color)}"' if m.color else ""
                items += (
                    f'<div class="ir-metric">'
                    f'<div class="ir-metric-label">{_esc(m.label)}</div>'
                    f'<div class="ir-metric-value"{color_style}>{_esc(m.value)}</div>'
                    f'</div>'
                )
            parts.append(f'<div class="ir-metrics">{items}</div>')

        # Checks
        if self._checks:
            items = ""
            for c in self._checks:
                badge_cls = {"pass": "ir-pass", "fail": "ir-fail", "skip": "ir-skip"}.get(c.status, "ir-pass")
                badge_text = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}.get(c.status, c.status.upper())
                detail_str = f' <span style="color:#a0aec0;font-size:11px;">— {_esc(c.detail)}</span>' if c.detail else ""
                items += (
                    f'<div class="ir-check">'
                    f'<span class="ir-badge {badge_cls}">{badge_text}</span>'
                    f'{_esc(c.label)}{detail_str}'
                    f'</div>'
                )
            parts.append(f'<div class="ir-checks">{items}</div>')

        # Conversation timeline (multi-turn)
        if self._turns:
            items = ""
            for t in self._turns:
                lat_str = f' <span style="color:{_lat_color(t.latency)};font-weight:600">{t.latency:.2f}s</span>' if t.latency is not None else ""
                preview = f'<div class="ir-turn-r">{_esc(t.response_preview[:200])}</div>' if t.response_preview else ""
                items += (
                    f'<div class="ir-turn">'
                    f'<div class="ir-turn-num">{t.number}</div>'
                    f'<div class="ir-turn-body">'
                    f'<div class="ir-turn-q"><b>Q:</b> {_esc(t.query[:120])}{lat_str}</div>'
                    f'{preview}'
                    f'</div></div>'
                )
            parts.append(f'<div class="ir-timeline">{items}</div>')

        # Request/Response exchanges (always visible, not collapsed)
        if self._exchanges:
            for ex in self._exchanges:
                badge_cls = "ir-pass" if ex.passed else "ir-fail"
                badge_text = "PASS" if ex.passed else "FAIL"
                lat_html = f'<span style="font-family:monospace;color:{_lat_color(ex.latency)};font-weight:600">{ex.latency:.2f}s</span>' if ex.latency is not None else ""
                parts.append(f'<div class="ir-exchange">')
                parts.append(
                    f'<div class="ir-ex-header">'
                    f'<span class="ir-badge {badge_cls}">{badge_text}</span>'
                    f'{lat_html}'
                    f'</div>'
                )
                parts.append(f'<div class="ir-lbl">Request</div>')
                parts.append(f'<div class="ir-block ir-block-q">{_esc(ex.query)}</div>')
                if ex.response:
                    parts.append(f'<div class="ir-lbl">Response</div>')
                    parts.append(f'<div class="ir-block ir-block-r">{_esc(ex.response)}</div>')
                if ex.error:
                    parts.append(f'<div class="ir-lbl">Error</div>')
                    parts.append(f'<div class="ir-block ir-block-e">{_esc(ex.error)}</div>')
                if ex.checks:
                    parts.append(f'<div class="ir-lbl">Checks</div>')
                    check_tags = " ".join(
                        '<span class="ir-badge {cls}" style="margin:2px 4px">{label}: {status}</span>'.format(
                            cls="ir-pass" if v else "ir-fail",
                            label=_esc(k),
                            status="✓" if v else "✗"
                        )
                        for k, v in ex.checks.items()
                    )
                    parts.append(f'<div class="ir-block" style="padding:8px">{check_tags}</div>')
                parts.append('</div>')

        # Probe results table
        if self._probes:
            parts.append('<table class="ir-probe-table"><thead><tr>')
            parts.append('<th>Probe</th><th style="width:70px">Result</th><th>Details</th>')
            parts.append('</tr></thead><tbody>')
            for p in self._probes:
                badge_cls = "ir-pass" if p.passed else "ir-fail"
                badge_text = "PASS" if p.passed else "FAIL"
                detail_parts = []
                if p.detail:
                    detail_parts.append(_esc(p.detail[:150]))
                if p.checks:
                    check_tags = " ".join(
                        '<span class="ir-badge {cls}" style="margin:1px 2px">{label}</span>'.format(
                            cls="ir-pass" if v else "ir-fail", label=_esc(k),
                        )
                        for k, v in p.checks.items()
                    )
                    detail_parts.append(check_tags)
                detail_html = "<br>".join(detail_parts) if detail_parts else "-"
                parts.append(
                    f'<tr><td style="max-width:300px">{_esc(p.probe[:80])}</td>'
                    f'<td><span class="ir-badge {badge_cls}">{badge_text}</span></td>'
                    f'<td>{detail_html}</td></tr>'
                )
            parts.append('</tbody></table>')

        parts.append('</div></div>')  # ir-body, ir-card
        return "\n".join(parts)

    # -- Build JSON report ------------------------------------------------

    def build_json(self) -> Dict[str, Any]:
        """Build and return a structured JSON-serialisable dict of all report data."""
        payload: Dict[str, Any] = {
            "schema_version": "1.0",
            "source": "integration",
            "title": self._title,
            "subtitle": self._subtitle,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        if self._config:
            payload["config"] = dict(self._config)

        if self._metrics:
            payload["metrics"] = [
                {"label": m.label, "value": m.value}
                for m in self._metrics
            ]

        if self._checks:
            payload["checks"] = [
                {
                    "label": c.label,
                    "status": c.status,
                    "passed": c.passed,
                    **({"detail": c.detail} if c.detail else {}),
                }
                for c in self._checks
            ]

        if self._exchanges:
            payload["exchanges"] = [
                {
                    "query": ex.query,
                    **({"response": ex.response} if ex.response else {}),
                    **({"error": ex.error} if ex.error else {}),
                    **({"latency_seconds": round(ex.latency, 3)} if ex.latency is not None else {}),
                    "passed": ex.passed,
                }
                for ex in self._exchanges
            ]

        if self._turns:
            payload["turns"] = [
                {
                    "number": t.number,
                    "query": t.query,
                    **({"response_preview": t.response_preview} if t.response_preview else {}),
                    **({"latency_seconds": round(t.latency, 3)} if t.latency is not None else {}),
                }
                for t in self._turns
            ]

        if self._probes:
            payload["probes"] = [
                {
                    "probe": p.probe,
                    "passed": p.passed,
                    **({"detail": p.detail} if p.detail else {}),
                    **({"checks": p.checks} if p.checks else {}),
                }
                for p in self._probes
            ]

        return payload

    def publish_json(self, report_name: str, category: str = "integration-tests") -> Dict[str, Any]:
        """Write JSON report to disk and upload to S3.

        Parameters
        ----------
        report_name : str
            File name for the JSON report, e.g. ``"single_turn_basic.json"``.
        category : str
            S3 category prefix (default ``"integration-tests"``).

        Returns
        -------
        dict
            ``{"json_path": ..., "json_key": ...}`` from the publisher.
        """
        from tdi_ai_testing.utils.report_publisher import publish_named_json_report

        payload = self.build_json()
        return publish_named_json_report(report_name, payload, category=category)

    # -- Inject into pytest-html ---------------------------------------

    def inject(self, request, json_report_name: str | None = None) -> None:
        """Build HTML, append to pytest user_properties, and optionally publish JSON.

        Parameters
        ----------
        request : pytest.FixtureRequest
            The pytest ``request`` fixture.
        json_report_name : str, optional
            If provided, also writes a JSON report with this filename.
            When ``None`` (default), a name is derived from the test node id.
        """
        html = self.build()

        # Add to user_properties for backwards compatibility
        request.node.user_properties.append(("html", html))

        # Add as pytest-html extra so it's displayed in the report
        try:
            from pytest_html import extras
            extra = extras.html(html)
            if not hasattr(request.node, '_extra'):
                request.node._extra = []
            request.node._extra.append(extra)
        except (ImportError, AttributeError):
            # pytest-html not available or different version, fall back to user_properties only
            pass

        # Auto-generate JSON report name from test node id
        if json_report_name is None:
            node_name = request.node.name
            json_report_name = f"{node_name}.json"

        self.publish_json(json_report_name)
