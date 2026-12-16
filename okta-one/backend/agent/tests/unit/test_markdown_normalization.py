"""Tests for deterministic markdown cleanup (large headers, emoji, emoticons)."""

import pytest

from agent_core.utils.text import EMPTY_ANSWER_FALLBACK, normalize_markdown


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("# Title\nbody", "#### Title\nbody"),
        ("##### Small", "##### Small"),
        ("Done ✅ 🎉 all set", "Done all set"),
        ("Thanks :) see https://x.com/a:)", "Thanks see https://x.com/a:)"),
        ("```\n# keep\n😀\n```", "```\n# keep\n😀\n```"),
        ("use `# not header 😀`", "use `# not header 😀`"),
        ("", ""),
    ],
)
def test_normalize_markdown(raw: str, expected: str) -> None:
    assert normalize_markdown(raw) == expected


def test_idempotent() -> None:
    once = normalize_markdown("# Hi 😀\n\n\n\ntext :)")
    assert normalize_markdown(once) == once


def test_longer_fence_can_contain_shorter_fence() -> None:
    raw = "````\n```\n# keep 😀\n```\n# also code 😀\n````"
    assert normalize_markdown(raw) == raw


def test_unclosed_fence_is_code_through_end() -> None:
    raw = "Intro 😀\n```python\n# comment 😀\nprint(1)"
    assert normalize_markdown(raw) == "Intro\n```python\n# comment 😀\nprint(1)"


def test_tilde_fence_not_closed_by_backticks() -> None:
    raw = "~~~\n# keep 😀\n```\n# still code\n~~~\n# Real 😀"
    assert normalize_markdown(raw) == "~~~\n# keep 😀\n```\n# still code\n~~~\n#### Real"


@pytest.mark.parametrize("raw", ["✅", ":)", " 🎉 🎉 ", "✅\n\n:)"])
def test_emoji_only_answer_is_never_empty(raw: str) -> None:
    result = normalize_markdown(raw)
    assert result == EMPTY_ANSWER_FALLBACK
    assert normalize_markdown(result) == result


def test_whitespace_only_input_is_unchanged_contract() -> None:
    assert normalize_markdown("") == ""


def test_hard_line_break_and_indented_code_survive_without_emoji() -> None:
    raw = "line one  \nline two\n\n    indented   code\n\n\n\nend"
    assert normalize_markdown(raw) == raw


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("a ✅ b", "a b"),                 # mid-line: one space remains
        ("a✅b", "ab"),                    # glued: no space invented
        ("done ✅", "done"),               # trailing: gap removed
        ("✅ done", "done"),               # leading: gap removed
        ("hi  ✅  there", "hi there"),     # only the gap around the emoji collapses
        ("a ✅ 🎉 b", "a b"),              # emoji run is one gap
        ("one\n✅\ntwo", "one\ntwo"),       # emoji-only line is dropped
        ("- item ✅\n- next", "- item\n- next"),
        ("keep  break  \nnext 😀  \nx", "keep  break  \nnext\nx"),
        ("  indented ✅ text", "  indented text"),
    ],
)
def test_whitespace_repaired_only_around_removed_emoji(raw: str, expected: str) -> None:
    assert normalize_markdown(raw) == expected
