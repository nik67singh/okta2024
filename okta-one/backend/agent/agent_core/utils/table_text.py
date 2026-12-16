"""
Rebuild flattened table rows from retrieved chunks as Markdown tables.

The knowledge index stores table data one row per line, as
``[section] | Label: value | Label: value``, where each label is the column
name. Read as plain text, a row whose cells are empty (``–``) invites the model
to drop those cells and line the remaining values up by position, pairing
values from the wrong columns. Rendering the rows as a real table keeps every
value under its own header and every empty cell in place.
"""
from typing import Optional

import re

from agent_core.utils.text import _map_outside_code

# Marker written for an empty cell, so a blank never reads as a missing column.
EMPTY_CELL = "—"
_EMPTY_VALUES = frozenset({"", "-", "–", "—"})

_ROW_RE = re.compile(r"^\[([^\[\]]+)\] \| (.+)$")
_CELL_SEPARATOR = " | "

# A run needs at least this many consecutive matching rows to count as a table;
# a lone line is as likely to be prose that happens to contain pipes.
_MIN_ROWS = 2


def _parse_row(line: str) -> Optional[tuple[str, tuple[str, ...], list[str]]]:
    """Return ``(prefix, labels, values)`` for a flattened row, else ``None``.

    Every cell must be ``Label: value`` (splitting on the first ``": "``) with a
    non-empty, unique label, so ordinary prose and other pipe-separated text are
    never treated as a row.
    """
    match = _ROW_RE.match(line.rstrip("\r"))
    if not match:
        return None
    prefix, rest = match.groups()
    cells = rest.split(_CELL_SEPARATOR)
    if len(cells) < 2:
        return None

    labels: list[str] = []
    values: list[str] = []
    for cell in cells:
        label, sep, value = cell.partition(": ")
        if not sep and cell.endswith(":"):
            label, value = cell[:-1], ""
        elif not sep:
            return None
        label = label.strip()
        if not label or label in labels:
            return None
        labels.append(label)
        values.append(value)
    return prefix, tuple(labels), values


def _cell(value: str) -> str:
    value = value.strip()
    if value in _EMPTY_VALUES:
        return EMPTY_CELL
    return value.replace("|", "\\|")


def _render_table(prefix: str, labels: tuple[str, ...], rows: list[list[str]]) -> list[str]:
    header = "| " + " | ".join(label.replace("|", "\\|") for label in labels) + " |"
    delimiter = "| " + " | ".join("---" for _ in labels) + " |"
    body = ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return [prefix, "", header, delimiter, *body]


def _convert_chunk(chunk: str, _bol: bool, _eol: bool) -> str:
    lines = chunk.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        first = _parse_row(lines[i])
        if first is None:
            out.append(lines[i])
            i += 1
            continue

        prefix, labels, values = first
        rows = [values]
        j = i + 1
        while j < len(lines):
            nxt = _parse_row(lines[j])
            if nxt is None or nxt[0] != prefix or nxt[1] != labels:
                break
            rows.append(nxt[2])
            j += 1

        if len(rows) < _MIN_ROWS:
            out.append(lines[i])
            i += 1
            continue

        # Blank lines on both sides keep neighbouring prose out of the table.
        if out and out[-1].strip():
            out.append("")
        out.extend(_render_table(prefix, labels, rows))
        if j < len(lines) and lines[j].strip():
            out.append("")
        i = j
    return "\n".join(out)


def flattened_rows_to_markdown(text: str) -> str:
    """Rewrite runs of flattened table rows in ``text`` as Markdown tables.

    A run is two or more consecutive lines that share the same ``[section]``
    prefix and the same ordered labels. Text that does not match, including
    fenced code, is returned unchanged, so the function is a no-op on anything
    that is not in this format. Idempotent.
    """
    if not text or _CELL_SEPARATOR not in text or "[" not in text:
        return text
    return _map_outside_code(text, _convert_chunk, inline=False)
