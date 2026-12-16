"""Tests for POST /api/eval/datasets/upload's validation (BTGAI-3315).

Mirrors test_eval_audit.py's pattern: LangSmith HTTP calls faked, the handler called
directly. These tests exercise the validation gate itself — every case here must fail
before any LangSmith call is attempted, so the fake client asserts on unreached calls
just as much as the raised HTTPException does.

Five groups carry the weight:

* **structured errors.** Every rejection is `HTTPException(detail={"code", "message",
  ...})`, not a bare string — the whole point of BTGAI-3315 is a frontend able to
  branch on `code` instead of string-matching `message`.
* **the row cap.** Checked against the raw parsed row count, before any column/content
  validation — an oversized file is rejected without the cost of validating it first.
* **required columns, correctly named.** `expected_output` is now REQUIRED (previously
  silently optional), and the missing-columns message names what is ACTUALLY missing,
  not a hardcoded, wrong claim about `expected_skill`.
* **whole-file rejection on a blank cell.** A row missing either required value fails
  the entire upload; there is no more silent per-row drop.
* **no idempotency key.** A duplicate dataset name surfaces as a structured 409 the
  user can act on (rename and retry) — deliberately not deduped or silently retried,
  per the BTGAI-3315 decision to lean on LangSmith's own name uniqueness for Beta.
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

import eval_routes
from middleware.rbac import Principal

ACTOR = "actor@okta.com"


def _principal():
    return Principal(user_id=uuid.uuid4(), email=ACTOR, is_super_admin=False, groups=[])


def _upload(content: bytes, filename: str = "rows.csv"):
    upload = MagicMock()
    upload.filename = filename
    upload.read = AsyncMock(return_value=content)
    return upload


def _mock_db():
    """Bare AsyncSession stand-in — only needed by the happy-path tests, which reach
    _record_dataset's INSERT ... ON CONFLICT DO NOTHING (BTGAI-3313). The validation-rejection
    tests via _upload_and_capture never reach it, so they don't need this."""
    return AsyncMock()


class _UnreachableLsClient:
    """Fails the test if any LangSmith call is attempted — validation must reject first."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, **kwargs):
        raise AssertionError(f"validation should have rejected before calling {url}")


class _FakeResponse:
    """Same shape as test_eval_audit.py's — kept local to avoid a cross-file import for one class."""

    def __init__(self, json_body=None, status_code=200):
        self._json = json_body or {}
        self.status_code = status_code

    def json(self):
        return self._json

    def raise_for_status(self):
        pass


class _FakeLsClientLocal:
    """Minimal happy-path fake: dataset create + examples/bulk, nothing else reachable here."""

    def __init__(self, dataset_id):
        self.dataset_id = dataset_id

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, **kwargs):
        if "/datasets" in url and "examples" not in url:
            return _FakeResponse({"id": self.dataset_id})
        if "/examples/bulk" in url:
            return _FakeResponse({})
        raise AssertionError(f"unexpected POST {url}")


def _patched_ls(client):
    return patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: client)


def _configured():
    return patch.multiple(
        eval_routes,
        LANGCHAIN_API_KEY="test-key",
        LANGSMITH_ENDPOINT="https://example.com",
    )


async def _upload_and_capture(content: bytes) -> HTTPException:
    with _configured(), _patched_ls(_UnreachableLsClient()):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_upload_dataset(
                file=_upload(content),
                name="Test Dataset",
                description="",
                principal=_principal(),
            )
    return exc.value


# ── empty file ────────────────────────────────────────────────────────────────


async def test_empty_file_is_rejected_with_a_structured_error():
    exc = await _upload_and_capture(b"input,expected_output\n")
    assert exc.status_code == 400
    assert exc.detail["code"] == "EMPTY_FILE"
    assert "no questions" in exc.detail["message"]


async def test_a_file_with_no_content_at_all_is_also_empty():
    exc = await _upload_and_capture(b"")
    assert exc.detail["code"] == "EMPTY_FILE"


# ── row cap ───────────────────────────────────────────────────────────────────


async def test_a_file_at_the_cap_is_accepted_by_the_cap_check():
    """500 rows must NOT trip TOO_MANY_ROWS — the cap is exclusive of the boundary."""
    header = "input,expected_output\n"
    body = "".join(f"q{i},a{i}\n" for i in range(eval_routes.MAX_DATASET_ROWS))
    dataset_id = str(uuid.uuid4())

    with _configured(), _patched_ls(_FakeLsClientLocal(dataset_id)), \
         patch.object(eval_routes, "audit"):
        result = await eval_routes.eval_upload_dataset(
            file=_upload((header + body).encode()),
            name="At Cap",
            description="",
            db=_mock_db(),
            principal=_principal(),
        )
    assert result["examples_created"] == eval_routes.MAX_DATASET_ROWS


async def test_a_file_over_the_cap_is_rejected_before_column_validation():
    header = "input,expected_output\n"
    body = "".join(f"q{i},a{i}\n" for i in range(eval_routes.MAX_DATASET_ROWS + 1))
    exc = await _upload_and_capture((header + body).encode())
    assert exc.status_code == 400
    assert exc.detail["code"] == "TOO_MANY_ROWS"
    assert exc.detail["row_count"] == eval_routes.MAX_DATASET_ROWS + 1
    assert exc.detail["max_rows"] == eval_routes.MAX_DATASET_ROWS


async def test_the_row_cap_is_checked_even_when_columns_are_also_missing():
    """Row count is checked against the RAW file, before any column lookup — an
    oversized file with bad columns still reports TOO_MANY_ROWS, not a column error."""
    header = "nonsense_column\n"
    body = "".join(f"x{i}\n" for i in range(eval_routes.MAX_DATASET_ROWS + 1))
    exc = await _upload_and_capture((header + body).encode())
    assert exc.detail["code"] == "TOO_MANY_ROWS"


# ── required columns ──────────────────────────────────────────────────────────


async def test_missing_input_column_names_itself_not_a_hardcoded_wrong_list():
    exc = await _upload_and_capture(b"expected_output\nan answer\n")
    assert exc.detail["code"] == "MISSING_REQUIRED_COLUMNS"
    assert exc.detail["missing_columns"] == ["input (or question)"]
    # The old message hardcoded "expected_skill", a column this endpoint never checks.
    assert "expected_skill" not in exc.detail["message"]


async def test_missing_expected_output_column_is_now_required():
    """Previously silently optional — expected_output must now be present."""
    exc = await _upload_and_capture(b"question\nwhat time is it\n")
    assert exc.detail["code"] == "MISSING_REQUIRED_COLUMNS"
    assert exc.detail["missing_columns"] == ["expected_output"]
    # Regression: when input/question IS present, the remediation text must not still
    # tell the user to "include either input or question" — only expected_output is
    # actually missing here.
    assert "input" not in exc.detail["message"].lower()


async def test_missing_both_required_columns_names_both():
    exc = await _upload_and_capture(b"irrelevant_column\nsomething\n")
    assert exc.detail["code"] == "MISSING_REQUIRED_COLUMNS"
    assert set(exc.detail["missing_columns"]) == {"input (or question)", "expected_output"}


async def test_question_is_an_accepted_alias_for_input():
    dataset_id = str(uuid.uuid4())
    with _configured(), _patched_ls(_FakeLsClientLocal(dataset_id)), \
         patch.object(eval_routes, "audit"):
        result = await eval_routes.eval_upload_dataset(
            file=_upload(b"question,expected_output\nHi,Hello\n"),
            name="Aliases",
            description="",
            db=_mock_db(),
            principal=_principal(),
        )
    assert result["examples_created"] == 1


# ── blank required cells reject the whole file ────────────────────────────────


async def test_a_blank_input_cell_rejects_the_whole_file():
    """Previously: silently dropped from the count. Now: the whole upload fails."""
    content = b"input,expected_output\nfirst,answer\n,answer2\nthird,answer3\n"
    exc = await _upload_and_capture(content)
    assert exc.detail["code"] == "BLANK_REQUIRED_CELLS"
    assert exc.detail["blank_rows"] == [2]


async def test_a_blank_output_cell_also_rejects_the_whole_file():
    content = b"input,expected_output\nfirst,answer\nsecond,\n"
    exc = await _upload_and_capture(content)
    assert exc.detail["code"] == "BLANK_REQUIRED_CELLS"
    assert exc.detail["blank_rows"] == [2]


async def test_every_blank_row_is_named_not_just_the_first():
    content = b"input,expected_output\n,answer\nsecond,\nthird,answer3\n"
    exc = await _upload_and_capture(content)
    assert exc.detail["blank_rows"] == [1, 2]


async def test_a_row_with_no_trailing_comma_is_blank_not_a_crash():
    """Regression: csv.DictReader stores None (not "") for a field missing entirely
    because the row is shorter than the header — as opposed to an empty string from a
    trailing comma. A naive `row.get(col, "")` does not catch this, since the key IS
    present with value None; `.strip()` on None then raises AttributeError instead of
    the intended BLANK_REQUIRED_CELLS response."""
    content = b"input,expected_output\nfirst,answer\nsecond\nthird,answer3\n"
    exc = await _upload_and_capture(content)
    assert exc.detail["code"] == "BLANK_REQUIRED_CELLS"
    assert exc.detail["blank_rows"] == [2]


async def test_a_short_row_with_only_required_columns_is_accepted_with_no_metadata():
    """Same None-vs-absent short-row case, but for an OPTIONAL metadata column: a row
    short only on a trailing metadata field must not crash, and must build successfully
    with that metadata simply absent (unlike a short required column, which is rejected
    by BLANK_REQUIRED_CELLS above)."""
    dataset_id = str(uuid.uuid4())
    # "second,answer2" is short one field relative to the 3-column header — the
    # trailing `expected_skill` is genuinely missing (None), not an empty string.
    content = b"input,expected_output,expected_skill\nfirst,answer1,IT Support\nsecond,answer2\n"
    with _configured(), _patched_ls(_FakeLsClientLocal(dataset_id)), \
         patch.object(eval_routes, "audit"):
        result = await eval_routes.eval_upload_dataset(
            file=_upload(content),
            name="Short Metadata Row",
            description="",
            db=_mock_db(),
            principal=_principal(),
        )
    assert result["examples_created"] == 2


# ── columns the runner does not read are rejected (BTGAI-3771) ────────────────


class _CapturingLsClient(_FakeLsClientLocal):
    """Keeps the examples that reach LangSmith so the stored metadata can be asserted."""

    def __init__(self, dataset_id):
        super().__init__(dataset_id)
        self.examples = []

    async def post(self, url, **kwargs):
        if "/examples/bulk" in url:
            self.examples.extend(kwargs["json"])
        return await super().post(url, **kwargs)


async def _upload_ok(content: bytes) -> _CapturingLsClient:
    client = _CapturingLsClient(str(uuid.uuid4()))
    with _configured(), _patched_ls(client), patch.object(eval_routes, "audit"):
        await eval_routes.eval_upload_dataset(
            file=_upload(content),
            name="Columns",
            description="",
            db=_mock_db(),
            principal=_principal(),
        )
    return client


async def test_an_extra_column_rejects_the_whole_file_before_any_langsmith_call():
    """The reported case: a `country` column that nothing reads must not be accepted."""
    exc = await _upload_and_capture(b"input,expected_output,country\nhello,world,US\n")
    assert exc.status_code == 400
    assert exc.detail["code"] == "UNSUPPORTED_COLUMNS"
    assert exc.detail["unsupported_columns"] == ["country"]
    assert "country" in exc.detail["message"]


async def test_every_unsupported_column_is_named():
    exc = await _upload_and_capture(b"input,expected_output,country,notes\nhello,world,US,x\n")
    assert exc.detail["unsupported_columns"] == ["country", "notes"]


async def test_a_second_alias_for_input_is_unsupported_because_only_one_is_used():
    exc = await _upload_and_capture(b"input,question,expected_output\nhello,there,world\n")
    assert exc.detail["code"] == "UNSUPPORTED_COLUMNS"
    assert exc.detail["unsupported_columns"] == ["question"]


async def test_missing_required_columns_are_reported_before_unsupported_ones():
    exc = await _upload_and_capture(b"input,country\nhello,US\n")
    assert exc.detail["code"] == "MISSING_REQUIRED_COLUMNS"


async def test_the_optional_columns_are_accepted_and_stored_as_metadata():
    client = await _upload_ok(
        b"input,expected_output,expected_skill,followup_message\n"
        b"hello,world,IT Support,and then?\n"
    )
    assert client.examples[0]["metadata"] == {
        "expected_skill": "IT Support",
        "followup_message": "and then?",
    }


async def test_a_differently_cased_optional_header_is_stored_under_the_name_the_runner_reads():
    client = await _upload_ok(b"Input,Expected_Output,Expected_Skill\nhello,world,IT Support\n")
    assert client.examples[0]["metadata"] == {"expected_skill": "IT Support"}


async def test_a_trailing_empty_column_from_a_spreadsheet_is_ignored():
    client = await _upload_ok(b"input,expected_output,\nhello,world,\n")
    assert "metadata" not in client.examples[0]


async def test_a_cell_beyond_the_header_width_is_unsupported_not_dropped():
    """csv.DictReader keeps surplus cells under the None key, outside fieldnames."""
    exc = await _upload_and_capture(b"input,expected_output\nhello,world,stray\n")
    assert exc.detail["code"] == "UNSUPPORTED_COLUMNS"
    assert exc.detail["unsupported_columns"] == ["(no header)"]


async def test_an_empty_cell_beyond_the_header_width_is_ignored():
    client = await _upload_ok(b"input,expected_output\nhello,world,\n")
    assert len(client.examples) == 1


async def test_headers_that_differ_only_in_case_are_a_duplicate_not_an_overwrite():
    """expected_skill and Expected_Skill are one column; keeping the later one's values would
    quietly change the routing target."""
    exc = await _upload_and_capture(
        b"input,expected_output,expected_skill,Expected_Skill\nhello,world,IT Support,Legal\n"
    )
    assert exc.status_code == 400
    assert exc.detail["code"] == "INVALID_CSV"
    assert exc.detail["duplicate_columns"] == ["expected_skill"]


async def test_a_repeated_input_header_is_a_duplicate():
    exc = await _upload_and_capture(b"input, INPUT ,expected_output\nhello,there,world\n")
    assert exc.detail["code"] == "INVALID_CSV"
    assert exc.detail["duplicate_columns"] == ["input"]


async def test_a_column_with_no_header_that_holds_data_is_unsupported():
    exc = await _upload_and_capture(b"input,expected_output,\nhello,world,stray\n")
    assert exc.detail["unsupported_columns"] == ["(no header)"]


# ── dataset name collision (no idempotency key — see BTGAI-3315) ─────────────


async def test_a_duplicate_dataset_name_is_a_structured_409_not_a_silent_retry():
    class _NameCollisionClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, **kwargs):
            if "/datasets" in url:
                return _FakeResponse(status_code=409)
            raise AssertionError(f"unexpected POST {url}")

    with _configured(), _patched_ls(_NameCollisionClient()):
        with pytest.raises(HTTPException) as exc:
            await eval_routes.eval_upload_dataset(
                file=_upload(b"input,expected_output\nq,a\n"),
                name="Existing Dataset",
                description="",
                principal=_principal(),
            )
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "DATASET_NAME_TAKEN"
    assert "Existing Dataset" in exc.value.detail["message"]
