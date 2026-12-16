"""Unit tests for MetricsMiddleware."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.middleware.metrics import MetricsMiddleware


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _http_scope(
    path: str = "/api/v1/health",
    method: str = "GET",
    route_template: str | None = "/api/v1/health",
) -> dict:
    """Build a minimal ASGI HTTP scope."""
    scope: dict = {"type": "http", "method": method, "path": path}
    if route_template is not None:
        route = MagicMock()
        route.path = route_template
        scope["route"] = route
    return scope


async def _dummy_app_ok(scope, receive, send):
    """Minimal ASGI app that sends a 200 response."""
    await send({"type": "http.response.start", "status": 200})
    await send({"type": "http.response.body", "body": b"ok"})


async def _dummy_app_crash(scope, receive, send):
    """ASGI app that raises before sending a response."""
    raise RuntimeError("boom")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestMetricsMiddleware:
    """Verify MetricsMiddleware emits correct EMF metrics."""

    @pytest.mark.asyncio
    @patch("app.middleware.metrics.emit_counter")
    @patch("app.middleware.metrics.emit_metric")
    async def test_emits_latency_and_count(
        self, mock_emit_metric: MagicMock, mock_emit_counter: MagicMock
    ) -> None:
        middleware = MetricsMiddleware(_dummy_app_ok)
        scope = _http_scope()
        await middleware(scope, AsyncMock(), AsyncMock())

        mock_emit_metric.assert_called_once()
        args, kwargs = mock_emit_metric.call_args
        assert args[0] == "RequestLatency"
        assert kwargs["unit"] == "Milliseconds"
        assert kwargs["dimensions"]["method"] == "GET"
        assert kwargs["dimensions"]["route"] == "/api/v1/health"
        assert kwargs["dimensions"]["status_code"] == "200"
        # raw path stays in extra_fields, NOT in dimensions
        assert kwargs["extra_fields"] == {"path": "/api/v1/health"}
        assert "path" not in kwargs["dimensions"]

        mock_emit_counter.assert_called_once()
        _, ckwargs = mock_emit_counter.call_args
        assert ckwargs["dimensions"]["status_code"] == "200"

    @pytest.mark.asyncio
    @patch("app.middleware.metrics.emit_counter")
    @patch("app.middleware.metrics.emit_metric")
    async def test_status_defaults_to_500_when_response_never_starts(
        self, mock_emit_metric: MagicMock, mock_emit_counter: MagicMock
    ) -> None:
        middleware = MetricsMiddleware(_dummy_app_crash)
        scope = _http_scope()

        with pytest.raises(RuntimeError, match="boom"):
            await middleware(scope, AsyncMock(), AsyncMock())

        # Even after a crash, metrics should have been emitted (in `finally`)
        mock_emit_metric.assert_called_once()
        dims = mock_emit_metric.call_args.kwargs["dimensions"]
        assert dims["status_code"] == "500"

        mock_emit_counter.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.middleware.metrics.emit_counter")
    @patch("app.middleware.metrics.emit_metric")
    async def test_unmatched_route_uses_fallback(
        self, mock_emit_metric: MagicMock, mock_emit_counter: MagicMock
    ) -> None:
        middleware = MetricsMiddleware(_dummy_app_ok)
        scope = _http_scope(route_template=None)
        # Remove the route key entirely
        scope.pop("route", None)
        await middleware(scope, AsyncMock(), AsyncMock())

        dims = mock_emit_metric.call_args.kwargs["dimensions"]
        assert dims["route"] == "unmatched"

    @pytest.mark.asyncio
    @patch("app.middleware.metrics.emit_counter")
    @patch("app.middleware.metrics.emit_metric")
    async def test_non_http_scope_passes_through(
        self, mock_emit_metric: MagicMock, mock_emit_counter: MagicMock
    ) -> None:
        inner_app = AsyncMock()
        middleware = MetricsMiddleware(inner_app)

        scope = {"type": "websocket"}
        await middleware(scope, AsyncMock(), AsyncMock())

        inner_app.assert_awaited_once()
        mock_emit_metric.assert_not_called()
        mock_emit_counter.assert_not_called()
