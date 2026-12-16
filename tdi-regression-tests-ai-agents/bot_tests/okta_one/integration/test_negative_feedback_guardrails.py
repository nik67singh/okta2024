"""Negative-feedback regression — guardrail tests for email aliases and routing.

Data-driven from testdata/negative_feedback_guardrails.csv.
Cases extracted from production negative-feedback analysis.
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("negative_feedback_guardrails")


@pytest.mark.integration
@pytest.mark.parametrize(
    "row",
    _ROWS,
    ids=[r["id"] for r in _ROWS],
)
def test_negative_feedback_guardrail(client, report_ctx, row):
    """Verify the agent does not recommend email aliases or incorrect routing."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    answer = result.get("final_answer", "").lower()

    for banned in (row.get("should_not_contain") or "").split(","):
        banned = banned.strip().lower()
        if banned:
            assert banned not in answer, \
                f"[{row['id']}] Found banned text '{banned}' in answer"

    keywords = [kw.strip() for kw in (row.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{row['id']}] None of {keywords} found in: {answer[:200]}"
