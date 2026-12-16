"""Collection mutations emit `audit` events, attributed to the authenticated admin."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import document_collections as dc
from schemas import (
    CreateCollectionRequest,
    UpdateCollectionRequest,
)

ADMIN = "real.admin@okta.com"
COLLECTION_ID = "11111111-1111-1111-1111-111111111111"


def _principal():
    return MagicMock(email=ADMIN)


def _result(*, scalar=None, rowcount=1):
    r = MagicMock()
    r.scalar_one_or_none.return_value = scalar
    r.rowcount = rowcount
    return r


def _collection():
    return MagicMock(
        collection_id=uuid.UUID(COLLECTION_ID),
        collection_name="Docs",
        collection_description="d",
        status="ready",
    )


@pytest.mark.asyncio
async def test_create_collection_is_audited():
    db = AsyncMock()
    db.execute.return_value = _result(scalar=None)
    db.refresh.side_effect = lambda obj: setattr(obj, "collection_id", uuid.UUID(COLLECTION_ID))

    with patch("document_collections.audit") as audit_mock:
        await dc.create_collection(
            CreateCollectionRequest(name="Docs", description="d"), principal=_principal(), db=db
        )

    args, kwargs = audit_mock.call_args
    assert args == ("collection.create", ADMIN)
    assert kwargs["target_id"] == COLLECTION_ID
    assert kwargs["collections_audit"] is True


@pytest.mark.asyncio
async def test_update_collection_audits_field_names_only():
    db = AsyncMock()
    db.execute.return_value = _result(scalar=_collection())

    with patch("document_collections.audit") as audit_mock:
        await dc.update_collection(
            COLLECTION_ID, UpdateCollectionRequest(name="Renamed"), principal=_principal(), db=db
        )

    args, kwargs = audit_mock.call_args
    assert args == ("collection.update", ADMIN)
    assert kwargs["changed_fields"] == ["name"]
    assert "Renamed" not in repr(audit_mock.call_args)


@pytest.mark.asyncio
async def test_delete_collection_is_audited():
    db = AsyncMock()
    db.execute.return_value = _result(rowcount=1)

    with patch("document_collections.audit") as audit_mock:
        await dc.delete_collection(COLLECTION_ID, principal=_principal(), db=db)

    args, kwargs = audit_mock.call_args
    assert args == ("collection.delete", ADMIN)
    assert kwargs["target_id"] == COLLECTION_ID


@pytest.mark.asyncio
async def test_deleting_a_missing_collection_is_not_audited():
    db = AsyncMock()
    db.execute.return_value = _result(rowcount=0)

    with patch("document_collections.audit") as audit_mock, pytest.raises(Exception):
        await dc.delete_collection(COLLECTION_ID, principal=_principal(), db=db)

    audit_mock.assert_not_called()

