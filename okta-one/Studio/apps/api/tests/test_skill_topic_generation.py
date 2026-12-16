"""Tests for _generate_topics_via_bedrock's response parsing and _replace_topics'
generate-before-delete ordering.

Regression cover for two issues a PR review caught in the "parse by locating the
outermost JSON array" fix (skills/helpers.py):

* A greedy regex search for a bracketed span spans past the real array into any
  later bracket-shaped text (a markdown link, a bracketed aside), producing a
  string that is no longer valid JSON — `json.loads` then fails and the code fell
  back to a quoted-substring scan.
* That quoted-substring fallback can turn a malformed-but-clearly-empty response
  (e.g. an empty array followed by prose that happens to contain a quoted word)
  into a non-empty topic list. `_replace_topics` treats any non-empty result as a
  successful regeneration and deletes the skill's existing topic rows first, so
  this fallback could silently replace real topics with garbage.

The fix parses with `json.JSONDecoder.raw_decode` from each "[" in the response and
keeps the first one that decodes as a JSON list, with no substring-scanning fallback
at all: anything that isn't a valid, non-empty array returns [].
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from skills.helpers import _generate_topics_via_bedrock, _replace_topics


def _bedrock_response(text: str) -> MagicMock:
    """A get_bedrock_client().invoke_model() return value with `text` as the model's
    Claude-shaped completion body."""
    import json

    body = MagicMock()
    body.read.return_value = json.dumps({"content": [{"text": text}]}).encode()
    client = MagicMock()
    client.invoke_model.return_value = {"body": body}
    return client


_PARSING_CASES = [
    pytest.param('["a", "b"]', ["a", "b"], id="plain_array"),
    pytest.param('```json\n["a", "b"]\n```', ["a", "b"], id="fenced_array"),
    pytest.param('```JSON\n["a", "b"]\n```', ["a", "b"], id="uppercase_fence_label"),
    pytest.param('```python\n["a", "b"]\n```', ["a", "b"], id="wrong_language_label"),
    pytest.param(
        'Here are the topics:\n```json\n["a", "b"]\n```', ["a", "b"], id="preamble_before_fence"
    ),
    pytest.param(
        '```json\n["a", "b"]\n```\nHope that helps!', ["a", "b"], id="trailing_prose_after_fence"
    ),
    pytest.param(
        '["a topic", "b topic"] see the [docs](https://example.com/foo) for more',
        ["a topic", "b topic"],
        id="review_case_markdown_link_after_array",
    ),
    pytest.param(
        # A quoted word AFTER the array is the case that actually isolates the greedy-
        # match bug: the old `re.search(r"\[.*\]")` spans through to the second "]",
        # so json.loads fails on the whole span — and the old quoted-substring
        # fallback would ALSO wrongly include "appendix", masking the failure. Only a
        # non-greedy / raw_decode-based parse gets just the real array here.
        '["x", "y"] additional note [see "appendix"]',
        ["x", "y"],
        id="review_case_bracketed_aside_with_quoted_text_after_array",
    ),
    pytest.param(
        '[]\nNo topics found; see "documentation"',
        [],
        id="review_case_empty_array_followed_by_quoted_word",
    ),
    pytest.param("[]", [], id="empty_array_alone"),
    pytest.param(
        "The topics are VPN connectivity and remote access.", [], id="no_array_at_all"
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("raw,expected", _PARSING_CASES)
async def test_topic_parsing(raw, expected):
    with patch("skills.helpers.get_bedrock_client", return_value=_bedrock_response(raw)):
        result = await _generate_topics_via_bedrock("some-skill", "some description")
    assert result == expected


@pytest.mark.asyncio
async def test_malformed_response_never_looks_like_a_successful_regeneration():
    """The exact scenario the review flagged: a response that is technically 'an
    empty array plus prose containing a quote' must not be treated as a real topic
    list, because _replace_topics uses non-empty as its signal to delete first."""
    with patch("skills.helpers.get_bedrock_client",
               return_value=_bedrock_response('[]\nNo topics found; see "documentation"')):
        result = await _generate_topics_via_bedrock("some-skill", "some description")
    assert result == [], "a malformed/empty response must not fabricate a topic"


@pytest.mark.asyncio
async def test_replace_topics_keeps_existing_rows_when_generation_is_empty():
    """_replace_topics must not delete anything when the generator comes back empty
    — that's the "generate before delete" ordering the review's second concern
    depends on staying correct."""
    db = AsyncMock()
    with patch("skills.helpers._generate_topics_via_bedrock", AsyncMock(return_value=[])):
        await _replace_topics(db, "skill-id", "some-skill", "some description")
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_replace_topics_deletes_then_saves_when_generation_succeeds():
    db = AsyncMock()
    with patch("skills.helpers._generate_topics_via_bedrock",
               AsyncMock(return_value=["topic a", "topic b"])), \
         patch("skills.helpers._save_utterances", AsyncMock()) as save:
        await _replace_topics(db, "skill-id", "some-skill", "some description")
    db.execute.assert_called_once()  # the DELETE
    save.assert_called_once()
