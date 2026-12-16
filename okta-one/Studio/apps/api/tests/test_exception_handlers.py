"""The common handler logs and counts 5xx, and leaves 4xx alone."""

from unittest.mock import patch

import httpx
import pytest
import structlog
from fastapi import FastAPI, HTTPException

from exception_handlers import add_exception_handlers
from middleware.metrics import MetricsMiddleware
from middleware.request_context import REQUEST_ID_HEADER, RequestContextMiddleware


def _make_app() -> FastAPI:
    app = FastAPI()
    add_exception_handlers(app)

    @app.get("/boom/{item_id}")
    async def boom(item_id: str):
        raise RuntimeError("secret internals")

    @app.get("/http-503")
    async def http_503():
        raise HTTPException(status_code=503, detail="upstream down")

    @app.get("/http-404")
    async def http_404():
        raise HTTPException(status_code=404, detail="nope")

    return app


async def _get(path: str) -> httpx.Response:
    # raise_app_exceptions=False so the 500 response is returned instead of re-raised.
    transport = httpx.ASGITransport(app=_make_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


@pytest.mark.asyncio
async def test_unhandled_exception_is_counted_logged_and_hides_internals():
    with (
        patch("exception_handlers.emit_metric") as emit,
        patch("exception_handlers.logger") as log,
    ):
        resp = await _get("/boom/abc-123")

    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal Server Error"}
    assert "secret internals" not in resp.text
    emit.assert_called_once_with(
        "APIServerError",
        1,
        unit="Count",
        # Route template, not the raw path, so ids never become metric dimensions.
        dimensions={"route": "/boom/{item_id}", "status_code": "500"},
    )
    log.exception.assert_called_once()
    assert log.exception.call_args.args == ("unhandled_exception",)
    assert log.exception.call_args.kwargs["error_class"] == "RuntimeError"


@pytest.mark.asyncio
async def test_explicit_5xx_http_exception_is_counted_and_keeps_default_body():
    with (
        patch("exception_handlers.emit_metric") as emit,
        patch("exception_handlers.logger") as log,
    ):
        resp = await _get("/http-503")

    assert resp.status_code == 503
    assert resp.json() == {"detail": "upstream down"}
    emit.assert_called_once()
    assert emit.call_args.kwargs["dimensions"] == {"route": "/http-503", "status_code": "503"}
    log.error.assert_called_once()
    assert log.error.call_args.args == ("http_server_error",)


@pytest.mark.asyncio
async def test_4xx_http_exception_is_not_counted_or_logged():
    with (
        patch("exception_handlers.emit_metric") as emit,
        patch("exception_handlers.logger") as log,
    ):
        resp = await _get("/http-404")

    assert resp.status_code == 404
    assert resp.json() == {"detail": "nope"}
    emit.assert_not_called()
    log.error.assert_not_called()
    log.exception.assert_not_called()


def _make_app_with_middleware() -> FastAPI:
    """Same stack order as main.py: request context outside metrics, handlers on the app."""
    app = FastAPI()
    add_exception_handlers(app)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestContextMiddleware)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internals")

    @app.get("/http-503")
    async def http_503():
        raise HTTPException(status_code=503, detail="upstream down")

    return app


async def _get_full_stack(path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=_make_app_with_middleware(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


@pytest.mark.asyncio
async def test_unhandled_exception_response_carries_the_request_id():
    """Starlette renders this 500 outside RequestContextMiddleware, which therefore cannot
    stamp it; the handler has to, using the id the middleware already bound."""
    bound_at_log_time = {}

    def capture_context(*_args, **_kwargs):
        bound_at_log_time.update(structlog.contextvars.get_contextvars())

    with patch("exception_handlers.emit_metric"), patch("exception_handlers.logger") as log:
        log.exception.side_effect = capture_context
        resp = await _get_full_stack("/boom")

    assert resp.status_code == 500
    # The caller sees the same id the log line was written under, so they can quote it.
    assert resp.headers[REQUEST_ID_HEADER] == bound_at_log_time["request_id"]


@pytest.mark.asyncio
async def test_explicit_5xx_response_carries_the_request_id_too():
    """An HTTPException goes through the normal middleware stack, so the middleware stamps it."""
    with patch("exception_handlers.emit_metric"), patch("exception_handlers.logger"):
        resp = await _get_full_stack("/http-503")

    assert resp.status_code == 503
    assert resp.headers[REQUEST_ID_HEADER]


@pytest.mark.asyncio
async def test_each_failing_request_gets_its_own_request_id():
    with patch("exception_handlers.emit_metric"), patch("exception_handlers.logger"):
        first = await _get_full_stack("/boom")
        second = await _get_full_stack("/boom")

    assert first.headers[REQUEST_ID_HEADER] != second.headers[REQUEST_ID_HEADER]


@pytest.mark.asyncio
async def test_unhandled_exception_without_request_context_has_no_header():
    """Handler used on its own, with no RequestContextMiddleware: no id was bound, so no
    header is invented."""
    with patch("exception_handlers.emit_metric"), patch("exception_handlers.logger"):
        resp = await _get("/boom/abc")

    assert resp.status_code == 500
    assert REQUEST_ID_HEADER not in resp.headers
