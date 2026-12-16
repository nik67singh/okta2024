"""RequestContextMiddleware binds the advisory client / traffic tags."""

from __future__ import annotations

from typing import Any

import pytest
import structlog
from observability import clear_context

from app.core.logging import RequestContextMiddleware


def _scope(headers: list[tuple[bytes, bytes]] | None = None) -> dict[str, Any]:
    return {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/health",
        "headers": headers if headers is not None else [],
    }


async def _run(
    headers: list[tuple[bytes, bytes]] | None = None, path: str = "/api/v1/health"
) -> dict[str, Any]:
    """Run the middleware and return the log context the downstream app saw."""
    seen: dict[str, Any] = {}

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen.update(structlog.contextvars.get_contextvars())

    clear_context()
    try:
        await RequestContextMiddleware(app)({**_scope(headers), "path": path}, None, None)  # type: ignore[arg-type]
    finally:
        clear_context()
    return seen


async def test_valid_headers_are_bound() -> None:
    ctx = await _run(
        [
            (b"x-okta-one-client", b"studio-web"),
            (b"x-okta-one-traffic", b"organic_testers"),
        ]
    )
    assert ctx["client"] == "studio-web"
    assert ctx["traffic_type"] == "organic_testers"
    assert ctx["path"] == "/api/v1/health"


async def test_missing_headers_bind_defaults() -> None:
    ctx = await _run()
    assert ctx["client"] == "unknown"
    assert ctx["traffic_type"] == "organic"


@pytest.mark.parametrize(
    "client,traffic",
    [
        (b"bogus", b"bogus"),
        (b"", b""),
        (b"STUDIO-WEB", b"EVAL_RUNS"),  # registry is case-sensitive
        (b"\xff\xfe\x00", b"\xff\xfe\x00"),  # non-UTF-8 bytes
        (b"okta-one-web" + b"x" * 5000, b"eval_runs" + b"x" * 5000),  # oversized
        (b"studio-web\r\nInjected: 1", b"eval_runs\r\nInjected: 1"),
    ],
)
async def test_invalid_headers_become_defaults(client: bytes, traffic: bytes) -> None:
    ctx = await _run([(b"x-okta-one-client", client), (b"x-okta-one-traffic", traffic)])
    assert ctx["client"] == "unknown"
    assert ctx["traffic_type"] == "organic"


async def test_raw_header_value_is_never_bound() -> None:
    ctx = await _run([(b"x-okta-one-client", b"attacker-controlled")])
    assert "attacker-controlled" not in str(ctx)


async def test_tags_do_not_leak_between_requests() -> None:
    first = await _run([(b"x-okta-one-client", b"studio-api")])
    second = await _run()
    assert first["client"] == "studio-api"
    assert second["client"] == "unknown"


async def test_non_http_scope_is_passthrough() -> None:
    called = False

    async def app(scope: Any, receive: Any, send: Any) -> None:
        nonlocal called
        called = True

    await RequestContextMiddleware(app)({"type": "lifespan"}, None, None)  # type: ignore[arg-type]
    assert called


EVAL_PATH = "/api/v1/langgraph/threads/runs/eval"


@pytest.mark.parametrize("traffic", [None, b"organic", b"organic_testers", b"bogus"])
@pytest.mark.parametrize("path", [EVAL_PATH, EVAL_PATH + "/"])
async def test_eval_endpoint_forces_eval_runs_whatever_the_header_says(
    path: str, traffic: bytes | None
) -> None:
    headers = [(b"x-okta-one-client", b"studio-api")]
    if traffic is not None:
        headers.append((b"x-okta-one-traffic", traffic))

    ctx = await _run(headers, path=path)

    assert ctx["traffic_type"] == "eval_runs"
    assert ctx["client"] == "studio-api"  # only traffic_type is forced


async def test_other_paths_keep_the_header_traffic_type() -> None:
    ctx = await _run([(b"x-okta-one-traffic", b"organic_testers")], path="/api/v1/langgraph/threads")
    assert ctx["traffic_type"] == "organic_testers"
