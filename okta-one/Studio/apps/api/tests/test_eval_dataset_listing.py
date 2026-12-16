"""Tests for the dataset listing/detail enrichment (BTGAI-3313 Slice 6).

Four things, each its own section:

* **_dataset_run_summaries** — per-dataset experiment_count/last_run_at/last_run_by, computed
  in Python from one EvalJob query (same "one query, group in Python" convention as
  active_owners_by_entity), keyed by "last run = most recent created_at", not updated_at.
* **_dataset_metadata** — StudioDataset rows keyed by dataset_id, absent key = never recorded.
* **eval_list_datasets** — the enriched response shape: experiment_count/last_run_at/
  last_run_by/uploaded_by/uploaded_at/active_run alongside the existing LangSmith fields, all
  from local queries. session_count is kept as a value-equal alias of experiment_count
  (added after review: the existing web client reads ds.session_count, previously always
  None — dropping the key outright would have silently broken that rendering rather than
  fixing it; migrating the frontend to experiment_count is a separate, frontend-only
  follow-up).
* **eval_dataset_experiments** — status/progress/skill_names/created_by/rerun_of merged in per
  session from a local EvalJob lookup, absent (None) for a session with no matching job.
* **eval_dataset_questions** — the new endpoint, a thin paginated LangSmith /examples proxy.
"""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

import eval_routes
from tests.sqlcapture import render


# ── _dataset_run_summaries ────────────────────────────────────────────────────────


class _RunRow:
    """One (dataset_id, created_at, created_by) tuple, as EvalJob.dataset_id/created_at/
    created_by would render from a raw row."""

    def __init__(self, dataset_id, created_at, created_by):
        self._t = (dataset_id, created_at, created_by)

    def __iter__(self):
        return iter(self._t)


class _AllResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeDb:
    def __init__(self, rows=None, studio_datasets=None):
        self._rows = rows or []
        self._studio_datasets = studio_datasets or []

    async def execute(self, stmt, params=None):
        sql, _ = render(stmt, params)
        if "FROM eval_jobs" in sql:
            return _AllResult(self._rows)
        if "FROM studio_datasets" in sql:
            class _ScalarsResult:
                def __init__(self, rows):
                    self._rows = rows

                def scalars(self):
                    return self

                def all(self):
                    return self._rows

            return _ScalarsResult(self._studio_datasets)
        raise AssertionError(f"unexpected SQL: {sql[:160]}")


async def test_run_summaries_counts_experiments_per_dataset():
    from datetime import datetime, timezone

    t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 2, tzinfo=timezone.utc)
    rows = [
        _RunRow("ds-1", t2, "bob@okta.com"),  # newest for ds-1 (order_by desc -> first seen)
        _RunRow("ds-1", t1, "alice@okta.com"),
        _RunRow("ds-2", t1, "carol@okta.com"),
    ]
    db = _FakeDb(rows=rows)

    summaries = await eval_routes._dataset_run_summaries(db, ["ds-1", "ds-2"])

    assert summaries["ds-1"]["experiment_count"] == 2
    assert summaries["ds-1"]["last_run_by"] == "bob@okta.com"
    assert summaries["ds-1"]["last_run_at"] == t2.isoformat()
    assert summaries["ds-2"]["experiment_count"] == 1
    assert summaries["ds-2"]["last_run_by"] == "carol@okta.com"


async def test_run_summaries_returns_empty_dict_for_no_ids():
    """No query at all for an empty id list — matches _get_source_skill_name's
    no-query-for-nothing-to-ask convention."""
    db = _FakeDb()
    assert await eval_routes._dataset_run_summaries(db, []) == {}


async def test_run_summaries_absent_key_means_no_runs_at_all():
    db = _FakeDb(rows=[])
    summaries = await eval_routes._dataset_run_summaries(db, ["ds-never-run"])
    assert "ds-never-run" not in summaries


# ── _dataset_metadata ──────────────────────────────────────────────────────────────


async def test_dataset_metadata_keys_by_dataset_id():
    meta_row = SimpleNamespace(dataset_id="ds-1", uploaded_by="alice@okta.com")
    db = _FakeDb(studio_datasets=[meta_row])

    result = await eval_routes._dataset_metadata(db, ["ds-1", "ds-2"])

    assert result["ds-1"] is meta_row
    assert "ds-2" not in result  # never recorded


async def test_dataset_metadata_returns_empty_dict_for_no_ids():
    db = _FakeDb()
    assert await eval_routes._dataset_metadata(db, []) == {}


# ── eval_list_datasets ───────────────────────────────────────────────────────────


def _configured():
    return patch.multiple(
        eval_routes, LANGCHAIN_API_KEY="test-key", LANGSMITH_ENDPOINT="https://example.com"
    )


def _principal(email="alice@okta.com"):
    return SimpleNamespace(email=email)


class _FakeDatasetsClient:
    """One page of LangSmith /datasets, then an empty page — matches eval_list_datasets'
    own pagination loop's termination condition (len(page) < page_size)."""

    def __init__(self, datasets):
        self._datasets = datasets
        self._served = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, **kwargs):
        class _Resp:
            def __init__(self, body):
                self._body = body

            def raise_for_status(self):
                pass

            def json(self):
                return self._body

        if self._served:
            return _Resp([])
        self._served = True
        return _Resp(self._datasets)


async def test_list_datasets_merges_run_summary_and_metadata_per_dataset():
    ds_id = str(uuid.uuid4())
    locked_by = uuid.uuid4()
    meta_row = SimpleNamespace(
        dataset_id=ds_id,
        uploaded_by="alice@okta.com",
        uploaded_at=SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00+00:00"),
        locked_by_eval_id=locked_by,
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeDatasetsClient(
             [{"id": ds_id, "name": "DS", "description": "", "example_count": 5, "created_at": "t"}]
         )), \
         patch.object(
             eval_routes, "_dataset_run_summaries",
             new=AsyncMock(return_value={ds_id: {"experiment_count": 3, "last_run_at": "t2", "last_run_by": "bob@okta.com"}}),
         ), \
         patch.object(eval_routes, "_dataset_metadata", new=AsyncMock(return_value={ds_id: meta_row})), \
         patch.object(eval_routes, "_dataset_experiment_previews", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_active_runs", new=AsyncMock(return_value={})):
        result = await eval_routes.eval_list_datasets(
            all=True, principal=_principal(), db=AsyncMock()
        )

    entry = result[0]
    assert entry["experiment_count"] == 3
    assert entry["last_run_at"] == "t2"
    assert entry["last_run_by"] == "bob@okta.com"
    assert entry["uploaded_by"] == "alice@okta.com"
    assert entry["uploaded_at"] == "2026-01-01T00:00:00+00:00"
    assert entry["active_run"] == {"eval_id": str(locked_by)}
    # session_count is kept as a value-equal alias of experiment_count (flagged in review:
    # the existing web client reads ds.session_count, previously always None here — dropping
    # the key outright would silently zero out that rendering rather than improving it).
    assert entry["session_count"] == entry["experiment_count"] == 3


async def test_list_datasets_keeps_callers_latest_run_when_another_user_ran_later():
    ds_id = str(uuid.uuid4())
    alice_run = {"eval_id": "alice-earlier", "status": "completed"}
    bob_run = {"eval_id": "bob-newer", "status": "error"}

    async def previews(_db, _ids, limit=5, created_by=None):
        if created_by == "alice@okta.com":
            assert limit == 1
            return {ds_id: [alice_run]}
        return {ds_id: [bob_run, alice_run]}

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeDatasetsClient(
             [{"id": ds_id, "name": "Shared", "example_count": 1}]
         )), \
         patch.object(eval_routes, "_dataset_run_summaries", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_metadata", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_experiment_previews", new=previews), \
         patch.object(eval_routes, "_dataset_active_runs", new=AsyncMock(return_value={})):
        result = await eval_routes.eval_list_datasets(
            all=True, principal=_principal(), db=AsyncMock()
        )

    assert result[0]["experiments"][0] == bob_run
    assert result[0]["my_latest_experiment"] == alice_run


async def test_list_datasets_active_run_is_none_when_not_locked():
    ds_id = str(uuid.uuid4())
    meta_row = SimpleNamespace(
        dataset_id=ds_id, uploaded_by="alice@okta.com",
        uploaded_at=SimpleNamespace(isoformat=lambda: "t"), locked_by_eval_id=None,
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeDatasetsClient(
             [{"id": ds_id, "name": "DS", "example_count": 1}]
         )), \
         patch.object(eval_routes, "_dataset_run_summaries", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_metadata", new=AsyncMock(return_value={ds_id: meta_row})), \
         patch.object(eval_routes, "_dataset_experiment_previews", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_active_runs", new=AsyncMock(return_value={})):
        result = await eval_routes.eval_list_datasets(
            all=True, principal=_principal(), db=AsyncMock()
        )

    assert result[0]["active_run"] is None


async def test_list_datasets_uploaded_by_is_none_for_a_dataset_never_recorded():
    """A dataset that predates BTGAI-3313's write path (or was created some other way) has
    no StudioDataset row — uploaded_by/uploaded_at are None, not a crash."""
    ds_id = str(uuid.uuid4())

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeDatasetsClient(
             [{"id": ds_id, "name": "DS", "example_count": 1}]
         )), \
         patch.object(eval_routes, "_dataset_run_summaries", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_metadata", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_experiment_previews", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_active_runs", new=AsyncMock(return_value={})):
        result = await eval_routes.eval_list_datasets(
            all=True, principal=_principal(), db=AsyncMock()
        )

    assert result[0]["uploaded_by"] is None
    assert result[0]["uploaded_at"] is None
    assert result[0]["active_run"] is None
    assert result[0]["experiments"] == []


# ── _dataset_experiment_previews (BTGAI-3420) ─────────────────────────────────────


def _job_for_preview(dataset_id, eval_id=None, created_at=None, rerun_of=None):
    from datetime import datetime, timezone

    return _job(
        eval_id=eval_id or uuid.uuid4(), dataset_id=dataset_id,
        created_at=created_at or datetime.now(timezone.utc), rerun_of=rerun_of,
    )


class _PreviewDb:
    """Dispatches on which query shape ran -- the dataset_id-scoped, ROW_NUMBER()-windowed
    page query (BTGAI-3420, fixed on review to cap top-N per dataset IN SQL rather than in
    Python -- see _dataset_experiment_previews' own docstring) vs. the eval_id-scoped
    ancestor batch-fetch -- and counts execute() calls so a test can assert the total stays
    at exactly 2 regardless of how many datasets/reruns are involved.

    Actually replicates the windowing a real Postgres ROW_NUMBER() OVER (PARTITION BY
    dataset_id ORDER BY created_at DESC) would apply, keyed off `limit` parsed out of the
    rendered SQL's bound params -- a fake that just handed back every row regardless of the
    cap would defeat the entire point of testing this query (that's exactly the shape the
    review comment on PR #839 caught: the cap moved from Python into SQL, so a fake that
    doesn't apply it can't catch a regression back to fetch-everything).
    """

    def __init__(self, jobs=None, ancestors=None):
        self._jobs = jobs or []
        self._ancestors = ancestors or []
        self.execute_calls = 0

    async def execute(self, stmt, params=None):
        self.execute_calls += 1
        sql, bound = render(stmt, params)

        class _Result:
            def __init__(self, rows):
                self._rows = rows

            def scalars(self):
                return self

            def all(self):
                return self._rows

        if "eval_jobs.eval_id IN" in sql and "rank" not in sql:
            return _Result(self._ancestors)
        if "anon_1.rank <=" in sql or "row_number() OVER" in sql:
            rank_limit = bound["rank"]
            by_dataset: Dict[str, List] = {}
            # Newest-first per dataset, exactly what ORDER BY dataset_id, created_at DESC
            # inside the real window function guarantees before RANK is assigned.
            for job in sorted(self._jobs, key=lambda j: (j.dataset_id, -(j.created_at.timestamp()))):
                bucket = by_dataset.setdefault(job.dataset_id, [])
                if len(bucket) < rank_limit:
                    bucket.append(job)
            capped = [job for jobs in by_dataset.values() for job in jobs]
            return _Result(capped)
        raise AssertionError(f"unexpected SQL: {sql[:200]}")


async def test_dataset_experiment_previews_returns_empty_dict_for_no_ids():
    db = _PreviewDb()
    assert await eval_routes._dataset_experiment_previews(db, []) == {}
    assert db.execute_calls == 0


async def test_dataset_experiment_previews_can_scope_latest_run_to_creator():
    class _CaptureDb:
        async def execute(self, stmt, params=None):
            self.sql, self.bound = render(stmt, params)
            return _AllResult([])

    db = _CaptureDb()
    await eval_routes._dataset_experiment_previews(
        db, [str(uuid.uuid4())], limit=1, created_by="alice@okta.com"
    )

    assert "created_by" in db.sql
    assert "alice@okta.com" in db.bound.values()


async def test_dataset_experiment_previews_caps_at_limit_newest_first():
    """8 experiments for one dataset, default limit=5 -- only the 5 newest survive, in the
    order the DB already returned them (order_by does the real sorting; this just caps)."""
    from datetime import datetime, timedelta, timezone

    ds_id = str(uuid.uuid4())
    base = datetime.now(timezone.utc)
    # Newest-first, matching what ORDER BY dataset_id, created_at DESC actually returns.
    jobs = [
        _job_for_preview(ds_id, created_at=base - timedelta(hours=i))
        for i in range(8)
    ]
    db = _PreviewDb(jobs=jobs)

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    assert len(previews[ds_id]) == 5
    assert [e["eval_id"] for e in previews[ds_id]] == [str(j.eval_id) for j in jobs[:5]]


async def test_dataset_experiment_previews_empty_list_for_a_dataset_with_no_experiments():
    ds_id = str(uuid.uuid4())
    db = _PreviewDb(jobs=[])

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    assert previews == {}  # no key at all -- eval_list_datasets' own .get(id, []) covers this


async def test_dataset_experiment_previews_includes_skill_ids_and_eval_type():
    ds_id = str(uuid.uuid4())
    job = _job_for_preview(ds_id)
    job.skill_ids = ["skill-1", "skill-2"]
    job.eval_type = "full_quality"
    db = _PreviewDb(jobs=[job])

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    entry = previews[ds_id][0]
    assert entry["skill_ids"] == ["skill-1", "skill-2"]
    assert entry["eval_type"] == "full_quality"


async def test_dataset_experiment_previews_omits_langsmith_only_fields():
    """Strict subset of eval_dataset_experiments' shape -- no start_time/run_count/
    test_run_number, since those require a per-dataset LangSmith call this helper must
    never make. `name` is NOT excluded here (unlike those three): it's sourced from
    EvalJob.name, a LOCAL column written at run-creation time, not from LangSmith --
    see test_dataset_experiment_previews_includes_the_name_written_at_run_creation_time."""
    ds_id = str(uuid.uuid4())
    db = _PreviewDb(jobs=[_job_for_preview(ds_id)])

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    entry = previews[ds_id][0]
    assert "start_time" not in entry
    assert "run_count" not in entry
    assert "test_run_number" not in entry
    assert "created_at" in entry  # substitutes for start_time


async def test_dataset_experiment_previews_includes_the_name_written_at_run_creation_time():
    ds_id = str(uuid.uuid4())
    job = _job_for_preview(ds_id)
    job.name = "routing-eval-billing-1790335214"
    db = _PreviewDb(jobs=[job])

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    assert previews[ds_id][0]["name"] == "routing-eval-billing-1790335214"


async def test_dataset_experiment_previews_includes_delta_for_a_rerun():
    ds_id = str(uuid.uuid4())
    ancestor_id = uuid.uuid4()
    ancestor = _job(eval_id=ancestor_id, total=10, correct=7, avg_correctness=0.7, avg_hallucination=0.6)
    job = _job_for_preview(ds_id, rerun_of=ancestor_id)
    job.total, job.correct, job.avg_correctness, job.avg_hallucination = 10, 9, 0.8, 0.9
    db = _PreviewDb(jobs=[job], ancestors=[ancestor])

    previews = await eval_routes._dataset_experiment_previews(db, [ds_id])

    entry = previews[ds_id][0]
    assert entry["previous_eval_id"] == str(ancestor_id)
    assert entry["delta"]["routing_accuracy"] == 0.2


async def test_dataset_experiment_previews_query_count_stays_bounded_across_many_datasets():
    """3 datasets, several reruns spread across them -- exactly 2 execute() calls total, not
    2-per-dataset and not N-per-rerun."""
    ds_ids = [str(uuid.uuid4()) for _ in range(3)]
    ancestor_ids = [uuid.uuid4() for _ in range(2)]
    ancestors = [_job(eval_id=aid) for aid in ancestor_ids]
    jobs = [
        _job_for_preview(ds_ids[0], rerun_of=ancestor_ids[0]),
        _job_for_preview(ds_ids[1], rerun_of=ancestor_ids[1]),
        _job_for_preview(ds_ids[2], rerun_of=None),
    ]
    db = _PreviewDb(jobs=jobs, ancestors=ancestors)

    previews = await eval_routes._dataset_experiment_previews(db, ds_ids)

    assert db.execute_calls == 2
    assert len(previews) == 3
    assert sum(1 for ds_id in ds_ids if previews[ds_id][0]["delta"] is not None) == 2


async def test_dataset_experiment_previews_never_calls_langsmith():
    ds_id = str(uuid.uuid4())
    db = _PreviewDb(jobs=[_job_for_preview(ds_id)])

    with patch.object(eval_routes.httpx, "AsyncClient") as mock_ctor:
        await eval_routes._dataset_experiment_previews(db, [ds_id])

    mock_ctor.assert_not_called()


# ── eval_dataset_experiments ─────────────────────────────────────────────────────


class _FakeSessionsClient:
    def __init__(self, sessions):
        self._sessions = sessions

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, **kwargs):
        class _Resp:
            def __init__(self, body):
                self._body = body

            def raise_for_status(self):
                pass

            def json(self):
                return self._body

        return _Resp(self._sessions)


def _job(
    eval_id=None, experiment_id=None, status="completed", total=10, completed=10,
    correct=8, avg_correctness=0.9, avg_hallucination=0.95, skill_ids=None, skill_names=None,
    eval_type="routing_quality", created_by="alice@okta.com", rerun_of=None,
    dataset_id=None, created_at=None, description=None, name=None,
):
    """A SimpleNamespace shaped exactly like the EvalJob attributes _eval_job_metrics and
    eval_dataset_experiments' own field-mapping actually read — every test in this section
    goes through this one fixture so a future EvalJob attribute rename only needs one edit.
    """
    return SimpleNamespace(
        eval_id=eval_id or uuid.uuid4(), experiment_id=experiment_id, status=status,
        total=total, completed=completed, correct=correct, avg_correctness=avg_correctness,
        avg_hallucination=avg_hallucination, skill_ids=skill_ids or [], skill_names=skill_names or [],
        eval_type=eval_type, created_by=created_by, rerun_of=rerun_of,
        dataset_id=dataset_id, created_at=created_at, description=description, name=name,
    )


class _JobLookupDb:
    """Backs BOTH EvalJob queries eval_dataset_experiments now issues: the experiment_id
    lookup (existing) and the rerun_of-ancestor eval_id lookup (BTGAI-3237's metrics/delta
    addition) — dispatches on which column the WHERE clause filters, tracks how many
    `execute()` calls happen at all so a test can assert the query count stays bounded
    (exactly 2, never N-per-row) regardless of page size or how many rows are reruns.
    """

    def __init__(self, jobs=None, ancestors=None):
        self._jobs = jobs or []
        self._ancestors = {a.eval_id: a for a in (ancestors or [])}
        self.execute_calls = 0

    async def execute(self, stmt, params=None):
        self.execute_calls += 1
        sql, _bound = render(stmt, params)

        class _ScalarsResult:
            def __init__(self, rows):
                self._rows = rows

            def scalars(self):
                return self

            def all(self):
                return self._rows

        if "eval_jobs.experiment_id IN" in sql:
            return _ScalarsResult(self._jobs)
        if "eval_jobs.eval_id IN" in sql:
            # This fake doesn't need to inspect the exact bound ids -- it only has the
            # ancestors it was constructed with, which is already exactly the set a test
            # wired up as "reachable" for this query.
            return _ScalarsResult(list(self._ancestors.values()))
        raise AssertionError(f"unexpected SQL: {sql[:160]}")


async def test_dataset_experiments_merges_job_state_for_a_matching_session():
    session_id = str(uuid.uuid4())
    eval_id = uuid.uuid4()
    job = _job(
        eval_id=eval_id, experiment_id=session_id, skill_ids=["skill-1"],
        skill_names=["legal"], eval_type="full_quality",
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id, "name": "exp-1"}]
         )):
        result = await eval_routes.eval_dataset_experiments(
            str(uuid.uuid4()), db=_JobLookupDb([job])
        )

    entry = result[0]
    assert entry["eval_id"] == str(eval_id)
    assert entry["status"] == "completed"
    assert entry["total"] == 10
    assert entry["skill_ids"] == ["skill-1"]
    assert entry["skill_names"] == ["legal"]
    assert entry["eval_type"] == "full_quality"
    assert entry["created_by"] == "alice@okta.com"


async def test_dataset_experiments_omits_job_fields_for_a_session_with_no_local_job():
    """A session from before local-DB tracking existed — status/progress/eval_id/metrics are
    all None, not an error and not a fabricated 0.0."""
    session_id = str(uuid.uuid4())

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id, "name": "legacy-exp"}]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([]))

    entry = result[0]
    assert entry["eval_id"] is None
    assert entry["status"] is None
    assert entry["created_by"] is None
    assert entry["skill_ids"] is None
    assert entry["eval_type"] is None
    assert entry["metrics"] is None
    assert entry["previous_eval_id"] is None
    assert entry["delta"] is None


async def test_dataset_experiments_passes_limit_and_offset_through_to_langsmith():
    captured = {}

    class _CapturingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, **kwargs):
            captured.update(kwargs.get("params", {}))

            class _Resp:
                def raise_for_status(self):
                    pass

                def json(self):
                    return []

            return _Resp()

    with _configured(), patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _CapturingClient()):
        await eval_routes.eval_dataset_experiments(
            str(uuid.uuid4()), limit=200, offset=40, db=_JobLookupDb([])
        )

    assert captured["limit"] == 200
    assert captured["offset"] == 40


async def test_dataset_experiments_clamps_an_oversized_limit_before_calling_langsmith():
    """A caller-supplied limit above 500 is clamped, not passed straight through -- this is
    exactly what let limit=1000 reach LangSmith unbounded and come back as a 500 (real bug,
    reported against /api/eval/datasets/{id}/experiments?limit=1000)."""
    captured = {}

    class _CapturingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, **kwargs):
            captured.update(kwargs.get("params", {}))

            class _Resp:
                def raise_for_status(self):
                    pass

                def json(self):
                    return []

            return _Resp()

    with _configured(), patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _CapturingClient()):
        await eval_routes.eval_dataset_experiments(
            str(uuid.uuid4()), limit=1000, offset=-5, db=_JobLookupDb([])
        )

    assert captured["limit"] == 500
    assert captured["offset"] == 0


class _RejectingSessionsClient:
    """Fakes LangSmith answering /sessions with a 4xx/5xx -- raise_for_status() raises the
    real httpx.HTTPStatusError a live LangSmith rejection would, so this test proves the
    route actually catches it rather than letting it propagate as an unhandled exception."""

    def __init__(self, status_code=400, body="limit must be <= 100"):
        self._status_code = status_code
        self._body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, **kwargs):
        import httpx as httpx_module

        request = httpx_module.Request("GET", url)
        response = httpx_module.Response(
            self._status_code, text=self._body, request=request
        )

        def _raise():
            raise httpx_module.HTTPStatusError(
                f"{self._status_code}", request=request, response=response
            )

        response.raise_for_status = _raise
        return response


async def test_dataset_experiments_returns_a_clean_error_when_langsmith_rejects_the_request():
    """The actual reported bug: LangSmith rejecting a request (e.g. an oversized limit) must
    surface as a proper HTTPException, never a bare 500 with no detail."""
    with _configured(), patch.object(
        eval_routes.httpx, "AsyncClient", lambda *a, **k: _RejectingSessionsClient(400, "bad limit")
    ):
        with pytest.raises(eval_routes.HTTPException) as exc_info:
            await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([]))

    assert exc_info.value.status_code == 502
    assert "bad limit" in exc_info.value.detail


async def test_dataset_experiments_returns_a_clean_error_on_a_langsmith_network_failure():
    class _UnreachableClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, **kwargs):
            raise eval_routes.httpx.ConnectError("connection refused")

    with _configured(), patch.object(
        eval_routes.httpx, "AsyncClient", lambda *a, **k: _UnreachableClient()
    ):
        with pytest.raises(eval_routes.HTTPException) as exc_info:
            await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([]))

    assert exc_info.value.status_code == 502


# ── eval_dataset_experiments: metrics/delta (BTGAI-3237) ─────────────────────────


async def test_dataset_experiments_metrics_match_eval_job_metrics_exactly():
    """Same helper eval_experiment_results calls -- must be byte-for-byte the same values,
    not a parallel reimplementation that could silently drift."""
    session_id = str(uuid.uuid4())
    job = _job(experiment_id=session_id, total=10, correct=9, avg_correctness=0.8, avg_hallucination=0.7)

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([job]))

    assert result[0]["metrics"] == eval_routes._eval_job_metrics(job)
    assert result[0]["metrics"] == {"routing_accuracy": 0.9, "correctness": 0.8, "hallucination": 0.7}


async def test_dataset_experiments_metrics_for_a_running_job_reflect_partial_progress():
    """A running job has total/correct so far, no final avg_correctness/avg_hallucination yet
    -- routing_accuracy is present, the LLM-judged metrics are absent (None), not zero."""
    session_id = str(uuid.uuid4())
    job = _job(
        experiment_id=session_id, status="running", total=20, completed=8, correct=6,
        avg_correctness=None, avg_hallucination=None,
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([job]))

    entry = result[0]
    assert entry["status"] == "running"
    assert entry["metrics"]["routing_accuracy"] == 0.3
    assert "correctness" not in entry["metrics"]
    assert "hallucination" not in entry["metrics"]


async def test_dataset_experiments_metrics_for_a_failed_job_with_zero_total_omits_routing_accuracy():
    """total == 0 (errored before a single run completed) must not divide-by-zero or report
    a fabricated 0% routing accuracy -- the key is simply absent."""
    session_id = str(uuid.uuid4())
    job = _job(
        experiment_id=session_id, status="error", total=0, completed=0, correct=0,
        avg_correctness=None, avg_hallucination=None,
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([job]))

    assert result[0]["metrics"] == {}


async def test_dataset_experiments_includes_delta_when_rerun_of_ancestor_is_present():
    session_id = str(uuid.uuid4())
    ancestor_id = uuid.uuid4()
    ancestor = _job(eval_id=ancestor_id, total=10, correct=7, avg_correctness=0.7, avg_hallucination=0.6)
    job = _job(
        experiment_id=session_id, total=10, correct=9, avg_correctness=0.8,
        avg_hallucination=0.9, rerun_of=ancestor_id,
    )

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(
            str(uuid.uuid4()), db=_JobLookupDb([job], ancestors=[ancestor])
        )

    entry = result[0]
    assert entry["previous_eval_id"] == str(ancestor_id)
    assert entry["delta"] == eval_routes._eval_metrics_delta(entry["metrics"], eval_routes._eval_job_metrics(ancestor))
    assert entry["delta"]["routing_accuracy"] == 0.2


async def test_dataset_experiments_omits_delta_when_rerun_of_is_null():
    session_id = str(uuid.uuid4())
    job = _job(experiment_id=session_id, rerun_of=None)

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=_JobLookupDb([job]))

    assert result[0]["previous_eval_id"] is None
    assert result[0]["delta"] is None


async def test_dataset_experiments_omits_delta_when_the_ancestor_row_is_missing():
    """rerun_of points at an eval_id, but that ancestor's EvalJob row can't be found (e.g.
    hard-deleted) -- delta is omitted, not a crash or a delta against nothing."""
    session_id = str(uuid.uuid4())
    job = _job(experiment_id=session_id, rerun_of=uuid.uuid4())

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": session_id}]
         )):
        result = await eval_routes.eval_dataset_experiments(
            str(uuid.uuid4()), db=_JobLookupDb([job], ancestors=[])
        )

    assert result[0]["previous_eval_id"] is None
    assert result[0]["delta"] is None


async def test_dataset_experiments_query_count_stays_bounded_regardless_of_page_size():
    """Exactly 2 execute() calls -- one experiment_id lookup, one ancestor eval_id lookup --
    for a page of 5 rows where 3 are reruns of 3 different ancestors. Never N-per-row."""
    session_ids = [str(uuid.uuid4()) for _ in range(5)]
    ancestor_ids = [uuid.uuid4() for _ in range(3)]
    ancestors = [_job(eval_id=aid) for aid in ancestor_ids]
    jobs = [
        _job(experiment_id=session_ids[0], rerun_of=ancestor_ids[0]),
        _job(experiment_id=session_ids[1], rerun_of=ancestor_ids[1]),
        _job(experiment_id=session_ids[2], rerun_of=ancestor_ids[2]),
        _job(experiment_id=session_ids[3], rerun_of=None),
        _job(experiment_id=session_ids[4], rerun_of=None),
    ]
    db = _JobLookupDb(jobs, ancestors=ancestors)

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": sid} for sid in session_ids]
         )):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=db)

    assert db.execute_calls == 2
    assert len(result) == 5
    assert sum(1 for r in result if r["delta"] is not None) == 3


async def test_dataset_experiments_query_count_is_one_when_no_row_is_a_rerun():
    """No rerun_of anywhere on the page -- the ancestor query is skipped entirely, not just
    issued with an empty IN (...)."""
    session_ids = [str(uuid.uuid4()) for _ in range(3)]
    jobs = [_job(experiment_id=sid, rerun_of=None) for sid in session_ids]
    db = _JobLookupDb(jobs)

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient(
             [{"id": sid} for sid in session_ids]
         )):
        await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=db)

    assert db.execute_calls == 1


async def test_dataset_experiments_query_count_is_zero_when_no_sessions_are_returned():
    db = _JobLookupDb([])

    with _configured(), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient([])):
        result = await eval_routes.eval_dataset_experiments(str(uuid.uuid4()), db=db)

    assert result == []
    assert db.execute_calls == 0


# ── eval_dataset_questions ───────────────────────────────────────────────────────


async def test_dataset_questions_returns_the_examples_shape():
    example = {
        "id": "ex-1", "inputs": {"messages": []}, "outputs": {"expected_answer": "a"},
        "metadata": {"topic": "billing"}, "created_at": "t",
    }

    with _configured(), patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeSessionsClient([example])):
        result = await eval_routes.eval_dataset_questions(str(uuid.uuid4()))

    assert result == [example]


async def test_dataset_questions_clamps_an_oversized_limit_before_calling_langsmith():
    captured = {}

    class _CapturingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, **kwargs):
            captured.update(kwargs.get("params", {}))

            class _Resp:
                def raise_for_status(self):
                    pass

                def json(self):
                    return []

            return _Resp()

    with _configured(), patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _CapturingClient()):
        await eval_routes.eval_dataset_questions(str(uuid.uuid4()), limit=1000, offset=-5)

    assert captured["limit"] == 500
    assert captured["offset"] == 0


async def test_dataset_questions_returns_a_clean_error_when_langsmith_rejects_the_request():
    with _configured(), patch.object(
        eval_routes.httpx, "AsyncClient", lambda *a, **k: _RejectingSessionsClient(400, "bad limit")
    ):
        with pytest.raises(eval_routes.HTTPException) as exc_info:
            await eval_routes.eval_dataset_questions(str(uuid.uuid4()))

    assert exc_info.value.status_code == 502
    assert "bad limit" in exc_info.value.detail


# ── active_runs (BTGAI-3366) ─────────────────────────────────────────────────────


async def _list_with_live_runs(live, caller_email, locked_by=None):
    ds_id = "ds-live"
    meta_row = SimpleNamespace(
        dataset_id=ds_id, uploaded_by="alice@okta.com",
        uploaded_at=SimpleNamespace(isoformat=lambda: "t"), locked_by_eval_id=locked_by,
    )
    principal = SimpleNamespace(email=caller_email)
    with _configured(), \
         patch.object(eval_routes, "Principal", SimpleNamespace), \
         patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: _FakeDatasetsClient(
             [{"id": ds_id, "name": "DS", "example_count": 1}]
         )), \
         patch.object(eval_routes, "_dataset_run_summaries", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_metadata", new=AsyncMock(return_value={ds_id: meta_row})), \
         patch.object(eval_routes, "_dataset_experiment_previews", new=AsyncMock(return_value={})), \
         patch.object(eval_routes, "_dataset_active_runs", new=AsyncMock(return_value={ds_id: live})):
        return (await eval_routes.eval_list_datasets(all=True, db=AsyncMock(), principal=principal))[0]


async def test_another_users_queue_run_is_listed_but_does_not_block_the_caller():
    live = [{"eval_id": "e-bob", "status": "running", "created_by": "bob@okta.com"}]
    entry = await _list_with_live_runs(live, "alice@okta.com")
    assert entry["active_runs"] == live
    assert entry["active_run"] is None


async def test_the_callers_own_queue_run_is_their_active_run():
    live = [
        {"eval_id": "e-bob", "status": "running", "created_by": "bob@okta.com"},
        {"eval_id": "e-alice", "status": "queued", "created_by": "alice@okta.com"},
    ]
    entry = await _list_with_live_runs(live, "alice@okta.com")
    assert entry["active_run"] == {"eval_id": "e-alice"}


async def test_an_in_process_lock_still_blocks_everyone():
    locked_by = uuid.uuid4()
    entry = await _list_with_live_runs([], "alice@okta.com", locked_by=locked_by)
    assert entry["active_run"] == {"eval_id": str(locked_by)}
