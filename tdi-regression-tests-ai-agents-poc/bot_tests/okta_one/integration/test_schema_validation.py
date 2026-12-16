"""Response schema tests — data-driven from testdata/schema_validation.csv."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from bot_tests.okta_one.testdata import load

_ROWS = load("schema_validation")

_SCHEMA = json.loads(
    (Path(__file__).parent.parent / "testdata" / "response_schema.json").read_text()
)
_VALIDATOR = Draft7Validator(_SCHEMA)


@pytest.mark.integration
@pytest.mark.parametrize(
    "row",
    _ROWS,
    ids=[r["id"] for r in _ROWS],
)
def test_schema(client, report_ctx, row):
    """Send a question and verify the response matches response_schema.json."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])

    errors = sorted(_VALIDATOR.iter_errors(result), key=lambda e: list(e.absolute_path))
    assert not errors, "Schema violations:\n" + "\n".join(
        f"  [{'.'.join(str(p) for p in e.absolute_path) or '<root>'}] {e.message}"
        for e in errors
    )

    assert result.get("final_answer", "") or result.get("__interrupt__", []), \
        "No response returned"

    # Cross-field checks that JSON Schema cannot express.
    messages = result["messages"]
    assert messages[0]["content"] == row["question"], (
        f"human message content does not match question — "
        f"got: {messages[0]['content']!r}"
    )
    assert len(messages) == 1 or messages[1]["content"] == result["final_answer"], (
        f"ai message content does not match final_answer — "
        f"message: {messages[1]['content']!r}, "
        f"final_answer: {result['final_answer']!r}"
    )
