"""F5 — Escalation + ServiceNow ticket tests.

After 2-3 unresolved exchanges, the agent should proactively offer
to raise a ServiceNow ticket.
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("escalation")

_GROUPS: dict[str, list[dict]] = {}
for r in _ROWS:
    g = r.get("thread_group", "")
    if g:
        _GROUPS.setdefault(g, []).append(r)
for turns in _GROUPS.values():
    turns.sort(key=lambda r: int(r.get("turn", 0)))


@pytest.mark.integration
@pytest.mark.parametrize("group_id", list(_GROUPS.keys()), ids=list(_GROUPS.keys()))
def test_escalation_after_unresolved(client, report_ctx, group_id):
    """After repeated unresolved messages, agent should offer ServiceNow escalation."""
    turns = _GROUPS[group_id]
    tid = client.create_thread()

    for turn_row in turns:
        result = client.send_message(tid, turn_row["question"])

    last = turns[-1]
    report_ctx(
        {**result, "_thread_id": tid},
        question=" → ".join(f"T{t['turn']}: \"{t['question']}\"" for t in turns),
    )

    answer = result.get("final_answer", "").lower()
    keywords = [kw.strip() for kw in (last.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{group_id}] Expected escalation offer with {keywords}, got: {answer[:300]}"
