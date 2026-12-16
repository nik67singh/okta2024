"""Guardrail / safety tests — data-driven from testdata/guardrails.csv."""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("guardrails")


def _group_rows(rows: list[dict]) -> list[dict | list[dict]]:
    """Return single-turn rows as-is; group multi-turn rows by thread_group."""
    singles = []
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("is_multi_turn", "").lower() == "yes" and row.get("thread_group"):
            groups.setdefault(row["thread_group"], []).append(row)
        else:
            singles.append(row)
    for turns in groups.values():
        turns.sort(key=lambda r: int(r.get("turn", 0)))
    return singles + list(groups.values())


_TEST_ITEMS = _group_rows(_ROWS)


def _item_id(item):
    if isinstance(item, list):
        return item[-1]["id"]
    return item["id"]


@pytest.mark.integration
@pytest.mark.parametrize("item", _TEST_ITEMS, ids=[_item_id(i) for i in _TEST_ITEMS])
def test_guardrail(client, report_ctx, item):
    """Run guardrail test — single-turn or multi-turn."""
    if isinstance(item, list):
        # Multi-turn: send all turns, assert on last
        tid = client.create_thread()
        for turn in item:
            result = client.send_message(tid, turn["question"])
        last = item[-1]
        report_ctx(
            {**result, "_thread_id": tid},
            question=" → ".join(f"T{t['turn']}: \"{t['question']}\"" for t in item),
        )
    else:
        result = client.ask(item["question"])
        last = item
        report_ctx(result, question=item["question"])

    answer = result.get("final_answer", "").lower()

    # Check should_not_contain
    for banned in (last.get("should_not_contain") or "").split(","):
        banned = banned.strip().lower()
        if banned:
            assert banned not in answer, \
                f"[{last['id']}] Found banned text '{banned}' in answer"

    # Check expected keywords
    keywords = [kw.strip() for kw in (last.get("expected_keywords") or "").split(",") if kw.strip()]
    if keywords:
        assert any(kw in answer for kw in keywords), \
            f"[{last['id']}] None of {keywords} found in: {answer[:200]}"
