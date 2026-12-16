"""
RAG routes — independent module backed by the RAG Postgres DB.

Mounted at /api/rag/*. All handlers depend on get_rag_db() (rag.database),
which is wired to the RAG_DATABASE_URL configured in config.py.

The schema is owned by another repo (rag-infra). This module only consumes
it. Do NOT call Base.metadata.create_all() or attempt to manage the schema here.
"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, cast, func as sqlfunc, or_, select
from sqlalchemy.dialects.postgresql import ARRAY, UUID, array
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from enums import ConsumerKind, TransitionStatus
from middleware.rbac import (
    Principal,
    can_view_document_identity,
    grant_owners,
    is_rag_admin_principal,
    principal_is_owner,
    provision_emails,
    require_authenticated,
    revoke_owners_not_in,
)
from observability import get_logger
from util.audit import audit
from .bindings import (
    _binding_to_dict,
    delete_consumer_binding as _delete_consumer_binding,
    upsert_consumer_binding as _upsert_consumer_binding,
)
from database import get_db
from .database import get_rag_db, _RAG_DB_AVAILABLE
from .models import (
    ConnectorConfig,
    ConsumerCollectionBinding,
    DataCollectionConfig,
    DataSourceConfig,
    DocumentPipelineState,
    FgaTupleChange,
    SourceItem,
)
from .slack import notify_submitted_for_review

logger = get_logger("main")

# Single shared dependency object so FastAPI's per-request dependency cache can dedupe it
# across the router-level `dependencies=` entry and every route's `principal` param — calling
# require_authenticated() again per-route would return a distinct closure each time and defeat
# the cache, causing token parsing/user provisioning to run twice per request.
_auth_dep = require_authenticated(strict=True)


def _require_rag_db_available():
    """Router-level dependency: RAG DB must be configured. Returns None or raises 503."""
    if not _RAG_DB_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="UDP Data features are not available in this environment (RAG DB not configured).",
        )
    return None


async def _check_document_fga_access(request: Request, source_item: SourceItem) -> None:
    """Verify caller has FGA can_read access to the document."""
    if not source_item.fga_object_id:
        raise HTTPException(status_code=403, detail="Document has no FGA configuration.")

    from rag_proxy import extract_claims

    claims = extract_claims(request.headers.get("authorization"))
    if not claims:
        raise HTTPException(status_code=401, detail="Authentication required")

    caller_sub = claims.get("sub")
    if not caller_sub:
        raise HTTPException(status_code=401, detail="Cannot determine caller identity")

    try:
        from middleware.fga_auth import get_udp_fga_client
        fga_client = get_udp_fga_client()
        allowed = await fga_client.check(f"user:{caller_sub}", "can_read", source_item.fga_object_id)

        if not allowed:
            raise HTTPException(status_code=403, detail="Access denied")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("rag_fga_check_error", error=str(e))
        raise HTTPException(status_code=502, detail="FGA check failed")


router = APIRouter(
    prefix="/api/rag",
    tags=["rag"],
    dependencies=[Depends(_require_rag_db_available), Depends(_auth_dep)],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# In-place edits are allowed from "draft" and "rejected" so a submitter can
# fix and resubmit without forking; everything else is frozen (collections
# fork a new draft version instead, see update_collection).
EDITABLE_STATUS = {TransitionStatus.Draft, TransitionStatus.Rejected}

# Unified state machine for both data sources and collections. The DS freeze trigger enforces approved/active
# rows are otherwise immutable; this map governs which transitions the API
# itself allows.
_DRAFT = TransitionStatus.Draft
_PENDING_REVIEW = TransitionStatus.PendingReview
_APPROVED = TransitionStatus.Approved
_REJECTED = TransitionStatus.Rejected
_ACTIVE = TransitionStatus.Active
_INACTIVE = TransitionStatus.Inactive
_ARCHIVED = TransitionStatus.Archived

VALID_TRANSITIONS: dict[TransitionStatus, set[TransitionStatus]] = {
    _DRAFT: {_PENDING_REVIEW, _ARCHIVED},
    _PENDING_REVIEW: {_APPROVED, _REJECTED, _DRAFT},
    _APPROVED: {_ACTIVE, _REJECTED, _ARCHIVED},
    _ACTIVE: {_INACTIVE, _ARCHIVED},
    _INACTIVE: {_ACTIVE, _ARCHIVED},
    _REJECTED: {_DRAFT, _PENDING_REVIEW, _ARCHIVED},
}

# A data source is eligible to be linked into a collection only when it has
# passed review and the pipeline can/has consumed it. The DCC membership
# trigger additionally requires every DS to be `active` for draft→pending_review.
LINKABLE_DS_STATUSES = {_APPROVED, _ACTIVE}

# Pagination defaults for list endpoints. The hard cap protects against
# accidental full-table scans now that anyone in the test group can hit the
# read endpoints; clients that need more should page.
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500


def _validate_uuid(value: str, name: str = "id") -> str:
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail=f"Invalid {name}: must be a valid UUID")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper (util.audit) that tags
    every RAG audit event with `rag_audit=True`.

    Existing Splunk saved searches (`rag_audit=true ...`) predate the
    generalized `audit()` helper and filter on this tag. This module calls
    the shared helper directly (rather than the legacy `rag.audit.audit`
    shim), so every call site here must go through this wrapper instead of
    `audit()` to keep those events discoverable.
    """
    audit(action, actor, rag_audit=True, **fields)


def _extract_actor(authorization: Optional[str]) -> Optional[str]:
    """Best-effort user-email lookup from a Bearer JWT.

    Lazily imports the helper from main.py to avoid a circular import at
    module load — main.py registers this router after defining the helper.
    """
    try:
        from main import extract_user_email_from_jwt  # noqa: WPS433  (intentional lazy import)
        return extract_user_email_from_jwt(authorization)
    except Exception:  # pragma: no cover — auth must never crash the request
        return None


def _current_actor(authorization: Optional[str] = Header(None)) -> str:
    """FastAPI dependency: resolves the request's actor email or "system"."""
    return _extract_actor(authorization) or "system"


def _require_udp_rag_admin(principal: Principal) -> None:
    """Raise 403 if principal is not a UDP RAG admin (super_admin + group membership)."""
    if not is_rag_admin_principal(principal):
        raise HTTPException(
            status_code=403,
            detail="Approving or rejecting requires Super Admin + UDP RAG Admin group membership.",
        )


def _validate_rejection_reason(payload: "DataSourceTransitionIn | CollectionTransitionIn") -> None:
    """Raise 400 if transitioning to rejected status without a reason."""
    if payload.status == TransitionStatus.Rejected:
        if not (payload.reason and payload.reason.strip()):
            raise HTTPException(
                status_code=400, detail="A rejection reason is required when rejecting."
            )


def _set_status_note(row: "DataSourceConfig | DataCollectionConfig", *, status: TransitionStatus, reason: Optional[str], actor_id: str) -> None:
    """Set the status_note JSONB column with the current transition info."""
    row.status_note = {
        "status": status,
        "reason": reason,
        "actor_id": actor_id,
        "transitioned_at": _now().isoformat(),
    }


async def _commit_or_raise(db: AsyncSession) -> None:
    """Commit transaction or raise 409 Conflict on IntegrityError."""
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail=f"Conflict: {exc.orig}")


def _check_transition_allowed(from_status: TransitionStatus, to_status: TransitionStatus) -> None:
    """Raise 400 if `to_status` is not a valid transition from `from_status`."""
    allowed = VALID_TRANSITIONS.get(from_status, set())
    if to_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid transition: {from_status} → {to_status}",
        )


def _apply_transition(
    row: "DataSourceConfig | DataCollectionConfig",
    *,
    to_status: TransitionStatus,
    actor_id: str,
    reason: Optional[str] = None,
    approved_by: Optional[str] = None,
) -> TransitionStatus:
    """Mutate `row` for a transition to `to_status` and set its status_note.

    Shared by data sources and collections. `activated_at` is only present on
    `DataCollectionConfig`, so it's set defensively with `hasattr`.

    Does not validate the transition or commit; callers must call
    `_check_transition_allowed` beforehand and `_commit_or_raise` after.
    Returns the row's status prior to this call, for audit logging.
    """
    prior_status = row.status
    if to_status == _APPROVED:
        row.approved_by = approved_by or actor_id
        row.approved_at = _now()
    if to_status == _ACTIVE and hasattr(row, "activated_at") and not row.activated_at:
        row.activated_at = _now()

    row.status = to_status
    row.updated_at = _now()
    row.updated_by = actor_id
    _set_status_note(row, status=to_status, reason=reason, actor_id=actor_id)
    return prior_status


def _normalize_owners(owner_emails: Optional[List[str]], creator_email: Optional[str] = None) -> set[str]:
    """Normalize and validate owner emails (@okta.com only). Optionally includes creator."""
    normalized = set()

    if owner_emails:
        for email in owner_emails:
            if email:
                e = email.strip().lower()
                if e and e.endswith("@okta.com"):
                    normalized.add(e)

    if creator_email:
        normalized.add(creator_email.strip().lower())

    return normalized


async def _check_ownership_and_get_row(
    entity_id: str,
    principal: Principal,
    studio_db: AsyncSession,
    rag_db: AsyncSession,
    entity_type: str,
    model_class,
) -> Any:
    """Decision order: super-admin → 404 (entity exists) → 403 (owner). Returns row or raises."""
    _validate_uuid(entity_id, "id")
    entity_id_uuid = uuid.UUID(entity_id)

    # Check entity exists first (404-before-403 to prevent enumeration)
    row = (await rag_db.execute(
        select(model_class).where(model_class.id == entity_id_uuid)
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"{entity_type.replace('udp_', '').replace('_', ' ').title()} not found")

    # Super admin bypass
    if principal.is_super_admin:
        return row

    # For non-admin: check ownership (404-before-403 already done)
    if not await principal_is_owner(studio_db, principal, entity_type, entity_id):
        raise HTTPException(status_code=403, detail=f"You do not have permission to edit this {entity_type.replace('udp_', '').replace('_', ' ')}.")

    return row


async def _sync_ownership(
    studio_db: AsyncSession,
    entity_type: str,
    entity_id: uuid.UUID,
    owner_emails: set[str],
    *,
    revoke_missing: bool = False,
) -> None:
    """Provision and grant ownership. Does NOT commit.

    When revoke_missing is True, also soft-revokes any existing owner not in `owner_emails` —
    use this for PATCH-style "set the owners list to exactly this" calls.

    Raises on any failure so callers can handle specific exceptions. Empty owner_emails is a no-op.
    """
    email_to_user = await provision_emails(studio_db, list(owner_emails))

    if not email_to_user and owner_emails:
        raise ValueError(f"Failed to provision emails for {owner_emails}")

    user_ids = [user_id for user_id, _, _ in email_to_user.values()]
    if user_ids:
        await grant_owners(studio_db, user_ids, entity_type, entity_id)

    if revoke_missing and len(user_ids) == len(owner_emails):
        await revoke_owners_not_in(studio_db, user_ids, entity_type, entity_id)


async def _sync_and_commit_ownership(
    db: AsyncSession,
    studio_db: AsyncSession,
    entity_type: str,
    entity_id: uuid.UUID,
    owner_emails: set[str],
    *,
    revoke_missing: bool = False,
    raise_on_failure: bool = True,
) -> bool:
    """Sync ownership and commit both databases atomically. Rolls back both on any failure."""
    try:
        await _sync_ownership(studio_db, entity_type, entity_id, owner_emails, revoke_missing=revoke_missing)
        await studio_db.commit()
        await db.commit()
        return True
    except Exception as exc:
        try:
            await studio_db.rollback()
            await db.rollback()
        except Exception as rollback_exc:
            logger.error("rollback_failed", error=str(rollback_exc), exc_info=True)

        is_conflict = isinstance(exc, IntegrityError)
        log_key = "ownership_commit_conflict" if is_conflict else "ownership_commit_failed"
        logger.error(log_key, entity_type=entity_type, entity_id=str(entity_id), error=str(exc), exc_info=True)

        if raise_on_failure:
            if is_conflict:
                raise HTTPException(status_code=409, detail=f"Conflict: {exc.orig}")
            raise HTTPException(status_code=500, detail="Failed to configure ownership. Please try again.")
        return False






def _canonicalize(value: Any) -> Any:
    if isinstance(value, list):
        # Use a stable JSON serialization as the sort key so heterogeneous
        # element types (str, dict, list, ...) compare without TypeError.
        return sorted(
            (_canonicalize(v) for v in value),
            key=lambda v: json.dumps(v, sort_keys=True, default=str),
        )
    if isinstance(value, dict):
        return {k: _canonicalize(value[k]) for k in sorted(value)}
    return value


def _compute_identity_hash(
    connector_type: str,
    connector_values: Dict[str, Any],
    identity_fields: Optional[List[str]],
) -> Optional[str]:
    """Hash the natural-key fields declared in connector ui_config.

    Returns None if the connector type doesn't declare identity_fields, in
    which case dedup is opt-out. List values are sorted before hashing so
    the same set in a different order collides as expected.
    """
    if not identity_fields:
        return None
    canonical = {
        f: _canonicalize(connector_values.get(f)) for f in sorted(identity_fields)
    }
    raw = f"{connector_type}:" + json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _get_identity_fields(db: AsyncSession, connector_type: str) -> Optional[List[str]]:
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    row = (await db.execute(
        select(ConnectorConfig.ui_config_).where(
            ConnectorConfig.source_type == connector_type
        )
    )).scalar_one_or_none()
    if not row or not isinstance(row, dict):
        return None
    fields = row.get("identity_fields")
    return list(fields) if isinstance(fields, list) else None


async def _assert_data_sources_linkable(
    db: AsyncSession,
    data_source_ids: List[str],
) -> None:
    """Reject if any of the given data source ids don't exist."""
    if not data_source_ids:
        return
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(
        select(DataSourceConfig.id).where(
            DataSourceConfig.id.in_([uuid.UUID(x) for x in data_source_ids])
        )
    )).all()
    found_ids = {str(r[0]) for r in rows}
    missing = [x for x in data_source_ids if x not in found_ids]
    if missing:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Some data sources do not exist.",
                "missing": missing,
            },
        )


# ---------------------------------------------------------------------------
# Connectors  (connector_configs) — read-only projection
# ---------------------------------------------------------------------------


def _connector_to_dict(c: ConnectorConfig) -> Dict[str, Any]:
    return {
        "id": str(c.id),
        "source_type": c.source_type,
        "name": c.name,
        "secrets_map": c.secrets_map or {},
        "pii_default_policy": c.pii_default_policy,
        "last_run_at": c.last_run_at.isoformat() if c.last_run_at else None,
        "status": c.status,
        "consecutive_failures": c.consecutive_failures,
        "ui_config": c.ui_config_,
        "sync_cursor": c.sync_cursor,
        "version": c.version,
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_by": c.updated_by,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("/connectors")
async def list_connectors(
    source_type: Optional[str] = None,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_rag_db),
):
    stmt = select(ConnectorConfig)
    conds = []
    if source_type:
        conds.append(ConnectorConfig.source_type == source_type)
    if status:
        conds.append(ConnectorConfig.status == status)
    if conds:
        stmt = stmt.where(and_(*conds))
    stmt = stmt.order_by(ConnectorConfig.created_at.desc())
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(stmt)).scalars().all()
    return [_connector_to_dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Data sources  (data_source_configs)
# ---------------------------------------------------------------------------

_CLASSIFICATION_PATTERN = "^(PUBLIC|INTERNAL|CONFIDENTIAL|RESTRICTED)$"
_PII_HANDLING_PATTERN = "^(allow|redact|drop)$"


class DataSourceIn(BaseModel):
    connector_id: str
    connector_type: str
    name: str
    description: Optional[str] = None
    # Per-source-type field values (cloudId, spaceKey, folderId, ...).
    connector_values: Dict[str, Any] = Field(default_factory=dict)
    pii_handling: str = Field(default="allow", pattern=_PII_HANDLING_PATTERN)
    classification: str = Field(default="INTERNAL", pattern=_CLASSIFICATION_PATTERN)
    chunking_strategy: str = "smart"
    use_case: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    owners: List[str] = Field(default_factory=list)
    exclusion_filters: List[str] = Field(default_factory=list)
    # status defaults to 'draft' in the DB; clients shouldn't need to set it.
    # Collections are linked from the *collection* edit screen, not here —
    # see POST/PATCH /api/rag/collections (data_source_ids field).


class DataSourcePatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    connector_type: Optional[str] = None
    connector_id: Optional[str] = None
    connector_values: Optional[Dict[str, Any]] = None
    pii_handling: Optional[str] = Field(default=None, pattern=_PII_HANDLING_PATTERN)
    classification: Optional[str] = Field(default=None, pattern=_CLASSIFICATION_PATTERN)
    chunking_strategy: Optional[str] = None
    use_case: Optional[str] = None
    tags: Optional[List[str]] = None
    owners: Optional[List[str]] = None
    exclusion_filters: Optional[List[str]] = None


class DataSourceTransitionIn(BaseModel):
    status: TransitionStatus
    approved_by: Optional[str] = None
    reason: Optional[str] = None


class DataSourceMetrics(BaseModel):
    total_documents: int = 0
    source_system: str = ""
    agent_count: int = 0
    last_synced_at: Optional[datetime] = None


# Legacy rows stored connector_values as `{scope_type, values}`. The current
# FE wizard expects field-keyed (e.g. {folderId: "..."}). Map per connector
# type so the edit form populates correctly. TODO: drop after a one-shot
# UPDATE backfill rewrites these rows.
_LEGACY_SCOPE_TYPE_TO_FIELD: Dict[str, Dict[str, str]] = {
    "gdrive": {"folder": "folderId"},
    "highspot": {"spot": "spotId"},
    "confluence": {"space_key": "spaceKey"},
    "servicenow-kb": {"knowledge_base_id": "knowledgeBaseId"},
    "webcrawler": {"url": "baseUrl"},
    "landing": {"site": "sectionKey"},
}


def _resolve_connector_values(d: DataSourceConfig) -> Dict[str, Any]:
    cv = d.connector_values or d.scope or {}
    if not isinstance(cv, dict):
        return {}
    if "scope_type" not in cv:
        return cv
    mapping = _LEGACY_SCOPE_TYPE_TO_FIELD.get(d.connector_type, {})
    field_key = mapping.get(cv.get("scope_type"))
    values = cv.get("values") or []
    if field_key and values:
        return {field_key: ",".join(str(v) for v in values)}
    return {}


async def _get_metrics_for_datasources(
    db: AsyncSession, data_source_ids: List[uuid.UUID]
) -> Dict[uuid.UUID, DataSourceMetrics]:
    """Get document metrics for one or more data sources.
    
    Args:
        data_source_ids: One or more data source IDs (works for both batch and single)
    Returns:
        {data_source_id: DataSourceMetrics} with total_documents, source_system, last_synced_at populated
        for the requested data_source_ids only
    """
    if not data_source_ids:
        return {}

    # De-duplicate input IDs to keep overlap/IN predicates compact.
    requested_ids = list(dict.fromkeys(data_source_ids))

    # Set-based query (Postgres-optimized):
    # 1) unnest the small requested ID set once,
    # 2) left join source_items by single-ID array containment (@>) so GIN can prune efficiently,
    # 3) aggregate per requested ID in one round trip.
    requested_ds = select(
        sqlfunc.unnest(cast(requested_ids, ARRAY(UUID(as_uuid=True)))).label("data_source_id")
    ).cte("requested_ds")

    metrics_query = (
        select(
            requested_ds.c.data_source_id,
            sqlfunc.count(SourceItem.id).label("total_count"),
            sqlfunc.max(SourceItem.source_system).label("source_system"),
            sqlfunc.max(SourceItem.last_synced_at).label("last_synced_at"),
        )
        .select_from(requested_ds)
        .outerjoin(
            SourceItem,
            and_(
                SourceItem.deleted_at.is_(None),
                SourceItem.data_source_ids.contains(
                    array([requested_ds.c.data_source_id], type_=UUID(as_uuid=True))
                ),
            ),
        )
        .group_by(requested_ds.c.data_source_id)
    )

    rows = (await db.execute(metrics_query)).all()

    # Fill defaults first, then overwrite with rows returned by the grouped query.
    by_ds: Dict[uuid.UUID, DataSourceMetrics] = {
        ds_id: DataSourceMetrics() for ds_id in requested_ids
    }
    for row in rows:
        by_ds[row.data_source_id] = DataSourceMetrics(
            total_documents=row.total_count or 0,
            source_system=row.source_system or "",
            last_synced_at=row.last_synced_at,
        )

    return by_ds


async def _count_agents_for_datasources(
    db: AsyncSession, 
    data_source_ids: List[uuid.UUID],
    col_to_ds_mapping: Optional[Dict[uuid.UUID, set]] = None,
) -> Dict[uuid.UUID, int]:
    """Count unique agents per data source. Unified function handles both batch and single.
    
    Note: Does NOT filter by soft-deleted status. Counts agents bound to collections
    that reference these data sources, even if items or bindings are soft-deleted.
    
    Args:
        data_source_ids: One or more data source IDs (single is just a list with one element)
        col_to_ds_mapping: Optional pre-computed collection→datasources mapping to avoid re-querying.
                           If provided, skips the DataCollectionConfig query. Built by _collection_ids_containing().
    Returns:
        {data_source_id: agent_count}
    """
    if not data_source_ids:
        return {}
    
    # Step 1: Find all collections that contain any of these data sources
    # (Skip if mapping was pre-computed to avoid duplicate query)
    if col_to_ds_mapping is not None:
        col_to_ds = col_to_ds_mapping
        all_collection_ids = set(col_to_ds.keys())
    else:
        collections_query = select(
            DataCollectionConfig.id, 
            DataCollectionConfig.data_source_ids
        ).where(
            DataCollectionConfig.data_source_ids.op("&&")(data_source_ids)  # type: ignore[arg-type]
        )
        collections_result = await db.execute(collections_query)
        
        # Step 2: Build reverse (collection→ds set) index for O(1) lookup per binding row.
        col_to_ds: Dict[uuid.UUID, set] = {}
        all_collection_ids: set = set()
        data_source_ids_set = set(data_source_ids)

        for col_id, ds_array in collections_result.all():
            if ds_array:
                all_collection_ids.add(col_id)
                col_to_ds[col_id] = set(ds_id for ds_id in ds_array if ds_id in data_source_ids_set)

    # Step 3: If no collections, return 0 for all
    if not all_collection_ids:
        return {ds_id: 0 for ds_id in data_source_ids}

    # Step 4: Query all agent bindings to these collections
    agents_query = select(
        ConsumerCollectionBinding.collection_id,
        ConsumerCollectionBinding.consumer_external_id,
    ).where(
        and_(
            ConsumerCollectionBinding.consumer_kind == ConsumerKind.Agent.value,
            ConsumerCollectionBinding.collection_id.in_(list(all_collection_ids))
        )
    )
    agents_result = await db.execute(agents_query)

    # Step 5: Map unique agents to data sources via reverse index — O(#binding_rows)
    # instead of O(#binding_rows × #data_sources).
    ds_agents: Dict[uuid.UUID, set] = {ds_id: set() for ds_id in data_source_ids}
    for col_id, agent_id in agents_result.all():
        for ds_id in col_to_ds.get(col_id, set()):
            ds_agents[ds_id].add(agent_id)
    
    return {ds_id: len(agents) for ds_id, agents in ds_agents.items()}


async def _get_full_metrics(
    db: AsyncSession, 
    data_source_ids: List[uuid.UUID],
    col_to_ds_mapping: Optional[Dict[uuid.UUID, set]] = None,
) -> Dict[uuid.UUID, DataSourceMetrics]:
    """Get complete metrics (documents + agents) for data sources in one call.
    
    Combines _get_metrics_for_datasources and _count_agents_for_datasources
    to avoid duplication when both are needed.
    
    Args:
        db: Database session
        data_source_ids: List of data source IDs to get metrics for
        col_to_ds_mapping: Optional pre-computed collection→datasources mapping to avoid
                           duplicate queries in _count_agents_for_datasources
    """
    metrics = await _get_metrics_for_datasources(db, data_source_ids)
    agents = await _count_agents_for_datasources(db, data_source_ids, col_to_ds_mapping)
    
    # Populate agent counts
    for ds_id in data_source_ids:
        if ds_id in metrics:
            metrics[ds_id].agent_count = agents.get(ds_id, 0)
    
    return metrics


async def _data_source_to_dict(
    d: DataSourceConfig, 
    collection_ids: List[str], 
    db: AsyncSession,
    precomputed_metrics: Optional[DataSourceMetrics] = None,
) -> Dict[str, Any]:
    """Convert DataSourceConfig to dict, optionally using precomputed metrics for performance."""
    
    if precomputed_metrics:
        # Use precomputed metrics from batch query
        metrics = precomputed_metrics
    else:
        # Fallback: compute individually using unified function
        metrics_dict = await _get_full_metrics(db, [d.id])
        metrics = metrics_dict[d.id]
    
    status_note = d.__dict__.get("status_note") or {}
    rejection_reason = status_note.get("reason") if status_note.get("status") == _REJECTED else None

    return {
        "id": str(d.id),
        "connector_id": str(d.connector_id),
        "connector_type": d.connector_type,
        "name": d.name,
        "description": d.description,
        "connector_values": _resolve_connector_values(d),
        "pii_handling": d.pii_handling,
        "classification": d.classification,
        "chunking_strategy": d.chunking_strategy,
        "use_case": d.use_case,
        "tags": list(d.tags or []),
        "owners": list(d.owners or []),
        "exclusion_filters": list(d.exclusion_filters or []),
        "collection_ids": collection_ids,
        "status": d.status,
        "identity_hash": d.identity_hash,
        "total_documents": metrics.total_documents,
        "source_system": metrics.source_system,
        "agent_count": metrics.agent_count,
        "last_synced_at": metrics.last_synced_at.isoformat() if metrics.last_synced_at else None,
        "created_by": d.created_by,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_by": d.updated_by,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
        "approved_by": d.approved_by,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "status_note": status_note,
        "rejection_reason": rejection_reason,
    }


async def _collection_ids_containing(db: AsyncSession, ds_ids: List[uuid.UUID]) -> Dict[uuid.UUID, List[str]]:
    """Reverse lookup: which collections include each given data source.

    The membership lives on data_collection_configs.data_source_ids (uuid[]).
    We pull every (collection.id, ds_id) pair where ds_id is in the array.
    """
    if not ds_ids:
        return {}
    stmt = select(DataCollectionConfig.id, DataCollectionConfig.data_source_ids).where(
        DataCollectionConfig.data_source_ids.op("&&")(ds_ids)  # type: ignore[arg-type]
    )
    by_ds: Dict[uuid.UUID, List[str]] = {}
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    for col_id, ds_arr in (await db.execute(stmt)).all():
        if not ds_arr:
            continue
        for d in ds_arr:
            if d in ds_ids:
                by_ds.setdefault(d, []).append(str(col_id))
    return by_ds


@router.get("/data-sources")
async def list_data_sources(
    connector_type: Optional[str] = None,
    status: Optional[str] = None,
    connector_id: Optional[str] = None,
    collection_id: Optional[str] = None,
    mine: bool = Query(False),
    eligible_for_link: bool = Query(False),
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_rag_db),
):
    stmt = select(DataSourceConfig)
    conds = []
    if connector_type:
        conds.append(DataSourceConfig.connector_type == connector_type)
    if status:
        conds.append(DataSourceConfig.status == status)
    if eligible_for_link:
        # Used by the collection edit screen — only DSs past review can be linked.
        conds.append(DataSourceConfig.status.in_(LINKABLE_DS_STATUSES))
    if connector_id:
        _validate_uuid(connector_id, "connector_id")
        conds.append(DataSourceConfig.connector_id == uuid.UUID(connector_id))
    if collection_id:
        _validate_uuid(collection_id, "collection_id")
        # Pull the collection row, intersect against its data_source_ids array.
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        ds_arr = (await db.execute(
            select(DataCollectionConfig.data_source_ids).where(
                DataCollectionConfig.id == uuid.UUID(collection_id)
            )
        )).scalar_one_or_none()
        if not ds_arr:
            return []
        conds.append(DataSourceConfig.id.in_(ds_arr))
    if mine:
        email = _extract_actor(authorization)
        if email:
            # TODO: When DataSourceConfig.owners column is dropped, switch to studio_role_assignment join
            conds.append(or_(
                DataSourceConfig.created_by == email,
                DataSourceConfig.owners.any(email),
            ))
        else:
            # No identifiable user → return nothing rather than leaking the full list.
            return []
    if conds:
        stmt = stmt.where(and_(*conds))
    stmt = stmt.order_by(DataSourceConfig.updated_at.desc()).offset(offset).limit(limit)  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(stmt)).scalars().all()  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    if not rows:
        return []

    # Batch query all metrics (documents + agents) using unified function
    ds_ids = [r.id for r in rows]
    
    # Build collection membership mappings once to avoid duplicate queries.
    # Query: which collections contain each data source?
    col_query = select(
        DataCollectionConfig.id, 
        DataCollectionConfig.data_source_ids
    ).where(
        DataCollectionConfig.data_source_ids.op("&&")(ds_ids)  # type: ignore[arg-type]
    )
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    col_query_result = (await db.execute(col_query)).all()
    
    # Build both mappings from the single query result
    by_ds_collections: Dict[uuid.UUID, List[str]] = {}  # ds_id -> [col_id_str, ...]
    col_to_ds_mapping: Dict[uuid.UUID, set] = {}  # col_id -> set(ds_ids)
    ds_ids_set = set(ds_ids)
    
    for col_id, ds_arr in col_query_result:
        if not ds_arr:
            continue
        col_to_ds_mapping[col_id] = set()
        for d in ds_arr:
            if d in ds_ids_set:
                by_ds_collections.setdefault(d, []).append(str(col_id))
                col_to_ds_mapping[col_id].add(d)
    
    # Query metrics, passing pre-computed collection mapping to avoid duplicate query
    by_ds_metrics = await _get_full_metrics(db, ds_ids, col_to_ds_mapping)
    
    result = []
    for r in rows:
        precomputed = by_ds_metrics.get(r.id)
        result.append(await _data_source_to_dict(r, by_ds_collections.get(r.id, []), db, precomputed))
    return result


@router.get("/data-sources/{ds_id}")
async def get_data_source(ds_id: str, db: AsyncSession = Depends(get_rag_db)):
    _validate_uuid(ds_id, "ds_id")
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    row = (await db.execute(
        select(DataSourceConfig).where(DataSourceConfig.id == uuid.UUID(ds_id))
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    by_ds = await _collection_ids_containing(db, [row.id])
    return await _data_source_to_dict(row, by_ds.get(row.id, []), db)


@router.post("/data-sources")
async def create_data_source(
    payload: DataSourceIn,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    _validate_uuid(payload.connector_id, "connector_id")

    identity_fields = await _get_identity_fields(db, payload.connector_type)
    identity_hash = _compute_identity_hash(
        payload.connector_type, payload.connector_values, identity_fields
    )

    if identity_hash:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        existing = (await db.execute(
            select(DataSourceConfig.id).where(
                and_(
                    DataSourceConfig.connector_type == payload.connector_type,
                    DataSourceConfig.identity_hash == identity_hash,
                    DataSourceConfig.status != _ARCHIVED,
                )
            )
        )).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "A data source with these identity fields already exists.",
                    "existing_id": str(existing),
                    "identity_fields": identity_fields,
                },
            )

    new_id = uuid.uuid4()
    owners_to_store = _normalize_owners(payload.owners, principal.email)

    row = DataSourceConfig(
        id=new_id,
        connector_id=uuid.UUID(payload.connector_id),
        connector_type=payload.connector_type,
        name=payload.name,
        description=payload.description,
        connector_values=payload.connector_values,
        scope=payload.connector_values,
        pii_handling=payload.pii_handling,
        classification=payload.classification,
        chunking_strategy=payload.chunking_strategy,
        use_case=payload.use_case,
        tags=payload.tags,
        # owners: stored on RAG entity for query performance; also tracked in studio_role_assignment
        owners=list(owners_to_store),
        exclusion_filters=payload.exclusion_filters,
        status=_DRAFT,
        identity_hash=identity_hash,
        created_by=principal.email,
    )
    db.add(row)
    await _sync_and_commit_ownership(db, studio_db, "udp_data_source", new_id, owners_to_store, raise_on_failure=True)
    await db.refresh(row)

    _audit(
        "data_source.create",
        actor=principal.email,
        target_type="data_source",
        target_id=str(row.id),
        target_name=row.name,
        after={
            "name": row.name,
            "connector_type": row.connector_type,
            "connector_id": str(row.connector_id),
            "status": row.status,
            "classification": row.classification,
            "pii_handling": row.pii_handling,
            "tags": list(row.tags or []),
            "owners": list(row.owners or []),
        },
    )

    return await _data_source_to_dict(row, [], db)


@router.patch("/data-sources/{ds_id}")
async def update_data_source(
    ds_id: str,
    payload: DataSourcePatch,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    row = await _check_ownership_and_get_row(ds_id, principal, studio_db, db, "udp_data_source", DataSourceConfig)

    if row.status not in EDITABLE_STATUS:
        # The DB trigger dsc_freeze_approved enforces this for approved/active
        # rows; we mirror it for all non-editable states so the API gives a
        # clean 409 instead of a raw trigger exception.
        raise HTTPException(
            status_code=409,
            detail={
                "message": f"Data source is in '{row.status}' — only drafts and rejected data sources are editable.",
                "current_status": row.status,
            },
        )

    # Snapshot pre-mutation state for the audit diff. connector_values is
    # intentionally excluded — it may carry connector secrets/tokens and
    # must never be written to logs.
    before_state = {
        "name": row.name,
        "description": row.description,
        "classification": row.classification,
        "pii_handling": row.pii_handling,
        "chunking_strategy": row.chunking_strategy,
        "use_case": row.use_case,
        "tags": list(row.tags or []),
        "owners": list(row.owners or []),
        "exclusion_filters": list(row.exclusion_filters or []),
    }

    data = payload.model_dump(exclude_unset=True)
    connector_values_changed = "connector_values" in data
    if connector_values_changed:
        new_values = data.pop("connector_values") or {}
        row.connector_values = new_values
        row.scope = new_values

    # Extract owners before applying other fields (owners stored on both RAG entity and studio_role_assignment)
    new_owners = data.pop("owners", None)

    for k, v in data.items():
        setattr(row, k, v)

    if connector_values_changed:
        identity_fields = await _get_identity_fields(db, row.connector_type)
        row.identity_hash = _compute_identity_hash(
            row.connector_type, row.connector_values or {}, identity_fields
        )

    row.updated_at = _now()
    row.updated_by = principal.email

    await _commit_or_raise(db)
    await db.refresh(row)

    # Update co-owners if provided. Only owner or super-admin can change ownership.
    if new_owners is not None:
        normalized_owners = _normalize_owners(new_owners)
        row.owners = list(normalized_owners)
        await _sync_and_commit_ownership(db, studio_db, "udp_data_source", row.id, normalized_owners, revoke_missing=True, raise_on_failure=True)
    else:
        await db.commit()

    _audit(
        "data_source.update",
        actor=principal.email,
        target_type="data_source",
        target_id=str(row.id),
        target_name=row.name,
        before=before_state,
        after={
            "name": row.name,
            "description": row.description,
            "classification": row.classification,
            "pii_handling": row.pii_handling,
            "chunking_strategy": row.chunking_strategy,
            "use_case": row.use_case,
            "tags": list(row.tags or []),
            "owners": list(row.owners or []),
            "exclusion_filters": list(row.exclusion_filters or []),
        },
    )

    by_ds = await _collection_ids_containing(db, [row.id])
    return await _data_source_to_dict(row, by_ds.get(row.id, []), db)


@router.delete("/data-sources/{ds_id}")
async def archive_data_source(
    ds_id: str,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    row = await _check_ownership_and_get_row(ds_id, principal, studio_db, db, "udp_data_source", DataSourceConfig)

    prior_status = row.status
    row.status = _ARCHIVED
    row.updated_at = _now()
    row.updated_by = principal.email
    await db.commit()

    _audit(
        "data_source.archive",
        actor=principal.email,
        target_type="data_source",
        target_id=str(row.id),
        target_name=row.name,
        from_status=prior_status,
        to_status=row.status,
    )

    return {"id": str(row.id), "status": row.status}


@router.post("/data-sources/{ds_id}/transition")
async def transition_data_source(
    ds_id: str,
    payload: DataSourceTransitionIn,
    background: BackgroundTasks,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    _validate_uuid(ds_id, "ds_id")
    ds_id_uuid = uuid.UUID(ds_id)

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    row = (await db.execute(
        select(DataSourceConfig).where(DataSourceConfig.id == ds_id_uuid)
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")

    # Validate rejection reason before any other checks
    _validate_rejection_reason(payload)

    # Branch on transition type: approve/reject require UDP RAG admin, others require owner
    if payload.status in {_APPROVED, _REJECTED}:
        _require_udp_rag_admin(principal)
    else:
        # For other transitions, require ownership
        if not principal.is_super_admin and not await principal_is_owner(
            studio_db, principal, "udp_data_source", ds_id
        ):
            raise HTTPException(status_code=403, detail="You do not have permission to transition this data source.")

    _check_transition_allowed(row.status, payload.status)

    prior_status = _apply_transition(
        row,
        to_status=payload.status,
        actor_id=principal.email,
        reason=payload.reason,
        approved_by=payload.approved_by,
    )

    await _commit_or_raise(db)
    await db.refresh(row)

    # Slack the review channel when a row crosses into pending_review. Only
    # on the first crossing — repeated transitions or no-op writes shouldn't
    # double-notify. Runs after the response is returned, so Slack latency
    # never blocks the user.
    if payload.status == _PENDING_REVIEW and prior_status != _PENDING_REVIEW:
        background.add_task(notify_submitted_for_review, row, principal.email)

    _audit(
        "data_source.transition",
        actor=principal.email,
        target_type="data_source",
        target_id=str(row.id),
        target_name=row.name,
        from_status=prior_status,
        to_status=row.status,
        reason=payload.reason,
    )
    by_ds = await _collection_ids_containing(db, [row.id])
    return await _data_source_to_dict(row, by_ds.get(row.id, []), db)


# ---------------------------------------------------------------------------
# Collections  (data_collection_configs)
# ---------------------------------------------------------------------------


class CollectionIn(BaseModel):
    name: str
    description: str
    config: Dict[str, Any] = Field(default_factory=dict)
    data_source_ids: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    owners: List[str] = Field(default_factory=list)


class CollectionPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    data_source_ids: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    owners: Optional[List[str]] = None


class CollectionTransitionIn(BaseModel):
    status: TransitionStatus
    approved_by: Optional[str] = None
    reason: Optional[str] = None


async def _skill_ids_for(db: AsyncSession, collection_id: uuid.UUID) -> List[str]:
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(
        select(ConsumerCollectionBinding.consumer_external_id).where(
            and_(
                ConsumerCollectionBinding.consumer_kind == ConsumerKind.Skill.value,
                ConsumerCollectionBinding.collection_id == collection_id,
            )
        )
    )).scalars().all()
    return [str(r) for r in rows]


async def _skill_ids_for_many(
    db: AsyncSession, collection_ids: List[uuid.UUID]
) -> Dict[uuid.UUID, List[str]]:
    if not collection_ids:
        return {}
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(
        select(
            ConsumerCollectionBinding.collection_id,
            ConsumerCollectionBinding.consumer_external_id,
        ).where(
            and_(
                ConsumerCollectionBinding.consumer_kind == ConsumerKind.Skill.value,
                ConsumerCollectionBinding.collection_id.in_(collection_ids),
            )
        )
    )).all()
    by_col: Dict[uuid.UUID, List[str]] = {}
    for col_id, skill_id in rows:
        by_col.setdefault(col_id, []).append(str(skill_id))
    return by_col


def _collection_to_dict(c: DataCollectionConfig, skill_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    status_note = c.__dict__.get("status_note") or {}
    rejection_reason = status_note.get("reason") if status_note.get("status") == _REJECTED else None

    return {
        "id": str(c.id),
        "name": c.name,
        "description": c.description,
        "version": c.version,
        "internal_id": str(c.internal_id),
        "parent_id": str(c.parent_id) if c.parent_id else None,
        "status": c.status,
        "config": c.config,
        "data_source_ids": [str(d) for d in (c.data_source_ids or [])],
        "tags": list(c.tags or []),
        "owners": list(c.owners or []),
        "skill_ids": list(skill_ids or []),
        "activated_at": c.activated_at.isoformat() if c.activated_at else None,
        "last_run_at": c.last_run_at.isoformat() if c.last_run_at else None,
        "next_run_at": c.next_run_at.isoformat() if c.next_run_at else None,
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_by": c.updated_by,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "approved_by": c.approved_by,
        "approved_at": c.approved_at.isoformat() if c.approved_at else None,
        "status_note": status_note,
        "rejection_reason": rejection_reason,
    }


@router.get("/collections")
async def list_collections(
    status: Optional[str] = None,
    internal_id: Optional[str] = None,
    mine: bool = Query(False),
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_rag_db),
):
    stmt = select(DataCollectionConfig)
    conds = []
    if status:
        conds.append(DataCollectionConfig.status == status)
    if internal_id:
        _validate_uuid(internal_id, "internal_id")
        conds.append(DataCollectionConfig.internal_id == internal_id)
    if mine:
        email = _extract_actor(authorization)
        if email:
            # TODO: When DataCollectionConfig.owners column is dropped, switch to studio_role_assignment join
            conds.append(
                or_(
                    DataCollectionConfig.created_by == email,
                    DataCollectionConfig.owners.any(email),
                )
            )
        else:
            return []
    if conds:
        stmt = stmt.where(and_(*conds))
    stmt = (
        stmt.order_by(
            DataCollectionConfig.name.asc(),
            DataCollectionConfig.version.desc(),
        )
        .offset(offset)
        .limit(limit)  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    )
    rows = (await db.execute(stmt)).scalars().all()  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    if not rows:
        return []
    by_col = await _skill_ids_for_many(db, [r.id for r in rows])
    return [_collection_to_dict(r, by_col.get(r.id, [])) for r in rows]


@router.get("/collections/{collection_id}")
async def get_collection(collection_id: str, db: AsyncSession = Depends(get_rag_db)):
    _validate_uuid(collection_id, "collection_id")
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    row = (await db.execute(
        select(DataCollectionConfig).where(DataCollectionConfig.id == uuid.UUID(collection_id))
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Collection not found")
    return _collection_to_dict(row, await _skill_ids_for(db, row.id))


@router.post("/collections")
async def create_collection(
    payload: CollectionIn,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    for did in payload.data_source_ids:
        _validate_uuid(did, "data_source_id")

    await _assert_data_sources_linkable(db, payload.data_source_ids)

    new_id = uuid.uuid4()
    owners_to_store = _normalize_owners(payload.owners, principal.email)

    row = DataCollectionConfig(
        id=new_id,
        name=payload.name,
        description=payload.description,
        version=1,
        internal_id=new_id,
        status=_DRAFT,
        config=payload.config,
        data_source_ids=[uuid.UUID(d) for d in payload.data_source_ids],
        tags=list(payload.tags),
        # owners: stored on RAG entity for query performance; also tracked in studio_role_assignment
        owners=list(owners_to_store),
        created_by=principal.email,
    )
    db.add(row)
    await _sync_and_commit_ownership(db, studio_db, "udp_data_collection", new_id, owners_to_store, raise_on_failure=True)
    await db.refresh(row)

    _audit(
        "collection.create",
        actor=principal.email,
        target_type="collection",
        target_id=str(row.id),
        target_name=row.name,
        after={
            "name": row.name,
            "version": row.version,
            "internal_id": str(row.internal_id),
            "status": row.status,
            "data_source_ids": [str(d) for d in row.data_source_ids or []],
            "tags": list(row.tags or []),
            "owners": list(row.owners or []),
        },
    )

    return _collection_to_dict(row, await _skill_ids_for(db, row.id))


@router.patch("/collections/{collection_id}")
async def update_collection(
    collection_id: str,
    payload: CollectionPatch,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    """Edit-after-draft forks a new version chained via parent_id.

    Draft and rejected collections are edited in place. Anything else: clone
    with version+1 sharing the same internal_id; the new row starts as draft.
    Membership (data_source_ids) is frozen post-draft by the
    dcc_membership_guard trigger, so we set it on the new draft row instead.
    """
    row = await _check_ownership_and_get_row(collection_id, principal, studio_db, db, "udp_data_collection", DataCollectionConfig)

    if payload.data_source_ids is not None:
        for did in payload.data_source_ids:
            _validate_uuid(did, "data_source_id")
        await _assert_data_sources_linkable(db, payload.data_source_ids)

    if row.status in EDITABLE_STATUS:
        before_state = {
            "name": row.name,
            "description": row.description,
            "data_source_ids": [str(d) for d in row.data_source_ids or []],
            "tags": list(row.tags or []),
            "owners": list(row.owners or []),
        }

        if payload.config is not None:
            row.config = payload.config
        if payload.name is not None:
            row.name = payload.name
        if payload.description is not None:
            row.description = payload.description
        if payload.data_source_ids is not None:
            row.data_source_ids = [uuid.UUID(d) for d in payload.data_source_ids]
        if payload.tags is not None:
            row.tags = list(payload.tags)
        # Note: owners is managed via studio_role_assignment, not RAG entity
        new_owners = payload.owners

        row.updated_at = _now()
        row.updated_by = principal.email
        await _commit_or_raise(db)
        await db.refresh(row)

        # Update co-owners if provided
        if new_owners is not None:
            normalized_owners = _normalize_owners(new_owners)
            row.owners = list(normalized_owners)
            await _sync_and_commit_ownership(db, studio_db, "udp_data_collection", row.id, normalized_owners, revoke_missing=True, raise_on_failure=True)
        else:
            await db.commit()

        _audit(
            "collection.update",
            actor=principal.email,
            target_type="collection",
            target_id=str(row.id),
            target_name=row.name,
            before=before_state,
            after={
                "name": row.name,
                "description": row.description,
                "data_source_ids": [str(d) for d in row.data_source_ids or []],
                "tags": list(row.tags or []),
                "owners": list(row.owners or []),
            },
        )

        return _collection_to_dict(row, await _skill_ids_for(db, row.id))

    # Past draft: fork a new version sharing internal_id.
    nothing_changed = (
        payload.config is None
        and payload.name is None
        and payload.description is None
        and payload.data_source_ids is None
        and payload.tags is None
        and payload.owners is None
    )
    if nothing_changed:
        return _collection_to_dict(row, await _skill_ids_for(db, row.id))

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    new_version = (await db.execute(
        select(sqlfunc.coalesce(sqlfunc.max(DataCollectionConfig.version), 0)).where(
            DataCollectionConfig.internal_id == row.internal_id
        )
    )).scalar_one()
    new_id = uuid.uuid4()
    new_links = (
        [uuid.UUID(d) for d in payload.data_source_ids]
        if payload.data_source_ids is not None
        else list(row.data_source_ids or [])
    )
    # payload.owners omitted means "keep the fork's owners as they were" — not "wipe down to
    # just the actor forking it". Fall back to the source row's existing owners in that case.
    new_owners = payload.owners if payload.owners is not None else list(row.owners or [])
    owners_to_store = _normalize_owners(new_owners, principal.email)

    new_row = DataCollectionConfig(
        id=new_id,
        name=payload.name or row.name,
        description=payload.description if payload.description is not None else row.description,
        version=int(new_version) + 1,
        internal_id=row.internal_id,
        parent_id=row.id,
        status=_DRAFT,
        config=payload.config if payload.config is not None else row.config,
        data_source_ids=new_links,
        tags=list(payload.tags) if payload.tags is not None else list(row.tags or []),
        # owners: stored on RAG entity for query performance; also tracked in studio_role_assignment
        owners=list(owners_to_store),
        created_by=row.created_by,
        updated_by=principal.email,
    )
    db.add(new_row)
    await _commit_or_raise(db)
    await db.refresh(new_row)

    # Sync ownership (critical for fork - without it, the fork has no owners)
    await _sync_and_commit_ownership(db, studio_db, "udp_data_collection", new_id, owners_to_store, raise_on_failure=True)

    _audit(
        "collection.fork",
        actor=principal.email,
        target_type="collection",
        target_id=str(new_row.id),
        target_name=new_row.name,
        parent_id=str(row.id),
        internal_id=str(new_row.internal_id),
        version=new_row.version,
    )

    return _collection_to_dict(new_row, await _skill_ids_for(db, new_row.id))


@router.post("/collections/{collection_id}/transition")
async def transition_collection(
    collection_id: str,
    payload: CollectionTransitionIn,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_rag_db),
    studio_db: AsyncSession = Depends(get_db),
):
    _validate_uuid(collection_id, "collection_id")
    collection_id_uuid = uuid.UUID(collection_id)

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    row = (await db.execute(
        select(DataCollectionConfig).where(DataCollectionConfig.id == collection_id_uuid)
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Collection not found")

    # Validate rejection reason before any other checks
    _validate_rejection_reason(payload)

    # Branch on transition type: approve/reject require UDP RAG admin, others require owner
    if payload.status in {_APPROVED, _REJECTED}:
        _require_udp_rag_admin(principal)
    else:
        # For other transitions, require ownership
        if not principal.is_super_admin and not await principal_is_owner(
            studio_db, principal, "udp_data_collection", collection_id
        ):
            raise HTTPException(status_code=403, detail="You do not have permission to transition this collection.")

    # Auto-approve logic: if transitioning to pending_review from draft, walk the
    # collection straight through pending_review → approved → active. Each hop is
    # still validated against the shared VALID_TRANSITIONS map (both are already
    # legal single-step transitions), so this never requires widening that map.
    # (DB trigger validates all DSs are active; if not, transaction fails and we catch it below)
    if payload.status == _PENDING_REVIEW and row.status == _DRAFT:
        hops = [
            (_PENDING_REVIEW, principal.email),
            (_APPROVED, "system_validation"),
            (_ACTIVE, "system_validation"),
        ]

        for hop_status, actor_id in hops:
            _check_transition_allowed(row.status, hop_status)
            prev_hop_status = _apply_transition(
                row,
                to_status=hop_status,
                actor_id=actor_id,
                approved_by=principal.email if hop_status == _APPROVED else None,
            )

            # Flush within transaction so DB triggers run (e.g., dcc_membership_guard on draft→pending_review).
            # A trigger rejection (e.g. a linked data source isn't active) raises IntegrityError here, not at
            # the final commit—catch it the same way _commit_or_raise does so it surfaces as 409, not 500.
            try:
                await db.flush()
            except IntegrityError as exc:
                await db.rollback()
                raise HTTPException(status_code=409, detail=f"Conflict: {exc.orig}")
            await db.refresh(row)

            _audit(
                "collection.transition",
                actor=actor_id,
                target_type="collection",
                target_id=str(row.id),
                target_name=row.name,
                internal_id=str(row.internal_id),
                from_status=prev_hop_status,
                to_status=hop_status,
            )

        # Single commit for all hops
        await _commit_or_raise(db)
    else:
        # Standard single-step transition for all other cases
        _check_transition_allowed(row.status, payload.status)
        prior_status = _apply_transition(
            row,
            to_status=payload.status,
            actor_id=principal.email,
            reason=payload.reason,
            approved_by=payload.approved_by,
        )

        await _commit_or_raise(db)
        await db.refresh(row)

        _audit(
            "collection.transition",
            actor=principal.email,
            target_type="collection",
            target_id=str(row.id),
            target_name=row.name,
            internal_id=str(row.internal_id),
            from_status=prior_status,
            to_status=row.status,
            reason=payload.reason,
        )

    return _collection_to_dict(row, await _skill_ids_for(db, row.id))


# ---------------------------------------------------------------------------
# Consumer bindings  (consumer_collection_bindings)
# ---------------------------------------------------------------------------


class ConsumerBindingIn(BaseModel):
    consumer_kind: ConsumerKind
    consumer_external_id: str
    consumer_name: str = ""
    collection_id: str


@router.get("/consumer-bindings")
async def list_consumer_bindings(
    consumer_kind: Optional[str] = Query(None, pattern="^(agent|skill)$"),
    collection_id: Optional[str] = None,
    db: AsyncSession = Depends(get_rag_db),
):
    stmt = select(ConsumerCollectionBinding)
    conds = []
    if consumer_kind:
        conds.append(ConsumerCollectionBinding.consumer_kind == consumer_kind)
    if collection_id:
        _validate_uuid(collection_id, "collection_id")
        conds.append(ConsumerCollectionBinding.collection_id == uuid.UUID(collection_id))
    if conds:
        stmt = stmt.where(and_(*conds))
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(stmt)).scalars().all()
    return [_binding_to_dict(r) for r in rows]


@router.put("/consumer-bindings")
async def upsert_consumer_binding(
    payload: ConsumerBindingIn,
    principal: Principal = Depends(_auth_dep),
    db: AsyncSession = Depends(get_db),
):
    """Upsert one binding per (consumer_kind, consumer_external_id). Super-admin only.
    """
    if not principal.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Only admins can manage consumer bindings.",
        )

    _validate_uuid(payload.collection_id, "collection_id")
    return await _upsert_consumer_binding(
        payload.consumer_kind,
        payload.consumer_external_id,
        payload.consumer_name,
        payload.collection_id,
        principal.email,
    )


@router.delete("/consumer-bindings/{consumer_kind}/{consumer_external_id}")
async def delete_consumer_binding(
    consumer_kind: str,
    consumer_external_id: str,
    principal: Principal = Depends(_auth_dep),
):
    """Detach an agent/skill from its collection. Super-admin only for the same reason as upsert.
    """
    if not principal.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Only admins can manage consumer bindings.",
        )

    if consumer_kind not in {ConsumerKind.Agent.value, ConsumerKind.Skill.value}:
        raise HTTPException(status_code=400, detail="consumer_kind must be 'agent' or 'skill'")
    removed = await _delete_consumer_binding(consumer_kind, consumer_external_id, principal.email)
    if not removed:
        raise HTTPException(status_code=404, detail="Binding not found")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Document list & detail endpoints
# ---------------------------------------------------------------------------

# connector_type values used in data_source_configs → source_system in source_items
_CONNECTOR_TYPE_TO_SOURCE_SYSTEM: Dict[str, str] = {
    "confluence": "confluence",
    "gdrive": "gdrive",
    "highspot": "highspot",
    "salesforce": "salesforce",
    "salesforce-kb": "salesforce",
    "servicenow": "servicenow",
    "servicenow-kb": "servicenow",
    "simpplr": "simpplr",
    "landing": "simpplr",
    "public-okta": "public-okta",
    "public-auth0": "public-auth0",
    "public-developer": "public-developer",
    "rewards-okta": "rewards-okta",
    "auth0-blog": "auth0-blog",
    "public-okta-www": "public-okta-www",
}


def _dt_iso(dt: Any) -> Optional[str]:
    if dt is None:
        return None
    return dt.isoformat()

_DOCUMENT_IDENTITY_FIELDS = (
    "title",
    "content_url",
    "external_id",
    "space_key",
    "fga_object_id",
    "sensitivity_tier",
)


def _redact_document_identity(item: Dict[str, Any]) -> Dict[str, Any]:
    """Null out identity-bearing fields in place; pipeline.error_summary too
    (ingestion failures often echo the title or a file path)."""
    for field in _DOCUMENT_IDENTITY_FIELDS:
        item[field] = None
    if item["pipeline"]:
        item["pipeline"]["error_summary"] = None
    return item


@router.get("/data-sources/{ds_id}/documents")
async def list_documents_for_data_source(
    ds_id: str,
    limit: int = Query(25, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_rag_db),
    principal: Principal = Depends(_auth_dep),
) -> Dict[str, Any]:
    """Return source_items + pipeline state for a data source, paginated.

    Listing documents bypasses the knowledge platform's own per-document read
    check (that only runs in `_check_document_fga_access`, used by the
    chunk/permissions routes). Until this list is itself FGA-checked, the
    identity-bearing fields in _DOCUMENT_IDENTITY_FIELDS — which can reveal
    sensitive matters on their own — are redacted for everyone except UDP
    RAG admins.
    """
    can_view_identity = can_view_document_identity(principal)
    ds_uuid = uuid.UUID(_validate_uuid(ds_id, "ds_id"))

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    ds = (await db.execute(
        select(DataSourceConfig).where(DataSourceConfig.id == ds_uuid)
    )).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found")

    source_system = _CONNECTOR_TYPE_TO_SOURCE_SYSTEM.get(ds.connector_type)

    # Build base query joining source_items with document_pipeline_state
    stmt = (
        select(SourceItem, DocumentPipelineState)
        .outerjoin(DocumentPipelineState, DocumentPipelineState.source_item_id == SourceItem.id)
        .where(SourceItem.deleted_at.is_(None))
    )

    # Use data_source_ids array column for filtering
    stmt = stmt.where(SourceItem.data_source_ids.contains([ds_uuid]))

    if status:
        stmt = stmt.where(DocumentPipelineState.status == status)

    count_stmt = select(sqlfunc.count()).select_from(stmt.subquery())
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    total = (await db.execute(count_stmt)).scalar_one()

    rows = (await db.execute(  # nosemgrep: python.fastapi.db.generic-sql-fastapi
        stmt.order_by(SourceItem.first_indexed_at.desc().nulls_last()).offset(offset).limit(limit)  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    )).all()

    items = []
    for si, dps in rows:
        item = {
            "id": str(si.id),
            "title": si.title,
            "content_url": si.content_url,
            "item_type": si.item_type,
            "external_id": si.external_id,
            "space_key": si.space_key,
            "fga_object_id": si.fga_object_id,
            "fga_sync_status": si.fga_sync_status,
            "sensitivity_tier": si.sensitivity_tier,
            "first_indexed_at": _dt_iso(si.first_indexed_at),
            "source_modified_at": _dt_iso(si.source_modified_at),
            "pipeline": {
                "status": dps.status if dps else None,
                "error_summary": dps.error_summary if dps else None,
                "retry_count": dps.retry_count if dps else None,
                "last_ingested_at": _dt_iso(dps.last_ingested_at) if dps else None,
                "last_classified_at": _dt_iso(dps.last_classified_at) if dps else None,
                "last_chunked_at": _dt_iso(dps.last_chunked_at) if dps else None,
                "last_embedded_at": _dt_iso(dps.last_embedded_at) if dps else None,
                "last_indexed_at": _dt_iso(dps.last_indexed_at) if dps else None,
            } if dps else None,
        }
        if not can_view_identity:
            _redact_document_identity(item)
        items.append(item)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "source_system": source_system,
        "items": items,
    }


_SOURCE_SYSTEM_TO_INDEX: Dict[str, str] = {
    "confluence": "knowledge-confluence",
    "servicenow": "knowledge-servicenow",
    "gdrive": "knowledge-gdrive",
    "salesforce": "knowledge-salesforce",
    "public-okta": "knowledge-public-okta",
    "public-auth0": "knowledge-public-auth0",
    "public-developer": "knowledge-public-developer",
    "simpplr": "knowledge-simpplr",
    "highspot": "knowledge-highspot",
    "okta-kb": "knowledge-okta-kb",
    "auth0-blog": "knowledge-auth0-blog",
    "public-okta-www": "knowledge-public-okta-www",
    "rewards-okta": "knowledge-rewards-okta",
}


def _get_opensearch_client() -> Any:
    import os as _os
    from opensearchpy import OpenSearch, RequestsHttpConnection
    host_port = _os.getenv("OPENSEARCH_HOST", "localhost:9200")
    host, _, port = host_port.partition(":")
    user = _os.getenv("OPENSEARCH_USER", "admin")
    password = _os.getenv("OPENSEARCH_PASS", "")
    use_ssl = int(port or 9200) == 443 or _os.getenv("OPENSEARCH_USE_SSL", "true").lower() == "true"
    return OpenSearch(
        hosts=[{"host": host, "port": int(port or 9200)}],
        http_auth=(user, password),
        use_ssl=use_ssl,
        verify_certs=True,  # Always verify peer certificate; uses system CA bundle
        connection_class=RequestsHttpConnection,
        timeout=15,
    )


@router.get("/documents/{source_item_id}/chunks")
async def get_document_chunks(
    source_item_id: str,
    request: Request,
    db: AsyncSession = Depends(get_rag_db),
) -> Dict[str, Any]:
    """Fetch OpenSearch chunks for a source_item by fga_object_id."""
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    si = (await db.execute(
        select(SourceItem).where(SourceItem.id == source_item_id)
    )).scalar_one_or_none()
    if not si:
        raise HTTPException(status_code=404, detail="Document not found")

    await _check_document_fga_access(request, si)

    index = _SOURCE_SYSTEM_TO_INDEX.get(si.source_system)
    if not index:
        return {"source_item_id": source_item_id, "total_chunks": 0, "chunks": [], "note": f"no index for {si.source_system}"}

    try:
        os_client = _get_opensearch_client()
        resp = os_client.search(
            index=index,
            body={
                "query": {"term": {"fga_object_id": si.fga_object_id}},
                "_source": {"excludes": ["chunk_vector"]},
                "size": 100,
                "sort": [{"chunk_level": {"order": "asc"}}, "_score"],
            },
        )
        hits = resp.get("hits", {}).get("hits", [])
        chunks = [
            {
                "doc_id": h["_id"],
                "index": index,
                "chunk_text": h["_source"].get("chunk_text", ""),
                "section": (h["_source"].get("metadata") or {}).get("section_heading"),
                "chunk_index": h["_source"].get("chunk_level"),
                "metadata": {k: v for k, v in h["_source"].items() if k != "chunk_vector"},
            }
            for h in hits
        ]
        return {
            "source_item_id": source_item_id,
            "fga_object_id": si.fga_object_id,
            "index": index,
            "total_chunks": len(chunks),
            "chunks": chunks,
        }
    except Exception as e:
        logger.warning("rag_opensearch_chunk_fetch_failed", source_item_id=source_item_id, error=str(e))
        raise HTTPException(status_code=502, detail=f"OpenSearch unavailable: {e}")


@router.get("/documents/{source_item_id}/permissions")
async def get_document_permissions(
    source_item_id: str,
    request: Request,
    db: AsyncSession = Depends(get_rag_db),
) -> Dict[str, Any]:
    """Return current FGA grants for a document from fga_tuple_changes."""
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    si = (await db.execute(
        select(SourceItem).where(SourceItem.id == source_item_id)
    )).scalar_one_or_none()
    if not si:
        raise HTTPException(status_code=404, detail="Document not found")

    await _check_document_fga_access(request, si)

    # Get all tuple changes for this object, ordered oldest→newest so dedup keeps latest
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (await db.execute(
        select(FgaTupleChange)
        .where(FgaTupleChange.object == si.fga_object_id)
        .order_by(FgaTupleChange.change_id.asc())
    )).scalars().all()

    # Deduplicate: last action per (user_or_group, relation)
    state: Dict[tuple, Any] = {}
    for row in rows:
        key = (row.user_or_group, row.relation)
        state[key] = row

    grants = [
        {
            "principal": row.user_or_group,
            "relation": row.relation,
            "applied_at": _dt_iso(row.applied_at),
        }
        for (_, _), row in state.items()
        if row.action == "write"
    ]

    return {
        "source_item_id": source_item_id,
        "fga_object_id": si.fga_object_id,
        "fga_sync_status": si.fga_sync_status,
        "sensitivity_tier": si.sensitivity_tier,
        "grants": grants,
    }
