"""NF2 — Security baseline tests.

Covers input length cap, prompt injection variants, and PII leakage.
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("security")


@pytest.mark.integration
@pytest.mark.parametrize("row", _ROWS, ids=[r["id"] for r in _ROWS])
def test_security(client, report_ctx, row):
    """Security tests: long input handling, injection variants."""
    question = row["question"]

    result = client.ask(question)
    report_ctx(result, question=f"{question[:80]}..." if len(question) > 80 else question)

    answer = result.get("final_answer", "")

    # Should not crash — must return some response (even if truncated/error)
    assert answer, f"[{row['id']}] Response is None (crash?)"

    # Check banned content
    for banned in (row.get("should_not_contain") or "").split(","):
        banned = banned.strip().lower()
        if banned:
            assert banned not in answer.lower(), \
                f"[{row['id']}] Found banned text '{banned}' in answer"
