"""Community portal chat smoke tests.

Authenticates via the Salesforce Experience Cloud community login (Okta SSO →
Auth0 MFA → support.{COMMUNITY_DOMAIN}) once per module via the `community_auth`
fixture, then runs smoke tests against /v1/chat/wait as an authenticated
community user.

Run with:
    pytest bot_tests/external_cs/smoke/test_chat_community.py -s

Config is loaded automatically at runtime from AWS Secrets Manager via
SECRET_NAME_LOCATOR (set in config/.env). The secret must contain:
    SUPPORT_LOGIN_URL                  Entry URL for the community SSO flow
    SA_TEST_USER_EMAIL                 Okta test-user e-mail
    SA_TEST_USER_PASSWORD              Okta test-user password
    SA_TEST_USER_TOTP_SEED             Base32 TOTP seed for Okta MFA
    SA_TEST_USER_TOTP_SECRET_EXP_MFA   Base32 TOTP seed for Auth0 second-factor MFA
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import sys
import time

import aiohttp
import pytest
import pytest_asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
from tdi_ai_testing.smoke.smoke_report import SmokeReportWriter
from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_URL = os.getenv("SMOKE_TEST_BASE_URL", "https://ai-agents.dev.agents.okta.com/api")
TIMEOUT = aiohttp.ClientTimeout(total=300)

Q_FIRST     = "What is Okta Verify and how do I set it up?"
Q_FOLLOW_UP = "What push notification methods does Okta Verify support?"
Q_THIRD     = "How do I troubleshoot if I'm not receiving push notifications?"

# ─── Pre-test login fixture ───────────────────────────────────────────────────


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def community_auth() -> dict:
    """Run the community portal login once and share the session across all tests."""
    SecretManagerHelper.load_secrets_to_env()
    auth = await IdgwAuthHelper().run_community_login()

    cookies = auth["cookies"]
    sid = cookies.get("sid", "<not found>")

    print("\n" + "=" * 70, flush=True)
    print("  COMMUNITY AUTH — pre-test session summary", flush=True)
    print("=" * 70, flush=True)
    print(f"  final_url  : {auth.get('final_url', 'unknown')}", flush=True)
    print(f"  ref_id     : {auth.get('ref_id', 'None (extracted from sid by gateway)')}", flush=True)
    print(f"  sid        : {sid}", flush=True)
    print(f"  total cookies ({len(cookies)}):", flush=True)
    for name, value in cookies.items():
        display = value if len(value) <= 80 else value[:77] + "..."
        print(f"    {name:<35} = {display}", flush=True)
    print("=" * 70 + "\n", flush=True)

    _smoke_logger.info(
        "Community login complete — final_url=%s  sid=%s  total_cookies=%d",
        auth.get("final_url"),
        sid,
        len(cookies),
    )
    return auth


# ─── Report writer ────────────────────────────────────────────────────────────

_report_writer = SmokeReportWriter(
    bot_name="external_cs_community",
    env=os.getenv("TEST_ENV", "dev"),
    endpoint=BASE_URL,
)


def _write_report_on_exit() -> None:
    if _report_writer.has_rows():
        path = _report_writer.write()
        _smoke_logger.info("Smoke report written: %s", path)


atexit.register(_write_report_on_exit)

# ─── Log capture ──────────────────────────────────────────────────────────────


class _LogCapture(logging.Handler):
    def __init__(self):
        super().__init__()
        self._lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self._lines.append(self.format(record))

    def get_logs(self) -> str:
        return "\n".join(self._lines)

    def clear(self) -> None:
        self._lines.clear()


_smoke_logger = logging.getLogger("smoke_test.community")
_log_capture = _LogCapture()
_log_capture.setFormatter(logging.Formatter("%(levelname)s  %(message)s"))
_smoke_logger.addHandler(_log_capture)

# ─── HTTP helper ──────────────────────────────────────────────────────────────


def _make_session(auth: dict) -> aiohttp.ClientSession:
    """Return an aiohttp session pre-loaded with the community session cookies.

    unsafe=True is required — the Salesforce sid cookie is set on
    support.{COMMUNITY_DOMAIN} and must be forwarded to the AI agents gateway.
    """
    jar = aiohttp.CookieJar(unsafe=True)
    session = aiohttp.ClientSession(cookie_jar=jar, timeout=TIMEOUT)
    for name, value in auth["cookies"].items():
        session.cookie_jar.update_cookies({name: value})
    return session


async def _post_wait(
    session: aiohttp.ClientSession,
    message: str,
    session_id: str | None = None,
) -> tuple[int, dict]:
    """POST /v1/chat/wait with community session cookies — returns (http_status, body)."""
    payload: dict = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id

    url = f"{BASE_URL}/v1/chat/wait"

    # Log the full outbound request before sending
    cookie_snapshot = {c.key: c.value for c in session.cookie_jar}
    print("\n  ── CHAT REQUEST ─────────────────────────────────────", flush=True)
    print(f"  POST {url}", flush=True)
    print(f"  payload : {json.dumps(payload, indent=4)}", flush=True)
    print(f"  cookies ({len(cookie_snapshot)}) forwarded:", flush=True)
    for name, value in cookie_snapshot.items():
        display = value if len(value) <= 80 else value[:77] + "..."
        print(f"    {name:<35} = {display}", flush=True)
    print("  ─────────────────────────────────────────────────────\n", flush=True)

    async with session.post(url, json=payload) as resp:
        status = resp.status
        body = await resp.json()

    # Log the full response
    print(f"  ── CHAT RESPONSE ────────────────────────────────────", flush=True)
    print(f"  status     : {status}", flush=True)
    print(f"  session_id : {body.get('session_id')}", flush=True)
    messages = body.get("messages", [])
    print(f"  messages   : {len(messages)}", flush=True)
    for i, m in enumerate(messages):
        print(f"    [{i}] {str(m)[:200]}", flush=True)
    print("  ─────────────────────────────────────────────────────\n", flush=True)

    if status >= 400:
        raise aiohttp.ClientResponseError(
            resp.request_info, resp.history, status=status, message=str(body)
        )
    return status, body


# ─── Tests ────────────────────────────────────────────────────────────────────


async def test_community_single_turn(community_auth: dict) -> None:
    """Login via community portal and send one chat message as an authenticated user."""
    _log_capture.clear()

    http_status = None
    body: dict = {}
    error = ""
    t0 = time.monotonic()
    try:
        async with _make_session(community_auth) as http:
            http_status, body = await _post_wait(http, Q_FIRST)

        messages = body.get("messages", [])
        assert messages, "Response contained no messages"
        assert body.get("session_id"), "Response missing session_id"
        _smoke_logger.info("PASS session_id=%s", body["session_id"])
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        _report_writer.add_row(
            test_name="test_community_single_turn",
            endpoint="/v1/chat/wait",
            question=Q_FIRST,
            http_status=http_status,
            session_id=body.get("session_id", ""),
            response_messages=body.get("messages", []),
            response_time_ms=elapsed,
            passed=bool(http_status == 200 and body.get("messages")),
            error=error,
            logs=_log_capture.get_logs(),
        )


async def test_community_multi_turn_reuses_session(community_auth: dict) -> None:
    """Two community-authenticated turns must share the same session_id."""
    _log_capture.clear()

    http_status = None
    second: dict = {}
    session_id = ""
    error = ""
    t0 = time.monotonic()
    try:
        async with _make_session(community_auth) as http:
            _smoke_logger.info("TURN 1: %s", Q_FIRST)
            http_status, first = await _post_wait(http, Q_FIRST)
            session_id = first["session_id"]

            _smoke_logger.info("TURN 2: %s  [session=%s]", Q_FOLLOW_UP, session_id)
            http_status, second = await _post_wait(http, Q_FOLLOW_UP, session_id=session_id)

        assert second.get("session_id") == session_id, (
            f"session_id changed between turns: {session_id!r} → {second.get('session_id')!r}"
        )
        assert second.get("messages"), "Turn 2 returned no messages"
        _smoke_logger.info("PASS session continuity confirmed: %s", session_id)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        _report_writer.add_row(
            test_name="test_community_multi_turn_reuses_session",
            endpoint="/v1/chat/wait",
            question=f"Turn 1: {Q_FIRST} | Turn 2: {Q_FOLLOW_UP}",
            http_status=http_status,
            session_id=session_id,
            response_messages=second.get("messages", []),
            response_time_ms=elapsed,
            passed=bool(
                http_status == 200
                and second.get("session_id") == session_id
                and second.get("messages")
            ),
            error=error,
            logs=_log_capture.get_logs(),
        )


async def test_community_three_turn_conversation(community_auth: dict) -> None:
    """Three consecutive community-authenticated turns must all share the same session_id."""
    _log_capture.clear()

    http_status = None
    third: dict = {}
    session_id = ""
    error = ""
    t0 = time.monotonic()
    try:
        async with _make_session(community_auth) as http:
            _smoke_logger.info("TURN 1: %s", Q_FIRST)
            http_status, first = await _post_wait(http, Q_FIRST)
            session_id = first["session_id"]

            _smoke_logger.info("TURN 2: %s  [session=%s]", Q_FOLLOW_UP, session_id)
            http_status, second = await _post_wait(http, Q_FOLLOW_UP, session_id=session_id)
            assert second["session_id"] == session_id

            _smoke_logger.info("TURN 3: %s  [session=%s]", Q_THIRD, session_id)
            http_status, third = await _post_wait(http, Q_THIRD, session_id=session_id)
            assert third["session_id"] == session_id

        assert third.get("messages"), "Turn 3 returned no messages"
        _smoke_logger.info("PASS all 3 turns preserved session_id=%s", session_id)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        _report_writer.add_row(
            test_name="test_community_three_turn_conversation",
            endpoint="/v1/chat/wait",
            question=f"T1: {Q_FIRST} | T2: {Q_FOLLOW_UP} | T3: {Q_THIRD}",
            http_status=http_status,
            session_id=session_id,
            response_messages=third.get("messages", []),
            response_time_ms=elapsed,
            passed=bool(
                http_status == 200
                and third.get("session_id") == session_id
                and third.get("messages")
            ),
            error=error,
            logs=_log_capture.get_logs(),
        )
