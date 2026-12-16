"""Digital Coworker administration and read APIs.

Digital Coworkers are backed by the existing ``skill_category`` records. This
module adds product metadata without changing the category contract consumed by
existing Skill APIs.
"""

import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, Iterable

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from database import Skill, SkillCategory, get_db
from middleware.rbac import Principal, require_authenticated, require_super_admin
from observability import get_logger
from skills.status import SkillStatus
from schemas import (
    CreateDigitalCoworkerRequest,
    DigitalCoworkerListResponse,
    DigitalCoworkerLogoResponse,
    DigitalCoworkerResponse,
    ReorderDigitalCoworkersRequest,
    UpdateDigitalCoworkerRequest,
)
from util.audit import audit

logger = get_logger(__name__)
router = APIRouter(prefix="/api/digital-coworkers", tags=["digital-coworkers"])

_authenticated_only = require_authenticated()
_super_admin_only = require_super_admin()

MAX_LOGO_BYTES = 100 * 1024
_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_FORBIDDEN_SVG_ELEMENTS = {
    "a",
    "animate",
    "animateMotion",
    "animateTransform",
    "discard",
    "foreignObject",
    "iframe",
    "image",
    "script",
    "set",
    "style",
}
_UNSAFE_SVG_VALUE = re.compile(
    r"(?:javascript:|data:|https?:|file:|//|@import|expression\s*\()",
    re.IGNORECASE,
)
_URL_REFERENCE = re.compile(r"url\s*\(\s*([^)]*)\)", re.IGNORECASE)
_FORBIDDEN_XML_DECLARATION = re.compile(
    rb"<!\s*(?:doctype|entity)\b",
    re.IGNORECASE,
)


def _local_name(value: str) -> str:
    return value.rsplit("}", 1)[-1]


def sanitize_svg(payload: bytes) -> str:
    """Validate and normalize a passive SVG icon before it reaches storage."""
    if not payload:
        raise ValueError("The SVG file is empty.")
    if len(payload) > MAX_LOGO_BYTES:
        raise ValueError("The SVG file must be 100 KB or smaller.")

    if _FORBIDDEN_XML_DECLARATION.search(payload):
        raise ValueError("SVG document types and entities are not allowed.")

    try:
        root = ET.fromstring(payload)
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise ValueError("The uploaded file is not valid SVG.") from exc

    if _local_name(root.tag) != "svg":
        raise ValueError("The uploaded document must have an <svg> root element.")

    for element in root.iter():
        namespace = element.tag[1:].split("}", 1)[0] if element.tag.startswith("{") else None
        name = _local_name(element.tag)
        if namespace not in (None, _SVG_NAMESPACE):
            raise ValueError("SVG elements from external namespaces are not allowed.")
        if name in _FORBIDDEN_SVG_ELEMENTS:
            raise ValueError(f"The <{name}> SVG element is not allowed.")

        for attribute, raw_value in element.attrib.items():
            attribute_name = _local_name(attribute)
            value = raw_value.strip()
            if attribute_name.lower().startswith("on"):
                raise ValueError("SVG event-handler attributes are not allowed.")
            if _UNSAFE_SVG_VALUE.search(value):
                raise ValueError("SVG external references and executable content are not allowed.")
            if attribute_name in {"href", "xlink:href"} and value and not value.startswith("#"):
                raise ValueError("SVG links must reference an element in the same document.")
            for reference in _URL_REFERENCE.findall(value):
                if not reference.strip(" \t\"'").startswith("#"):
                    raise ValueError("SVG URL references must remain inside the document.")

    root.set("width", "48")
    root.set("height", "48")
    ET.register_namespace("", _SVG_NAMESPACE)
    return ET.tostring(root, encoding="unicode", method="xml")


def _sanitize_svg_text(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return sanitize_svg(value.encode("utf-8"))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_LOGO", "message": str(exc)},
        ) from exc


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not slug:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_SLUG", "message": "A slug could not be generated."},
        )
    return slug[:100].rstrip("-")


async def _skill_counts_by_category(
    db: AsyncSession, category_ids: Iterable[uuid.UUID]
) -> Dict[uuid.UUID, int]:
    ids = list(category_ids)
    if not ids:
        return {}

    result = await db.execute(
        select(
            Skill.category_id,
            func.count(Skill.skill_id).label("skill_count"),
        )
        .where(
            Skill.category_id.in_(ids),
            Skill.status == SkillStatus.Active.value,
            Skill.deleted_at.is_(None),
        )
        .group_by(Skill.category_id)
    )
    return {row.category_id: row.skill_count for row in result.all()}


def _to_response(
    coworker: SkillCategory,
    skill_count: int,
) -> DigitalCoworkerResponse:
    return DigitalCoworkerResponse(
        id=str(coworker.category_id),
        category_name=coworker.category_name,
        display_name=coworker.display_name,
        slug=coworker.slug,
        subtitle=coworker.subtitle,
        capabilities=list(coworker.capabilities or []),
        status=coworker.status,
        display_order=coworker.display_order,
        has_logo=bool(coworker.logo_svg),
        skill_count=skill_count,
        created_at=coworker.created_at,
        updated_at=coworker.updated_at,
    )


async def _get_coworker_or_404(
    db: AsyncSession,
    coworker_id: uuid.UUID,
    *,
    lock: bool = False,
    principal: Principal | None = None,
    audit_action: str | None = None,
) -> SkillCategory:
    query = select(SkillCategory).where(
        SkillCategory.category_id == coworker_id,
        SkillCategory.deleted_at.is_(None),
    )
    if lock:
        query = query.with_for_update()
    result = await db.execute(query)
    coworker = result.scalar_one_or_none()
    if coworker is None:
        if principal is not None and audit_action is not None:
            _audit_failure(
                audit_action,
                principal,
                coworker_id,
                reason="not_found",
                http_status=status.HTTP_404_NOT_FOUND,
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DIGITAL_COWORKER_NOT_FOUND", "message": "Digital coworker not found."},
        )
    return coworker


async def _response_for(db: AsyncSession, coworker: SkillCategory) -> DigitalCoworkerResponse:
    counts = await _skill_counts_by_category(db, [coworker.category_id])
    return _to_response(coworker, counts.get(coworker.category_id, 0))


def _audit(action: str, principal: Principal, target_id: str | uuid.UUID, **fields: Any) -> None:
    audit(
        action,
        principal.email,
        target_type="digital_coworker",
        target_id=str(target_id),
        digital_coworker_audit=True,
        **fields,
    )


def _audit_failure(
    action: str,
    principal: Principal,
    target_id: str | uuid.UUID,
    *,
    reason: str,
    http_status: int,
    result: str = "denied",
    **fields: Any,
) -> None:
    _audit(
        action,
        principal,
        target_id,
        result=result,
        reason=reason,
        http_status=http_status,
        **fields,
    )


@router.get("", response_model=DigitalCoworkerListResponse)
async def list_digital_coworkers(
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_authenticated_only),
):
    conditions = [SkillCategory.deleted_at.is_(None)]
    if not principal.is_super_admin:
        conditions.append(SkillCategory.status == "active")
    result = await db.execute(
        select(SkillCategory)
        .where(*conditions)
        .order_by(
            SkillCategory.display_order.asc().nulls_last(),
            SkillCategory.display_name,
            SkillCategory.category_id,
        )
    )
    coworkers = list(result.scalars().all())
    counts = await _skill_counts_by_category(db, [item.category_id for item in coworkers])
    items = [_to_response(item, counts.get(item.category_id, 0)) for item in coworkers]
    return DigitalCoworkerListResponse(items=items, total=len(items))


@router.patch("/order", status_code=status.HTTP_200_OK)
async def reorder_digital_coworkers(
    request: ReorderDigitalCoworkersRequest,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    ids = [item.id for item in request.items]
    result = await db.execute(
        select(SkillCategory)
        .where(
            SkillCategory.category_id.in_(ids),
            SkillCategory.deleted_at.is_(None),
        )
        .with_for_update()
    )
    coworkers = {item.category_id: item for item in result.scalars().all()}
    missing = [str(item) for item in ids if item not in coworkers]
    if missing:
        await db.rollback()
        _audit_failure(
            "digital_coworker.reorder",
            principal,
            "batch",
            reason="coworker_not_found",
            http_status=status.HTTP_404_NOT_FOUND,
            requested_count=len(ids),
            missing_count=len(missing),
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DIGITAL_COWORKER_NOT_FOUND",
                "message": "One or more digital coworkers were not found.",
                "ids": missing,
            },
        )

    now = datetime.now(timezone.utc)
    before = {str(item_id): coworkers[item_id].display_order for item_id in ids}
    after = {}
    for order_item in request.items:
        coworker = coworkers[order_item.id]
        coworker.display_order = order_item.display_order
        coworker.updated_at = now
        coworker.last_updated_by = principal.email
        after[str(order_item.id)] = order_item.display_order
    try:
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.reorder",
            principal,
            "batch",
            reason="database_error",
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            result="error",
            error_type=type(exc).__name__,
        )
        raise
    audit(
        "digital_coworker.reorder",
        principal.email,
        target_type="digital_coworker",
        target_id="batch",
        before=before,
        after=after,
        digital_coworker_audit=True,
    )
    return {"message": "Digital coworker order updated successfully."}


@router.get("/{coworker_id}", response_model=DigitalCoworkerResponse)
async def get_digital_coworker(
    coworker_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_authenticated_only),
):
    coworker = await _get_coworker_or_404(db, coworker_id)
    if not principal.is_super_admin and coworker.status != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DIGITAL_COWORKER_NOT_FOUND", "message": "Digital coworker not found."},
        )
    return await _response_for(db, coworker)


@router.post("", response_model=DigitalCoworkerResponse, status_code=status.HTTP_201_CREATED)
async def create_digital_coworker(
    request: CreateDigitalCoworkerRequest,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    try:
        sanitized_logo = _sanitize_svg_text(request.logo_svg)
    except HTTPException:
        _audit_failure(
            "digital_coworker.create",
            principal,
            "new",
            reason="invalid_svg",
            http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        raise
    try:
        slug = request.slug or _slugify(request.display_name)
    except HTTPException:
        _audit_failure(
            "digital_coworker.create",
            principal,
            "new",
            reason="invalid_slug",
            http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        raise
    duplicate = await db.execute(
        select(SkillCategory.category_id)
        .where(
            SkillCategory.deleted_at.is_(None),
            or_(
                func.lower(SkillCategory.category_name) == request.category_name.casefold(),
                func.lower(SkillCategory.display_name) == request.display_name.casefold(),
                SkillCategory.slug == slug,
            ),
        )
        .limit(1)
    )
    if duplicate.scalar_one_or_none() is not None:
        _audit_failure(
            "digital_coworker.create",
            principal,
            "new",
            reason="duplicate",
            http_status=status.HTTP_409_CONFLICT,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DIGITAL_COWORKER_ALREADY_EXISTS",
                "message": "A digital coworker with this name or slug already exists.",
            },
        )

    coworker = SkillCategory(
        category_name=request.category_name,
        category_description=request.subtitle,
        display_name=request.display_name,
        slug=slug,
        subtitle=request.subtitle,
        capabilities=request.capabilities,
        status=request.status,
        display_order=request.display_order,
        logo_svg=sanitized_logo,
        deleted_at=None,
        created_by=principal.email,
        last_updated_by=principal.email,
    )
    db.add(coworker)
    try:
        await db.commit()
        await db.refresh(coworker)
    except IntegrityError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.create",
            principal,
            "new",
            reason="duplicate",
            http_status=status.HTTP_409_CONFLICT,
            error_type=type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DIGITAL_COWORKER_ALREADY_EXISTS",
                "message": "A digital coworker with this name or slug already exists.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.create",
            principal,
            "new",
            reason="database_error",
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            result="error",
            error_type=type(exc).__name__,
        )
        raise

    _audit(
        "digital_coworker.create",
        principal,
        coworker.category_id,
        after={
            "category_name": coworker.category_name,
            "display_name": coworker.display_name,
            "slug": coworker.slug,
            "status": coworker.status,
            "display_order": coworker.display_order,
        },
    )
    return await _response_for(db, coworker)


@router.patch("/{coworker_id}", response_model=DigitalCoworkerResponse)
async def update_digital_coworker(
    coworker_id: uuid.UUID,
    request: UpdateDigitalCoworkerRequest,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        _audit_failure(
            "digital_coworker.update",
            principal,
            coworker_id,
            reason="no_changes",
            http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "NO_CHANGES", "message": "At least one field must be provided."},
        )
    if "logo_svg" in changes and changes["logo_svg"] is not None:
        try:
            changes["logo_svg"] = _sanitize_svg_text(changes["logo_svg"])
        except HTTPException:
            _audit_failure(
                "digital_coworker.update",
                principal,
                coworker_id,
                reason="invalid_svg",
                http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
            raise
    required_fields = {"display_name", "slug", "capabilities", "status"}
    if any(changes.get(field) is None for field in required_fields & changes.keys()):
        _audit_failure(
            "digital_coworker.update",
            principal,
            coworker_id,
            reason="null_required_field",
            http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "NULL_FIELD",
                "message": "Display name, slug, capabilities, and status cannot be null.",
            },
        )

    coworker = await _get_coworker_or_404(
        db,
        coworker_id,
        lock=True,
        principal=principal,
        audit_action="digital_coworker.update",
    )
    duplicate_filters = []
    if "display_name" in changes:
        duplicate_filters.append(
            func.lower(SkillCategory.display_name) == changes["display_name"].casefold()
        )
    if "slug" in changes:
        duplicate_filters.append(SkillCategory.slug == changes["slug"])
    if duplicate_filters:
        duplicate = await db.execute(
            select(SkillCategory.category_id)
            .where(
                SkillCategory.category_id != coworker_id,
                SkillCategory.deleted_at.is_(None),
                or_(*duplicate_filters),
            )
            .limit(1)
        )
        if duplicate.scalar_one_or_none() is not None:
            await db.rollback()
            _audit_failure(
                "digital_coworker.update",
                principal,
                coworker_id,
                reason="duplicate",
                http_status=status.HTTP_409_CONFLICT,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DIGITAL_COWORKER_ALREADY_EXISTS",
                    "message": "A digital coworker with this name or slug already exists.",
                },
            )

    logo_updated = "logo_svg" in changes
    auditable_changes = {field: value for field, value in changes.items() if field != "logo_svg"}
    before = {field: getattr(coworker, field) for field in changes if field != "logo_svg"}
    for field, value in changes.items():
        setattr(coworker, field, value)
    coworker.updated_at = datetime.now(timezone.utc)
    coworker.last_updated_by = principal.email
    try:
        await db.commit()
        await db.refresh(coworker)
    except IntegrityError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.update",
            principal,
            coworker_id,
            reason="duplicate",
            http_status=status.HTTP_409_CONFLICT,
            error_type=type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DIGITAL_COWORKER_ALREADY_EXISTS",
                "message": "A digital coworker with this name or slug already exists.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.update",
            principal,
            coworker_id,
            reason="database_error",
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            result="error",
            error_type=type(exc).__name__,
        )
        raise

    _audit(
        "digital_coworker.update",
        principal,
        coworker.category_id,
        before=before,
        after=auditable_changes,
        logo_updated=logo_updated,
    )
    return await _response_for(db, coworker)


@router.put("/{coworker_id}/logo", response_model=DigitalCoworkerLogoResponse)
async def upload_digital_coworker_logo(
    coworker_id: uuid.UUID,
    logo: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    content_type = (logo.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in {"image/svg+xml", "application/svg+xml"}:
        _audit_failure(
            "digital_coworker.logo_update",
            principal,
            coworker_id,
            reason="invalid_content_type",
            http_status=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
        await logo.close()
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"code": "INVALID_LOGO_TYPE", "message": "Only SVG logos are supported."},
        )
    payload = await logo.read(MAX_LOGO_BYTES + 1)
    try:
        sanitized = sanitize_svg(payload)
    except ValueError as exc:
        _audit_failure(
            "digital_coworker.logo_update",
            principal,
            coworker_id,
            reason="invalid_svg",
            http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            byte_count=len(payload),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_LOGO", "message": str(exc)},
        ) from exc
    finally:
        await logo.close()

    coworker = await _get_coworker_or_404(
        db,
        coworker_id,
        lock=True,
        principal=principal,
        audit_action="digital_coworker.logo_update",
    )
    replaced = bool(coworker.logo_svg)
    coworker.logo_svg = sanitized
    coworker.updated_at = datetime.now(timezone.utc)
    coworker.last_updated_by = principal.email
    try:
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        _audit_failure(
            "digital_coworker.logo_update",
            principal,
            coworker_id,
            reason="database_error",
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            result="error",
            error_type=type(exc).__name__,
        )
        raise
    _audit(
        "digital_coworker.logo_update",
        principal,
        coworker.category_id,
        replaced_existing_logo=replaced,
        byte_count=len(payload),
    )
    return DigitalCoworkerLogoResponse(
        id=str(coworker.category_id),
        has_logo=True,
        message="Logo updated successfully.",
    )


@router.get("/{coworker_id}/logo", response_class=Response)
async def get_digital_coworker_logo(
    coworker_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_authenticated_only),
):
    conditions = [
        SkillCategory.category_id == coworker_id,
        SkillCategory.deleted_at.is_(None),
    ]
    if not principal.is_super_admin:
        conditions.append(SkillCategory.status == "active")
    result = await db.execute(select(SkillCategory.logo_svg).where(*conditions))
    logo_svg = result.scalar_one_or_none()
    if logo_svg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DIGITAL_COWORKER_LOGO_NOT_FOUND", "message": "Logo not found."},
        )
    return Response(
        content=logo_svg,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "private, max-age=300",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )
