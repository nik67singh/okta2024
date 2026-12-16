"""Unit tests for LangGraphClient URL construction and helpers.

Covers:
  - The three branches of ``_url()``:
      * Hosted Platform: ``/lgp/{deployment_id}`` prefix.
      * Local ``langgraph dev`` (development + empty deployment_id): root fallback.
      * Misconfiguration outside development: fail fast with RuntimeError.
  - ``extract_interrupts()`` — the helper that pulls interrupt payloads out
    of a /threads/{id}/state response so the router can detect a paused run.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
import pytest
from observability import bind_context, clear_context
from structlog.testing import capture_logs

from app.core.config import Settings
from app.services.langgraph_client import (
    LangGraphApiError,
    LangGraphClient,
    extract_a2ui,
    extract_answer_turn,
    extract_interrupts,
    extract_source_list,
    log_run_created,
    log_thread_created,
    run_id_from_headers,
)

_NO_ENV_FILE: dict[str, object] = {"_env_file": None}


def _settings(**overrides: object) -> Settings:
    return Settings(**{**_NO_ENV_FILE, **overrides})


def test_url_uses_lgp_prefix_when_deployment_id_set() -> None:
    client = LangGraphClient(
        _settings(
            langgraph_api_url="https://platform.example.com",
            langgraph_deployment_id="dep-123",
        )
    )
    assert client._url("/threads") == "https://platform.example.com/lgp/dep-123/threads"


def test_url_strips_trailing_slash_from_api_url() -> None:
    client = LangGraphClient(
        _settings(
            langgraph_api_url="https://platform.example.com/",
            langgraph_deployment_id="dep-123",
        )
    )
    assert client._url("/threads") == "https://platform.example.com/lgp/dep-123/threads"


def test_url_falls_back_to_root_in_development_when_deployment_id_empty() -> None:
    client = LangGraphClient(
        _settings(
            environment="development",
            langgraph_api_url="http://localhost:8123",
            langgraph_deployment_id="",
        )
    )
    assert client._url("/threads") == "http://localhost:8123/threads"


@pytest.mark.parametrize("env", ["staging", "production"])
def test_url_falls_back_to_root_outside_development_when_deployment_id_empty(env: str) -> None:
    """An empty deployment id is the self-hosted model (LangGraph served at the
    root) and is valid in every environment — including staging/production where
    self-hosted k8s pods run. See ``_url`` and commit "support two deployment
    models". It must not raise."""
    client = LangGraphClient(
        _settings(
            environment=env,
            langgraph_api_url="https://platform.example.com",
            langgraph_deployment_id="",
        )
    )
    assert client._url("/threads") == "https://platform.example.com/threads"


# ---------------------------------------------------------------------------
# extract_interrupts — pull interrupt payloads from /threads/{id}/state
# ---------------------------------------------------------------------------


_APPROVAL_PAYLOAD = {
    "type": "tool_approval",
    "tool_call_id": "call_abc",
    "tool_name": "submit_hr_case",
}


def test_extract_interrupts_returns_payloads_when_paused() -> None:
    state = {
        "values": {"messages": []},
        "next": ["execute_mcp_tool"],
        "tasks": [
            {
                "id": "task-1",
                "name": "hitl_gate",
                "interrupts": [
                    {"value": _APPROVAL_PAYLOAD, "when": "during"},
                ],
            }
        ],
    }
    assert extract_interrupts(state) == [_APPROVAL_PAYLOAD]


def test_extract_interrupts_returns_empty_when_run_finished() -> None:
    state = {
        "values": {"messages": []},
        "next": [],
        "tasks": [{"id": "task-1", "name": "postprocess", "interrupts": []}],
    }
    assert extract_interrupts(state) == []


def test_extract_interrupts_returns_empty_when_no_tasks() -> None:
    assert extract_interrupts({"values": {}}) == []


def test_extract_interrupts_handles_missing_tasks_key() -> None:
    assert extract_interrupts({"values": {}, "next": []}) == []


def test_extract_interrupts_flattens_multiple_tasks() -> None:
    other_payload = {"type": "ask_user", "question": "Which env?"}
    state = {
        "tasks": [
            {"interrupts": [{"value": _APPROVAL_PAYLOAD}]},
            {"interrupts": [{"value": other_payload}]},
        ],
    }
    result = extract_interrupts(state)
    assert _APPROVAL_PAYLOAD in result
    assert other_payload in result
    assert len(result) == 2


def test_extract_interrupts_skips_malformed_entries() -> None:
    state = {
        "tasks": [
            "not-a-dict",  # bad task
            {"interrupts": "not-a-list"},  # bad interrupts
            {"interrupts": ["not-a-dict", {"value": _APPROVAL_PAYLOAD}, {"value": "not-a-dict"}]},
        ],
    }
    assert extract_interrupts(state) == [_APPROVAL_PAYLOAD]


def test_extract_interrupts_handles_non_dict_input() -> None:
    assert extract_interrupts(None) == []  # type: ignore[arg-type]
    assert extract_interrupts("hello") == []  # type: ignore[arg-type]
    assert extract_interrupts([]) == []  # type: ignore[arg-type]


# ── thread_created business event ─────────────────────────────────────────

_THREAD = "9c1f0e2a-4b7d-4c3e-8a11-6d5b2f0c7e44"

_THREAD_METADATA = {
    "user_sub": "00u1abcdef",
    "channel": "web",
    "title": "how do i reset my vpn",
}


def test_log_thread_created_emits_business_event() -> None:
    with capture_logs() as logs:
        returned = log_thread_created(
            thread={"thread_id": _THREAD, "created_at": "2026-07-29T00:00:00Z"},
            metadata={**_THREAD_METADATA, "client": "okta-one-web"},
        )

    assert returned == _THREAD
    events = [e for e in logs if e.get("event_type") == "thread_created"]
    assert len(events) == 1
    ev = events[0]
    assert ev["tags"] == "business"
    assert ev["event_id"]
    assert ev["event_timestamp"].endswith("Z")
    assert ev["payload"] == {
        "thread_id": _THREAD,
        "channel": "web",
        "client": "okta-one-web",
        "user_sub": "00u1abcdef",
    }


def test_log_thread_created_omits_title() -> None:
    """``title`` can be the user's first prompt — it must not reach the event."""
    with capture_logs() as logs:
        log_thread_created(thread={"thread_id": _THREAD}, metadata=_THREAD_METADATA)

    ev = next(e for e in logs if e.get("event_type") == "thread_created")
    assert "how do i reset my vpn" not in str(ev)


def test_log_thread_created_without_metadata() -> None:
    with capture_logs() as logs:
        returned = log_thread_created(thread={"thread_id": _THREAD})

    ev = next(e for e in logs if e.get("event_type") == "thread_created")
    assert returned == _THREAD
    assert ev["payload"] == {"thread_id": _THREAD, "channel": "", "client": "unknown", "user_sub": ""}


@pytest.mark.parametrize(("raw", "expected"), [("slack", "slack"), ("bogus", "unknown")])
def test_log_thread_created_payload_client_is_normalized(raw: str, expected: str) -> None:
    with capture_logs() as logs:
        log_thread_created(thread={"thread_id": _THREAD}, metadata={"channel": "slack", "client": raw})

    ev = next(e for e in logs if e.get("event_type") == "thread_created")
    assert ev["payload"]["client"] == expected


@pytest.mark.parametrize("thread", [{}, {"thread_id": ""}, None, "not-a-dict"])
def test_log_thread_created_is_noop_without_thread_id(thread: object) -> None:
    """Telemetry must never break thread creation on an unexpected response."""
    with capture_logs() as logs:
        returned = log_thread_created(thread=thread)

    assert returned == ""
    assert [e for e in logs if e.get("event_type") == "thread_created"] == []


async def test_create_thread_logs_thread_created(monkeypatch: pytest.MonkeyPatch) -> None:
    """The event fires from the real client call, and the response passes through."""
    payload = {"thread_id": _THREAD, "metadata": _THREAD_METADATA}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    real_client = httpx.AsyncClient

    def fake_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    monkeypatch.setattr(httpx, "AsyncClient", fake_client)

    client = LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )
    with capture_logs() as logs:
        thread = await client.create_thread("tok", metadata=_THREAD_METADATA)

    assert thread == payload
    events = [e for e in logs if e.get("event_type") == "thread_created"]
    assert len(events) == 1
    assert events[0]["payload"] == {
        "thread_id": _THREAD,
        "channel": "web",
        "client": "unknown",  # create_thread stamps it from the (empty) log context
        "user_sub": "00u1abcdef",
    }


def _capture_create_thread_body(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Patch httpx so create_thread's POST body is captured, not sent."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"thread_id": _THREAD})

    real_client = httpx.AsyncClient

    def fake_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    monkeypatch.setattr(httpx, "AsyncClient", fake_client)
    return captured


def _local_client() -> LangGraphClient:
    return LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )


@pytest.fixture
def clean_log_context() -> Iterator[None]:
    clear_context()
    yield
    clear_context()


async def test_create_thread_stamps_client_and_traffic_from_context(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="studio-web", traffic_type="organic_testers")

    await _local_client().create_thread("tok", metadata=dict(_THREAD_METADATA))

    assert captured["body"] == {
        "metadata": {
            **_THREAD_METADATA,
            "client": "studio-web",
            "traffic_type": "organic_testers",
        }
    }


async def test_create_thread_defaults_when_context_has_no_tags(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)

    await _local_client().create_thread("tok", metadata=dict(_THREAD_METADATA))

    meta = captured["body"]["metadata"]  # type: ignore[index]
    assert meta["client"] == "unknown"
    assert meta["traffic_type"] == "organic"


async def test_create_thread_without_metadata_still_stamps_tags(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="okta-one-cli")

    await _local_client().create_thread("tok")

    assert captured["body"] == {"metadata": {"client": "okta-one-cli", "traffic_type": "organic"}}


async def test_create_thread_normalizes_caller_supplied_tags(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="okta-one-web", traffic_type="organic")

    await _local_client().create_thread(
        "tok", metadata={**_THREAD_METADATA, "client": "bogus", "traffic_type": "nope"}
    )

    meta = captured["body"]["metadata"]  # type: ignore[index]
    assert meta["client"] == "unknown"
    assert meta["traffic_type"] == "organic"


async def test_create_thread_keeps_registered_caller_supplied_tags(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="okta-one-web", traffic_type="organic")

    await _local_client().create_thread(
        "tok",
        metadata={**_THREAD_METADATA, "client": "studio-api", "traffic_type": "eval_runs"},
    )

    meta = captured["body"]["metadata"]  # type: ignore[index]
    assert meta["client"] == "studio-api"
    assert meta["traffic_type"] == "eval_runs"


async def test_create_thread_normalizes_invalid_context_values(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="bogus", traffic_type="bogus")

    await _local_client().create_thread("tok", metadata=dict(_THREAD_METADATA))

    meta = captured["body"]["metadata"]  # type: ignore[index]
    assert meta["client"] == "unknown"
    assert meta["traffic_type"] == "organic"


async def test_create_thread_keeps_caller_supplied_tags(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    captured = _capture_create_thread_body(monkeypatch)
    bind_context(client="studio-web", traffic_type="organic_testers")

    await _local_client().create_thread(
        "tok", metadata={"client": "studio-api", "traffic_type": "eval_runs"}
    )

    assert captured["body"] == {
        "metadata": {"client": "studio-api", "traffic_type": "eval_runs"}
    }


async def test_create_thread_does_not_mutate_caller_metadata(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    _capture_create_thread_body(monkeypatch)
    bind_context(client="studio-web")
    original = dict(_THREAD_METADATA)

    await _local_client().create_thread("tok", metadata=original)

    assert original == _THREAD_METADATA


# ── run_created business event ────────────────────────────────────────────
#
# Header shapes below are the ones LGP actually sends (langgraph_api/api/runs.py:
# stream_run sets Location ".../runs/{id}/stream", wait_run ".../runs/{id}/join",
# both alongside Content-Location ".../runs/{id}").

_RUN = "1f189b18-d28a-610c-8000-3cb01744def2"


def test_run_id_from_content_location() -> None:
    headers = {"content-location": f"/threads/t-1/runs/{_RUN}"}
    assert run_id_from_headers(headers) == _RUN


def test_run_id_falls_back_to_location_stripping_trailing_verb() -> None:
    for suffix in ("/stream", "/join", ""):
        headers = {"location": f"/threads/t-1/runs/{_RUN}{suffix}"}
        assert run_id_from_headers(headers) == _RUN


def test_run_id_prefers_content_location_over_location() -> None:
    headers = {
        "content-location": f"/threads/t-1/runs/{_RUN}",
        "location": "/threads/t-1/runs/other-id/stream",
    }
    assert run_id_from_headers(headers) == _RUN


def test_run_id_absent_or_unexpected_headers() -> None:
    assert run_id_from_headers({}) == ""
    assert run_id_from_headers({"location": "/threads/t-1"}) == ""
    assert run_id_from_headers({"content-location": "/threads/t-1/runs/"}) == ""


def test_log_run_created_emits_business_event() -> None:
    headers = {"content-location": f"/threads/t-1/runs/{_RUN}"}

    with capture_logs() as logs:
        returned = log_run_created(headers=headers, thread_id="t-1", run_kind="fresh")

    assert returned == _RUN
    events = [e for e in logs if e.get("event_type") == "run_created"]
    assert len(events) == 1
    ev = events[0]
    assert ev["tags"] == "business"
    assert ev["event_id"]
    assert ev["event_timestamp"].endswith("Z")
    assert ev["payload"] == {"run_id": _RUN, "thread_id": "t-1", "run_kind": "fresh"}


def test_log_run_created_is_noop_without_run_id() -> None:
    """Telemetry must never break a run when the header shape is unexpected."""
    with capture_logs() as logs:
        returned = log_run_created(headers={}, thread_id="t-1", run_kind="fresh")

    assert returned == ""
    assert [e for e in logs if e.get("event_type") == "run_created"] == []


@pytest.mark.parametrize(
    ("method", "kwargs", "expected_kind"),
    [
        ("stream_run", {"user_message": "hi"}, "fresh"),
        ("resume_run", {"resume_value": {"decision": "approve"}}, "resume"),
    ],
)
async def test_streaming_paths_log_run_created_and_pass_bytes_through(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    kwargs: dict[str, object],
    expected_kind: str,
) -> None:
    """The event fires once per run, and the SSE byte stream is untouched."""
    body = b'event: metadata\ndata: {"run_id": "x"}\n\nevent: values\ndata: {}\n\n'

    async def stream_body():
        yield body

    def handler(request: httpx.Request) -> httpx.Response:
        # An async-iterable body keeps the response streamable (a plain bytes
        # ``content=`` is pre-consumed, which client.stream() then rejects).
        return httpx.Response(
            200,
            headers={
                "content-location": f"/threads/t-1/runs/{_RUN}",
                "location": f"/threads/t-1/runs/{_RUN}/stream",
            },
            content=stream_body(),
        )

    real_client = httpx.AsyncClient

    def fake_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        """Real client, mock socket: forward every arg production passes (timeout
        today, base_url/headers tomorrow) so the client under test is configured
        exactly as it is in production. ``transport`` is the one thing we force —
        the point of the mock is that no socket is opened, so an explicit
        transport from production must be overridden, not preserved."""
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    monkeypatch.setattr(httpx, "AsyncClient", fake_client)

    client = LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )
    with capture_logs() as logs:
        chunks = [
            chunk
            async for chunk in getattr(client, method)(
                thread_id="t-1", context={}, access_token="tok", **kwargs
            )
        ]

    assert b"".join(chunks) == body
    events = [e for e in logs if e.get("event_type") == "run_created"]
    assert len(events) == 1
    assert events[0]["payload"] == {
        "run_id": _RUN,
        "thread_id": "t-1",
        "run_kind": expected_kind,
    }


async def test_stream_run_injects_pinned_skill_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )
    captured_body: dict[str, object] = {}

    async def fake_post_run_stream(_thread_id, body, _access_token, **_kwargs):
        captured_body.update(body)
        yield b"event: values\ndata: {}\n\n"

    monkeypatch.setattr(client, "_post_run_stream", fake_post_run_stream)

    chunks = [
        chunk
        async for chunk in client.stream_run(
            "t-1",
            user_message="hello",
            context={},
            access_token="tok",
            pinned_skill_ids=["skill-1", "skill-2"],
        )
    ]

    assert chunks
    assert captured_body["input"] == {
        "messages": [{"role": "user", "content": "hello"}],
        "_pinned_skill_ids": ["skill-1", "skill-2"],
        "_pinned_category_ids": [],
    }


async def test_stream_run_injects_pinned_category_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )
    captured_body: dict[str, object] = {}

    async def fake_post_run_stream(_thread_id, body, _access_token, **_kwargs):
        captured_body.update(body)
        yield b"event: values\ndata: {}\n\n"

    monkeypatch.setattr(client, "_post_run_stream", fake_post_run_stream)
    _ = [
        chunk
        async for chunk in client.stream_run(
            "t-1", user_message="hello", context={}, access_token="tok",
            pinned_category_ids=["revai-id"],
        )
    ]

    assert captured_body["input"]["_pinned_category_ids"] == ["revai-id"]
    assert captured_body["input"]["_pinned_skill_ids"] == []


async def test_stream_run_clears_pin_when_unpinned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unpinned turn must send ``_pinned_skill_ids: []``. The agent's
    _keep_latest reducer keeps an omitted field, so a pin from an earlier turn
    (an A2UI component submission) would otherwise restrict every later turn."""
    client = LangGraphClient(
        _settings(langgraph_api_url="http://localhost:8123", langgraph_deployment_id="")
    )
    captured_body: dict[str, object] = {}

    async def fake_post_run_stream(_thread_id, body, _access_token, **_kwargs):
        captured_body.update(body)
        yield b"event: values\ndata: {}\n\n"

    monkeypatch.setattr(client, "_post_run_stream", fake_post_run_stream)

    _ = [
        chunk
        async for chunk in client.stream_run(
            "t-1", user_message="hello", context={}, access_token="tok"
        )
    ]

    assert captured_body["input"] == {
        "messages": [{"role": "user", "content": "hello"}],
        "_pinned_skill_ids": [],
        "_pinned_category_ids": [],
    }


# ---------------------------------------------------------------------------
# _extract_source_list — citation sources off an AI message
# ---------------------------------------------------------------------------
# The agent's postprocess node persists these on
# ``AIMessage.response_metadata.sources``. The web UI renders them; Slack is
# about to. These pin the contract down, which was previously untested.


def _ai(sources: object) -> dict:
    return {"type": "ai", "response_metadata": {"sources": sources}}


def test_sources_are_extracted_in_order() -> None:
    out = extract_source_list(
        _ai(
            [
                {"uri": "https://a", "title": "Alpha"},
                {"uri": "https://b", "title": "Bravo"},
            ]
        )
    )
    assert out is not None
    assert [(s.uri, s.title) for s in out] == [
        ("https://a", "Alpha"),
        ("https://b", "Bravo"),
    ]


def test_missing_title_becomes_empty_string() -> None:
    """Callers must not have to handle a missing title — Source.title is required."""
    out = extract_source_list(_ai([{"uri": "https://a"}]))
    assert out is not None
    assert out[0].title == ""


def test_non_string_title_is_coerced() -> None:
    out = extract_source_list(_ai([{"uri": "https://a", "title": 42}]))
    assert out is not None
    assert out[0].title == "42"


def test_entries_without_a_usable_uri_are_dropped() -> None:
    """A citation with no link is useless to render, so it is filtered out."""
    out = extract_source_list(
        _ai(
            [
                {"uri": 123, "title": "non-str"},
                {"title": "no uri at all"},
                {"uri": "", "title": "empty"},
                {"uri": "https://keep", "title": "Keeper"},
            ]
        )
    )
    assert out is not None
    assert [s.uri for s in out] == ["https://keep"]


def test_non_dict_entries_are_skipped() -> None:
    out = extract_source_list(_ai(["not-a-dict", None, {"uri": "https://ok"}]))
    assert out is not None
    assert [s.uri for s in out] == ["https://ok"]


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "not-a-dict",
        {},
        {"type": "ai"},
        {"type": "ai", "response_metadata": None},
        {"type": "ai", "response_metadata": {}},
        _ai(None),
        _ai("not-a-list"),
        _ai([]),
        _ai([{"uri": 1}]),
    ],
    ids=[
        "none",
        "not-a-dict",
        "empty-dict",
        "no-metadata",
        "null-metadata",
        "metadata-without-sources",
        "null-sources",
        "sources-not-a-list",
        "empty-list",
        "every-entry-invalid",
    ],
)
def test_returns_none_when_there_is_nothing_usable(raw: object) -> None:
    """None, not [] — the web schema omits the field entirely when absent."""
    assert extract_source_list(raw) is None


# ---------------------------------------------------------------------------
# extract_answer_turn — the (reply, message) pair callers extract from a
# wait_run/wait_run_streamed response. The AI message is returned alongside
# the text because citation sources and the message id live on it — a
# caller that only reads [0] silently drops both (the Slack HITL resume bug
# this file's test suite now guards against).
# ---------------------------------------------------------------------------


def test_answer_turn_flat_message() -> None:
    assert extract_answer_turn({"message": "hello"}) == ("hello", None)


def test_answer_turn_strips_whitespace() -> None:
    assert extract_answer_turn({"message": "  hello  "}) == ("hello", None)


@pytest.mark.parametrize(
    "payload",
    [{}, {"message": ""}, {"message": "   "}, {"message": None}, {"messages": []}],
)
def test_answer_turn_empty_cases(payload: dict) -> None:
    assert extract_answer_turn(payload) == ("", None)


def test_answer_turn_falls_back_to_messages_list() -> None:
    payload = {"messages": [{"type": "human", "content": "q"}, {"type": "ai", "content": "a"}]}
    reply, message = extract_answer_turn(payload)
    assert reply == "a"
    assert message == {"type": "ai", "content": "a"}


def test_answer_turn_prefers_flat_message_over_list() -> None:
    payload = {"message": "flat", "messages": [{"type": "ai", "content": "nested"}]}
    assert extract_answer_turn(payload) == ("flat", None)


def test_answer_turn_takes_last_ai_message() -> None:
    payload = {
        "messages": [
            {"type": "ai", "content": "first"},
            {"type": "ai", "content": "second"},
        ]
    }
    reply, message = extract_answer_turn(payload)
    assert reply == "second"
    assert message == {"type": "ai", "content": "second"}


def test_answer_turn_handles_multipart_content() -> None:
    payload = {
        "messages": [
            {
                "type": "ai",
                "content": [
                    {"type": "text", "text": "part one"},
                    {"type": "tool_use", "id": "x"},
                    {"type": "text", "text": "part two"},
                ],
            }
        ]
    }
    reply, _message = extract_answer_turn(payload)
    assert reply == "part one\npart two"


def test_answer_turn_reads_nested_values_state() -> None:
    payload = {"values": {"messages": [{"role": "ai", "content": "from values"}]}}
    reply, _message = extract_answer_turn(payload)
    assert reply == "from values"


def test_answer_turn_tolerates_junk_entries() -> None:
    payload = {"messages": ["not-a-dict", None, {"type": "ai", "content": "ok"}]}
    reply, message = extract_answer_turn(payload)
    assert reply == "ok"
    assert message == {"type": "ai", "content": "ok"}


def test_answer_turn_message_carries_sources_for_the_caller_to_extract() -> None:
    """The whole point of returning the message, not just the text."""
    payload = {
        "messages": [
            {
                "type": "ai",
                "content": "answer",
                "id": "msg-1",
                "response_metadata": {"sources": [{"uri": "https://a", "title": "A"}]},
            }
        ]
    }
    reply, message = extract_answer_turn(payload)
    assert reply == "answer"
    sources = extract_source_list(message)
    assert sources is not None
    assert sources[0].uri == "https://a"
    assert message["id"] == "msg-1"


# ── per-run traffic_type: sent with every run-creating request ──────────────


def _capture_run_bodies(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Patch httpx so run-creating POST bodies are captured, answered with an empty SSE/JSON."""
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method != "POST":
            # e.g. wait_run_streamed's fallback GET of the thread state
            return httpx.Response(200, json={"values": {}})
        bodies.append(json.loads(request.content))
        if request.url.path.endswith("/runs/wait"):
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=httpx.ByteStream(b"event: end\ndata: {}\n\n"),
        )

    real_client = httpx.AsyncClient

    def fake_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    monkeypatch.setattr(httpx, "AsyncClient", fake_client)
    return bodies


async def _drain(gen) -> None:  # type: ignore[no-untyped-def]
    async for _ in gen:
        pass


async def test_wait_run_streamed_raises_on_error_frame_after_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An agent error mid-stream must not be masked by an earlier values snapshot."""
    client = _local_client()

    async def fake_post_run_stream(_thread_id, _body, _access_token, **_kwargs):
        yield b'event: values\ndata: {"final_answer": "partial"}\n\n'
        yield b'event: error\ndata: {"error": "PinnedScopeError", "message": "Pinned category has no active skills available."}\n\n'

    monkeypatch.setattr(client, "_post_run_stream", fake_post_run_stream)

    with pytest.raises(LangGraphApiError) as exc_info:
        await client.wait_run_streamed(
            _THREAD, user_message="hi", context={}, access_token="tok",
            pinned_category_ids=["category-1"],
        )

    assert exc_info.value.status == 502
    assert "Pinned category has no active skills available" in exc_info.value.detail


@pytest.mark.parametrize("run_kind", ["wait_run", "wait_run_streamed"])
@pytest.mark.parametrize(
    ("pins", "expected_skill_ids", "expected_category_ids"),
    [
        ({}, [], []),
        ({"pinned_skill_ids": ["skill-1"]}, ["skill-1"], []),
        ({"pinned_category_ids": ["category-1"]}, [], ["category-1"]),
    ],
)
async def test_wait_runs_send_explicit_per_turn_pin_state(
    monkeypatch: pytest.MonkeyPatch,
    run_kind: str,
    pins: dict[str, list[str]],
    expected_skill_ids: list[str],
    expected_category_ids: list[str],
) -> None:
    bodies = _capture_run_bodies(monkeypatch)
    client = _local_client()
    kwargs = {"user_message": "hi", "context": {}, "access_token": "tok", **pins}

    if run_kind == "wait_run":
        await client.wait_run(_THREAD, **kwargs)
    else:
        await client.wait_run_streamed(_THREAD, **kwargs)

    input_state = bodies[0]["input"]
    assert isinstance(input_state, dict)
    assert input_state["_pinned_skill_ids"] == expected_skill_ids
    assert input_state["_pinned_category_ids"] == expected_category_ids


@pytest.mark.parametrize("run_kind", ["wait_run", "stream_run", "resume_run", "wait_run_streamed"])
async def test_every_run_request_carries_the_current_traffic_type(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None, run_kind: str
) -> None:
    bodies = _capture_run_bodies(monkeypatch)
    bind_context(client="studio-api", traffic_type="eval_runs")
    client = _local_client()
    common = {"context": {}, "access_token": "tok"}

    if run_kind == "wait_run":
        await client.wait_run(_THREAD, user_message="hi", **common)
    elif run_kind == "stream_run":
        await _drain(client.stream_run(_THREAD, user_message="hi", **common))
    elif run_kind == "resume_run":
        await _drain(client.resume_run(_THREAD, resume_value={"message": "ok"}, **common))
    else:
        await client.wait_run_streamed(_THREAD, user_message="hi", **common)

    assert len(bodies) >= 1
    assert bodies[0]["metadata"] == {"client": "studio-api", "traffic_type": "eval_runs"}


async def test_run_request_traffic_type_defaults_to_organic(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    bodies = _capture_run_bodies(monkeypatch)

    await _local_client().wait_run(_THREAD, user_message="hi", context={}, access_token="tok")

    assert bodies[0]["metadata"] == {"client": "unknown", "traffic_type": "organic"}


async def test_run_request_traffic_type_is_normalized(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    bodies = _capture_run_bodies(monkeypatch)
    bind_context(client="bogus", traffic_type="bogus")

    await _local_client().wait_run(_THREAD, user_message="hi", context={}, access_token="tok")

    assert bodies[0]["metadata"] == {"client": "unknown", "traffic_type": "organic"}


async def test_run_request_carries_the_current_client(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    """The run's client is the request's, not the thread's (e.g. a Slack turn)."""
    bodies = _capture_run_bodies(monkeypatch)
    bind_context(client="slack", traffic_type="organic")

    await _local_client().wait_run(_THREAD, user_message="hi", context={}, access_token="tok")

    assert bodies[0]["metadata"] == {"client": "slack", "traffic_type": "organic"}


async def test_run_request_does_not_add_config_configurable(
    monkeypatch: pytest.MonkeyPatch, clean_log_context: None
) -> None:
    """LGP rejects a request with both context and config.configurable."""
    bodies = _capture_run_bodies(monkeypatch)
    bind_context(traffic_type="eval_runs")

    await _local_client().wait_run(_THREAD, user_message="hi", context={}, access_token="tok")

    assert "config" not in bodies[0]


# ---------------------------------------------------------------------------
# extract_a2ui — A2UI components off an AI message (same channel as sources)
# ---------------------------------------------------------------------------


def _ai_a2ui(entries: object) -> dict:
    return {"type": "ai", "response_metadata": {"a2ui": entries}}


def test_a2ui_components_are_extracted() -> None:
    out = extract_a2ui(
        _ai_a2ui([
            {
                "scope": "revai",
                "component": "pull_engagement_history",
                "parameters": {"entity_type": "account"},
                "skill_id": "sk-1",
            }
        ])
    )
    assert out is not None
    (c,) = out
    assert (c.scope, c.component, c.parameters, c.skill_id) == (
        "revai", "pull_engagement_history", {"entity_type": "account"}, "sk-1",
    )


def test_a2ui_entries_without_scope_or_component_are_dropped() -> None:
    """The client looks components up by scope/component — empty keys are useless."""
    out = extract_a2ui(
        _ai_a2ui([
            {"scope": "", "component": "x"},
            {"scope": "revai"},
            "not-a-dict",
            {"scope": "revai", "component": "keep", "parameters": "bad", "skill_id": 7},
        ])
    )
    assert out is not None
    (c,) = out
    assert c.component == "keep"
    assert c.parameters == {}
    assert c.skill_id is None


def test_a2ui_absent_is_none() -> None:
    assert extract_a2ui({"type": "ai", "response_metadata": {}}) is None
    assert extract_a2ui(_ai_a2ui("nope")) is None
    assert extract_a2ui(None) is None


def _capture_post_body(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"run_id": "run-1"})

    real_client = httpx.AsyncClient

    def fake_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    monkeypatch.setattr(httpx, "AsyncClient", fake_client)
    return captured


async def test_background_run_clears_pins_on_a_fresh_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = _capture_post_body(monkeypatch)
    await _local_client().create_background_run(
        _THREAD, context={}, access_token="tok", user_message="hi", run_kind="fresh",
    )
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["input"]["_pinned_skill_ids"] == []
    assert body["input"]["_pinned_category_ids"] == []


async def test_background_run_resume_leaves_pins_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = _capture_post_body(monkeypatch)
    await _local_client().create_background_run(
        _THREAD, context={}, access_token="tok", resume_value={"decision": "cancel"}, run_kind="resume",
    )
    body = captured["body"]
    assert isinstance(body, dict)
    assert "input" not in body
    assert body["command"] == {"resume": {"decision": "cancel"}}
