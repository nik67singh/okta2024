"""Tests for GET /api/eval/datasets/{dataset_id}/questions/download (BTGAI-3316).

Distinct from test_eval_download.py's /experiments/{id}/download (which exports one
experiment's per-question RESULTS): this endpoint exports a dataset's raw QUESTION set,
independent of any experiment having run. _fetch_all_dataset_examples is mocked (not
LangSmith/httpx underneath it) — same boundary choice as the results-download test file,
so this can never drift from what /questions itself would return.

Five things carry the weight:

* **input extraction matches how eval_upload_dataset actually writes examples** —
  inputs["messages"] = [{"role": "user", "content": ...}], never a flat "input"/"question"
  key. A naive flat-key lookup would match "messages" itself and JSON-serialize the raw
  message list into the cell instead of extracting the question text — a real bug caught by
  review, since a downloaded-then-reuploaded CSV would silently store the JSON blob as the
  question. Extraction here mirrors _run_single_example's own (messages[0]'s content first,
  falling back to question/input for examples written some other way).
* **output extraction matches the upload format's alternate keys** — expected_answer (what
  eval_upload_dataset actually writes) plus the other alternates, checked in the same
  priority order.
* **metadata columns are a stable, sorted union across all rows**, not whatever the first
  row happens to have — a dataset's rows can carry different metadata keys.
* **formula-injection escaping is shared with the results download** — _csv_cell is reused,
  not re-implemented, so this can't silently regress independently of that endpoint.
* **LangSmith configuration and dataset_id are both validated** before any fetch, matching
  its sibling /questions endpoint — a missing-config 500 and an invalid-UUID 400, not an
  unhandled httpx error from a relative URL.
"""
import csv
import io
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

import eval_routes

DATASET_ID = str(uuid.uuid4())


def _configured():
    return patch.multiple(
        eval_routes, LANGCHAIN_API_KEY="test-key", LANGSMITH_ENDPOINT="https://example.com"
    )


async def _read_body(response) -> str:
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk.encode() if isinstance(chunk, str) else chunk)
    return b"".join(chunks).decode()


def _example(*, id_="ex-1", question="", expected_answer="", metadata=None):
    """An example shaped exactly as eval_upload_dataset writes it — inputs carries a
    messages list, never a flat "input"/"question" key; outputs carries expected_answer."""
    return {
        "id": id_,
        "inputs": {"messages": [{"role": "user", "content": question}]},
        "outputs": {"expected_answer": expected_answer},
        "metadata": metadata or {},
    }


async def test_response_is_a_csv_attachment():
    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=[])):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    assert response.media_type == "text/csv"
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert "questions" in response.headers["Content-Disposition"]


async def test_rejects_a_non_uuid_dataset_id():
    with _configured():
        with pytest.raises(HTTPException) as exc_info:
            await eval_routes.eval_dataset_questions_download("not-a-uuid")

    assert exc_info.value.status_code == 400


async def test_rejects_when_langsmith_is_not_configured():
    """Matches the sibling /questions endpoint's guard — without this, an unset
    LANGSMITH_ENDPOINT makes _ls_url produce a relative URL and httpx raise an internal
    client error instead of the API's documented 500."""
    with patch.multiple(eval_routes, LANGCHAIN_API_KEY=None, LANGSMITH_ENDPOINT=None):
        with pytest.raises(HTTPException) as exc_info:
            await eval_routes.eval_dataset_questions_download(DATASET_ID)

    assert exc_info.value.status_code == 500


async def test_extracts_question_text_from_the_messages_list_not_the_raw_list():
    """The core regression: eval_upload_dataset always writes inputs["messages"], so the
    downloaded "input" cell must be the message's content string, not a JSON-serialized
    dump of the messages list itself."""
    example = _example(question="What is the policy?", expected_answer="See doc.")

    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=[example])):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    as_dict = dict(zip(rows[0], rows[1]))

    assert as_dict["input"] == "What is the policy?"
    assert as_dict["expected_output"] == "See doc."


async def test_falls_back_to_a_flat_question_key_when_there_are_no_messages():
    """Examples not written via eval_upload_dataset (e.g. created directly against
    LangSmith) may use a flat "question" or "input" key instead of "messages" — the
    extraction must still resolve those, matching _run_single_example's own fallback."""
    example = {
        "id": "ex-1",
        "inputs": {"question": "What is the policy?"},
        "outputs": {"expected_answer": "See doc."},
        "metadata": {},
    }

    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=[example])):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    as_dict = dict(zip(rows[0], rows[1]))
    assert as_dict["input"] == "What is the policy?"


async def test_metadata_columns_are_a_sorted_union_across_all_rows():
    """Row 1 has 'topic', row 2 has 'difficulty' -- both columns must appear for both rows,
    with the missing value rendered as an empty cell, not a crash or a dropped column."""
    examples = [
        _example(id_="ex-1", question="q1", metadata={"topic": "billing"}),
        _example(id_="ex-2", question="q2", metadata={"difficulty": "hard"}),
    ]

    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=examples)):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    header = rows[0]

    assert header == ["id", "input", "expected_output", "difficulty", "topic"]
    row1 = dict(zip(header, rows[1]))
    row2 = dict(zip(header, rows[2]))
    assert row1["topic"] == "billing"
    assert row1["difficulty"] == ""
    assert row2["difficulty"] == "hard"
    assert row2["topic"] == ""


async def test_a_dataset_with_no_examples_downloads_a_header_only_csv():
    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=[])):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    assert rows == [["id", "input", "expected_output"]]


async def test_formula_injection_escaping_is_shared_with_the_results_download():
    """_csv_cell is reused, not reimplemented -- a question starting with '=' must be
    escaped exactly as it would be in the experiment-results download."""
    example = _example(question="=SUM(A1:A10)", expected_answer="-5% off")

    with _configured(), patch.object(eval_routes, "_fetch_all_dataset_examples", new=AsyncMock(return_value=[example])):
        response = await eval_routes.eval_dataset_questions_download(DATASET_ID)

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    as_dict = dict(zip(rows[0], rows[1]))
    # The leading apostrophe is a spreadsheet "force text" convention Excel/Sheets strip on
    # open -- csv.reader has no concept of that, so the raw cell text still carries it here.
    assert as_dict["input"] == "'=SUM(A1:A10)"
    assert as_dict["expected_output"] == "'-5% off"


def test_flatten_question_row_extracts_message_content_not_the_raw_list():
    row = eval_routes._flatten_question_row(
        {
            "id": "ex-1",
            "inputs": {"messages": [{"role": "user", "content": "q"}]},
            "outputs": {"expected_answer": "a"},
            "metadata": {"topic": "x"},
        }
    )
    assert row == {"id": "ex-1", "input": "q", "expected_output": "a", "topic": "x"}


def test_flatten_question_row_handles_a_non_dict_message_entry():
    """messages[0] isn't guaranteed to be a dict -- _run_single_example's own fallback
    (str(messages[0])) is mirrored here rather than assuming dict shape and crashing."""
    row = eval_routes._flatten_question_row(
        {"id": "ex-1", "inputs": {"messages": ["raw string message"]}, "outputs": {}, "metadata": {}}
    )
    assert row["input"] == "raw string message"
