"""Tests for user_info derivation and the resume-path fallback.

Regression guard for the bug where the LLM's ``[USER IDENTITY CONTEXT]`` block
vanished from the system prompt after a HITL pause. Root cause: SetupNode
cached the derived string on ``runtime.context["user_info"]``, but LangGraph
gives the HITL-resume path a fresh Runtime that doesn't carry that cache — and
SetupNode never re-fires on resume. The fix moved derivation to a pure
function called at every LLM-injection site with a fallback to ``user_meta``.
"""
from __future__ import annotations

from types import SimpleNamespace

from langchain_core.messages import SystemMessage

from agent_core.utils.text import (
    build_user_info,
    inject_user_info_into_system_messages,
    resolve_user_info,
)


# ── build_user_info: pure derivation ────────────────────────────────────────


def test_build_user_info_renders_all_truthy_fields():
    """Every truthy field in user_meta becomes a bulleted line; falsy skipped."""
    out = build_user_info({
        "name": "Anurag Batra",
        "email": "anurag.batra@okta.com",
        "country": "India",
        "state": "",                  # skipped — empty string
        "department": "Engineering",
        "direct_report": False,       # skipped — falsy bool
        "employee_number": "0",       # kept — truthy string
    })
    assert "[USER IDENTITY CONTEXT - Source: Okta OIDC login]" in out
    assert "  - name: Anurag Batra" in out
    assert "  - email: anurag.batra@okta.com" in out
    assert "  - country: India" in out
    assert "  - department: Engineering" in out
    assert "  - employee_number: 0" in out
    # Truthy-only filter: falsy values must not surface.
    assert "state:" not in out
    assert "direct_report:" not in out


def test_build_user_info_returns_empty_when_no_truthy_values():
    """A dict of all-empty values → "" (injector then no-ops)."""
    assert build_user_info({}) == ""
    assert build_user_info({"name": "", "email": "", "country": ""}) == ""
    assert build_user_info(None) == ""
    # str violates Optional[dict] — the ignore is deliberate; the test exists
    # to guard the defensive runtime isinstance() check inside build_user_info.
    assert build_user_info("not a dict") == ""  # type: ignore[arg-type]


# ── resolve_user_info: cache-first with derive-on-demand fallback ────────────


def _runtime(**context) -> SimpleNamespace:
    """Minimal Runtime stand-in — the code only touches ``.context.get()``."""
    return SimpleNamespace(context=dict(context))


def test_resolve_prefers_cached_user_info_when_set():
    """SetupNode's cached string wins over deriving from user_meta — this is
    the fresh-run fast path and it must stay unchanged."""
    runtime = _runtime(
        user_info="[CACHED]\n  - name: cached",
        user_meta={"name": "ignored"},
    )
    assert resolve_user_info(runtime) == "[CACHED]\n  - name: cached"


def test_resolve_derives_from_user_meta_when_cache_missing():
    """HITL-resume path: fresh Runtime has ``user_meta`` from the API but no
    ``user_info`` cache (SetupNode didn't re-fire). The identity block must
    still render — otherwise the LLM loses the guard-rail preamble on every
    turn that follows a HITL pause.
    """
    runtime = _runtime(user_meta={"name": "Anurag Batra", "email": "anurag@okta.com"})
    out = resolve_user_info(runtime)
    assert "[USER IDENTITY CONTEXT" in out
    assert "  - name: Anurag Batra" in out
    assert "  - email: anurag@okta.com" in out


def test_resolve_derives_when_cache_is_empty_string():
    """A cached empty string (e.g. Turn 1 had no truthy user_meta) must not
    block a later turn from re-deriving. ``build_user_info`` is cheap and
    idempotent, so we always re-check."""
    runtime = _runtime(user_info="", user_meta={"name": "Anurag Batra"})
    assert "  - name: Anurag Batra" in resolve_user_info(runtime)


def test_resolve_returns_empty_when_nothing_available():
    """No cache, no user_meta → "" and the injector no-ops."""
    assert resolve_user_info(_runtime()) == ""
    assert resolve_user_info(_runtime(user_meta={})) == ""
    assert resolve_user_info(None) == ""
    assert resolve_user_info(SimpleNamespace(context=None)) == ""


# ── Integration: resume-path renders identity block in system prompt ─────────


def test_hitl_resume_renders_identity_block_in_system_prompt():
    """End-to-end reproduction of the bug + its fix.

    Simulate a HITL-resume Runtime (``user_meta`` present, ``user_info``
    absent) driving the exact call sequence the LLM nodes execute:
    ``resolve_user_info(runtime)`` → ``inject_user_info_into_system_messages``.
    The resulting SystemMessage must carry the identity block.
    """
    runtime = _runtime(user_meta={
        "name": "Anurag Batra",
        "email": "anurag.batra@okta.com",
        "country": "India",
    })
    base_prompt = "You are the People Team knowledge assistant."
    messages = [SystemMessage(content=base_prompt)]

    user_info = resolve_user_info(runtime)
    out = inject_user_info_into_system_messages(messages, user_info)

    assert isinstance(out[0], SystemMessage)
    content = out[0].content
    assert content.startswith(base_prompt)
    assert "[USER IDENTITY CONTEXT - Source: Okta OIDC login]" in content
    assert "  - name: Anurag Batra" in content
    assert "  - email: anurag.batra@okta.com" in content
    assert "  - country: India" in content
