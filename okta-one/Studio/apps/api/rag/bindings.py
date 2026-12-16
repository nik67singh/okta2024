"""Internal service surface for consumer→collection bindings.

Other modules call the public helpers here instead of opening a rag DB
session and writing to `consumer_collection_bindings` directly. This
keeps the rag schema encapsulated in this module.
"""

import uuid
from typing import Any, Dict, Optional, Union

from fastapi import HTTPException
from sqlalchemy import and_, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import func

from enums import CollectionSource, ConsumerKind
from .audit import audit
from .database import RagSessionLocal, _RAG_DB_AVAILABLE
from .models import ConsumerCollectionBinding


ConsumerKindArg = Union[ConsumerKind, str]


def _kind_value(kind: ConsumerKindArg) -> str:
    return kind.value if isinstance(kind, ConsumerKind) else kind


def _binding_to_dict(b: ConsumerCollectionBinding) -> Dict[str, Any]:
    return {
        "consumer_kind": b.consumer_kind,
        "consumer_external_id": b.consumer_external_id,
        "consumer_name": b.consumer_name,
        "collection_id": str(b.collection_id),
        "created_by": b.created_by,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "updated_by": b.updated_by,
        "updated_at": b.updated_at.isoformat() if b.updated_at else None,
    }


async def upsert_consumer_binding(
    consumer_kind: ConsumerKindArg,
    consumer_external_id: str,
    consumer_name: str,
    collection_id: str,
    actor: str,
) -> Dict[str, Any]:
    """Atomic INSERT ... ON CONFLICT for one consumer→collection binding."""
    kind = _kind_value(consumer_kind)
    coll_uuid = uuid.UUID(collection_id)

    async with RagSessionLocal() as db:
        stmt = (
            pg_insert(ConsumerCollectionBinding)
            .values(
                consumer_kind=kind,
                consumer_external_id=consumer_external_id,
                consumer_name=consumer_name,
                collection_id=coll_uuid,
                created_by=actor,
                updated_by=actor,
            )
            .on_conflict_do_update(
                index_elements=[
                    ConsumerCollectionBinding.consumer_kind,
                    ConsumerCollectionBinding.consumer_external_id,
                ],
                set_={
                    "consumer_name": consumer_name,
                    "collection_id": coll_uuid,
                    "updated_by": actor,
                    "updated_at": func.now(),
                },
            )
        )
        try:
            await db.execute(stmt)
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Conflict syncing consumer binding: {exc.orig}",
            )

        row = (await db.execute(
            select(ConsumerCollectionBinding).where(
                and_(
                    ConsumerCollectionBinding.consumer_kind == kind,
                    ConsumerCollectionBinding.consumer_external_id == consumer_external_id,
                )
            )
        )).scalar_one()

    audit(
        "consumer_binding.upsert",
        actor=actor,
        consumer_kind=kind,
        consumer_external_id=consumer_external_id,
        collection_id=collection_id,
    )
    return _binding_to_dict(row)


async def delete_consumer_binding(
    consumer_kind: ConsumerKindArg,
    consumer_external_id: str,
    actor: str,
) -> bool:
    """Delete the binding row. Returns True if a row was removed."""
    kind = _kind_value(consumer_kind)

    async with RagSessionLocal() as db:
        result = await db.execute(
            delete(ConsumerCollectionBinding).where(
                and_(
                    ConsumerCollectionBinding.consumer_kind == kind,
                    ConsumerCollectionBinding.consumer_external_id == consumer_external_id,
                )
            )
        )
        await db.commit()

    removed = bool(result.rowcount)
    if removed:
        audit(
            "consumer_binding.delete",
            actor=actor,
            consumer_kind=kind,
            consumer_external_id=consumer_external_id,
        )
    return removed


async def sync_skill_binding(
    skill_id: uuid.UUID,
    skill_name: str,
    collection_id: Optional[str],
    collection_source: Optional[CollectionSource],
    actor: str,
) -> None:
    """Source-aware skill binding sync used by the skill CRUD flow.

    UDP + collection_id  → upsert. Anything else → delete.
    No-op when RAG DB is not configured.
    """
    if not _RAG_DB_AVAILABLE:
        return
    skill_external_id = str(skill_id)
    if collection_source == CollectionSource.UDP and collection_id:
        await upsert_consumer_binding(
            ConsumerKind.Skill, skill_external_id, skill_name, collection_id, actor
        )
    else:
        await delete_consumer_binding(ConsumerKind.Skill, skill_external_id, actor)
