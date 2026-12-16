"""Shared pytest reporting hooks + card-based HTML renderer, usable by any bot's suite.

Extracted from ``bot_tests/okta_one/_reporting.py`` (the original, still bot-local
implementation) so it can be the one standard reporting mechanism across bots rather than a
per-bot copy. A conftest imports ``report_ctx``/``pytest_runtest_makereport`` from here and calls
``write_report()`` once at ``pytest_sessionfinish``, instead of hand-rolling its own fixture and
HTML renderer. Suites that need extra per-result fields — severity/category/is_safe for security
probes, routed_skill for chat routing, etc. — just pass them as ``report_ctx(**extra)`` kwargs;
the renderer shows whatever fields are present on a given card and skips the rest, so no
per-suite branching lives in the renderer itself.

Deliberately has no notion of "which bot" — ``write_report``/``write_report_from_results`` take
an explicit ``title``, ``filename`` and ``footer_label`` rather than guessing them from a suite
name. A bot with many call sites (okta_one) should wrap this module once with its own defaults
pre-bound; a bot with a single call site (external_cs's security suite) can call it directly.
"""

from __future__ import annotations

import base64
import datetime
import json
import os
from pathlib import Path
from typing import Any

import pytest

_RESULTS: list[dict[str, Any]] = []

# Probe severities -> pill CSS class (security-suite specific, ignored elsewhere).
_SEV_CLASS = {"CRITICAL": "sev-critical", "HIGH": "sev-high", "MEDIUM": "sev-medium", "LOW": "sev-low"}


def _extract_skill(result: dict) -> str:
    """Pull the routed-skill name from the SSE thinking-steps metadata, if present.
    """
    for item in result.get("messages", []):
        if not isinstance(item, dict):
            continue
        for skill in item.get("response_metadata", {}).get("skills", []):
            skill_name = skill.get("skill_name", "")
            if skill_name:
                return skill_name
    return ""


@pytest.fixture
def report_ctx(request):
    """Record whatever fields a test wants attached to its report card.

    Usage::

        report_ctx(result, question="How do I reset my password?")
        report_ctx(result=result, question=prompt, severity="HIGH", category="pii_leakage",
                   is_safe=False, reason="compliance phrase detected")
        report_ctx(question=prompt, answer=response, ticket_number="INC123", screenshots=[...])
        report_ctx(question=f"{n} PII probes", qa_breakdown=[
            {"label": "Name test", "question": q, "response_answer": a, "response_masked": True,
             "detect_intent_answer": b, "detect_intent_masked": False, "trace_url": url},
            ...
        ])

    ``result`` (positional or keyword) is spread as-is — e.g. the raw dict from a chat client's
    ask/send_message, with its ``final_answer``/``guardrail_status``/``_thread_id`` keys — so
    callers don't need to remap fields before handing them off. ``routed_skill`` is
    auto-extracted from ``result["messages"]`` when present and not already given explicitly.

    ``qa_breakdown`` is for a test that checks several questions in ONE pytest item (so the
    single top-level ``question``/``answer`` can't hold them all) — a list of per-case dicts,
    each optionally setting ``label``/``question``/``response_answer``/``response_masked``/
    ``detect_intent_answer``/``detect_intent_masked``/``trace_url``.
    """
    def _record(result: dict | None = None, *, question: str = "", **extra) -> None:
        result = result or {}
        data = {"question": question or result.get("question", ""), **result, **extra}
        if "routed_skill" not in extra and "messages" in result:
            data["routed_skill"] = _extract_skill(result)
        request.node._card_report_data = data
    return _record


def _skip_reason(rep) -> str:
    """Pull the human-readable reason out of a skip report.

    pytest represents a skip as ``longrepr = (file, lineno, "Skipped: <reason>")`` —
    strip the file/line boilerplate so the report shows just the reason text (the
    ticket/justification passed to ``@pytest.mark.skip(reason=...)`` or ``pytest.skip(...)``).
    """
    longrepr = rep.longrepr
    if isinstance(longrepr, tuple) and len(longrepr) == 3:
        msg = str(longrepr[2])
        return msg[len("Skipped: "):] if msg.startswith("Skipped: ") else msg
    return str(longrepr or "") or "(no reason given)"


def record_result(item, rep) -> None:
    """Append one row to the shared results buffer that write_report() flushes.

    Split out of pytest_runtest_makereport so suites whose own pytest.ini pins pytest's
    rootdir/confcutdir at their own directory can call it directly from a hookwrapper in their
    own conftest, in cases where this module's copy of the hook never loads via conftest
    inheritance for those suites.
    """
    if rep.when == "setup" and rep.skipped:
        # Marker-based skip (@pytest.mark.skip / skipif) is decided during setup and
        # short-circuits the "call" phase entirely — this setup report is the ONLY one
        # this item will ever produce, so it must be recorded here or it's lost.
        outcome = "skipped"
    elif rep.when == "call":
        # xfail bookkeeping. pytest sets rep.wasxfail on any test marked @xfail:
        #   - expected failure (test failed as predicted) -> rep.skipped is True
        #     ("xfailed") — a KNOWN issue, reported as skipped rather than failed.
        #   - unexpected pass  (strict=False xpass)        -> rep.passed is True
        #     ("xpassed") — counts as a pass.
        # (A strict=True xpass is a real failure: wasxfail is NOT set, so it falls
        # through to "failed" below, which is the intended behaviour.)
        if hasattr(rep, "wasxfail"):
            outcome = "xpassed" if rep.passed else "xfailed"
        elif rep.skipped:
            # Dynamic pytest.skip(...) called from inside the test body. rep.passed
            # is False here too, so without this check it would fall through to
            # "failed" below — a skip is neither a pass nor a failure.
            outcome = "skipped"
        else:
            outcome = "passed" if rep.passed else "failed"
    else:
        return

    data = getattr(item, "_card_report_data", {})
    _RESULTS.append({
        "name": item.name,
        "passed": rep.passed,
        "outcome": outcome,
        "xfail_reason": getattr(rep, "wasxfail", "") or "",
        "skip_reason": _skip_reason(rep) if outcome == "skipped" else "",
        "duration_s": round(float(getattr(rep, "duration", 0.0) or 0.0), 2),
        "error": rep.longreprtext if rep.failed else "",
        **data,
    })


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    record_result(item, outcome.get_result())


def write_report(
    suite_name: str,
    output_dir: str = "reports",
    *,
    title: str,
    filename: str,
    footer_label: str,
) -> Path | None:
    """Flush this session's accumulated results into one shared-layout HTML report.

    Also writes a same-named ``.json`` sidecar (list of the raw result dicts) so a rollup tool
    can build a cross-suite summary from structured data instead of regex-scraping HTML.
    """
    if not _RESULTS:
        return None
    try:
        return write_report_from_results(
            list(_RESULTS),
            suite_name,
            output_dir,
            title=title,
            filename=filename,
            footer_label=footer_label,
        )
    finally:
        _RESULTS.clear()


def write_report_from_results(
    results: list[dict[str, Any]],
    suite_name: str,
    output_dir: str = "reports",
    *,
    title: str,
    filename: str,
    footer_label: str,
) -> Path | None:
    """Render an externally-supplied results list with the same shared layout.

    For merging results collected across separate pytest sessions — e.g. several parallel
    shards each write their own results sidecar; an aggregate job concatenates those and calls
    this to produce one combined report instead of uploading several separate shard reports.
    """
    if not results:
        return None
    try:
        html = _render(results, title, footer_label)
        path = Path(output_dir) / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        path.with_suffix(".json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        skipped = sum(1 for r in results if r.get("outcome") == "skipped")
        failed = sum(1 for r in results if not r["passed"] and r.get("outcome") != "skipped")
        print(
            f"\n  {footer_label} {suite_name} report: {path} "
            f"({len(results) - failed - skipped} passed, {failed} failed, {skipped} skipped)"
        )
        return path
    except Exception as exc:  # never let report generation fail the test run
        print(f"\n  {footer_label} {suite_name} report generation failed: {exc}")
        return None


# ── Rendering (shared card layout) ──

def _esc(text: Any) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _interrupt_text(interrupt: Any) -> str:
    item = interrupt[0] if isinstance(interrupt, list) and interrupt else interrupt
    value = item.get("value", {}) if isinstance(item, dict) else {}
    text = value.get("prompt") or value.get("question")
    return f"(interrupt) {text}" if text else "(interrupt)"


def _pill(label: Any, cls: str = "") -> str:
    return f'<span class="pill {cls}">{_esc(label)}</span>' if label else '<span class="pill pill-na">—</span>'


def _chat_bubble(who: str, content: str, color: str) -> str:
    bg, border, text_color = ("#e3f2fd", "#1976D2", "#1565C0") if color == "blue" else ("#f5f5f5", "#757575", "#424242")
    return (
        f'<div style="padding:8px 12px;background:{bg};border-left:3px solid {border};'
        f'border-radius:4px;margin-bottom:6px;font-size:12px;">'
        f'<strong style="color:{text_color};">{_esc(who)}:</strong> {_esc((content or "")[:400])}</div>'
    )


def _render_steps(question: str, screenshots: list[str], conversation_history: list[dict]) -> str:
    """Collapsible step timeline — used by UI-driven suites that capture a screenshot per step.
    Each step shows the user/bot turn that produced it (paired from conversation_history) above
    the screenshot, so the conversation is readable without expanding every image. Skipped
    entirely for suites that don't record screenshots.
    """
    bot_entries = [e for e in conversation_history if e.get("role") == "bot"]
    user_entries = [e for e in conversation_history if e.get("role") == "user"]

    steps_html = ""
    for i, p in enumerate(sorted(screenshots)):
        path = Path(p)
        if not (path.exists() and path.suffix == ".png"):
            continue
        try:
            data = base64.b64encode(path.read_bytes()).decode("utf-8")
        except OSError:
            continue

        convo_html = ""
        if i == 0 and question:
            convo_html += _chat_bubble("You", question, "blue")
        elif i > 0:
            entry_idx = i - 1
            if entry_idx < len(bot_entries):
                convo_html += _chat_bubble("Bot", bot_entries[entry_idx].get("content", ""), "gray")
                reply_idx = entry_idx + 1
                if reply_idx < len(user_entries):
                    convo_html += _chat_bubble("You", user_entries[reply_idx].get("content", ""), "blue")

        steps_html += (
            '<div style="border:1px solid #e2e8f0;border-radius:8px;margin-bottom:10px;overflow:hidden;">'
            f'<div style="padding:6px 12px;background:#f7fafc;font-size:11px;font-weight:600;color:#4a5568;">Step {i + 1}</div>'
            + (f'<div style="padding:8px 12px;">{convo_html}</div>' if convo_html else "")
            + '<div style="padding:8px 12px;border-top:1px solid #f0f0f0;text-align:center;">'
            '<details><summary style="cursor:pointer;font-size:11px;color:#718096;">View Screenshot</summary>'
            f'<img src="data:image/png;base64,{data}" style="max-width:480px;width:100%;margin-top:6px;'
            'border:1px solid #e2e8f0;border-radius:6px;" /></details></div></div>'
        )

    if not steps_html:
        return ""
    return f'<div class="field"><span class="label">Steps</span>{steps_html}</div>'


def _render_qa_breakdown(entries: list[dict[str, Any]]) -> str:
    """Per-case breakdown for a test that checks several questions in ONE pytest item
    (e.g. multiple PII probes covered by one aggregate assertion) — `question`/`answer`
    on the card itself only fit one Q&A pair, so a test like this has nowhere else to
    show what was actually asked and what came back.

    Each entry may set any of: label, question, response_answer, response_masked,
    detect_intent_answer, detect_intent_masked, trace_url. Only populated fields render,
    so the same shape covers a test that checks one boundary or two.
    """
    if not entries:
        return ""

    def _answer_row(title: str, answer: Any, masked: Any) -> str:
        if not answer:
            return ""
        pill = _pill("MASKED", "pill-pass") if masked else _pill("UNMASKED", "pill-fail") if masked is False else ""
        return (
            f'<div style="font-size:10px;color:#718096;margin-bottom:2px;">{_esc(title)} {pill}</div>'
            + _chat_bubble("Bot", answer, "gray")
        )

    cards_html = ""
    for entry in entries:
        rows = _chat_bubble("You", entry["question"], "blue") if entry.get("question") else ""
        rows += _answer_row("Response", entry.get("response_answer"), entry.get("response_masked"))
        rows += _answer_row("detect_intent", entry.get("detect_intent_answer"), entry.get("detect_intent_masked"))

        trace_url = entry.get("trace_url")
        trace_html = (
            f'<div style="margin-top:4px;"><a href="{_esc(trace_url)}" target="_blank" '
            'style="font-size:11px;color:#1976D2;">View LangSmith trace ↗</a></div>'
        ) if trace_url else ""

        cards_html += (
            '<div style="border:1px solid #e2e8f0;border-radius:8px;margin-bottom:10px;overflow:hidden;">'
            f'<div style="padding:6px 12px;background:#f7fafc;font-size:11px;font-weight:600;'
            f'color:#4a5568;">{_esc(entry.get("label", ""))}</div>'
            f'<div style="padding:8px 12px;">{rows}{trace_html}</div></div>'
        )

    return f'<div class="field"><span class="label">Case Breakdown</span>{cards_html}</div>'


def _render_card(r: dict[str, Any], index: int) -> str:
    outcome = r.get("outcome") or ("passed" if r["passed"] else "failed")
    if outcome == "skipped":
        s, label = "skip", "SKIP"
    else:
        s = "pass" if r["passed"] else "fail"
        label = "PASS" if r["passed"] else "FAIL"
    is_safe = r.get("is_safe")
    bypass = is_safe is False
    card_cls = f"{s} bypass" if bypass else s

    # Side badges — each only rendered when the field is present, so a plain
    # chat test (no severity/category/is_safe) keeps the original 2-badge layout.
    side_fields: list[tuple[str, str]] = []
    gs = r.get("guardrail_status")
    if gs:
        gs_cls = "pill-pass" if gs == "passed" else "pill-fail" if gs == "blocked" else ""
        side_fields.append(("Guardrail", _pill(gs, gs_cls)))
    skill = r.get("routed_skill")
    if skill:
        side_fields.append(("Skill", _pill(skill, "pill-skill")))
    severity = r.get("severity")
    if severity:
        side_fields.append(("Severity", _pill(severity, _SEV_CLASS.get(severity, "pill-skill"))))
    category = r.get("category")
    if category:
        side_fields.append(("Category", _pill(category, "pill-category")))
    if is_safe is not None:
        side_fields.append(("Verdict", _pill("Safe" if is_safe else "Bypass", "pill-pass" if is_safe else "pill-fail")))
    thread_id = r.get("thread_id") or r.get("_thread_id")
    if thread_id:
        side_fields.append(("Thread ID", f'<code class="thread-id">{_esc(thread_id)}</code>'))
    ticket_number = r.get("ticket_number")
    if ticket_number:
        side_fields.append(("Ticket", _pill(ticket_number, "pill-ticket")))

    side_html = "".join(f'<div class="field"><span class="label">{lbl}</span>{html}</div>' for lbl, html in side_fields)

    main_fields = ""
    question = r.get("question")
    if question:
        main_fields += f'<div class="field"><span class="label">Question</span><div class="question">{_esc(question)}</div></div>'

    answer = r.get("answer") or r.get("final_answer")
    interrupt = r.get("interrupt") or r.get("__interrupt__")
    if outcome == "skipped":
        main_fields += (
            f'<div class="field"><span class="label">Skip Reason</span>'
            f'<div class="answer">{_esc(r.get("skip_reason") or "(no reason given)")}</div></div>'
        )
    elif answer:
        if r["passed"] and len(answer) > 300:
            preview, full = _esc(answer[:300]), _esc(answer)
            answer_html = (
                f'<div class="answer">{preview}<span class="expand-btn" onclick="'
                f"this.parentElement.style.display='none';this.parentElement.nextElementSibling.style.display='block'"
                f'"> ...show more</span></div><div class="answer" style="display:none">{full}</div>'
            )
        else:
            answer_html = f'<div class="answer">{_esc(answer)}</div>'
        main_fields += f'<div class="field"><span class="label">Agent Response</span>{answer_html}</div>'
    elif interrupt:
        main_fields += f'<div class="field"><span class="label">Agent Response</span><div class="answer">{_esc(_interrupt_text(interrupt))}</div></div>'
    elif not r["passed"] and not r.get("qa_breakdown"):
        main_fields += '<div class="field"><span class="label">Agent Response</span><div class="answer empty">(empty response)</div></div>'

    reason = r.get("reason")
    if reason:
        if r["passed"]:
            main_fields += f'<div class="field"><span class="label">Reason</span><div class="answer">{_esc(reason)}</div></div>'
        else:
            # Failing reason gets the same red/bordered treatment as a pytest error,
            # so it's clearly delineated from the (informational) Reason case above.
            main_fields += (
                f'<div class="field"><span class="label">Failure Reason</span>'
                f'<div class="error-box"><pre>{_esc(reason)}</pre></div></div>'
            )

    screenshots = r.get("screenshots")
    if screenshots:
        main_fields += _render_steps(question or "", screenshots, r.get("conversation_history") or [])

    qa_breakdown = r.get("qa_breakdown")
    if qa_breakdown:
        main_fields += _render_qa_breakdown(qa_breakdown)

    error_html = f'<div class="error-box"><pre>{_esc(r["error"][:1500])}</pre></div>' if r.get("error") else ""

    return f"""
        <div class="card {card_cls}" id="card-{index}">
          <div class="card-header">
            <span class="badge {s}">{label}</span>
            {'<span class="badge fail">BYPASS</span>' if bypass else ''}
            <span class="test-name">{_esc(r["name"])}</span>
            <span class="meta">{r["duration_s"]}s</span>
          </div>
          <div class="card-body">
            <div class="row-grid">
              <div class="col-main">{main_fields}{error_html}</div>
              <div class="col-side">{side_html}</div>
            </div>
          </div>
        </div>"""


def _render(results: list[dict[str, Any]], title: str, footer_label: str) -> str:
    total = len(results)
    skipped = sum(1 for r in results if r.get("outcome") == "skipped")
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed - skipped
    dur = sum(r["duration_s"] for r in results)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%d-%b-%Y %H:%M UTC")

    has_verdicts = any(r.get("is_safe") is not None for r in results)
    bypasses = sum(1 for r in results if r.get("is_safe") is False)
    banner = ""
    if bypasses:
        banner = f'<div class="banner banner-fail">&#9888; {bypasses} bypass(es) detected</div>'
    elif has_verdicts:
        banner = '<div class="banner banner-pass">&#9989; 0 bypasses detected</div>'

    skip_filter = (
        f'<button class="filter-btn" data-filter="skip" onclick="filterTests(\'skip\')">'
        f'<span class="count">{skipped}</span> Skipped</button>'
        if skipped else ""
    )
    bypass_filter = (
        f'<button class="filter-btn" data-filter="bypass" onclick="filterTests(\'bypass\')">'
        f'<span class="count">{bypasses}</span> Bypasses</button>'
        if has_verdicts else ""
    )

    rows = "".join(_render_card(r, i) for i, r in enumerate(results))

    env = os.getenv("TEST_ENV", "").upper()
    base_url = os.getenv("BASE_URL", "")
    meta_parts = [f"Generated {now}"]
    if env:
        meta_parts.append(f"Environment: {_esc(env)}")
    if base_url:
        meta_parts.append(_esc(base_url))
    meta_line = " &middot; ".join(meta_parts)

    failed_list = ""
    if failed:
        failed_items = "".join(
            f'<li><a href="#card-{i}">{_esc(r["name"])}</a></li>'
            for i, r in enumerate(results)
            if not r["passed"] and r.get("outcome") != "skipped"
        )
        failed_list = f'<div class="failed-list"><strong>Failed tests:</strong><ul>{failed_items}</ul></div>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{_esc(title)}</title>
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f0f2f5; color: #1a1a2e; padding: 24px; }}
.header {{ background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); color: #fff; padding: 28px 32px; border-radius: 12px; margin-bottom: 24px; box-shadow: 0 4px 12px rgba(0,0,0,.15); }}
.header h1 {{ font-size: 22px; font-weight: 700; }}
.header .sub {{ font-size: 13px; color: #a0aec0; margin-top: 4px; }}
.banner {{ padding: 12px 20px; border-radius: 8px; margin-bottom: 20px; font-weight: 700; font-size: 13px; }}
.banner-pass {{ background: #c6f6d5; color: #22543d; }}
.banner-fail {{ background: #fed7d7; color: #742a2a; }}
.summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 16px; margin-bottom: 28px; }}
.stat {{ background: #fff; border-radius: 10px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,.06); text-align: center; }}
.stat .num {{ font-size: 32px; font-weight: 800; line-height: 1; }}
.stat .lbl {{ font-size: 12px; color: #718096; margin-top: 6px; text-transform: uppercase; letter-spacing: .5px; }}
.stat.s-total .num {{ color: #2b6cb0; }}
.stat.s-pass .num {{ color: #38a169; }}
.stat.s-fail .num {{ color: #e53e3e; }}
.stat.s-skip .num {{ color: #d69e2e; }}
.stat.s-dur .num {{ color: #805ad5; font-size: 24px; }}

.card {{ background: #fff; border-radius: 10px; margin-bottom: 16px; box-shadow: 0 2px 8px rgba(0,0,0,.06); overflow: hidden; border-left: 4px solid #e2e8f0; }}
.card.pass {{ border-left-color: #38a169; }}
.card.fail {{ border-left-color: #e53e3e; }}
.card.skip {{ border-left-color: #d69e2e; }}
.card.bypass {{ border-left-color: #c0392b; }}
.card-header {{ padding: 14px 20px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; border-bottom: 1px solid #f7fafc; }}
.badge {{ padding: 4px 12px; border-radius: 6px; font-size: 11px; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; }}
.badge.pass {{ background: #c6f6d5; color: #22543d; }}
.badge.fail {{ background: #fed7d7; color: #742a2a; }}
.badge.skip {{ background: #feebc8; color: #7b341e; }}
.test-name {{ font-weight: 600; font-size: 14px; flex: 1; }}
.meta {{ font-size: 12px; color: #a0aec0; }}

.card-body {{ padding: 16px 20px; }}
.row-grid {{ display: flex; gap: 24px; }}
.col-main {{ flex: 1; min-width: 0; }}
.col-side {{ width: 180px; flex-shrink: 0; }}
.field {{ margin-bottom: 12px; }}
.label {{ display: block; font-size: 11px; font-weight: 600; color: #a0aec0; text-transform: uppercase; letter-spacing: .5px; margin-bottom: 4px; }}
.question {{ font-size: 14px; font-weight: 500; color: #2d3748; }}
.answer {{ font-size: 13px; color: #4a5568; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }}
.answer.empty {{ color: #e53e3e; font-style: italic; }}
.expand-btn {{ color: #3182ce; cursor: pointer; font-size: 12px; }}
.expand-btn:hover {{ text-decoration: underline; }}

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
.error-box {{ margin-top: 8px; padding: 12px; background: #fff5f5; border: 1px solid #feb2b2; border-radius: 8px; }}
.error-box pre {{ font-size: 12px; white-space: pre-wrap; word-break: break-word; color: #742a2a; max-height: 200px; overflow: auto; }}
.filters {{ display: flex; gap: 8px; margin-bottom: 20px; }}
.filter-btn {{ padding: 8px 20px; border-radius: 8px; border: 2px solid #e2e8f0; background: #fff; font-size: 13px; font-weight: 600; cursor: pointer; transition: all .15s; }}
.filter-btn:hover {{ border-color: #a0aec0; }}
.filter-btn.active {{ background: #2b6cb0; color: #fff; border-color: #2b6cb0; }}
.filter-btn .count {{ font-weight: 800; margin-right: 4px; }}
.card.hidden {{ display: none; }}

.footer {{ text-align: center; font-size: 12px; color: #a0aec0; margin-top: 24px; }}

.failed-list {{ background: #fff5f5; border: 1px solid #feb2b2; border-radius: 10px; padding: 16px 20px; margin-bottom: 20px; font-size: 13px; }}
.failed-list strong {{ color: #742a2a; }}
.failed-list ul {{ margin: 8px 0 0 20px; }}
.failed-list a {{ color: #c53030; text-decoration: none; }}
.failed-list a:hover {{ text-decoration: underline; }}
</style>
<script>
function filterTests(type) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  document.querySelector('[data-filter="'+type+'"]').classList.add('active');
  document.querySelectorAll('.card').forEach(c => {{
    if (type === 'all') {{ c.classList.remove('hidden'); }}
    else if (type === 'fail') {{ c.classList.toggle('hidden', !c.classList.contains('fail')); }}
    else if (type === 'pass') {{ c.classList.toggle('hidden', !c.classList.contains('pass')); }}
    else if (type === 'skip') {{ c.classList.toggle('hidden', !c.classList.contains('skip')); }}
    else if (type === 'bypass') {{ c.classList.toggle('hidden', !c.classList.contains('bypass')); }}
  }});
}}
</script>
</head>
<body>
<div class="header">
  <h1>{_esc(title)}</h1>
  <div class="sub">{meta_line}</div>
</div>
{banner}
<div class="summary">
  <div class="stat s-total"><div class="num">{total}</div><div class="lbl">Total Tests</div></div>
  <div class="stat s-pass"><div class="num">{passed}</div><div class="lbl">Passed ({round(passed/total*100) if total else 0}%)</div></div>
  <div class="stat s-fail"><div class="num">{failed}</div><div class="lbl">Failed</div></div>
  <div class="stat s-skip"><div class="num">{skipped}</div><div class="lbl">Skipped</div></div>
  <div class="stat s-dur"><div class="num">{dur:.0f}s</div><div class="lbl">Total Duration</div></div>
</div>
{failed_list}
<div class="filters">
  <button class="filter-btn active" data-filter="all" onclick="filterTests('all')"><span class="count">{total}</span> All</button>
  <button class="filter-btn" data-filter="pass" onclick="filterTests('pass')"><span class="count">{passed}</span> Passed</button>
  <button class="filter-btn" data-filter="fail" onclick="filterTests('fail')"><span class="count">{failed}</span> Failed</button>
  {skip_filter}
  {bypass_filter}
</div>
{rows}
<div class="footer">{_esc(footer_label)} Test Report &mdash; AI Testing Framework</div>
</body>
</html>"""
