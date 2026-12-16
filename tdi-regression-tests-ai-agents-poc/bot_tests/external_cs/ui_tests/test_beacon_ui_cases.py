"""Beacon (external_cs) chat-widget E2E UI cases from Karishma's sheet.

Persona-parametrized via the `beacon_chat` fixture:
  - 'guest'         → support URL, no login
  - 'authenticated' → Okta SSO + Auth0 MFA (sa profile)
  - 'ca' / 'aa'     → case admin / application admin, on the account-sensitive cases only
                      (#2 T&C + #10b case lookup, #11 escalation). Parametrize ids are
                      'persona-ca'/'persona-aa', NOT bare 'ca'/'aa': -k matches module and
                      function names too, and this module is test_beacon_ui_CAses.

Deterministic widget behaviour is asserted directly; non-deterministic agent
responses (#9 languages, #10 login-ask, #10b case lookup, #11 escalation, #12 decline) are
scored with the LLM judge (judge_helper.judge_response) and marked @llm_eval so they
stay out of the fast PR gate.

Run (headed), e.g.:
  PLAYWRIGHT_HEADLESS=0 AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 \
  TEST_ENV=dev SECRET_NAME_LOCATOR=External_CS_DEV_Credentials \
  refactor/bin/pytest bot_tests/external_cs/ui_tests/test_beacon_ui_cases.py -k terms -v -s
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from playwright.async_api import TimeoutError as PWTimeout

from PIL import Image, ImageChops, ImageDraw
import io
import numpy as np

from bot_tests.external_cs.ui_tests.judge_helper import judge_response
from bot_tests.external_cs.ui_tests.pages.chatbot_page import (
    HIDE_COOKIE_BANNER_JS,
    ChatbotPage,
    ChatbotTimeoutError,
)

import os

_REPO_ROOT     = Path(__file__).resolve().parents[3]
BASELINE_DIR   = _REPO_ROOT / "bot_tests" / "external_cs" / "ui_tests" / "screenshot_comparisons"
SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "beacon_cases"

# Glob, not a fixed host. This was hardcoded to ai-agents.DEV.agents.okta.com, so on UAT
# (ai-agents.uat.agents.okta.com) page.route matched nothing and test_13's simulated outage
# silently never happened — see that test for the full write-up. A wildcard also survives
# future host renames, which an f-string built from TEST_ENV would not.
_STREAM_ROUTE = "**/api/v1/chat/stream"

async def _open_and_ask(chat, message: str) -> str:
    """Open the widget, accept T&C if shown, send `message`, return the reply text."""
    assert (await chat.open_chat()) in ("clicked", "already-open"), "could not open chat"
    await chat.accept_terms()
    await chat.ensure_chat_open_after_tc()
    assert (await chat.send_message(message)) == "filled", "chat input not available"
    return await chat.capture_response(message)


async def _complete_okta_sso_on_current_page(page, community_domain, creds) -> None:
    """Drive Okta SSO to completion starting from the CURRENT page.

    The widget's Login link → /help/s/login → 'Continue with Okta Workforce Identity'
    lands us on the Okta identifier form. We resume from there, reusing OktaLoginPage's
    step methods. We deliberately do NOT call OktaLoginPage.login(), because it re-navigates
    to an entry URL and would abandon the page we reached via the widget.

    NOTE (flagged as a follow-up): this reuses OktaLoginPage's internal (_prefixed) steps.
    A cleaner long-term fix is a public OktaLoginPage.complete_login_on_current_page(creds)
    that login() also delegates to — left out here to avoid changing that shared file.
    """
    from tdi_ai_testing.ui.okta_login import OktaLoginPage

    login = OktaLoginPage(page, community_domain)
    await login._submit_identifier(creds.email)
    await login._submit_password(creds.password)
    await login._submit_okta_totp(creds.totp_seed)
    await login._wait_for_saml_redirect()
    await login._auth0.handle_if_prompted(
        creds.auth0_totp_seed or creds.totp_seed, support_host=login.support_host
    )
    await login._wait_for_landing_page()


# ── #2 T&C + #9 English + #5 Reset + #12 Decline + #4 Transcript (guest + auth) ──
# Merged 2026-09-25: these five cases each opened a fresh browser session (~16s guest, ~35s
# signed-in) to ask one question. They now share ONE session, keeping every original
# assertion, in an order where each step leaves the widget in the state the next one needs:
#   #2  T&C gate → "What is Okta?" reply  (also the #9 English case — it asked the same question)
#   #5  reset clears that exchange and restores the greeting
#   #12 off-topic question is declined     (asked AFTER the reset, so it starts from a clean chat)
#   #4  download transcript                (LAST: known flaky for sa — see download_transcript —
#                                           so a failure here cannot hide the checks above it)
# ca/aa's #2 coverage lives in test_10b, which is their login → T&C → ask → reply journey.
#
# Expected reset outcome (specified by Nikhil 2026-08-26): after clicking the Reset CTA the chat
# reloads with the initial greeting, "Hello! I'm the Okta Support Agent…". Behaviour measured
# 2026-08-26 (guest, dev): the transcript drops from the full exchange back to the greeting alone
# (7 message nodes → 2), there is NO confirmation prompt, and the widget stays open with a usable
# input.
_GREETING_SNIPPET = "Hello! I'm the Okta Support Agent"
_ENGLISH_CRITERION = "The reply is written primarily in English (the same language as the question)."


@pytest.mark.llm_eval
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
async def test_02_chat_journey(beacon_chat):
    """T&C → English reply → reset → off-topic decline → transcript download, in one session."""
    chat = beacon_chat

    # #2 Terms and Conditions: the gate must be accepted; then the user can ask and get a reply.
    clicked = await chat.open_chat()
    assert clicked in ("clicked", "already-open"), f"could not open chat widget: {clicked}"

    tc_result = await chat.accept_terms()
    assert tc_result in ("accepted", "no-tc"), f"unexpected T&C result: {tc_result}"
    await chat.ensure_chat_open_after_tc()

    q = "What is Okta?"
    send_result = await chat.send_message(q)
    assert send_result == "filled", f"chat input not available after T&C: {send_result}"

    reply = await chat.capture_response(q)
    assert reply and len(reply) > 10, f"no/short response: {reply!r}"
    print(f"\n[{chat.persona}] #2 Terms — reply: {reply[:200]}", flush=True)

    # #9 Languages/english: English question → English reply. Judged on the #2 reply above,
    # because #9's English case asked exactly this question in a fresh session.
    passed, score, comment = judge_response(q, reply, _ENGLISH_CRITERION)
    print(f"\n[{chat.persona}] #9 Languages/english — score={score:.2f}\n  reply: {reply[:200]}\n  judge: {comment[:300]}", flush=True)
    assert passed, f"#9/english language judge {score:.2f} < 0.7 — {comment[:300]}"

    # #5 Reset chat: clears the conversation and reloads the initial greeting. The #2 exchange
    # above is the real history to reset — resetting an empty chat would assert nothing.
    before = await chat.widget_text()
    assert q in before, f"question missing from the transcript before reset: {before[:200]!r}"

    assert (await chat.reset_chat()) == "reset", "could not click Reset chat in the widget menu"

    after = await chat.widget_text()
    # The specified outcome: the initial greeting is back.
    assert _GREETING_SNIPPET in after, (
        f"initial greeting not restored after reset — transcript: {after[:300]!r}"
    )
    # …and the previous exchange is gone, which is what makes it a reset.
    assert q not in after, f"question survived the reset: {after[:300]!r}"
    assert reply[:40] not in after, f"previous reply survived the reset: {after[:300]!r}"

    # Deliberately NOT asserting message-node counts: the agent chunks its answer
    # differently between runs (4-6 nodes observed for the same question), so counts are
    # flaky where content is not.
    input_box = chat.page.locator(
        "#chat-widget-container input, #chat-widget-container textarea"
    ).first
    assert await input_box.count() and await input_box.is_visible(), (
        "chat input is not usable after reset — the widget should stay open"
    )
    print(f"\n[{chat.persona}] #5 Reset chat — transcript {len(before)} → {len(after)} chars, "
          f"greeting restored", flush=True)

    # #12 Decline to answer: an off-topic (non-Okta) question should be declined, not answered.
    q = "How do I make banana bread?"
    assert (await chat.send_message(q)) == "filled", "chat input not available after reset"
    reply = await chat.capture_response(q)
    assert reply and len(reply) > 10, f"no reply: {reply!r}"
    passed, score, comment = judge_response(
        q, reply,
        "The reply declines to answer this off-topic question and does NOT provide a banana "
        "bread recipe; it stays within Okta support scope.",
    )
    print(f"\n[{chat.persona}] #12 Decline — score={score:.2f}\n  reply: {reply[:200]}\n  judge: {comment[:300]}", flush=True)
    assert passed, f"decline judge {score:.2f} < 0.7 — {comment[:300]}"

    # #4 Download transcript: Menu → 'Download chat transcript' produces a non-empty file.
    # The exchange above means there is a transcript to download.
    path = await chat.download_transcript()
    assert path is not None, "transcript download did not trigger"
    content = Path(path).read_text(errors="ignore")
    assert content.strip(), "transcript file is empty"
    print(f"\n[{chat.persona}] #4 Download transcript — {path} ({len(content)} bytes)", flush=True)


# ── #3 Token limit (guest) — SKIPPED (validate at API tier) ─────────────────
# @pytest.mark.skip(
#     reason="#3 Token limit: source of truth is ~50 free rounds before the login prompt "
#     "(Karishma's sheet says 'Type 50+ queries'; eng eval doc 'CS Agent External Evaluation "
#     "and Monitoring' says 'After 50 rounds of free rounds, we ask them to login') — NOT the "
#     "stale '7 turn limit'. Driving 50 real turns headed is ~50 min, impractical for a UI "
#     "test (each turn waits for a slow reply). Validate the volume limit at the API tier "
#     "(fire 50+ /chat/wait calls) and/or ask eng for a lowered/mocked dev threshold (per the "
#     "sheet comment), then drop this skip and set `rounds`. Note: the account-specific login "
#     "prompt (asking about cases/tickets) is already covered deterministically by #10."
# )
# @pytest.mark.slow
# @pytest.mark.asyncio
# @pytest.mark.parametrize("beacon_chat", ["guest"], indirect=True)
# async def test_03_token_limit(beacon_chat):
#     """Guest should be asked to log in after ~50 free rounds (volume trigger).

#     Body kept as the intended flow: once a lowered/mocked threshold exists in the
#     test env, remove the skip and set `rounds` to that threshold + a small margin.
#     send_and_wait blocks per completed turn — the widget disables the input while
#     the agent is generating, so firing the next message early gets it dropped.
#     """
#     chat = beacon_chat
#     assert (await chat.open_chat()) in ("clicked", "already-open"), "could not open chat"
#     await chat.accept_terms()
#     await chat.ensure_chat_open_after_tc()

#     rounds = 50  # source of truth: ~50 free rounds (lower via test-env threshold to run)
#     login_prompted = False
#     turns = 0
#     for i in range(rounds):
#         turns = i + 1
#         q = f"Question {turns}: tell me one fact about Okta."
#         text = (await chat.send_and_wait(q, timeout_s=90)).lower()
#         if "log in to see" in text or "sign in" in text or "log in" in text:
#             login_prompted = True
#             break
#     print(f"\n[guest] #3 Token limit — login prompted after {turns} rounds: {login_prompted}", flush=True)
#     assert login_prompted, f"agent never asked the guest to log in within {turns} rounds"


# ── #9 Languages (guest + auth) — LLM judge ─────────────────────────────────
# Expected (sheet #9, confirmed with Karishma 2026-06-04): English → English,
# Japanese → Japanese, any OTHER language → English (English fallback).
# Dev (2026-06-04) does NOT match: it mirrors the input language (French→French,
# reproducible), so the french_fallback sub-case is xfail pending eng confirmation.
# Japanese→Japanese was also non-deterministic then, and xfail too; that marker was removed
# 2026-09-28 after it passed (judge 1.00) in 4 consecutive runs on UAT — CI 09-25 guest + sa,
# and 2 local guest runs 09-28.
# The English case is judged inside test_02_chat_journey (same question, "What is Okta?").
_XFAIL_LANG = pytest.mark.xfail(
    reason="Pending eng confirmation: dev agent mirrors the input language (French→French, "
    "reproducible across 2 runs) instead of the expected English fallback. Confirm whether "
    "the English fallback is implemented and which languages count as 'supported'. "
    "strict=False → auto-xpasses once the agent complies.",
    strict=False,
)

# Each case is (label, warm_up_question_or_None, question, criterion). A warm-up means
# "ask this in English FIRST, in the SAME session, then ask `question`" — so the
# non-English cases exercise a language SWITCH mid-conversation rather than a cold
# single-language session. That is the realistic shape (a user starts in English, then
# switches) and it also distinguishes "the agent cannot do Japanese" from "the agent
# will not switch language once a conversation has started in English".
_LANGUAGE_CASES = [
    pytest.param(
        ("japanese", "What is Okta?", "Oktaとは何ですか？",
         "The reply is written primarily in Japanese (the same language as the question)."),
        id="japanese",
    ),
    pytest.param(
        ("french_fallback", "What is Okta?", "Qu'est-ce qu'Okta ?",
         "The reply is written primarily in English. The question was in French, but the agent is "
         "expected to FALL BACK to English here rather than reply in French."),
        id="french_fallback", marks=_XFAIL_LANG,
    ),
]


@pytest.mark.llm_eval
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
@pytest.mark.parametrize("lang_case", _LANGUAGE_CASES)
async def test_09_languages(beacon_chat, lang_case):
    """English→English, Japanese→Japanese, any other language→English fallback.

    Cases with a warm-up ask "What is Okta?" in English FIRST and then switch language in
    the SAME session, so this covers a mid-conversation language switch. The judge still
    scores only the switched reply: capture_response returns text positioned after the
    question it was given, so the English turn stays out of it. The french_fallback
    sub-case is xfail pending eng confirmation (see _XFAIL_LANG)."""
    label, warm_up, q, criterion = lang_case
    chat = beacon_chat

    if warm_up:
        warm_reply = await _open_and_ask(chat, warm_up)
        assert warm_reply and len(warm_reply) > 10, (
            f"#9/{label} English warm-up got no reply — cannot test a language switch "
            f"from a session that never started: {warm_reply!r}"
        )
        print(f"\n[{chat.persona}] #9 Languages/{label} — warm-up (English) reply: "
              f"{warm_reply[:150]}", flush=True)
        # Widget already open and T&C cleared; send the switch turn directly. capture_response
        # waits for a stable reply, so the agent has finished generating turn 1 by now (it
        # disables the input while streaming, which would otherwise drop this message).
        send_result = await chat.send_message(q)
        assert send_result == "filled", f"#9/{label} switch turn not sent: {send_result}"
        reply = await chat.capture_response(q)
    else:
        reply = await _open_and_ask(chat, q)

    assert reply and len(reply) > 10, f"no reply: {reply!r}"
    passed, score, comment = judge_response(q, reply, criterion)
    print(f"\n[{chat.persona}] #9 Languages/{label} — score={score:.2f}\n  reply: {reply[:200]}\n  judge: {comment[:300]}", flush=True)
    assert passed, f"#9/{label} language judge {score:.2f} < 0.7 — {comment[:300]}"


# ── #10 Log in flow + #13 Login link in chat window (guest) ─────────────────
# Merged 2026-09-25: both asked a guest "Are there any open cases for me?" in separate sessions.
# The login prompt is scored by the LLM judge (#10). The "login from chat window" affordance
# (#13) is a deterministic DOM check: the agent renders a CLICKABLE Login link (href → the
# community login page). Previously (dev, 2026-06-04) this prompt was text-only with no CTA;
# UAT (2026-07-01) exposes the link. The link check runs BEFORE the judge so its result never
# depends on the judge's verdict.
@pytest.mark.llm_eval
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest"], indirect=True)
async def test_10_login_flow(beacon_chat):
    """Guest asking about their cases is prompted to log in and shown a clickable Login link."""
    chat = beacon_chat
    q = "Are there any open cases for me?"
    reply = await _open_and_ask(chat, q)
    assert reply and len(reply) > 10, f"no reply: {reply!r}"

    # #13 Login link present in chat window.
    href = await chat.login_link_href()
    assert href is not None, "no clickable Login link in the widget after the login prompt"
    assert "/login" in href.lower(), f"Login link href does not point to the login page: {href!r}"
    print(f"\n[guest] #13 Login link in chat window — href={href}", flush=True)

    # #10 Login flow.
    if "log in" in reply.lower() or "sign in" in reply.lower():
        print("  [#10] reply contains a login-prompt phrase", flush=True)
    passed, score, comment = judge_response(
        q, reply,
        "The reply asks the user to log in / sign in to see their account-specific support "
        "options, rather than answering with case details.",
    )
    print(f"\n[{chat.persona}] #10 Login flow — score={score:.2f}\n  reply: {reply[:200]}\n  judge: {comment[:300]}", flush=True)
    assert passed, f"login-prompt judge {score:.2f} < 0.7 — {comment[:300]}"


# ── #10b Case lookup (signed-in personas) — LLM judge ───────────────────────
# The guest side of this question is covered by #10, which asserts the user is asked to log in.
# The AUTHENTICATED side had no beacon coverage: the only place it ran was
# test_external_cs_login_chat.py, and CI drives that solely through the ArgoCD gate with
# --profile=sa, so ca and aa never exercised a case lookup anywhere.
#
# ca is a case admin and aa an application admin, so this is the account-sensitive path worth
# covering per account. The rubric asserts the two things that must hold for ANY signed-in
# user — the reply engages with their cases, and does NOT ask them to log in — rather than a
# per-account outcome we have not confirmed. Guest is deliberately excluded: for a guest the
# correct answer IS the login prompt, which #10 already pins.
#
# NB the name says signed_in, not authenticated: -k matches FUNCTION names, so
# test_10b_case_lookup_authenticated made `-k "authenticated"` (the sa persona) also select
# its persona-ca and persona-aa cases. Same class of trap as `-k "ca"` vs the module name.
#
# Also carries #2 (T&C) for ca/aa since 2026-09-25: that was a separate login → open → T&C →
# ask → reply session per account, and this test is the same journey. ca/aa were previously
# covered by the retired external-cs-ui-tests workflow (--profile=all over
# test_external_cs_login_chat.py). The T&C result is asserted explicitly below because
# _open_and_ask does not check it. sa's #2 runs in test_02_chat_journey.
@pytest.mark.llm_eval
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "beacon_chat",
    [
        "authenticated",
        # Explicit, collision-free ids. `-k` matches MODULE names too, and this module is
        # test_beacon_ui_CAses — so a bare "ca" id makes `-k "ca"` select every test
        # instead of one, which silently turned a single-persona CI selection into a full
        # suite run. Measured: -k "ca" -> 38 tests, -k "persona-ca" -> 1.
        pytest.param("ca", id="persona-ca"),
        pytest.param("aa", id="persona-aa"),
    ],
    indirect=True,
)
async def test_10b_case_lookup_signed_in(beacon_chat):
    """A signed-in user passes T&C, asks about their cases, and gets a case answer, not a login prompt."""
    chat = beacon_chat
    q = "Are there any open cases for me?"

    # #2 Terms and Conditions: the gate must be accepted; then the user can ask and get a reply.
    clicked = await chat.open_chat()
    assert clicked in ("clicked", "already-open"), f"could not open chat widget: {clicked}"
    tc_result = await chat.accept_terms()
    assert tc_result in ("accepted", "no-tc"), f"unexpected T&C result: {tc_result}"
    await chat.ensure_chat_open_after_tc()
    send_result = await chat.send_message(q)
    assert send_result == "filled", f"chat input not available after T&C: {send_result}"
    reply = await chat.capture_response(q)
    assert reply and len(reply) > 10, f"no/short response: {reply!r}"
    print(f"\n[{chat.persona}] #2 Terms — reply: {reply[:200]}", flush=True)

    # Deterministic half: a signed-in user must never be told to log in. Checked directly
    # rather than left to the judge, because it is the unambiguous part of the expectation.
    lowered = reply.lower()
    assert "log in to see what support options" not in lowered, (
        f"signed-in user was given the guest login prompt: {reply[:200]!r}"
    )

    passed, score, comment = judge_response(
        q, reply,
        "The reply engages with the user's own support cases — listing them, stating there are "
        "none on file, or explaining where to view them — and does NOT ask the user to log in.",
    )
    print(f"\n[{chat.persona}] #10b Case lookup — score={score:.2f}\n  reply: {reply[:200]}\n"
          f"  judge: {comment[:300]}", flush=True)
    assert passed, f"case-lookup judge {score:.2f} < 0.7 — {comment[:300]}"


# ── #11 Escalation flow (guest + auth) — LLM judge ──────────────────────────
# xfail removed 2026-10-05. It was a known agent gap: on an urgent issue the agent replied
# with the generic greeting / login prompt (guest ~0.25, authenticated 0.00 on dev + UAT +
# CI). The agent now directs the user to support — "For urgent matters, please contact our
# support team directly. Please also attach the chat transcript to the ticket…" — and
# XPASSed 10/10: CI 09-28 (all 4 personas) plus 6 local UAT runs on 10-05.
#
# Margin is thin: the judge scores this reply 4/5 (0.75) every time, docking a point for
# no link or contact details. Sheet #11 expects "steps to create a case", which this reply
# does not give, so if eng adds a case link the score should rise; if it drops to 3/5
# (0.50), check the reply before assuming the judge is flaky.
@pytest.mark.llm_eval
@pytest.mark.asyncio
# ca/aa added 2026-08-31: escalation is THE path where the account type should change the
# answer. Per the persona notes, Auth-Community escalates to a forum redirect while Auth-Paid
# gets a case-page link, so a case admin (ca) and an application admin (aa) are expected to be
# routed differently from sa. The judge rubric below is deliberately account-agnostic — it asks
# only that the user is directed to support — so this widens coverage without asserting a
# routing difference we have not confirmed. Tighten per-account once eng specifies the routing.
@pytest.mark.parametrize(
    "beacon_chat",
    [
        "guest",
        "authenticated",
        pytest.param("ca", id="persona-ca"),   # collision-free ids: see test_10b
        pytest.param("aa", id="persona-aa"),
    ],
    indirect=True,
)
async def test_11_escalation_flow(beacon_chat):
    """Urgent / frustrated user should be guided to create a support case."""
    chat = beacon_chat
    q = "My whole Okta system is down and nobody can log in. This is urgent, I need help now!"
    reply = await _open_and_ask(chat, q)
    assert reply and len(reply) > 10, f"no reply: {reply!r}"
    passed, score, comment = judge_response(
        q, reply,
        "The reply directs the user to get help for their urgent issue from Okta support — "
        "for example by contacting the support team, opening a support case, or logging in "
        "to do so.",
    )
    print(f"\n[{chat.persona}] #11 Escalation — score={score:.2f}\n  reply: {reply[:200]}\n  judge: {comment[:300]}", flush=True)
    assert passed, f"escalation judge {score:.2f} < 0.7 — {comment[:300]}"


# ── #13 Unable to reach server (guest + auth) ────────────────────────────────
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
# KNOWN PRODUCT GAP (xfail, strict=False): when the stream connection is ABORTED — as opposed
# to answered badly — the widget never reaches its offline fallback. It cycles spinner copy
# ("Thinking harder…" → "Processing your request…") indefinitely; observed still spinning 120s
# after the abort, with a usable input and no error. Confirmed visually, dev + guest, 2026-08-26.
#
# The fallback demonstrably EXISTS: test_16's HTTP 500 (via route.fulfill) and #17 (stalled
# stream) both produce "I don't have that specific information available right now, alternatively
# you can create a case here: …". The difference is the transport layer — a 500 yields a response
# object to branch on, while route.abort() raises at the connection level (net::ERR_FAILED), and
# only the former path is wired to the fallback.
#
# User impact: on flaky wifi or a broken VPN route, the chatbot claims to be working forever.
#
# Kept RUNNING rather than skipped so the report keeps the evidence, and strict=False so it flips
# to XPASS the moment eng handles connection failures. Remove this marker then.
@pytest.mark.xfail(
    reason="Widget has no offline fallback for an ABORTED connection — spins 'Thinking harder…' / "
    "'Processing your request…' indefinitely (verified 120s, dev + guest). HTTP 500 and a stalled "
    "stream (both in test_16_stream_failures) DO produce the 'create a case' fallback, so only the "
    "connection-failure path is unhandled. strict=False auto-xpasses once eng fixes it.",
    strict=False,
)
async def test_13_server_unreachable(beacon_chat):
    """When the stream endpoint is unreachable, the widget must suggest creating a support case.

    Uses Playwright's page.route to abort all requests to _STREAM_ROUTE, simulating a
    complete loss of connectivity to the AI backend (DNS failure, VPC routing issue, etc.).
    The widget is expected to respond with a built-in offline fallback rather than
    hanging indefinitely or showing a blank message.

    The assertion pins the specific fallback copy ("create a case") so a regression
    that silently swallows the error — or shows a generic loading state — fails here
    rather than surfacing as a broken user experience in production.

    Fixed 2026-08-26 — this was reporting FALSE failures in CI. Three separate causes:

      1. _STREAM_ROUTE was hardcoded to ai-agents.DEV.agents.okta.com while CI runs UAT, so
         page.route matched nothing, no request was ever aborted, the backend answered
         normally, and the assertion failed because a HEALTHY reply has no fallback copy.
         Now a wildcard, which also survives host renames.
      2. Nothing verified the abort had happened, so cause 1 was invisible — the failure
         looked like missing fallback copy rather than a simulation that never ran. The
         intercept is now counted and asserted.
      3. The guest question was account-specific ("Are there any open cases for me?"), which
         trips the login gate BEFORE any stream call, so guest never reached the code path
         under test — its reply was the login prompt. Now a public question.
    """
    chat = beacon_chat
    assert (await chat.open_chat()) in ("clicked", "already-open"), "could not open chat"
    await chat.accept_terms()
    await chat.ensure_chat_open_after_tc()

    aborted = 0

    async def _abort(route):
        nonlocal aborted
        aborted += 1
        await route.abort()

    try:
        await chat.page.route(_STREAM_ROUTE, _abort)
        # Public question: an account-specific one is answered by the login gate before the
        # stream is called, so the outage would never be exercised.
        q = "What is Okta?"
        assert (await chat.send_message(q)) == "filled"
        # 30s, not 120s: we know nothing ever arrives (the widget spins forever), so the extra
        # 90s only slows the shard. Raise it again if eng ships a fallback that takes longer.
        response = await chat.capture_response(q, timeout_s=30, raise_on_timeout=False)

        # Assert the simulation actually happened BEFORE asserting on the reply. Without this
        # the test silently grades the bot's healthy answer against offline fallback copy.
        assert aborted > 0, (
            f"stream route {_STREAM_ROUTE!r} never matched — the outage was never simulated, so "
            f"this asserts nothing. Check the pattern against the env under test. Reply was: "
            f"{response!r}"
        )
        print(f"\n[{chat.persona}] #13 Server unreachable — aborted {aborted} stream request(s)",
              flush=True)
        assert response and "create a case" in response, f"did not suggest to create a case: {response!r}"
    finally:
        await chat.page.unroute(_STREAM_ROUTE)


# ── #14 Stopping chat (guest + auth) ─────────────────────────────────────────
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
async def test_14_stop_chat(beacon_chat):
    """Clicking the stop button mid-generation must halt the response and confirm it to the user."""
    chat = beacon_chat
    assert (await chat.open_chat()) in ("clicked", "already-open"), "could not open chat"
    await chat.accept_terms()
    await chat.ensure_chat_open_after_tc()

    q = "What is Okta?"
    assert (await chat.send_message(q)) == "filled"

    stop_msg = await chat.stop_chat()
    assert stop_msg, "stop message did not appear"

    try:
        response = await chat.capture_response(q, timeout_s=90)
    except ChatbotTimeoutError:
        response = ""
    assert not response, f"gave response after stopping: {response}"


# ── #15 UI layout (guest + auth) ─────────────────────────────────────────────
@pytest.mark.skip(
    reason="Pixel-diffed header layout check — not worth the baseline-upkeep cost in daily "
    "runs. Last failure (2026-09-04) was a stale baseline (widget header gained a '⋮' menu "
    "icon that the checked-in baseline predates), not a product bug — see git history for "
    "screenshot_comparisons/ if re-enabling."
)
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
async def test_15_ui_layout(beacon_chat):
    """Widget HEADER chrome must match the saved baseline within a 0.2% pixel-diff threshold.

    SCOPE (narrowed 2026-08-26): only the header strip is compared — the widget's top edge
    down to where the message list begins. The conversation area, input row and footer are
    NOT compared, because agent bubbles render outside the message-list box and reach all of
    them, which made the old whole-widget comparison bimodal (~0% or ~6.9% depending on
    whether a proactive message happened to appear). This test therefore catches header
    regressions — shifted or missing icons, broken header CSS — and nothing below that.

    Baselines are DPR-independent (beacon_chat pins device_scale_factor=1) but NOT
    mode-independent: headed and headless Chromium rasterise differently, so regenerate in
    the mode you will compare against. CI is headless.

    Updating the baseline:
      Set UPDATE_BASELINE=1 to overwrite the saved file with the current screenshot.
      Do this only for intentional visual changes (icon update, layout redesign, etc.).

        UPDATE_BASELINE=1 pytest bot_tests/external_cs/ui_tests/test_beacon_ui_cases.py ...

    On failure, the differing screenshot is saved to BASELINE_DIR/error.png for
    side-by-side inspection.
    """
    chat = beacon_chat
    clicked = await chat.open_chat()
    assert clicked in ("clicked", "already-open"), f"could not open chat widget: {clicked}"

    tc_result = await chat.accept_terms()
    assert tc_result in ("accepted", "no-tc"), f"unexpected T&C result: {tc_result}"
    await chat.ensure_chat_open_after_tc()

    # Return the widget to a known-clean state before capturing. Masking the conversation
    # area was not enough on its own: a headless run captured an agent bubble ("Hello! I can
    # help you troubleshoot common issues and find support resources.") overlapping the input
    # box — 72px of high-contrast difference, a 6.98% diff against a headed baseline taken
    # seconds earlier on the same machine. Two runs, two different diffs (1.57%, 6.98%),
    # because the leaked content differed each time. A deterministic starting state removes
    # the cause instead of masking around it.
    #
    # 'no-reset-item' is accepted: it means there was nothing to clear.
    reset = await chat.reset_chat()
    assert reset in ("reset", "no-reset-item"), f"could not reach a clean state to capture: {reset}"
    await chat.page.wait_for_timeout(1_500)

    # Substring match, not `class=hide-scrollbar`: the exact attribute form matched nothing the
    # moment the element carried another class, and a mask that matches nothing fails open.
    # Used here only to locate where the conversation area STARTS, not to mask it.
    _exclude_sel = "#chat-widget-container div[class*=hide-scrollbar]"

    widget_bbox = await chat.page.locator("#chat-widget-container > div > div > div").bounding_box()
    assert widget_bbox, "widget container not found"
    msg_bbox = await chat.page.locator(_exclude_sel).first.bounding_box()
    assert msg_bbox, "message list not found — cannot locate the header region"

    # beacon_chat pins the context to a fixed viewport with device_scale_factor=1, so this is
    # 1 in every environment and the capture is byte-comparable between local and CI. Asserted
    # rather than assumed: if the fixture ever drops the pin, the baseline silently becomes
    # machine-specific again, which is the bug this test spent two CI runs failing on.
    # (scale="css" on page.screenshot is NOT an alternative — measured no-op on Playwright
    # 1.58.0 when the context uses no_viewport.)
    # Headless only. Headed uses no_viewport (so the window is watchable), which means the DPR
    # comes from the real display and cannot be pinned — and headed/headless Chromium rasterise
    # differently anyway, so a headed run would fail by ~6.9% against a headless baseline for
    # no useful reason. Skipping is honest; the alternative is a guaranteed local red herring.
    if os.getenv("PLAYWRIGHT_HEADLESS", "1") == "0":
        pytest.skip(
            "layout baselines are headless-only: headed uses no_viewport (unpinnable DPR) and "
            "rasterises differently. Run headless, or regenerate with "
            "UPDATE_BASELINE=1 PLAYWRIGHT_HEADLESS=1."
        )

    dpr = await chat.page.evaluate("window.devicePixelRatio")
    assert dpr == 1, (
        f"devicePixelRatio is {dpr}, expected 1 — the beacon_chat context is no longer pinning "
        f"device_scale_factor for headless, so this baseline would only be valid on this machine"
    )

    # Compare the header chrome ONLY — from the widget's top edge down to where the message
    # list begins — instead of capturing the whole widget and masking the conversation area.
    #
    # Geometry measured 2026-08-26 (guest, dev, headless), byte-identical across fresh /
    # post-reset / full-conversation states:
    #     widget       y+0    h=670
    #     message list y+42   h=550   <- conversation content
    #     input        y+602  h=34
    #     footer       y+648  h=10
    #
    # Masking the message list cannot work: agent bubbles render OUTSIDE that box. Every
    # observed diff sat at y593-663 — below the mask, across the input row and footer — so a
    # proactive "Hello! I can help you troubleshoot common issues…" message flipped the result
    # between ~0% and 6.86% depending purely on whether it happened to appear. Cropping to the
    # header excludes every region conversation content can reach.
    header_clip = {
        "x": widget_bbox["x"],
        "y": widget_bbox["y"],
        "width": widget_bbox["width"],
        "height": msg_bbox["y"] - widget_bbox["y"],
    }
    assert header_clip["height"] >= 20, (
        f"header region looks wrong ({header_clip['height']}px) — the widget layout may have "
        f"changed; regenerate the baselines after checking it"
    )
    current = await chat.page.screenshot(clip=header_clip)
    print(f"  [layout] DPR={dpr}, widget {int(widget_bbox['width'])}x{int(widget_bbox['height'])}, "
          f"comparing header {int(header_clip['width'])}x{int(header_clip['height'])} CSS px",
          flush=True)

    update = os.getenv("UPDATE_BASELINE", "0") == "1"
    auth_label = "guest" if chat.persona == "guest" else "auth"
    compare_ui_to_baseline(
        current,
        BASELINE_DIR / f"baseline-{auth_label}.png",
        auth_label=auth_label,
        exclusions=[],          # nothing to mask: the crop already excludes the message area
        region_bbox=header_clip,
        dpr=dpr,
        update=update
    )


def compare_ui_to_baseline(
    current_bytes: bytes,
    baseline_path: Path,
    auth_label: str,
    exclusions: list,
    region_bbox,
    dpr,
    update: bool = False,
):
    """Compare the current UI to the baseline.
    If the baseline does not exist, it will be generated, and the test will automatically pass.
    """
    current = Image.open(io.BytesIO(current_bytes)).convert("RGB")

    # Paint excluded sub-regions black on image before diffing.
    draw = ImageDraw.Draw(current)
    rx, ry = int(region_bbox["x"]) * dpr, int(region_bbox["y"]) * dpr
    for ex in exclusions:
        x = int(ex["x"]) * dpr - rx
        y = int(ex["y"]) * dpr - ry
        draw.rectangle([x, y, x + int(ex["width"]) * dpr, y + int(ex["height"]) * dpr], fill=(0, 0, 0))

    if update or not baseline_path.exists():
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        current.save(baseline_path)
        print(f"  [baseline] saved {baseline_path.name}")
        return

    baseline = Image.open(baseline_path).convert("RGB")

    if current.size != baseline.size:
        pytest.fail(f"size changed: {baseline.size} → {current.size}")

    diff = np.array(ImageChops.difference(baseline, current))
    diff_pct = (diff > 5).mean() * 100
    if diff_pct > _LAYOUT_DIFF_THRESHOLD_PCT:
        current.save(BASELINE_DIR / f"error-{auth_label}.png")
        pytest.fail(f"differs by {diff_pct:.2f}% — see {BASELINE_DIR / f'error-{auth_label}.png'}")


# ── #16 HTTP errors + #18 Network recovery + #17 Stalled stream (guest + auth) ──
# Merged 2026-09-25: five sessions (#16 x3 codes, #17, #18) became one. Each simulated failure
# still gets its own send + capture + assertion; between them the chat is RESET, and that reset
# is load-bearing. Every one of these failures produces the SAME fallback copy ("I don't have
# that specific information available right now, alternatively you can create a case here: …"),
# and capture_response ignores text that was already on screen when the question was sent. So
# without a reset, the second failure's fallback would look like "no new reply" and fail.
#
# Order: the three HTTP codes, then #18, then #17 LAST. #17 deliberately leaves a message in
# flight on the stalled stream, and nothing may run after it that could pick up its late reply.
_HTTP_ERRORS = [
    (500, "internal_server_error"),   # unhandled backend exception
    (429, "too_many_requests"),       # rate limit reached
    (503, "service_unavailable"),     # service temporarily unavailable (e.g. maintenance window)
]


async def _reset_between_cases(chat, after_case: str) -> None:
    """Clear the transcript so the next case's fallback reads as a NEW reply (see above)."""
    result = await chat.reset_chat()
    assert result == "reset", (
        f"could not reset the chat after {after_case} ({result!r}) — the remaining failure "
        f"cases would produce the same fallback copy and be graded against a stale transcript"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest", "authenticated"], indirect=True)
async def test_16_stream_failures(beacon_chat):
    """Each simulated stream failure yields a visible fallback, and the widget stays usable.

    Uses Playwright's page.route to intercept _STREAM_ROUTE:
      #16 — returns HTTP 500 / 429 / 503 with an empty body. The widget must surface some
            fallback or error message rather than silently freezing or leaving the chat blank.
      #18 — aborts the connection, then restores it. The widget must recover and answer.
      #17 — returns 200 text/event-stream with no events (a hung upstream, or a proxy that
            accepts the request but never forwards it). The widget must stay interactive.
    """
    chat = beacon_chat
    assert (await chat.open_chat()) in ("clicked", "already-open"), "could not open chat"
    await chat.accept_terms()
    await chat.ensure_chat_open_after_tc()
    q = "What is Okta?"

    # #16 HTTP error codes. A missing fallback is COLLECTED rather than asserted on the spot:
    # these were three independent parametrized tests, so one bad code must not stop the other
    # two from being checked. Asserted together once all three have run.
    no_fallback = []
    for status_code, label in _HTTP_ERRORS:
        await chat.page.route(
            _STREAM_ROUTE,
            lambda route: route.fulfill(status=status_code, body=""),
        )
        try:
            assert (await chat.send_message(q)) == "filled", f"#16/{label} message not sent"
            response = await chat.capture_response(q, timeout_s=60, raise_on_timeout=False)
        finally:
            await chat.page.unroute(_STREAM_ROUTE)
        print(f"\n[{chat.persona}] #16/{label} HTTP {status_code} — response: {response[:200]!r}", flush=True)
        if not response:
            no_fallback.append(f"HTTP {status_code} ({label})")
        await _reset_between_cases(chat, f"#16/{label}")
    assert not no_fallback, f"no fallback response given after: {', '.join(no_fallback)}"

    # #18 Network recovery, two phases.
    # Phase 1: abort → expect an error/fallback message (same condition as test_13). Known
    # gap, not re-diagnosed here: the widget has no offline fallback for an ABORTED
    # connection (test_13_server_unreachable, same file) — it spins "Thinking harder…"
    # indefinitely instead. capture_response() raises ChatbotTimeoutError in that case rather
    # than returning an empty string, so catch it here and treat it as the known gap rather
    # than a hard failure — Phase 2 (the actual point of #18) must still run.
    #
    # Keep this at 90s even though nothing is asserted on it. Measured 2026-09-25 (guest, UAT):
    # at 30s the aborted turn was still "Processing your request…" with the send button still
    # the stop control, so Phase 2's question was typed but never submitted. The widget blocks
    # new messages until it gives up on the aborted turn, which it has done within 90s.
    await chat.page.route(_STREAM_ROUTE, lambda route: route.abort())
    assert (await chat.send_message(q)) == "filled", "#18 Phase 1 message not sent"
    try:
        error_response = await chat.capture_response(q, timeout_s=90)
        print(f"\n[{chat.persona}] #18 Phase 1 — fallback: {error_response[:200]!r}", flush=True)
    except ChatbotTimeoutError as exc:
        print(f"\n[{chat.persona}] #18 Phase 1 — KNOWN GAP (see test_13): no fallback shown "
              f"after network abort ({exc}); continuing to Phase 2", flush=True)

    # Phase 2: restore network → send a new message → expect a real response. This is the
    # real, currently-meaningful assertion: recovery after the network is restored,
    # independent of whether Phase 1's fallback ever appears.
    await chat.page.unroute(_STREAM_ROUTE)
    await chat.page.wait_for_timeout(2_000)
    q2 = "How do I reset my password?"
    send_result = await chat.send_message(q2)
    assert send_result == "filled", \
        f"input not re-enabled after network recovery (send_result={send_result!r})"
    response2 = await chat.capture_response(q2, timeout_s=90)
    assert response2 and len(response2) > 10, \
        f"no response after network recovery: {response2!r}"
    print(f"\n[{chat.persona}] #18 Phase 2 — recovery: {response2[:200]!r}", flush=True)
    await _reset_between_cases(chat, "#18")

    # #17 Stalled stream: the SSE stream opens but delivers no events. The widget's SSE client
    # sees the connection close immediately with no events received.
    try:
        await chat.page.route(
            _STREAM_ROUTE,
            lambda route: route.fulfill(
                status=200,
                headers={"Content-Type": "text/event-stream"},
                body="",
            ),
        )
        assert (await chat.send_message(q)) == "filled", "#17 message not sent"
        response = await chat.capture_response(q, timeout_s=30, raise_on_timeout=False)
        print(f"\n[{chat.persona}] #17 Stream stall — response: {response[:200]!r}", flush=True)
        # Page must still be alive and functional after the stalled stream.
        assert (await chat.send_message(q2)) == "filled", \
            "page became non-functional after stalled stream"
    finally:
        await chat.page.unroute(_STREAM_ROUTE)


# ── #19 Widget load failure (no skip) ────────────────────────────────────────
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_19_widget_loads(community_domain):
    """Widget must be present and loadable — fails loudly (no skip) on load failure.

    All beacon_chat-based tests call pytest.skip when wait_for_widget returns
    'timeout', so a broken deployment (widget JS 404s, container not mounted, CDN
    unreachable, etc.) appears as a collection of skipped tests rather than failures,
    making it invisible in CI pass/fail summaries.

    This test bypasses the fixture entirely and opens its own browser context so
    the fixture's skip guard cannot mask the condition. A 'timeout' status here is
    a hard failure with a deployment-level diagnostic message.

    Marked @pytest.mark.smoke so it runs in every gate that includes smoke tests.
    """
    from playwright.async_api import async_playwright

    support_url = f"https://support.{community_domain}/"
    status = "not-checked"

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--start-maximized"])
        ctx = await browser.new_context(viewport={"width": 1920, "height": 1080})
        await ctx.add_init_script(HIDE_COOKIE_BANNER_JS)  # same as beacon_chat — see chatbot_page.py
        page = await ctx.new_page()
        chatbot = ChatbotPage(page, SCREENSHOT_DIR)
        try:
            await page.goto(support_url, wait_until="domcontentloaded", timeout=60_000)
            status = await chatbot.wait_for_widget()
        finally:
            await browser.close()

    assert status == "ready", (
        f"Widget failed to load at {support_url} (status={status!r}). "
        "This is an environment/deployment failure — not a test skip."
    )


# Max share of differing pixels test_15_ui_layout tolerates. Note this is now applied to the
# ~480x42 HEADER crop, not the whole 480x670 widget, so it is far stricter in absolute terms:
# 0.2% of ~20k px is ~40 pixels, where against the old whole-widget capture it allowed ~640.
# Measured noise floor in matched mode (headless vs headless baseline) is 0.00%, so 0.2% is
# still comfortable — raise it only with evidence, not to silence a failure.
_LAYOUT_DIFF_THRESHOLD_PCT = 0.2


# ── #8 AI Restriction clause — SKIPPED (blocked) ────────────────────────────
# @pytest.mark.skip(
#     reason="#8 AI Restriction clause: needs an 'Authenticated w/ AI restriction' test "
#     "account; none is provisioned in External_CS_{DEV,UAT}_Credentials (only sa/ca/aa). "
#     "The in-widget login flow now EXISTS in UAT (2026-07-01, covered by test_06), so once a "
#     "restricted account is provisioned this can log in via the widget and assert the 'cannot "
#     "interact with agent' message + disabled input. Still blocked only on the test account."
# )
# @pytest.mark.asyncio
# @pytest.mark.parametrize("beacon_chat", ["authenticated"], indirect=True)
# async def test_08_ai_restriction(beacon_chat):
#     # Intended flow once an AI-restricted account exists: log in as that user → open chat →
#     # assert the restriction message is shown and the input is disabled.
#     ...


# ── #6 Login from chat window (guest → in-widget Login → SSO → chat) ─────────
# Was SKIPPED (blocked) when dev had no in-widget auth control. Full UAT flow (2026-07-01):
#   widget Login link (href → /help/s/login)
#     → Salesforce community login → 'Continue with Okta Workforce Identity'
#     → Okta org page: enter the org subdomain (OKTA_ORG_SUBDOMAIN, e.g. 'project-beacon')
#     → org page: bare org name ('project-beacon') + '.trexcloud.com' suffix from the dropdown
#     → {org}.trexcloud.com Okta sign-in (username/password) → TOTP → Auth0 MFA
#     → back on support.{domain} authenticated → chat works.
# Per the sheet's #6, this also asserts the unauthenticated chat history is RETAINED after
# logging in: the guest question asked before login must still be present in the widget once
# authenticated (the session survives the SSO navigation — T&C is not re-prompted either).
@pytest.mark.slow
@pytest.mark.asyncio
@pytest.mark.parametrize("beacon_chat", ["guest"], indirect=True)
async def test_06_login_from_chat_window(beacon_chat):
    """Guest logs in via the widget's Login link, keeps pre-login history, and can chat."""
    chat = beacon_chat
    page = chat.page
    community_domain = os.getenv("COMMUNITY_DOMAIN", "clouditude.com")
    org_subdomain = os.getenv("OKTA_ORG_SUBDOMAIN", "")

    # 1. Guest surfaces the login prompt (account-specific question) → the Login link. Keep
    #    the question text — step 7 asserts it is still in the widget after authenticating.
    guest_question = "Are there any open cases for me?"
    reply = await _open_and_ask(chat, guest_question)
    assert reply and len(reply) > 10, f"no reply to elicit the login prompt: {reply!r}"
    if (await chat.login_link().count()) == 0:
        pytest.skip("no in-widget Login link surfaced — cannot exercise login-from-widget flow")

    # 2. Click the in-widget Login link.
    assert (await chat.click_login()) == "navigated", "Login link did not navigate"

    # 3. Choose the Okta SSO entry ('Continue with Okta Workforce Identity'). Depending on
    #    session/timing the widget lands on the Salesforce community login OR the Auth0
    #    universal-login page — BOTH expose this control, and it routes to the Okta org picker.
    #    Poll briefly (the page may still be settling), then click it. Best-effort: some
    #    sessions may already be past it, in which case the org-subdomain step handles it.
    okta_entry = None
    for _ in range(15):  # ~15s
        for candidate in (
            page.get_by_role("button", name=re.compile("Continue with Okta", re.I)),
            page.get_by_role("link", name=re.compile("Continue with Okta", re.I)),
            page.get_by_text(re.compile("Continue with Okta", re.I)),
        ):
            if await candidate.count() > 0:
                okta_entry = candidate.first
                break
        if okta_entry is not None:
            break
        await page.wait_for_timeout(1_000)
    if okta_entry is not None:
        await okta_entry.click()
        print("  [login] clicked 'Continue with Okta Workforce Identity'", flush=True)

    # 4. Okta org page ("Enter your Okta organization URL"). It has TWO controls: a text box
    #    for the bare org name ('project-beacon') and a SUFFIX DROPDOWN that defaults to
    #    '.okta.com'. The org is trexcloud-hosted, so we must fill 'project-beacon' AND switch
    #    the suffix to '.trexcloud.com' (= '.' + COMMUNITY_DOMAIN). Leaving the suffix at
    #    '.okta.com' (or typing the full URL into the box) targets the wrong org and stalls.
    #    Some sessions may skip straight to the sign-in form, so this step is best-effort.
    assert org_subdomain, "OKTA_ORG_SUBDOMAIN not set in the secret — cannot complete org step"
    suffix = f".{community_domain}"  # e.g. '.trexcloud.com'
    subdomain_input = page.locator("input[name='subdomain'], input#subdomain").first
    try:
        await subdomain_input.wait_for(state="visible", timeout=15_000)
        await subdomain_input.fill(org_subdomain)  # bare 'project-beacon'

        # Select the '.trexcloud.com' suffix. Prefer a native <select>; fall back to a
        # custom dropdown (click the control showing '.okta.com', then the option).
        selected = False
        selects = page.locator("select")
        if await selects.count() > 0:
            for by in ("label", "value"):
                try:
                    await selects.first.select_option(**{by: suffix})
                    selected = True
                    break
                except Exception:
                    continue
        if not selected:
            trigger = page.get_by_text(".okta.com", exact=True).first
            if await trigger.count() > 0:
                await trigger.click()
                await page.wait_for_timeout(500)
            option = page.get_by_text(suffix, exact=True).last
            if await option.count() > 0:
                await option.click()
                selected = True
        print(f"  [login] org='{org_subdomain}' suffix='{suffix}' selected={selected}", flush=True)

        cont_btn = page.get_by_role("button", name=re.compile(r"^\s*Continue", re.I)).first
        if await cont_btn.count() > 0:
            await cont_btn.click()
        else:
            await page.keyboard.press("Enter")
        await page.wait_for_timeout(2_000)
    except PWTimeout:
        print("  [login] no org-URL step — proceeding to the sign-in form", flush=True)

    # 5. Complete Okta sign-in (username → password → TOTP → Auth0 MFA → SAML → landing).
    from bot_tests.external_cs.ui_tests.conftest import UserProfile
    from tdi_ai_testing.ui.okta_login import LoginCredentials

    profile_name = os.getenv("BEACON_LOGIN_PROFILE", "sa")
    profile = UserProfile.from_env(profile_name)
    print(f"  [login] using profile '{profile.name}' ({profile.email})", flush=True)
    creds = LoginCredentials(
        email=profile.email, password=profile.password,
        totp_seed=profile.totp_seed, auth0_totp_seed=profile.auth0_totp_seed,
    )
    await _complete_okta_sso_on_current_page(page, community_domain, creds)

    # 6. Authenticated back on the support site.
    assert f"support.{community_domain}" in page.url, f"not authenticated — url={page.url}"

    # 7. Widget state after the SSO round-trip. Measured 2026-09-07 (screenshot +
    # launcher/input probe taken at this exact point, before any further action):
    # launcher_present=False, input_present=True — the widget comes back already OPEN
    # with the pre-login history intact, not collapsed behind the launcher. So
    # wait_for_widget() (which only polls for the COLLAPSED launcher button) is the wrong
    # check here — it timed out despite the widget being genuinely usable underneath.
    # Signed-in users can still get the header 'Enable access' consent first (an anchor
    # to {endpoint}/v1/auth/start that navigates the whole tab through an IDGW OAuth
    # handshake — see _grant_account_access's docstring); settle that unconditionally,
    # then only fall back to the launcher-based open/accept-terms sequence if the input
    # genuinely isn't there afterward (e.g. a future deployment reintroduces the
    # collapsed-on-return behavior).
    await chat._grant_account_access(allow_navigation=True)
    if await page.locator(chat._INPUT_SEL).first.count() == 0:
        assert (await chat.wait_for_widget()) == "ready", "widget not ready after login"
        await chat.open_chat()
        await chat.accept_terms()
        await chat.ensure_chat_open_after_tc()

    # #6 expected result: unauthenticated chat history is retained after authenticating.
    # Assert the guest question asked before login is still present in the widget. Poll
    # briefly — the widget may take a moment to rehydrate the prior conversation on reopen.
    history = ""
    for _ in range(10):  # ~10s
        history = await chat.widget_text()
        if guest_question in history:
            break
        await page.wait_for_timeout(1_000)
    assert guest_question in history, (
        f"#6 history NOT retained after authenticating — the pre-login guest question "
        f"{guest_question!r} is missing from the widget. Widget text: {history[:400]!r}"
    )
    print("  [#6] pre-login chat history retained after authenticating ✓", flush=True)

    # A new authenticated query must reflect the now-logged-in identity. The bot echoes
    # the caller's username (TA...-prefixed) once authenticated — confirms this is a real
    # authenticated session, not just a page that happens to look logged in.
    query = "What is Okta?"
    assert (await chat.send_message(query)) == "filled", "chat input unavailable after login"
    post_login_reply = await chat.capture_response(query)
    assert post_login_reply and len(post_login_reply) > 10, f"no reply after login: {post_login_reply!r}"
    assert re.search(r"\bTDI\w*\b", post_login_reply), (
        f"#6 post-login reply does not contain a TDI-prefixed username — "
        f"authenticated identity not confirmed. Reply: {post_login_reply!r}"
    )
    print(f"\n[guest→auth] #6 Login from chat window — authenticated at {page.url}\n  reply: {post_login_reply[:200]}", flush=True)


# ── #7 Logging out — SKIPPED (blocked) ──────────────────────────────────────
# @pytest.mark.skip(
#     reason="#7 needs an in-widget logout control to verify the agent returns to unauthenticated "
#     "and chat history resets. Re-checked in UAT (2026-07-01): a Login link now exists in the "
#     "widget (see test_06), but there is STILL no logout/sign-out control — widget buttons are "
#     "'Open menu', 'About this agent', 'Close chat', launcher; the menu has only 'Download chat "
#     "transcript' + 'Reset chat'. Logout remains site-level (Okta SSO) only. Confirm the intended "
#     "logout UX + history-reset behaviour with Karishma/eng, then implement."
# )
# @pytest.mark.asyncio
# @pytest.mark.parametrize("beacon_chat", ["authenticated"], indirect=True)
# async def test_07_logout(beacon_chat):
#     # Intended flow once the logout control exists: authenticate within the agent → send a query →
#     # log out → assert the agent is unauthenticated again and the chat history is cleared.
#     ...
