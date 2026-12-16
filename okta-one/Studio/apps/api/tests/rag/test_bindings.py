"""Unit tests for `rag.bindings`."""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from enums import CollectionSource, ConsumerKind
from rag import bindings
from tests.rag.conftest import TestUsers


@pytest.mark.asyncio
async def test_udp_with_collection_id_upserts():
    skill_id = uuid.uuid4()
    coll_id = str(uuid.uuid4())
    with patch.object(bindings, "_RAG_DB_AVAILABLE", True), \
         patch.object(bindings, "upsert_consumer_binding", new=AsyncMock(return_value={})) as up, \
         patch.object(bindings, "delete_consumer_binding", new=AsyncMock()) as dl:
        await bindings.sync_skill_binding(
            skill_id=skill_id,
            skill_name="UDP Skill",
            collection_id=coll_id,
            collection_source=CollectionSource.UDP,
            actor="user@okta.com",
        )

    dl.assert_not_awaited()
    up.assert_awaited_once_with(
        ConsumerKind.Skill, str(skill_id), "UDP Skill", coll_id, "user@okta.com"
    )


@pytest.mark.parametrize(
    "collection_source, collection_id",
    [
        (CollectionSource.Kendra, "abcd-1234"),
        (CollectionSource.UDP, None),
        (None, None),
    ],
    ids=["kendra-source", "udp-no-id", "legacy-null"],
)
@pytest.mark.asyncio
async def test_non_udp_or_missing_id_deletes(collection_source, collection_id):
    skill_id = uuid.uuid4()
    with patch.object(bindings, "_RAG_DB_AVAILABLE", True), \
         patch.object(bindings, "upsert_consumer_binding", new=AsyncMock()) as up, \
         patch.object(bindings, "delete_consumer_binding", new=AsyncMock(return_value=True)) as dl:
        await bindings.sync_skill_binding(
            skill_id=skill_id,
            skill_name="Skill",
            collection_id=collection_id,
            collection_source=collection_source,
            actor="user@okta.com",
        )

    up.assert_not_awaited()
    dl.assert_awaited_once_with(
        ConsumerKind.Skill, str(skill_id), "user@okta.com"
    )


@pytest.mark.asyncio
async def test_upsert_executes_insert_and_commits(session_factory):
    factory, session = session_factory
    row = MagicMock()
    row.consumer_kind = ConsumerKind.Skill.value
    row.consumer_external_id = "ext-1"
    row.consumer_name = "Skill"
    row.collection_id = uuid.uuid4()
    row.created_by = "user@okta.com"
    row.created_at = None
    row.updated_by = "user@okta.com"
    row.updated_at = None
    select_result = MagicMock()
    select_result.scalar_one = MagicMock(return_value=row)
    session.execute.side_effect = [MagicMock(), select_result]

    with patch.object(bindings, "RagSessionLocal", factory), \
         patch.object(bindings, "audit") as audit:
        out = await bindings.upsert_consumer_binding(
            ConsumerKind.Skill, "ext-1", "Skill", str(row.collection_id), "user@okta.com"
        )

    assert session.execute.await_count == 2
    session.commit.assert_awaited_once()
    audit.assert_called_once()
    assert out["consumer_external_id"] == "ext-1"


@pytest.mark.asyncio
async def test_upsert_integrity_error_returns_409(session_factory):
    factory, session = session_factory
    session.execute.side_effect = IntegrityError("INSERT", {}, Exception("dup"))

    with patch.object(bindings, "RagSessionLocal", factory):
        with pytest.raises(HTTPException) as exc:
            await bindings.upsert_consumer_binding(
                ConsumerKind.Skill, "ext-1", "Skill", str(uuid.uuid4()), "user@okta.com"
            )

    assert exc.value.status_code == 409
    session.rollback.assert_awaited_once()


@pytest.mark.parametrize(
    "rowcount, expected_returned, audit_called",
    [(1, True, True), (0, False, False)],
)
@pytest.mark.asyncio
async def test_delete_returns_rowcount_bool(
    session_factory, rowcount, expected_returned, audit_called
):
    factory, session = session_factory
    result = MagicMock()
    result.rowcount = rowcount
    session.execute.side_effect = None
    session.execute.return_value = result

    with patch.object(bindings, "RagSessionLocal", factory), \
         patch.object(bindings, "audit") as audit:
        removed = await bindings.delete_consumer_binding(
            ConsumerKind.Skill, "ext-1", "user@okta.com"
        )

    assert removed is expected_returned
    assert audit.called is audit_called
