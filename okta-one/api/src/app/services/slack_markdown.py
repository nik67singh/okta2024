"""Converts GFM (GitHub-flavored markdown) into Slack Block Kit blocks.

The agent writes replies in GFM — tables, ``**bold**``, ``[text](url)``
links, ``#`` headers — because that is what the web frontend's
``react-markdown`` + ``remark-gfm`` renderer expects. Slack's own markup
dialect (mrkdwn) has different bold/link syntax and no table syntax at all,
so posting GFM to Slack unconverted renders tables as literal pipe
characters. This module parses GFM with ``markdown-it-py`` and renders the
result as Slack blocks instead of a single unconverted string.

Data classification: Okta Restricted — operates on the same reply text that
carries employee-identifying conversation content.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from ada_url import URL
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode
from observability import get_logger

from app.services.slack_client import split_markdown

logger = get_logger(__name__)

_md = MarkdownIt("commonmark").enable(["table", "strikethrough"])

# Slack hard limits: a section's text field caps at 3000 chars, and Slack
# recommends staying well under its ~50-block-per-message ceiling.
_SECTION_TEXT_LIMIT = 3000
_MAX_BLOCKS = 40
_MAX_TABLE_FIELDS = 10

# Only web links may be clickable in a Slack reply — the same policy as the web UI's
# ``toSafeNavigationUrl``. Model output and retrieved content are untrusted, so any other
# scheme (``javascript:``, ``data:``, ``file:``...) is rendered as plain text instead.
_SAFE_URL_SCHEMES = frozenset({"http:", "https:"})
# Unicode categories never allowed inside a link URL: control (Cc, incl. NEL and DEL), format
# (Cf: zero-width space/joiner, BOM, word joiner) and every separator (Zs/Zl/Zp: NBSP, U+2028,
# U+3000...). A superset of the web policy's ``\s``, because Python's ``\s`` misses the
# invisible format characters (BOM is whitespace in JS, not in Python).
_UNSAFE_URL_CATEGORIES = frozenset({"Cc", "Cf", "Zs", "Zl", "Zp"})
# A hard split can land inside an escaped entity ("&am" | "p;"); matches that dangling start.
_PARTIAL_ENTITY_AT_END = re.compile(r"&[a-z]{0,3}$")
_MAX_ENTITY_LEN = 5  # "&amp;"


def escape_mrkdwn(text: str) -> str:
    """Escape the three characters Slack treats as control sequences, so
    untrusted text like ``<@U123>``, ``<!channel>`` or ``<https://x|y>`` renders
    literally instead of becoming a mention, broadcast or link.

    Slack has no backslash escape — HTML entities are the documented mechanism,
    and Slack decodes them for display without re-parsing the result as markup.
    Apply this to model- or user-derived text only, never to a finished string that
    also carries markup this service generated (``<url|label>``, ``<@U…>``).
    """
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def safe_slack_url(raw: str | None, label: str = "") -> str | None:
    """Return a Slack ``<url|text>`` link for ``raw``, or ``None`` if the URL is unsafe.

    Requires an absolute http(s) URL with a hostname and no control, invisible-format or
    whitespace characters (Unicode-aware). ``|``, ``<`` and ``>`` are percent-encoded because
    they are the link markup's own delimiters and would otherwise let a URL close it early.

    ``label`` must already be escaped mrkdwn. A link to a trusted host keeps its label alone;
    any other link shows its hostname after the label (or in place of an empty one), so model
    text cannot conceal where a link goes.
    """
    if not raw or not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value or any(unicodedata.category(ch) in _UNSAFE_URL_CATEGORIES for ch in value):
        return None
    # Slack and browsers read links with a WHATWG parser
    try:
        parsed = URL(value)
    except ValueError:
        return None
    hostname = parsed.hostname
    # Credentials in a link are never legitimate and are a phishing aid even when parsed correctly.
    if parsed.protocol not in _SAFE_URL_SCHEMES or not hostname or parsed.username or parsed.password:
        return None
    url = parsed.href.replace("|", "%7C").replace("<", "%3C").replace(">", "%3E")
    if is_trusted_link_host(hostname):
        return f"<{url}|{label}>"
    shown_host = escape_mrkdwn(hostname)
    return f"<{url}|{label} ({shown_host})>" if label.strip() else f"<{url}|{shown_host}>"


def is_trusted_link_host(host: str) -> bool:
    """True if ``host`` equals a trusted entry, or is a subdomain matched by a ``*.domain``
    entry. Both match on a dot boundary, so ``atko.ai.evil.io`` and ``evil-atko.ai`` do not
    match ``*.atko.ai``, and ``*.atko.ai`` does not match the bare ``atko.ai``."""
    from app.core.config import get_settings

    return any(
        host.endswith(entry[1:]) if entry.startswith("*.") else host == entry
        for entry in get_settings().slack_trusted_link_hosts
    )


def markdown_to_slack_blocks(text: str) -> list[dict[str, Any]]:
    """Parse GFM ``text`` and render it as Slack Block Kit blocks.

    Never raises — a malformed or pathological input falls back to a single
    plain-text section rather than breaking the reply pipeline, matching
    ``extract_answer_turn``'s own defensive posture elsewhere in this service.
    """
    if not text or not text.strip():
        return []
    try:
        tree = SyntaxTreeNode(_md.parse(text))
        blocks = _render_nodes(tree.children)
        return _enforce_limits(blocks) if blocks else []
    except Exception as exc:
        logger.warning("Markdown-to-Slack conversion failed — falling back to raw text", error=str(exc))
        # Escaped: this path skips the renderer, so it is the one place raw model text could
        # otherwise reach Slack as live markup.
        fallback = _trim_partial_entity(escape_mrkdwn(text)[:_SECTION_TEXT_LIMIT])
        return [{"type": "section", "text": {"type": "mrkdwn", "text": fallback}, "expand": True}]


def _render_nodes(nodes: list[SyntaxTreeNode]) -> list[dict[str, Any]]:
    """Walk top-level block nodes, merging consecutive text-like blocks into
    one ``section`` so a normal reply reads as one message, not one block
    per paragraph.

    ``table`` and ``hr`` are handled here rather than in
    ``_render_block_as_text`` because they get a dedicated Slack block (a
    fields grid, a divider) at this level — see that function for the
    collapsed-to-text version they fall back to when nested inside a
    blockquote, where Slack mrkdwn has no way to nest a real block.
    """
    blocks: list[dict[str, Any]] = []
    pending: list[str] = []

    def _flush() -> None:
        if pending:
            blocks.append(
                {"type": "section", "text": {"type": "mrkdwn", "text": "\n\n".join(pending)}, "expand": True}
            )
            pending.clear()

    for node in nodes:
        if node.type == "table":
            _flush()
            blocks.extend(_render_table(node))
        elif node.type == "hr":
            _flush()
            blocks.append({"type": "divider"})
        else:
            rendered = _render_block_as_text(node)
            if rendered:
                pending.append(rendered)

    _flush()
    return blocks


def _render_block_as_text(node: SyntaxTreeNode) -> str:
    """Render one block-level node as plain text.

    Shared by ``_render_nodes`` (for its text-like branches) and
    ``_render_blockquote`` (for everything nested inside a quote, where
    there is no way to nest a real Slack block — a divider, a fields-based
    table — so ``table``/``hr`` collapse to their text equivalents here
    instead of the dedicated block ``_render_nodes`` gives them at the top
    level). Covers every GFM block type that can legally appear inside a
    blockquote: a nested list, heading, code fence, table, rule, or another
    blockquote — not just a paragraph, so none of those silently vanish.
    """
    if node.type in ("code_block", "fence"):
        return _render_code_block(node)
    if node.type == "heading":
        return f"*{_render_inline_children(node)}*"
    if node.type == "paragraph":
        return _render_inline_children(node)
    if node.type in ("bullet_list", "ordered_list"):
        return _render_list(node)
    if node.type == "blockquote":
        return _render_blockquote(node)
    if node.type == "table":
        header_row = _table_section_first_row(node, "thead")
        header_cells = _row_cells(header_row) if header_row is not None else []
        body_rows = [_row_cells(row) for row in _table_body_rows(node)]
        return _render_table_as_text(header_cells, body_rows)
    if node.type == "hr":
        return "---"
    if node.type == "html_block":
        # Raw HTML has no meaning in Slack; show it as literal text instead of dropping it.
        return escape_mrkdwn(node.content.rstrip())
    # Unknown node type — best-effort render its inline text rather than
    # silently dropping content.
    return _render_inline_children(node)


def _render_code_block(node: SyntaxTreeNode) -> str:
    # Slack has no syntax-highlighting concept — the language info string is
    # dropped, the fence content is kept verbatim. Newlines around the fence
    # markers matter for Slack's own renderer to treat it as a block.
    # Escaped like any other text, and a "```" inside the content is defused so it cannot
    # close the fence early and leave the rest of the model's text rendering as live markup.
    content = escape_mrkdwn(node.content.rstrip()).replace("```", "\u02cb\u02cb\u02cb")
    return f"```\n{content}\n```"


def _render_blockquote(node: SyntaxTreeNode) -> str:
    """Render a blockquote's children as quoted text, via
    ``_render_block_as_text``
    """
    lines: list[str] = []
    for child in node.children:
        lines.extend(_render_block_as_text(child).split("\n"))
    return "\n".join(f"> {line}" for line in lines)


def _render_list(node: SyntaxTreeNode, *, depth: int = 0) -> str:
    ordered = node.type == "ordered_list"
    lines: list[str] = []
    indent = "  " * depth
    for i, item in enumerate(node.children, start=1):
        marker = f"{i}." if ordered else "•"
        item_lines: list[str] = []
        for child in item.children:
            if child.type == "paragraph":
                item_lines.append(_render_inline_children(child))
            elif child.type in ("bullet_list", "ordered_list"):
                item_lines.append(_render_list(child, depth=depth + 1))
        text = "\n".join(item_lines)
        lines.append(f"{indent}{marker} {text}")
    return "\n".join(lines)


def _render_table(node: SyntaxTreeNode) -> list[dict[str, Any]]:
    """Render a GFM table as Slack ``section``/``fields`` blocks.

    A 2-column table maps naturally onto Slack's ``fields`` grid — the only
    native Slack layout resembling a table. Anything else has no equivalent,
    so it falls back to a monospace fenced block, which stays legible and
    lossless even though it loses inline styling.
    """
    header_row = _table_section_first_row(node, "thead")
    header_cells = _row_cells(header_row) if header_row is not None else []
    body_rows = [_row_cells(row) for row in _table_body_rows(node)]

    if len(header_cells) != 2 or any(len(row) != 2 for row in body_rows):
        return [
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": _render_table_as_text(header_cells, body_rows)},
                "expand": True,
            }
        ]

    blocks: list[dict[str, Any]] = []
    for chunk_start in range(0, len(body_rows), _MAX_TABLE_FIELDS):
        chunk = body_rows[chunk_start : chunk_start + _MAX_TABLE_FIELDS]
        # The label column is bolded by convention (field name : value), unless
        # the cell's own markdown already applied emphasis — avoids double-
        # bolding a cell the model already wrote as "**Case Number**".
        fields = [
            {"type": "mrkdwn", "text": f"{_bold_if_plain(row[0])}\n{row[1]}"}
            for row in chunk
        ]
        blocks.append({"type": "section", "fields": fields})
    return blocks


def _bold_if_plain(label: str) -> str:
    return label if label.startswith("*") and label.endswith("*") else f"*{label}*"


def _table_body_rows(node: SyntaxTreeNode) -> list[SyntaxTreeNode]:
    for section in node.children:
        if section.type == "tbody":
            return list(section.children)
    return []


def _table_section_first_row(node: SyntaxTreeNode, section: str) -> SyntaxTreeNode | None:
    for child in node.children:
        if child.type == section and child.children:
            return child.children[0]
    return None


def _row_cells(row: SyntaxTreeNode) -> list[str]:
    return [_render_inline_children(cell.children[0]) if cell.children else "" for cell in row.children]


def _render_table_as_text(header: list[str], rows: list[list[str]]) -> str:
    """Fallback for tables that don't fit Slack's 2-column ``fields`` shape:
    a padded, left-aligned ASCII table inside a monospace fence."""
    all_rows = [header, *rows] if header else rows
    if not all_rows:
        return ""
    widths = [max(len(r[i]) for r in all_rows if i < len(r)) for i in range(max(len(r) for r in all_rows))]

    def _fmt(row: list[str]) -> str:
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))

    lines = [_fmt(header)] if header else []
    if header:
        lines.append("-|-".join("-" * w for w in widths))
    lines.extend(_fmt(r) for r in rows)
    return "```\n" + "\n".join(lines) + "\n```"


def _render_inline_children(node: SyntaxTreeNode) -> str:
    """Render an ``inline`` node's children (or a node that wraps one) as
    Slack mrkdwn text."""
    inline = node
    if node.type != "inline":
        inline = next((c for c in node.children if c.type == "inline"), None)
    if inline is None:
        return ""
    return "".join(_render_inline_node(c) for c in inline.children)


def _render_inline_node(node: SyntaxTreeNode) -> str:
    if node.type == "text":
        return escape_mrkdwn(node.content)
    if node.type == "code_inline":
        # A backtick inside the span would end it early; swap it for a lookalike.
        return f"`{escape_mrkdwn(node.content).replace('`', chr(0x02CB))}`"
    if node.type in ("softbreak", "hardbreak"):
        return "\n"
    if node.type == "strong":
        return f"*{''.join(_render_inline_node(c) for c in node.children)}*"
    if node.type == "em":
        return f"_{''.join(_render_inline_node(c) for c in node.children)}_"
    if node.type == "s":
        return f"~{''.join(_render_inline_node(c) for c in node.children)}~"
    if node.type == "link":
        # ``label`` is already escaped (it is built from text nodes). An unsafe or missing
        # URL degrades to the plain label, and an untrusted host is shown next to it.
        label = "".join(_render_inline_node(c) for c in node.children)
        return safe_slack_url(str(node.attrs.get("href", "") or ""), label) or label
    if node.type == "html_inline":
        # ``<!channel>``, ``<@U1>`` and friends reach here as "inline HTML". Escaped, they show
        # as the literal text the model wrote instead of silently vanishing.
        return escape_mrkdwn(node.content)
    if node.type == "image":
        return escape_mrkdwn(str(node.attrs.get("alt", "") or ""))
    # Unknown inline node — render its children's text rather than dropping it.
    return "".join(_render_inline_node(c) for c in node.children)


def _enforce_limits(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split any section text over Slack's 3000-char cap at a paragraph
    boundary, and cap the total block count."""
    out: list[dict[str, Any]] = []
    for block in blocks:
        if block.get("type") == "section" and "text" in block and len(block["text"]["text"]) > _SECTION_TEXT_LIMIT:
            out.extend(_split_section(block))
        else:
            out.append(block)
    if len(out) > _MAX_BLOCKS:
        logger.warning("Markdown-to-Slack conversion produced too many blocks — truncating", count=len(out))
        out = [
            *out[: _MAX_BLOCKS - 1],
            {"type": "context", "elements": [{"type": "mrkdwn", "text": "_(message truncated)_"}]},
        ]
    return out


def _split_section(block: dict[str, Any]) -> list[dict[str, Any]]:
    """Split a section's text at paragraph (``\\n\\n``) boundaries so each
    piece fits Slack's 3000-char section limit.

    A single paragraph (or fenced code block, since GFM renders those as one
    unbroken node with no internal ``\\n\\n``) that alone exceeds the limit
    is hard-split via ``split_markdown`` rather than truncated — the naive
    paragraph-boundary loop below treats an oversized first part as fitting
    (``current`` starts empty, so the "already over limit" guard never
    fires), so it must be re-split by length afterwards or everything past
    the first 3000 chars is silently lost.
    """
    text = block["text"]["text"]
    parts = text.split("\n\n")
    chunks: list[str] = []
    current = ""
    for part in parts:
        candidate = f"{current}\n\n{part}" if current else part
        if len(candidate) > _SECTION_TEXT_LIMIT and current:
            chunks.append(current)
            current = part
        else:
            current = candidate
    if current:
        chunks.append(current)

    final_chunks: list[str] = []
    for chunk in chunks:
        if len(chunk) > _SECTION_TEXT_LIMIT:
            final_chunks.extend(_hard_split(chunk))
        else:
            final_chunks.append(chunk)
    return [{"type": "section", "text": {"type": "mrkdwn", "text": chunk}, "expand": True} for chunk in final_chunks]


def _trim_partial_entity(text: str) -> str:
    """Drop an escaped entity (``&am``) left dangling by a cut at the end of ``text``."""
    match = _PARTIAL_ENTITY_AT_END.search(text)
    return text[: match.start()] if match else text


def _hard_split(chunk: str) -> list[str]:
    """``split_markdown`` at the section limit, without cutting through an escaped entity.

    A dangling ``&am`` / ``p;`` pair would show as stray characters, so the partial entity
    moves to the start of the next piece. The window is shortened by one entity's length so
    that carry-over cannot push a piece back over the limit.
    """
    pieces = split_markdown(chunk, limit=_SECTION_TEXT_LIMIT - _MAX_ENTITY_LEN)
    for i in range(len(pieces) - 1):
        match = _PARTIAL_ENTITY_AT_END.search(pieces[i])
        if match:
            pieces[i + 1] = pieces[i][match.start() :] + pieces[i + 1]
            pieces[i] = pieces[i][: match.start()]
    return pieces
