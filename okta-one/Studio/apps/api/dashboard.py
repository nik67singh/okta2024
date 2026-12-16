"""Builder dashboard overview counts."""

from collections import Counter
from typing import Dict, List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import Float, bindparam, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import EvalJob, Skill, Tool, get_db
from database import studio_role_assignment as sra
from enums import StudioEntityType, ToolStatus
from middleware.rbac import (
    Principal,
    require_authenticated,
)
from observability import get_logger
from rag.database import get_rag_db
from rag.models import DataSourceConfig
from skills.status import SkillStatus

logger = get_logger(__name__)
_authenticated = require_authenticated()
router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
SectionName = Literal[
    "coworkerSkills",
    "dataSources",
    "experiments",
    "tools",
]


class StatusSummary(BaseModel):
    total: int = 0
    statuses: Dict[str, int] = Field(default_factory=dict)
    error: Optional[str] = None


class DashboardOverview(BaseModel):
    coworkerSkills: Optional[StatusSummary] = None
    dataSources: Optional[StatusSummary] = None
    experiments: Optional[StatusSummary] = None
    tools: Optional[StatusSummary] = None


def _summary(statuses: list[str], mapping: Dict[str, str], labels: list[str]) -> StatusSummary:
    return _summary_from_counts(Counter(statuses), mapping, labels)


def _summary_from_counts(
    status_counts: Dict[str, int], mapping: Dict[str, str], labels: list[str]
) -> StatusSummary:
    counts: Counter = Counter()
    for status, count in status_counts.items():
        if status:
            counts[mapping.get(status.lower())] += count
    values = {label: counts.get(label, 0) for label in labels}
    return StatusSummary(total=sum(values.values()), statuses=values)


def _owned_skills_query(query, principal: Principal):
    """Scope a Skill query to the actor's live owner grants."""
    return query.join(sra, sra.c.entity_id == Skill.skill_id).where(
        sra.c.user_id == bindparam("dashboard_owner_user_id", principal.user_id),
        sra.c.role == "owner",
        sra.c.entity_type == StudioEntityType.Skill,
        sra.c.revoked_at.is_(None),
    )


async def _owned_data_source_ids(db: AsyncSession, principal: Principal) -> List[UUID]:
    """Return the actor's live UDP data-source owner grants."""
    rows = await db.execute(
        select(sra.c.entity_id).where(
            sra.c.user_id == bindparam("dashboard_data_source_user_id", principal.user_id),
            sra.c.role == "owner",
            sra.c.entity_type == StudioEntityType.UdpDataSource,
            sra.c.revoked_at.is_(None),
        )
    )
    return [row[0] for row in rows.all()]


async def _skills(db: AsyncSession, principal: Principal) -> StatusSummary:
    query = select(Skill.status, func.count(Skill.skill_id)).where(Skill.deleted_at.is_(None))
    query = _owned_skills_query(query, principal)
    rows = (await db.execute(query.group_by(Skill.status))).all()
    return _summary_from_counts(
        dict(rows),
        {
            SkillStatus.Draft.value: "Draft",
            SkillStatus.Staging.value: "Staging",
            SkillStatus.Pending.value: "Pending",
            SkillStatus.Active.value: "Active",
            SkillStatus.Failed.value: "Failed",
            SkillStatus.Deactivated.value: "Deactivated",
        },
        ["Draft", "Staging", "Pending", "Active", "Failed", "Deactivated"],
    )


async def _data_sources(
    db: Optional[AsyncSession], studio_db: AsyncSession, principal: Principal
) -> StatusSummary:
    if db is None:
        raise RuntimeError("Data sources are unavailable")
    owned_ids = await _owned_data_source_ids(studio_db, principal)
    query = select(DataSourceConfig.status, func.count(DataSourceConfig.id))
    params = {}
    if owned_ids is not None:
        query = query.where(
            DataSourceConfig.id.in_(
                bindparam("dashboard_data_source_ids", expanding=True)
            )
        )
        params["dashboard_data_source_ids"] = owned_ids
    rows = (await db.execute(query.group_by(DataSourceConfig.status), params)).all()
    return _summary_from_counts(
        dict(rows),
        {
            "active": "Active",
            "ready": "Active",
            "approved": "Pending",
            "pending_review": "Pending",
            "pending": "Pending",
            "draft": "Draft",
            "rejected": "Failed",
            "failed": "Failed",
        },
        ["Active", "Pending", "Draft", "Failed"],
    )


async def _experiments(db: AsyncSession, principal: Principal) -> StatusSummary:
    latest = (
        select(
            EvalJob.status,
            EvalJob.total,
            EvalJob.correct,
            EvalJob.avg_correctness,
            EvalJob.avg_hallucination,
            func.row_number()
            .over(partition_by=EvalJob.dataset_id, order_by=EvalJob.created_at.desc())
            .label("position"),
        )
        .where(
            EvalJob.dataset_id != "",
            EvalJob.created_by
            == bindparam("dashboard_experiment_creator", principal.email),
        )
        .subquery()
    )
    routing_accuracy = cast(latest.c.correct, Float) / func.nullif(latest.c.total, 0)
    scored = (
        (latest.c.status == "completed")
        & (latest.c.total > 0)
        & routing_accuracy.between(0, 1)
        & latest.c.avg_correctness.between(0, 1)
        & latest.c.avg_hallucination.between(0, 1)
    )
    passed = (
        scored
        & (routing_accuracy >= 0.8)
        & (latest.c.avg_correctness >= 0.8)
        & (latest.c.avg_hallucination > 0.8)
    )
    failed = scored & ~passed
    outcome = case((passed, "Passed"), (failed, "Failed"))
    rows = (
        await db.execute(
            select(outcome.label("outcome"), func.count())
            .where(
                latest.c.position == 1,
                outcome.is_not(None),
            )
            .group_by(outcome)
        )
    ).all()
    return _summary_from_counts(
        dict(rows), {"passed": "Passed", "failed": "Failed"}, ["Passed", "Failed"]
    )


async def _tools(db: AsyncSession) -> StatusSummary:
    rows = (
        await db.execute(
            select(Tool.status, func.count(Tool.tool_id))
            .where(Tool.deleted_at.is_(None))
            .group_by(Tool.status)
        )
    ).all()
    return _summary_from_counts(
        dict(rows),
        {
            ToolStatus.Active.value: "Active",
            ToolStatus.Pending.value: "Pending",
            ToolStatus.Disabled.value: "Disabled",
        },
        ["Active", "Pending", "Disabled"],
    )


@router.get("/overview", response_model=DashboardOverview)
async def get_dashboard_overview(
    section: Optional[SectionName] = Query(None),
    principal: Principal = Depends(_authenticated),
    db: AsyncSession = Depends(get_db),
    rag_db: Optional[AsyncSession] = Depends(get_rag_db),
) -> DashboardOverview:
    loaders = {
        "coworkerSkills": lambda: _skills(db, principal),
        "dataSources": lambda: _data_sources(rag_db, db, principal),
        "experiments": lambda: _experiments(db, principal),
        "tools": lambda: _tools(db),
    }
    requested: List[SectionName] = (
        [section] if section else ["coworkerSkills", "dataSources", "experiments", "tools"]
    )
    result = DashboardOverview()

    async def load(name: SectionName) -> None:
        try:
            setattr(result, name, await loaders[name]())
        except Exception as error:
            # A failed SQL statement leaves its session transaction unusable until rollback.
            # Reset both read-only sessions so one card failure cannot poison later cards.
            for session in (db, rag_db):
                if session is not None:
                    try:
                        await session.rollback()
                    except Exception:
                        logger.exception(
                            "dashboard_overview_session_rollback_failed",
                            section=name,
                            actor=principal.email,
                        )
            logger.exception(
                "dashboard_overview_section_failed",
                section=name,
                actor=principal.email,
                error_type=type(error).__name__,
            )
            setattr(result, name, StatusSummary(error="Unable to load this status."))

    for name in requested:
        await load(name)
    return result
