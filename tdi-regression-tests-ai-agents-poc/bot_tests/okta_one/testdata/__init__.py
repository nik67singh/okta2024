"""Test data loader for Okta One tests.

Reads CSV files from this directory and returns rows as dicts.
Multi-turn rows are grouped by ``thread_group``.
"""

from __future__ import annotations

import csv
from pathlib import Path

_DIR = Path(__file__).parent


def load(name: str) -> list[dict]:
    """Load ``<name>.csv`` and return rows as a list of dicts."""
    path = _DIR / f"{name}.csv"
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_multi_turn_groups(name: str = "multi_turn") -> dict[str, list[dict]]:
    """Load multi-turn CSV and group rows by ``thread_group``.

    Returns ``{thread_group: [row_turn1, row_turn2, ...]}`` sorted by turn.
    """
    rows = load(name)
    groups: dict[str, list[dict]] = {}
    for row in rows:
        group = row.get("thread_group", "")
        if group:
            groups.setdefault(group, []).append(row)
    for turns in groups.values():
        turns.sort(key=lambda r: int(r.get("turn", 0)))
    return groups
