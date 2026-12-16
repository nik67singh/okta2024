"""Unit tests for the `_audit()` wiring added to `eval_routes` mutating handlers.

Mirrors the pattern in `tests/test_skills_audit.py` / `tests/rag/test_routes_audit.py`:
each handler is exercised directly (bypassing the FastAPI/HTTP layer) with LangSmith
HTTP calls faked (as in `tests/test_eval_hitl_bleed.py`) and the DB/background task
machinery patched out, then `eval_routes.audit` — the generalized `util.audit.audit`
helper, as imported into this module — is patched so the emitted action/target/field
payload can be asserted without a real Postgres connection or a LangSmith instance.

Every handler calls the real (unmocked) `eval_routes._audit` wrapper, which adds the
`eval_audit=True` field before delegating to the patched `audit()` — so
`kwargs["eval_audit"]` below verifies that tag, mirroring RAG's `rag_audit=True` and
skills' `skills_audit=True`.
"""
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import eval_routes
from middleware.rbac import Principal

ACTOR = "actor@okta.com"


def _principal(email=ACTOR, is_super_admin=False):
    return Principal(user_id=uuid.uuid4(), email=email, is_super_admin=is_super_admin, groups=[])


def _mock_db():
    """Bare AsyncSession stand-in for routes that only need execute()/commit() to not raise —
    _record_dataset's INSERT ... ON CONFLICT DO NOTHING has no return value these tests assert
    on, so a plain AsyncMock is enough (unlike test_skills_audit.py's _mock_db, which also wires
    up db.refresh's side effect, not needed here)."""
    return AsyncMock()


class _FakeResponse:
    def __init__(self, json_body=None, status_code=200):
        self._json = json_body or {}
        self.status_code = status_code

    def json(self):
        return self._json

    def raise_for_status(self):
        pass


class _FakeLsClient:
    """Dispatches LangSmith calls by method/URL substring, à la test_eval_hitl_bleed.py."""

    def __init__(self, *, dataset_id, dataset_name="My Dataset", examples=None):
        self.dataset_id = dataset_id
        self.dataset_name = dataset_name
        self.examples = examples if examples is not None else []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, **kwargs):
        if "/datasets" in url and "examples" not in url:
            return _FakeResponse({"id": self.dataset_id, "name": self.dataset_name})
        if "/examples/bulk" in url:
            return _FakeResponse({})
        raise AssertionError(f"unexpected POST {url}")

    async def get(self, url, **kwargs):
        if url.endswith(f"/datasets/{self.dataset_id}"):
            return _FakeResponse({"id": self.dataset_id, "name": self.dataset_name})
        if "/examples" in url:
            return _FakeResponse(self.examples)
        raise AssertionError(f"unexpected GET {url}")

    async def delete(self, url, **kwargs):
        return _FakeResponse({})


def _patched_ls(client):
    return patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: client)


def _configured():
    """LangSmith config checks pass."""
    return patch.multiple(
        eval_routes,
        LANGCHAIN_API_KEY="test-key",
        LANGSMITH_ENDPOINT="https://example.com",
    )


# ── eval_dataset.create (POST /datasets) ──────────────────────────────────────


async def test_create_dataset_emits_audit_event():
    dataset_id = str(uuid.uuid4())
    client = _FakeLsClient(dataset_id=dataset_id, dataset_name="Billing QA")

    with _configured(), _patched_ls(client), patch.object(eval_routes, "audit") as audit_mock:
        await eval_routes.eval_create_dataset(
            eval_routes.CreateDatasetRequest(name="Billing QA", description="desc"),
            db=_mock_db(),
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_dataset.create"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "eval_dataset"
    assert kwargs["target_id"] == dataset_id
    assert kwargs["after"]["name"] == "Billing QA"
    assert kwargs["eval_audit"] is True


async def test_create_dataset_records_a_studio_dataset_row():
    """BTGAI-3313: the new StudioDataset row must be written (and committed) once the
    LangSmith dataset exists, before the audit call — not just logged."""
    dataset_id = str(uuid.uuid4())
    client = _FakeLsClient(dataset_id=dataset_id, dataset_name="Billing QA")
    db = _mock_db()

    with _configured(), _patched_ls(client), \
         patch.object(eval_routes, "_record_dataset", new=AsyncMock()) as record_mock, \
         patch.object(eval_routes, "audit"):
        await eval_routes.eval_create_dataset(
            eval_routes.CreateDatasetRequest(name="Billing QA", description="desc"),
            db=db,
            principal=_principal(),
        )

    record_mock.assert_called_once_with(
        db, dataset_id=dataset_id, name="Billing QA", description="desc", uploaded_by=ACTOR
    )
    db.commit.assert_awaited()


# ── eval_dataset.create (POST /datasets/upload) ───────────────────────────────


async def test_upload_dataset_emits_audit_event():
    dataset_id = str(uuid.uuid4())
    client = _FakeLsClient(dataset_id=dataset_id, dataset_name="Uploaded")

    upload = MagicMock()
    upload.filename = "rows.csv"
    upload.read = AsyncMock(return_value=b"input,output\nhello,world\n")

    with _configured(), _patched_ls(client), patch.object(eval_routes, "audit") as audit_mock:
        result = await eval_routes.eval_upload_dataset(
            file=upload,
            name="Uploaded",
            description="desc",
            db=_mock_db(),
            principal=_principal(),
        )

    assert result["examples_created"] == 1
    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_dataset.create"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "eval_dataset"
    assert kwargs["target_id"] == dataset_id
    assert kwargs["after"]["examples_created"] == 1
    assert kwargs["eval_audit"] is True


async def test_upload_dataset_records_a_studio_dataset_row():
    """BTGAI-3313: same as the create-dataset path — the StudioDataset row must be
    written and committed before the examples are bulk-inserted into LangSmith."""
    dataset_id = str(uuid.uuid4())
    client = _FakeLsClient(dataset_id=dataset_id, dataset_name="Uploaded")
    db = _mock_db()

    upload = MagicMock()
    upload.filename = "rows.csv"
    upload.read = AsyncMock(return_value=b"input,output\nhello,world\n")

    with _configured(), _patched_ls(client), \
         patch.object(eval_routes, "_record_dataset", new=AsyncMock()) as record_mock, \
         patch.object(eval_routes, "audit"):
        await eval_routes.eval_upload_dataset(
            file=upload,
            name="Uploaded",
            description="desc",
            db=db,
            principal=_principal(),
        )

    record_mock.assert_called_once_with(
        db, dataset_id=dataset_id, name="Uploaded", description="desc", uploaded_by=ACTOR
    )
    db.commit.assert_awaited()


# ── eval_dataset.update (PUT /datasets/{id}/examples) ─────────────────────────


async def test_update_dataset_emits_audit_event():
    dataset_id = str(uuid.uuid4())
    client = _FakeLsClient(
        dataset_id=dataset_id,
        dataset_name="Existing",
        examples=[{"id": str(uuid.uuid4())}],
    )

    upload = MagicMock()
    upload.filename = "rows.csv"
    upload.read = AsyncMock(return_value=b"input,output\nhello,world\n")

    with _configured(), _patched_ls(client), patch.object(eval_routes, "audit") as audit_mock:
        await eval_routes.eval_update_dataset(
            dataset_id,
            file=upload,
            mode="replace",
            principal=_principal(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_dataset.update"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "eval_dataset"
    assert kwargs["target_id"] == dataset_id
    assert kwargs["mode"] == "replace"
    assert kwargs["examples_deleted"] == 1
    assert kwargs["examples_created"] == 1
    assert kwargs["dataset_name"] == "Existing"
    assert kwargs["eval_audit"] is True


# ── eval_job.run (POST /run-routing) ──────────────────────────────────────────


def _db_without_clones():
    """A session whose queries find no clone rows, so the counterpart lookup (BTGAI-3472)
    leaves the requested pool unchanged."""
    result = MagicMock()
    result.fetchall.return_value = []
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)
    return db


async def test_run_routing_emits_audit_event():
    skill_ids = [str(uuid.uuid4())]
    dataset_id = str(uuid.uuid4())

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    @asynccontextmanager
    async def _fake_session_local():
        yield mock_db

    request = MagicMock()
    request.cookies = {"okta1_session": "fake-session"}
    request.headers = {}

    async def _noop_eval_bg(*_args, **_kwargs):
        pass

    with _configured(), \
         patch.object(eval_routes, "AsyncSessionLocal", _fake_session_local), \
         patch.object(eval_routes, "_run_eval_background", _noop_eval_bg), \
         patch.object(eval_routes, "_extract_okta_one_session", return_value="fake-session"), \
         patch.object(eval_routes, "audit") as audit_mock:
        result = await eval_routes.eval_run_routing(
            eval_routes.RunRoutingEvalRequest(skill_ids=skill_ids, dataset_id=dataset_id),
            request=request,
            principal=_principal(),
            db=_db_without_clones(),
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_job.run"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "eval_job"
    assert kwargs["target_id"] == result["eval_id"]
    assert kwargs["skill_ids"] == skill_ids
    assert kwargs["dataset_id"] == dataset_id
    assert kwargs["eval_type"] == "routing_quality"
    assert kwargs["eval_audit"] is True


# ── eval_job.cancel (POST /cancel/{eval_id}) ──────────────────────────────────


async def test_cancel_eval_emits_audit_event():
    eval_id = str(uuid.uuid4())

    with patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value={"status": "running"})), \
         patch.object(eval_routes, "_update_eval_job", new=AsyncMock()), \
         patch.object(eval_routes, "audit") as audit_mock:
        await eval_routes.eval_cancel(eval_id, principal=_principal())

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "eval_job.cancel"
    assert args[1] == ACTOR
    assert kwargs["target_type"] == "eval_job"
    assert kwargs["target_id"] == eval_id
    assert kwargs["from_status"] == "running"
    assert kwargs["to_status"] == "cancelled"
    assert kwargs["eval_audit"] is True


async def test_cancel_eval_not_running_does_not_audit():
    eval_id = str(uuid.uuid4())

    with patch.object(eval_routes, "_get_eval_job", new=AsyncMock(return_value={"status": "completed"})), \
         patch.object(eval_routes, "audit") as audit_mock:
        result = await eval_routes.eval_cancel(eval_id, principal=_principal())

    assert result["status"] == "completed"
    audit_mock.assert_not_called()
