"""Tests for GET /api/eval/experiments/{session_id}/download (BTGAI-3313 Slice 7).

eval_experiment_download calls eval_experiment_detailed_results internally rather than
re-deriving its row shape, so these tests mock THAT call (not LangSmith/the DB underneath it)
— the download can never drift from what /detailed-results itself returns, so testing the CSV
encoding in isolation from the data-fetching is the right boundary.

Three things carry the weight:

* **the response is a real file download**, not a JSON body wearing a CSV content-type —
  StreamingResponse + Content-Disposition: attachment, the pattern this codebase had none of
  before this endpoint.
* **column order is stable and explicit** — _DOWNLOAD_CSV_COLUMNS, not whatever order a raw
  dict happens to iterate in, so a future field added to detailed-results doesn't silently
  reorder every export.
* **nested values (lists/dicts) are JSON-encoded, not stringified naively** — str(list) and
  str(None) are both technically strings but neither is what you want in a spreadsheet cell.
"""
import csv
import io
import uuid
from unittest.mock import AsyncMock, patch

import eval_routes


async def _read_body(response) -> str:
    """StreamingResponse.body_iterator is an async generator (FastAPI wraps whatever
    iterable eval_experiment_download passed), so consuming it needs `async for`, not a
    plain sync loop/join."""
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk.encode() if isinstance(chunk, str) else chunk)
    return b"".join(chunks).decode()


def _detailed_result(runs):
    return {"session_id": "s-1", "total_runs": len(runs), "eval_type": "routing_quality", "runs": runs}


async def test_response_is_a_csv_attachment():
    with patch.object(
        eval_routes, "eval_experiment_detailed_results",
        new=AsyncMock(return_value=_detailed_result([])),
    ):
        response = await eval_routes.eval_experiment_download(str(uuid.uuid4()))

    assert response.media_type == "text/csv"
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert ".csv" in response.headers["Content-Disposition"]


async def test_header_row_matches_the_declared_column_order():
    with patch.object(
        eval_routes, "eval_experiment_detailed_results",
        new=AsyncMock(return_value=_detailed_result([])),
    ):
        response = await eval_routes.eval_experiment_download(str(uuid.uuid4()))

    body = await _read_body(response)
    header = next(csv.reader(io.StringIO(body)))
    assert header == eval_routes._DOWNLOAD_CSV_COLUMNS


async def test_a_row_is_encoded_in_column_order_with_json_for_nested_values():
    row = {
        "question": "What is the policy?",
        "expected_skill": "legal",
        "routed_skill": "legal",
        "match": True,
        "correctness_score": 0.9,
        "hallucination_score": 0.1,
        "unsupported_claim_count": 0,
        "agent_answer": "See policy doc.",
        "reference_answer": "See policy doc.",
        "correctness_reason": "matches",
        "hallucination_reason": "",
        "relevance_score": None,
        "specificity_score": None,
        "format_compliance_score": None,
        "hitl_turn": 0,
        "hitl_interrupted": False,
        "turn2_hitl_type": "",
        "followup_message": "",
        "error": None,
        "routed_skills": ["legal", "legal-escalation"],
        "citations": [{"uri": "https://x", "title": "Policy"}],
        "run_id": "run-1",
        "start_time": "t1",
        "end_time": "t2",
    }

    with patch.object(
        eval_routes, "eval_experiment_detailed_results",
        new=AsyncMock(return_value=_detailed_result([row])),
    ):
        response = await eval_routes.eval_experiment_download(str(uuid.uuid4()))

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    header, data_row = rows[0], rows[1]
    as_dict = dict(zip(header, data_row))

    assert as_dict["question"] == "What is the policy?"
    assert as_dict["match"] == "True"
    # Lists are JSON, not Python repr — ["legal", "legal-escalation"] not "['legal', ...]"
    assert as_dict["routed_skills"] == '["legal", "legal-escalation"]'
    assert as_dict["citations"] == '[{"uri": "https://x", "title": "Policy"}]'
    # None becomes an empty cell, not the literal string "None"
    assert as_dict["relevance_score"] == ""
    assert as_dict["error"] == ""


def test_csv_cell_json_encodes_lists_and_dicts():
    assert eval_routes._csv_cell(["a", "b"]) == '["a", "b"]'
    assert eval_routes._csv_cell({"k": "v"}) == '{"k": "v"}'


def test_csv_cell_renders_none_as_empty_string_not_the_word_none():
    assert eval_routes._csv_cell(None) == ""


def test_csv_cell_stringifies_scalars_plainly():
    assert eval_routes._csv_cell(True) == "True"
    assert eval_routes._csv_cell(0.9123) == "0.9123"
    assert eval_routes._csv_cell("hello") == "hello"


def test_csv_cell_escapes_formula_trigger_characters():
    """CSV/formula injection (CWE-1236, flagged in review): a cell beginning with =/+/-/@
    is interpreted as a formula by Excel/Sheets on open. question/agent_answer/error are all
    dataset- or LLM-authored text with no guarantee against this — e.g. an agent answer that
    legitimately starts "-5% discount applies" would otherwise be read as a formula."""
    assert eval_routes._csv_cell("=SUM(A1:A10)") == "'=SUM(A1:A10)"
    assert eval_routes._csv_cell("+1234567890") == "'+1234567890"
    assert eval_routes._csv_cell("-5% discount applies") == "'-5% discount applies"
    assert eval_routes._csv_cell("@mention") == "'@mention"


def test_csv_cell_does_not_escape_ordinary_text():
    assert eval_routes._csv_cell("What is the policy on PTO?") == "What is the policy on PTO?"
    assert eval_routes._csv_cell("legal-escalation") == "legal-escalation"


def test_csv_cell_escapes_a_json_encoded_list_that_starts_with_a_trigger_char():
    """The escaping check runs on the FINAL rendered text, after JSON-encoding — a list/dict
    value is only "safe" if its rendered form doesn't happen to start with a trigger char too."""
    # A JSON list always starts with "[", never a trigger char, but confirm the check still
    # composes correctly with the JSON-encoding step rather than running before it.
    result = eval_routes._csv_cell(["=1+1"])
    assert result == '["=1+1"]'  # the outer text starts with "[", not "=" -- not escaped
    assert not result.startswith("'")


async def test_download_passes_limit_through_to_detailed_results():
    detailed_mock = AsyncMock(return_value=_detailed_result([]))
    with patch.object(eval_routes, "eval_experiment_detailed_results", new=detailed_mock):
        await eval_routes.eval_experiment_download(str(uuid.uuid4()), limit=250)

    detailed_mock.assert_called_once()
    _, kwargs = detailed_mock.call_args
    assert kwargs["limit"] == 250
