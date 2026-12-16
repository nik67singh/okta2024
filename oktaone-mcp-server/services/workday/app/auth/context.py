"""Request-scoped context + caller-resolution helper.

The `request_auth` ContextVar carries inbound auth data set by
`InboundAuthMiddleware`. `resolve_caller()` derives (employee_id, email)
from the Okta JWT for tools to use as the operating worker.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from app.services import WorkdayClient

logger = structlog.get_logger(__name__)


@dataclass
class RequestAuth:
    app_token: str
    okta_token: str
    # Optional Employee_ID override — populated by DevAuthMiddleware (auth
    # disabled) from the X-Employee-ID header. Never set by InboundAuthMiddleware
    # (auth enabled), so impersonation is impossible in production.
    employee_id_override: str | None = None


request_auth: ContextVar[RequestAuth | None] = ContextVar("request_auth", default=None)


def resolve_caller(client: WorkdayClient) -> tuple[str, str]:
    """Return (employee_id, email) for the current call.

    Resolution priority:
      1. employee_id_override — set by DevAuthMiddleware (dev only).
      2. employeeNumber JWT claim — preferred production path.
      3. Workday lookup — /workers/me -> staffing /workers/{wid} if the claim
         is absent, resolving the caller from the inbound X-App-Token.

    Raises ValueError if identity cannot be resolved at any step.
    """
    ctx = request_auth.get()
    if not (ctx and ctx.okta_token):
        raise ValueError(
            "No authentication context. Tool calls must arrive over HTTP "
            "with a validated Okta JWT (this MCP no longer supports stdio mode)."
        )

    # Lazy import — keep jose off the import path until first request.
    from jose import jwt

    try:
        claims = jwt.get_unverified_claims(ctx.okta_token)
    except Exception as e:
        raise ValueError(f"Cannot extract claims from JWT: {e}")

    email = claims.get("sub")
    if not email:
        raise ValueError("JWT missing 'sub' claim")

    employee_id = (
        ctx.employee_id_override
        or claims.get("employeeNumber")
        or client.get_current_employee_id(email)
    )

    if not employee_id:
        raise ValueError(
            f"Cannot resolve Employee_ID for {email}: no employeeNumber claim "
            "and the Workday staffing lookup returned empty."
        )

    return employee_id, email
