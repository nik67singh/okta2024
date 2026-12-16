"""Integration tests for the /api/v1/health endpoint."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from httpx import AsyncClient


async def test_health_returns_ok_status(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_includes_request_id_header(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert "x-request-id" in response.headers


async def test_unknown_route_returns_401_without_auth(client: AsyncClient) -> None:
    """AuthMiddleware intercepts unauthenticated requests before the router,
    so unknown protected routes get 401, not 404."""
    response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 401
