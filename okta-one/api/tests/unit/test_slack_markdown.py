"""Unit tests for app.services.slack_markdown.markdown_to_slack_blocks."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.services.slack_markdown import (
    _MAX_BLOCKS,
    _SECTION_TEXT_LIMIT,
    escape_mrkdwn,
    markdown_to_slack_blocks,
    safe_slack_url,
)


def _section_text(blocks: list[dict], index: int = 0) -> str:
    return blocks[index]["text"]["text"]


# ---------------------------------------------------------------------------
# Empty / plain input
# ---------------------------------------------------------------------------


def test_empty_string_returns_no_blocks() -> None:
    assert markdown_to_slack_blocks("") == []


def test_whitespace_only_returns_no_blocks() -> None:
    assert markdown_to_slack_blocks("   \n  ") == []


def test_plain_text_becomes_one_section() -> None:
    blocks = markdown_to_slack_blocks("plain text, no markdown")
    assert len(blocks) == 1
    assert blocks[0] == {
        "type": "section",
        "text": {"type": "mrkdwn", "text": "plain text, no markdown"},
        "expand": True,
    }


# ---------------------------------------------------------------------------
# Inline formatting
# ---------------------------------------------------------------------------


def test_bold_converts_double_to_single_asterisk() -> None:
    assert _section_text(markdown_to_slack_blocks("**bold**")) == "*bold*"


def test_italic_converts_to_underscore() -> None:
    assert _section_text(markdown_to_slack_blocks("*italic*")) == "_italic_"


def test_underscore_italic_stays_underscore() -> None:
    assert _section_text(markdown_to_slack_blocks("_italic_")) == "_italic_"


def test_strikethrough_converts_double_to_single_tilde() -> None:
    assert _section_text(markdown_to_slack_blocks("~~gone~~")) == "~gone~"


def test_inline_code_is_unchanged() -> None:
    assert _section_text(markdown_to_slack_blocks("`code`")) == "`code`"


@pytest.mark.parametrize(
    ("markdown", "trusted", "expected"),
    [
        # Untrusted host: the destination is always visible next to the label.
        ("[label](https://example.com)", None, "<https://example.com/|label (example.com)>"),
        ("[](https://example.com)", None, "<https://example.com/|example.com>"),
        # A label claiming another host does not hide the real one.
        ("[okta.com](https://evil.io/p)", None, "<https://evil.io/p|okta.com (evil.io)>"),
        ("[https://okta.com/x](https://evil.io)", None, "<https://evil.io/|https://okta.com/x (evil.io)>"),
        # Trusted hosts (exact, or a "*." subtree) render label-only.
        ("[docs](https://docs.atko.ai/x)", None, "<https://docs.atko.ai/x|docs>"),
        ("[case](https://okta.service-now.com/c)", None, "<https://okta.service-now.com/c|case>"),
        ("[chat](https://okta.slack.com/archives/C1)", None, "<https://okta.slack.com/archives/C1|chat>"),
        ("[hub](https://okta.app.simpplr.com/home)", None, "<https://okta.app.simpplr.com/home|hub>"),
        # An exact entry does not trust its own subdomains, and "*.atko.ai" does not trust the bare apex.
        ("[x](https://a.okta.slack.com)", None, "<https://a.okta.slack.com/|x (a.okta.slack.com)>"),
        ("[docs](https://atko.ai)", None, "<https://atko.ai/|docs (atko.ai)>"),
        # Lookalikes of a "*." entry are not trusted (dot-boundary matching).
        ("[x](https://atko.ai.evil.io)", None, "<https://atko.ai.evil.io/|x (atko.ai.evil.io)>"),
        ("[x](https://evil-atko.ai)", None, "<https://evil-atko.ai/|x (evil-atko.ai)>"),
        # Okta org domains are multi-tenant (anyone can register a tenant), so they are not trusted.
        ("[docs](https://docs.okta.com/x)", None, "<https://docs.okta.com/x|docs (docs.okta.com)>"),
        # Credentials in a URL are never legitimate (a classic "okta.com@evil.io" disguise), so it is not a link.
        ("[x](https://okta.com@evil.io/p)", None, "x"),
        # A homograph host never matches a trusted host (markdown-it punycodes it first).
        ("[x](https://\u043ekta.com)", None, "<https://xn--kta-red.com/|x (xn--kta-red.com)>"),
        # A plain entry is exact: it does not trust subdomains.
        ("[docs](https://docs.atko.ai/x)", ["atko.ai"], "<https://docs.atko.ai/x|docs (docs.atko.ai)>"),
    ],
)
def test_link_converts_to_angle_bracket_pipe_form_and_never_hides_its_host(
    monkeypatch: pytest.MonkeyPatch, markdown: str, trusted: list[str] | None, expected: str
) -> None:
    if trusted is not None:
        monkeypatch.setattr(get_settings(), "slack_trusted_link_hosts", trusted)
    assert _section_text(markdown_to_slack_blocks(markdown)) == expected


def test_bold_and_link_combine_in_one_line() -> None:
    out = _section_text(markdown_to_slack_blocks("**Case Number:** see [here](https://x.com)"))
    assert out == "*Case Number:* see <https://x.com/|here (x.com)>"


# ---------------------------------------------------------------------------
# Headers — no mrkdwn heading syntax, so collapsed to bold
# ---------------------------------------------------------------------------


def test_h1_becomes_bold() -> None:
    assert _section_text(markdown_to_slack_blocks("# Title")) == "*Title*"


def test_h2_becomes_bold() -> None:
    assert _section_text(markdown_to_slack_blocks("## Subtitle")) == "*Subtitle*"


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------


def test_bullet_list_uses_bullet_marker() -> None:
    out = _section_text(markdown_to_slack_blocks("- one\n- two"))
    assert out == "• one\n• two"


def test_ordered_list_keeps_numbers() -> None:
    out = _section_text(markdown_to_slack_blocks("1. one\n2. two"))
    assert out == "1. one\n2. two"


def test_nested_bullet_list_is_indented() -> None:
    out = _section_text(markdown_to_slack_blocks("- top\n  - nested"))
    assert out == "• top\n  • nested"


# ---------------------------------------------------------------------------
# Blockquote
# ---------------------------------------------------------------------------


def test_blockquote_prefixes_every_line() -> None:
    out = _section_text(markdown_to_slack_blocks("> line one\n> line two"))
    assert out == "> line one\n> line two"


def test_blockquote_with_a_bullet_list_renders_the_items_not_blank_lines() -> None:
    """A list nested inside a blockquote is valid GFM — must render each
    item (bulleted, same as a top-level list), not drop it as empty."""
    out = _section_text(markdown_to_slack_blocks("> - item 1\n> - item 2"))
    assert out == "> • item 1\n> • item 2"


def test_blockquote_with_an_ordered_list_keeps_numbers() -> None:
    out = _section_text(markdown_to_slack_blocks("> 1. first\n> 2. second"))
    assert out == "> 1. first\n> 2. second"


def test_blockquote_mixing_a_paragraph_and_a_list_renders_both() -> None:
    out = _section_text(markdown_to_slack_blocks("> intro line\n>\n> - item 1\n> - item 2"))
    assert "> intro line" in out
    assert "> • item 1" in out
    assert "> • item 2" in out


def test_blockquote_with_a_heading_renders_it_bold_not_blank() -> None:
    out = _section_text(markdown_to_slack_blocks("> # Heading\n> more text"))
    assert out == "> *Heading*\n> more text"


def test_blockquote_with_a_code_fence_renders_it_not_blank() -> None:
    out = _section_text(markdown_to_slack_blocks("> ```\n> code line\n> ```"))
    assert out == "> ```\n> code line\n> ```"


def test_blockquote_with_a_nested_blockquote_renders_it_not_blank() -> None:
    out = _section_text(markdown_to_slack_blocks("> outer\n> > inner"))
    assert out == "> outer\n> > inner"


def test_blockquote_with_a_table_renders_it_as_text_not_blank() -> None:
    """Slack mrkdwn cannot nest a real fields-grid block inside quoted text,
    so a table inside a blockquote collapses to its ASCII-fence text form —
    the same fallback a non-2-column table gets at the top level — rather
    than vanishing."""
    out = _section_text(markdown_to_slack_blocks("> | A | B |\n> |---|---|\n> | 1 | 2 |"))
    assert "A" in out and "1" in out
    assert out.startswith("> ```")


def test_blockquote_with_a_rule_renders_a_separator_not_blank() -> None:
    """Slack mrkdwn has no divider-inside-quoted-text equivalent, so a rule
    nested in a blockquote renders as a plain text separator instead of the
    dedicated ``divider`` block it gets at the top level. ``***`` (not
    ``---``) to avoid the setext-heading-underline ambiguity ``---`` has
    directly under a preceding text line, same as at the top level."""
    out = _section_text(markdown_to_slack_blocks("> above\n>\n> ***\n>\n> below"))
    assert "> ---" in out
    assert "> above" in out and "> below" in out


# ---------------------------------------------------------------------------
# Code blocks
# ---------------------------------------------------------------------------


def test_fenced_code_block_drops_language_tag() -> None:
    out = _section_text(markdown_to_slack_blocks("```python\nx = 1\n```"))
    assert out == "```\nx = 1\n```"


# ---------------------------------------------------------------------------
# Horizontal rule -> divider block
# ---------------------------------------------------------------------------


def test_hr_becomes_divider_block() -> None:
    blocks = markdown_to_slack_blocks("above\n\n---\n\nbelow")
    assert {"type": "divider"} in blocks


# ---------------------------------------------------------------------------
# Tables — 2 columns -> fields, else -> ASCII fallback
# ---------------------------------------------------------------------------


def test_two_column_table_becomes_fields_section() -> None:
    text = "| Field | Details |\n|---|---|\n| Case Number | CS0172040 |\n| Category | Expense |"
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) == 1
    fields = blocks[0]["fields"]
    assert fields == [
        {"type": "mrkdwn", "text": "*Case Number*\nCS0172040"},
        {"type": "mrkdwn", "text": "*Category*\nExpense"},
    ]


def test_two_column_table_does_not_double_bold_a_bold_cell() -> None:
    """A cell the model already wrote as **bold** must not become **bold**
    again once the label-bolding convention is applied."""
    text = "| Field | Details |\n|---|---|\n| **Case Number** | CS0172040 |"
    blocks = markdown_to_slack_blocks(text)
    assert blocks[0]["fields"][0]["text"] == "*Case Number*\nCS0172040"


def test_two_column_table_over_ten_rows_splits_into_multiple_sections() -> None:
    rows = "\n".join(f"| Field{i} | Value{i} |" for i in range(15))
    text = f"| Field | Details |\n|---|---|\n{rows}"
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) == 2
    assert len(blocks[0]["fields"]) == 10
    assert len(blocks[1]["fields"]) == 5


def test_three_column_table_falls_back_to_ascii_fence() -> None:
    text = "| A | B | C |\n|---|---|---|\n| 1 | 2 | 3 |"
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) == 1
    out = blocks[0]["text"]["text"]
    assert out.startswith("```\n")
    assert out.endswith("\n```")
    assert "A" in out and "1" in out


def test_table_link_in_cell_is_converted() -> None:
    text = "| Field | Details |\n|---|---|\n| Portal | [view](https://x.com) |"
    blocks = markdown_to_slack_blocks(text)
    assert blocks[0]["fields"][0]["text"] == "*Portal*\n<https://x.com/|view (x.com)>"


# ---------------------------------------------------------------------------
# Block merging — consecutive text-like blocks join into one section
# ---------------------------------------------------------------------------


def test_two_paragraphs_merge_into_one_section() -> None:
    blocks = markdown_to_slack_blocks("first paragraph\n\nsecond paragraph")
    assert len(blocks) == 1
    assert blocks[0]["text"]["text"] == "first paragraph\n\nsecond paragraph"


def test_table_splits_the_surrounding_text_into_separate_sections() -> None:
    text = "before\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nafter"
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) == 3
    assert blocks[0]["text"]["text"] == "before"
    assert "fields" in blocks[1]
    assert blocks[2]["text"]["text"] == "after"


# ---------------------------------------------------------------------------
# Limits — 3000-char section split, block-count cap
# ---------------------------------------------------------------------------


def test_long_text_is_split_under_the_section_char_limit() -> None:
    paras = [("word " * 200) for _ in range(20)]
    text = "\n\n".join(paras)
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) > 1
    for block in blocks:
        assert len(block["text"]["text"]) <= _SECTION_TEXT_LIMIT


def test_split_never_breaks_mid_paragraph() -> None:
    paras = [f"paragraph {i} " + ("x" * 100) for i in range(40)]
    text = "\n\n".join(paras)
    blocks = markdown_to_slack_blocks(text)
    rejoined = "\n\n".join(b["text"]["text"] for b in blocks)
    for para in paras:
        assert para in rejoined


def test_excessive_block_count_is_truncated() -> None:
    text = "\n\n".join(f"| A{i} | B{i} |\n|---|---|\n| x | y |" for i in range(60))
    blocks = markdown_to_slack_blocks(text)
    assert len(blocks) <= _MAX_BLOCKS
    assert blocks[-1]["type"] == "context"


def test_single_oversized_paragraph_is_split_not_truncated() -> None:
    """A single paragraph (no internal \\n\\n) longer than the 3000-char
    section limit must be hard-split into multiple blocks, not silently cut
    off — the paragraph-boundary pass alone can't split it (it never sees a
    boundary inside one paragraph), so a second length-based pass is needed."""
    oversized_word = "x" * 5000
    blocks = markdown_to_slack_blocks(oversized_word)
    assert len(blocks) > 1
    for block in blocks:
        assert len(block["text"]["text"]) <= _SECTION_TEXT_LIMIT
    rejoined = "".join(b["text"]["text"] for b in blocks)
    assert rejoined == oversized_word


def test_oversized_paragraph_among_normal_ones_is_not_truncated() -> None:
    """The same bug, but with the oversized paragraph not alone — confirms
    the fix doesn't only work when it's the very first/only paragraph."""
    text = "intro\n\n" + ("y" * 4000) + "\n\noutro"
    blocks = markdown_to_slack_blocks(text)
    rejoined = "".join(b["text"]["text"] for b in blocks)
    assert "y" * 4000 in rejoined
    assert "outro" in rejoined


# ---------------------------------------------------------------------------
# Defensive fallback
# ---------------------------------------------------------------------------


def test_malformed_input_does_not_raise() -> None:
    # Degenerate/unbalanced markdown must never raise up into the reply pipeline.
    markdown_to_slack_blocks("**unterminated bold [broken link(")


# ---------------------------------------------------------------------------
# Untrusted model output — Slack control syntax must render as literal text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    ["<!channel>", "<!subteam^S123>", "<@U0EVIL>", "<#C123>", "<https://evil.example|Okta login>"],
)
def test_slack_control_syntax_is_escaped_in_every_text_context(payload: str) -> None:
    """One payload per control form, rendered in each place model text can land."""
    contexts = [
        f"before {payload} after",
        f"# {payload}",
        f"- {payload}",
        f"> {payload}",
        f"`{payload}`",
        f"| a | b |\n|---|---|\n| {payload} | x |",
        f"![{payload}](https://x.com/a.png)",
        f"```\n{payload} ``` still code\n```",
    ]
    for md in contexts:
        rendered = str(markdown_to_slack_blocks(md))
        assert payload not in rendered, md
    # A "```" inside a fence must not close it early.
    assert _section_text(markdown_to_slack_blocks(contexts[-1])).count("```") == 2


def test_escape_mrkdwn_escapes_ampersand_first() -> None:
    assert escape_mrkdwn("a & <b> &lt;") == "a &amp; &lt;b&gt; &amp;lt;"


def test_unsafe_link_degrades_to_its_label() -> None:
    # The scheme policy itself is table-tested on ``safe_slack_url`` below.
    assert _section_text(markdown_to_slack_blocks("[click](javascript:alert(1))")) == "[click](javascript:alert(1))"


def test_link_cannot_inject_slack_markup_through_url_or_label() -> None:
    out = _section_text(markdown_to_slack_blocks("[<!channel>](https://x.com/p|q>r)"))
    assert out.count("<") == 1 and out.count(">") == 1
    assert out.startswith("<https://x.com/") and out.endswith("|&lt;!channel&gt; (x.com)>")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://example.com/a?b=1", "https://example.com/a?b=1"),
        ("http://example.com", "http://example.com/"),
        (" https://example.com ", "https://example.com/"),
        ("https://x.com/a|b", "https://x.com/a%7Cb"),
        ("javascript:alert(1)", None),
        ("JaVaScRiPt:alert(1)", None),
        ("//evil.com", None),
        ("/relative", None),
        ("https://", None),
        ("https://exa mple.com", None),
        ("https://x.com/a\u2028b", None),  # line separator
        ("https://x.com/a\u2029b", None),  # paragraph separator
        ("https://x.com/a\u00a0b", None),  # NBSP
        ("https://x.com/a\x85b", None),  # NEL
        ("https://x.com/a\ufeffb", None),  # BOM: whitespace in JS \s, not in Python \s
        ("https://x.com/\n", "https://x.com/"),
        ("https://evil.example\\@okta.com/reset", "https://evil.example/@okta.com/reset"),  # parser differential: urlsplit sees okta.com, WHATWG sees evil.example
        ("https://x.com/a\\b", "https://x.com/a/b"),  # WHATWG treats a backslash as a slash
        ("http://0x7f.1/", "http://127.0.0.1/"),  # IPv4 shorthand is canonicalised, so the host shown is real
        ("https://EXAMPLE.com:443/A", "https://example.com/A"),  # host case and default port
        ("https://exa\uff0ecom/", "https://exa.com/"),  # fullwidth dot is a dot to WHATWG
        ("https://\u043ekta.com/", "https://xn--kta-red.com/"),  # homograph host is emitted in punycode
        ("https://user@x.com", None),
        ("https://okta.com:pw@evil.io", None),
        ("https://:pw@x.com", None),  # password only
        ("", None),
    ],
)
def test_safe_slack_url(raw: str | None, expected: str | None) -> None:
    link = safe_slack_url(raw, "L")
    # ``expected`` is the sanitized URL wrapped in the link; the host suffix is covered by
    # the link-conversion table above.
    assert link is None if expected is None else (link or "").startswith(f"<{expected}|L")


def test_conversion_failure_fallback_is_escaped(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(_nodes: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.slack_markdown._render_nodes", _boom)
    out = _section_text(markdown_to_slack_blocks("<!channel> & <@U1>"))
    assert out == "&lt;!channel&gt; &amp; &lt;@U1&gt;"


def test_hard_split_never_cuts_through_an_escaped_entity() -> None:
    text = "<" * (_SECTION_TEXT_LIMIT * 2)
    blocks = markdown_to_slack_blocks(text)
    texts = [b["text"]["text"] for b in blocks if b["type"] == "section"]
    assert len(texts) > 1
    for t in texts:
        assert len(t) <= _SECTION_TEXT_LIMIT
        assert t.replace("&lt;", "") == ""
