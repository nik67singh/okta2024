"""MetricsMiddleware emits latency and count per request, keyed by route template."""

from unittest.mock import patch

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from exception_handlers import add_exception_handlers
from middleware.metrics import MetricsMiddleware


def _make_app() -> FastAPI:
    app = FastAPI()
    add_exception_handlers(app)
    app.add_middleware(MetricsMiddleware)

    @app.get("/items/{item_id}")
    async def item(item_id: str):
        return {"id": item_id}

    @app.get("/denied")
    async def denied():
        raise HTTPException(status_code=403, detail="no")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("x")

    @app.get("/health")
    async def health():
        return {"status": "healthy"}

    return app


async def _get(path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=_make_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


def _by_name(mock, name: str):
    return [c for c in mock.call_args_list if c.args[0] == name]


@pytest.mark.asyncio
async def test_emits_latency_and_count_with_route_template_dimension():
    with (
        patch("middleware.metrics.emit_metric") as emit_metric,
        patch("middleware.metrics.emit_counter") as emit_counter,
    ):
        resp = await _get("/items/abc-123")

    assert resp.status_code == 200
    (latency,) = _by_name(emit_metric, "RequestLatency")
    assert latency.args[1] >= 0
    assert latency.kwargs["unit"] == "Milliseconds"
    # Template, not the raw path, so ids never become metric dimensions.
    assert latency.kwargs["dimensions"] == {
        "method": "GET",
        "route": "/items/{item_id}",
        "status_code": "200",
    }
    assert latency.kwargs["extra_fields"] == {"path": "/items/abc-123"}
    emit_counter.assert_called_once()
    assert emit_counter.call_args.args == ("RequestCount",)
    assert emit_counter.call_args.kwargs["dimensions"] == latency.kwargs["dimensions"]


@pytest.mark.asyncio
async def test_records_4xx_and_unhandled_500_status_codes():
    with patch("middleware.metrics.emit_metric") as emit_metric, patch("middleware.metrics.emit_counter"):
        denied = await _get("/denied")
        boom = await _get("/boom")

    assert (denied.status_code, boom.status_code) == (403, 500)
    statuses = [c.kwargs["dimensions"]["status_code"] for c in _by_name(emit_metric, "RequestLatency")]
    assert statuses == ["403", "500"]


@pytest.mark.asyncio
async def test_unmatched_route_uses_bounded_placeholder():
    with patch("middleware.metrics.emit_metric") as emit_metric, patch("middleware.metrics.emit_counter"):
        resp = await _get("/no/such/path/9f2c")

    assert resp.status_code == 404
    (latency,) = _by_name(emit_metric, "RequestLatency")
    assert latency.kwargs["dimensions"]["route"] == "unmatched"


@pytest.mark.asyncio
async def test_health_probes_are_not_measured():
    with patch("middleware.metrics.emit_metric") as emit_metric, patch("middleware.metrics.emit_counter") as emit_counter:
        resp = await _get("/health")

    assert resp.status_code == 200
    emit_metric.assert_not_called()
    emit_counter.assert_not_called()
