"""Common 5xx handling for the Studio API.

Every server-side failure -- an uncaught exception or an explicit
``HTTPException(status_code>=500)`` -- passes through here so it is logged once, in a
fixed shape, and counted via the ``APIServerError`` EMF metric. That gives Splunk (and
CloudWatch) one place to alert on 5xx instead of matching dozens of ``*_failed`` messages.

4xx responses are deliberately untouched: RBAC and validation denials are normal traffic
and are already visible through the ``rbac_decision`` / ``audit`` events.

Not covered: an error raised after a streaming response has started (the SSE routes),
because the status line is already sent by then.
"""

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, Response
from middleware.request_context import REQUEST_ID_HEADER
from observability import emit_metric, get_context_value, get_logger
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = get_logger("studio_api.exceptions")

_UNMATCHED_ROUTE = "unmatched"


def _route_template(request: Request) -> str:
    """Route template (``/api/skills/{skill_id}``), never the raw path.

    The raw path carries ids, which would explode metric dimension cardinality.
    """
    route = request.scope.get("route")
    return getattr(route, "path", _UNMATCHED_ROUTE)


def _record_server_error(request: Request, status_code: int) -> str:
    route = _route_template(request)
    emit_metric(
        "APIServerError",
        1,
        unit="Count",
        dimensions={"route": route, "status_code": str(status_code)},
    )
    return route


async def _http_5xx_handler(request: Request, exc: StarletteHTTPException) -> Response:
    if exc.status_code >= 500:
        route = _record_server_error(request, exc.status_code)
        logger.error(
            "http_server_error",
            status_code=exc.status_code,
            method=request.method,
            route=route,
            path=request.url.path,
            detail=str(exc.detail),
        )
    # Keep FastAPI's default body ({"detail": ...}) so API clients see no change.
    return await http_exception_handler(request, exc)


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    route = _record_server_error(request, 500)
    logger.exception(
        "unhandled_exception",
        status_code=500,
        method=request.method,
        route=route,
        path=request.url.path,
        error_class=type(exc).__name__,
    )
    response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
    # Starlette renders this response from its outermost ServerErrorMiddleware, outside
    # RequestContextMiddleware, so that middleware never sees it and cannot add the header.
    # This is the response where a caller most needs the id to quote, so set it here from the
    # context RequestContextMiddleware already bound.
    request_id = get_context_value("request_id")
    if request_id:
        response.headers[REQUEST_ID_HEADER] = request_id
    return response


def add_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_5xx_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
