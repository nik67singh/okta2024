"""Document-collection CRUD and the data-type mapping reference table.

`get_datatype_mappings` lives here (tagged "config", not "collections", per TAG_RULES) rather
than in its own file — it's a single small reference-data read with no natural home elsewhere.
"""
import uuid
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import (
    DataTypeMapping,
    DocumentCollections,
    KendraDataSources,
    KendraIndex,
    get_db,
)
from middleware.rbac import Principal, require_authenticated, require_super_admin
from observability import get_logger
from util.audit import audit
from schemas import (
    CollectionResponse,
    CreateCollectionRequest,
    DataTypeMappingResponse,
    UpdateCollectionRequest,
)

logger = get_logger(__name__)


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")


# Collections carry no ownership concept — same "identity, no privilege" floor as
# tools.py and eval_routes.py's router-level guard, so every route here (including
# any added later without its own dependency) requires a real authenticated caller.
router = APIRouter(dependencies=[Depends(require_authenticated())])

# Mutating routes layer a stricter Super-Admin-only guard on top of the router floor
# above, same rationale as tools.py's _super_admin_only: collections have no owner
# concept, so Super-Admin-only is the whole permission matrix for writes.
_super_admin_only = require_super_admin()


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper, tagged for collections.

    Mirrors the `skills_audit` / `eval_audit` / `rag_audit` convention so the domain stays
    independently searchable.
    """
    audit(action, actor, collections_audit=True, **fields)


@router.get("/api/collections", response_model=List[CollectionResponse], tags=["collections"])
async def get_collections(db: AsyncSession = Depends(get_db)):
    """Get all document collections with their details.

    Data sources are sourced from ``kendradatasources`` joined through
    ``kendraindex.mapping_id`` (system/migrated entries provisioned directly
    against AWS Kendra).
    """
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(select(DocumentCollections))
        collections = result.scalars().all()

        collections_dict: Dict[Any, Dict[str, Any]] = {
            collection.collection_id: {
                "id": str(collection.collection_id),
                "name": collection.collection_name,
                "description": collection.collection_description,
                "status": collection.status,
                "details": []
            }
            for collection in collections
        }

        # Kendra-derived data sources (system/migrated entries provisioned directly
        # against AWS Kendra).
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        kendra_result = await db.execute(
            select(
                KendraIndex.collection_id,
                KendraDataSources.kendra_datasource_id,
                KendraDataSources.datasource_type,
                KendraDataSources.status,
            )
            .join(KendraDataSources, KendraDataSources.mapping_id == KendraIndex.mapping_id)
            .where(KendraIndex.is_deleted == False)
            .where(KendraDataSources.is_deleted == False)
        )

        for coll_id, ds_id, ds_type, ds_status in kendra_result.fetchall():
            bucket = collections_dict.get(coll_id)
            if bucket is None:
                # kendra row references a collection that no longer exists / is
                # deleted — skip silently.
                continue
            bucket["details"].append({
                "id": str(ds_id),
                "datasource_type": ds_type,
                "datasource_url": None,
                "datasource_name": ds_type or str(ds_id),
                # kendradatasources.status uses 'active' to mean the source is
                # provisioned and serving traffic. Map it to the
                # processing_status_enum value ('ready') so the UI's "ready"
                # counter and badge render correctly.
                "status": "ready" if (ds_status or "").lower() == "active" else ds_status,
            })

        return list(collections_dict.values())

    except Exception as e:
        logger.exception("get_collections_failed", error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch collections"
        )


@router.get("/api/collections/{collection_id}", response_model=CollectionResponse, tags=["collections"])
async def get_collection_by_id(
    collection_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get collection by ID"""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(DocumentCollections).where(
                DocumentCollections.collection_id == uuid.UUID(collection_id)
            )
        )
        collection = result.scalar_one_or_none()

        if not collection:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Collection not found"
            )

        return CollectionResponse(
            id=str(collection.collection_id),
            name=collection.collection_name,
            description=collection.collection_description,
            status=collection.status
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("get_collection_by_id_failed", collection_id=collection_id, error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch collection details: {str(e)}"
        )


@router.post(
    "/api/collections",
    response_model=CollectionResponse,
    tags=["collections"],
    dependencies=[Depends(_super_admin_only)],
)
async def create_collection(
    collection_data: CreateCollectionRequest,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db)
):
    """Create a new document collection"""
    try:
        # Check if collection name already exists
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        existing = await db.execute(
            select(DocumentCollections).where(
                DocumentCollections.collection_name == collection_data.name
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Collection with name '{collection_data.name}' already exists"
            )

        # Create new collection
        new_collection = DocumentCollections(
            collection_name=collection_data.name,
            collection_description=collection_data.description,
            status='ready',
            last_modified_user=collection_data.lastModifiedUser or "system"
        )

        db.add(new_collection)
        await db.commit()
        await db.refresh(new_collection)
        _audit(
            "collection.create",
            actor=principal.email,
            target_type="collection",
            target_id=str(new_collection.collection_id),
            collection_name=_safe_log(new_collection.collection_name),
        )

        return CollectionResponse(
            id=str(new_collection.collection_id),
            name=new_collection.collection_name,
            description=new_collection.collection_description,
            status=new_collection.status
        )

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.exception("collection_create_failed", error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create collection: {str(e)}"
        )


@router.patch(
    "/api/collections/{collection_id}",
    response_model=CollectionResponse,
    tags=["collections"],
    dependencies=[Depends(_super_admin_only)],
)
async def update_collection(
    collection_id: str,
    update_data: UpdateCollectionRequest,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db)
):
    """Update a document collection"""
    try:
        # Find the collection
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(DocumentCollections).where(
                DocumentCollections.collection_id == uuid.UUID(collection_id)
            )
        )
        collection = result.scalar_one_or_none()

        if not collection:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Collection '{collection_id}' not found"
            )

        # Update fields
        if update_data.name is not None:
            collection.collection_name = update_data.name
        if update_data.description is not None:
            collection.collection_description = update_data.description
        if update_data.status is not None:
            collection.status = update_data.status

        await db.commit()
        await db.refresh(collection)
        _audit(
            "collection.update",
            actor=principal.email,
            target_type="collection",
            target_id=collection_id,
            changed_fields=[
                name
                for name, value in (
                    ("name", update_data.name),
                    ("description", update_data.description),
                    ("status", update_data.status),
                )
                if value is not None
            ],
        )

        return CollectionResponse(
            id=str(collection.collection_id),
            name=collection.collection_name,
            description=collection.collection_description,
            status=collection.status
        )

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid collection ID format"
        )
    except Exception as e:
        await db.rollback()
        logger.exception("collection_update_failed", collection_id=collection_id, error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update collection: {str(e)}"
        )


@router.delete(
    "/api/collections/{collection_id}",
    tags=["collections"],
    dependencies=[Depends(_super_admin_only)],
)
async def delete_collection(
    collection_id: str,
    principal: Principal = Depends(_super_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Delete a document collection"""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            delete(DocumentCollections).where(
                DocumentCollections.collection_id == uuid.UUID(collection_id)
            )
        )

        if result.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Collection '{collection_id}' not found"
            )

        await db.commit()
        _audit("collection.delete", actor=principal.email, target_type="collection", target_id=collection_id)
        return {"message": "Collection deleted successfully"}

    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid collection ID format"
        )
    except Exception as e:
        await db.rollback()
        logger.exception("collection_delete_failed", collection_id=collection_id, error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete collection: {str(e)}"
        )


@router.get("/api/datatypemappings", response_model=List[DataTypeMappingResponse], tags=["config"])
async def get_datatype_mappings(db: AsyncSession = Depends(get_db)):
    """Get all data type mappings"""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(select(DataTypeMapping).order_by(DataTypeMapping.datasource_type))
        mappings = result.scalars().all()

        return [
            DataTypeMappingResponse(
                datasource_type=mapping.datasource_type,
                datasource_field_name=mapping.datasource_field_name,
                description=mapping.description
            )
            for mapping in mappings
        ]
    except Exception as e:
        logger.exception("datatype_mappings_list_failed", error=_safe_log(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch data type mappings: {str(e)}"
        )
