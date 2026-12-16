"""RequestContextMiddleware binds request_id/client per request; uvicorn logs reach the root logger."""

import logging  # noqa: TID251 -- asserting on uvicorn's stdlib loggers

import httpx
import pytest
import structlog
from fastapi import FastAPI

from logging_setup import route_uvicorn_logs_through_root
from middleware.request_context import REQUEST_ID_HEADER, RequestContextMiddleware


def _make_app(seen: list[dict]) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/ctx")
    async def ctx():
        seen.append(dict(structlog.contextvars.get_contextvars()))
        return {"ok": True}

    return app


async def _get(app: FastAPI, headers: dict | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/ctx", headers=headers)


@pytest.mark.asyncio
async def test_binds_request_id_and_returns_it_in_the_response_header():
    seen: list[dict] = []
    resp = await _get(_make_app(seen), {"X-Okta-One-Client": "studio-web"})

    assert seen[0]["client"] == "studio-web"
    assert seen[0]["request_id"] == resp.headers[REQUEST_ID_HEADER]


@pytest.mark.asyncio
async def test_unregistered_or_missing_client_collapses_to_unknown():
    seen: list[dict] = []
    app = _make_app(seen)
    await _get(app, {"X-Okta-One-Client": "<script>evil</script>"})
    await _get(app)

    assert [s["client"] for s in seen] == ["unknown", "unknown"]


@pytest.mark.asyncio
async def test_each_request_gets_a_fresh_context():
    seen: list[dict] = []
    app = _make_app(seen)
    # Simulate a user_id left over from an earlier request on the same task.
    structlog.contextvars.bind_contextvars(user_id="stale-user")
    await _get(app)

    assert "user_id" not in seen[0]
    assert "stale-user" not in seen[0].values()


def test_uvicorn_loggers_are_routed_to_the_root_pipeline():
    uvicorn_logger = logging.getLogger("uvicorn.access")
    uvicorn_logger.addHandler(logging.NullHandler())
    uvicorn_logger.propagate = False

    route_uvicorn_logs_through_root()

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        assert lg.handlers == []
        assert lg.propagate is True
