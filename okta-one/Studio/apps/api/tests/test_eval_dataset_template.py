"""Tests for GET /api/eval/datasets/template (BTGAI-3314).

Static content, no DB/LangSmith dependency — the one dataset-download endpoint with
nothing dynamic to fetch, so these call the handler directly with no mocking needed.

Two things carry the weight:

* **the response is a real CSV attachment**, matching the existing StreamingResponse +
  Content-Disposition pattern the results/questions downloads already established.
* **the header matches eval_upload_dataset's own first-priority column names**
  (input/expected_output) — so the two endpoints can never silently drift apart, and a
  downloaded-then-reuploaded template round-trips without a validation error.
"""
import csv
import io

import eval_routes


async def _read_body(response) -> str:
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk.encode() if isinstance(chunk, str) else chunk)
    return b"".join(chunks).decode()


async def test_response_is_a_csv_attachment():
    response = await eval_routes.eval_dataset_template()

    assert response.media_type == "text/csv"
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert "template" in response.headers["Content-Disposition"]


async def test_header_matches_the_upload_endpoints_first_priority_column_names():
    response = await eval_routes.eval_dataset_template()

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))
    header = rows[0]

    assert header[0] == "input"
    assert header[1] == "expected_output"


async def test_includes_one_filled_example_row_not_just_a_bare_header():
    response = await eval_routes.eval_dataset_template()

    body = await _read_body(response)
    rows = list(csv.reader(io.StringIO(body)))

    assert len(rows) == 2
    header, example = rows
    as_dict = dict(zip(header, example))
    assert as_dict["input"]
    assert as_dict["expected_output"]
