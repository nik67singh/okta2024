"""Tests for BTGAI-3333's additions to GET /api/eval/experiments/{session_id}/detailed-results:
routing_pool visibility and the per-skill error-count rollup.

Same FakeSession/FakeResult convention as test_eval_results_delta.py -- dispatches a single
EvalJob row, no real DB needed.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import eval_routes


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


def _job(results, skill_names=None, eval_type="routing_quality", description=None, name=None):
    return SimpleNamespace(
        results=results, skill_names=skill_names or [], eval_type=eval_type,
        description=description, name=name,
    )


async def test_routing_pool_reflects_job_skill_names():
    session_id = str(uuid.uuid4())
    job = _job([{"question": "q"}], skill_names=["billing", "support"])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["routing_pool"] == ["billing", "support"]


async def test_a_local_job_with_no_results_yet_still_returns_the_local_response_shape():
    """Regression for a real gap Copilot review caught: a local EvalJob whose results are
    still empty (e.g. before the first background-progress flush) used to fall through to
    the LangSmith branch below and lose routing_pool/skill_error_counts despite skill_names
    being right there on the row. Gating on `job` alone (not `job and job.results`) fixes it."""
    session_id = str(uuid.uuid4())
    job = _job([], skill_names=["billing", "support"])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["routing_pool"] == ["billing", "support"]
    assert result["skill_error_counts"] == {}
    assert result["runs"] == []
    assert result["total_runs"] == 0


async def test_routing_pool_is_an_empty_list_not_none_when_job_has_no_skill_names():
    session_id = str(uuid.uuid4())
    job = _job([{"question": "q"}], skill_names=None)
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["routing_pool"] == []


async def test_skill_error_counts_tallies_errored_rows_per_expected_skill():
    session_id = str(uuid.uuid4())
    job = _job([
        {"question": "a", "expected_skill": "billing", "error": "boom"},
        {"question": "b", "expected_skill": "billing", "error": "boom"},
        {"question": "c", "expected_skill": "billing", "error": None},
        {"question": "d", "expected_skill": "support", "error": "boom"},
        {"question": "e", "expected_skill": "support", "error": None},
    ])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["skill_error_counts"] == {"billing": 2, "support": 1}


async def test_skill_error_counts_omits_skills_with_zero_errors():
    session_id = str(uuid.uuid4())
    job = _job([
        {"question": "a", "expected_skill": "billing", "error": None},
        {"question": "b", "expected_skill": "billing", "error": None},
    ])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["skill_error_counts"] == {}


async def test_skill_error_counts_reflects_the_full_result_set_not_just_the_requested_page():
    """The exact bug this rollup exists to avoid: if it were computed AFTER pagination, a
    small page/limit would silently under-report a skill's true error rate."""
    session_id = str(uuid.uuid4())
    rows = [
        {"question": f"errored-{i}", "expected_skill": "billing", "error": "boom"}
        for i in range(10)
    ]
    job = _job(rows)
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id, limit=2)

    assert len(result["runs"]) == 2
    assert result["skill_error_counts"] == {"billing": 10}


async def test_skill_error_counts_groups_rows_with_no_expected_skill_under_unknown():
    session_id = str(uuid.uuid4())
    job = _job([
        {"question": "a", "expected_skill": "", "error": "boom"},
        {"question": "b", "error": "boom"},
    ])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["skill_error_counts"] == {"(unknown)": 2}


async def test_new_judge_flag_fields_pass_through_from_stored_results():
    session_id = str(uuid.uuid4())
    job = _job([
        {"question": "a", "is_safety_refusal": True, "is_retrieval_gap": False},
        {"question": "b", "is_safety_refusal": None, "is_retrieval_gap": None},
    ])
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    assert result["runs"][0]["is_safety_refusal"] is True
    assert result["runs"][0]["is_retrieval_gap"] is False
    assert result["runs"][1]["is_safety_refusal"] is None
    assert result["runs"][1]["is_retrieval_gap"] is None


# ── _detailed_results_skill_error_counts (pure function) ────────────────────────


def test_skill_error_counts_helper_pure_function():
    rows = [
        {"expected_skill": "a", "error": "x"},
        {"expected_skill": "a", "error": None},
        {"expected_skill": "b", "error": "x"},
    ]
    assert eval_routes._detailed_results_skill_error_counts(rows) == {"a": 1, "b": 1}


def test_skill_error_counts_helper_returns_empty_dict_for_no_rows():
    assert eval_routes._detailed_results_skill_error_counts([]) == {}


async def test_each_row_carries_the_thread_id_and_the_checklists_the_run_stored():
    """BTGAI-3309 / BTGAI-3335: this endpoint projects result fields by name, so a field the run
    stores but this projection omits never reaches the drawer (the thread id showed 'Not
    recorded' for every new run until it was named here)."""
    session_id = str(uuid.uuid4())
    checklist = [{"label": "Path matches", "status": "pass"}]
    job = _job(
        [
            {
                "question": "q",
                "thread_id": "thread-1",
                "correctness_checklist": checklist,
                "hallucination_checklist": [{"label": "Claim", "status": "fail"}],
            },
            {"question": "older run, none of those fields"},
        ]
    )
    db = FakeSession(job)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_detailed_results(session_id)

    stored, older = result["runs"]
    assert stored["thread_id"] == "thread-1"
    assert stored["correctness_checklist"] == checklist
    assert stored["hallucination_checklist"] == [{"label": "Claim", "status": "fail"}]
    # A run from before these fields existed reads as absent, not as a guessed value.
    assert older["thread_id"] is None
    assert older["correctness_checklist"] is None
    assert older["hallucination_checklist"] is None
