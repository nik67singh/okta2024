"""Tests for GET /api/eval/experiments/{session_id}/detailed-results' server-side
filtering, sorting, pagination, and total-count accuracy (BTGAI-3334).

Three layers, same split as test_eval_results_delta.py:

* **_detailed_results_matches_filters** / **_detailed_results_sort_key** — pure functions,
  tested directly against plain dicts, no DB/HTTP needed.
* **_apply_detailed_results_filter_sort_page** — the filter -> sort -> paginate pipeline shared
  by both the local-DB and LangSmith-fallback branches; tested against a plain list of dicts.
* **eval_experiment_detailed_results** — the route itself, exercised against a fake DB
  dispatching a single EvalJob row (same FakeSession/FakeResult convention as
  test_eval_results_delta.py and test_eval_dataset_lock.py), confirming the route wires query
  params through to the pipeline and returns the fixed response shape (total_runs now the true
  post-filter count, returned_runs the actual page size).
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import eval_routes


def _row(**overrides):
    base = {
        "question": "q",
        "expected_skill": "billing",
        "routed_skill": "billing",
        "match": True,
        "correctness_score": 0.9,
        "hallucination_score": 0.1,
        "unsupported_claim_count": 0,
    }
    base.update(overrides)
    return base


# ── _detailed_results_matches_filters ───────────────────────────────────────────


def test_matches_filters_with_no_filters_set_matches_everything():
    assert eval_routes._detailed_results_matches_filters(_row(), None, None, None)


def test_matches_filters_rejects_a_different_expected_skill():
    row = _row(expected_skill="billing")
    assert not eval_routes._detailed_results_matches_filters(row, "support", None, None)
    assert eval_routes._detailed_results_matches_filters(row, "billing", None, None)


def test_matches_filters_rejects_a_different_routed_skill():
    row = _row(routed_skill="billing")
    assert not eval_routes._detailed_results_matches_filters(row, None, "support", None)
    assert eval_routes._detailed_results_matches_filters(row, None, "billing", None)


def test_matches_filters_on_routing_outcome():
    matched = _row(match=True)
    missed = _row(match=False)
    assert eval_routes._detailed_results_matches_filters(matched, None, None, True)
    assert not eval_routes._detailed_results_matches_filters(missed, None, None, True)
    assert eval_routes._detailed_results_matches_filters(missed, None, None, False)


def test_matches_filters_combines_all_three():
    row = _row(expected_skill="billing", routed_skill="billing", match=True)
    assert eval_routes._detailed_results_matches_filters(row, "billing", "billing", True)
    assert not eval_routes._detailed_results_matches_filters(row, "billing", "support", True)


# ── _detailed_results_sort_key ──────────────────────────────────────────────────


def test_sort_key_orders_real_values_ascending():
    rows = [_row(correctness_score=0.5), _row(correctness_score=0.9), _row(correctness_score=0.1)]
    ordered = sorted(rows, key=lambda r: eval_routes._detailed_results_sort_key(r, "correctness_score", False))
    assert [r["correctness_score"] for r in ordered] == [0.1, 0.5, 0.9]


def test_sort_key_sinks_none_to_the_end_ascending():
    rows = [_row(correctness_score=0.5), _row(correctness_score=None), _row(correctness_score=0.1)]
    ordered = sorted(rows, key=lambda r: eval_routes._detailed_results_sort_key(r, "correctness_score", False))
    assert [r["correctness_score"] for r in ordered] == [0.1, 0.5, None]


def test_sort_key_sinks_none_to_the_end_descending_too():
    """The regression this test guards: list.sort(reverse=True) flips the ENTIRE key tuple,
    so a naive (is_none, value) key would put None rows FIRST on a descending sort -- exactly
    backwards from "ungraded rows always sink to the bottom" regardless of direction."""
    rows = [_row(correctness_score=0.5), _row(correctness_score=None), _row(correctness_score=0.9)]
    ordered = sorted(
        rows,
        key=lambda r: eval_routes._detailed_results_sort_key(r, "correctness_score", True),
        reverse=True,
    )
    assert [r["correctness_score"] for r in ordered] == [0.9, 0.5, None]


def test_sort_key_works_on_the_string_question_field():
    rows = [_row(question="banana"), _row(question="apple"), _row(question="cherry")]
    ordered = sorted(rows, key=lambda r: eval_routes._detailed_results_sort_key(r, "question", False))
    assert [r["question"] for r in ordered] == ["apple", "banana", "cherry"]


# ── _apply_detailed_results_filter_sort_page ────────────────────────────────────


def _paginate(rows, **kwargs):
    defaults = dict(
        expected_skill=None, routed_skill=None, match=None, sort=None, order="asc", offset=0, limit=500,
    )
    defaults.update(kwargs)
    return eval_routes._apply_detailed_results_filter_sort_page(rows, **defaults)


def test_pipeline_with_no_params_returns_everything_unfiltered():
    rows = [_row(question=f"q{i}") for i in range(5)]
    page, total = _paginate(rows)
    assert total == 5
    assert page == rows


def test_pipeline_total_reflects_the_filtered_count_not_the_pre_filter_count():
    rows = [_row(expected_skill="billing")] * 3 + [_row(expected_skill="support")] * 2
    page, total = _paginate(rows, expected_skill="billing")
    assert total == 3
    assert len(page) == 3


def test_pipeline_paginates_after_filtering_not_before():
    """A naive implementation that slices before filtering would silently drop real matches
    that happen to sit past the page boundary in the unfiltered list -- this is exactly the
    ordering bug the BTGAI-3334 plan called out fixing (job.results[:limit] used to run before
    any filter existed)."""
    rows = (
        [_row(expected_skill="support", question=f"support-{i}") for i in range(10)]
        + [_row(expected_skill="billing", question="the-one-billing-row")]
    )
    page, total = _paginate(rows, expected_skill="billing", limit=5, offset=0)
    assert total == 1
    assert len(page) == 1
    assert page[0]["question"] == "the-one-billing-row"


def test_pipeline_offset_and_limit_page_through_without_repeating_rows():
    rows = [_row(question=f"q{i}") for i in range(10)]
    page1, total1 = _paginate(rows, offset=0, limit=4)
    page2, total2 = _paginate(rows, offset=4, limit=4)
    page3, total3 = _paginate(rows, offset=8, limit=4)
    assert total1 == total2 == total3 == 10
    assert [r["question"] for r in page1] == ["q0", "q1", "q2", "q3"]
    assert [r["question"] for r in page2] == ["q4", "q5", "q6", "q7"]
    assert [r["question"] for r in page3] == ["q8", "q9"]


def test_pipeline_a_result_set_larger_than_the_500_cap_still_reports_its_true_total():
    """The exact bug BTGAI-3334 fixes: total_runs used to just be len(runs), silently wrong
    whenever the underlying set exceeded the page cap. 600 real rows, default limit=500."""
    rows = [_row(question=f"q{i}") for i in range(600)]
    page, total = _paginate(rows, limit=500)
    assert total == 600
    assert len(page) == 500


def test_pipeline_sorts_before_paginating():
    rows = [_row(correctness_score=score, question=f"q{score}") for score in [0.5, 0.1, 0.9, 0.3]]
    page, total = _paginate(rows, sort="correctness_score", order="desc", limit=2)
    assert total == 4
    assert [r["correctness_score"] for r in page] == [0.9, 0.5]


# ── eval_experiment_detailed_results (route) ────────────────────────────────────


class FakeResult:
    def __init__(self, job):
        self._job = job

    def scalars(self):
        return self

    def first(self):
        return self._job


class FakeSession:
    def __init__(self, job):
        self.job = job

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, stmt, params=None):
        return FakeResult(self.job)


def _job_with_results(results, eval_type="routing_quality", skill_names=None, description=None, name=None):
    return SimpleNamespace(
        results=results, eval_type=eval_type, skill_names=skill_names or [],
        description=description, name=name,
    )


async def test_route_returns_true_total_and_page_size_separately():
    session_id = str(uuid.uuid4())
    job = _job_with_results([{"question": f"q{i}"} for i in range(600)])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id, limit=500)

    assert result["total_runs"] == 600
    assert result["returned_runs"] == 500
    assert len(result["runs"]) == 500


async def test_route_applies_expected_skill_filter():
    session_id = str(uuid.uuid4())
    job = _job_with_results(
        [{"question": "a", "expected_skill": "billing"}, {"question": "b", "expected_skill": "support"}]
    )
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id, expected_skill="billing")

    assert result["total_runs"] == 1
    assert result["runs"][0]["question"] == "a"


async def test_route_applies_offset_and_limit():
    session_id = str(uuid.uuid4())
    job = _job_with_results([{"question": f"q{i}"} for i in range(10)])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id, offset=4, limit=3)

    assert result["total_runs"] == 10
    assert result["returned_runs"] == 3
    assert [r["question"] for r in result["runs"]] == ["q4", "q5", "q6"]


async def test_route_applies_sort_and_order():
    session_id = str(uuid.uuid4())
    job = _job_with_results(
        [
            {"question": "a", "correctness_score": 0.5},
            {"question": "b", "correctness_score": 0.1},
            {"question": "c", "correctness_score": 0.9},
        ]
    )
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(
            session_id, sort="correctness_score", order="asc",
        )

    assert [r["question"] for r in result["runs"]] == ["b", "a", "c"]


async def test_route_rejects_an_unknown_sort_field():
    session_id = str(uuid.uuid4())
    with pytest.raises(Exception) as exc_info:
        await eval_routes.eval_experiment_detailed_results(session_id, sort="not_a_real_field")
    assert getattr(exc_info.value, "status_code", None) == 400


async def test_route_rejects_an_invalid_order_value():
    session_id = str(uuid.uuid4())
    with pytest.raises(Exception) as exc_info:
        await eval_routes.eval_experiment_detailed_results(session_id, order="sideways")
    assert getattr(exc_info.value, "status_code", None) == 400


async def test_route_with_no_params_keeps_the_pre_existing_response_shape():
    """Default call (no new params) must behave like before BTGAI-3334 for existing callers
    (e.g. the frontend's useEvalRuns, which calls detailedResults({sessionId}) with nothing
    else) -- total_runs == returned_runs == len(runs) when the set fits in one page."""
    session_id = str(uuid.uuid4())
    job = _job_with_results([{"question": "a"}, {"question": "b"}])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["total_runs"] == 2
    assert result["returned_runs"] == 2
    assert len(result["runs"]) == 2


# ── LangSmith fallback (legacy pre-local-DB-tracking experiments) ──────────────


class _FakeRunsQueryClient:
    """Fakes POST /runs/query's cursor pagination -- `runs`, split into `page_size`-sized
    pages, cursoring through all of them. No reference_example_id on any run, so the
    ref-example batch-fetch step is skipped entirely (kept out of scope for these tests)."""

    def __init__(self, runs, page_size=100):
        self._runs = runs
        self._page_size = page_size

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        cursor = json.get("cursor")
        start = int(cursor) if cursor else 0
        page = self._runs[start : start + self._page_size]
        next_cursor = str(start + self._page_size) if start + self._page_size < len(self._runs) else None

        class _Resp:
            def __init__(self, body):
                self._body = body

            def raise_for_status(self):
                pass

            def json(self):
                return self._body

        return _Resp({"runs": page, "cursors": {"next": next_cursor}})

    async def get(self, url, headers=None):
        class _Resp:
            status_code = 404

            def json(self):
                return {}

        return _Resp()


def _langsmith_run(i, **outputs_overrides):
    outputs = {"routed_skill": "billing", "match": True}
    outputs.update(outputs_overrides)
    return {"id": f"run-{i}", "inputs": {"question": f"q{i}"}, "outputs": outputs}


async def test_langsmith_fallback_fetches_past_the_old_500_row_ceiling():
    """Regression for a real gap Copilot review caught on PR #833: capping the LangSmith
    fetch at 500 rows meant total_runs/filtering/pagination silently broke for any legacy
    experiment with more than 500 real runs -- exactly the bug this ticket fixes, just
    reintroduced in this fallback branch. 650 fake runs, well past the old ceiling."""
    session_id = str(uuid.uuid4())
    runs = [_langsmith_run(i) for i in range(650)]

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: FakeSession(None)), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeRunsQueryClient(runs)):
        result = await eval_routes.eval_experiment_detailed_results(session_id, limit=10)

    assert result["total_runs"] == 650
    assert result["returned_runs"] == 10
    assert len(result["runs"]) == 10


async def test_langsmith_fallback_filters_and_paginates_correctly_past_the_first_500():
    """A matching row sitting past index 500 must not be silently dropped or missed by
    pagination -- the exact failure mode of a hard fetch ceiling applied before filtering."""
    session_id = str(uuid.uuid4())
    runs = [_langsmith_run(i, routed_skill="support") for i in range(550)]
    runs.append(_langsmith_run(550, routed_skill="billing"))

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: FakeSession(None)), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeRunsQueryClient(runs)):
        result = await eval_routes.eval_experiment_detailed_results(session_id, routed_skill="billing")

    assert result["total_runs"] == 1
    assert result["runs"][0]["question"] == "q550"
