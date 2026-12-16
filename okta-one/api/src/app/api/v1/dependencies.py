"""FastAPI dependencies for the v1 API.

Use these with ``Depends()`` in route handlers to get access to
shared services, the current session, etc.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from fastapi import Request

from app.core.config import Settings, get_settings

if TYPE_CHECKING:
    from app.connectors.registry import ConnectorRegistry
    from app.middleware.auth_adapters.base import AuthContext
    from app.services.auth_store import AuthStore
    from app.services.feedback_repository import FeedbackRepository
    from app.services.hitl_thread_lock import HitlThreadLock
    from app.services.langgraph_client import LangGraphClient
    from app.services.okta_auth import OktaAuth
    from app.services.okta_agent_delegation import OktaAgentDelegation


# ── Settings ──────────────────────────────────────────────────────────────


def get_settings_dep() -> Settings:
    """Return the application settings (cached singleton)."""
    return get_settings()


# ── Services from app state ───────────────────────────────────────────────


def get_okta_auth(request: Request) -> OktaAuth:
    """Return the OktaAuth service."""
    return request.app.state.okta_auth  # type: ignore[no-any-return]


def get_auth_store(request: Request) -> AuthStore:
    """Return the centralized auth storage root."""
    return request.app.state.auth_store  # type: ignore[no-any-return]


def get_okta_agent_delegation(request: Request) -> OktaAgentDelegation:
    """Return the Okta AI Agent Directory delegation service."""
    return request.app.state.okta_agent_delegation  # type: ignore[no-any-return]

def get_hitl_thread_lock(request: Request) -> HitlThreadLock:
    """Return the per-thread HITL stream-processing mutex."""
    return request.app.state.hitl_thread_lock  # type: ignore[no-any-return]


def get_registry(request: Request) -> ConnectorRegistry:
    """Return the ConnectorRegistry."""
    return request.app.state.registry  # type: ignore[no-any-return]


def get_feedback_repo(request: Request) -> Optional["FeedbackRepository"]:
    """Return the FeedbackRepository, or None if feedback DB is disabled."""
    return getattr(request.app.state, "feedback_repo", None)  # type: ignore[no-any-return]


# ── Session ───────────────────────────────────────────────────────────────


def get_auth_context(request: Request) -> AuthContext:
    """Return the normalized authenticated caller context."""
    return request.state.auth_context  # type: ignore[no-any-return]


def get_session(request: Request) -> dict[str, Any]:
    """Return the authenticated session compatibility view.

    Only available on protected routes (after ``AuthMiddleware`` runs).
    """
    auth_context = request.state.auth_context
    return auth_context.session  # type: ignore[no-any-return]
