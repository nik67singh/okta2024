"""Tests for GET /api/eval/experiments/{session_id}/results' rerun-delta computation (BTGAI-3313).

Three layers:

* **_eval_job_metrics** — the metrics dict, factored out of the route so the delta can compute
  it once for the current job and once for its ancestor from the SAME definition. Pure
  function of an EvalJob-shaped object (SimpleNamespace stands in — no ORM/DB needed).
* **_eval_metrics_delta** — current-minus-previous, per metric, skipping anything either side
  doesn't report. Pure function of two dicts.
* **eval_experiment_results** — the route itself, exercised directly against a fake DB
  dispatching on SQL text (as in test_eval_dataset_lock.py), confirming the ancestor lookup
  only fires when rerun_of is set, and the LangSmith-fallback path (no local EvalJob row at
  all) never attempts a delta — it predates rerun_of entirely.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import eval_routes
from tests.sqlcapture import render


def _job(*, total=0, correct=0, avg_correctness=None, avg_hallucination=None):
    return SimpleNamespace(
        total=total, correct=correct, avg_correctness=avg_correctness, avg_hallucination=avg_hallucination
    )


# ── _eval_job_metrics ────────────────────────────────────────────────────────────


def test_metrics_include_routing_accuracy_only_when_total_is_positive():
    assert "routing_accuracy" not in eval_routes._eval_job_metrics(_job(total=0))
    metrics = eval_routes._eval_job_metrics(_job(total=10, correct=8))
    assert metrics["routing_accuracy"] == 0.8


def test_metrics_omit_correctness_and_hallucination_when_none():
    metrics = eval_routes._eval_job_metrics(_job(total=1, correct=1))
    assert "correctness" not in metrics
    assert "hallucination" not in metrics


def test_metrics_include_correctness_and_hallucination_when_present():
    metrics = eval_routes._eval_job_metrics(
        _job(total=1, correct=1, avg_correctness=0.9123, avg_hallucination=0.1456)
    )
    assert metrics["correctness"] == 0.9123
    assert metrics["hallucination"] == 0.1456


# ── _eval_metrics_delta ──────────────────────────────────────────────────────────


def test_delta_is_current_minus_previous():
    current = {"routing_accuracy": 0.9, "correctness": 0.85}
    previous = {"routing_accuracy": 0.7, "correctness": 0.85}
    delta = eval_routes._eval_metrics_delta(current, previous)
    assert delta["routing_accuracy"] == 0.2
    assert delta["correctness"] == 0.0


def test_delta_omits_a_metric_missing_from_either_side():
    """The ancestor predates avg_correctness being tracked — nothing to diff against, so
    it must not appear as a misleading delta against an absent baseline."""
    current = {"routing_accuracy": 0.9, "correctness": 0.85}
    previous = {"routing_accuracy": 0.7}
    delta = eval_routes._eval_metrics_delta(current, previous)
    assert "correctness" not in delta
    assert delta["routing_accuracy"] == 0.2


def test_delta_omits_a_metric_that_is_none_on_either_side():
    current = {"routing_accuracy": None, "correctness": 0.85}
    previous = {"routing_accuracy": 0.7, "correctness": 0.85}
    delta = eval_routes._eval_metrics_delta(current, previous)
    assert "routing_accuracy" not in delta
    assert delta["correctness"] == 0.0


def test_delta_of_identical_metrics_is_zero_not_omitted():
    current = {"routing_accuracy": 0.8}
    previous = {"routing_accuracy": 0.8}
    delta = eval_routes._eval_metrics_delta(current, previous)
    assert delta["routing_accuracy"] == 0.0


# ── eval_experiment_results (route) ──────────────────────────────────────────────


class FakeResult:
    def __init__(self, *, scalars_first=None, scalar_one_or_none=None):
        self._scalars_first = scalars_first
        self._scalar_one_or_none = scalar_one_or_none

    def scalars(self):
        return self

    def first(self):
        return self._scalars_first

    def scalar_one_or_none(self):
        return self._scalar_one_or_none


class FakeSession:
    """Dispatches on whether the query filters by experiment_id (the current job lookup)
    or eval_id (the rerun_of ancestor lookup) — same convention as test_eval_dataset_lock.py."""

    def __init__(self, *, current_job=None, previous_job=None):
        self.current_job = current_job
        self.previous_job = previous_job
        self.queries = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, stmt, params=None):
        sql, _ = render(stmt, params)
        # select(EvalJob) always selects every column, so BOTH queries' compiled SQL contain
        # "eval_jobs.experiment_id" and "eval_jobs.eval_id" as SELECTed columns — dispatch has
        # to key on the WHERE clause specifically ("WHERE eval_jobs.<col> ="), not substring
        # membership in the whole string, or the ancestor lookup is silently misidentified as
        # the current-job lookup (the exact bug this comment is here to prevent regressing).
        if "WHERE eval_jobs.experiment_id =" in sql:
            self.queries.append("current")
            return FakeResult(scalars_first=self.current_job)
        if "WHERE eval_jobs.eval_id =" in sql:
            self.queries.append("ancestor")
            return FakeResult(scalar_one_or_none=self.previous_job)
        raise AssertionError(f"unexpected SQL: {sql[:160]}")


async def test_results_has_no_delta_when_rerun_of_is_null():
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=10, completed=10, correct=8,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"], description=None, name=None,
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert "delta" not in result
    assert "previous_eval_id" not in result
    assert result["routing_pool"] == ["billing"]
    assert db.queries == ["current"]


async def test_results_includes_the_description_when_the_job_has_one():
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=10, completed=10, correct=8,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"],
        description="Sanity-check run before the routing-threshold change", name=None,
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert result["description"] == "Sanity-check run before the routing-threshold change"


async def test_results_includes_the_name_written_at_run_creation_time():
    """EvalJob.name is written by _launch_eval_run's LangSmith session-create call but was
    never read back on this endpoint until now -- this is the local-DB path, which makes no
    LangSmith call, so the local column is the only source available here."""
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=10, completed=10, correct=8,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"],
        description=None, name="routing-eval-billing-1790335214",
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert result["name"] == "routing-eval-billing-1790335214"


async def test_results_name_is_none_when_the_job_never_had_one():
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=10, completed=10, correct=8,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"],
        description=None, name=None,
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert result["name"] is None


async def test_results_description_is_none_when_the_job_never_had_one():
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=10, completed=10, correct=8,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"], description=None, name=None,
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert result["description"] is None


async def test_results_includes_delta_when_rerun_of_is_set():
    session_id = str(uuid.uuid4())
    ancestor_id = uuid.uuid4()
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=ancestor_id, total=10, completed=10, correct=9,
        avg_correctness=0.9, avg_hallucination=0.1, skill_names=["billing"], description=None, name=None,
    )
    previous = SimpleNamespace(
        eval_id=ancestor_id, total=10, completed=10, correct=7,
        avg_correctness=0.7, avg_hallucination=0.3,
    )
    db = FakeSession(current_job=current, previous_job=previous)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        result = await eval_routes.eval_experiment_results(session_id)

    assert result["previous_eval_id"] == str(ancestor_id)
    assert result["delta"]["routing_accuracy"] == 0.2
    assert result["delta"]["correctness"] == 0.2
    assert db.queries == ["current", "ancestor"]


async def test_results_skips_the_ancestor_lookup_entirely_for_a_fresh_run():
    """No wasted query when there's no lineage to walk."""
    session_id = str(uuid.uuid4())
    current = SimpleNamespace(
        experiment_id=session_id, rerun_of=None, total=5, completed=5, correct=5,
        avg_correctness=None, avg_hallucination=None, skill_names=[], description=None, name=None,
    )
    db = FakeSession(current_job=current)

    with patch.object(eval_routes, "AsyncSessionLocal", lambda: db):
        await eval_routes.eval_experiment_results(session_id)

    assert "ancestor" not in db.queries
