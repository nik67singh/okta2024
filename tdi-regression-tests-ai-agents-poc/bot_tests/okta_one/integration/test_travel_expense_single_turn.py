"""Travel & Expense single-turn tests — data-driven from testdata/travel_expense_single_turn.csv.

Cases extracted from Expensepert production Q&A data (positive feedback, high confidence).
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("travel_expense_single_turn")


@pytest.mark.integration
@pytest.mark.parametrize(
    "row",
    _ROWS,
    ids=[r["id"] for r in _ROWS],
)
def test_travel_expense_single_turn(client, report_ctx, row):
    """Verify the agent returns correct T&E knowledge."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    answer = result.get("final_answer", "").lower()
    if not answer:
        try:
            interrupt_value = result.get("__interrupt__", [])[0].get("value", {})
            answer = interrupt_value.get("prompt", "").lower() or interrupt_value.get("question", "").lower()
        except IndexError:
            pass
    assert answer, f"[{row['id']}] Empty response for: {row['question']}"

    keywords = [kw.strip() for kw in row["expected_keywords"].split(",") if kw.strip()]
    if keywords:
        assert any(kw.lower() in answer for kw in keywords), \
            f"[{row['id']}] None of {keywords} found in: {answer[:200]}"
