"""Smoke test — POST /v1/chat/wait and verify a response is returned.
Run with: pytest bot_tests/external_cs/smoke/smoke_test_chat_unauthenticated.py -s
"""

import atexit
import json
import logging
import os
import sys
import time

import aiohttp

# Ensure repo root is on sys.path so tdi_ai_testing is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))
from tdi_ai_testing.smoke.smoke_report import SmokeReportWriter

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_URL = os.getenv("SMOKE_TEST_BASE_URL", "https://ai-agents.dev.agents.okta.com/api")

# LLM-backed responses are slow; generous timeout to avoid flaky tests.
TIMEOUT = aiohttp.ClientTimeout(total=300)

# Sample questions that should produce non-empty responses from the Okta support agent.
Q_FIRST = "What is Okta?"
Q_FOLLOW_UP = "How does single sign-on work?"
Q_THIRD = "What are the steps to reset a user password in Okta?"

# ─── Report writer ───────────────────────────────────────────────────────────
_report_writer = SmokeReportWriter(
    bot_name="external_cs",
    env=os.getenv("TEST_ENV", "dev"),
    endpoint=BASE_URL,
)

def _write_report_on_exit():
    if _report_writer.has_rows():
        path = _report_writer.write()
        _smoke_logger.info("Smoke report written: %s", path)

atexit.register(_write_report_on_exit)


class _LogCapture(logging.Handler):
    """Captures log records into a string buffer for inclusion in reports."""

    def __init__(self):
        super().__init__()
        self._lines: list[str] = []

    def emit(self, record):
        self._lines.append(self.format(record))

    def get_logs(self) -> str:
        return "\n".join(self._lines)

    def clear(self):
        self._lines.clear()


_smoke_logger = logging.getLogger("smoke_test")
_log_capture = _LogCapture()
_log_capture.setFormatter(logging.Formatter("%(levelname)s  %(message)s"))
_smoke_logger.addHandler(_log_capture)


# ─── Helpers ──────────────────────────────────────────────────────────────────

async def post_wait(
    session: aiohttp.ClientSession,
    message: str,
    session_id: str | None = None,
    metadata: dict | None = None,
) -> tuple[int, dict]:
    """POST /v1/chat/wait — returns (http_status, body)."""
    payload: dict = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    if metadata is not None:
        payload["metadata"] = metadata

    url = f"{BASE_URL}/v1/chat/wait"
    _smoke_logger.info("REQUEST  POST %s", url)
    _smoke_logger.info("         payload: %s", json.dumps(payload))

    async with session.post(url, json=payload, timeout=TIMEOUT) as resp:
        status = resp.status
        _smoke_logger.info("RESPONSE status=%s", status)
        _smoke_logger.info("RESPONSE body=%s", resp.text)
        resp.raise_for_status()
        body = await resp.json()
        _smoke_logger.info("         session_id: %s", body.get("session_id"))
        _smoke_logger.info("         messages[%d]: %s", len(body.get("messages", [])),
                 " | ".join(str(m)[:120] for m in body.get("messages", [])))
        _smoke_logger.info("         metadata: %s", body.get("metadata"))
        return status, body


async def get_state(session: aiohttp.ClientSession, session_id: str) -> dict:
    """GET /v1/chat/state?session_id=<id> — retrieves full LangGraph thread state."""
    url = f"{BASE_URL}/v1/chat/state"
    _smoke_logger.info("REQUEST  GET %s?session_id=%s", url, session_id)

    async with session.get(url, params={"session_id": session_id}, timeout=TIMEOUT) as resp:
        _smoke_logger.info("RESPONSE status=%s", resp.status)
        _smoke_logger.info("RESPONSE body=%s", resp.text)
        resp.raise_for_status()
        body = await resp.json()
        top_keys = list(body.keys()) if isinstance(body, dict) else type(body).__name__
        _smoke_logger.info("         top-level keys: %s", top_keys)
        values = body.get("values") if isinstance(body, dict) else None
        if isinstance(values, dict):
            _smoke_logger.info("         values keys: %s", list(values.keys()))
            _smoke_logger.info("         current_intent: %s", values.get("current_intent"))
            _smoke_logger.info("         current_topic:  %s", values.get("current_topic"))
        elif isinstance(values, list):
            _smoke_logger.info("         values is a list of %d checkpoints", len(values))
            if values:
                _smoke_logger.info("         last checkpoint keys: %s", list(values[-1].keys()))
        return body


async def collect_stream_events(
    session: aiohttp.ClientSession,
    message: str,
    session_id: str | None = None,
) -> list[dict]:
    """
    POST /v1/chat/stream and collect all ChatResponse SSE events.

    SSE wire format produced by the server:
        event: batch\\n
        data: {"messages": [...], "session_id": "...", "metadata": {...}}\\n
        \\n
        event: done\\n
        data: done\\n
        \\n

    Only lines where field=="data" and value is valid JSON containing "session_id"
    are considered chat-output events and are collected.
    """
    payload: dict = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id

    sse_headers = {
        "Accept": "text/event-stream",
        "Cache-Control": "no-cache",
    }

    url = f"{BASE_URL}/v1/chat/stream"
    _smoke_logger.info("REQUEST  POST %s (SSE)", url)
    _smoke_logger.info("         payload: %s", json.dumps(payload))

    events: list[dict] = []

    async with session.post(url, json=payload, headers=sse_headers, timeout=TIMEOUT) as resp:
        _smoke_logger.info("RESPONSE status=%s (SSE stream open)", resp.status)
        resp.raise_for_status()

        async for raw_line in resp.content:
            line = raw_line.decode("utf-8").strip()
            if not line:
                continue

            parts = line.split(":", maxsplit=1)
            if len(parts) != 2:
                continue

            field, value = parts[0].strip(), parts[1].strip()

            # Termination signal
            if field == "event" and value == "done":
                _smoke_logger.info("SSE      event=done → stream closed")
                break
            if field == "data" and value == "done":
                _smoke_logger.info("SSE      data=done → stream closed")
                break

            # Chat-output event
            if field == "data" and value:
                try:
                    event = json.loads(value)
                    if "session_id" in event:
                        events.append(event)
                        _smoke_logger.info("SSE      event #%d session_id=%s messages[%d]: %s",
                                 len(events),
                                 event.get("session_id"),
                                 len(event.get("messages", [])),
                                 " | ".join(str(m)[:120] for m in event.get("messages", [])))
                except json.JSONDecodeError:
                    _smoke_logger.warning("SSE      could not parse data line: %s", value[:200])

    _smoke_logger.info("SSE      stream finished, total events collected: %d", len(events))
    return events


# ─── Response shape helpers ───────────────────────────────────────────────────

def assert_chat_response(resp: dict, *, expected_session_id: str | None = None) -> None:
    """Assert that a wait-chat response has the expected shape."""
    assert isinstance(resp, dict), f"Response must be a dict, got: {type(resp)}"
    assert resp.get("session_id"), "Response must include a non-empty session_id"
    assert isinstance(resp.get("messages"), list), "Response.messages must be a list"
    assert len(resp["messages"]) > 0, "Response.messages must not be empty"
    assert all(isinstance(m, str) and m for m in resp["messages"]), \
        "Every message must be a non-empty string"
    if expected_session_id is not None:
        assert resp["session_id"] == expected_session_id, (
            f"session_id mismatch: expected {expected_session_id!r}, "
            f"got {resp['session_id']!r}"
        )


# ─── Tests ────────────────────────────────────────────────────────────────────
async def test_chat_wait_1_question():
    _log_capture.clear()
    url = f"{BASE_URL}/v1/chat/wait"
    payload = {"message": Q_FIRST}

    _smoke_logger.info("URL: %s", url)
    _smoke_logger.info("Question: %s", Q_FIRST)

    t0 = time.monotonic()
    http_status = None
    error = ""
    body = {}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=TIMEOUT) as resp:
                http_status = resp.status
                _smoke_logger.info("Status: %s", resp.status)
                _smoke_logger.info("Response: %s", await resp.text())
                assert resp.status == 200, f"Expected 200, got {resp.status}"
                body = await resp.json()

        _smoke_logger.info("Session:  %s", body.get("session_id"))
        _smoke_logger.info("Metadata: %s", body.get("metadata"))

        messages = body.get("messages", [])
        assert messages, "Response contained no messages"
        _smoke_logger.info("Response messages: %s", messages)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        messages = body.get("messages", [])
        _report_writer.add_row(
            test_name="test_chat_wait_1_question",
            endpoint="/v1/chat/wait",
            question=Q_FIRST,
            http_status=http_status,
            session_id=body.get("session_id", ""),
            response_messages=messages,
            response_time_ms=elapsed,
            passed=bool(http_status == 200 and messages),
            error=error,
            logs=_log_capture.get_logs(),
        )


async def test_follow_up_reuses_session():
    """
    Sending a second message with the session_id from the first turn must return
    the same session_id — confirming the thread is reused, not re-created.
    """
    _log_capture.clear()
    _smoke_logger.info("=== test_follow_up_reuses_session")
    _smoke_logger.info("TURN 1 question: %r", Q_FIRST)

    error = ""
    passed = False
    session_id = ""
    second = {}
    last_status = None
    t0 = time.monotonic()
    try:
        async with aiohttp.ClientSession() as http:
            last_status, first = await post_wait(http, Q_FIRST)
            session_id = first["session_id"]

            _smoke_logger.info("TURN 2 question: %r  session_id=%s", Q_FOLLOW_UP, session_id)
            last_status, second = await post_wait(http, Q_FOLLOW_UP, session_id=session_id)

        assert_chat_response(second, expected_session_id=session_id)
        passed = True
        _smoke_logger.info("PASS both turns share session_id=%s", session_id)
    except aiohttp.ClientResponseError as exc:
        last_status = exc.status
        error = f"{type(exc).__name__}: {exc}"
        raise
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        messages = second.get("messages", [])
        _report_writer.add_row(
            test_name="test_follow_up_reuses_session",
            endpoint="/v1/chat/wait",
            question=f"Turn 1: {Q_FIRST} | Turn 2: {Q_FOLLOW_UP}",
            http_status=last_status,
            session_id=session_id,
            response_messages=messages,
            response_time_ms=elapsed,
            passed=passed,
            error=error,
            logs=_log_capture.get_logs(),
        )



async def test_multi_turn_conversation_preserves_session():
    """
    Three consecutive turns must all share the same session_id, confirming that
    conversation context is maintained across the full multi-turn interaction.
    """
    _log_capture.clear()
    _smoke_logger.info("=== test_multi_turn_conversation_preserves_session")

    error = ""
    passed = False
    session_id = ""
    third = {}
    last_status = None
    t0 = time.monotonic()
    try:
        async with aiohttp.ClientSession() as http:
            _smoke_logger.info("TURN 1 question: %r", Q_FIRST)
            last_status, first = await post_wait(http, Q_FIRST)
            session_id = first["session_id"]

            _smoke_logger.info("TURN 2 question: %r  session_id=%s", Q_FOLLOW_UP, session_id)
            last_status, second = await post_wait(http, Q_FOLLOW_UP, session_id=session_id)
            assert_chat_response(second, expected_session_id=session_id)

            _smoke_logger.info("TURN 3 question: %r  session_id=%s", Q_THIRD, session_id)
            last_status, third = await post_wait(http, Q_THIRD, session_id=session_id)
            assert_chat_response(third, expected_session_id=session_id)

        passed = True
        _smoke_logger.info("PASS all 3 turns preserved session_id=%s", session_id)
    except aiohttp.ClientResponseError as exc:
        last_status = exc.status
        error = f"{type(exc).__name__}: {exc}"
        raise
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = (time.monotonic() - t0) * 1000
        messages = third.get("messages", [])
        _report_writer.add_row(
            test_name="test_multi_turn_conversation_preserves_session",
            endpoint="/v1/chat/wait",
            question=f"Turn 1: {Q_FIRST} | Turn 2: {Q_FOLLOW_UP} | Turn 3: {Q_THIRD}",
            http_status=last_status,
            session_id=session_id,
            response_messages=messages,
            response_time_ms=elapsed,
            passed=passed,
            error=error,
            logs=_log_capture.get_logs(),
        )
