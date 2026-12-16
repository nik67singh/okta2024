"""Fixtures for openevals tests.

Loads the CSV dataset from testdata/<env>/ and exposes rows as a fixture
so each test function receives one (input, expected_output, reference) tuple.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest


def _load_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [row for row in csv.DictReader(fh) if any(row.values())]


@pytest.fixture(scope="session")
def eval_dataset(test_env: str) -> list[dict[str, str]]:
    csv_path = Path(__file__).parent / "testdata" / test_env / "sample_questions.csv"
    if not csv_path.exists():
        pytest.skip(f"Eval dataset not found: {csv_path}")
    rows = _load_csv(csv_path)
    if not rows:
        pytest.skip("Eval dataset is empty.")
    return rows
