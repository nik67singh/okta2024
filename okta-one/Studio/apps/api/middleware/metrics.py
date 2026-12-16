"""ASGI middleware that emits request count and latency as CloudWatch EMF metrics.

Emitted metrics (namespace ``OktaOne/StudioApi``, the one configured in main.py):
- ``RequestLatency`` (Milliseconds): wall-clock time per request.
- ``RequestCount`` (Count): 1 per request.

Dimensions are ``method``, ``route`` and ``status_code``. ``route`` is the matched route
template (``/api/skills/{skill_id}``), never the raw path, so ids cannot explode metric
cardinality. The raw path is attached as a searchable field only.

Streaming (SSE) routes are measured until the stream closes, so their latency is total
stream duration, not time to first byte. Filter them out by ``route`` when alerting on
ordinary request latency.
"""

import time

from observability import emit_counter, emit_metric
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Liveness probes fire constantly and are not user traffic; they would dilute percentiles.
_UNMEASURED_PATHS = frozenset({"/health", "/healthz"})


class MetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in _UNMEASURED_PATHS:
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        # Stays 500 if the app raises before a response starts.
        status_code = 500

        async def capture_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            # scope["route"] is only populated once routing has run.
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            dimensions = {
                "method": scope["method"],
                "route": route,
                "status_code": str(status_code),
            }
            extra_fields = {"path": scope["path"]}
            emit_metric(
                "RequestLatency",
                elapsed_ms,
                unit="Milliseconds",
                dimensions=dimensions,
                extra_fields=extra_fields,
            )
            emit_counter("RequestCount", dimensions=dimensions, extra_fields=extra_fields)
