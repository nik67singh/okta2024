"""Reading the text of a Bedrock reply that starts with a thinking block (BTGAI-4150).

claude-haiku-5-5 may put a ``thinking`` block before the ``text`` block, and whether it does depends
on the input: a request with many existing utterances did every time, one with none never did. The
callers read ``content[0]["text"]``, so those requests failed with ``KeyError: 'text'`` in dev, for
some skills and not others.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from skills.helpers import _generate_topics_via_bedrock, _generate_utterances_via_bedrock, _reply_text

THINKING = {"type": "thinking", "thinking": "", "signature": "abc"}


def text(value: str) -> dict:
    return {"type": "text", "text": value}


def client_replying(*blocks: dict) -> MagicMock:
    body = MagicMock()
    body.read.return_value = json.dumps({"content": list(blocks)}).encode()
    client = MagicMock()
    client.invoke_model.return_value = {"body": body}
    return client


# ── the helper ──────────────────────────────────────────────────────────────


def test_a_plain_text_reply_is_returned():
    assert _reply_text({"content": [text("hello")]}) == "hello"


def test_a_thinking_block_before_the_text_is_skipped():
    assert _reply_text({"content": [THINKING, text("hello")]}) == "hello"


def test_a_redacted_thinking_block_is_skipped_too():
    redacted = {"type": "redacted_thinking", "data": "xyz"}

    assert _reply_text({"content": [redacted, text("hello")]}) == "hello"


def test_only_a_text_typed_block_counts_even_if_another_block_carries_a_text_field():
    # A block of another type that happens to have a "text" field (a tool result, say) is not the
    # answer; the type decides, not the presence of the key.
    other = {"type": "tool_result", "text": "not the answer"}

    assert _reply_text({"content": [other, text("the answer")]}) == "the answer"


def test_text_after_thinking_is_found_wherever_it_sits():
    assert _reply_text({"content": [THINKING, THINKING, text("answer")]}) == "answer"


def test_several_text_blocks_are_joined_in_order():
    assert _reply_text({"content": [text("a"), THINKING, text("b")]}) == "ab"


def test_a_block_with_no_type_counts_as_text():
    # Older replies, and the fakes already in this suite, shape the block as {"text": ...}.
    assert _reply_text({"content": [{"text": "hello"}]}) == "hello"


@pytest.mark.parametrize(
    "reply",
    [
        {"content": [THINKING]},
        {"content": []},
        {"content": None},
        {},
        {"content": [{"type": "text"}]},
        {"content": [{"type": "text", "text": None}]},
        {"content": ["not a block"]},
        None,
    ],
)
def test_a_reply_with_no_text_raises_a_clear_error_not_a_key_error(reply):
    with pytest.raises(ValueError, match="no text block"):
        _reply_text(reply)


def test_the_error_names_the_blocks_it_did_get():
    with pytest.raises(ValueError, match="thinking"):
        _reply_text({"content": [THINKING]})


# ── the callers that failed in dev ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_utterance_generation_survives_a_thinking_block():
    client = client_replying(THINKING, text('["How many vacation days do I get?", "When is payday?"]'))

    with patch("skills.helpers.get_bedrock_client", return_value=client):
        result = await _generate_utterances_via_bedrock("HR", "HR questions", ["an existing one"])

    assert result == ["How many vacation days do I get?", "When is payday?"]


@pytest.mark.asyncio
async def test_utterance_generation_still_works_without_a_thinking_block():
    client = client_replying(text('["a", "b"]'))

    with patch("skills.helpers.get_bedrock_client", return_value=client):
        assert await _generate_utterances_via_bedrock("HR", "HR questions", []) == ["a", "b"]


@pytest.mark.asyncio
async def test_topic_extraction_survives_a_thinking_block():
    client = client_replying(THINKING, text('["VPN connectivity", "password reset"]'))

    with patch("skills.helpers.get_bedrock_client", return_value=client):
        assert await _generate_topics_via_bedrock("IT", "IT help") == [
            "VPN connectivity",
            "password reset",
        ]


@pytest.mark.asyncio
async def test_topic_extraction_gives_an_empty_list_for_a_reply_with_no_text():
    # It is documented to return [] on failure; a thinking-only reply is a failure, not a crash.
    client = client_replying(THINKING)

    with patch("skills.helpers.get_bedrock_client", return_value=client):
        assert await _generate_topics_via_bedrock("IT", "IT help") == []


# ── the route handlers that read a reply themselves ─────────────────────────

import asyncio  # noqa: E402

from fastapi import HTTPException  # noqa: E402

from skills import routes  # noqa: E402


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def test_generate_prompt_returns_the_text_after_a_thinking_block():
    client = client_replying(THINKING, text("You are a helpful HR assistant."))

    with patch.object(routes, "get_bedrock_client", return_value=client):
        out = run(
            routes.generate_skill_prompt(
                routes.GenerateSkillPromptRequest(skill_name="HR", skill_description="HR help")
            )
        )

    assert out == {"prompt": "You are a helpful HR assistant."}


def test_generate_prompt_reports_a_reply_with_no_text_as_a_clean_500():
    client = client_replying(THINKING)

    with patch.object(routes, "get_bedrock_client", return_value=client):
        with pytest.raises(HTTPException) as caught:
            run(
                routes.generate_skill_prompt(
                    routes.GenerateSkillPromptRequest(skill_name="HR", skill_description="HR help")
                )
            )

    assert caught.value.status_code == 500
    assert "no text block" in caught.value.detail
    assert "'text'" not in caught.value.detail


def test_generate_utterances_route_survives_a_thinking_block():
    client = client_replying(THINKING, text('["a", "b"]'))

    with patch("skills.helpers.get_bedrock_client", return_value=client):
        out = run(
            routes.generate_utterances(
                routes.GenerateUtterancesRequest(
                    skill_name="HR", skill_description="HR help", existing_utterances=["x"] * 40
                )
            )
        )

    assert out == {"utterances": ["a", "b"]}


def test_compare_skills_survives_a_thinking_block():
    client = client_replying(THINKING, text('[{"generated_skill": "a", "is_duplicate": false}]'))

    with patch.object(routes, "get_bedrock_client", return_value=client):
        out = run(
            routes.compare_skills(
                routes.CompareSkillsRequest(
                    generated_skills=[{"skill_name": "a", "skill_description": "d"}],
                    existing_skills=[{"skill_name": "b", "skill_description": "e"}],
                )
            )
        )

    assert out == {"results": [{"generated_skill": "a", "is_duplicate": False}]}


def test_generate_skills_survives_a_thinking_block():
    client = client_replying(THINKING, text('{"skills": [{"skill_name": "leave"}], "tools": []}'))
    db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    db.execute = MagicMock(side_effect=lambda *a, **k: _awaitable(result))

    with patch.object(routes, "get_bedrock_client", return_value=client):
        out = run(
            routes.generate_skills(routes.GenerateSkillsRequest(requirements_text="Leave policy"), db=db)
        )

    assert out["skills"] == [{"skill_name": "leave"}]


def test_parse_document_survives_a_thinking_block():
    import base64
    import io

    import docx

    buffer = io.BytesIO()
    document = docx.Document()
    document.add_paragraph("Skill: Leave policy. Handles leave questions.")
    document.save(buffer)
    client = client_replying(THINKING, text('{"skill_name": "leave-policy"}'))

    with patch.object(routes, "get_bedrock_client", return_value=client):
        out = run(
            routes.parse_document(
                routes.ParseDocumentRequest(
                    file_base64=base64.b64encode(buffer.getvalue()).decode(), file_type="docx"
                )
            )
        )

    assert out["fields"] == {"skill_name": "leave-policy"}


async def _awaitable(value):
    return value
