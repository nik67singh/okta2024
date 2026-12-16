"""Unit tests for LangGraphClient.stream_thinking_steps and its SSE helpers.

The dedupe behaviour here is the whole point. ``push_thinking_step`` in the agent
(backend/agent/agent_core/services/status.py) re-sends the FULL accumulated steps
list on every push, so a naive consumer re-emits every earlier step each time —
which in Slack means the same line posted over and over.

De-dupe is by ``(node, text)`` fingerprint across the whole run. A positional
watermark is NOT enough: ``postprocess`` consolidates parallel-branch steps into
the main card and reorders by ``_seq``, so a genuinely new step can land *before*
the watermark and would be silently dropped. That case is covered by
``test_reordered_consolidation_does_not_re_yield``.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.services.langgraph_client import (
    LangGraphApiError,
    LangGraphClient,
    _new_thinking_steps,
    _split_sse_frame,
)
from app.services.slack_client import SlackApiError, SlackClient, split_markdown

_NO_ENV_FILE: dict[str, object] = {"_env_file": None}


def _client() -> LangGraphClient:
    return LangGraphClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]


def _thinking(*steps: tuple[str, str], message_id: str = "agent-thinking-steps") -> dict:
    """A UI message carrying the accumulated steps list, as the agent pushes it."""
    return {
        "type": "ui",
        "name": "thinking",
        "id": message_id,
        "props": {"steps": [{"node": node, "text": text} for node, text in steps]},
    }


def _frame(event: str, payload: object) -> bytes:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n".encode()


async def _collect(client: LangGraphClient, chunks: list[bytes], monkeypatch) -> list[str]:
    """Drive stream_thinking_steps over a canned byte stream."""

    async def _fake_stream(*_args, **_kwargs):
        for chunk in chunks:
            yield chunk

    monkeypatch.setattr(LangGraphClient, "stream_run", _fake_stream)
    return [
        step
        async for step in client.stream_thinking_steps(
            "t1", user_message="hi", context={}, access_token="tok"
        )
    ]


# ---------------------------------------------------------------------------
# _split_sse_frame
# ---------------------------------------------------------------------------


def test_split_frame_lf() -> None:
    frame, rest, found = _split_sse_frame(b"event: a\ndata: 1\n\nleftover")
    assert found is True
    assert frame == b"event: a\ndata: 1"
    assert rest == b"leftover"


def test_split_frame_crlf() -> None:
    frame, rest, found = _split_sse_frame(b"event: a\r\ndata: 1\r\n\r\nrest")
    assert found is True
    assert frame == b"event: a\r\ndata: 1"
    assert rest == b"rest"


def test_split_frame_incomplete_is_buffered() -> None:
    frame, rest, found = _split_sse_frame(b"event: a\ndata: partial")
    assert found is False
    assert frame == b""
    assert rest == b"event: a\ndata: partial"


# ---------------------------------------------------------------------------
# _new_thinking_steps — de-dupe guards
# ---------------------------------------------------------------------------


def test_first_push_yields_its_step() -> None:
    seen: set[tuple[str, str]] = set()
    out = _new_thinking_steps("custom", _thinking(("n1", "Step one")), seen=seen)
    assert out == ["Step one"]


def test_accumulated_list_only_yields_the_new_step() -> None:
    """Push 2 re-sends step one, which must not be posted to Slack twice."""
    seen: set[tuple[str, str]] = set()
    first = _new_thinking_steps("custom", _thinking(("n1", "one")), seen=seen)
    second = _new_thinking_steps("custom", _thinking(("n1", "one"), ("n2", "two")), seen=seen)
    assert first == ["one"]
    assert second == ["two"]


def test_parallel_branches_do_not_interleave() -> None:
    """Parallel skill branches push under distinct message_ids; both must surface."""
    seen: set[tuple[str, str]] = set()
    a = _new_thinking_steps(
        "custom",
        _thinking(("a1", "branch a step"), message_id="skill-a"),
        seen=seen,
    )
    b = _new_thinking_steps(
        "custom",
        _thinking(("b1", "branch b step"), message_id="skill-b"),
        seen=seen,
    )
    assert a == ["branch a step"]
    assert b == ["branch b step"]


def test_reordered_consolidation_does_not_re_yield() -> None:
    """postprocess reorders on consolidation: already-shown steps must not repeat,
    AND genuinely new ones must not be dropped just for sorting early."""
    seen: set[tuple[str, str]] = set()
    _new_thinking_steps(
        "custom",
        _thinking(("n1", "alpha"), ("n2", "beta")),
        seen=seen,
    )
    # Consolidated card: gamma/delta are new but sort BEFORE the already-shown
    # alpha, so a positional watermark would skip them entirely.
    out = _new_thinking_steps(
        "custom",
        _thinking(("n0", "gamma"), ("n3", "delta"), ("n1", "alpha")),
        seen=seen,
    )
    assert out == ["gamma", "delta"]


def test_same_text_from_a_different_node_is_kept() -> None:
    """Fingerprint is (node, text) — two nodes may legitimately share wording."""
    seen: set[tuple[str, str]] = set()
    _new_thinking_steps("custom", _thinking(("n1", "Looking up")), seen=seen)
    out = _new_thinking_steps(
        "custom",
        _thinking(("n2", "Looking up"), message_id="other"),
        seen=seen,
    )
    assert out == ["Looking up"]


def test_values_frames_are_ignored() -> None:
    """state.ui uses LangGraph's ui_message_reducer, so a values snapshot carries
    every PREVIOUS turn's steps too. Reading it replayed the whole conversation's
    history at the start of each new turn (seen live in Slack)."""
    seen: set[tuple[str, str]] = set()
    payload = {
        "ui": [_thinking(("n1", "step from an earlier turn"))],
        "final_answer": "DO NOT SHOW",
    }
    assert _new_thinking_steps("values", payload, seen=seen) == []


def test_history_in_values_does_not_suppress_live_custom_steps() -> None:
    """Ignoring values must not also poison the de-dupe set for the real steps."""
    seen: set[tuple[str, str]] = set()
    _new_thinking_steps("values", {"ui": [_thinking(("n1", "same text"))]}, seen=seen)
    assert _new_thinking_steps("custom", _thinking(("n1", "same text")), seen=seen) == ["same text"]


def test_namespaced_custom_events_are_matched() -> None:
    """Subgraph streaming arrives as e.g. custom|skill_execution."""
    seen: set[tuple[str, str]] = set()
    out = _new_thinking_steps(
        "custom|skill_execution",
        _thinking(("n1", "subgraph step")),
        seen=seen,
    )
    assert out == ["subgraph step"]


@pytest.mark.parametrize(
    ("event_type", "payload"),
    [
        ("metadata", {"run_id": "1"}),
        ("values", {"ui": []}),
        ("values", {"ui": "not-a-list"}),
        ("values", {}),
        ("custom", {"type": "ui", "name": "other-widget"}),
        ("custom", {"name": "thinking", "props": {}}),
        ("custom", {"name": "thinking", "props": {"steps": "not-a-list"}}),
        ("custom", {"name": "thinking", "props": {"steps": [{"text": "   "}]}}),
        ("custom", "not-a-dict"),
    ],
)
def test_non_step_payloads_yield_nothing(event_type: str, payload: object) -> None:
    out = _new_thinking_steps(event_type, payload, seen=set())
    assert out == []


# ---------------------------------------------------------------------------
# stream_thinking_steps — end to end over a canned stream
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_steps_stream_in_order(monkeypatch) -> None:
    chunks = [
        _frame("metadata", {"run_id": "r1"}),
        _frame("custom", _thinking(("n1", "one"))),
        _frame("custom", _thinking(("n1", "one"), ("n2", "two"))),
        _frame("custom", _thinking(("n1", "one"), ("n2", "two"), ("n3", "three"))),
    ]
    assert await _collect(_client(), chunks, monkeypatch) == ["one", "two", "three"]


@pytest.mark.asyncio
async def test_frame_split_across_chunk_boundaries(monkeypatch) -> None:
    """httpx yields arbitrary byte chunks, not whole frames."""
    whole = _frame("custom", _thinking(("n1", "split step")))
    mid = len(whole) // 2
    assert await _collect(_client(), [whole[:mid], whole[mid:]], monkeypatch) == ["split step"]


@pytest.mark.asyncio
async def test_final_answer_is_not_yielded(monkeypatch) -> None:
    """postprocess rewrites it after the stream — the caller re-reads thread state."""
    chunks = [_frame("values", {"final_answer": "DO NOT SHOW", "ui": []})]
    assert await _collect(_client(), chunks, monkeypatch) == []


@pytest.mark.asyncio
async def test_error_frame_raises(monkeypatch) -> None:
    chunks = [
        _frame("custom", _thinking(("n1", "one"))),
        _frame("error", {"error": "UndefinedColumn", "message": "internal error"}),
    ]
    with pytest.raises(LangGraphApiError):
        await _collect(_client(), chunks, monkeypatch)


@pytest.mark.asyncio
async def test_malformed_json_is_skipped(monkeypatch) -> None:
    chunks = [
        b"event: custom\ndata: {not json}\n\n",
        _frame("custom", _thinking(("n1", "recovered"))),
    ]
    assert await _collect(_client(), chunks, monkeypatch) == ["recovered"]


@pytest.mark.asyncio
async def test_heartbeat_comments_are_ignored(monkeypatch) -> None:
    """SSE comment lines are ALB keepalives, not data."""
    chunks = [b": keepalive\n\n", _frame("custom", _thinking(("n1", "after heartbeat")))]
    assert await _collect(_client(), chunks, monkeypatch) == ["after heartbeat"]


@pytest.mark.asyncio
async def test_empty_stream_yields_nothing(monkeypatch) -> None:
    assert await _collect(_client(), [], monkeypatch) == []


@pytest.mark.asyncio
async def test_second_turn_does_not_replay_the_first(monkeypatch) -> None:
    """Regression: turn 2's values snapshots carry turn 1's accumulated ui, so
    every earlier step was re-posted at the start of each new turn."""
    turn_one_history = _thinking(("n1", "turn one step"))
    chunks = [
        # LGP replays accumulated state.ui in the opening values snapshot...
        _frame("values", {"ui": [turn_one_history]}),
        # ...then this turn's real steps arrive on the custom channel.
        _frame("custom", _thinking(("n2", "turn two step"))),
        _frame("values", {"ui": [turn_one_history, _thinking(("n2", "turn two step"))]}),
    ]
    assert await _collect(_client(), chunks, monkeypatch) == ["turn two step"]


# ── split_markdown ────────────────────────────────────────────────────────────
# Slack caps a markdown_text field at 12,000 chars. The cap is per CALL, not per
# message, so a long answer is split across appends instead of truncated.


def test_short_text_is_one_piece() -> None:
    assert split_markdown("short answer") == ["short answer"]


def test_empty_text_yields_no_pieces() -> None:
    """stop_stream must be able to finalize with no content at all."""
    assert split_markdown("") == []


def test_exactly_at_the_limit_is_not_split() -> None:
    text = "a" * 10
    assert split_markdown(text, limit=10) == [text]


def test_long_text_is_split_not_truncated() -> None:
    """The bug this fixes: everything past the limit used to be dropped."""
    text = "\n".join(f"line {i}" for i in range(400))
    pieces = split_markdown(text, limit=100)
    assert len(pieces) > 1
    assert "".join(pieces) == text


def test_split_prefers_newlines() -> None:
    """Cutting mid-line would break a list item or code fence across appends."""
    text = "alpha\nbravo\ncharlie\ndelta\n"
    pieces = split_markdown(text, limit=14)
    assert all(p.endswith("\n") for p in pieces)
    assert "".join(pieces) == text


def test_unbroken_line_longer_than_limit_is_hard_cut() -> None:
    """No newline to cut at — a hard cut beats returning an oversized piece."""
    text = "x" * 25
    pieces = split_markdown(text, limit=10)
    assert [len(p) for p in pieces] == [10, 10, 5]
    assert "".join(pieces) == text


def test_every_piece_fits_the_limit() -> None:
    text = ("word " * 50 + "\n") * 20
    assert all(len(p) <= 40 for p in split_markdown(text, limit=40))


@pytest.mark.parametrize("text", ["<" * 100, "ab<cd\n" * 30, "<\n" * 40 + "x" * 50])
def test_every_piece_fits_the_limit_in_cost_units(text: str) -> None:
    """With a cost the limit applies to what is sent (``<`` costs 4), not the raw length, and
    the newline preference and lossless join still hold."""
    cost = lambda ch: 4 if ch == "<" else 1  # noqa: E731
    pieces = split_markdown(text, limit=40, cost=cost)
    assert "".join(pieces) == text
    assert all(sum(cost(c) for c in p) <= 40 for p in pieces)
    assert len(pieces) > 1
    if text.endswith("\n"):  # newlines throughout: every cut lands on one
        assert all(p.endswith("\n") for p in pieces)


def test_character_costing_more_than_the_limit_still_terminates() -> None:
    assert split_markdown("abc", limit=2, cost=lambda _ch: 5) == ["a", "b", "c"]


# ── stop_stream chunking ──────────────────────────────────────────────────────


def _slack() -> tuple[SlackClient, list[tuple[str, dict]]]:
    """A client whose Slack calls are recorded instead of sent."""
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]
    calls: list[tuple[str, dict]] = []

    async def _fake_post(method: str, payload: dict) -> dict:
        calls.append((method, payload))
        return {"ok": True, "ts": "1.1"}

    client._post = _fake_post  # type: ignore[assignment]
    return client, calls


@pytest.mark.asyncio
async def test_stop_stream_sends_blocks_and_never_a_text_chunk() -> None:
    """The answer rides as converted, escaped blocks. A ``markdown_text`` chunk would duplicate
    it and bypass that conversion, so ``stop_stream`` no longer offers one."""
    client, calls = _slack()
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "hello"}}]
    await client.stop_stream(channel="D1", ts="1.1", blocks=blocks)
    await client.stop_stream(channel="D1", ts="1.1")

    assert [m for m, _ in calls] == ["chat.stopStream", "chat.stopStream"]
    assert calls[0][1]["blocks"] == blocks
    assert all("chunks" not in payload for _, payload in calls)
    assert "blocks" not in calls[1][1]


# ── Request encoding ──────────────────────────────────────────────────────────


def _captured_requests(monkeypatch, response: dict) -> list[httpx.Request]:
    """Intercept at the transport so the ENCODING is visible, not just the payload."""
    seen: list[httpx.Request] = []

    async def _send(self, request: httpx.Request, **kwargs: object) -> httpx.Response:
        await request.aread()
        seen.append(request)
        return httpx.Response(200, json=response, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _send)
    return seen


@pytest.mark.asyncio
async def test_users_info_is_form_encoded(monkeypatch) -> None:
    """Regression: users.info IGNORES a JSON body and then reports the resulting
    absence of `user` as `user_not_found` — so a real user looked missing and the
    App Home greeting silently lost its time of day. Verified against live Slack:
    the same token and id succeed form-encoded and fail as JSON."""
    seen = _captured_requests(monkeypatch, {"ok": True, "user": {"tz_offset": -25200}})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]

    assert await client.get_user_tz_offset(user_id="U123") == -25200

    assert len(seen) == 1
    assert seen[0].url.path.endswith("/users.info")
    assert seen[0].headers["content-type"] == "application/x-www-form-urlencoded"
    assert seen[0].content == b"user=U123"


@pytest.mark.asyncio
async def test_block_kit_methods_stay_json_encoded(monkeypatch) -> None:
    """The form path is opt-in: views.publish carries nested blocks, which only
    survive as JSON."""
    seen = _captured_requests(monkeypatch, {"ok": True})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]
    view = {"type": "home", "blocks": [{"type": "divider"}]}

    await client.publish_home_view(user_id="U123", view=view)

    assert seen[0].headers["content-type"] == "application/json; charset=utf-8"
    assert json.loads(seen[0].content)["view"] == view


@pytest.mark.parametrize(
    ("payload", "expected_keys"),
    [
        ({"view": {"type": "home"}}, "view"),
        ({"blocks": [{"type": "divider"}]}, "blocks"),
        ({"user": None}, "user"),
        ({"b": [1], "a": {"x": 1}}, "a, b"),
    ],
    ids=["nested_dict", "list", "none", "reports_every_offender"],
)
@pytest.mark.asyncio
async def test_a_nested_form_payload_is_rejected(monkeypatch, payload, expected_keys) -> None:
    """url-encoding corrupts nested values SILENTLY — httpx str()s a dict into
    Python repr (single-quoted, so not valid JSON) and flattens a list into
    repeated values, dropping the wrapper. Slack then reports a puzzling
    data-level error far from the cause, so this must not reach the network."""
    seen = _captured_requests(monkeypatch, {"ok": True})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]

    with pytest.raises(SlackApiError) as exc:
        await client._post("users.info", payload, form=True)

    assert exc.value.error == f"form_payload_not_flat: {expected_keys}"
    assert not seen, "a malformed form payload must not be sent"


@pytest.mark.asyncio
async def test_a_flat_form_payload_passes_the_guard(monkeypatch) -> None:
    """Slack renders booleans and numbers fine url-encoded, so the guard must
    not be narrower than it needs to be."""
    seen = _captured_requests(monkeypatch, {"ok": True})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]

    await client._post("users.info", {"user": "U123", "count": 3, "flag": True}, form=True)

    assert seen[0].content == b"user=U123&count=3&flag=true"


@pytest.mark.asyncio
async def test_get_user_email_reads_profile_email(monkeypatch) -> None:
    seen = _captured_requests(monkeypatch, {"ok": True, "user": {"profile": {"email": "a@example.com"}}})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]

    assert await client.get_user_email(user_id="U123") == "a@example.com"
    assert seen[0].headers["content-type"] == "application/x-www-form-urlencoded"


@pytest.mark.asyncio
async def test_get_user_email_none_without_scope(monkeypatch) -> None:
    """Without users:read.email Slack omits the field; the link check must fail closed."""
    _captured_requests(monkeypatch, {"ok": True, "user": {"profile": {}}})
    client = SlackClient(Settings(**_NO_ENV_FILE))  # type: ignore[arg-type]

    assert await client.get_user_email(user_id="U123") is None
