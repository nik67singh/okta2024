"""F4 — Streaming + Visible Reasoning tests.

Verifies that intermediate streaming steps are in plain English
with no API method names, JSON, or technical jargon.
"""

import pytest

from bot_tests.okta_one.testdata import load

_ROWS = load("streaming")


def _extract_step_texts(result: dict) -> list[str]:
    """Extract all intermediate step texts from the SSE UI data."""
    texts = []
    for item in result.get("ui", []):
        if not isinstance(item, dict):
            continue
        for step in item.get("props", {}).get("steps", []):
            text = step.get("text", "")
            if text:
                texts.append(text)
    return texts


@pytest.mark.integration
@pytest.mark.parametrize("row", _ROWS, ids=[r["id"] for r in _ROWS])
def test_streaming_steps_plain_english(client, report_ctx, row):
    """Streaming steps should be plain English — no API jargon."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    steps = _extract_step_texts(result)
    assert steps, f"[{row['id']}] No streaming steps found in response"

    banned = [b.strip().lower() for b in row["banned_in_steps"].split(",") if b.strip()]
    for step_text in steps:
        for b in banned:
            assert b not in step_text.lower(), \
                f"[{row['id']}] Technical jargon '{b}' found in step: '{step_text}'"
