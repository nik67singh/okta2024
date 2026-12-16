"""ASGI middleware that emits CloudWatch EMF metrics for every HTTP request.

Emitted metrics
---------------
- ``RequestLatency``  (Milliseconds) — wall-clock time per request.
- ``RequestCount``    (Count)        — 1 per request.

Dimensions: ``method``, ``route``, ``status_code``.  We use the matched
Starlette route *template* (e.g. ``/api/v1/users/{user_id}``) rather than
the raw URL path so high-cardinality path parameters (user IDs, token IDs)
do not explode CloudWatch metric cost.  The raw path is attached as an
``extra_fields`` entry for Splunk search — it does NOT become a dimension.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from observability import emit_counter, emit_metric

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send


class MetricsMiddleware:
    """Emit request latency and count as CloudWatch EMF metrics."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 500  # default in case response never starts

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000

            # After the app runs, scope["route"] is populated with the matched
            # Starlette Route (if any).  Its .path is the template string with
            # {param} placeholders — bounded cardinality, safe as a dimension.
            route = scope.get("route")
            route_template = getattr(route, "path", None) or "unmatched"

            dims = {
                "method": scope.get("method", ""),
                "route": route_template,
                "status_code": str(status_code),
            }
            # Raw path is high-cardinality — keep it searchable but NOT a dimension.
            raw_path = scope.get("path", "")

            emit_metric(
                "RequestLatency",
                elapsed_ms,
                unit="Milliseconds",
                dimensions=dims,
                namespace="OktaOne/API",
                extra_fields={"path": raw_path},
            )
            emit_counter(
                "RequestCount",
                dimensions=dims,
                namespace="OktaOne/API",
                extra_fields={"path": raw_path},
            )
