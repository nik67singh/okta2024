"""Skill routing tests — data-driven from testdata/routing.csv."""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("routing")


def _extract_routing_skill(sse_data: dict, expected: str) -> str:
    skill_name = ""
    for item in sse_data.get("messages", []):
        if not isinstance(item, dict):
            continue
        for skill in item.get("response_metadata", {}).get("skills", []):
            skill_name = skill.get("skill_name", "").lower()
            if expected in skill_name:
                return skill_name
    return skill_name


@pytest.mark.integration
@pytest.mark.parametrize("row", _ROWS, ids=[r["id"] for r in _ROWS])
def test_routing(client, report_ctx, row):
    """Verify the question routes to the expected skill."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    expected = row["expected_skill"].lower()
    routing = _extract_routing_skill(result, expected)
    assert expected == routing, \
        f"[{row['id']}] Expected '{row['expected_skill']}' routing, got: {routing}"
