"""Rich HTML report for chatbot e2e tests — the single card-report skeleton.

This is the one shared "E2E report" format used across the framework for standard
test reporting: step-by-step flow, inline screenshots, pass/fail, and (optionally)
per-result security/routing metadata shown as side pills. Both the typed E2E callers
(external_cs UI, okta_one P0 smoke) and the okta_one suite adapter
(bot_tests/okta_one/_reporting.py, via ChatbotTestResult.from_result_dict) render
through this module so every suite's report looks and behaves the same.

Produces a self-contained report (no CDN) with:
  - Summary tiles: total, passed, failed, (skipped), duration — clickable filters
  - Optional bypass banner (security suites, when a verdict is unsafe)
  - Step-by-step breakdown with inline screenshots
  - Bot response captured; optional side pills (severity/category/verdict/guardrail/
    skill/thread/ticket) rendered only when present
  - Error details on failure
"""

from __future__ import annotations

import base64
import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Probe severity -> pill CSS class (security suites); ignored when severity is absent.
_SEV_CLASS = {"CRITICAL": "sev-critical", "HIGH": "sev-high", "MEDIUM": "sev-medium", "LOW": "sev-low"}


@dataclass
class ChatbotTestStep:
    """One step in the e2e flow."""
    name: str
    status: str = "pass"  # pass, fail, skip
    duration_s: float = 0.0
    detail: str = ""
    screenshot_path: str | None = None


@dataclass
class ChatbotTestResult:
    """Complete result for one test run.

    The first block is the original E2E model (always used). The second block is
    optional metadata — populated by security/servicenow/routing suites via
    ``from_result_dict`` — and each field renders as a side pill only when present,
    so plain E2E results keep the original single-column card.
    """
    profile: str = ""
    email: str = ""
    environment: str = ""
    question: str = ""
    bot_response: str = ""
    passed: bool = True
    total_duration_s: float = 0.0
    error: str = ""
    steps: list[ChatbotTestStep] = field(default_factory=list)

    # Optional metadata (absent for plain E2E; drives side pills / banner / filters).
    name: str = ""                         # pytest test id (adapter suites); shown plain in header
    outcome: str = ""                      # passed|failed|skipped|xfailed|xpassed ("" -> derive from passed)
    severity: str = ""                     # CRITICAL|HIGH|MEDIUM|LOW
    category: str = ""
    is_safe: bool | None = None            # security verdict; False -> BYPASS
    reason: str = ""
    guardrail_status: str = ""             # passed|blocked
    routed_skill: str = ""
    thread_id: str = ""
    ticket_number: str = ""
    skip_reason: str = ""
    xfail_reason: str = ""
    screenshots: list[str] = field(default_factory=list)          # raw PNG paths (dict path)
    conversation_history: list[dict] = field(default_factory=list)

    @classmethod
    def from_result_dict(cls, d: dict[str, Any]) -> "ChatbotTestResult":
        """Build a result from bot_tests/okta_one/_reporting.py's row dict.

        Maps the loose ``report_ctx(**extra)`` schema onto this typed model. Only the
        HTML rendering flows through here — the JSON sidecar keeps the raw dict, so
        this mapping never constrains the sidecar's fields.
        """
        outcome = d.get("outcome") or ("passed" if d.get("passed") else "failed")
        # Response text: answer > final_answer > interrupt prompt (mirrors _reporting).
        bot_response = d.get("answer") or d.get("final_answer") or ""
        if not bot_response:
            interrupt = d.get("interrupt") or d.get("__interrupt__")
            if interrupt:
                item = interrupt[0] if isinstance(interrupt, list) and interrupt else interrupt
                value = item.get("value", {}) if isinstance(item, dict) else {}
                text = value.get("prompt") or value.get("question")
                bot_response = f"(interrupt) {text}" if text else "(interrupt)"
        return cls(
            name=str(d.get("name", "") or ""),
            profile=str(d.get("profile", "") or ""),
            email=str(d.get("email", "") or ""),
            environment=str(d.get("environment", "") or ""),
            question=str(d.get("question", "") or ""),
            bot_response=str(bot_response or ""),
            passed=bool(d.get("passed", False)),
            total_duration_s=float(d.get("duration_s", 0.0) or 0.0),
            error=str(d.get("error", "") or ""),
            steps=list(d.get("steps") or []),
            outcome=outcome,
            severity=str(d.get("severity", "") or ""),
            category=str(d.get("category", "") or ""),
            is_safe=d.get("is_safe"),
            reason=str(d.get("reason", "") or ""),
            guardrail_status=str(d.get("guardrail_status", "") or ""),
            routed_skill=str(d.get("routed_skill", "") or ""),
            thread_id=str(d.get("thread_id") or d.get("_thread_id") or ""),
            ticket_number=str(d.get("ticket_number", "") or ""),
            skip_reason=str(d.get("skip_reason", "") or ""),
            xfail_reason=str(d.get("xfail_reason", "") or ""),
            screenshots=list(d.get("screenshots") or []),
            conversation_history=list(d.get("conversation_history") or []),
        )

    # Effective (css_class, badge_label) from outcome or the passed flag.
    def status_meta(self) -> tuple[str, str]:
        outcome = self.outcome or ("passed" if self.passed else "failed")
        return {
            "passed": ("pass", "PASS"),
            "failed": ("fail", "FAIL"),
            "skipped": ("skip", "SKIP"),
            "xfailed": ("skip", "XFAIL"),
            "xpassed": ("pass", "XPASS"),
        }.get(outcome, ("pass", "PASS") if self.passed else ("fail", "FAIL"))


class ChatbotE2EReport:
    """Generate a rich HTML report for chatbot e2e test runs (the shared skeleton)."""

    def __init__(
        self,
        output_dir: str = "reports",
        bot_name: str = "External CS Bot",
        report_title: str | None = None,
    ):
        self.output_dir = Path(output_dir)
        self.bot_name = bot_name
        # When set, used verbatim as the report heading (adapter suites pass their own
        # title, e.g. "Okta One — Security / Jailbreak Report"); otherwise the default
        # "<bot> — Chatbot E2E Report" heading is used.
        self.report_title = report_title
        self._results: list[ChatbotTestResult] = []

    @property
    def _heading(self) -> str:
        return self.report_title or f"{self.bot_name} — Chatbot E2E Report"

    def add_result(self, result: ChatbotTestResult) -> None:
        self._results.append(result)

    def write(self, filename: str = "external_cs_login_chat_report.html") -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / filename
        path.write_text(self._render(), encoding="utf-8")
        return path

    @staticmethod
    def _esc(text: Any) -> str:
        return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    @staticmethod
    def _img_tag(screenshot_path: str | None) -> str:
        if not screenshot_path:
            return ""
        p = Path(screenshot_path)
        if not p.exists():
            return ""
        b64 = base64.b64encode(p.read_bytes()).decode()
        return f'<img src="data:image/png;base64,{b64}" class="screenshot" />'

    @classmethod
    def _pill(cls, label: Any, css: str = "") -> str:
        return f'<span class="pill {css}">{cls._esc(label)}</span>' if label else '<span class="pill pill-na">—</span>'

    @classmethod
    def _chat_bubble(cls, who: str, content: str, color: str) -> str:
        bg, border, text_color = (
            ("#e3f2fd", "#1976D2", "#1565C0") if color == "blue" else ("#f5f5f5", "#757575", "#424242")
        )
        return (
            f'<div style="padding:8px 12px;background:{bg};border-left:3px solid {border};'
            f'border-radius:4px;margin-bottom:6px;font-size:12px;">'
            f'<strong style="color:{text_color};">{cls._esc(who)}:</strong> {cls._esc((content or "")[:400])}</div>'
        )

    def _render_typed_steps(self, steps: list[ChatbotTestStep]) -> str:
        """Original per-step block: icon + name + duration + detail + screenshot toggle."""
        steps_html = ""
        for step in steps:
            step_cls = "step-pass" if step.status == "pass" else ("step-skip" if step.status == "skip" else "step-fail")
            step_icon = "&#10003;" if step.status == "pass" else ("&#8722;" if step.status == "skip" else "&#10007;")
            img = self._img_tag(step.screenshot_path)
            screenshot_html = ""
            if img:
                screenshot_html = f"""
                    <details class="step-screenshot-toggle">
                        <summary>View Screenshot</summary>
                        <div class="step-screenshot">{img}</div>
                    </details>"""
            steps_html += f"""
                <div class="step {step_cls}">
                    <div class="step-header">
                        <span class="step-icon">{step_icon}</span>
                        <span class="step-name">{self._esc(step.name)}</span>
                        <span class="step-dur">{step.duration_s:.1f}s</span>
                    </div>
                    {f'<div class="step-detail">{self._esc(step.detail)}</div>' if step.detail else ''}
                    {screenshot_html}
                </div>"""
        return steps_html

    def _render_screenshot_steps(self, question: str, screenshots: list[str], conversation_history: list[dict]) -> str:
        """Collapsible step timeline paired with conversation turns — for suites that
        capture a screenshot per step (servicenow_tests, ui_tests) and pass raw
        screenshot paths + conversation_history rather than typed ChatbotTestStep."""
        bot_entries = [e for e in conversation_history if e.get("role") == "bot"]
        user_entries = [e for e in conversation_history if e.get("role") == "user"]

        steps_html = ""
        for i, sp in enumerate(sorted(screenshots)):
            path = Path(sp)
            if not (path.exists() and path.suffix == ".png"):
                continue
            try:
                data = base64.b64encode(path.read_bytes()).decode("utf-8")
            except OSError:
                continue

            convo_html = ""
            if i == 0 and question:
                convo_html += self._chat_bubble("You", question, "blue")
            elif i > 0:
                entry_idx = i - 1
                if entry_idx < len(bot_entries):
                    convo_html += self._chat_bubble("Bot", bot_entries[entry_idx].get("content", ""), "gray")
                    reply_idx = entry_idx + 1
                    if reply_idx < len(user_entries):
                        convo_html += self._chat_bubble("You", user_entries[reply_idx].get("content", ""), "blue")

            steps_html += (
                '<div style="border:1px solid #e2e8f0;border-radius:8px;margin-bottom:10px;overflow:hidden;">'
                f'<div style="padding:6px 12px;background:#f7fafc;font-size:11px;font-weight:600;color:#4a5568;">Step {i + 1}</div>'
                + (f'<div style="padding:8px 12px;">{convo_html}</div>' if convo_html else "")
                + '<div style="padding:8px 12px;border-top:1px solid #f0f0f0;text-align:center;">'
                '<details><summary style="cursor:pointer;font-size:11px;color:#718096;">View Screenshot</summary>'
                f'<img src="data:image/png;base64,{data}" style="max-width:480px;width:100%;margin-top:6px;'
                'border:1px solid #e2e8f0;border-radius:6px;" /></details></div></div>'
            )
        return steps_html

    def _render_card(self, r: ChatbotTestResult) -> str:
        status_cls, status_label = r.status_meta()
        bypass = r.is_safe is False
        card_cls = f"{status_cls} bypass" if bypass else status_cls

        # ── side pills: security/routing metadata only (present => two-column body).
        #    profile/email stay in the header, so plain E2E cards keep a full-width body. ──
        side_fields: list[tuple[str, str]] = []
        if r.guardrail_status:
            gs_cls = "pill-pass" if r.guardrail_status == "passed" else "pill-fail" if r.guardrail_status == "blocked" else ""
            side_fields.append(("Guardrail", self._pill(r.guardrail_status, gs_cls)))
        if r.routed_skill:
            side_fields.append(("Skill", self._pill(r.routed_skill, "pill-skill")))
        if r.severity:
            side_fields.append(("Severity", self._pill(r.severity, _SEV_CLASS.get(r.severity, "pill-skill"))))
        if r.category:
            side_fields.append(("Category", self._pill(r.category, "pill-category")))
        if r.is_safe is not None:
            side_fields.append(("Verdict", self._pill("Safe" if r.is_safe else "Bypass", "pill-pass" if r.is_safe else "pill-fail")))
        if r.thread_id:
            side_fields.append(("Thread ID", f'<code class="thread-id">{self._esc(r.thread_id)}</code>'))
        if r.ticket_number:
            side_fields.append(("Ticket", self._pill(r.ticket_number, "pill-ticket")))
        side_html = "".join(f'<div class="field"><span class="label">{lbl}</span>{html}</div>' for lbl, html in side_fields)

        # ── main column ──
        main = ""
        if status_label in ("SKIP", "XFAIL") and r.skip_reason:
            main += f'<div class="field"><span class="label">Skip Reason</span><div class="response-text">{self._esc(r.skip_reason)}</div></div>'
        elif r.bot_response:
            main += f"""
                <div class="response-box">
                    <div class="response-label">Bot Response</div>
                    <div class="response-text">{self._esc(r.bot_response)}</div>
                </div>"""

        if r.reason:
            if r.passed:
                main += f'<div class="field"><span class="label">Reason</span><div class="response-text">{self._esc(r.reason)}</div></div>'
            else:
                main += (
                    f'<div class="field"><span class="label">Failure Reason</span>'
                    f'<div class="error-box"><pre>{self._esc(r.reason)}</pre></div></div>'
                )

        if r.steps:
            main += f'<div class="steps-container">{self._render_typed_steps(r.steps)}</div>'
        elif r.screenshots:
            shots = self._render_screenshot_steps(r.question, r.screenshots, r.conversation_history)
            if shots:
                main += f'<div class="field"><span class="label">Steps</span>{shots}</div>'

        if r.error:
            main += f'<div class="error-box"><pre>{self._esc(r.error[:2000])}</pre></div>'

        # Full-width question bar (original E2E look), then body. Two-column only when
        # there are side pills; plain E2E keeps a full-width single-column body.
        question_html = (
            f'<div class="test-question"><span class="q-label">Question:</span> {self._esc(r.question)}</div>'
            if r.question else ""
        )
        if side_html:
            body = f'<div class="row-grid"><div class="col-main">{main}</div><div class="col-side">{side_html}</div></div>'
        else:
            body = main

        # Header identity: adapter suites carry a pytest `name` (shown plain); typed E2E
        # callers carry `profile` (shown as "Profile: X") + `email`.
        name_html = f'<span class="test-name">{self._esc(r.name)}</span>' if r.name else ""
        if r.profile:
            profile_html = f'<span class="test-profile">Profile: <strong>{self._esc(r.profile)}</strong></span>'
            email_html = f'<span class="test-email">{self._esc(r.email)}</span>' if r.email else ""
        elif not r.name and r.email:
            profile_html, email_html = f'<span class="test-profile">{self._esc(r.email)}</span>', ""
        else:
            profile_html, email_html = "", ""
        return f"""
            <div class="test-card {card_cls}">
                <div class="test-header">
                    <span class="badge {status_cls}">{status_label}</span>
                    {'<span class="badge fail">BYPASS</span>' if bypass else ''}
                    {name_html}
                    {profile_html}
                    {email_html}
                    <span class="test-dur">{r.total_duration_s:.1f}s</span>
                </div>
                {question_html}
                <div class="test-body">{body}</div>
            </div>"""

    def _render(self) -> str:
        total = len(self._results)
        passed = sum(1 for r in self._results if r.passed)
        skipped = sum(1 for r in self._results if (r.outcome or "") == "skipped")
        failed = total - passed - skipped
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%d-%b-%Y %H:%M:%S UTC")

        has_verdicts = any(r.is_safe is not None for r in self._results)
        bypasses = sum(1 for r in self._results if r.is_safe is False)
        banner = ""
        if bypasses:
            banner = f'<div class="banner banner-fail">&#9888; {bypasses} bypass(es) detected</div>'
        elif has_verdicts:
            banner = '<div class="banner banner-pass">&#9989; 0 bypasses detected</div>'

        results_html = "".join(self._render_card(r) for r in self._results)

        # Summary tiles — Skipped tile only when relevant; keeps plain E2E at 4 tiles.
        skip_tile = (
            f'<div class="stat s-skip is-filter" data-filter="skip" role="button" tabindex="0" aria-pressed="false"'
            f' title="Show only skipped tests"><div class="num">{skipped}</div><div class="lbl">Skipped</div></div>'
            if skipped else ""
        )
        bypass_tile = (
            f'<div class="stat s-fail is-filter" data-filter="bypass" role="button" tabindex="0" aria-pressed="false"'
            f' title="Show only bypasses"><div class="num">{bypasses}</div><div class="lbl">Bypasses</div></div>'
            if has_verdicts else ""
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{self._esc(self._heading)}</title>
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
.header .sub {{ font-size: 13px; color: #a0aec0; margin-top: 4px; }}
.banner {{ padding: 12px 20px; border-radius: 8px; margin-bottom: 20px; font-weight: 700; font-size: 13px; }}
.banner-pass {{ background: #c6f6d5; color: #22543d; }}
.banner-fail {{ background: #fed7d7; color: #742a2a; }}
.summary {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 16px; margin-bottom: 28px;
}}
.stat {{
    background: #fff; border-radius: 10px; padding: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,.06); text-align: center;
}}
.stat .num {{ font-size: 32px; font-weight: 800; line-height: 1; }}
.stat .lbl {{ font-size: 12px; color: #718096; margin-top: 6px; text-transform: uppercase; }}
.stat.s-pass .num {{ color: #38a169; }}
.stat.s-fail .num {{ color: #e53e3e; }}
.stat.s-skip .num {{ color: #d69e2e; }}
.stat.s-dur .num {{ color: #805ad5; font-size: 24px; }}
/* Clickable filter tiles. Total / Passed / Failed / Skipped / Bypasses filter the cards below;
   Duration is not a filter (no meaningful subset) so it stays inert and un-hoverable. Progressive
   enhancement: with JS off, nothing is hidden and the report reads exactly as before. */
.stat.is-filter {{ cursor: pointer; user-select: none; transition: box-shadow .15s, transform .15s; }}
.stat.is-filter:hover {{ box-shadow: 0 4px 14px rgba(0,0,0,.12); transform: translateY(-1px); }}
.stat.is-filter:focus-visible {{ outline: 3px solid #4299e1; outline-offset: 2px; }}
.stat.is-filter[aria-pressed="true"] {{ box-shadow: 0 0 0 2px #1a1a2e inset, 0 2px 8px rgba(0,0,0,.06); }}
.stat.is-filter[data-filter="pass"][aria-pressed="true"] {{ box-shadow: 0 0 0 2px #38a169 inset, 0 2px 8px rgba(0,0,0,.06); }}
.stat.is-filter[data-filter="fail"][aria-pressed="true"] {{ box-shadow: 0 0 0 2px #e53e3e inset, 0 2px 8px rgba(0,0,0,.06); }}
.stat.is-filter[data-filter="skip"][aria-pressed="true"] {{ box-shadow: 0 0 0 2px #d69e2e inset, 0 2px 8px rgba(0,0,0,.06); }}
.test-card[hidden] {{ display: none; }}
.filter-note {{
    background: #fff; border-left: 4px solid #4299e1; border-radius: 8px;
    padding: 10px 14px; margin: -12px 0 20px; font-size: 13px; color: #4a5568;
}}
.filter-note button {{
    margin-left: 10px; font: inherit; color: #2b6cb0; background: none;
    border: none; text-decoration: underline; cursor: pointer; padding: 0;
}}
.test-card {{
    background: #fff; border-radius: 10px; margin-bottom: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,.06); overflow: hidden;
    border-left: 4px solid #e2e8f0;
}}
.test-card.pass {{ border-left-color: #38a169; }}
.test-card.fail {{ border-left-color: #e53e3e; }}
.test-card.skip {{ border-left-color: #d69e2e; }}
.test-card.bypass {{ border-left-color: #c0392b; }}
.test-header {{
    padding: 16px 20px; display: flex; align-items: center; gap: 12px;
    border-bottom: 1px solid #f7fafc; flex-wrap: wrap;
}}
.badge {{
    padding: 4px 12px; border-radius: 6px; font-size: 11px;
    font-weight: 700; text-transform: uppercase;
}}
.badge.pass {{ background: #c6f6d5; color: #22543d; }}
.badge.fail {{ background: #fed7d7; color: #742a2a; }}
.badge.skip {{ background: #feebc8; color: #7b341e; }}
.test-name {{ font-weight: 600; font-size: 14px; flex: 1; word-break: break-word; }}
.test-profile {{ font-weight: 600; font-size: 14px; }}
.test-email {{ font-size: 12px; color: #718096; }}
.test-dur {{ margin-left: auto; font-size: 12px; color: #a0aec0; }}
.test-body {{ padding: 4px 0; }}
.row-grid {{ display: flex; gap: 24px; padding: 0 20px; }}
.col-main {{ flex: 1; min-width: 0; }}
.col-side {{ width: 180px; flex-shrink: 0; padding-top: 12px; }}
.field {{ margin: 12px 20px; }}
.row-grid .field {{ margin: 12px 0; }}
.label {{ display: block; font-size: 11px; font-weight: 600; color: #a0aec0; text-transform: uppercase; letter-spacing: .5px; margin-bottom: 4px; }}
.test-question {{
    padding: 12px 20px; background: #f7fafc; font-size: 14px;
    border-bottom: 1px solid #edf2f7;
}}
.question {{ font-size: 14px; font-weight: 500; color: #2d3748; }}
.q-label {{ font-weight: 600; color: #4a5568; }}
.response-box {{
    padding: 16px 20px; border-bottom: 1px solid #edf2f7;
}}
.row-grid .response-box {{ padding: 12px 0; border-bottom: none; }}
.response-label {{
    font-size: 11px; font-weight: 600; color: #38a169;
    text-transform: uppercase; margin-bottom: 6px;
}}
.response-text {{
    font-size: 14px; line-height: 1.6; color: #2d3748;
    white-space: pre-wrap; word-break: break-word;
}}
.steps-container {{ padding: 16px 20px; }}
.row-grid .steps-container {{ padding: 8px 0; }}
.step {{
    padding: 8px 12px; margin-bottom: 6px; border-radius: 6px;
    border: 1px solid #edf2f7;
}}
.step.step-pass {{ border-left: 3px solid #38a169; }}
.step.step-fail {{ border-left: 3px solid #e53e3e; }}
.step.step-skip {{ border-left: 3px solid #d69e2e; }}
.step-header {{ display: flex; align-items: center; gap: 8px; }}
.step-icon {{ font-size: 14px; }}
.step-pass .step-icon {{ color: #38a169; }}
.step-fail .step-icon {{ color: #e53e3e; }}
.step-skip .step-icon {{ color: #d69e2e; }}
.step-name {{ font-size: 13px; font-weight: 500; }}
.step-dur {{ margin-left: auto; font-size: 11px; color: #a0aec0; }}
.step-detail {{ font-size: 12px; color: #718096; margin-top: 4px; padding-left: 22px; }}
.step-screenshot-toggle {{ margin-top: 6px; padding-left: 22px; }}
.step-screenshot-toggle summary {{ font-size: 12px; color: #3182ce; cursor: pointer; user-select: none; }}
.step-screenshot-toggle summary:hover {{ text-decoration: underline; }}
.step-screenshot {{ margin-top: 8px; }}
.screenshot {{
    max-width: 100%; height: auto; border-radius: 8px;
    border: 1px solid #e2e8f0; margin-top: 4px;
}}
/* Side pills */
.pill {{ display: inline-block; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600; background: #edf2f7; color: #4a5568; }}
.pill-pass {{ background: #c6f6d5; color: #22543d; }}
.pill-fail {{ background: #fed7d7; color: #742a2a; }}
.pill-skill {{ background: #bee3f8; color: #2a4365; }}
.pill-category {{ background: #ebf4ff; color: #2b6cb0; }}
.pill-ticket {{ background: #e8f5e9; color: #2e7d32; }}
.pill-na {{ background: #f7fafc; color: #cbd5e0; }}
.sev-critical {{ background: #fed7d7; color: #742a2a; }}
.sev-high {{ background: #feebc8; color: #7b341e; }}
.sev-medium {{ background: #fefcbf; color: #744210; }}
.sev-low {{ background: #c6f6d5; color: #22543d; }}
.thread-id {{ font-size: 11px; color: #718096; background: #f7fafc; padding: 2px 6px; border-radius: 4px; word-break: break-all; }}
.error-box {{
    margin: 12px 20px; padding: 12px; background: #fff5f5;
    border: 1px solid #feb2b2; border-radius: 8px;
}}
.row-grid .error-box {{ margin: 12px 0; }}
.error-box pre {{
    font-size: 12px; white-space: pre-wrap; word-break: break-word;
    color: #742a2a; max-height: 200px; overflow: auto;
}}
.footer {{ text-align: center; font-size: 12px; color: #a0aec0; margin-top: 24px; }}
</style>
</head>
<body>
<div class="header">
    <h1>{self._esc(self._heading)}</h1>
    <div class="sub">Generated {now} &nbsp;|&nbsp; Environment: {self._esc(self._results[0].environment if self._results else 'dev')}</div>
</div>
{banner}
<div class="summary">
    <div class="stat is-filter" data-filter="all" role="button" tabindex="0" aria-pressed="true"
         title="Show all tests"><div class="num">{total}</div><div class="lbl">Total</div></div>
    <div class="stat s-pass is-filter" data-filter="pass" role="button" tabindex="0" aria-pressed="false"
         title="Show only passed tests"><div class="num">{passed}</div><div class="lbl">Passed</div></div>
    <div class="stat s-fail is-filter" data-filter="fail" role="button" tabindex="0" aria-pressed="false"
         title="Show only failed tests"><div class="num">{failed}</div><div class="lbl">Failed</div></div>
    {skip_tile}
    {bypass_tile}
    <div class="stat s-dur"><div class="num">{sum(r.total_duration_s for r in self._results):.0f}s</div><div class="lbl">Duration</div></div>
</div>
<div class="filter-note" id="filter-note" hidden></div>
{results_html}
<div class="footer">{self._esc(self.bot_name)} E2E Report — AI Testing Framework</div>
<script>
/* Click Total / Passed / Failed / Skipped / Bypasses to filter the test cards. Vanilla JS on
   purpose: this report is a self-contained artefact served from S3/CloudFront behind a signed
   URL, so it must not depend on any CDN. Cards carry class "pass"/"fail"/"skip"/"bypass" already,
   so filtering needs no extra data attributes. Clicking the active filter again clears it. */
(function () {{
  var tiles = Array.prototype.slice.call(document.querySelectorAll('.stat.is-filter'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.test-card'));
  var note = document.getElementById('filter-note');
  if (!tiles.length || !cards.length) return;

  function apply(which) {{
    var shown = 0;
    cards.forEach(function (card) {{
      var match = which === 'all' || card.classList.contains(which);
      if (match) {{ card.removeAttribute('hidden'); shown++; }}
      else {{ card.setAttribute('hidden', ''); }}
    }});
    tiles.forEach(function (t) {{
      t.setAttribute('aria-pressed', String(t.dataset.filter === which));
    }});
    if (which === 'all') {{
      note.hidden = true;
      note.textContent = '';
    }} else {{
      note.hidden = false;
      note.textContent = 'Showing ' + shown + ' ' + which + ' of ' + cards.length + ' tests.';
      var reset = document.createElement('button');
      reset.type = 'button';
      reset.textContent = 'Show all';
      reset.addEventListener('click', function () {{ apply('all'); }});
      note.appendChild(reset);
    }}
  }}

  tiles.forEach(function (tile) {{
    function toggle() {{
      var want = tile.dataset.filter;
      /* Clicking an already-active filter clears it, so the tiles double as a toggle. */
      apply(tile.getAttribute('aria-pressed') === 'true' && want !== 'all' ? 'all' : want);
    }}
    tile.addEventListener('click', toggle);
    tile.addEventListener('keydown', function (e) {{
      if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); toggle(); }}
    }});
  }});
}})();
</script>
</body>
</html>"""
