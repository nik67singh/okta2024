"""Unit tests for the STS token exchange ``interaction_uri`` scheme guard.

Security fix (BTGAI-2252): Okta's ``interaction_uri`` is stored in the session
and later rendered as a clickable consent link. A non-http(s) value (e.g.
``javascript:``) would be a stored-XSS vector, so ``exchange`` must drop it.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.sts_token_exchange import exchange


def _settings() -> MagicMock:
    settings = MagicMock()
    settings.okta_domain = "https://test.oktapreview.com"
    return settings


def _mock_httpx_client(body: dict, status: int = 400):
    """AsyncClient whose .post() returns a response with the given JSON body."""
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = body
    resp.text = str(body)

    client = AsyncMock()
    client.post = AsyncMock(return_value=resp)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


async def _run_exchange(interaction_uri):
    body = {
        "error": "interaction_required",
        "interaction_uri": interaction_uri,
        "data_handle": "dh-123",
    }
    with patch(
        "app.services.sts_token_exchange.build_client_assertion",
        return_value="fake.client.assertion",
    ), patch(
        "app.services.sts_token_exchange.httpx.AsyncClient",
        return_value=_mock_httpx_client(body),
    ):
        return await exchange("fake.id.token", "urn:resource:target-app", _settings())


@pytest.mark.parametrize(
    "uri",
    [
        "javascript:alert(document.cookie)",
        "JavaScript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
        "file:///etc/passwd",
    ],
)
@pytest.mark.asyncio
async def test_unsafe_interaction_uri_dropped(uri):
    result = await _run_exchange(uri)
    assert result.interaction_required is True
    assert result.interaction_uri is None
    # data_handle is unaffected by the URI guard.
    assert result.data_handle == "dh-123"


@pytest.mark.parametrize(
    "uri",
    [
        "https://test.oktapreview.com/consent?x=1",
        "http://localhost/consent",
    ],
)
@pytest.mark.asyncio
async def test_safe_interaction_uri_preserved(uri):
    result = await _run_exchange(uri)
    assert result.interaction_required is True
    assert result.interaction_uri == uri
