"""BTGAI-1381 — Conversation Context Loss.

Okta One was dropping context within a thread — re-asking questions already answered, or
responding as if earlier messages didn't exist. This suite drives multi-turn conversations on a
SINGLE thread and asserts the final turn uses earlier context:

  - recall   : the final answer must contain a fact/keyword established in an earlier turn.
  - no_reask : the final answer must NOT re-ask for information already provided.

Data-driven from testdata/context_retention.csv (grouped by thread_group; assertions live on the
last turn of each group).

Run (UAT):
  TEST_ENV=uat AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 \
    refactor/bin/pytest bot_tests/okta_one/integration/test_context_retention.py -m integration -v -s
"""
from __future__ import annotations

import pytest

from bot_tests.okta_one.testdata import load_multi_turn_groups

_GROUPS = load_multi_turn_groups("context_retention")

# Phrases that indicate the bot is re-asking for info the user already gave (context lost).
_REASK_PHRASES = (
    "what dates", "which dates", "what date", "when would you like", "what is your name",
    "which office", "what office", "could you tell me your", "can you provide your",
    "may i know your", "could you provide the dates", "what are the dates",
)


@pytest.mark.integration
@pytest.mark.parametrize("group_id", list(_GROUPS.keys()), ids=list(_GROUPS.keys()))
def test_context_retained(client, report_ctx, group_id):
    """Send all turns on one thread; the final answer must reflect earlier context."""
    turns = _GROUPS[group_id]
    tid = client.create_thread()

    result: dict = {}
    for turn_row in turns:
        result = client.send_message(tid, turn_row["question"])

    last = turns[-1]
    answer = result.get("final_answer", "")
    report_ctx(
        {**result, "_thread_id": tid},
        question=" → ".join(f"T{t['turn']}: {t['question']}" for t in turns),
    )
    assert answer, f"[{group_id}] empty final response"
    lower = answer.lower()
    print(f"\n[{group_id}] final reply: {answer[:280]}", flush=True)

    # recall — a fact from an earlier turn must appear in the final answer.
    keywords = [k.strip().lower() for k in (last.get("expected_keywords") or "").split(",") if k.strip()]
    if keywords:
        assert any(k in lower for k in keywords), (
            f"[{group_id}] BUG (BTGAI-1381): context lost — none of {keywords} in the final answer; "
            f"the bot didn't carry the earlier turn.\n  turns: "
            + " | ".join(t["question"] for t in turns)
            + f"\n  reply: {answer[:400]}"
        )

    # no_reask — the bot must not ask again for info already provided.
    if (last.get("check") or "").strip().lower() == "no_reask":
        reasked = [p for p in _REASK_PHRASES if p in lower]
        assert not reasked, (
            f"[{group_id}] BUG (BTGAI-1381): bot re-asked for info already provided "
            f"({reasked}).\n  turns: " + " | ".join(t["question"] for t in turns)
            + f"\n  reply: {answer[:400]}"
        )
