"""Unit tests for the audit() wiring in `rag.routes` CRUD/transition handlers.

Handlers are exercised directly (bypassing the FastAPI/HTTP layer), matching
the pattern used in `tests/rag/test_data_source_config.py`: an `AsyncSession`
is mocked via the `session_factory` fixture and `rag.routes.audit` (the
generalized `util.audit.audit` helper, as imported into this module) is
patched so we can assert on the emitted event's action/target/before/after
payload without depending on a real Postgres connection.

Every handler calls the real (unmocked) `rag.routes._audit` wrapper, which
adds the `rag_audit=True` field before delegating to the patched `audit()` —
so `kwargs["rag_audit"]` below verifies that tag survives now that routes
call the generalized helper directly instead of the legacy `rag.audit.audit`
shim.

`_sync_and_commit_ownership` is auto-mocked to succeed for every test in this
package (see `tests/rag/conftest.py::mock_sync_ownership`), and ownership
checks are bypassed by using a super-admin `Principal` where a handler needs
one (update/archive).
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import BackgroundTasks

from enums import TransitionStatus
from middleware.rbac import Principal
from rag import routes
from rag.models import DataCollectionConfig, DataSourceConfig


def _execute_sequence(*results):
    """execute() side_effect: yields each of `results` in order, then an empty result forever.

    Handlers typically issue one fetch query followed by metrics/membership
    lookups that are irrelevant to these audit assertions.
    """
    empty = MagicMock()
    empty.all.return_value = []
    empty.scalars.return_value.all.return_value = []
    empty.scalar_one_or_none.return_value = None
    remaining = list(results)

    def side_effect(*args, **kwargs):
        if remaining:
            return remaining.pop(0)
        return empty

    return side_effect


@pytest.mark.asyncio
async def test_create_data_source_emits_audit_event(session_factory):
    _, session = session_factory

    payload = routes.DataSourceIn(
        connector_id=str(uuid.uuid4()),
        connector_type="gdrive",
        name="Test DS",
        connector_values={"folderId": "should-not-leak"},
        tags=["t1"],
        owners=["owner@okta.com"],
    )
    principal = Principal(user_id=uuid.uuid4(), email="creator@okta.com", is_super_admin=False, groups=[])

    with patch.object(routes, "_get_identity_fields", new=AsyncMock(return_value=None)), \
         patch.object(routes, "audit") as audit_mock:
        result = await routes.create_data_source(payload=payload, principal=principal, db=session, studio_db=session)

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "data_source.create"
    assert args[1] == "creator@okta.com"
    assert kwargs["target_type"] == "data_source"
    assert kwargs["target_id"] == result["id"]
    assert kwargs["target_name"] == "Test DS"
    assert kwargs["after"]["name"] == "Test DS"
    assert "owner@okta.com" in kwargs["after"]["owners"]
    assert "connector_values" not in kwargs["after"]
    assert kwargs.get("rag_audit") is True


@pytest.mark.asyncio
async def test_update_data_source_emits_before_after_audit(session_factory):
    _, session = session_factory

    row = DataSourceConfig(
        id=uuid.uuid4(),
        connector_id=uuid.uuid4(),
        connector_type="gdrive",
        name="Old Name",
        description="Old desc",
        connector_values={"folderId": "secret-folder"},
        scope={"folderId": "secret-folder"},
        classification="INTERNAL",
        pii_handling="redact",
        chunking_strategy="smart",
        use_case=None,
        tags=["old"],
        owners=["owner@okta.com"],
        exclusion_filters=[],
        status=TransitionStatus.Draft,
        identity_hash=None,
        created_by="owner@okta.com",
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result))

    payload = routes.DataSourcePatch(name="New Name", description="New desc")
    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        result = await routes.update_data_source(
            str(row.id), payload, principal=principal, db=session, studio_db=session
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "data_source.update"
    assert args[1] == "owner@okta.com"
    assert kwargs["target_type"] == "data_source"
    assert kwargs["target_id"] == str(row.id)
    assert kwargs["target_name"] == "New Name"
    assert kwargs["before"]["name"] == "Old Name"
    assert kwargs["before"]["description"] == "Old desc"
    assert kwargs["after"]["name"] == "New Name"
    assert kwargs["after"]["description"] == "New desc"
    assert "connector_values" not in kwargs["before"]
    assert "connector_values" not in kwargs["after"]
    assert kwargs.get("rag_audit") is True
    assert result["name"] == "New Name"


@pytest.mark.asyncio
async def test_archive_data_source_emits_status_transition_audit(session_factory):
    _, session = session_factory
    row = DataSourceConfig(
        id=uuid.uuid4(),
        connector_id=uuid.uuid4(),
        connector_type="gdrive",
        name="DS",
        status=TransitionStatus.Draft,
        created_by="owner@okta.com",
        owners=["owner@okta.com"],
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result))

    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        result = await routes.archive_data_source(str(row.id), principal=principal, db=session, studio_db=session)

    assert result["status"] == TransitionStatus.Archived
    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "data_source.archive"
    assert args[1] == "owner@okta.com"
    assert kwargs["target_type"] == "data_source"
    assert kwargs["target_id"] == str(row.id)
    assert kwargs["target_name"] == "DS"
    assert kwargs["from_status"] == TransitionStatus.Draft
    assert kwargs["to_status"] == TransitionStatus.Archived
    assert kwargs.get("rag_audit") is True


@pytest.mark.asyncio
async def test_create_collection_emits_audit_event(session_factory):
    _, session = session_factory

    payload = routes.CollectionIn(
        name="Test Collection",
        description="desc",
        tags=["t1"],
        owners=["owner@okta.com"],
    )
    principal = Principal(user_id=uuid.uuid4(), email="creator@okta.com", is_super_admin=False, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        result = await routes.create_collection(payload, principal=principal, db=session, studio_db=session)

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "collection.create"
    assert args[1] == "creator@okta.com"
    assert kwargs["target_type"] == "collection"
    assert kwargs["target_id"] == result["id"]
    assert kwargs["target_name"] == "Test Collection"
    assert kwargs["after"]["name"] == "Test Collection"
    assert kwargs["after"]["version"] == 1
    assert kwargs.get("rag_audit") is True


@pytest.mark.asyncio
async def test_update_collection_in_place_emits_before_after_audit(session_factory):
    _, session = session_factory
    row = DataCollectionConfig(
        id=uuid.uuid4(),
        name="Old Collection",
        description="Old desc",
        version=1,
        internal_id=uuid.uuid4(),
        status=TransitionStatus.Draft,
        config={},
        data_source_ids=[],
        tags=["old"],
        owners=["owner@okta.com"],
        created_by="owner@okta.com",
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result))

    payload = routes.CollectionPatch(name="New Collection")
    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        result = await routes.update_collection(
            str(row.id), payload, principal=principal, db=session, studio_db=session
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "collection.update"
    assert kwargs["target_type"] == "collection"
    assert kwargs["target_id"] == str(row.id)
    assert kwargs["target_name"] == "New Collection"
    assert kwargs["before"]["name"] == "Old Collection"
    assert kwargs["after"]["name"] == "New Collection"
    assert kwargs.get("rag_audit") is True
    assert result["name"] == "New Collection"


@pytest.mark.asyncio
async def test_update_collection_forks_new_version_and_emits_fork_audit(session_factory):
    _, session = session_factory
    internal_id = uuid.uuid4()
    row = DataCollectionConfig(
        id=uuid.uuid4(),
        name="Active Collection",
        description="desc",
        version=1,
        internal_id=internal_id,
        status=TransitionStatus.Active,
        config={},
        data_source_ids=[],
        tags=[],
        owners=["owner@okta.com"],
        created_by="owner@okta.com",
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    max_version_result = MagicMock(scalar_one=MagicMock(return_value=1))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result, max_version_result))

    payload = routes.CollectionPatch(name="Forked Collection")
    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        result = await routes.update_collection(
            str(row.id), payload, principal=principal, db=session, studio_db=session
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "collection.fork"
    assert kwargs["target_type"] == "collection"
    assert kwargs["target_name"] == "Forked Collection"
    assert kwargs["parent_id"] == str(row.id)
    assert kwargs["internal_id"] == str(internal_id)
    assert kwargs["version"] == 2
    assert kwargs.get("rag_audit") is True
    assert result["name"] == "Forked Collection"
    assert result["id"] != str(row.id)


@pytest.mark.asyncio
async def test_transition_data_source_emits_audit_with_name(session_factory):
    """Regression guard for the `target_name` kwarg on `data_source.transition`.

    `transition_data_source` never mutates `row.name`, only `row.status` — so
    this also confirms `target_name` reflects the resource's name, not
    something transition-specific that could silently go missing or wrong
    without any other assertion catching it.
    """
    _, session = session_factory
    row = DataSourceConfig(
        id=uuid.uuid4(),
        connector_id=uuid.uuid4(),
        connector_type="gdrive",
        name="Transitioning DS",
        status=TransitionStatus.Draft,
        created_by="owner@okta.com",
        owners=["owner@okta.com"],
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result))

    payload = routes.DataSourceTransitionIn(status=TransitionStatus.PendingReview)
    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        await routes.transition_data_source(
            str(row.id), payload, BackgroundTasks(), principal=principal, db=session, studio_db=session
        )

    audit_mock.assert_called_once()
    args, kwargs = audit_mock.call_args
    assert args[0] == "data_source.transition"
    assert kwargs["target_type"] == "data_source"
    assert kwargs["target_id"] == str(row.id)
    assert kwargs["target_name"] == "Transitioning DS"
    assert kwargs["from_status"] == TransitionStatus.Draft
    assert kwargs["to_status"] == TransitionStatus.PendingReview
    assert kwargs.get("rag_audit") is True


@pytest.mark.asyncio
async def test_transition_collection_auto_approve_hops_emit_audit_with_name(session_factory):
    """Regression guard for `target_name` on the auto-approve hop-loop `collection.transition`
    events (draft -> pending_review -> approved -> active), which is a separate code path from
    the single-step transition and was previously missing `target_name` coverage entirely.
    """
    _, session = session_factory
    internal_id = uuid.uuid4()
    row = DataCollectionConfig(
        id=uuid.uuid4(),
        name="Auto-Approved Collection",
        description="desc",
        version=1,
        internal_id=internal_id,
        status=TransitionStatus.Draft,
        config={},
        data_source_ids=[],
        tags=[],
        owners=["owner@okta.com"],
        created_by="owner@okta.com",
    )
    fetch_result = MagicMock(scalar_one_or_none=MagicMock(return_value=row))
    session.execute = AsyncMock(side_effect=_execute_sequence(fetch_result))

    payload = routes.CollectionTransitionIn(status=TransitionStatus.PendingReview)
    principal = Principal(user_id=uuid.uuid4(), email="owner@okta.com", is_super_admin=True, groups=[])

    with patch.object(routes, "audit") as audit_mock:
        await routes.transition_collection(
            str(row.id), payload, principal=principal, db=session, studio_db=session
        )

    # draft -> pending_review -> approved -> active: one audit event per hop.
    assert audit_mock.call_count == 3
    for call in audit_mock.call_args_list:
        args, kwargs = call
        assert args[0] == "collection.transition"
        assert kwargs["target_type"] == "collection"
        assert kwargs["target_id"] == str(row.id)
        assert kwargs["target_name"] == "Auto-Approved Collection"
        assert kwargs.get("rag_audit") is True
