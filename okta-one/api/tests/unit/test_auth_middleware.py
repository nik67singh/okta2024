"""Unit tests for AuthMiddleware._is_public path matrix."""

from __future__ import annotations

import pytest

from app.middleware.auth import _is_public


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def public(path: str, method: str = "GET") -> bool:
    return _is_public(path, method)


# ---------------------------------------------------------------------------
# Always-public: OPTIONS (CORS preflight)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["/api/v1/auth/me", "/api/v1/auth/resolve-token", "/api/v1/some/private/path"],
)
def test_options_always_public(path: str) -> None:
    """Every OPTIONS request bypasses auth regardless of path."""
    assert public(path, method="OPTIONS") is True


# ---------------------------------------------------------------------------
# PUBLIC_EXACT matches
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/", "/api/v1/health"])
def test_exact_public_paths(path: str) -> None:
    assert public(path) is True


# ---------------------------------------------------------------------------
# PUBLIC_PREFIXES — exact match and sub-paths
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        # Exact prefix matches
        "/api/v1/auth/login",
        "/api/v1/auth/callback",
        "/api/v1/auth/exchange-code",
        # Sub-paths under prefix
        "/api/v1/auth/login/",
        "/api/v1/auth/callback/something",
        "/api/v1/auth/exchange-code/extra",
    ],
)
def test_public_prefixes(path: str) -> None:
    assert public(path) is True


@pytest.mark.parametrize(
    "path",
    [
        # Doc paths are no longer public — they require auth and redirect to
        # login when unauthenticated instead of returning a JSON 401.
        "/docs",
        "/redoc",
        "/openapi.json",
        "/docs/oauth2-redirect",
        "/docs/",
    ],
)
def test_doc_paths_are_not_public(path: str) -> None:
    assert public(path) is False


# ---------------------------------------------------------------------------
# Protected paths — must NOT be public
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/auth/me",
        "/api/v1/auth/logout",
        "/api/v1/auth/resolve-token",
        "/api/v1/connectors",
        "/api/v1/connectors/servicenow/start",
        "/api/v1/some/private",
        # Tricky: a path that starts with a public prefix string but isn't
        # under the prefix hierarchy should NOT be public.
        # e.g. "/api/v1/auth/loginextra" — our prefix logic uses
        # startswith(p + "/") so this is correctly protected.
        "/api/v1/auth/loginextra",
    ],
)
def test_protected_paths(path: str) -> None:
    assert public(path) is False
