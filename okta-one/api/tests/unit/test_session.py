"""Unit tests for app.services.session — session lifecycle helpers."""

from __future__ import annotations

import json
import uuid
from unittest.mock import MagicMock

from app.services.session import (
    SESSION_PREFIX,
    create_session,
    delete_session,
    get_session_by_id,
    session_ttl,
    set_session_cookie,
    update_session,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _settings(
    *,
    frontend_url: str = "http://localhost:3000",
    ttl: int = 3600,
    cookie_domain: str = "",
) -> MagicMock:
    s = MagicMock()
    s.frontend_url = frontend_url
    s.session_ttl_seconds = ttl
    s.session_secret = "test-secret-at-least-32-chars-long!!"
    s.cookie_domain = cookie_domain
    return s


def _redis_stub() -> MagicMock:
    r = MagicMock()
    r.setex.return_value = True
    r.delete.return_value = 1
    return r


def _response_stub() -> MagicMock:
    return MagicMock()


# ---------------------------------------------------------------------------
# session_ttl
# ---------------------------------------------------------------------------

def test_session_ttl_returns_configured_value() -> None:
    assert session_ttl(_settings(ttl=7200)) == 7200


# ---------------------------------------------------------------------------
# set_session_cookie — secure=True is unconditional
# ---------------------------------------------------------------------------

def test_set_session_cookie_always_sets_secure_true_on_http() -> None:
    """Modern browsers treat http://localhost as a secure context, so the
    cookie must always be marked secure regardless of FRONTEND_URL."""
    response = _response_stub()
    settings = _settings(frontend_url="http://localhost:3000")

    set_session_cookie(response, settings, session_id="sid-abc")

    response.set_cookie.assert_called_once()
    kwargs = response.set_cookie.call_args.kwargs
    assert kwargs["secure"] is True


def test_set_session_cookie_always_sets_secure_true_on_https() -> None:
    response = _response_stub()
    settings = _settings(frontend_url="https://app.example.com")

    set_session_cookie(response, settings, session_id="sid-xyz")

    kwargs = response.set_cookie.call_args.kwargs
    assert kwargs["secure"] is True


def test_set_session_cookie_sets_httponly_and_samesite() -> None:
    """Defense-in-depth attributes must always be present."""
    response = _response_stub()
    set_session_cookie(response, _settings(), session_id="sid")

    kwargs = response.set_cookie.call_args.kwargs
    assert kwargs["httponly"] is True
    assert kwargs["samesite"] == "lax"


# ---------------------------------------------------------------------------
# create_session
# ---------------------------------------------------------------------------

def test_create_session_stores_data_in_redis() -> None:
    redis = _redis_stub()
    response = _response_stub()
    settings = _settings()

    session_data = {"user": {"sub": "u1"}, "token_ref_id": "ref-123"}
    session_id = create_session(redis, settings, response, session_data)

    assert session_id  # non-empty UUID
    key = f"{SESSION_PREFIX}{session_id}"
    redis.setex.assert_called_once()
    call_args = redis.setex.call_args
    assert call_args.kwargs.get("name") == key or call_args.args[0] == key


def test_create_session_sets_ttl() -> None:
    redis = _redis_stub()
    settings = _settings(ttl=1800)
    create_session(redis, settings, _response_stub(), {"user_sub": "u1"})

    call_args = redis.setex.call_args
    # second positional arg or 'time' kwarg is the TTL
    ttl_arg = call_args.kwargs.get("time") or call_args.args[1]
    assert ttl_arg == 1800


def test_create_session_serialises_data_as_json() -> None:
    redis = _redis_stub()
    data = {"user_sub": "u1", "token_ref_id": "ref-xyz"}
    create_session(redis, _settings(), _response_stub(), data)

    call_args = redis.setex.call_args
    stored_value = call_args.kwargs.get("value") or call_args.args[2]
    parsed = json.loads(stored_value)
    assert parsed == {"user_sub": "u1"}


def test_create_session_sets_cookie_on_response() -> None:
    response = _response_stub()
    create_session(_redis_stub(), _settings(), response, {"user_sub": "u1"})
    response.set_cookie.assert_called_once()


def test_create_session_returns_unique_ids() -> None:
    redis = _redis_stub()
    settings = _settings()
    ids = {create_session(redis, settings, _response_stub(), {"user_sub": "u1"}) for _ in range(5)}
    assert len(ids) == 5  # all unique UUIDs


# ---------------------------------------------------------------------------
# delete_session
# ---------------------------------------------------------------------------

def test_delete_session_removes_key_from_redis() -> None:
    redis = _redis_stub()
    response = _response_stub()
    sid = str(uuid.uuid4())

    delete_session(redis, _settings(), sid, response)

    redis.delete.assert_called_once_with(f"{SESSION_PREFIX}{sid}")


def test_delete_session_clears_cookie() -> None:
    response = _response_stub()
    delete_session(_redis_stub(), _settings(), str(uuid.uuid4()), response)
    response.delete_cookie.assert_called_once()


def test_delete_session_matches_original_cookie_attributes() -> None:
    """The clear header must carry the same ``secure``/``httponly``/``samesite``
    as the original set_cookie or some browsers silently skip the delete."""
    response = _response_stub()
    delete_session(_redis_stub(), _settings(), str(uuid.uuid4()), response)

    kwargs = response.delete_cookie.call_args.kwargs
    assert kwargs["secure"] is True
    assert kwargs["httponly"] is True
    assert kwargs["samesite"] == "lax"


def test_delete_session_none_session_id_skips_redis() -> None:
    redis = _redis_stub()
    delete_session(redis, _settings(), None, _response_stub())
    redis.delete.assert_not_called()


# ---------------------------------------------------------------------------
# Cookie Domain — cross-subdomain auth (api.one.<env> ← session from one.<env>)
# ---------------------------------------------------------------------------

def test_set_session_cookie_omits_domain_when_setting_empty() -> None:
    """Default empty COOKIE_DOMAIN → host-only cookie. FastAPI's Response
    must not receive a domain= kwarg (omitting it is what host-only means)."""
    response = _response_stub()
    set_session_cookie(response, _settings(cookie_domain=""), session_id="sid")

    kwargs = response.set_cookie.call_args.kwargs
    assert "domain" not in kwargs


def test_set_session_cookie_includes_domain_when_setting_present() -> None:
    """When COOKIE_DOMAIN is set, cookie covers all subdomains of that
    parent — required so a session issued at one.<env>.atko.ai reaches
    api.one.<env>.atko.ai (sibling subdomain)."""
    response = _response_stub()
    set_session_cookie(
        response,
        _settings(cookie_domain="one.dev.atko.ai"),
        session_id="sid",
    )

    kwargs = response.set_cookie.call_args.kwargs
    assert kwargs["domain"] == "one.dev.atko.ai"


def test_delete_session_omits_domain_when_setting_empty() -> None:
    response = _response_stub()
    delete_session(_redis_stub(), _settings(cookie_domain=""), str(uuid.uuid4()), response)

    kwargs = response.delete_cookie.call_args.kwargs
    assert "domain" not in kwargs


def test_delete_session_matches_domain_from_set() -> None:
    """delete_cookie must carry the same domain= as the original set_cookie,
    or the browser treats them as different cookies and the clear is a
    silent no-op. When cookie_domain is set the helper emits TWO clear
    headers — one with Domain (matches the new domain-scoped cookie) and
    one without (matches a legacy host-only cookie from before the migration)
    — so we assert the domain-scoped one is among the calls, not that it's
    the last call."""
    response = _response_stub()
    delete_session(
        _redis_stub(),
        _settings(cookie_domain="one.dev.atko.ai"),
        str(uuid.uuid4()),
        response,
    )

    domains = [
        c.kwargs.get("domain") for c in response.delete_cookie.call_args_list
    ]
    assert "one.dev.atko.ai" in domains


def test_delete_session_emits_two_clears_when_domain_set() -> None:
    """When COOKIE_DOMAIN is set, delete_session must emit BOTH a
    domain-scoped and a host-only clear-cookie header. The host-only one
    catches legacy cookies issued before the COOKIE_DOMAIN migration; without
    it, those cookies persist and cause a frontend login/logout redirect
    loop. See delete_session() docstring for the full rationale."""
    response = _response_stub()
    delete_session(
        _redis_stub(),
        _settings(cookie_domain="one.dev.atko.ai"),
        str(uuid.uuid4()),
        response,
    )

    calls = response.delete_cookie.call_args_list
    assert len(calls) == 2, f"expected 2 clear headers, got {len(calls)}"

    domains = [c.kwargs.get("domain") for c in calls]
    # Exactly one call carries the Domain attribute, exactly one omits it
    assert "one.dev.atko.ai" in domains
    assert None in domains

    # Both calls share the same defense-in-depth attributes
    for call in calls:
        assert call.kwargs["secure"] is True
        assert call.kwargs["httponly"] is True
        assert call.kwargs["samesite"] == "lax"
        assert call.kwargs["path"] == "/"


def test_delete_session_emits_single_clear_when_domain_unset() -> None:
    """When COOKIE_DOMAIN is unset, only one clear-cookie header is needed —
    no legacy host-only/domain-scoped split exists, so the second header
    would be a redundant no-op. Keeping it to one minimizes header bloat."""
    response = _response_stub()
    delete_session(
        _redis_stub(),
        _settings(cookie_domain=""),
        str(uuid.uuid4()),
        response,
    )

    calls = response.delete_cookie.call_args_list
    assert len(calls) == 1
    assert "domain" not in calls[0].kwargs


# ---------------------------------------------------------------------------
# update_session
# ---------------------------------------------------------------------------

def test_update_session_overwrites_key() -> None:
    redis = _redis_stub()
    sid = str(uuid.uuid4())
    settings = _settings(ttl=900)
    new_data = {"user_sub": "u2", "token_ref_id": "new-ref"}

    update_session(redis, settings, sid, new_data)

    redis.setex.assert_called_once()
    call_args = redis.setex.call_args
    key = call_args.kwargs.get("name") or call_args.args[0]
    assert key == f"{SESSION_PREFIX}{sid}"
    stored = call_args.kwargs.get("value") or call_args.args[2]
    assert json.loads(stored) == {"user_sub": "u2"}


def test_update_session_noop_when_session_id_empty() -> None:
    redis = _redis_stub()
    update_session(redis, _settings(), "", {"user_sub": "u1"})
    redis.setex.assert_not_called()


# ---------------------------------------------------------------------------
# get_session_by_id
# ---------------------------------------------------------------------------

def test_get_session_by_id_returns_parsed_data() -> None:
    sid = str(uuid.uuid4())
    data = {"user_sub": "u3"}
    redis = _redis_stub()
    redis.get.return_value = json.dumps(data).encode()

    result = get_session_by_id(redis, sid)

    redis.get.assert_called_once_with(f"{SESSION_PREFIX}{sid}")
    assert result == data


def test_get_session_by_id_returns_none_when_missing() -> None:
    redis = _redis_stub()
    redis.get.return_value = None
    assert get_session_by_id(redis, "missing-id") is None


def test_get_session_by_id_returns_none_on_corrupt_json() -> None:
    redis = _redis_stub()
    redis.get.return_value = b"not-valid-json{{{"
    assert get_session_by_id(redis, "corrupt-id") is None
