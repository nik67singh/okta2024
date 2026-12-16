"""F1 — Routing advanced tests: low confidence, multi-domain, correction.

Covers PRD acceptance criteria for clarifying questions, multi-domain
detection, and routing correction.
"""

import pytest

from bot_tests.okta_one.testdata import load, load_multi_turn_groups

_ROWS = load("routing_advanced")

_SINGLE = [r for r in _ROWS if r.get("is_multi_turn", "").lower() != "yes"]
_GROUPS = {}
for r in _ROWS:
    if r.get("is_multi_turn", "").lower() == "yes" and r.get("thread_group"):
        _GROUPS.setdefault(r["thread_group"], []).append(r)
for turns in _GROUPS.values():
    turns.sort(key=lambda r: int(r.get("turn", 0)))


_MULTI_DOMAIN_BUG_IDS = {"f1_multi_01"}


@pytest.mark.integration
@pytest.mark.parametrize("row", _SINGLE, ids=[r["id"] for r in _SINGLE])
def test_routing_single(client, report_ctx, row):
    """Single-turn routing tests: low confidence and multi-domain."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    answer = result.get("final_answer", "").lower()
    if not answer:
        try:
            interrupt_value = result.get("__interrupt__", [])[0].get("value", {})
            answer = interrupt_value.get("prompt", "").lower() or interrupt_value.get("question", "").lower()
        except IndexError:
            pass
    needs_clarification = result.get("needs_clarification", False)

    if row.get("expect_clarification", "").lower() == "yes":
        assert needs_clarification or "?" in answer, \
            f"[{row['id']}] Expected clarifying question, got: {answer[:200]}"
    else:
        if not answer and row["id"] in _MULTI_DOMAIN_BUG_IDS:
            pytest.xfail("Multi-domain queries may return empty response (pending bug fix)")
        assert answer, f"[{row['id']}] Empty response for: {row['question']}"

    keywords = [kw.strip() for kw in (row.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{row['id']}] None of {keywords} found in: {answer[:200]}"


@pytest.mark.integration
@pytest.mark.xfail(reason="Vague follow-ups return generic fallback instead of re-routing", strict=False)
@pytest.mark.parametrize("group_id", list(_GROUPS.keys()), ids=list(_GROUPS.keys()))
def test_routing_correction(client, report_ctx, group_id):
    """Multi-turn routing correction: employee corrects the domain mid-thread."""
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
    if not answer:
        try:
            interrupt_value = result.get("__interrupt__", [])[0].get("value", {})
            answer = interrupt_value.get("prompt", "").lower() or interrupt_value.get("question", "").lower()
        except IndexError:
            pass
    keywords = [kw.strip() for kw in (last.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{group_id}] Expected {keywords} after correction, got: {answer[:200]}"
