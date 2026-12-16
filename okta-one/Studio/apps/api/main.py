import os
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import get_db, Skill, SkillCategory, SkillUtterance, SkillToolConfig
from config import (
    API_HOST,
    API_PORT,
    CORS_ORIGINS,
    DEBUG,
    validate_authentication_configuration,
)
from logging_setup import route_uvicorn_logs_through_root
from observability import configure_logging, get_logger
# Swagger/OpenAPI presentation only — the Authorize button, route grouping and tag docs. Safe
# to import at module scope: openapi_docs imports nothing from main, so there is no cycle.
from openapi_docs import API_DESCRIPTION, TAG_METADATA, configure_openapi

# Configure logging
if DEBUG:
    configure_logging(
        product="okta-one-studio",
        emf_namespace="OktaOne/StudioApi",
        log_json=False,
        log_level="INFO",
    )
else:
    configure_logging(
        product="okta-one-studio",
        emf_namespace="OktaOne/StudioApi",
    )
route_uvicorn_logs_through_root()
logger = get_logger("studio_api.main")


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")


_ALLOWED_URL_SCHEMES = ("http", "https")


def _reject_unsafe_url(value: Optional[str]) -> Optional[str]:
    """Reject URLs using a dangerous scheme (e.g. ``javascript:``, ``data:``).

    Stored URL fields are later rendered as clickable links in Studio, so a
    ``javascript:`` URL persisted here becomes a stored-XSS vector. Only
    ``http``/``https`` are allowed. ``None``/empty means "not provided" and is
    passed through untouched.
    """
    if not value or not value.strip():
        return value
    if urlparse(value.strip()).scheme.lower() not in _ALLOWED_URL_SCHEMES:
        raise ValueError("URL must use the http:// or https:// scheme")
    return value


app = FastAPI(
    title="AI Studio API",
    version="1.0.0",
    description=API_DESCRIPTION,
    openapi_tags=TAG_METADATA,
    # The API documents well over a hundred operations, which the Swagger defaults render
    # fully expanded and unnavigable. Collapsed groups plus a filter box are what make the
    # page readable; persistAuthorization keeps the pasted token across reloads.
    swagger_ui_parameters={
        "docExpansion": "none",
        "persistAuthorization": True,
        "filter": True,
        "tryItOutEnabled": True,
        "defaultModelsExpandDepth": 1,
    },
)

from exception_handlers import add_exception_handlers
from middleware.metrics import MetricsMiddleware
from middleware.request_context import RequestContextMiddleware
add_exception_handlers(app)

# Each add_middleware wraps the previous ones, so the last added runs first. Order, outermost
# first: CORS (preflight never reaches the rest), request context (so the metrics and every
# log line below it carry request_id), then metrics.
app.add_middleware(MetricsMiddleware)
app.add_middleware(RequestContextMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _validate_authentication_configuration():
    validate_authentication_configuration()

# BTGAI-3366: every pod looks for eval runs whose worker is gone (a pod replaced mid-run) and closes
# them, so a run never sits at "running" with nothing behind it.
@app.on_event("startup")
async def _start_eval_sweeper():
    import asyncio
    import eval_lifecycle

    app.state.eval_sweeper = asyncio.create_task(eval_lifecycle.sweep_forever())

    # The queue consumer and its stall sweeper run only when the queue pipeline is on (EVAL_QUEUE_ENABLED
    # with its queue, bucket and key set). Runs already queued keep finishing if the flag goes off later
    # only while some pod still has it on.
    import eval_queue
    import eval_queue_worker

    app.state.eval_queue_tasks = []
    if eval_queue.is_enabled():
        app.state.eval_queue_tasks = [
            asyncio.create_task(eval_queue_worker.consume_forever()),
            asyncio.create_task(eval_queue_worker.sweep_forever()),
        ]


@app.on_event("shutdown")
async def _stop_eval_sweeper():
    # Stop receiving; work in flight is abandoned and its messages reappear for another pod.
    for task in [getattr(app.state, "eval_sweeper", None), *getattr(app.state, "eval_queue_tasks", [])]:
        if task is not None:
            task.cancel()


# ──────────────────────────────────────────────────────────────────────────────
# Auto-create eval_jobs/studio_datasets tables on startup (idempotent)
#
# Defensive no-op for local/first-boot, not the source of truth — the new
# eval_jobs columns (name, created_by, rerun_of) added alongside
# `studio_datasets` in BTGAI-3313 are NOT covered here, since create_all only
# creates missing TABLES, never adds columns to an existing one (SQLAlchemy
# limitation). Those land via the Alembic migration under
# db/migrations/versions/ instead.
# ──────────────────────────────────────────────────────────────────────────────
from database import engine as _db_engine, EvalJob as _EvalJob, StudioDataset as _StudioDataset

@app.on_event("startup")
async def _create_eval_tables():
    from database import Base
    async with _db_engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all, tables=[_EvalJob.__table__, _StudioDataset.__table__]
        )


# ──────────────────────────────────────────────────────────────────────────────
# BTGAI-3248: fail startup if enums.py's studio_rbac_* mirrors have drifted from
# the live Postgres types require_policy()/get_policy() compare against.
# ──────────────────────────────────────────────────────────────────────────────
@app.on_event("startup")
async def _verify_rbac_enums():
    from database import AsyncSessionLocal
    from middleware.rbac import verify_rbac_enums_match_db

    async with AsyncSessionLocal() as db:
        await verify_rbac_enums_match_db(db)



# ──────────────────────────────────────────────────────────────────────────────
# Health / infra routes (extracted to health.py)
# ──────────────────────────────────────────────────────────────────────────────
from health import router as health_router
app.include_router(health_router)

# ──────────────────────────────────────────────────────────────────────────────
# Tools routes (extracted to tools.py)
# ──────────────────────────────────────────────────────────────────────────────
from tools import router as tools_router
app.include_router(tools_router)

# ──────────────────────────────────────────────────────────────────────────────
# Collections routes (extracted to document_collections.py)
# ──────────────────────────────────────────────────────────────────────────────
from document_collections import router as collections_router
app.include_router(collections_router)

# ──────────────────────────────────────────────────────────────────────────────
# Skills routes (extracted to skills/routes.py)
# ──────────────────────────────────────────────────────────────────────────────
from skills.routes import router as skills_router
app.include_router(skills_router)

# Digital Coworkers are backed by skill_category but have their own admin/read contract.
from digital_coworkers import router as digital_coworkers_router
app.include_router(digital_coworkers_router)

# ──────────────────────────────────────────────────────────────────────────────
# LangGraph config/proxy routes (extracted to langgraph_config.py)
# ──────────────────────────────────────────────────────────────────────────────
from langgraph_config import router as langgraph_config_router
app.include_router(langgraph_config_router)

# ──────────────────────────────────────────────────────────────────────────────
# RAG admin passthrough routes (extracted to rag_admin.py)
# ──────────────────────────────────────────────────────────────────────────────
from rag_admin import public_router as rag_admin_public_router, router as rag_admin_router
app.include_router(rag_admin_router)
app.include_router(rag_admin_public_router)

# ──────────────────────────────────────────────────────────────────────────────
# Eval routes (extracted to eval_routes.py)
# ──────────────────────────────────────────────────────────────────────────────
from eval_routes import router as eval_router
app.include_router(eval_router)

# ──────────────────────────────────────────────────────────────────────────────
# RAG routes (independent module backed by the RAG Postgres DB)
# ──────────────────────────────────────────────────────────────────────────────
from rag.routes import router as rag_router
app.include_router(rag_router)

# ──────────────────────────────────────────────────────────────────────────────
# User routes (Studio identity provisioning — POST /api/users/sync; Okta
# people-directory lookup — GET /api/users/search)
# ──────────────────────────────────────────────────────────────────────────────
from user_routes import router as user_router
app.include_router(user_router)

# ──────────────────────────────────────────────────────────────────────────────
# RBAC routes (Super Admin management — /api/rbac/*)
# ──────────────────────────────────────────────────────────────────────────────
from rbac_routes import router as rbac_router
app.include_router(rbac_router)

# Reviewer chat keeps lifecycle-based routing decisions on the trusted server.
from reviewer_chat_routes import router as reviewer_chat_router
app.include_router(reviewer_chat_router)

# Builder dashboard status overview.
from dashboard import router as dashboard_router
app.include_router(dashboard_router)

# ──────────────────────────────────────────────────────────────────────────────
# OpenAPI presentation (openapi_docs.py) — the /docs Authorize button and grouping.
#
# MUST stay below every include_router above: it tags routes by walking app.routes, so a
# router registered after this call would land in the untagged `misc` group.
# tests/test_openapi_docs.py asserts that group is empty, which is what catches that.
# ──────────────────────────────────────────────────────────────────────────────
configure_openapi(app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=API_HOST, port=API_PORT)
