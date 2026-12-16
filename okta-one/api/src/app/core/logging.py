from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from asgi_correlation_id import correlation_id as _correlation_id
from observability import (
    bind_context,
    clear_context,
    configure_logging as _shared_configure_logging,
)
from observability.client_context import (
    CLIENT_HEADER,
    TRAFFIC_HEADER,
    normalize_client,
    normalize_traffic,
)

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

    from app.core.config import Settings


_CLIENT_HEADER_KEY = CLIENT_HEADER.lower().encode("latin-1")
_TRAFFIC_HEADER_KEY = TRAFFIC_HEADER.lower().encode("latin-1")
# Longest registered value is well under this; anything longer cannot match the
# registry and is cut before decoding so an oversized header costs nothing.
_MAX_TAG_HEADER_BYTES = 64

# Endpoints whose traffic type is fixed by what they are, whatever the caller's
# header says. Applied here, before auth runs, so every log line of the request
# carries it, including a 401 on the endpoint.
_ENDPOINT_TRAFFIC_TYPE = {
    "/api/v1/langgraph/threads/runs/eval": "eval_runs",
}


def _read_tag_headers(scope: Scope) -> tuple[str, str]:
    """Return the normalized ``(client, traffic_type)`` for a request.

    Values outside the registry (or absent) collapse to the defaults, so the
    raw header value is never logged. An endpoint listed in
    ``_ENDPOINT_TRAFFIC_TYPE`` overrides the header's traffic type. The tags are
    advisory only.
    """
    raw_client: str | None = None
    raw_traffic: str | None = None
    for name, value in scope.get("headers") or []:
        if name == _CLIENT_HEADER_KEY and raw_client is None:
            raw_client = value[:_MAX_TAG_HEADER_BYTES].decode("latin-1", errors="replace").strip()
        elif name == _TRAFFIC_HEADER_KEY and raw_traffic is None:
            raw_traffic = value[:_MAX_TAG_HEADER_BYTES].decode("latin-1", errors="replace").strip()
    endpoint_traffic = _ENDPOINT_TRAFFIC_TYPE.get(scope.get("path", "").rstrip("/"))
    return normalize_client(raw_client), endpoint_traffic or normalize_traffic(raw_traffic)


class RequestContextMiddleware:
    """Clears and rebinds structlog contextvars on every HTTP request.

    Must sit inside ``CorrelationIdMiddleware`` in the middleware stack so
    the correlation ID is already populated when we read it.

    Fixes two issues:
    1. Binds ``request_id`` (from asgi_correlation_id) into every log line.
    2. Clears stale contextvars from the previous request so they cannot
       leak into the current one (critical in async environments).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            clear_context()
            client, traffic_type = _read_tag_headers(scope)
            bind_context(
                request_id=_correlation_id.get(""),
                method=scope.get("method", ""),
                path=scope.get("path", ""),
                client=client,
                traffic_type=traffic_type,
            )
        await self.app(scope, receive, send)


def configure_logging(settings: Settings) -> None:
    """Configure structured logging via the shared observability package.

    Call once at application startup (inside the lifespan context).
    Delegates to ``observability.configure_logging()`` which sets up
    structlog, DiagnosticBufferHandler, noisy-logger silencing, etc.
    """
    _shared_configure_logging(
        service_name=settings.app_name,
        environment=settings.environment,
        product="okta-one",
        emf_namespace="OktaOne/API",
        log_json=settings.log_json,
        log_level=settings.log_level,
    )
    # Uvicorn registers its own handlers with propagate=False before the app
    # lifespan runs.  Clear those handlers and restore propagation so all
    # uvicorn records flow through the root logger's structlog JSON pipeline.
    for _name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        _uv = logging.getLogger(_name)
        _uv.handlers.clear()
        _uv.propagate = True
