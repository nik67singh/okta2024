"""Skill CRUD, categories, tools-on-skill, prompt management, and the AI-assisted
generation/compare/extract endpoints (plain and SSE-streaming variants).

The one non-skill-scoped route here, ``convert_escalation_rules_from_description_stream``
(POST /api/expert-agents/convert-escalation-rules/stream, tagged "agents" per
openapi_docs.TAG_RULES), stays in this file rather than agents.py because it shares
_bedrock_thinking_stream/_parse_json_array/_SSE_HEADERS with its skill-scoped sibling —
moving it would make agents.py import from skills.helpers, backwards from the rest of the
split.
"""

import json
import os
import re
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, NamedTuple, Optional

from langsmith_utils import push_to_langsmith, slugify, _pull_langsmith_prompt
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import bindparam, delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import DBAPIError
from sqlalchemy.sql import func

from auth import extract_user_email_from_jwt
from config import BEDROCK_PROMPT_MODEL_ID, BEDROCK_SKILLS_MODEL_ID, get_bedrock_client
from database import (
    DocumentCollections,
    Skill,
    SkillAuditLog,
    SkillCategory,
    SkillToolConfig,
    SkillUtterance,
    Tool,
    get_db,
)
from enums import (
    SKILL_STATUS_DEACTIVATED,
    CollectionSource,
    StudioEntityType,
    StudioRbacAction,
    StudioRbacResource,
)
from middleware.rbac import (
    LastOwner,
    NoSuchUser,
    NotAnOwner,
    Principal,
    TargetDeactivated,
    active_owners_by_entity,
    get_policy,
    grant_entity_owner,
    grant_owner,
    is_reviewer_only,
    principal_is_owner,
    provision_user_by_email,
    qualifying_skill_ids,
    require_authenticated,
    require_policy,
    require_super_admin,
    revoke_entity_owner,
)
from observability import get_logger
from rbac_routes import _admin_only
from rag.bindings import sync_skill_binding
from util.audit import audit
from skills.audit_log import (
    PROMPT_CHANGED,
    UTTERANCES_CHANGED,
    created_fields,
    diff_from_old_new,
    owner_diff,
    record_skill_change,
)
from schemas import (
    AddSkillToolRequest,
    CheckCollisionsRequest,
    CheckCollisionsResponse,
    CloneSkillRequest,
    CollisionOwnerResponse,
    CompareSkillsRequest,
    ConvertEscalationRulesFromDescriptionRequest,
    ConvertEscalationRulesRequest,
    CreateCategoryRequest,
    AdminUpsertSkillRequest,
    CreateSkillRequest,
    DeleteUtteranceResponse,
    BulkDeleteUtterancesRequest,
    BulkDeleteUtterancesResponse,
    DescriptionCollisionMatch,
    EditUtteranceRequest,
    ExtractPdfRequest,
    GenerateSkillPromptRequest,
    GenerateSkillsRequest,
    GenerateUtterancesRequest,
    ParseDocumentRequest,
    SkillAuditLogEntry,
    SkillAuditLogPage,
    SkillCategoryResponse,
    SkillOwnerResponse,
    SkillResponse,
    UpdateSkillRequest,
    UtteranceCollisionMatch,
    UtteranceResponse,
)
from skills.status import SkillStatus, assert_transition_allowed, parse_skill_status
from skills.helpers import (
    SKILLS_SYSTEM_PROMPT,
    UTTERANCE_SYSTEM_PROMPT,
    _SSE_HEADERS,
    _bedrock_thinking_stream,
    _coerce_injected_params,
    _fetch_utterances,
    _generate_and_store_embedding,
    _generate_utterances_via_bedrock,
    _get_collection_name,
    _get_embedding_model,
    _get_primary_category,
    _locking_rows_for_utterance_mutations,
    _parse_json_array,
    _reply_text,
    _replace_topics,
    _save_utterances,
    _set_primary_category,
    UtteranceLimitExceeded,
)

logger = get_logger(__name__)

# One shared dependency object, used as the router-level floor AND as the parameter of the
# handlers that need the caller. FastAPI caches resolved dependencies by their `call`, so
# reusing this instance means identity and role resolution run once per request; two separate
# require_authenticated() calls would be two distinct functions and resolve twice.
_authenticated = require_authenticated()
_super_admin = require_super_admin()

router = APIRouter(
    # Default-deny floor (§5.3): a route added to this module is authenticated even if its
    # author forgets a guard — the stricter per-route guards below do the real gating.
    dependencies=[Depends(_authenticated)],
)

# Database policies are the complete role decision for these actions. Editing supplies the
# path skill_id; the policy's filter_by_owner flag decides whether the role must apply to
# that skill or may come from any skill assignment. Create has no target context.
_skill_create_policy = require_policy(StudioRbacResource.Skill, StudioRbacAction.Create)
_skill_edit_policy = require_policy(
    StudioRbacResource.Skill,
    StudioRbacAction.Edit,
    entity_type=StudioEntityType.Skill,
    path_param="skill_id",
)
# Two read dependencies, not one: the collection route (GET /api/skills) has no path skill_id
# to resolve a target against, so it uses the untargeted policy and filters the returned rows
# itself when filter_by_owner is enabled (see get_all_skills). The single-skill route DOES have
# a target, so it uses the targeted variant — same pattern as _skill_edit_policy — so a
# filter_by_owner policy actually denies a caller who doesn't qualify on THAT skill instead of
# silently no-op'ing the way a single untargeted dependency would for both routes.
_skill_read_policy = require_policy(StudioRbacResource.Skill, StudioRbacAction.Read)
_skill_read_policy_target = require_policy(
    StudioRbacResource.Skill,
    StudioRbacAction.Read,
    entity_type=StudioEntityType.Skill,
    path_param="skill_id",
)


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper (util.audit), tagged for skills.

    Mirrors rag.routes._audit's `rag_audit=True` convention with a
    `skills_audit=True` tag instead, so the two domains stay independently
    searchable in Splunk.
    """
    audit(action, actor, skills_audit=True, **fields)


def _owner_entries(rows) -> List[SkillOwnerResponse]:
    """Active owner rows for skill and collision read payloads."""
    return [
        SkillOwnerResponse(
            user_id=str(r.user_id),
            email=r.email,
            display_name=r.display_name,
            status=r.status,
        )
        for r in rows
    ]


async def _fetch_skill_owners(db: AsyncSession, skill_id) -> List[SkillOwnerResponse]:
    """The active owners of ONE skill, for the single-skill read paths.

    Routed through the same bulk helper as the catalog read rather than a second query of its
    own, so the two cannot drift on who counts as an owner.
    """
    grouped = await active_owners_by_entity(db, StudioEntityType.Skill, [str(skill_id)])
    return _owner_entries(grouped.get(str(skill_id), []))


# ── owner writes ─────────────────────────────────────────────────────────────
#
# The declarative half of co-ownership: create_skill and update_skill accept an `owners` list and
# reconcile the active owner set to match it. A second surface for what
# POST/DELETE /api/rbac/entities/skill/{id}/owners already does, so everything below routes
# through the SAME middleware.rbac helpers (provision_user_by_email, grant_entity_owner,
# revoke_entity_owner). The last-owner floor, the deactivated-target refusal and the provisioning
# rules therefore cannot drift between the two surfaces — they are only enforced in one place.


def _requested_owner_emails(owners: Optional[List[str]]) -> Optional[List[str]]:
    """Normalised, de-duped owner emails — or None when there is nothing to reconcile.

    Both an omitted field and an empty list yield None, i.e. "leave owners alone". Empty is
    deliberately NOT "revoke everyone": the only request that could empty the set is one the
    last-active-owner floor would refuse anyway, so reading a blank field that way would make an
    otherwise unrelated save destructive for no reachable benefit.
    """
    if not owners:
        return None
    seen, normalised = set(), []
    for raw in owners:
        email = (raw or "").strip().lower()
        if "@" not in email:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_EMAIL", "message": f"Not an email address: {raw!r}"},
            )
        # De-duped so a list naming someone twice does not depend on grant idempotency.
        if email not in seen:
            seen.add(email)
            normalised.append(email)
    return normalised


def _union_preserving_order(emails: List[str], always: List[str]) -> List[str]:
    """`emails` plus any of `always` it does not already contain, normalised the same way.

    Used to pin the creator into a create request's owner list. _reconcile_skill_owners revokes
    active owners the list omits, and the creator is granted before it runs, so without this an
    `owners` list that forgets its author would hand the skill away by omission.
    """
    merged = list(emails)
    seen = set(emails)
    for raw in always:
        email = (raw or "").strip().lower()
        if email and email not in seen:
            seen.add(email)
            merged.append(email)
    return merged


async def _authorize_owner_change(
    db: AsyncSession, principal: Optional[Principal], skill_id
) -> Principal:
    """Ownership check, for the privilege-handing half of a create/update request.

    Run ONLY when the request carries an `owners` list. `_skill_edit_policy` already gates
    the route according to the current database policy, so this re-checks target ownership
    for the distinct privilege-granting sub-action.
    """
    if principal is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHENTICATED",
                "message": "Changing owners requires an authenticated caller.",
            },
        )
    if principal.is_super_admin:
        return principal
    if not await principal_is_owner(db, principal, StudioEntityType.Skill, skill_id):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "NOT_AN_OWNER",
                "message": "Only an owner of this Coworker Skill may change its owners.",
            },
        )
    return principal


class OwnerChanges(NamedTuple):
    """Emails whose ownership _reconcile_skill_owners actually changed."""

    granted: List[str]
    revoked: List[str]


def _audit_owner_changes(actor: str, skill_id, changes: OwnerChanges) -> None:
    """One `entity_owner.*` audit event per owner added or removed.

    Same action names and `rbac_audit` tag as the rbac owners route, so a single search
    (SDM-13) covers ownership changes made either way. Call this only AFTER the transaction
    that applied them has committed: _reconcile_skill_owners does not commit, so auditing
    inside it could record a change that then rolls back.
    """
    for action, emails in (
        ("entity_owner.grant", changes.granted),
        ("entity_owner.revoke", changes.revoked),
    ):
        for email in emails:
            audit(
                action,
                actor,
                rbac_audit=True,
                target_type="skill",
                target_id=str(skill_id),
                grantee_email=email,
                role="owner",
            )


async def _reconcile_skill_owners(
    db: AsyncSession, skill_id, emails: List[str], *, granted_by: uuid.UUID
) -> OwnerChanges:
    """Make the ACTIVE owner set of one skill match `emails`. Does NOT commit.

    Returns the owners actually granted and revoked, for the caller to audit once it has
    committed.

    Diffed against active owners only, which is the same set the read payload reports. A
    deactivated holder is in neither the add nor the remove list and is left untouched — the UI
    never sees it, so a GET -> edit -> PUT round trip omits it, and diffing against every live
    grant would silently revoke it on an unrelated save. DELETE on the rbac owners route stays the
    way to remove one; it lists deactivated holders precisely so it can.

    **Grants run before revokes**, and the order is load-bearing. Replacing [alice, bob] with
    [carol] the other way round would revoke alice, then hit the last-active-owner floor on bob
    and refuse a request that ends with a perfectly good owner. Granting first means the floor
    only trips when the result genuinely leaves nobody.

    Rolls back before raising, like post_entity_owner: a rejected grant otherwise leaves behind
    the bare studio_user row provisioning just created.
    """
    requested = set(emails)
    current = (await active_owners_by_entity(db, StudioEntityType.Skill, [str(skill_id)])).get(
        str(skill_id), []
    )
    current_emails = {row.email for row in current}

    to_add = [email for email in emails if email not in current_emails]
    to_remove = [row for row in current if row.email not in requested]
    granted: List[str] = []
    revoked: List[str] = []

    for email in to_add:
        target_id, _status, _user_created = await provision_user_by_email(db, email)
        try:
            newly_granted = await grant_entity_owner(
                db, target_id, StudioEntityType.Skill, str(skill_id), granted_by
            )
        except TargetDeactivated as exc:
            await db.rollback()
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "TARGET_DEACTIVATED",
                    "message": f"Cannot make {email} an owner: {exc}.",
                },
            )
        except NoSuchUser:
            # provision_user_by_email just returned this id, so the row vanished between the two
            # statements. Not reachable in practice; mapped rather than left to surface as a 500.
            await db.rollback()
            raise HTTPException(
                status_code=404,
                detail={"code": "NO_SUCH_USER", "message": f"No such user: {email}"},
            )
        # False means a concurrent request granted them first, so this one changed nothing
        # and must not be audited as having done so.
        if newly_granted:
            granted.append(email)

    for row in to_remove:
        try:
            await revoke_entity_owner(
                db, row.user_id, StudioEntityType.Skill, str(skill_id), granted_by
            )
        except LastOwner:
            await db.rollback()
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "LAST_OWNER",
                    "message": (
                        f"{row.email} is the only active owner of this Coworker Skill. Removing "
                        "them would leave nobody able to edit it. Add another owner first."
                    ),
                },
            )
        except (NotAnOwner, NoSuchUser):
            # Revoked concurrently between the read above and this write — which is the outcome
            # this loop wanted. Nothing to undo and nothing to report.
            continue
        revoked.append(row.email)

    return OwnerChanges(granted=granted, revoked=revoked)


# ==============================================
# SKILLS — API Endpoints
# ==============================================


@router.get(
    "/api/skills",
    response_model=List[SkillResponse],
    tags=["skills"],
    dependencies=[Depends(_skill_read_policy)],
)
async def get_all_skills(
    search: Optional[str] = Query(None, min_length=1, max_length=100),
    status: Optional[SkillStatus] = Query(None),
    category_id: Optional[uuid.UUID] = Query(None),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_skill_read_policy),
):
    """Get all active skills with their connected tools.

    All filters are optional and additive (BTGAI-3314) — every existing caller (the
    Next.js proxy, use-skills.tsx, the generated Orval client) calls with no query params
    at all and expects the full unfiltered array back; that behavior is unchanged when
    search/status/category_id/limit are omitted. limit/offset only paginate when a caller
    actually passes limit — offset alone with no limit would silently paginate a caller
    that isn't expecting it, so pagination is opt-in on limit's presence, not offset's.

    This route has no path skill_id to resolve a policy target against, so when the
    current skill:read policy has filter_by_owner enabled, rows are restricted here to
    skills the caller qualifies for (mirrors GET /api/skills/{skill_id}'s target-scoped
    policy, and parse_feedback_query's collection-level filtering for feedback:read).
    """
    try:
        # Single query for skills with category via LEFT JOIN
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        query = (
            select(Skill, SkillCategory)
            .outerjoin(SkillCategory, Skill.category_id == SkillCategory.category_id)
            .where(Skill.deleted_at.is_(None))
        )
        if search:
            query = query.where(Skill.skill_name.ilike(f"%{search}%"))
        if status:
            query = query.where(Skill.status == status)
        if category_id:
            query = query.where(Skill.category_id == category_id)
        query = query.order_by(Skill.skill_name)
        if limit is not None:
            query = query.limit(limit).offset(offset)

        # False positive: limit/offset are query-validated Optional[int]s (Query(...,
        # ge=1, le=200) / Query(0, ge=0)) bound through SQLAlchemy's .limit()/.offset(),
        # which always parameter-binds — never string-interpolates — regardless of the
        # Python value. Not raw SQL construction. The rule's reported sink is THIS
        # execute() call, not the .limit()/.offset() call that built the query object a few
        # lines above — the nosemgrep marker has to sit on the exact line the tool reports,
        # confirmed by a live scan that still fired with the marker one statement earlier.
        skills_result = await db.execute(
            query
        )  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
        skills_rows = skills_result.fetchall()

        if not skills_rows:
            return []

        # No path skill_id here for require_policy to resolve a target against, so a
        # filter_by_owner policy is applied to the already-fetched rows instead — mirrors
        # GET /api/skills/{skill_id}'s target-scoped policy and parse_feedback_query's
        # collection-level filtering for feedback:read.
        read_policy = await get_policy(db, StudioRbacResource.Skill, StudioRbacAction.Read)
        reviewer_only = await is_reviewer_only(db, principal)
        if (
            read_policy is not None
            and read_policy.filter_by_owner
            and not principal.is_super_admin
            and not reviewer_only
        ):
            qualifying_ids = set(
                await qualifying_skill_ids(
                    db, principal.user_id, read_policy.min_role, assumed_role=principal.assumed_role
                )
            )
            skills_rows = [row for row in skills_rows if str(row[0].skill_id) in qualifying_ids]
            if not skills_rows:
                return []

        skill_ids = [row[0].skill_id for row in skills_rows]
        collection_ids = [row[0].collection_id for row in skills_rows if row[0].collection_id]

        # Batch fetch tools, utterances, and collection names in parallel
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tools_query = db.execute(
            select(
                SkillToolConfig.skill_id, SkillToolConfig.injected_params, Tool
            )  # nosemgrep: python.fastapi.db.generic-sql-fastapi
            .join(
                Tool, Tool.tool_id == SkillToolConfig.tool_id
            )  # nosemgrep: python.fastapi.db.generic-sql-fastapi
            .where(
                SkillToolConfig.skill_id.in_(skill_ids)
            )  # nosemgrep: python.fastapi.db.generic-sql-fastapi
            .where(SkillToolConfig.deleted_at.is_(None))
        )
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        utterances_query = db.execute(
            select(SkillUtterance)
            .where(SkillUtterance.skill_id.in_(skill_ids))
            .where(SkillUtterance.utterance_type == "utterance")
            .order_by(SkillUtterance.created_at)
        )
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        collections_query = (
            db.execute(
                select(
                    DocumentCollections.collection_id, DocumentCollections.collection_name
                ).where(DocumentCollections.collection_id.in_(collection_ids))
            )
            if collection_ids
            else None
        )

        import asyncio

        if collections_query:
            tools_result, utt_result, coll_result = await asyncio.gather(
                tools_query, utterances_query, collections_query
            )
        else:
            tools_result, utt_result = await asyncio.gather(tools_query, utterances_query)
            coll_result = None

        # Build lookup maps
        tools_by_skill: Dict[str, list] = {}
        for row in tools_result.fetchall():
            sid = str(row[0])  # skill_id
            tools_by_skill.setdefault(sid, []).append(
                {
                    "tool": row[2],  # Tool object
                    "injected_params": _coerce_injected_params(row[1]),
                }
            )

        utt_by_skill: Dict[str, list] = {}
        for u in utt_result.scalars().all():
            sid = str(u.skill_id)
            utt_by_skill.setdefault(sid, []).append(
                UtteranceResponse(
                    utterance_id=str(u.utterance_id),
                    utterance_text=u.utterance_text,
                    last_updated_by=u.last_updated_by,
                    created_by=u.created_by,
                    created_at=u.created_at,
                    updated_at=u.updated_at,
                )
            )

        coll_names: Dict[str, str] = {}
        if coll_result:
            for row in coll_result.fetchall():
                coll_names[str(row[0])] = row[1]

        # One query for the whole page, keyed by skill id. Awaited on its own rather than added
        # to the gather above: that gather already runs three statements concurrently on a single
        # AsyncSession, which is not safe for concurrent use, and this does not need to widen it.
        owners_by_skill = await active_owners_by_entity(
            db, StudioEntityType.Skill, [str(sid) for sid in skill_ids]
        )

        # Clone provenance (BTGAI-3472): the New experiment form needs each clone's parent to leave
        # the parent out of routing. Names come from the rows already loaded; a parent that is not
        # in this result (a filtered or paginated request) is fetched in one extra query.
        names_by_id = {str(skill.skill_id): skill.skill_name for skill, _ in skills_rows}
        missing_parent_ids = {
            skill.source_skill_id
            for skill, _ in skills_rows
            if skill.source_skill_id and str(skill.source_skill_id) not in names_by_id
        }
        if missing_parent_ids:
            parent_rows = await db.execute(
                select(Skill.skill_id, Skill.skill_name).where(
                    Skill.skill_id.in_(missing_parent_ids)
                )
            )
            names_by_id.update({str(row[0]): row[1] for row in parent_rows.fetchall()})

        # Assemble responses
        skill_responses = []
        for skill, cat in skills_rows:
            sid = str(skill.skill_id)
            skill_tools = tools_by_skill.get(sid, [])
            tools = [
                {
                    "tool_id": str(entry["tool"].tool_id),
                    "tool_name": entry["tool"].tool_server_name or str(entry["tool"].tool_id),
                    "injected_params": entry["injected_params"],
                }
                for entry in skill_tools
            ]
            skill_responses.append(
                SkillResponse(
                    skill_id=sid,
                    skill_name=skill.skill_name,
                    skill_description=skill.skill_description,
                    status=skill.status or "draft",
                    system_prompt_name=skill.system_prompt_name,
                    guardrail_config=skill.guardrail_config,
                    escalation_rule=skill.escalation_rule,
                    created_at=skill.created_at.isoformat(),
                    updated_at=skill.updated_at.isoformat(),
                    category_id=str(cat.category_id) if cat else None,
                    category_name=cat.category_name if cat else None,
                    category_display_name=cat.display_name if cat else None,
                    collection_id=str(skill.collection_id) if skill.collection_id else None,
                    collection_source=skill.collection_source,
                    collection_name=(
                        coll_names.get(str(skill.collection_id))
                        if skill.collection_id and skill.collection_source != CollectionSource.UDP
                        else None
                    ),
                    created_by=skill.created_by,
                    last_updated_by=skill.last_updated_by,
                    tools=tools,
                    utterances=utt_by_skill.get(sid, []),
                    owners=_owner_entries(owners_by_skill.get(sid, [])),
                    source_skill_id=str(skill.source_skill_id) if skill.source_skill_id else None,
                    source_skill_name=(
                        names_by_id.get(str(skill.source_skill_id))
                        if skill.source_skill_id
                        else None
                    ),
                )
            )
        return skill_responses
    except Exception as e:
        logger.error("skills_fetch_failed", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to fetch skills: {str(e)}")


# ==============================================
# SKILLS — Static routes (MUST be before /{skill_id})
# ==============================================


@router.get(
    "/api/skills/audit-log",
    response_model=SkillAuditLogPage,
    tags=["skills"],
    dependencies=[Depends(_super_admin)],
)
async def list_skill_audit_log(
    skill_id: Optional[uuid.UUID] = Query(None),
    changed_by: Optional[str] = Query(None, min_length=1, max_length=320),
    action: Optional[str] = Query(None, min_length=1, max_length=50),
    changed_from: Optional[datetime] = Query(None, alias="from"),
    changed_to: Optional[datetime] = Query(None, alias="to"),
    before: Optional[int] = Query(None, ge=1, description="next_cursor from the previous page"),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """Skill changes, newest first (BTGAI-3870). Super Admin only.

    Paged by ``audit_id`` rather than offset, so rows appended while paging do not shift pages.
    """
    query = (
        select(SkillAuditLog, Skill.skill_name)
        .outerjoin(Skill, Skill.skill_id == SkillAuditLog.skill_id)
        .order_by(SkillAuditLog.audit_id.desc())
        .limit(limit + 1)
    )
    if skill_id is not None:
        query = query.where(SkillAuditLog.skill_id == skill_id)
    if changed_by is not None:
        query = query.where(func.lower(SkillAuditLog.changed_by) == changed_by.strip().lower())
    if action is not None:
        query = query.where(SkillAuditLog.action == action)
    if changed_from is not None:
        query = query.where(SkillAuditLog.changed_at >= changed_from)
    if changed_to is not None:
        query = query.where(SkillAuditLog.changed_at < changed_to)
    if before is not None:
        query = query.where(SkillAuditLog.audit_id < before)

    rows = (await db.execute(query)).all()
    page = rows[:limit]
    return SkillAuditLogPage(
        items=[
            SkillAuditLogEntry(
                audit_id=entry.audit_id,
                skill_id=str(entry.skill_id),
                skill_name=skill_name,
                action=entry.action,
                changed_by=entry.changed_by,
                changed_at=entry.changed_at,
                changes=entry.changes or {},
                request_id=entry.request_id,
            )
            for entry, skill_name in page
        ],
        next_cursor=page[-1][0].audit_id if len(rows) > limit else None,
    )


@router.get("/api/skills/categories", response_model=List[SkillCategoryResponse], tags=["skills"])
async def get_skill_categories(db: AsyncSession = Depends(get_db)):
    """Return all active skill categories for dropdown selection."""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(SkillCategory)
            .where(SkillCategory.deleted_at.is_(None))
            .order_by(SkillCategory.display_name)
        )
        cats = result.scalars().all()
        return [
            SkillCategoryResponse(
                category_id=str(c.category_id),
                category_name=c.category_name,
                display_name=c.display_name,
                category_description=c.category_description,
            )
            for c in cats
        ]
    except Exception as e:
        logger.error("skill_categories_fetch_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to fetch categories: {str(e)}")


@router.post(
    "/api/skills/categories", response_model=SkillCategoryResponse, status_code=201, tags=["skills"]
)
async def create_skill_category(
    request: CreateCategoryRequest,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin),
):
    """Create a new skill category."""
    try:
        current_user = principal.email
        category_slug = re.sub(r"[^a-z0-9]+", "-", request.category_name.strip().lower()).strip("-")
        if not category_slug:
            raise HTTPException(
                status_code=422, detail="Category name cannot be converted to a slug"
            )
        # Duplicate check
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        existing = await db.execute(
            select(SkillCategory).where(
                (SkillCategory.category_name == request.category_name)
                | (SkillCategory.slug == category_slug)
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=400, detail=f"Category '{request.category_name}' already exists"
            )

        new_cat = SkillCategory(
            category_name=request.category_name,
            category_description=request.category_description,
            display_name=request.category_name,
            slug=category_slug,
            subtitle=request.category_description,
            capabilities=[],
            status="active",
            deleted_at=None,
            created_by=current_user,
            last_updated_by=current_user,
        )
        db.add(new_cat)
        await db.commit()
        await db.refresh(new_cat)
        _audit(
            "skill_category.create",
            actor=current_user,
            target_type="skill_category",
            target_id=str(new_cat.category_id),
            after={
                "category_name": new_cat.category_name,
                "category_description": new_cat.category_description,
            },
        )
        return SkillCategoryResponse(
            category_id=str(new_cat.category_id),
            category_name=new_cat.category_name,
            display_name=new_cat.display_name,
            category_description=new_cat.category_description,
        )
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(
            "skill_category_create_failed",
            category_name=_safe_log(request.category_name),
            error=_safe_log(e),
            actor=current_user,
        )
        raise HTTPException(status_code=500, detail=f"Failed to create category: {str(e)}")


# ---- Semantic skill comparison ----
@router.post("/api/skills/compare", tags=["skills"])
async def compare_skills(request: CompareSkillsRequest):
    """Use LLM to semantically compare generated skills against existing ones."""
    if not request.generated_skills or not request.existing_skills:
        # Nothing to compare — all are new
        return {
            "results": [
                {
                    "skill_name": s.get("skill_name", ""),
                    "status": "new",
                    "overlap_with": None,
                    "reason": None,
                }
                for s in request.generated_skills
            ]
        }

    try:
        existing_list = "\n".join(
            f'- "{s.get("skill_name", "")}" — {s.get("skill_description", "")}'
            for s in request.existing_skills
        )
        generated_list = "\n".join(
            f'- "{s.get("skill_name", "")}" — {s.get("skill_description", "")}'
            for s in request.generated_skills
        )

        prompt = f"""Compare these GENERATED skills against EXISTING skills and determine semantic overlap.
Two skills overlap if they serve the same user intent or cover the same domain, even if named differently.
Look at descriptions, not just names.

EXISTING SKILLS:
{existing_list}

GENERATED SKILLS:
{generated_list}

For EACH generated skill, output a JSON array with one object per skill:
[
  {{
    "skill_name": "the generated skill name",
    "status": "new" or "exists",
    "overlap_with": "name of the existing skill it overlaps with, or null",
    "reason": "brief explanation of why they overlap, or null"
  }}
]

- "exists" means the generated skill meaningfully overlaps with an existing one (same domain + intent).
- "new" means no significant overlap — it covers a genuinely different capability.
- Be strict: partial keyword overlap is NOT enough. The skills must serve the same user need.

Output ONLY the JSON array — no markdown, no explanation."""

        bedrock = get_bedrock_client()
        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 4096,
                "messages": [{"role": "user", "content": prompt}],
            }
        )

        import asyncio

        response = await asyncio.to_thread(
            bedrock.invoke_model,
            modelId=BEDROCK_PROMPT_MODEL_ID,
            body=body,
        )
        result = json.loads(response["body"].read())
        raw_text = _reply_text(result).strip()

        # Strip markdown code fences if present
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed = json.loads(raw_text)
        logger.info(
            "skills_compared",
            generated_count=len(request.generated_skills),
            existing_count=len(request.existing_skills),
        )
        return {"results": parsed}
    except json.JSONDecodeError as e:
        logger.error("skill_comparison_invalid_json", error=_safe_log(e))
        # Fall back to name-based comparison so the UI isn't blocked
        existing_names = {s.get("skill_name", "").lower() for s in request.existing_skills}
        return {
            "results": [
                {
                    "skill_name": s.get("skill_name", ""),
                    "status": "exists"
                    if s.get("skill_name", "").lower() in existing_names
                    else "new",
                    "overlap_with": None,
                    "reason": "Fallback: name match only (LLM comparison failed)",
                }
                for s in request.generated_skills
            ]
        }
    except Exception as e:
        logger.error("skill_comparison_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to compare skills: {str(e)}")


# ---- Cross-skill collision check (design-time) ----
# These thresholds are separate from the router's routing floors
# (ROUTER_UTTERANCE_MIN_SIMILARITY / ROUTER_TOPIC_MIN_SIMILARITY in the agent
# deploy config). The router floors decide if a skill is a routing candidate.
# These values decide when to warn an author about overlap. Tune them
# independently.
UTTERANCE_COLLISION_THRESHOLD = float(os.getenv("UTTERANCE_COLLISION_THRESHOLD", "0.40"))
DESCRIPTION_COLLISION_THRESHOLD = float(os.getenv("DESCRIPTION_COLLISION_THRESHOLD", "0.0"))
COLLISION_MATCHES_PER_ITEM = 3

# Stands in for "exclude nothing" in the NOT IN (...) below. An empty IN list is a
# syntax error in Postgres, and SQLAlchemy's expanding bindparam renders one as a
# NULL-comparison that makes NOT IN drop every row — the opposite of intended. A
# UUID that no skill_id can equal keeps the predicate true for all rows instead.
_NO_EXCLUSIONS = [uuid.UUID(int=0)]


async def _get_source_skill_name(db: AsyncSession, source_skill_id) -> Optional[str]:
    """Display name of the skill a clone came from, or None when not a clone.

    Denormalized into SkillResponse so "Cloned from X" and the inherited-binding
    notice don't cost the UI one extra request per row it renders. Deliberately not
    filtered on deleted_at: if the source has since been deleted, the clone's
    provenance is still true and still worth showing.
    """
    if source_skill_id is None:
        return None
    return (
        await db.execute(select(Skill.skill_name).where(Skill.skill_id == source_skill_id))
    ).scalar_one_or_none()


async def _resolve_collision_exclusion_set(
    db: AsyncSession, sid: Optional[uuid.UUID]
) -> List[uuid.UUID]:
    """The skill ids a collision check for `sid` must ignore: its WHOLE clone family.

    A clone starts as a byte-for-byte copy of its source's utterances and description
    (POST /api/skills/{id}/clone copies the embeddings verbatim). Comparing either
    against the other therefore always scores ~1.0, so without this the first save on
    either side would hit a save-blocking self-collision against its own twin.

    "Family" is not just `sid`'s direct source and direct clones: two clones of the
    SAME source (siblings) are just as byte-identical to each other as either is to
    the source, and a clone-of-a-clone chain needs every ancestor and descendant, not
    only one hop. So this walks up to the root ancestor first, then pulls every skill
    reachable from that root — one recursive query, not a fixed-depth guess.

    Resolved server-side rather than passed in by the caller because the relationship
    already lives in the DB, and because it has to work in BOTH directions: the form
    editing a source skill has no reason to have loaded the clones pointing at it, let
    alone its siblings.
    """
    if sid is None:
        return []

    # Walk up to the root: repeatedly follow source_skill_id until it's NULL. Bounded
    # by _MAX_CLONE_NAME_ATTEMPTS-scale depth is unnecessary here — a cycle is
    # impossible (clone_skill only ever sets source_skill_id to an id that already
    # existed before the new row was created), so this terminates in at most as many
    # hops as the chain is deep.
    root_id = sid
    while True:
        parent_id = (
            await db.execute(select(Skill.source_skill_id).where(Skill.skill_id == root_id))
        ).scalar_one_or_none()
        if parent_id is None:
            break
        root_id = parent_id

    # Down from the root: every descendant at any depth, via a recursive CTE — a
    # clone-of-a-clone's siblings are two hops from the root, not one.
    family_cte = (
        select(Skill.skill_id).where(Skill.skill_id == root_id).cte("clone_family", recursive=True)
    )
    family_cte = family_cte.union_all(
        select(Skill.skill_id).join(family_cte, Skill.source_skill_id == family_cte.c.skill_id)
    )
    family_ids = (await db.execute(select(family_cte.c.skill_id))).scalars().all()

    excluded = {sid, root_id}
    excluded.update(family_ids)
    return list(excluded)


@router.post(
    "/api/skills/check-collisions",
    response_model=CheckCollisionsResponse,
    tags=["skills"],
)
async def check_skill_collisions(
    request: CheckCollisionsRequest,
    db: AsyncSession = Depends(get_db),
):
    """Check a skill's in-progress utterances/description against every OTHER
    skill's stored embeddings, at save time (not on every keystroke).

    A static route (not /{skill_id}/...) because the create flow calls this
    before the skill exists — skill_id is an optional body field used only to
    exclude a skill's own rows on the edit flow.

    Reuses the same fastembed model Studio already uses to populate
    skill_utterance.embedding / skill.embedding on save (see _save_utterances /
    _generate_and_store_embedding in skills/helpers.py) — vectors are
    byte-identical to what the agent's router compares against, so a match
    here is a real routing collision, not an approximation.
    """
    sid: Optional[uuid.UUID] = None
    if request.skill_id:
        try:
            sid = uuid.UUID(request.skill_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid skill_id")

    utterance_texts = [t.strip() for t in request.utterances if t and t.strip()]
    description_text = (request.skill_description or "").strip()

    utterance_collisions: List[UtteranceCollisionMatch] = []
    description_collisions: List[DescriptionCollisionMatch] = []

    if not utterance_texts and not description_text:
        return CheckCollisionsResponse(
            utterance_collisions=[],
            description_collisions=[],
            description_checked=False,
            utterances_checked=False,
        )

    model = _get_embedding_model()

    # Itself plus its clone family (see _resolve_collision_exclusion_set). Falls back to
    # the never-matching sentinel so NOT IN stays a no-op on the create flow, where there
    # is no skill_id yet and nothing should be excluded.
    excluded_ids = await _resolve_collision_exclusion_set(db, sid) or _NO_EXCLUSIONS

    # Optional status scope. The values are still bound parameters; only the fixed
    # predicate text is added to the SQL.
    binds = [bindparam("excluded", expanding=True)]
    status_params: Dict[str, Any] = {}
    if request.statuses:
        binds.append(bindparam("statuses", expanding=True))
        status_params["statuses"] = sorted({status.value for status in request.statuses})

    if utterance_texts:
        source_ids: Dict[str, Optional[str]] = {}
        if sid:
            # Resolve identity only within the source skill, never from a similarity match.
            # nosemgrep: python.fastapi.db.generic-sql-fastapi
            source_result = await db.execute(
                select(SkillUtterance.utterance_id, SkillUtterance.utterance_text)
                .join(Skill, Skill.skill_id == SkillUtterance.skill_id)
                .where(SkillUtterance.skill_id == sid)
                .where(SkillUtterance.utterance_type == "utterance")
                .where(Skill.deleted_at.is_(None))
            )
            for source in source_result:
                source_text = source.utterance_text.strip()
                source_ids[source_text] = (
                    None if source_text in source_ids else str(source.utterance_id)
                )
        # One round trip for every utterance instead of one-per-utterance: each input
        # vector becomes a row via unnest(), and the LATERAL subquery runs its own
        # HNSW probe per row (confirmed via EXPLAIN — Postgres pushes the index scan
        # inside the lateral, it does not degrade into a per-row seq scan). At
        # MAX_UTTERANCES_PER_SKILL-scale N, avoiding N sequential network round trips
        # is the whole win; server-side query cost is ~the same either way.
        vectors = list(model.embed(utterance_texts))
        vector_strs = ["[" + ",".join(str(v) for v in vec.tolist()) + "]" for vec in vectors]
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            text(
                "SELECT input.ordinal, input.utterance_text, m.utterance_id, "
                "m.utterance_text AS matched_utterance_text, m.skill_id, "
                "m.skill_name, m.similarity "
                "FROM unnest(CAST(:texts AS text[]), CAST(:vecs AS vector[])) "
                "    WITH ORDINALITY AS input(utterance_text, vec, ordinal) "
                "CROSS JOIN LATERAL ("
                "    SELECT su.utterance_id, su.utterance_text, su.skill_id, "
                "        s.skill_name, 1 - (su.embedding <=> input.vec) AS similarity "
                "    FROM skill_utterance su "
                "    JOIN skill s ON s.skill_id = su.skill_id "
                "    WHERE su.skill_id NOT IN :excluded "
                "        AND su.utterance_type = 'utterance' "
                "        AND su.embedding IS NOT NULL "
                "        AND s.deleted_at IS NULL "
                "        AND s.status <> :deactivated "
                f"{'        AND s.status IN :statuses ' if request.statuses else ''}"
                "    ORDER BY su.embedding <=> input.vec "
                "    LIMIT :limit"
                ") m "
                "WHERE m.similarity >= :threshold"
            ).bindparams(*binds),
            {
                "texts": utterance_texts,
                "vecs": vector_strs,
                "excluded": excluded_ids,
                "deactivated": SKILL_STATUS_DEACTIVATED.value,
                "threshold": UTTERANCE_COLLISION_THRESHOLD,
                "limit": COLLISION_MATCHES_PER_ITEM,
                **status_params,
            },
        )
        for row in result:
            utterance_collisions.append(
                UtteranceCollisionMatch(
                    utterance_text=row.utterance_text,
                    utterance_id=source_ids.get(row.utterance_text),
                    matched_skill_id=str(row.skill_id),
                    matched_skill_name=row.skill_name,
                    matched_utterance_text=row.matched_utterance_text,
                    matched_utterance_id=str(row.utterance_id),
                    similarity=round(float(row.similarity), 4),
                )
            )

    if description_text:
        # Mirror _generate_and_store_embedding's combined text exactly (name +
        # description + utterances) so this vector is comparable to what's
        # actually stored in skill.embedding — a bare description-only
        # embedding would never match, since nothing stored is description-only.
        combined_parts = [f"{request.skill_name or ''}: {description_text}"]
        if utterance_texts:
            combined_parts.append(" | ".join(utterance_texts))
        combined_text = " ".join(combined_parts)
        vec = next(model.embed([combined_text]))
        vector_str = "[" + ",".join(str(v) for v in vec.tolist()) + "]"
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            text(
                "SELECT skill_id, skill_name, "
                "1 - (embedding <=> CAST(:emb AS vector)) AS similarity "
                "FROM skill "
                "WHERE skill_id NOT IN :excluded "
                "AND embedding IS NOT NULL "
                "AND deleted_at IS NULL "
                "AND status <> :deactivated "
                f"{'AND status IN :statuses ' if request.statuses else ''}"
                "AND 1 - (embedding <=> CAST(:emb AS vector)) >= :threshold "
                "ORDER BY embedding <=> CAST(:emb AS vector) "
                "LIMIT :limit"
            ).bindparams(*binds),
            {
                "emb": vector_str,
                "excluded": excluded_ids,
                "deactivated": SKILL_STATUS_DEACTIVATED.value,
                "threshold": DESCRIPTION_COLLISION_THRESHOLD,
                "limit": COLLISION_MATCHES_PER_ITEM,
                **status_params,
            },
        )
        for row in result:
            description_collisions.append(
                DescriptionCollisionMatch(
                    matched_skill_id=str(row.skill_id),
                    matched_skill_name=row.skill_name,
                    similarity=round(float(row.similarity), 4),
                )
            )

    matches = [*utterance_collisions, *description_collisions]
    if matches:
        matched_skill_ids = sorted({match.matched_skill_id for match in matches})
        owners_by_skill = await active_owners_by_entity(
            db,
            StudioEntityType.Skill,
            matched_skill_ids,
        )
        owner_entries = {
            skill_id: [
                CollisionOwnerResponse(name=row.display_name, email=row.email) for row in rows
            ]
            for skill_id, rows in owners_by_skill.items()
        }
        for match in matches:
            match.owners = owner_entries.get(match.matched_skill_id, [])

        logger.info(
            "skill_collisions_found",
            skill_id=str(sid) if sid else None,
            utterance_collisions=len(utterance_collisions),
            description_collisions=len(description_collisions),
        )

    return CheckCollisionsResponse(
        utterance_collisions=utterance_collisions,
        description_collisions=description_collisions,
        description_checked=bool(description_text),
        utterances_checked=bool(utterance_texts),
    )


# ---- Prompt helpers ----
@router.post("/api/skills/generate-prompt", tags=["skills"])
async def generate_skill_prompt(request: GenerateSkillPromptRequest):
    """Generate a system prompt for a skill using Bedrock."""
    try:
        bedrock = get_bedrock_client()
        user_message = (
            f"You are an AI assistant helping design enterprise AI skills for a conversational AI platform.\n"
            f"Generate a professional, concise system prompt for a skill with the following details:\n\n"
            f"Skill Name: {request.skill_name}\n"
            f"Description: {request.skill_description}\n\n"
            f"The system prompt should:\n"
            f"- Define the skill's purpose and scope clearly\n"
            f"- Set the appropriate tone (professional, helpful)\n"
            f"- Specify what the skill should and should not do\n"
            f"- Include any relevant guardrails or escalation rules\n"
            f"- Be concise and actionable (100-200 words)\n\n"
            f"Output only the system prompt text, no preamble or explanation."
        )
        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": user_message}],
            }
        )
        response = bedrock.invoke_model(modelId=BEDROCK_PROMPT_MODEL_ID, body=body)
        result = json.loads(response["body"].read())
        logger.info("skill_prompt_generated", skill_name=_safe_log(request.skill_name))
        return {"prompt": _reply_text(result)}
    except Exception as e:
        logger.error(
            "skill_prompt_generate_failed",
            skill_name=_safe_log(request.skill_name),
            error=_safe_log(e),
        )
        raise HTTPException(status_code=500, detail=f"Failed to generate skill prompt: {str(e)}")


@router.get("/api/skills/generate-utterances", tags=["skills"])
async def generate_utterances_get():
    raise HTTPException(status_code=405, detail="Use POST")


@router.post("/api/skills/generate-utterances", tags=["skills"])
async def generate_utterances(request: GenerateUtterancesRequest):
    """Generate utterances for a skill using Bedrock. Does NOT save to DB."""
    try:
        utterances = await _generate_utterances_via_bedrock(
            skill_name=request.skill_name,
            skill_description=request.skill_description,
            existing_utterances=request.existing_utterances or [],
            count=10,
            document_context=request.document_context,
        )
        logger.info(
            "skill_utterances_generated",
            skill_name=_safe_log(request.skill_name),
            count=len(utterances),
        )
        return {"utterances": utterances}
    except Exception as e:
        logger.error(
            "skill_utterances_generate_failed",
            skill_name=_safe_log(request.skill_name),
            error=_safe_log(e),
        )
        raise HTTPException(status_code=500, detail=f"Failed to generate utterances: {str(e)}")


@router.post("/api/skills/generate", tags=["skills"])
async def generate_skills(request: GenerateSkillsRequest, db: AsyncSession = Depends(get_db)):
    """Analyze requirements text via Bedrock and return structured skill/tool suggestions."""
    try:
        # Fetch existing tools from DB to give context to the LLM
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tools_result = await db.execute(select(Tool))
        db_tools = tools_result.scalars().all()
        existing_tools_context = ""
        if db_tools:
            tool_lines = []
            for t in db_tools:
                name = t.tool_server_name or str(t.tool_id)[:8]
                line = f"- **{name}**"
                if t.tool_name:
                    line += f" (tool: {t.tool_name})"
                tool_lines.append(line)
            existing_tools_context = (
                "\n\n## Existing Tools Already Registered in the Platform\n"
                "These tools are already available. Reference them by name in tools_needed when applicable:\n\n"
                + "\n".join(tool_lines)
            )

        # Fetch existing skills from DB for dedup context
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        skills_result = await db.execute(select(Skill).where(Skill.deleted_at.is_(None)))
        db_skills = skills_result.scalars().all()
        existing_skills_context = ""
        if db_skills:
            skill_lines = [f"- **{s.skill_name}**: {s.skill_description}" for s in db_skills]
            existing_skills_context = (
                "\n\n## Existing Skills Already in the Platform\n"
                "These skills already exist. Do NOT recreate them. If a generated skill "
                "overlaps significantly with an existing one, note it in implementation_notes.\n\n"
                + "\n".join(skill_lines)
            )

        full_system = SKILLS_SYSTEM_PROMPT + existing_tools_context + existing_skills_context

        bedrock = get_bedrock_client()
        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 16384,
                "system": full_system,
                "messages": [
                    {
                        "role": "user",
                        "content": f"Analyze these requirements and return the JSON:\n\n{request.requirements_text}",
                    }
                ],
            }
        )

        import asyncio

        response = await asyncio.to_thread(
            bedrock.invoke_model,
            modelId=BEDROCK_SKILLS_MODEL_ID,
            body=body,
        )
        result = json.loads(response["body"].read())
        raw_text = _reply_text(result).strip()

        # Strip markdown code fences if the model wraps JSON in them
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed = json.loads(raw_text)

        # Normalize to expected schema with safe defaults
        logger.info(
            "skills_generated",
            skill_count=len(parsed.get("skills", [])),
            tool_count=len(parsed.get("tools", [])),
        )
        return {
            "skills": parsed.get("skills", []),
            "tools": parsed.get("tools", []),
            "cross_cutting_concerns": parsed.get("cross_cutting_concerns", []),
            "implementation_notes": parsed.get("implementation_notes", []),
        }
    except json.JSONDecodeError as e:
        logger.error("skills_generation_invalid_json", error=_safe_log(e))
        raise HTTPException(status_code=502, detail="AI returned invalid JSON. Please try again.")
    except Exception as e:
        logger.error("skills_generation_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to generate skills: {str(e)}")


@router.post("/api/skills/extract-pdf", tags=["skills"])
async def extract_pdf(request: ExtractPdfRequest):
    """Decode a base64 PDF and extract all text from it."""
    try:
        import base64
        import pdfplumber
        import io

        pdf_bytes = base64.b64decode(request.pdf_base64)
        pdf_file = io.BytesIO(pdf_bytes)

        text_parts = []
        with pdfplumber.open(pdf_file) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

        logger.info("pdf_text_extracted", page_count=len(text_parts))
        return {"text": "\n\n".join(text_parts)}
    except Exception as e:
        logger.error("pdf_extract_failed", error=_safe_log(e))
        raise HTTPException(status_code=400, detail=f"Failed to extract PDF: {str(e)}")


@router.post("/api/skills/parse-document", tags=["skills"])
async def parse_document(request: ParseDocumentRequest):
    """Extract text from a PDF/DOCX file and use Haiku to parse it into skill form fields."""
    import asyncio

    try:
        import base64
        import io

        file_bytes = base64.b64decode(request.file_base64)
        file_buf = io.BytesIO(file_bytes)
        file_type = request.file_type.lower()

        # --- Extract text ---
        if file_type == "pdf":
            import pdfplumber

            text_parts = []
            with pdfplumber.open(file_buf) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            extracted_text = "\n\n".join(text_parts)
        elif file_type in ("docx", "doc"):
            import docx

            doc = docx.Document(file_buf)
            extracted_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {file_type}")

        if not extracted_text.strip():
            raise HTTPException(status_code=400, detail="No text could be extracted from the file")

        # --- Call Haiku to parse into skill fields ---
        bedrock = get_bedrock_client()
        user_message = (
            "You are an AI assistant that parses documents into structured skill definitions "
            "for an enterprise AI agent platform.\n\n"
            "Given the following document text, extract as much information as possible and "
            "return a JSON object with these fields. If a field cannot be determined from the "
            "document, set it to an empty string. Do NOT invent information.\n\n"
            "Fields:\n"
            '- "skillName": short name for the skill\n'
            '- "description": concise description of what this skill does\n'
            '- "skillType": one of "rag", "action", or "hybrid"\n'
            '- "categoryName": the business category (e.g., Sales Development, HR, IT)\n'
            '- "categoryTags": comma-separated tags\n'
            '- "systemPromptName": a kebab-case identifier for the system prompt (e.g., "xdr-research-system-prompt")\n'
            '- "systemPrompt": the full system instruction text for the AI agent, written in second-person ("You are...") based on the document content\n'
            '- "personaVoice": the tone/voice description for the AI persona\n'
            '- "blockedTopics": comma-separated list of topics the skill should avoid\n'
            '- "escalationRule": when to escalate to a human\n\n'
            "Return ONLY valid JSON, no markdown fences, no explanation.\n\n"
            f"--- DOCUMENT TEXT ---\n{extracted_text[:12000]}\n--- END ---"
        )

        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 2048,
                "messages": [{"role": "user", "content": user_message}],
            }
        )
        response = await asyncio.to_thread(
            bedrock.invoke_model,
            modelId=BEDROCK_PROMPT_MODEL_ID,
            body=body,
        )
        result = json.loads(response["body"].read())
        raw_text = _reply_text(result).strip()

        # Strip markdown code fences if present
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed = json.loads(raw_text)
        logger.info("document_parsed", file_type=file_type, text_length=len(extracted_text))
        return {"fields": parsed, "extracted_text": extracted_text[:2000]}

    except json.JSONDecodeError:
        logger.error("parse_document_invalid_json")
        raise HTTPException(status_code=502, detail="AI returned invalid JSON. Please try again.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("parse_document_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to parse document: {str(e)}")


async def _skill_name_exists(
    db: AsyncSession, name: str, exclude_skill_id: Optional[uuid.UUID] = None
) -> bool:
    statement = select(Skill.skill_id).where(
        func.lower(func.trim(Skill.skill_name)) == name.strip().lower(),
    )
    if exclude_skill_id is not None:
        statement = statement.where(Skill.skill_id != exclude_skill_id)
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    result = await db.execute(statement.limit(1))
    return result.scalar_one_or_none() is not None


async def _lock_skill_name(db: AsyncSession, name: str) -> None:
    """Hold the case-insensitive advisory lock for `name` until the transaction ends.

    The one lock every flow that claims a skill name takes (create, rename, retire), keyed on the
    normalised destination name, so they serialize on the name they are about to write.
    """
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(name.strip().lower(), 0)))
    )


async def _reserve_skill_name(
    db: AsyncSession, name: str, exclude_skill_id: Optional[uuid.UUID] = None
) -> None:
    # Serialize this flow's case-insensitive create/rename checks until commit.
    # Deleted names remain reserved because the DB unique constraint includes them.
    await _lock_skill_name(db, name)
    if await _skill_name_exists(db, name, exclude_skill_id):
        await db.rollback()
        raise HTTPException(status_code=400, detail=f"Skill '{name}' already exists")


@router.head(
    "/api/skills/name-exists",
    response_class=Response,
    responses={
        200: {"description": "An agent with this name exists"},
        404: {"description": "Name is available"},
    },
    tags=["skills"],
)
async def check_skill_name_exists(
    skill_name: str = Query(..., min_length=1, max_length=100),
    exclude_skill_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Check a trimmed, case-insensitive agent name without returning agent data."""
    if not skill_name.strip():
        raise HTTPException(status_code=422, detail="Skill name cannot be blank")
    exists = await _skill_name_exists(db, skill_name, exclude_skill_id)
    return Response(
        status_code=200 if exists else 404,
        headers={"Cache-Control": "no-store"},
    )


# ==============================================
# SKILLS — Dynamic routes (/{skill_id} and below)
# ==============================================


@router.get(
    "/api/skills/{skill_id}",
    response_model=SkillResponse,
    tags=["skills"],
    dependencies=[Depends(_skill_read_policy_target)],
)
async def get_skill_by_id(skill_id: str, db: AsyncSession = Depends(get_db)):
    """Get a single skill by ID."""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Skill)
            .where(Skill.skill_id == uuid.UUID(skill_id))
            .where(Skill.deleted_at.is_(None))
        )
        skill = result.scalar_one_or_none()
        if not skill:
            logger.info("skill_fetch_failed", skill_id=skill_id, reason="not_found")
            raise HTTPException(status_code=404, detail="Skill not found")

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tools_result = await db.execute(
            select(Tool, SkillToolConfig)
            .join(SkillToolConfig, Tool.tool_id == SkillToolConfig.tool_id)
            .where(SkillToolConfig.skill_id == skill.skill_id)
            .where(SkillToolConfig.deleted_at.is_(None))
        )
        tools = [
            {
                "tool_id": str(t[0].tool_id),
                "tool_name": t[0].tool_server_name or str(t[0].tool_id),
                "injected_params": _coerce_injected_params(t[1].injected_params),
            }
            for t in tools_result.fetchall()
        ]
        utterances = await _fetch_utterances(db, skill.skill_id)
        owners = await _fetch_skill_owners(db, skill.skill_id)
        cat = await _get_primary_category(db, skill.skill_id)
        coll_name = (
            await _get_collection_name(db, skill.collection_id)
            if skill.collection_source != CollectionSource.UDP
            else None
        )
        src_name = await _get_source_skill_name(db, skill.source_skill_id)
        return SkillResponse(
            skill_id=str(skill.skill_id),
            skill_name=skill.skill_name,
            skill_description=skill.skill_description,
            status=skill.status or "draft",
            system_prompt_name=skill.system_prompt_name,
            guardrail_config=skill.guardrail_config,
            escalation_rule=skill.escalation_rule,
            created_at=skill.created_at.isoformat(),
            updated_at=skill.updated_at.isoformat(),
            category_id=cat["category_id"] if cat else None,
            category_name=cat["category_name"] if cat else None,
            category_display_name=cat["category_display_name"] if cat else None,
            collection_id=str(skill.collection_id) if skill.collection_id else None,
            collection_source=skill.collection_source,
            collection_name=coll_name,
            created_by=skill.created_by,
            last_updated_by=skill.last_updated_by,
            tools=tools,
            utterances=utterances,
            owners=owners,
            source_skill_id=str(skill.source_skill_id) if skill.source_skill_id else None,
            source_skill_name=src_name,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("skill_fetch_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to fetch skill: {str(e)}")


@router.post(
    "/api/skills",
    response_model=SkillResponse,
    status_code=201,
    tags=["skills"],
)
async def create_skill(
    request: CreateSkillRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_create_policy),
):
    """Create a new skill."""
    try:
        current_user = extract_user_email_from_jwt(authorization) or "system"
        if request.status is not None and parse_skill_status(request.status) != SkillStatus.Draft:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "SKILL_STATUS_TRANSITION_FORBIDDEN",
                    "message": "A new agent always starts in draft.",
                },
            )
        await _reserve_skill_name(db, request.skill_name)

        # Use user-provided prompt name or auto-build: skill-{slug}-{yyyymmdd}
        prompt_name = (
            slugify(request.system_prompt_name.strip())
            if request.system_prompt_name
            else f"skill-{slugify(request.skill_name)}-{date.today().strftime('%Y%m%d')}"
        )

        # Push to LangSmith if prompt content was provided
        if request.system_prompt_content:
            await push_to_langsmith(prompt_name, request.system_prompt_content)

        new_skill = Skill(
            skill_name=request.skill_name,
            skill_description=request.skill_description,
            status=SkillStatus.Draft.value,
            system_prompt_name=prompt_name,
            collection_id=uuid.UUID(request.collection_id) if request.collection_id else None,
            collection_source=request.collection_source,
            guardrail_config=request.guardrail_config,
            escalation_rule=request.escalation_rule,
            deleted_at=None,
            created_by=current_user,
            last_updated_by=current_user,
            # Set on the insert itself, not via a follow-up UPDATE: category_id is NOT NULL,
            # so the row would never make it past flush() without it.
            category_id=uuid.UUID(request.category_id),
        )
        db.add(new_skill)
        await db.flush()

        # Record the creator as owner in the SAME transaction as the insert (design §5.3
        # step 3). After the flush so skill_id exists, and before the tool-linking branch
        # because this handler has two commit paths further down — both must carry the grant.
        # If the create later fails, the rollback takes the grant with it; the alternative is
        # an Expert Agent nobody owns, which only a Super Admin could then edit.
        creator_granted = False
        if principal is not None:
            creator_granted = await grant_owner(db, principal.user_id, "skill", new_skill.skill_id)

        # Co-owners named in the request, granted ON TOP of the creator rather than instead of
        # them — the creator grant above is what guarantees the skill is never ownerless, so a
        # request that omits (or misspells) its author must not be able to drop it.
        #
        # `principal is not None` guards the same NOT NULL granted_by as the creator grant
        # above; require_authenticated already guarantees it. Inside the same transaction, so a
        # later failure takes the co-owner grants with it too.
        # No _authorize_owner_change here, and deliberately not: grant_owner immediately above
        # just made this caller an owner of this very skill, so the check could only ever pass.
        # The route's own require_authenticated floor is what matters — anyone may create a skill,
        # and appointing co-owners on something you own is what the rbac owners route already
        # allows, so this grants no privilege the caller did not just acquire.
        requested_owners = _requested_owner_emails(request.owners)
        # The creator grant above happens outside _reconcile_skill_owners, which sees the
        # creator as already present and never reports them, so seed it into the audit set.
        owner_changes = OwnerChanges(
            granted=[principal.email] if creator_granted and principal is not None else [],
            revoked=[],
        )
        if requested_owners and principal is not None:
            reconciled = await _reconcile_skill_owners(
                db,
                new_skill.skill_id,
                # Union with the creator, so they are never in the revoke half of the diff.
                _union_preserving_order(requested_owners, [principal.email]),
                granted_by=principal.user_id,
            )
            owner_changes = OwnerChanges(
                granted=owner_changes.granted + reconciled.granted,
                revoked=reconciled.revoked,
            )

        # Auto-link tools by ID (from wizard Step 3 cross-reference)
        for tool_id_str in request.tool_ids or []:
            try:
                db.add(
                    SkillToolConfig(
                        skill_id=new_skill.skill_id,
                        tool_id=uuid.UUID(tool_id_str),
                        injected_params={},
                        deleted_at=None,
                        created_by=current_user,
                        last_updated_by=current_user,
                    )
                )
            except (ValueError, Exception) as e:
                logger.warning(
                    "skill_tool_link_skipped",
                    tool_id=_safe_log(tool_id_str),
                    error=_safe_log(e),
                )
        await db.flush()

        # Determine utterances: use provided ones, or auto-generate via Bedrock
        human_texts = [u.strip() for u in (request.utterances or []) if u.strip()]
        if human_texts:
            try:
                await _save_utterances(db, new_skill.skill_id, human_texts, current_user)
            except UtteranceLimitExceeded as e:
                raise HTTPException(status_code=422, detail=str(e)) from e

        # Always auto-generate to reach at least 12 total
        needed = max(0, 12 - len(human_texts))
        if needed > 0:
            try:
                generated = await _generate_utterances_via_bedrock(
                    skill_name=new_skill.skill_name,
                    skill_description=new_skill.skill_description,
                    existing_utterances=human_texts,
                    count=needed,
                )
                await _save_utterances(db, new_skill.skill_id, generated, current_user)
            except Exception as e:
                logger.warning(
                    "skill_utterance_autogen_failed",
                    skill_id=new_skill.skill_id,
                    error=_safe_log(e),
                )

        # Extract + save high-level topics for topic-to-topic routing.
        await _replace_topics(
            db,
            new_skill.skill_id,
            new_skill.skill_name,
            new_skill.skill_description,
            current_user,
        )

        record_skill_change(
            db,
            new_skill.skill_id,
            "skill.create",
            current_user,
            {
                **created_fields(
                    skill_name=new_skill.skill_name,
                    status=new_skill.status,
                    category_id=new_skill.category_id,
                    collection_id=new_skill.collection_id,
                ),
                **({"system_prompt": PROMPT_CHANGED} if request.system_prompt_content else {}),
                **owner_diff(owner_changes.granted, owner_changes.revoked),
            },
        )

        # Sync the rag binding before committing the langgraph DB so a
        # binding failure rolls back the whole pending session — no orphan
        # skill or child rows to clean up.
        try:
            await sync_skill_binding(
                new_skill.skill_id,
                new_skill.skill_name,
                request.collection_id,
                request.collection_source,
                current_user,
            )
        except Exception:
            await db.rollback()
            raise

        try:
            await db.commit()
        except Exception:
            # Rag binding committed but skill commit failed — best-effort
            # cleanup so the rag side doesn't keep a row for a skill that
            # never existed.
            try:
                await sync_skill_binding(
                    new_skill.skill_id,
                    new_skill.skill_name,
                    None,
                    None,
                    current_user,
                )
            except Exception:
                logger.error(
                    "skill_orphan_rag_binding_cleanup_failed",
                    skill_id=new_skill.skill_id,
                    exc_info=True,
                )
            raise

        # The commit above persisted the owners. The embedding step below calls Bedrock and can
        # fail, so audit now rather than after it.
        _audit_owner_changes(current_user, new_skill.skill_id, owner_changes)
        await db.refresh(new_skill)

        # Generate embedding from name + description + utterances
        utterances = await _fetch_utterances(db, new_skill.skill_id)
        utterance_texts = [u.utterance_text for u in utterances]
        await _generate_and_store_embedding(
            db,
            new_skill.skill_id,
            new_skill.skill_name,
            new_skill.skill_description,
            utterances=utterance_texts,
        )
        await db.commit()
        _audit(
            "skill.create",
            actor=current_user,
            target_type="skill",
            target_id=str(new_skill.skill_id),
            skill_name=new_skill.skill_name,
            after={
                "skill_name": new_skill.skill_name,
                "status": new_skill.status,
                "category_id": str(new_skill.category_id) if new_skill.category_id else None,
                "collection_id": str(new_skill.collection_id) if new_skill.collection_id else None,
                "owners": requested_owners,
            },
        )

        cat = await _get_primary_category(db, new_skill.skill_id)
        # Read back rather than assuming the creator, so the payload reports the grants that
        # actually landed.
        owners = await _fetch_skill_owners(db, new_skill.skill_id)
        coll_name = (
            await _get_collection_name(db, new_skill.collection_id)
            if new_skill.collection_source != CollectionSource.UDP
            else None
        )

        # Fetch linked tools (may have been auto-linked via tool_ids)
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        tools_result = await db.execute(
            select(Tool, SkillToolConfig)
            .join(SkillToolConfig, Tool.tool_id == SkillToolConfig.tool_id)
            .where(SkillToolConfig.skill_id == new_skill.skill_id)
            .where(SkillToolConfig.deleted_at.is_(None))
        )
        tools = [
            {
                "tool_id": str(t[0].tool_id),
                "tool_name": t[0].tool_server_name or str(t[0].tool_id),
                "injected_params": _coerce_injected_params(t[1].injected_params),
            }
            for t in tools_result.fetchall()
        ]

        return SkillResponse(
            skill_id=str(new_skill.skill_id),
            skill_name=new_skill.skill_name,
            skill_description=new_skill.skill_description,
            status=new_skill.status or "draft",
            system_prompt_name=new_skill.system_prompt_name,
            guardrail_config=new_skill.guardrail_config,
            escalation_rule=new_skill.escalation_rule,
            created_at=new_skill.created_at.isoformat(),
            updated_at=new_skill.updated_at.isoformat(),
            category_id=cat["category_id"] if cat else None,
            category_name=cat["category_name"] if cat else None,
            category_display_name=cat["category_display_name"] if cat else None,
            collection_id=str(new_skill.collection_id) if new_skill.collection_id else None,
            collection_source=new_skill.collection_source,
            collection_name=coll_name,
            created_by=new_skill.created_by,
            last_updated_by=new_skill.last_updated_by,
            tools=tools,
            utterances=utterances,
            owners=owners,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("skill_create_failed", actor=current_user, error=_safe_log(e), exc_info=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create skill: {str(e)}")


def _generate_clone_prompt_name(
    clone_skill_name: str, source_prompt_name: Optional[str]
) -> Optional[str]:
    """LangSmith prompt key for a clone — never the source's own key.

    None when the source has no prompt name: a clone of a promptless skill should
    stay promptless, not acquire one from nowhere. Otherwise, same convention
    create_skill uses for a brand-new skill ("skill-{slug}-{yyyymmdd}"), built from
    the CLONE's name so two clones of the same source on the same day still land on
    distinct keys.
    """
    if not source_prompt_name:
        return None
    return f"skill-{slugify(clone_skill_name)}-{date.today().strftime('%Y%m%d')}"


# Cap on the "-clone-N" search below. Reaching it means ~50 live clones of one skill
# share a name stem, which is a sign of the clone sprawl this feature was warned about,
# not something to keep silently working around.
_MAX_CLONE_NAME_ATTEMPTS = 50

# Clone names use a hyphenated suffix ("foo-clone"), NOT a parenthetical ("foo (Clone)").
#
# The agent's LLM skill router is told "Return the exact skill name as shown in the
# heading", but the classifier (Nova 2 Lite) strips a trailing parenthetical when the
# base name is a single unspaced token: offered "product-marketing-ip (Clone)" it
# answers "product-marketing-ip". SkillRouter._route_by_llm then looks the returned
# name up in a dict keyed by exact skill_name, finds nothing, and skips the match — so
# a correct, confidence-1.0 routing decision is silently dropped and the turn answers
# from the generic fallback. Measured on Nova 2 Lite at temperature 0: "(Clone)",
# "(Copy)" and "(Draft)" are all stripped from a single-token base, while a hyphenated
# suffix comes back verbatim. (Spaced bases like "Dex Info (Clone)" happen to survive,
# but that is a model quirk, not a guarantee to build on.)
#
# Renaming is the source-side half of the fix; the router-side fix is to match on
# skill_id instead of skill_name, which removes the dependency on model name fidelity
# altogether. Until that lands, keep clone names free of trailing parentheticals.
_CLONE_NAME_SUFFIX = "clone"


async def _is_skill_name_taken(db: AsyncSession, name: str) -> bool:
    # Soft-deleted names stay taken: the unique constraint has no deleted_at
    # predicate, so a deleted skill still owns its name.
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    taken = (
        await db.execute(select(Skill.skill_id).where(Skill.skill_name == name))
    ).scalar_one_or_none()
    return taken is not None


async def _generate_clone_name(
    db: AsyncSession, base_name: str, requested_name: Optional[str] = None
) -> str:
    """The clone's name: `requested_name` verbatim if free, otherwise the first free
    "<base>-clone" / "<base>-clone-N".

    `requested_name` is CloneSkillRequest.skill_name — an API caller's explicit choice,
    honored exactly rather than treated as another base to suffix, so a caller who
    picked a name actually gets it. `base_name` is what the auto-generated suffix
    search starts from when there is no request, or when the requested name is
    already taken: normally the source's own name, so the clone still reads as
    "the same skill, but a copy" rather than colliding silently with an unrelated one.

    skill_name is UNIQUE in the DB, so the clone cannot reuse the source's name as-is.
    Generates rather than 400s (create_skill's behavior) when there is no explicit
    request, because the caller of a plain clone never chose a name — rejecting would
    leave them nothing to act on.

    Racy by nature: two concurrent clones can resolve the same candidate, and the
    loser hits the unique violation and surfaces as a 500. Acceptable for a human-
    driven, low-frequency action; the alternative is table-level locking for a
    collision no one has hit.
    """
    if requested_name and not await _is_skill_name_taken(db, requested_name):
        return requested_name

    # Hyphen-join so the suffix cannot read as a trailing parenthetical or a separate
    # token — see _CLONE_NAME_SUFFIX above for why that matters to the agent's router.
    stem = base_name.rstrip("-")
    for suffix in range(1, _MAX_CLONE_NAME_ATTEMPTS + 1):
        candidate = (
            f"{stem}-{_CLONE_NAME_SUFFIX}"
            if suffix == 1
            else f"{stem}-{_CLONE_NAME_SUFFIX}-{suffix}"
        )
        if not await _is_skill_name_taken(db, candidate):
            return candidate
    raise HTTPException(
        status_code=409,
        detail=(
            f"Could not generate a free name for a clone of '{base_name}' after "
            f"{_MAX_CLONE_NAME_ATTEMPTS} attempts — rename or delete existing clones first."
        ),
    )


async def _copy_skill_tool_configs(db: AsyncSession, source_id, new_id, actor: str) -> int:
    """Point a copy of every live skill_tool_config row at `new_id`. Does NOT commit."""
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    rows = (
        (
            await db.execute(
                select(SkillToolConfig)
                .where(SkillToolConfig.skill_id == source_id)
                .where(SkillToolConfig.deleted_at.is_(None))
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        db.add(
            SkillToolConfig(
                skill_id=new_id,
                tool_id=row.tool_id,
                injected_params=_coerce_injected_params(row.injected_params),
                # Explicit: the column's server_default is now(), so omitting it
                # would create the link already soft-deleted.
                deleted_at=None,
                created_by=actor,
                last_updated_by=actor,
            )
        )
    return len(rows)


async def _copy_skill_utterances(db: AsyncSession, source_id, new_id, actor: str) -> None:
    """Copy utterance AND topic rows, embeddings included, via one INSERT...SELECT.

    The embeddings are copied rather than recomputed on purpose. The text is identical,
    and the embedding model is deterministic for identical text, so re-encoding would
    burn a fastembed pass (and on a cold Job pod, a ~90MB model download) to arrive at
    the same vectors. Do not "fix" this into a _save_utterances call.

    Raw SQL because skill_utterance.embedding is a pgvector column that the
    SkillUtterance ORM model deliberately does not declare — every embedding read/write
    in this codebase goes through text() for that reason.
    """
    await db.execute(
        text(
            "INSERT INTO skill_utterance "
            "(skill_id, utterance_text, embedding, utterance_type, created_by, last_updated_by) "
            "SELECT :new_id, utterance_text, embedding, utterance_type, :actor, :actor "
            "FROM skill_utterance WHERE skill_id = :source_id"
        ),
        {"new_id": str(new_id), "source_id": str(source_id), "actor": actor},
    )


async def _copy_skill_embedding(db: AsyncSession, source_id, new_id) -> None:
    """Copy the skill-level description embedding. Same determinism argument as above.

    Leaves the clone's embedding NULL if the source's is NULL — the backfill migration
    pattern (see db/migrations/versions/*_data_backfill_utterance_embeddings.py) is what
    fills those in, not this path.
    """
    await db.execute(
        text(
            "UPDATE skill SET embedding = (SELECT embedding FROM skill WHERE skill_id = :source_id) "
            "WHERE skill_id = :new_id"
        ),
        {"source_id": str(source_id), "new_id": str(new_id)},
    )


@router.post(
    "/api/skills/{skill_id}/clone",
    response_model=SkillResponse,
    status_code=201,
    tags=["skills"],
)
async def clone_skill(
    skill_id: str,
    request: CloneSkillRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Clone a skill into a new `draft`, linked to the source via source_skill_id.

    Everything is copied from the source: description, prompt CONTENT, category, RAG
    binding, tools, utterances/topics, and both embedding columns. Two things are
    deliberately NOT inherited — status (always forced to 'draft', so the clone cannot
    take live traffic; the agent router only serves status='active') and eval history
    (scoped by skill_id, so a new id starts empty by construction).

    The prompt NAME is deliberately NOT copied, even though the content is: it is a
    LangSmith prompt key, and copying it verbatim would make the clone and its still-
    live source point at the same LangSmith prompt object — the next prompt edit saved
    on either one would silently overwrite the other's production prompt. The clone
    gets a fresh name with the source's content pushed under it, so the two are
    independent from the moment the clone exists.

    The clone keeps the source's production RAG/MCP bindings. That is intended — you
    iterate against real data — and the UI surfaces it rather than hiding it, with the
    binding editable on the draft like any other field.
    """
    current_user = extract_user_email_from_jwt(authorization) or "system"
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        source = (
            await db.execute(
                select(Skill)
                .where(Skill.skill_id == uuid.UUID(skill_id))
                .where(Skill.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if source is None:
            logger.info("skill_clone_failed", skill_id=skill_id, reason="not_found")
            raise HTTPException(status_code=404, detail="Skill not found")
        _raise_if_deactivated(source)

        new_name = await _generate_clone_name(
            db, source.skill_name, requested_name=request.skill_name
        )

        # A fresh name, never the source's own — system_prompt_name is a LangSmith
        # prompt key, not just a DB column. Copying it verbatim would make the clone
        # and its still-live source point at the SAME LangSmith prompt object, so the
        # next prompt edit saved on either one would silently overwrite the other's
        # production prompt.
        new_prompt_name = _generate_clone_prompt_name(new_name, source.system_prompt_name)
        if new_prompt_name:
            source_prompt_content = await _pull_langsmith_prompt(source.system_prompt_name)
            if source_prompt_content:
                await push_to_langsmith(new_prompt_name, source_prompt_content)

        new_skill = Skill(
            skill_id=uuid.uuid4(),
            skill_name=new_name,
            skill_description=source.skill_description,
            system_prompt_name=new_prompt_name,
            # Forced, not copied: cloning an active skill must not produce a second
            # active skill competing for the same traffic.
            status="draft",
            collection_id=source.collection_id,
            collection_source=source.collection_source,
            is_fga=source.is_fga,
            escalation_rule=source.escalation_rule,
            guardrail_config=source.guardrail_config,
            category_id=source.category_id,
            source_skill_id=source.skill_id,
            created_by=current_user,
            last_updated_by=current_user,
            deleted_at=None,
        )
        db.add(new_skill)
        await db.flush()

        # Same transaction as the insert, so a skill can never exist ownerless.
        actor_granted = False
        if principal is not None:
            actor_granted = await grant_owner(db, principal.user_id, "skill", new_skill.skill_id)

        # The source's current owners/co-owners are carried over onto the clone, ON TOP of
        # the actor rather than instead of them (BTGAI-3311) — a clone starts as a peer of
        # the skill it came from, ownership-wise, not a blank slate only the cloner holds.
        # _reconcile_skill_owners diffs against the CLONE's own (currently empty) owner set,
        # so this only grants; there is nothing yet on the clone for it to revoke.
        # No _authorize_owner_change here either: grant_owner immediately above just made
        # this caller an owner of this very (brand new) skill, so the check could only pass.
        source_owners = (
            await active_owners_by_entity(db, StudioEntityType.Skill, [str(source.skill_id)])
        ).get(str(source.skill_id), [])
        source_owner_emails = [row.email for row in source_owners]
        # As in create: the actor's own grant is made outside the reconcile, so seed it here.
        owner_changes = OwnerChanges(
            granted=[principal.email] if actor_granted and principal is not None else [],
            revoked=[],
        )
        if principal is not None:
            reconciled = await _reconcile_skill_owners(
                db,
                new_skill.skill_id,
                # Union with the actor, so they are never in the revoke half of the diff.
                _union_preserving_order(source_owner_emails, [principal.email]),
                granted_by=principal.user_id,
            )
            owner_changes = OwnerChanges(
                granted=owner_changes.granted + reconciled.granted,
                revoked=reconciled.revoked,
            )

        tools_copied = await _copy_skill_tool_configs(
            db, source.skill_id, new_skill.skill_id, current_user
        )
        await _copy_skill_utterances(db, source.skill_id, new_skill.skill_id, current_user)
        await _copy_skill_embedding(db, source.skill_id, new_skill.skill_id)
        record_skill_change(
            db,
            new_skill.skill_id,
            "skill.clone",
            current_user,
            {
                **created_fields(
                    skill_name=new_skill.skill_name,
                    status=new_skill.status,
                    source_skill_id=source.skill_id,
                ),
                "tools_copied": tools_copied,
                **owner_diff(owner_changes.granted, owner_changes.revoked),
            },
        )
        await db.flush()

        # Before the commit, so a binding failure rolls the whole session back rather
        # than leaving a skill whose rag binding never landed.
        try:
            await sync_skill_binding(
                new_skill.skill_id,
                new_skill.skill_name,
                str(source.collection_id) if source.collection_id else None,
                source.collection_source,
                current_user,
            )
        except Exception:
            await db.rollback()
            raise

        try:
            await db.commit()
        except Exception:
            # Binding committed but the skill did not — drop the orphaned rag row.
            try:
                await sync_skill_binding(
                    new_skill.skill_id, new_skill.skill_name, None, None, current_user
                )
            except Exception:
                logger.error(
                    "skill_orphan_rag_binding_cleanup_failed",
                    skill_id=new_skill.skill_id,
                    exc_info=True,
                )
            raise

        _audit_owner_changes(current_user, new_skill.skill_id, owner_changes)
        await db.refresh(new_skill)
        _audit(
            "skill.clone",
            actor=current_user,
            target_type="skill",
            target_id=str(new_skill.skill_id),
            source_skill_id=str(source.skill_id),
            skill_name=new_skill.skill_name,
            tools_copied=tools_copied,
        )

        # Re-fetch through the read path so the payload is byte-identical to a
        # subsequent GET — including the copied utterances and the resolved
        # source_skill_name, neither of which is on the in-memory object.
        return await get_skill_by_id(str(new_skill.skill_id), db)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "skill_clone_failed",
            skill_id=skill_id,
            actor=current_user,
            error=_safe_log(e),
            exc_info=True,
        )
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to clone skill: {str(e)}")


_BINDING_FIELDS = frozenset({"collection_id", "collection_source"})
_NON_EDITABLE_SKILL_STATUSES = frozenset(
    {"staging", "pending", "active", "deactivated", "failed"}
)


def _skill_status(skill: Skill) -> str:
    return str(getattr(skill, "status", "draft") or "draft").strip().lower()


def _raise_if_deactivated(skill: Skill) -> None:
    """409 for any write to a Deactivated Expert Agent (BTGAI-3776).

    Deactivated agents are kept for reference and audit only. Unlike active ones, cloning is not
    offered as the way out: a retired agent should not seed new work. Only the super-admin
    reactivate route can change one.
    """
    if _skill_status(skill) == SKILL_STATUS_DEACTIVATED:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_DEACTIVATED",
                "message": "This Expert Agent is deactivated and read-only.",
            },
        )


def _assert_skill_editable(skill: Skill) -> None:
    _raise_if_deactivated(skill)
    status = _skill_status(skill)
    if status in _NON_EDITABLE_SKILL_STATUSES:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_NOT_EDITABLE",
                "message": (
                    f"Coworker Skill in {status} status cannot be edited. "
                    "Clone it to create an editable draft."
                ),
            },
        )


async def _lock_editable_skill(db: AsyncSession, skill_id: uuid.UUID) -> Skill:
    result = await db.execute(
        select(Skill)
        .where(Skill.skill_id == skill_id)
        .where(Skill.deleted_at.is_(None))
        .with_for_update(nowait=True)
    )
    skill = result.scalar_one_or_none()
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    _assert_skill_editable(skill)
    return skill


# Lifecycle moves that no two skills in one clone family may share.
_CLONE_EXCLUSIVE_STATUSES = frozenset({SkillStatus.Staging.value, SkillStatus.Pending.value})


async def _assert_no_clone_relative_in_status(db: AsyncSession, skill: Skill, target: str) -> None:
    """409 when any member of the skill's clone family already holds `target`.

    The family is the same one the collision check excludes (_resolve_collision_exclusion_set):
    siblings and a clone-of-a-clone chain start with identical utterances just like a direct
    parent and clone, so they must not share these statuses either. The relatives are locked
    NOWAIT so two of them promoted at the same moment cannot both pass; the loser gets the
    handler's "being updated" 409.
    """
    if target not in _CLONE_EXCLUSIVE_STATUSES:
        return
    family = set(await _resolve_collision_exclusion_set(db, skill.skill_id)) - {skill.skill_id}
    if not family:
        return
    relatives = (
        (
            await db.execute(
                select(Skill)
                .where(Skill.skill_id.in_(family))
                .where(Skill.deleted_at.is_(None))
                .order_by(Skill.skill_id)
                .with_for_update(nowait=True)
            )
        )
        .scalars()
        .all()
    )
    conflicting = next((r for r in relatives if _skill_status(r) == target), None)
    if conflicting is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_CLONE_SAME_STATUS",
                "message": f"{conflicting.skill_name} is already in {target}.",
                "conflicting_skill_name": conflicting.skill_name,
            },
        )


def _skill_binding_dirty(request: UpdateSkillRequest) -> bool:
    # model_fields_set distinguishes "field omitted" from "field set to None",
    # so explicit clears trigger a sync.
    return bool(_BINDING_FIELDS & request.model_fields_set)


@router.put(
    "/api/skills/{skill_id}",
    response_model=SkillResponse,
    tags=["skills"],
)
async def update_skill(
    skill_id: str,
    request: UpdateSkillRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Update an existing skill."""
    try:
        current_user = extract_user_email_from_jwt(authorization) or "system"
        skill, _ = await _locking_rows_for_utterance_mutations(
            db, uuid.UUID(skill_id), None if request.utterances is not None else []
        )
        if not skill:
            logger.info("skill_update_failed", skill_id=skill_id, reason="not_found")
            raise HTTPException(status_code=404, detail="Skill not found")
        # A status-only request is a lifecycle move, which must stay possible on locked agents.
        if request.model_fields_set - {"status"}:
            _assert_skill_editable(skill)
        if request.status is not None:
            request.status = parse_skill_status(request.status).value
            assert_transition_allowed(skill.status, request.status)
            if request.status != _skill_status(skill):
                await _assert_no_clone_relative_in_status(db, skill, request.status)

        if request.skill_name is not None and request.skill_name != skill.skill_name:
            await _reserve_skill_name(db, request.skill_name, skill.skill_id)

        binding_dirty = _skill_binding_dirty(request)
        sent = request.model_fields_set

        # Validated and authorized up here, applied just before the commit far below. Both halves
        # are cheap and can refuse the request, so they run before anything that costs money:
        # everything between here and the reconcile call can invoke Bedrock, and answering 400 for
        # a malformed email or 403 for a non-owner after paying for utterance generation would
        # bill the caller for work thrown away.
        requested_owners = _requested_owner_emails(request.owners)
        if requested_owners is not None:
            await _authorize_owner_change(db, principal, skill_id)

        # Captured for rollback if the rag binding sync fails after commit.
        prior_collection_id = skill.collection_id
        prior_collection_source = skill.collection_source

        changes: dict[str, Any] = {}

        if request.skill_name is not None and request.skill_name != skill.skill_name:
            changes["skill_name"] = {"old": skill.skill_name, "new": request.skill_name}
            skill.skill_name = request.skill_name
        if (
            request.skill_description is not None
            and request.skill_description != skill.skill_description
        ):
            changes["skill_description"] = {
                "old": skill.skill_description,
                "new": request.skill_description,
            }
            skill.skill_description = request.skill_description
        if request.status is not None and request.status != skill.status:
            changes["status"] = {"old": skill.status, "new": request.status}
            skill.status = request.status
        if "collection_id" in sent:
            new_collection_id = uuid.UUID(request.collection_id) if request.collection_id else None
            if new_collection_id != skill.collection_id:
                changes["collection_id"] = {
                    "old": str(skill.collection_id) if skill.collection_id else None,
                    "new": str(new_collection_id) if new_collection_id else None,
                }
            skill.collection_id = new_collection_id
        if "collection_source" in sent:
            new_collection_source = (
                request.collection_source.value if request.collection_source else None
            )
            if new_collection_source != skill.collection_source:
                changes["collection_source"] = {
                    "old": skill.collection_source,
                    "new": new_collection_source,
                }
            skill.collection_source = new_collection_source
        if "guardrail_config" in sent and request.guardrail_config != skill.guardrail_config:
            changes["guardrail_config"] = {
                "old": skill.guardrail_config,
                "new": request.guardrail_config,
            }
            skill.guardrail_config = request.guardrail_config
        if "escalation_rule" in sent and request.escalation_rule != skill.escalation_rule:
            changes["escalation_rule"] = {
                "old": skill.escalation_rule,
                "new": request.escalation_rule,
            }
            skill.escalation_rule = request.escalation_rule
        skill.updated_at = func.now()
        skill.last_updated_by = current_user

        # Push updated prompt to LangSmith (skips automatically if content unchanged)
        # Reuse the existing prompt name from DB; only new skills get a fresh name
        if request.system_prompt_content is not None:
            prompt_name = (
                skill.system_prompt_name
                or f"skill-{slugify(skill.skill_name)}-{date.today().strftime('%Y%m%d')}"
            )
            if await push_to_langsmith(prompt_name, request.system_prompt_content):
                # A flag only, never the text: LangSmith owns prompt content and its history.
                changes["system_prompt"] = PROMPT_CHANGED
            skill.system_prompt_name = prompt_name

        # Update category mapping if provided (explicit null clears it)
        if "category_id" in sent:
            changes["category_id"] = {
                "old": str(skill.category_id) if skill.category_id else None,
                "new": request.category_id,
            }
            # nosemgrep: python.fastapi.db.generic-sql-fastapi
            await _set_primary_category(db, skill.skill_id, request.category_id)

        # If utterances provided, ADD them to 'utterance'-type rows (not topics) —
        # never delete/re-embed what's already there. Deleting-then-reinserting the
        # whole set on every save is what made adding a handful of utterances to a
        # skill with hundreds of existing ones slow; _save_utterances already dedups
        # by text, so resubmitting an unchanged row here is a harmless no-op, not a
        # duplicate. Editing or removing an EXISTING utterance's text still goes
        # through the dedicated PATCH/DELETE .../utterances/{id} routes, which the
        # frontend already calls eagerly before this save fires.
        utterances_inserted = 0
        if request.utterances is not None:
            changes["utterances_added"] = True
            human_texts = [u.strip() for u in request.utterances if u.strip()]
            if human_texts:
                try:
                    utterances_inserted += await _save_utterances(
                        db, skill.skill_id, human_texts, current_user
                    )
                except UtteranceLimitExceeded as e:
                    raise HTTPException(status_code=422, detail=str(e)) from e
            # Top up to 12 total only if the skill is still below that floor after
            # this add — NOT "if this request's own list was short", which was the
            # old full-replacement-shaped check and would fire on every small add to
            # an already-large skill.
            total_after = len(await _fetch_utterances(db, skill.skill_id))
            needed = max(0, 12 - total_after)
            if needed > 0:
                try:
                    generated = await _generate_utterances_via_bedrock(
                        skill_name=skill.skill_name,
                        skill_description=skill.skill_description,
                        existing_utterances=human_texts,
                        count=needed,
                    )
                    utterances_inserted += await _save_utterances(
                        db, skill.skill_id, generated, current_user
                    )
                except UtteranceLimitExceeded:
                    pass  # already at/above the floor from the caller's perspective; nothing to top up
                except Exception as e:
                    logger.warning(
                        "skill_utterance_regen_failed",
                        skill_id=skill.skill_id,
                        error=_safe_log(e),
                    )

        # Regenerate topics only when name or description changed — topics are
        # derived from the description, not from utterances.
        if request.skill_description is not None or request.skill_name is not None:
            await _replace_topics(
                db,
                skill.skill_id,
                skill.skill_name,
                skill.skill_description,
                current_user,
            )

        # Refresh the embedding before releasing the mutation locks.
        if (
            request.skill_name is not None
            or request.skill_description is not None
            or request.utterances is not None
        ):
            utt_rows = await _fetch_utterances(db, skill.skill_id)
            utterance_texts = [u.utterance_text for u in utt_rows]
            await _generate_and_store_embedding(
                db,
                skill.skill_id,
                skill.skill_name,
                skill.skill_description,
                utterances=utterance_texts,
            )

        # Owners last, immediately before the commit. revoke_entity_owner takes FOR UPDATE on the
        # grant rows, and everything above it can call Bedrock — reconciling earlier would hold
        # that lock across model round trips, blocking every concurrent owner change on this
        # skill for the duration. Still inside the same transaction as the field updates, so a
        # rejected owner change leaves none of this edit applied.
        owner_changes = OwnerChanges(granted=[], revoked=[])
        if requested_owners is not None:
            changes["owners_updated"] = True
            owner_changes = await _reconcile_skill_owners(
                db, skill.skill_id, requested_owners, granted_by=principal.user_id
            )

        audit_changes = {
            **diff_from_old_new(
                {k: v for k, v in changes.items() if k not in ("owners_updated", "utterances_added")}
            ),
            **owner_diff(owner_changes.granted, owner_changes.revoked),
        }
        # Resubmitted utterances are deduped by text, so only a save that inserted rows is a change.
        if utterances_inserted:
            audit_changes.update(UTTERANCES_CHANGED)
        if audit_changes:
            record_skill_change(db, skill.skill_id, "skill.update", current_user, audit_changes)

        await db.commit()
        # Owners are persisted by the commit above, so audit them now. The binding sync below
        # is fallible and re-raises after only restoring the collection fields; the owner
        # changes stay committed, so they must not depend on that sync succeeding.
        _audit_owner_changes(current_user, skill.skill_id, owner_changes)
        await db.refresh(skill)

        if binding_dirty:
            try:
                await sync_skill_binding(
                    skill.skill_id,
                    skill.skill_name,
                    str(skill.collection_id) if skill.collection_id else None,
                    CollectionSource(skill.collection_source) if skill.collection_source else None,
                    current_user,
                )
            except Exception:
                # Restore prior collection state so the skill row stays
                # consistent with whatever the rag side actually has.
                record_skill_change(
                    db,
                    skill.skill_id,
                    "skill.update",
                    current_user,
                    diff_from_old_new(
                        {
                            "collection_id": {
                                "old": str(skill.collection_id) if skill.collection_id else None,
                                "new": str(prior_collection_id) if prior_collection_id else None,
                            },
                            "collection_source": {
                                "old": skill.collection_source,
                                "new": prior_collection_source,
                            },
                            "reason": "binding_sync_failed",
                        }
                    ),
                )
                skill.collection_id = prior_collection_id
                skill.collection_source = prior_collection_source
                await db.commit()
                raise

        if changes:
            _audit(
                "skill.update",
                actor=current_user,
                target_type="skill",
                target_id=skill_id,
                skill_name=skill.skill_name,
                changes=changes,
            )
        return await get_skill_by_id(skill_id, db)
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409, detail="Agent is being updated. Retry update."
            ) from e
        logger.error("skill_update_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to update skill: {str(e)}")


@router.put(
    "/api/skills/admin/{skill_id}",
    response_model=SkillResponse,
    tags=["skills"],
)
async def admin_upsert_skill(
    skill_id: uuid.UUID,
    request: AdminUpsertSkillRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Principal = Depends(_admin_only),
):
    """Super Admin only: create a skill with a caller-supplied skill_id, or update it if it exists.

    Create path is a copy of create_skill with skill_id fixed, plus caller-supplied created_by,
    last_updated_by and primary_owner (the admin is not made an owner). Update path delegates to
    update_skill with the fields present in the body; tool_ids, created_by, last_updated_by and
    primary_owner are ignored on update. A newly created skill is always "draft", whatever
    status the body carries.
    """
    existing = (
        await db.execute(select(Skill).where(Skill.skill_id == skill_id))
    ).scalar_one_or_none()
    if existing is not None and existing.deleted_at is None:
        update_fields = {
            name: getattr(request, name)
            for name in UpdateSkillRequest.model_fields
            if name in request.model_fields_set
        }
        return await update_skill(
            str(skill_id), UpdateSkillRequest(**update_fields), db, authorization, principal
        )
    if existing is not None:
        raise HTTPException(
            status_code=409, detail=f"skill_id {skill_id} belongs to a deleted skill"
        )

    try:
        current_user = extract_user_email_from_jwt(authorization) or "system"
        await _reserve_skill_name(db, request.skill_name)

        prompt_name = (
            slugify(request.system_prompt_name.strip())
            if request.system_prompt_name
            else f"skill-{slugify(request.skill_name)}-{date.today().strftime('%Y%m%d')}"
        )

        if request.system_prompt_content:
            await push_to_langsmith(prompt_name, request.system_prompt_content)

        new_skill = Skill(
            skill_id=skill_id,
            skill_name=request.skill_name,
            skill_description=request.skill_description,
            status="draft",
            system_prompt_name=prompt_name,
            collection_id=uuid.UUID(request.collection_id) if request.collection_id else None,
            collection_source=request.collection_source,
            guardrail_config=request.guardrail_config,
            escalation_rule=request.escalation_rule,
            deleted_at=None,
            created_by=request.created_by,
            last_updated_by=request.last_updated_by or request.created_by,
            category_id=uuid.UUID(request.category_id),
        )
        db.add(new_skill)
        await db.flush()

        primary_owner_email = _requested_owner_emails([request.primary_owner])[0]
        owner_changes = await _reconcile_skill_owners(
            db, new_skill.skill_id, [primary_owner_email], granted_by=principal.user_id
        )

        requested_owners = _requested_owner_emails(request.owners)
        if requested_owners:
            reconciled = await _reconcile_skill_owners(
                db,
                new_skill.skill_id,
                _union_preserving_order(requested_owners, [primary_owner_email]),
                granted_by=principal.user_id,
            )
            owner_changes = OwnerChanges(
                granted=owner_changes.granted + reconciled.granted,
                revoked=reconciled.revoked,
            )

        for tool_id_str in request.tool_ids or []:
            try:
                db.add(
                    SkillToolConfig(
                        skill_id=new_skill.skill_id,
                        tool_id=uuid.UUID(tool_id_str),
                        injected_params={},
                        deleted_at=None,
                        created_by=current_user,
                        last_updated_by=current_user,
                    )
                )
            except (ValueError, Exception) as e:
                logger.warning(
                    "skill_tool_link_skipped",
                    tool_id=_safe_log(tool_id_str),
                    error=_safe_log(e),
                )
        await db.flush()

        human_texts = [u.strip() for u in (request.utterances or []) if u.strip()]
        if human_texts:
            try:
                await _save_utterances(db, new_skill.skill_id, human_texts, current_user)
            except UtteranceLimitExceeded as e:
                raise HTTPException(status_code=422, detail=str(e)) from e

        needed = max(0, 12 - len(human_texts))
        if needed > 0:
            try:
                generated = await _generate_utterances_via_bedrock(
                    skill_name=new_skill.skill_name,
                    skill_description=new_skill.skill_description,
                    existing_utterances=human_texts,
                    count=needed,
                )
                await _save_utterances(db, new_skill.skill_id, generated, current_user)
            except Exception as e:
                logger.warning(
                    "skill_utterance_autogen_failed",
                    skill_id=new_skill.skill_id,
                    error=_safe_log(e),
                )

        await _replace_topics(
            db,
            new_skill.skill_id,
            new_skill.skill_name,
            new_skill.skill_description,
            current_user,
        )

        record_skill_change(
            db,
            new_skill.skill_id,
            "skill.create",
            current_user,
            {
                **created_fields(
                    skill_name=new_skill.skill_name,
                    status=new_skill.status,
                    category_id=new_skill.category_id,
                    collection_id=new_skill.collection_id,
                    created_by=request.created_by,
                ),
                **({"system_prompt": PROMPT_CHANGED} if request.system_prompt_content else {}),
                **owner_diff(owner_changes.granted, owner_changes.revoked),
                "admin_supplied_skill_id": True,
            },
        )

        try:
            await sync_skill_binding(
                new_skill.skill_id,
                new_skill.skill_name,
                request.collection_id,
                request.collection_source,
                current_user,
            )
        except Exception:
            await db.rollback()
            raise

        try:
            await db.commit()
        except Exception:
            try:
                await sync_skill_binding(
                    new_skill.skill_id,
                    new_skill.skill_name,
                    None,
                    None,
                    current_user,
                )
            except Exception:
                logger.error(
                    "skill_orphan_rag_binding_cleanup_failed",
                    skill_id=new_skill.skill_id,
                    exc_info=True,
                )
            raise

        _audit_owner_changes(current_user, new_skill.skill_id, owner_changes)
        await db.refresh(new_skill)

        utterances = await _fetch_utterances(db, new_skill.skill_id)
        utterance_texts = [u.utterance_text for u in utterances]
        await _generate_and_store_embedding(
            db,
            new_skill.skill_id,
            new_skill.skill_name,
            new_skill.skill_description,
            utterances=utterance_texts,
        )
        await db.commit()
        _audit(
            "skill.create",
            actor=current_user,
            target_type="skill",
            target_id=str(new_skill.skill_id),
            skill_name=new_skill.skill_name,
            after={
                "skill_name": new_skill.skill_name,
                "status": new_skill.status,
                "category_id": str(new_skill.category_id) if new_skill.category_id else None,
                "collection_id": str(new_skill.collection_id) if new_skill.collection_id else None,
                "owners": requested_owners,
                "primary_owner": primary_owner_email,
                "created_by": request.created_by,
                "admin_supplied_skill_id": True,
            },
        )

        return await get_skill_by_id(str(new_skill.skill_id), db)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "skill_admin_create_failed", actor=current_user, error=_safe_log(e), exc_info=True
        )
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create skill: {str(e)}")


@router.patch(
    "/api/skills/{skill_id}/utterances/{utterance_id}",
    response_model=UtteranceResponse,
    tags=["skills"],
)
async def edit_skill_utterance(
    skill_id: str,
    utterance_id: str,
    request: EditUtteranceRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Edit a single utterance's text in place, re-embedding just that row.

    The bulk path (PUT /api/skills/{skill_id} with an `utterances` list) deletes and
    reinserts every utterance row, which loses utterance_id/created_at and re-embeds
    text that didn't change. This is the targeted alternative: one row, one embed.
    """
    try:
        try:
            skill_uuid = uuid.UUID(skill_id)
            utterance_uuid = uuid.UUID(utterance_id)
        except ValueError:
            raise HTTPException(
                status_code=400, detail="skill_id and utterance_id must be valid UUIDs"
            )

        current_user = extract_user_email_from_jwt(authorization) or "system"

        new_text = request.utterance_text.strip()
        if not new_text:
            raise HTTPException(status_code=400, detail="utterance_text must not be blank")

        # Lock every sibling so text deduplication and the write are atomic together.
        skill, skill_utterances = await _locking_rows_for_utterance_mutations(db, skill_uuid)
        if skill is None:
            raise HTTPException(status_code=404, detail="Skill not found")
        _assert_skill_editable(skill)
        utterance = next((u for u in skill_utterances if u.utterance_id == utterance_uuid), None)
        if not utterance:
            logger.info(
                "skill_utterance_edit_failed",
                skill_id=skill_id,
                utterance_id=utterance_id,
                reason="not_found",
            )
            raise HTTPException(status_code=404, detail="Utterance not found")

        if new_text == utterance.utterance_text:
            # No-op save: skip the embed/write entirely.
            response = UtteranceResponse(
                utterance_id=str(utterance.utterance_id),
                utterance_text=new_text,
                last_updated_by=utterance.last_updated_by,
                created_by=utterance.created_by,
                created_at=utterance.created_at,
                updated_at=utterance.updated_at,
            )
            await db.rollback()
            return response

        # Case-insensitive dedup against this skill's OTHER utterance rows, same rule
        # _save_utterances applies on create. Safe against the race described above
        # because the FOR UPDATE above already holds every one of these rows locked.
        sibling_texts = {
            u.utterance_text.strip().lower()
            for u in skill_utterances
            if u.utterance_id != utterance_uuid
        }
        if new_text.lower() in sibling_texts:
            raise HTTPException(
                status_code=409,
                detail="Another utterance on this Coworker Skill already has this text",
            )

        model = _get_embedding_model()
        vector = next(model.embed([new_text])).tolist()
        vector_str = "[" + ",".join(str(v) for v in vector) + "]"

        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        update_result = await db.execute(
            text(
                "UPDATE skill_utterance "
                "SET utterance_text = :txt, embedding = CAST(:emb AS vector), "
                "last_updated_by = :usr, updated_at = now() "
                "WHERE utterance_id = :uid AND skill_id = :sid"
            ),
            {
                "txt": new_text,
                "emb": vector_str,
                "usr": current_user,
                "uid": str(utterance_id),
                "sid": str(skill_id),
            },
        )
        if update_result.rowcount == 0:
            # Row existed under the lock above but vanished before the write landed — the
            # only way that happens is a concurrent delete/bulk-replace in the same window.
            # Report it as gone rather than committing a silent no-op that returns 200.
            logger.info(
                "skill_utterance_edit_failed",
                skill_id=skill_id,
                utterance_id=utterance_id,
                reason="vanished_before_write",
            )
            raise HTTPException(status_code=404, detail="Utterance not found")

        old_text = utterance.utterance_text
        # Raw SQL does not update the ORM identity map used by the embedding fetch.
        await db.refresh(utterance)
        skill.updated_at = func.now()
        skill.last_updated_by = current_user
        utt_rows = await _fetch_utterances(db, skill.skill_id)
        utterance_texts = [u.utterance_text for u in utt_rows]
        await _generate_and_store_embedding(
            db,
            skill.skill_id,
            skill.skill_name,
            skill.skill_description,
            utterances=utterance_texts,
            raise_on_error=True,
        )

        response = UtteranceResponse(
            utterance_id=str(utterance_id),
            utterance_text=new_text,
            last_updated_by=current_user,
            created_by=utterance.created_by,
            created_at=utterance.created_at,
            updated_at=utterance.updated_at,
        )
        record_skill_change(
            db,
            skill.skill_id,
            "skill_utterance.edit",
            current_user,
            UTTERANCES_CHANGED,
        )
        await db.commit()
        _audit(
            "skill_utterance.edit",
            actor=current_user,
            target_type="skill_utterance",
            target_id=utterance_id,
            skill_id=skill_id,
            skill_name=skill.skill_name,
            before=old_text,
            after=new_text,
        )
        return response
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409, detail="Agent is being updated. Retry update."
            ) from e
        logger.error(
            "skill_utterance_edit_failed",
            skill_id=skill_id,
            utterance_id=utterance_id,
            error=_safe_log(e),
        )
        raise HTTPException(status_code=500, detail=f"Failed to edit utterance: {str(e)}")


@router.post(
    "/api/skills/{skill_id}/utterances/bulk-delete",
    response_model=BulkDeleteUtterancesResponse,
    responses={409: {"description": "Concurrent agent update; retry this batch"}},
    tags=["skills"],
)
async def bulk_delete_skill_utterances(
    skill_id: str,
    request: BulkDeleteUtterancesRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Atomically delete up to 500 authored utterances, refreshing the embedding once.

    Duplicate IDs are deduplicated. Absent and out-of-scope IDs are indistinguishable
    no-ops, making retries safe without disclosing another skill's utterances.
    """
    try:
        try:
            skill_uuid = uuid.UUID(skill_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="skill_id must be a valid UUID")
        utterance_ids = list(set(request.utterance_ids))
        current_user = extract_user_email_from_jwt(authorization) or "system"
        # Keep request values separate from query structure, including expanded IN values.
        utterance_params = {"skill_id": skill_uuid, "utterance_id": utterance_ids}

        skill, _ = await _locking_rows_for_utterance_mutations(db, skill_uuid, utterance_ids)
        if not skill:
            raise HTTPException(status_code=404, detail="Skill not found")
        _assert_skill_editable(skill)

        result = await db.execute(
            delete(SkillUtterance)
            .where(SkillUtterance.skill_id == bindparam("skill_id"))
            .where(SkillUtterance.utterance_id.in_(bindparam("utterance_id", expanding=True)))
            .where(SkillUtterance.utterance_type == "utterance")
            .returning(SkillUtterance.utterance_id),
            utterance_params,
        )
        deleted_ids = result.scalars().all()
        if deleted_ids:
            skill.updated_at = func.now()
            skill.last_updated_by = current_user
            remaining = await _fetch_utterances(db, skill_uuid)
            await _generate_and_store_embedding(
                db,
                skill_uuid,
                skill.skill_name,
                skill.skill_description,
                utterances=[row.utterance_text for row in remaining],
                raise_on_error=True,
            )
        response = BulkDeleteUtterancesResponse(success=True, deleted_utterance_ids=deleted_ids)
        if deleted_ids:
            record_skill_change(
                db,
                skill_uuid,
                "skill_utterance.bulk_delete",
                current_user,
                UTTERANCES_CHANGED,
            )
        await db.commit()
        if deleted_ids:
            _audit(
                "skill_utterance.bulk_delete",
                actor=current_user,
                target_type="skill",
                target_id=skill_id,
                skill_name=skill.skill_name,
                deleted_utterance_ids=[str(i) for i in deleted_ids],
                count=len(deleted_ids),
            )
        return response
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409, detail="Agent is being updated. Retry deletion."
            ) from e
        logger.error("skill_utterances_bulk_delete_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail="Failed to delete utterances")


@router.delete(
    "/api/skills/{skill_id}/utterances/{utterance_id}",
    response_model=DeleteUtteranceResponse,
    responses={409: {"description": "Concurrent agent update; retry deletion"}},
    tags=["skills"],
)
async def delete_skill_utterance(
    skill_id: str,
    utterance_id: str,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Delete one authored utterance and keep the parent skill embedding in sync."""
    try:
        try:
            skill_uuid = uuid.UUID(skill_id)
            utterance_uuid = uuid.UUID(utterance_id)
        except ValueError:
            raise HTTPException(
                status_code=400, detail="skill_id and utterance_id must be valid UUIDs"
            )

        current_user = extract_user_email_from_jwt(authorization) or "system"

        skill, utterances = await _locking_rows_for_utterance_mutations(
            db, skill_uuid, [utterance_uuid]
        )
        if skill is None:
            raise HTTPException(status_code=404, detail="Skill not found")
        _assert_skill_editable(skill)
        utterance = next(iter(utterances), None)
        if not utterance:
            logger.info(
                "skill_utterance_delete_failed",
                skill_id=skill_id,
                utterance_id=utterance_id,
                reason="not_found",
            )
            raise HTTPException(status_code=404, detail="Utterance not found")

        deleted_text = utterance.utterance_text
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        delete_result = await db.execute(
            delete(SkillUtterance)
            .where(SkillUtterance.skill_id == skill_uuid)
            .where(SkillUtterance.utterance_id == utterance_uuid)
            .where(SkillUtterance.utterance_type == "utterance")
        )
        if delete_result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Utterance not found")

        skill.updated_at = func.now()
        skill.last_updated_by = current_user

        # The deletion and replacement embedding must commit or roll back together.
        utt_rows = await _fetch_utterances(db, skill.skill_id)
        await _generate_and_store_embedding(
            db,
            skill.skill_id,
            skill.skill_name,
            skill.skill_description,
            utterances=[u.utterance_text for u in utt_rows],
            raise_on_error=True,
        )
        response = DeleteUtteranceResponse(
            success=True,
            utterance_id=str(utterance_uuid),
            utterance_text=deleted_text,
            created_by=utterance.created_by,
            created_at=utterance.created_at,
            last_updated_by=utterance.last_updated_by,
            updated_at=utterance.updated_at,
        )
        record_skill_change(
            db,
            skill.skill_id,
            "skill_utterance.delete",
            current_user,
            UTTERANCES_CHANGED,
        )
        await db.commit()

        _audit(
            "skill_utterance.delete",
            actor=current_user,
            target_type="skill_utterance",
            target_id=utterance_id,
            skill_id=skill_id,
            skill_name=skill.skill_name,
            utterance_text=deleted_text,
        )
        return response
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409, detail="Agent is being updated. Retry deletion."
            ) from e
        logger.error(
            "skill_utterance_delete_failed",
            skill_id=skill_id,
            utterance_id=utterance_id,
            error=_safe_log(e),
        )
        raise HTTPException(status_code=500, detail="Failed to delete utterance")


@router.delete(
    "/api/skills/{skill_id}", dependencies=[Depends(_skill_edit_policy)], tags=["skills"]
)
async def delete_skill(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
):
    """Soft-delete a skill."""
    try:
        current_user = extract_user_email_from_jwt(authorization) or "system"
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        # Locked, and held until the commit below: without the lock a concurrent deactivation
        # or replacement could land between the status check and the delete, and the delete
        # would hide the audit record that deactivation promises to keep.
        result = await db.execute(
            select(Skill)
            .where(Skill.skill_id == uuid.UUID(skill_id))
            .where(Skill.deleted_at.is_(None))
            .with_for_update()
        )
        skill = result.scalar_one_or_none()
        if not skill:
            logger.info("skill_delete_failed", skill_id=skill_id, reason="not_found")
            raise HTTPException(status_code=404, detail="Skill not found")
        # A deactivated agent is kept for audit; soft-deleting it would hide that record.
        _raise_if_deactivated(skill)

        skill_name = skill.skill_name
        skill.deleted_at = func.now()
        skill.updated_at = func.now()
        record_skill_change(
            db, skill.skill_id, "skill.delete", current_user, {"deleted": {"from": False, "to": True}}
        )
        await db.commit()

        # Drop any UDP binding so the runtime stops resolving the deleted skill.
        await sync_skill_binding(skill.skill_id, skill.skill_name, None, None, current_user)
        _audit(
            "skill.delete",
            actor=current_user,
            target_type="skill",
            target_id=skill_id,
            skill_name=skill_name,
        )
        return {"success": True, "id": skill_id}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error("skill_delete_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to delete skill: {str(e)}")


# ── deactivation (BTGAI-3776) ────────────────────────────────────────────────
#
# For beta, retiring an Expert Agent is a backend-only, Super Admin action: there is no UI to
# deactivate or restore. Separate routes rather than a PUT status value, because PUT is refused
# for active agents (the ones you most need to retire) and is owner-gated, not admin-gated.

_super_admin_only = require_super_admin()


async def _lock_skill_for_status_change(db: AsyncSession, skill_id: str) -> Skill:
    try:
        parsed = uuid.UUID(skill_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Skill not found")
    skill = (
        await db.execute(
            select(Skill)
            .where(Skill.skill_id == parsed)
            .where(Skill.deleted_at.is_(None))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    return skill


@router.post(
    "/api/skills/{skill_id}/deactivate",
    response_model=SkillResponse,
    tags=["skills"],
)
async def deactivate_skill(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Optional[Principal] = Depends(_skill_edit_policy),
):
    """Mark an Expert Agent Deactivated: read-only, and out of routing, evals and Play.

    The agent is renamed "<name>-deprecated" ("-deprecated-N" when that is taken), freeing its
    name for a replacement; a name that already carries the suffix is kept. Idempotent: an
    already deactivated agent is returned unchanged. Its data, owners and bindings are kept so
    it stays available for reference and audit; reactivate restores it as a draft and keeps the
    "-deprecated" name.
    """
    # Owners may retire their own skill; anyone else needs Super Admin (reactivate stays admin-only).
    principal = await _authorize_owner_change(db, principal, skill_id)
    skill = await _lock_skill_for_status_change(db, skill_id)
    # Plain values, read before any rollback: it expires the row, and reading an expired
    # attribute on an async session raises instead of returning the response.
    previous = skill.status
    previous_name = skill.skill_name
    if _skill_status(skill) == SKILL_STATUS_DEACTIVATED:
        await db.rollback()
        return await get_skill_by_id(skill_id, db)

    new_name = await _retire_skill(db, skill, principal.email, hand_over_name=False)
    moves = []
    if new_name != previous_name and skill.collection_source == CollectionSource.UDP:
        # The binding stores the skill name, so it follows the rename.
        moves = [(_binding_state(skill, new_name), _binding_state(skill, previous_name))]
    record_skill_change(
        db,
        skill.skill_id,
        "skill.deactivate",
        principal.email,
        diff_from_old_new(
            {
                "status": {"old": previous, "new": SKILL_STATUS_DEACTIVATED},
                "skill_name": {"old": previous_name, "new": new_name},
            }
        ),
    )
    await _commit_with_binding_moves(db, moves, principal.email)
    _audit(
        "skill.deactivate",
        actor=principal.email,
        target_type="skill",
        target_id=skill_id,
        skill_name=new_name,
        previous_name=previous_name,
        previous_status=previous,
    )
    return await get_skill_by_id(skill_id, db)


@router.post(
    "/api/skills/{skill_id}/reactivate",
    response_model=SkillResponse,
    tags=["skills"],
)
async def reactivate_skill(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    """Bring a Deactivated Expert Agent back as a draft.

    Always to draft, never straight to its pre-deactivation status: going live again should
    take the normal review path rather than skipping it from a backend call. 409 if the agent
    is not deactivated.
    """
    skill = await _lock_skill_for_status_change(db, skill_id)
    # Read before the rollback: rollback expires the loaded row, and touching an expired
    # attribute on an async session would try to lazy-load and raise instead of the 409.
    status = skill.status
    if _skill_status(skill) != SKILL_STATUS_DEACTIVATED:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_NOT_DEACTIVATED",
                "message": f"Expert Agent is {status}, not deactivated.",
            },
        )
    skill.status = "draft"
    skill.last_updated_by = principal.email
    skill.updated_at = func.now()
    record_skill_change(
        db,
        skill.skill_id,
        "skill.reactivate",
        principal.email,
        {"status": {"from": status, "to": "draft"}},
    )
    await db.commit()
    _audit(
        "skill.reactivate",
        actor=principal.email,
        target_type="skill",
        target_id=skill_id,
        skill_name=skill.skill_name,
    )
    return await get_skill_by_id(skill_id, db)


_MAX_DEPRECATED_NAME_ATTEMPTS = 20
# skill.skill_name is VARCHAR(100) in the database; the suffix helper must stay inside it.
SKILL_NAME_MAX_LENGTH = 100
# Statuses a Super Admin may move to active / back to draft (BTGAI-3999). A deactivated agent
# goes through reactivate first.
_ACTIVATABLE_STATUSES = frozenset({"draft", "pending"})
_DRAFTABLE_STATUSES = frozenset({"active", "pending", "staging"})
# The names clone generates: "<name>-clone" and "<name>-clone-<N>".
_CLONE_SUFFIX_PATTERN = re.compile(rf"^(?P<stem>.+)-{_CLONE_NAME_SUFFIX}(?:-\d+)?$")
# The names retirement generates: "<name>-deprecated" and "<name>-deprecated-<N>".
_DEPRECATED_SUFFIX_PATTERN = re.compile(r"^(?P<stem>.+?)-deprecated(?:-\d+)?$", re.IGNORECASE)


async def _deprecated_name_for(db: AsyncSession, name: str) -> str:
    """"<name>-deprecated", or "<name>-deprecated-N" when that is taken (soft-deleted names count).

    Each candidate is locked before it is checked, and the lock is held to the end of the
    transaction, so the answer cannot go stale before the caller writes the name.

    A name that already carries the suffix is first reduced to its stem, so retiring never
    produces "-deprecated-deprecated". The agent's own current name counts as taken: when it is
    handing that name to its replacement it must move off it, not keep it.

    skill_name is VARCHAR(100), and a valid long name plus the suffix can exceed it, which would
    fail at the flush with a 500. So the SUFFIX is kept whole and the name is shortened to fit:
    the retired agent stays recognisable and the suffix still says what happened to it.
    """
    match = _DEPRECATED_SUFFIX_PATTERN.match(name.strip())
    base = match.group("stem") if match else name
    for attempt in range(1, _MAX_DEPRECATED_NAME_ATTEMPTS + 1):
        suffix = "-deprecated" if attempt == 1 else f"-deprecated-{attempt}"
        stem = base[: SKILL_NAME_MAX_LENGTH - len(suffix)].rstrip("-")
        candidate = f"{stem}{suffix}"
        # Lock the name that will be written, not the one it was derived from: two different
        # long names can be trimmed to the same candidate, and create and rename lock their
        # destination too. Candidates are tried in a fixed order, so concurrent retirements
        # queue on the first one instead of both passing the check.
        await _lock_skill_name(db, candidate)
        if not await _skill_name_exists(db, candidate):
            return candidate
    raise HTTPException(
        status_code=409,
        detail={
            "code": "NO_FREE_DEPRECATED_NAME",
            "message": f"Could not find a free '{base}-deprecated' name for the retired agent.",
        },
    )


async def _retire_skill(
    db: AsyncSession, skill: Skill, actor: str, *, hand_over_name: bool
) -> str:
    """Rename a skill "<name>-deprecated[-N]" and mark it deactivated; returns its new name.

    The one retirement step, shared by Deactivate and by Make active replacing its parent, so
    both leave the same result. Runs in the caller's transaction and flushes, so the old name is
    free for the caller to reuse. The caller owns the commit, the rag binding sync and the audit.

    A standalone deactivation of a name that is already "...-deprecated[-N]" keeps it. When
    `hand_over_name` is set the name is going to a replacement, so it always moves off it.
    The embedding follows the name, best effort: a retired agent is out of routing, and
    retiring must not fail because the embedding model did.
    """
    previous_name = skill.skill_name
    if not hand_over_name and _DEPRECATED_SUFFIX_PATTERN.match(previous_name.strip()):
        new_name = previous_name
    else:
        new_name = await _deprecated_name_for(db, previous_name)

    skill.skill_name = new_name
    skill.status = SKILL_STATUS_DEACTIVATED
    skill.last_updated_by = actor
    skill.updated_at = func.now()
    await db.flush()

    if new_name != previous_name:
        utterance_texts = [u.utterance_text for u in await _fetch_utterances(db, skill.skill_id)]
        # raise_on_error stays False: a failure is logged inside and does not fail the retirement.
        await _generate_and_store_embedding(
            db,
            skill.skill_id,
            new_name,
            skill.skill_description,
            utterances=utterance_texts,
        )
    return new_name


def _without_clone_suffix(name: str) -> str:
    """"sales-clone" and "sales-clone-2" become "sales"; any other name is returned unchanged."""
    match = _CLONE_SUFFIX_PATTERN.match(name.strip())
    return match.group("stem") if match else name


def _status_refusal(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=409, detail={"code": code, "message": message})


def _binding_state(skill: Skill, name: str):
    """What the rag side holds for `skill` under `name`, in the shape sync_skill_binding takes."""
    return (
        skill.skill_id,
        name,
        str(skill.collection_id) if skill.collection_id else None,
        CollectionSource(skill.collection_source) if skill.collection_source else None,
    )


async def _commit_with_binding_moves(db: AsyncSession, moves: list, actor: str) -> None:
    """Sync each rag binding move, then commit Studio's side; undo the rag side on any failure.

    The rag bindings live in a separate database, so they are compensated by hand. Each move is
    (binding state after, binding state before). Any failure past the first sync, in a later
    sync or in the Studio commit, leaves the rag side ahead of Studio: roll back, put back every
    binding that moved newest first, log a restore that fails, and re-raise the original error.
    """
    moved: list = []
    try:
        for after, before in moves:
            await sync_skill_binding(*after, actor)
            moved.append(before)
        await db.commit()
    except Exception:
        await db.rollback()
        for before in reversed(moved):
            try:
                await sync_skill_binding(*before, actor)
            except Exception:
                logger.error(
                    "skill_binding_restore_failed", skill_id=str(before[0]), exc_info=True
                )
        raise


@router.post(
    "/api/skills/{skill_id}/activate",
    response_model=SkillResponse,
    tags=["skills"],
)
async def activate_skill(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    """Make a coworker skill active, in one transaction (BTGAI-3999).

    Allowed from draft or pending; an agent that is already active is returned
    unchanged. A deactivated one must be reactivated first. On success:

    * if it was cloned from an agent that is still active, that parent is replaced: it is renamed
      "<name>-deprecated" and deactivated, the agent takes the parent's original name, and the
      owners of both are kept so nobody loses access to a live agent;
    * otherwise there is nothing to replace, and a "-clone" / "-clone-N" suffix is dropped from
      the name when the shortened name is free;
    * when the name changed, its embedding is rebuilt and a UDP RAG binding follows it.

    The parent's data, utterances, prompt and place in the clone chain are kept, for reference and
    audit. Names are unique, so the parent is renamed before the agent takes its name, inside the
    same transaction. A failure at any step rolls everything back.

    Topics are not regenerated: they are derived from the description, which this does not change.
    """
    try:
        target_id = uuid.UUID(skill_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Skill not found")

    try:
        skill = (
            await db.execute(
                select(Skill)
                .where(Skill.skill_id == target_id)
                .where(Skill.deleted_at.is_(None))
                .with_for_update(nowait=True)
            )
        ).scalar_one_or_none()
        if skill is None:
            raise HTTPException(status_code=404, detail="Skill not found")

        status = _skill_status(skill)
        raw_status = skill.status
        if status == "active":
            await db.rollback()
            return await get_skill_by_id(skill_id, db)
        if status == SKILL_STATUS_DEACTIVATED:
            raise _status_refusal(
                "SKILL_DEACTIVATED",
                "This agent is deactivated; reactivate it before making it active.",
            )
        if status not in _ACTIVATABLE_STATUSES:
            raise _status_refusal(
                "STATUS_NOT_ACTIVATABLE",
                f"A {raw_status} agent cannot be made active.",
            )

        # The parent only matters while it is still live: a missing, draft or already
        # deactivated parent leaves nothing to replace.
        parent = None
        if skill.source_skill_id is not None:
            parent = (
                await db.execute(
                    select(Skill)
                    .where(Skill.skill_id == skill.source_skill_id)
                    .where(Skill.deleted_at.is_(None))
                    .with_for_update(nowait=True)
                )
            ).scalar_one_or_none()
            if parent is not None and _skill_status(parent) != "active":
                parent = None

        actor = principal.email
        previous_name = skill.skill_name
        parent_name = parent.skill_name if parent is not None else None
        parent_deprecated_name = None

        if parent is not None:
            new_name = parent_name
            lock_name = parent_name
        else:
            new_name = previous_name
            lock_name = _without_clone_suffix(previous_name)

        # Serialize concurrent name changes for this name, like create and rename do.
        await db.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(lock_name.strip().lower(), 0)
                )
            )
        )

        if parent is not None:
            # Retire and flush the parent first, so the unique name is free when the agent
            # takes it. Same step as a plain Deactivate.
            parent_deprecated_name = await _retire_skill(
                db, parent, actor, hand_over_name=True
            )
        elif lock_name != previous_name and not await _skill_name_exists(
            db, lock_name, skill.skill_id
        ):
            new_name = lock_name

        renamed = new_name != previous_name
        skill.skill_name = new_name
        skill.status = "active"
        skill.last_updated_by = actor
        skill.updated_at = func.now()
        await db.flush()

        carried_over: List[str] = []
        if parent is not None:
            owners_by_skill = await active_owners_by_entity(
                db, StudioEntityType.Skill, [str(parent.skill_id), str(skill.skill_id)]
            )
            own_emails = {row.email for row in owners_by_skill.get(str(skill.skill_id), [])}
            for row in owners_by_skill.get(str(parent.skill_id), []):
                if row.email in own_emails:
                    continue
                if await grant_entity_owner(
                    db, row.user_id, StudioEntityType.Skill, str(skill.skill_id), principal.user_id
                ):
                    carried_over.append(row.email)

        if renamed:
            utterance_texts = [
                u.utterance_text for u in await _fetch_utterances(db, skill.skill_id)
            ]
            await _generate_and_store_embedding(
                db,
                skill.skill_id,
                skill.skill_name,
                skill.skill_description,
                utterances=utterance_texts,
                raise_on_error=True,
            )

        # The rag bindings live in a separate database, so they are compensated by hand. Each
        # entry is (skill, the name it is bound under now, the name it is bound under after).
        # The parent KEEPS its binding under its new name rather than losing it: reactivating it
        # only flips its status, so a dropped binding would leave a draft whose collection
        # silently resolves to nothing. Ordinary deactivation also leaves the binding in place.
        rag_changes = []
        if parent is not None and CollectionSource.UDP in (
            parent.collection_source,
            skill.collection_source,
        ):
            rag_changes = [(skill, previous_name), (parent, parent_name)]
        elif renamed and skill.collection_source == CollectionSource.UDP:
            rag_changes = [(skill, previous_name)]

        # Plain values, read now: after a rollback the ORM rows are expired, and reading them
        # on an async session would try to lazy-load instead of restoring the binding.
        moves = [
            (_binding_state(bound, bound.skill_name), _binding_state(bound, old_name))
            for bound, old_name in rag_changes
        ]

        activate_changes = diff_from_old_new(
            {
                "status": {"old": status, "new": "active"},
                "skill_name": {"old": previous_name, "new": new_name},
            }
        )
        if parent is not None:
            activate_changes["replaced_skill_id"] = str(parent.skill_id)
        activate_changes.update(owner_diff(carried_over, []))
        record_skill_change(db, skill.skill_id, "skill.activate", actor, activate_changes)
        if parent is not None:
            record_skill_change(
                db,
                parent.skill_id,
                "skill.deactivate",
                actor,
                {
                    **diff_from_old_new(
                        {
                            "status": {"old": "active", "new": SKILL_STATUS_DEACTIVATED},
                            "skill_name": {"old": parent_name, "new": parent_deprecated_name},
                        }
                    ),
                    "replaced_by_skill_id": str(skill.skill_id),
                },
            )

        await _commit_with_binding_moves(db, moves, actor)

        _audit(
            "skill.activate",
            actor=actor,
            target_type="skill",
            target_id=str(skill.skill_id),
            skill_name=skill.skill_name,
            previous_status=status,
            previous_name=previous_name,
            replaced_skill_id=str(parent.skill_id) if parent is not None else None,
            replaced_skill_renamed_to=parent_deprecated_name,
            owners_carried_over=carried_over,
        )
        return await get_skill_by_id(str(skill.skill_id), db)
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409, detail="An agent is being updated. Retry."
            ) from e
        logger.error("skill_activate_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail="Failed to make the skill active")


@router.post(
    "/api/skills/{skill_id}/make-draft",
    response_model=SkillResponse,
    tags=["skills"],
)
async def make_skill_draft(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    """Send a coworker skill back to draft (BTGAI-3999), so it leaves live routing and is editable.

    Allowed from active or pending; an agent that is already a draft is returned
    unchanged. A deactivated one goes through reactivate instead. Only the status changes: the
    name, owners and parent link are left as they are, so making a promoted agent a draft does
    not bring back the agent it replaced.
    """
    skill = await _lock_skill_for_status_change(db, skill_id)
    # Captured before any rollback below: rollback expires the row, and reading an expired
    # attribute on an async session raises instead of letting the intended 409 through.
    status = _skill_status(skill)
    raw_status = skill.status
    if status == "draft":
        await db.rollback()
        return await get_skill_by_id(skill_id, db)
    if status == SKILL_STATUS_DEACTIVATED:
        await db.rollback()
        raise _status_refusal(
            "SKILL_DEACTIVATED",
            "This agent is deactivated; reactivate it to get a draft.",
        )
    if status not in _DRAFTABLE_STATUSES:
        await db.rollback()
        raise _status_refusal(
            "STATUS_NOT_DRAFTABLE", f"A {raw_status} agent cannot be made a draft."
        )

    skill.status = "draft"
    skill.last_updated_by = principal.email
    skill.updated_at = func.now()
    record_skill_change(
        db,
        skill.skill_id,
        "skill.make_draft",
        principal.email,
        {"status": {"from": status, "to": "draft"}},
    )
    await db.commit()
    _audit(
        "skill.make_draft",
        actor=principal.email,
        target_type="skill",
        target_id=skill_id,
        skill_name=skill.skill_name,
        previous_status=status,
    )
    return await get_skill_by_id(skill_id, db)


@router.post(
    "/api/skills/{skill_id}/mark-failed",
    response_model=SkillResponse,
    tags=["skills"],
)
async def mark_skill_failed(
    skill_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin_only),
):
    """Record a failed review outcome for a skill that is in review (pending).

    Failed is terminal: the agent is acted on only by cloning. A skill that is already failed is
    returned unchanged.
    """
    skill = await _lock_skill_for_status_change(db, skill_id)
    status = _skill_status(skill)
    raw_status = skill.status
    if status == "failed":
        await db.rollback()
        return await get_skill_by_id(skill_id, db)
    if status != "pending":
        await db.rollback()
        raise _status_refusal(
            "STATUS_NOT_FAILABLE", f"A {raw_status} agent cannot be marked as failed."
        )

    skill.status = "failed"
    skill.last_updated_by = principal.email
    skill.updated_at = func.now()
    record_skill_change(
        db,
        skill.skill_id,
        "skill.mark_failed",
        principal.email,
        {"status": {"from": status, "to": "failed"}},
    )
    await db.commit()
    _audit(
        "skill.mark_failed",
        actor=principal.email,
        target_type="skill",
        target_id=skill_id,
        skill_name=skill.skill_name,
        previous_status=status,
    )
    return await get_skill_by_id(skill_id, db)


@router.get(
    "/api/skills/{skill_id}/tools",
    tags=["skills"],
    dependencies=[Depends(_skill_read_policy_target)],
)
async def get_skill_tools(skill_id: str, db: AsyncSession = Depends(get_db)):
    """List tools connected to a skill."""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Tool, SkillToolConfig)
            .join(SkillToolConfig, Tool.tool_id == SkillToolConfig.tool_id)
            .where(SkillToolConfig.skill_id == uuid.UUID(skill_id))
            .where(SkillToolConfig.deleted_at.is_(None))
        )
        return [
            {
                "tool_id": str(t[0].tool_id),
                "tool_name": t[0].tool_server_name or str(t[0].tool_id),
                "injected_params": _coerce_injected_params(t[1].injected_params),
            }
            for t in result.fetchall()
        ]
    except Exception as e:
        logger.error("skill_tools_fetch_failed", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to fetch skill tools: {str(e)}")


@router.post(
    "/api/skills/{skill_id}/tools",
    status_code=201,
    dependencies=[Depends(_skill_edit_policy)],
    tags=["skills"],
)
async def add_skill_tool(
    skill_id: str,
    request: AddSkillToolRequest,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
):
    """Connect a tool to a skill (creates or re-activates skill_tool_config row)."""
    try:
        current_user = extract_user_email_from_jwt(authorization) or "system"
        skill_uuid = uuid.UUID(skill_id)
        tool_uuid = uuid.UUID(request.tool_id)
        await _lock_editable_skill(db, skill_uuid)

        # Re-activate if previously soft-deleted
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        existing = await db.execute(
            select(SkillToolConfig).where(
                SkillToolConfig.skill_id == skill_uuid,
                SkillToolConfig.tool_id == tool_uuid,
            )
        )
        row = existing.scalar_one_or_none()
        # Re-posting a tool that is already connected with the same params changes nothing.
        is_noop = (
            row is not None
            and row.deleted_at is None
            and (row.injected_params or {}) == (request.injected_params or {})
        )
        if row:
            row.deleted_at = None
            row.injected_params = request.injected_params or {}
            row.last_updated_by = current_user
        else:
            db.add(
                SkillToolConfig(
                    skill_id=skill_uuid,
                    tool_id=tool_uuid,
                    injected_params=request.injected_params or {},
                    deleted_at=None,
                    created_by=current_user,
                    last_updated_by=current_user,
                )
            )
        if not is_noop:
            # Param names only: injected values can be credentials.
            record_skill_change(
                db,
                skill_uuid,
                "skill_tool.add",
                current_user,
                {
                    "tools": {"added": [request.tool_id], "removed": []},
                    "injected_param_names": sorted(request.injected_params or {}),
                },
            )
        await db.commit()
        # Best-effort: a lookup failure here must not turn a successful tool-connect into a 500.
        try:
            skill_name = (
                await db.execute(select(Skill.skill_name).where(Skill.skill_id == skill_uuid))
            ).scalar_one_or_none()
        except Exception:
            skill_name = None
        _audit(
            "skill_tool.add",
            actor=current_user,
            target_type="skill",
            target_id=skill_id,
            skill_name=skill_name,
            tool_id=request.tool_id,
        )
        return {"success": True, "skill_id": skill_id, "tool_id": request.tool_id}
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409,
                detail="Agent is being updated. Retry tool connection.",
            ) from e
        logger.error(
            "skill_tool_add_failed", skill_id=skill_id, tool_id=request.tool_id, error=_safe_log(e)
        )
        raise HTTPException(status_code=500, detail=f"Failed to add tool: {str(e)}")


@router.delete(
    "/api/skills/{skill_id}/tools/{tool_id}",
    tags=["skills"],
)
async def remove_skill_tool(
    skill_id: str,
    tool_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_skill_edit_policy),
):
    """Disconnect a tool from a skill (soft-delete)."""
    try:
        current_user = principal.email
        skill_uuid = uuid.UUID(skill_id)
        await _lock_editable_skill(db, skill_uuid)
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(SkillToolConfig).where(
                SkillToolConfig.skill_id == skill_uuid,
                SkillToolConfig.tool_id == uuid.UUID(tool_id),
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            logger.info(
                "skill_tool_remove_failed",
                skill_id=skill_id,
                tool_id=tool_id,
                reason="not_found",
                actor=current_user,
            )
            raise HTTPException(status_code=404, detail="Tool not connected to this skill")
        # A repeated DELETE finds the soft-deleted row; it is not a second removal.
        if row.deleted_at is None:
            row.deleted_at = func.now()
            record_skill_change(
                db,
                skill_uuid,
                "skill_tool.remove",
                current_user,
                {"tools": {"added": [], "removed": [tool_id]}},
            )
        await db.commit()
        # Best-effort: a lookup failure here must not turn a successful tool-disconnect into a 500.
        try:
            skill_name = (
                await db.execute(
                    select(Skill.skill_name).where(Skill.skill_id == uuid.UUID(skill_id))
                )
            ).scalar_one_or_none()
        except Exception:
            skill_name = None
        _audit(
            "skill_tool.remove",
            actor=current_user,
            target_type="skill",
            target_id=skill_id,
            skill_name=skill_name,
            tool_id=tool_id,
        )
        return {"success": True}
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        if isinstance(e, DBAPIError) and getattr(e.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                status_code=409,
                detail="Agent is being updated. Retry tool removal.",
            ) from e
        logger.error(
            "skill_tool_remove_failed",
            skill_id=skill_id,
            tool_id=tool_id,
            error=_safe_log(e),
            actor=current_user,
        )
        raise HTTPException(status_code=500, detail=f"Failed to remove tool: {str(e)}")


@router.get(
    "/api/skills/{skill_id}/prompt",
    tags=["skills"],
    dependencies=[Depends(_skill_read_policy_target)],
)
async def get_skill_prompt(skill_id: str, db: AsyncSession = Depends(get_db)):
    """Pull the current prompt content from LangSmith for a skill."""
    try:
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        result = await db.execute(
            select(Skill.system_prompt_name)
            .where(Skill.skill_id == uuid.UUID(skill_id))
            .where(Skill.deleted_at.is_(None))
        )
        # fetchone() returns None when the skill row doesn't exist at all;
        # it returns (None,) when the skill exists but has no prompt name.
        row = result.fetchone()
        if row is None:
            logger.info("skill_prompt_fetch_failed", skill_id=skill_id, reason="not_found")
            raise HTTPException(status_code=404, detail="Skill not found")

        prompt_name: Optional[str] = row[0]
        if not prompt_name:
            logger.info("skill_prompt_fetch_empty", skill_id=skill_id)
            return {"prompt": None, "prompt_name": None}

        content = await _pull_langsmith_prompt(prompt_name)
        logger.info("skill_prompt_fetched", skill_id=skill_id, prompt_name=_safe_log(prompt_name))
        return {"prompt": content, "prompt_name": prompt_name}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("skill_prompt_fetch_error", skill_id=skill_id, error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Failed to fetch prompt: {str(e)}")


@router.post("/api/skills/generate-utterances/stream", tags=["skills"])
async def generate_utterances_stream(request: GenerateUtterancesRequest):
    """Stream utterance generation with extended thinking blocks (SSE)."""
    existing_str = ""
    if request.existing_utterances:
        existing_str = "\n\nAlready have these utterances (do NOT duplicate them):\n" + "\n".join(
            f"- {u}" for u in request.existing_utterances
        )
    doc_str = ""
    if request.document_context:
        doc_str = f"\n\nReference document content:\n{request.document_context[:8000]}"

    prompt = (
        f"Skill name: {request.skill_name}\n"
        f"Skill description: {request.skill_description}\n"
        f"{existing_str}{doc_str}\n\n"
        f"Generate 10 realistic sample utterances for this skill."
    )

    def parse(raw_text: str) -> dict:
        import ast as _ast

        try:
            parsed = json.loads(raw_text.strip())
            if isinstance(parsed, list):
                return {"utterances": [str(u) for u in parsed if u]}
        except Exception:
            pass
        return {"utterances": re.findall(r'"([^"]+)"', raw_text)}

    logger.info("skill_utterances_stream_started", skill_name=_safe_log(request.skill_name))
    return StreamingResponse(
        _bedrock_thinking_stream(prompt, parse, system=UTTERANCE_SYSTEM_PROMPT),
        headers=_SSE_HEADERS,
    )


# ── Streaming endpoint: generate skill system prompt ─────────────────────────


@router.post("/api/skills/generate-prompt/stream", tags=["skills"])
async def generate_skill_prompt_stream(request: GenerateSkillPromptRequest):
    """Stream skill system prompt generation with extended thinking blocks (SSE)."""
    prompt = (
        f"You are an AI assistant helping design enterprise AI skills for a conversational AI platform.\n"
        f"Generate a professional, concise system prompt for a skill with the following details:\n\n"
        f"Skill Name: {request.skill_name}\n"
        f"Description: {request.skill_description}\n\n"
        f"The system prompt should:\n"
        f"- Define the skill's purpose and scope clearly\n"
        f"- Set the appropriate tone (professional, helpful)\n"
        f"- Specify what the skill should and should not do\n"
        f"- Include any relevant guardrails or escalation rules\n"
        f"- Be concise and actionable (100-200 words)\n\n"
        f"Output only the system prompt text, no preamble or explanation."
    )

    def parse(raw_text: str) -> dict:
        return {"prompt": raw_text.strip()}

    logger.info("skill_prompt_stream_started", skill_name=_safe_log(request.skill_name))
    return StreamingResponse(
        _bedrock_thinking_stream(prompt, parse),
        headers=_SSE_HEADERS,
    )


# ── Streaming endpoint: convert legacy escalation (skill-scoped) ──────────────


@router.post(
    "/api/skills/{skill_id}/convert-escalation-rules/stream",
    dependencies=[Depends(_skill_edit_policy)],
    tags=["skills"],
)
async def convert_escalation_rules_stream(skill_id: str, request: ConvertEscalationRulesRequest):
    """Stream escalation rule conversion with extended thinking (SSE)."""
    topics_json = json.dumps(request.blocked_topics, indent=2) if request.blocked_topics else "[]"
    description_text = request.description.strip() if request.description else "(none)"

    prompt = f"""You are converting old guardrail configuration to a structured escalation rules format.

Old blocked topics (things the agent must not discuss):
{topics_json}

Old escalation description (free-text — when/how to escalate):
{description_text}

Convert these into a JSON array of escalation rules using ONLY this schema:
[
  {{
    "name": "<snake_case_identifier>",
    "type": "escalation_message",
    "topics": ["<trigger phrase 1>", ...],
    "message": "<response to send to user>"
  }}
]

Rules:
- Each distinct escalation scenario or blocked topic becomes its own rule object.
- Use type "escalation_message" only — never invent tool_ids.
- For blocked topics, write a polite refusal message in the "message" field.
- For escalation description text with multiple scenarios, extract each as a separate rule.
- "name" must be a short snake_case identifier (e.g. "salary_negotiations").
- "topics" should be short trigger phrases (2-5 words each), not full sentences.
- Return ONLY the JSON array, no explanation or markdown."""

    def parse(raw_text: str) -> dict:
        try:
            return {"rules": _parse_json_array(raw_text)}
        except Exception:
            return {"rules": []}

    logger.info("skill_escalation_rules_convert_stream_started", skill_id=skill_id)
    return StreamingResponse(
        _bedrock_thinking_stream(prompt, parse),
        headers=_SSE_HEADERS,
    )


# ── Streaming endpoint: convert escalation from description (standalone) ──────


@router.post("/api/expert-agents/convert-escalation-rules/stream", tags=["agents"])
async def convert_escalation_rules_from_description_stream(
    request: ConvertEscalationRulesFromDescriptionRequest,
):
    """Standalone streaming version — used by the create form (no skill_id)."""
    description_text = request.description.strip() or "(none)"

    prompt = f"""You are converting a plain-English description of escalation scenarios into a structured JSON format.

Description:
{description_text}

Convert this into a JSON array of escalation rules using ONLY this schema:
[
  {{
    "name": "<snake_case_identifier>",
    "type": "escalation_message",
    "topics": ["<trigger phrase 1>", ...],
    "message": "<response to send to user>"
  }}
]

Rules:
- Each distinct escalation scenario becomes its own rule object.
- Use type "escalation_message" only — never invent tool_ids.
- "name" must be a short snake_case identifier (e.g. "salary_negotiations").
- "topics" should be short trigger phrases (2-5 words each), not full sentences.
- Write a clear, polite message the agent should send to the user.
- Return ONLY the JSON array, no explanation or markdown."""

    def parse(raw_text: str) -> dict:
        try:
            return {"rules": _parse_json_array(raw_text)}
        except Exception:
            return {"rules": []}

    logger.info("skill_escalation_rules_convert_description_stream_started")
    return StreamingResponse(
        _bedrock_thinking_stream(prompt, parse),
        headers=_SSE_HEADERS,
    )


# ─────────────────────────────────────────────────────────────────────────────
