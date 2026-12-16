"""Unit tests for backend/agent/auth.py's authorization handlers.

Covers the BTGAI-2239 fix: the runtime's own ownership scoping for
threads.read/threads.search (`scope_thread_read_search`), and the
metadata-key fix in the existing run-creation ownership check
(`validate_thread_ownership_and_inject_token`).
"""
import importlib
import os
from dataclasses import dataclass, field
from typing import Any, Optional
from unittest.mock import AsyncMock

os.environ.setdefault("AUDIENCE", "test-audience")
os.environ.setdefault("ISSUER", "test-issuer")
os.environ.setdefault("JWKS_URI", "https://example.com/jwks")

import pytest

import auth as auth_module
from langgraph_sdk.auth import Auth
from starlette.authentication import AuthenticationError

NORMAL_USER = {"identity": "user-abc", "permissions": ["read"]}
STUDIO_USER = {"kind": "StudioUser", "identity": "studio"}


@dataclass
class FakeAuthContext:
    user: Optional[Any]
    resource: str = "threads"
    action: str = "read"
    permissions: Any = field(default_factory=list)


class FakeHTTPError(Exception):
    """Simulates an httpx-style error carrying a status_code, as raised by the
    LangGraph SDK client on a 404."""

    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"{status_code} error")


class _FakeThreadsClient:
    def __init__(self, thread=None, error=None):
        self._thread = thread
        self._error = error

    async def get(self, thread_id):
        if self._error:
            raise self._error
        return self._thread


class _FakeClient:
    def __init__(self, thread=None, error=None):
        self.threads = _FakeThreadsClient(thread, error)


# ── authenticate: identity namespace (uid vs sub) ───────────────────────────


def _patch_jwt_decode(monkeypatch, claims: dict) -> None:
    """Stub the JWT verification chain in authenticate() so it returns *claims*
    without real crypto/JWKS. IP validation is a no-op here (no IP_RANGE set)."""
    monkeypatch.setattr(auth_module, "get_jwks", AsyncMock(return_value={"keys": []}))
    monkeypatch.setattr(auth_module, "get_signing_key", lambda jwks, kid: "signing-key")
    monkeypatch.setattr(
        auth_module.jwt, "get_unverified_header", lambda token: {"kid": "test-kid"}
    )
    monkeypatch.setattr(auth_module.jwt, "decode", lambda *a, **k: claims)


@pytest.mark.asyncio
async def test_authenticate_prefers_uid_over_sub(monkeypatch):
    """Okta Org-AS access tokens carry the email in `sub` and the okta user id
    in `uid`. Identity must resolve to `uid` so it matches the okta-id namespace
    api/ stamps threads with."""
    _patch_jwt_decode(
        monkeypatch,
        {"sub": "user@okta.com", "uid": "00uXYZ", "scope": "openid profile"},
    )

    result = await auth_module.authenticate("Bearer faketoken")

    assert result["identity"] == "00uXYZ"
    assert result["permissions"] == ["openid", "profile"]


@pytest.mark.asyncio
async def test_authenticate_falls_back_to_sub_when_uid_absent(monkeypatch):
    """When a token has no `uid` claim, fall back to `sub` (mirrors api/'s
    bearer adapter `uid or sub`)."""
    _patch_jwt_decode(monkeypatch, {"sub": "user@okta.com", "scope": "openid"})

    result = await auth_module.authenticate("Bearer faketoken")

    assert result["identity"] == "user@okta.com"


# ── scope_thread_read_search ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_scope_thread_read_search_denies_unauthenticated():
    ctx = FakeAuthContext(user=None)
    result = await auth_module.scope_thread_read_search(ctx, {})
    assert result is False


@pytest.mark.asyncio
async def test_scope_thread_read_search_allows_studio_user_unscoped():
    ctx = FakeAuthContext(user=STUDIO_USER)
    result = await auth_module.scope_thread_read_search(ctx, {})
    assert result is True


@pytest.mark.asyncio
async def test_scope_thread_read_search_scopes_to_caller_identity():
    ctx = FakeAuthContext(user=NORMAL_USER)
    result = await auth_module.scope_thread_read_search(ctx, {})
    assert result == {"user_sub": "user-abc"}


# ── validate_thread_ownership_and_inject_token ──────────────────────────────

# context.user_id is deliberately set to a DIFFERENT value than the caller's
# real identity (NORMAL_USER["identity"] == "user-abc") in most of these
# tests — it's a caller-supplied, unverified field used for personalization
# downstream, and must have zero bearing on the ownership decision. This
# mirrors the real bug: chat.py/smoke.py default context.user_id to the
# placeholder "test-user", decoupled from the actual authenticated caller.
MISMATCHED_CONTEXT_USER_ID = "test-user"


@pytest.mark.asyncio
async def test_run_create_allows_matching_owner_ignores_context_user_id(monkeypatch):
    thread = {"metadata": {"user_sub": "user-abc"}}
    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(thread=thread))

    value = {
        "thread_id": "thread-1",
        "kwargs": {"context": {"user_id": MISMATCHED_CONTEXT_USER_ID}},
    }
    ctx = FakeAuthContext(user=NORMAL_USER)

    result = await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert result is True


@pytest.mark.asyncio
async def test_run_create_denies_mismatched_owner(monkeypatch):
    thread = {"metadata": {"user_sub": "someone-else"}}
    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(thread=thread))

    value = {
        "thread_id": "thread-1",
        "kwargs": {"context": {"user_id": MISMATCHED_CONTEXT_USER_ID}},
    }
    ctx = FakeAuthContext(user=NORMAL_USER)

    with pytest.raises(Auth.exceptions.HTTPException) as exc_info:
        await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_run_create_denies_context_user_id_spoofed_to_match_owner(monkeypatch):
    """A caller authenticated as user-abc can't sail past the check by
    setting context.user_id to the real owner's id — only the verified
    ctx.user identity counts."""
    thread = {"metadata": {"user_sub": "victim-user"}}
    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(thread=thread))

    value = {"thread_id": "thread-1", "kwargs": {"context": {"user_id": "victim-user"}}}
    ctx = FakeAuthContext(user=NORMAL_USER)  # real identity: user-abc

    with pytest.raises(Auth.exceptions.HTTPException) as exc_info:
        await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_run_create_allows_and_stamps_owner_for_new_thread(monkeypatch):
    monkeypatch.setattr(
        auth_module, "get_client", lambda: _FakeClient(error=FakeHTTPError(404))
    )

    value = {
        "thread_id": "thread-new",
        "kwargs": {"context": {"user_id": MISMATCHED_CONTEXT_USER_ID}},
    }
    ctx = FakeAuthContext(user=NORMAL_USER)

    result = await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert result is True
    assert value["metadata"]["user_sub"] == "user-abc"


@pytest.mark.asyncio
async def test_run_create_allows_legacy_thread_without_user_sub(monkeypatch):
    """Threads created before ownership metadata existed have no user_sub key
    at all — these are allowed through for backward compatibility."""
    thread = {"metadata": {"title": "legacy thread"}}
    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(thread=thread))

    value = {
        "thread_id": "thread-legacy",
        "kwargs": {"context": {"user_id": MISMATCHED_CONTEXT_USER_ID}},
    }
    ctx = FakeAuthContext(user=NORMAL_USER)

    result = await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert result is True


@pytest.mark.asyncio
async def test_run_create_stamps_owner_when_thread_id_omitted(monkeypatch):
    """thread_id=None (e.g. client.runs.wait(thread_id=None, ...), as used by
    the local smoke test) means the runtime will auto-create a fresh thread —
    stamp ownership (from the caller's verified identity, not context.user_id)
    on the run's metadata so it propagates to that thread and
    scope_thread_read_search can find it afterward."""
    get_client_called = False

    def _unexpected_get_client():
        nonlocal get_client_called
        get_client_called = True
        return _FakeClient()

    monkeypatch.setattr(auth_module, "get_client", _unexpected_get_client)

    value = {"kwargs": {"context": {"user_id": MISMATCHED_CONTEXT_USER_ID}}}
    ctx = FakeAuthContext(user=NORMAL_USER)

    result = await auth_module.validate_thread_ownership_and_inject_token(ctx, value)
    assert result is True
    assert value["metadata"]["user_sub"] == "user-abc"
    assert get_client_called is False


# ── authorize_thread_create ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_thread_create_denies_unauthenticated():
    ctx = FakeAuthContext(user=None)
    result = await auth_module.authorize_thread_create(ctx, {})
    assert result is False


@pytest.mark.asyncio
async def test_thread_create_denies_studio_user():
    ctx = FakeAuthContext(user=STUDIO_USER)
    result = await auth_module.authorize_thread_create(ctx, {})
    assert result is False


@pytest.mark.asyncio
async def test_thread_create_stamps_caller_identity():
    ctx = FakeAuthContext(user=NORMAL_USER)
    value = {}
    result = await auth_module.authorize_thread_create(ctx, value)
    assert result is True
    assert value["metadata"]["user_sub"] == "user-abc"


@pytest.mark.asyncio
async def test_thread_create_overrides_spoofed_user_sub():
    """A caller-supplied user_sub claiming to be someone else must not survive
    — it's always overwritten with the caller's own authenticated identity."""
    ctx = FakeAuthContext(user=NORMAL_USER)
    value = {"metadata": {"user_sub": "someone-else"}}
    result = await auth_module.authorize_thread_create(ctx, value)
    assert result is True
    assert value["metadata"]["user_sub"] == "user-abc"


# ── assistants / crons / store (BTGAI-3833) ─────────────────────────────────
# Studio web users are ordinary Okta users and reach the deployment through
# Studio's API proxy, so they must not be able to modify shared assistants,
# schedule runs, or use the deployment-wide store.


@pytest.mark.asyncio
async def test_assistant_create_denies_unauthenticated():
    result = await auth_module.authorize_assistant_create(FakeAuthContext(user=None), {})
    assert result is False


@pytest.mark.asyncio
async def test_assistant_create_stamps_caller_as_owner():
    value = {}
    result = await auth_module.authorize_assistant_create(FakeAuthContext(user=NORMAL_USER), value)
    assert result is True
    assert value["metadata"]["owner"] == "user-abc"


@pytest.mark.asyncio
async def test_assistant_create_overrides_spoofed_owner():
    value = {"metadata": {"owner": "someone-else", "space_id": "s1"}}
    await auth_module.authorize_assistant_create(FakeAuthContext(user=NORMAL_USER), value)
    assert value["metadata"] == {"owner": "user-abc", "space_id": "s1"}


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["authorize_assistant_create", "authorize_assistant_update"])
async def test_assistant_writes_strip_caller_supplied_system_marker(handler):
    """created_by="system" shows an assistant to everyone and skips the runtime's per-run
    read check, so a user must not be able to set it on their own assistant."""
    value = {"metadata": {"created_by": "system", "space_id": "s1"}}
    await getattr(auth_module, handler)(FakeAuthContext(user=NORMAL_USER), value)
    assert value["metadata"] == {"owner": "user-abc", "space_id": "s1"}


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["authorize_assistant_create", "authorize_assistant_update"])
@pytest.mark.parametrize("metadata", [None, "not-a-dict"])
async def test_assistant_writes_tolerate_missing_or_malformed_metadata(handler, metadata):
    value = {"metadata": metadata}
    await getattr(auth_module, handler)(FakeAuthContext(user=NORMAL_USER), value)
    assert value["metadata"] == {"owner": "user-abc"}


@pytest.mark.asyncio
async def test_assistant_update_scopes_to_owner_and_pins_ownership():
    value = {"metadata": {"owner": "someone-else"}}
    result = await auth_module.authorize_assistant_update(FakeAuthContext(user=NORMAL_USER), value)
    assert result == {"owner": "user-abc"}
    assert value["metadata"]["owner"] == "user-abc"


@pytest.mark.asyncio
async def test_assistant_update_denies_unauthenticated():
    assert await auth_module.authorize_assistant_update(FakeAuthContext(user=None), {}) is False


@pytest.mark.asyncio
async def test_assistant_delete_scopes_to_owner():
    result = await auth_module.authorize_assistant_delete(FakeAuthContext(user=NORMAL_USER), {})
    assert result == {"owner": "user-abc"}


@pytest.mark.asyncio
async def test_assistant_delete_denies_unauthenticated():
    assert await auth_module.authorize_assistant_delete(FakeAuthContext(user=None), {}) is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler", ["authorize_assistant_create", "authorize_assistant_update", "authorize_assistant_delete"]
)
async def test_assistant_writes_allow_langgraph_studio_user(handler):
    result = await getattr(auth_module, handler)(FakeAuthContext(user=STUDIO_USER), {})
    assert result is True


# ── assistant read / search visibility ──────────────────────────────────────

READ_HANDLERS = ["authorize_assistant_read", "authorize_assistant_search"]


def _runtime_filter_matcher():
    """The LangGraph runtime's own auth-filter matcher (a private helper of the in-memory
    runtime, which is installed with the dev tooling but not declared in requirements.txt)."""
    ops = pytest.importorskip("langgraph_runtime_inmem.ops")
    return ops._check_filter_match


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", READ_HANDLERS)
async def test_assistant_reads_deny_unauthenticated(handler):
    assert await getattr(auth_module, handler)(FakeAuthContext(user=None), {}) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", READ_HANDLERS)
async def test_assistant_reads_unrestricted_for_langgraph_studio_user(handler):
    assert await getattr(auth_module, handler)(FakeAuthContext(user=STUDIO_USER), {}) is True


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", READ_HANDLERS)
async def test_assistant_reads_show_system_and_own_assistants_only(handler):
    """Run the returned filter through the runtime's own matcher, so this fails if the
    filter shape isn't one the deployment can evaluate."""
    _check_filter_match = _runtime_filter_matcher()

    filters = await getattr(auth_module, handler)(FakeAuthContext(user=NORMAL_USER), {})

    assert _check_filter_match({"created_by": "system"}, filters)  # shared default assistant
    assert _check_filter_match({"owner": "user-abc"}, filters)  # their own
    assert not _check_filter_match({"owner": "someone-else"}, filters)
    assert not _check_filter_match({"_x_oap_is_default": True, "space_id": "s1"}, filters)  # legacy, ownerless
    assert not _check_filter_match({}, filters)


@pytest.mark.asyncio
async def test_user_cannot_make_own_assistant_visible_to_others_via_system_marker():
    """End to end through the handlers: a create that tries to claim created_by=system
    is stamped as the caller's, and another user's read filter then excludes it."""
    _check_filter_match = _runtime_filter_matcher()

    value = {"metadata": {"created_by": "system"}}
    await auth_module.authorize_assistant_create(FakeAuthContext(user=NORMAL_USER), value)

    other_user = {"identity": "user-xyz", "permissions": []}
    other_filter = await auth_module.authorize_assistant_read(FakeAuthContext(user=other_user), {})
    assert not _check_filter_match(value["metadata"], other_filter)


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["authorize_crons", "authorize_store"])
async def test_crons_and_store_denied_for_end_users(handler):
    ctx = FakeAuthContext(user=NORMAL_USER, resource="crons", action="create")
    assert await getattr(auth_module, handler)(ctx, {}) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["authorize_crons", "authorize_store"])
async def test_crons_and_store_denied_unauthenticated(handler):
    assert await getattr(auth_module, handler)(FakeAuthContext(user=None), {}) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["authorize_crons", "authorize_store"])
async def test_crons_and_store_allow_langgraph_studio_user(handler):
    assert await getattr(auth_module, handler)(FakeAuthContext(user=STUDIO_USER), {}) is True


# ── DEV_SKIP_AUTH removal ──────────────────────────────────────
# DEV_SKIP_AUTH used to bypass JWT validation entirely when set, guarded only
# by a module-load-time check for ENVIRONMENT in ("prod", "production") — which
# never caught the agent's actual deployed dev/uat environments. The flag has
# been removed outright rather than hardened; these tests guard against it
# ever coming back to life via a stray leftover env var.


@pytest.mark.asyncio
async def test_stray_dev_skip_auth_env_var_has_no_effect(monkeypatch):
    """A leftover DEV_SKIP_AUTH=1 in a copied/templated .env must do nothing —
    there is no longer any code path that reads it, so auth still fails closed."""
    monkeypatch.setenv("DEV_SKIP_AUTH", "1")
    importlib.reload(auth_module)
    try:
        with pytest.raises(AuthenticationError):
            await auth_module.authenticate("")
    finally:
        importlib.reload(auth_module)  # restore default test module state


def test_missing_audience_raises_at_import(monkeypatch):
    """AUDIENCE/ISSUER/JWKS_URI are unconditionally required now — there is no
    DEV_SKIP_AUTH escape hatch that skips this check."""
    monkeypatch.delenv("AUDIENCE", raising=False)
    try:
        with pytest.raises(ValueError, match="AUDIENCE"):
            importlib.reload(auth_module)
    finally:
        monkeypatch.setenv("AUDIENCE", "test-audience")
        importlib.reload(auth_module)  # restore default test module state
