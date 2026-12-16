"""End-to-end test: Login → Open chatbot widget → Accept T&C → Send message.

This is the single login → chat journey used as the UI stage of the ArgoCD promotion gate
(bot_tests/external_cs/run_argo_pipeline_tests.py), which runs it with --profile=sa and
publishes reports/external_cs_login_chat_report.html. The broader chat-widget suite lives
in test_beacon_ui_cases.py — put NEW UI cases there, not here.

Browser launch, Okta SSO + Auth0 MFA login and the widget-ready wait all come from the
shared `beacon_chat` fixture in ui_tests/conftest.py, which additionally caches
storage_state per profile so repeat runs in one session do not burn a TOTP each time.
Previously this file re-implemented all of that inline; the only reason the per-step calls
below stay explicit is that the gate's HTML report records one row per step.

Profile-driven — the --profile flag selects which account `beacon_chat` logs in as.
All credentials resolved dynamically from AWS Secrets Manager.

Run with:
    pytest bot_tests/external_cs/ui_tests/test_external_cs_login_chat.py --profile=sa -v -s
    pytest bot_tests/external_cs/ui_tests/test_external_cs_login_chat.py --profile=all -v -s

    # Visible browser:
    PLAYWRIGHT_HEADLESS=0 pytest bot_tests/external_cs/ui_tests/test_external_cs_login_chat.py --profile=sa -v -s

Screenshots: written by beacon_chat under reports/screenshots/beacon_cases/<test id>/
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bot_tests.external_cs.ui_tests.conftest import UserProfile
from tdi_ai_testing.utils.ui_test_report import (
    ChatbotE2EReport, ChatbotTestResult, ChatbotTestStep,
)

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_report = ChatbotE2EReport(output_dir=str(_REPO_ROOT / "reports"))


def pytest_generate_tests(metafunc):
    """Drive the beacon_chat persona from --profile.

    The gate passes --profile=sa, and --profile=all still sweeps every provisioned
    profile. Without this the flag would be silently ignored, since beacon_chat takes its
    persona from indirect parametrization rather than from the CLI.
    """
    if "beacon_chat" not in metafunc.fixturenames:
        return
    opt = metafunc.config.getoption("--profile") or "sa"
    if opt == "all":
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

        SecretManagerHelper.load_secrets_to_env()
        personas = [p.name for p in UserProfile.discover_all()] or ["sa"]
    else:
        personas = [opt]
    metafunc.parametrize("beacon_chat", personas, indirect=True)


@pytest.mark.smoke
@pytest.mark.critical
@pytest.mark.asyncio
async def test_chatbot_open_and_send_message(beacon_chat, request):
    """Full e2e: login as profile → open chat widget → send message → verify response."""
    chat = beacon_chat
    profile = UserProfile.from_env(chat.persona)

    # beacon_chat stashes the per-test screenshot directory on the node. The report embeds
    # these paths as base64 (missing ones render nothing), so read it rather than assuming
    # a location — the fixture also clears the directory per test.
    shot_dir = Path(
        getattr(
            request.node,
            "_beacon_shot_dir",
            _REPO_ROOT / "reports" / "screenshots" / "beacon_cases",
        )
    )

    def _shot(name: str) -> str:
        return str(shot_dir / f"{name}.png")

    logger.info("Profile: %s (%s)", profile.name, profile.email)
    logger.info("Screenshot directory: %s", shot_dir)

    _test_start = datetime.now(timezone.utc)
    _error_msg = ""
    test_message = "Are there any open cases for me?"
    clicked = ""
    tc_result = ""
    send_result = ""
    response_text = ""

    try:
        # Login and widget-ready wait already done by the fixture (it skips, rather than
        # fails, if the widget never loads — an access/env gap reads clearly that way).

        # Step 1: Open chat. 'already-open' is valid: the account-access consent navigates
        # the tab and the recovery path re-opens the widget before we get here.
        clicked = await chat.open_chat()
        if clicked not in ("clicked", "already-open"):
            pytest.fail(f"Could not click chat button — {clicked}")

        # Step 2: Accept T&C
        tc_result = await chat.accept_terms()
        await chat.ensure_chat_open_after_tc()

        # Step 3: Send message
        send_result = await chat.send_message(test_message)
        if send_result != "filled":
            pytest.fail(f"Could not find chat input — {send_result}")

        # Step 4: Capture response
        response_text = await chat.capture_response(test_message)

        print(f"\n{'='*70}", flush=True)
        print(f"  PROFILE:  {profile.name} ({profile.email})", flush=True)
        print(f"  QUESTION: {test_message}", flush=True)
        print(f"  RESPONSE: {response_text}", flush=True)
        print(f"{'='*70}\n", flush=True)
        logger.info("Profile=%s Response=%s", profile.name, response_text[:100])

    except Exception as exc:
        _error_msg = str(exc)
        print(f"  [chatbot] ERROR: {_error_msg}", flush=True)
        try:
            await chat.page.screenshot(path=_shot("99_error"))
        except Exception:
            pass

    finally:
        test_passed = bool(response_text and len(response_text) > 10 and not _error_msg)
        total_dur = (datetime.now(timezone.utc) - _test_start).total_seconds()

        result = ChatbotTestResult(
            profile=profile.name,
            email=profile.email,
            environment=os.getenv("TEST_ENV", "dev"),
            question=test_message,
            bot_response=response_text,
            passed=test_passed,
            total_duration_s=total_dur,
            error=_error_msg or ("" if test_passed else f"Empty or short response: '{response_text}'"),
            steps=[
                ChatbotTestStep(name="Login (Okta SSO + Auth0 MFA)", status="pass" if not _error_msg or clicked else "fail", screenshot_path=_shot("01_before_click")),
                ChatbotTestStep(name="Open chat widget", status="pass" if clicked in ("clicked", "already-open") else "fail", detail=clicked, screenshot_path=_shot("02_chat_opened")),
                ChatbotTestStep(name="Accept Terms of Service", status="pass" if tc_result == "accepted" else "skip", detail=tc_result, screenshot_path=_shot("03_tc_done")),
                ChatbotTestStep(name="Send message", status="pass" if send_result == "filled" else "fail", detail=send_result, screenshot_path=_shot("05_message_sent")),
                ChatbotTestStep(name="Bot response received", status="pass" if test_passed else "fail", detail=response_text[:100] if response_text else _error_msg[:100], screenshot_path=_shot("06_bot_response" if test_passed else "99_error")),
            ],
        )
        _report.add_result(result)
        report_path = _report.write()
        print(f"  [report] HTML report: {report_path}", flush=True)

    if _error_msg:
        pytest.fail(f"Test failed for profile '{profile.name}': {_error_msg}")
    assert response_text, f"Bot response empty — see {shot_dir}/"
    assert len(response_text) > 10, f"Bot response too short: '{response_text}'"
    # `len > 10` alone let a preamble-only reply ("Hi <name>! Thanks for reaching out.",
    # 46 chars) pass as an answer across four runs before capture_response was fixed. The
    # bot's turn is preamble + answer joined by newlines, so a reply with no newline AND
    # under ~120 chars is a preamble with nothing after it. This is the last gate before
    # promotion, so it must be able to catch a capture regression rather than trust one.
    assert "\n" in response_text or len(response_text) > 120, (
        f"reply looks preamble-only — no answer captured after it "
        f"({len(response_text)} chars): {response_text!r}"
    )
    print(f"  [chatbot] Test passed for profile '{profile.name}'", flush=True)
