"""Backend-owned routing for the restricted Reviewer/SME chat."""

from collections.abc import AsyncIterator
from typing import Optional
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import LANGGRAPH_EVAL_URL
from database import Skill, get_db
from enums import StudioRbacAction, StudioRbacResource
from middleware.rbac import Principal, require_policy
from observability import get_logger


logger = get_logger("reviewer_chat")

_chat_use_policy = require_policy(StudioRbacResource.Chat, StudioRbacAction.Use)

router = APIRouter(
    prefix="/api/reviewer-chat",
    tags=["reviewer-chat"],
    dependencies=[Depends(_chat_use_policy)],
)


class ReviewerThreadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=20_000)

    @field_validator("prompt")
    @classmethod
    def trim_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("prompt must not be empty")
        return value


class ReviewerRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(max_length=20_000)
    form_values: Optional[dict[str, str]] = None


class ReviewerThreadResponse(BaseModel):
    thread_id: uuid.UUID


def _reviewer_allowed(principal: Principal) -> bool:
    """Allow a real reviewer or a local/dev Skill SME assumption."""
    return principal.is_reviewer or principal.assumed_role == "skill_sme"


async def _eligible_skill_ids(db: AsyncSession) -> list[str]:
    """Resolve the current SME routing pool from Studio's lifecycle data.

    Active and staging skills are testable. If a staging clone is present, its
    active source is removed so two versions of the same skill do not compete.
    """
    result = await db.execute(
        select(Skill.skill_id, Skill.status, Skill.source_skill_id)
        .where(
            Skill.deleted_at.is_(None),
            Skill.status.in_(("active", "staging")),
        )
        .order_by(Skill.skill_id)
    )
    rows = result.all()
    superseded_sources = {
        uuid.UUID(str(source_skill_id))
        for _, status, source_skill_id in rows
        if status == "staging" and source_skill_id is not None
    }
    return [
        str(skill_id)
        for skill_id, _, _ in rows
        if uuid.UUID(str(skill_id)) not in superseded_sources
    ]


def _okta_one_url(version: str, path: str) -> str:
    base = (LANGGRAPH_EVAL_URL or "").rstrip("/")
    if base.endswith("/api"):
        base = base[:-4]
    return f"{base}/api/{version}/langgraph/{path.lstrip('/')}"


def _okta_one_headers(request: Request, *, accept: str) -> dict[str, str]:
    session = request.cookies.get("okta1_session")
    if not session:
        raise HTTPException(
            status_code=428,
            detail="Connect Okta One Agents before using Reviewer chat.",
        )
    return {
        "Accept": accept,
        "Content-Type": "application/json",
        "Cookie": f"okta1_session={session}",
        "X-Okta-One-Client": "studio-api",
        "X-Okta-One-Traffic": "organic_testers",
    }


def _require_reviewer(principal: Principal) -> None:
    if not _reviewer_allowed(principal):
        raise HTTPException(status_code=403, detail="Reviewer access is required.")


async def _routing_pool(db: AsyncSession) -> list[str]:
    skill_ids = await _eligible_skill_ids(db)
    if not skill_ids:
        raise HTTPException(
            status_code=409,
            detail="No active or staging coworker skills are available for testing.",
        )
    return skill_ids


def _safe_json(response: httpx.Response) -> dict:
    try:
        payload = response.json()
        return payload if isinstance(payload, dict) else {"detail": "Okta One request failed."}
    except ValueError:
        return {"detail": "Okta One request failed."}


@router.post("/threads", response_model=ReviewerThreadResponse)
async def create_reviewer_thread(
    body: ReviewerThreadRequest,
    request: Request,
    principal: Principal = Depends(_chat_use_policy),
    db: AsyncSession = Depends(get_db),
):
    _require_reviewer(principal)
    if not LANGGRAPH_EVAL_URL:
        raise HTTPException(status_code=503, detail="Okta One is not configured.")

    skill_ids = await _routing_pool(db)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                _okta_one_url("v1", "threads"),
                headers=_okta_one_headers(request, accept="application/json"),
                json={"prompt": body.prompt, "pinned_skill_ids": skill_ids},
            )
    except httpx.RequestError as exc:
        logger.warning("reviewer_chat_create_unreachable", error_type=type(exc).__name__)
        raise HTTPException(status_code=502, detail="Okta One is unavailable.") from exc

    if response.is_error:
        return JSONResponse(content=_safe_json(response), status_code=response.status_code)
    logger.info("reviewer_chat_thread_created", skill_count=len(skill_ids))
    try:
        return ReviewerThreadResponse.model_validate(response.json())
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=502, detail="Okta One returned an invalid response."
        ) from exc


@router.post("/threads/{thread_id}/runs/stream")
async def stream_reviewer_run(
    thread_id: uuid.UUID,
    body: ReviewerRunRequest,
    request: Request,
    principal: Principal = Depends(_chat_use_policy),
    db: AsyncSession = Depends(get_db),
):
    _require_reviewer(principal)
    if not LANGGRAPH_EVAL_URL:
        raise HTTPException(status_code=503, detail="Okta One is not configured.")

    skill_ids = await _routing_pool(db)
    client = httpx.AsyncClient(timeout=120)
    try:
        upstream_request = client.build_request(
            "POST",
            _okta_one_url("v2", f"threads/{thread_id}/runs/stream"),
            headers=_okta_one_headers(request, accept="text/event-stream"),
            json={
                "message": body.message,
                "pinned_skill_ids": skill_ids,
                **({"form_values": body.form_values} if body.form_values is not None else {}),
            },
        )
        response = await client.send(upstream_request, stream=True)
    except httpx.RequestError as exc:
        await client.aclose()
        logger.warning("reviewer_chat_stream_unreachable", error_type=type(exc).__name__)
        raise HTTPException(status_code=502, detail="Okta One is unavailable.") from exc

    if response.is_error:
        await response.aread()
        payload = _safe_json(response)
        status_code = response.status_code
        await response.aclose()
        await client.aclose()
        return JSONResponse(content=payload, status_code=status_code)

    async def relay() -> AsyncIterator[bytes]:
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    logger.info("reviewer_chat_run_started", skill_count=len(skill_ids))
    return StreamingResponse(
        relay(),
        status_code=response.status_code,
        media_type=response.headers.get("content-type", "text/event-stream"),
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
