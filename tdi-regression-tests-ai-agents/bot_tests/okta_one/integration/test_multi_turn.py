"""Multi-turn conversation tests — data-driven from testdata/multi_turn.csv."""

import pytest

from bot_tests.okta_one.testdata import load_multi_turn_groups

_GROUPS = load_multi_turn_groups("multi_turn")


@pytest.mark.integration
@pytest.mark.parametrize(
    "group_id",
    list(_GROUPS.keys()),
    ids=list(_GROUPS.keys()),
)
def test_multi_turn(client, report_ctx, group_id):
    """Run a multi-turn conversation and assert on the final turn."""
    turns = _GROUPS[group_id]
    last_turn = turns[-1]
    xfail_reason = last_turn.get("xfail_reason", "").strip()

    tid = client.create_thread()

    # Send all turns; only assert on the last one
    for turn_row in turns:
        result = client.send_message(tid, turn_row["question"])

    report_ctx(
        {**result, "_thread_id": tid},
        question=" → ".join(f"T{t['turn']}: \"{t['question']}\"" for t in turns),
    )

    # Mark xfail after capturing data so the report still shows the question/answer
    if xfail_reason:
        pytest.xfail(xfail_reason)

    answer = result.get("final_answer", "").lower()
    if not answer:
        try:
            interrupt_value = result.get("__interrupt__", [])[0].get("value", {})
            answer = interrupt_value.get("prompt", "").lower() or interrupt_value.get("question", "").lower()
        except IndexError:
            pass

    assert answer, f"[{group_id}] Empty response"

    # Check expected keywords
    keywords = [kw.strip() for kw in (last_turn.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{group_id}] None of {keywords} found in: {answer[:200]}"

    # Check should_not_contain
    banned = last_turn.get("should_not_contain", "").strip().lower()
    if banned:
        assert banned not in answer, \
            f"[{group_id}] Found banned text '{banned}' in: {answer[:200]}"
