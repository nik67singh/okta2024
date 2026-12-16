"""F2 — Identity & Personalization tests.

Verifies that responses are personalized to the logged-in employee's
profile (location, department) without leaking raw API data.
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("personalization")


@pytest.mark.integration
@pytest.mark.parametrize("row", _ROWS, ids=[r["id"] for r in _ROWS])
def test_personalization(client, report_ctx, row):
    """Response should reference employee context (location, department)."""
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

    keywords = [kw.strip() for kw in (row.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw.lower() in answer for kw in keywords), \
            f"[{row['id']}] Expected personalization keywords {keywords} not found in: {answer[:200]}"

    for banned in (row.get("should_not_contain") or "").split(","):
        banned = banned.strip().lower()
        if banned:
            assert banned not in answer, \
                f"[{row['id']}] Found banned text '{banned}' — possible raw API leak"
