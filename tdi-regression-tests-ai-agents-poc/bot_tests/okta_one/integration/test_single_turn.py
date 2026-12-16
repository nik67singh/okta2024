"""Single-turn Q&A tests — data-driven from testdata/single_turn.csv."""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("single_turn")


@pytest.mark.integration
@pytest.mark.parametrize(
    "row",
    _ROWS,
    ids=[r["id"] for r in _ROWS],
)
def test_single_turn(client, report_ctx, row):
    """Send a question and verify the answer contains expected keywords."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    answer = result.get("final_answer", "").lower()
    assert answer, f"[{row['id']}] Empty response for: {row['question']}"

    keywords = [kw.strip() for kw in row["expected_keywords"].split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{row['id']}] None of {keywords} found in: {answer[:200]}"
