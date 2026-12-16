"""Unit tests for the Settings configuration class."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from pydantic_settings.exceptions import SettingsError

from app.core.config import Settings

# Pass _env_file=None so tests are never affected by the local .env file.
_NO_ENV_FILE: dict[str, object] = {"_env_file": None}


def test_default_settings_are_valid() -> None:
    s = Settings(**_NO_ENV_FILE)
    assert s.app_name == "okta-one-api"
    assert s.environment == "development"
    assert s.debug is False
    assert s.log_level == "INFO"
    assert s.log_json is True


def test_log_level_is_uppercased() -> None:
    s = Settings(log_level="debug", **_NO_ENV_FILE)
    assert s.log_level == "DEBUG"


def test_invalid_log_level_raises() -> None:
    with pytest.raises(ValidationError, match="log_level"):
        Settings(log_level="VERBOSE", **_NO_ENV_FILE)


def test_environment_values() -> None:
    for env in ("development", "staging", "production"):
        s = Settings(environment=env, **_NO_ENV_FILE)
        assert s.environment == env


def _valid_nondev_settings(**overrides: object) -> Settings:
    """A Settings that passes validate_required_for_auth() in a non-dev env.

    Individual tests override one field to assert a specific guard fires.
    """
    base: dict[str, object] = dict(
        environment="staging",
        okta_domain="example.okta.com",
        okta_client_id="cid",
        okta_client_secret="csecret",
        okta_principal_id="pid",
        session_secret="a-strong-secret",
        okta_private_jwk={"kty": "RSA"},
        cors_origins=["https://one.uat.atko.ai"],
        frontend_url="https://one.uat.atko.ai",
        redis_ssl=True,
        redis_password="a-redis-password",
    )
    base.update(overrides)
    return Settings(**base, **_NO_ENV_FILE)


def test_valid_nondev_settings_pass_validation() -> None:
    assert _valid_nondev_settings().validate_required_for_auth() == []


def test_agent_auth_redirect_uri_requires_delegation() -> None:
    settings = _valid_nondev_settings(agent_auth_redirect_uri="https://api.example.test/api/v1/auth/agent/callback")
    missing = settings.validate_required_for_auth()
    assert any("required by AGENT_AUTH_REDIRECT_URI" in m for m in missing)
    assert settings.agent_auth_enabled is False


@pytest.mark.parametrize(
    ("redirect_uri", "delegation", "enabled"),
    [
        ("https://api.example.test/api/v1/auth/agent/callback", True, True),
        ("", True, False),
        ("https://api.example.test/api/v1/auth/agent/callback", False, False),
    ],
)
def test_agent_auth_is_on_only_with_its_redirect_uri_and_delegation(
    redirect_uri: str, delegation: bool, enabled: bool,
) -> None:
    settings = _valid_nondev_settings(
        agent_auth_redirect_uri=redirect_uri, agent_delegation_enabled=delegation,
    )
    assert settings.agent_auth_enabled is enabled


def test_redis_password_required_outside_dev() -> None:
    """I-027: outside dev the Redis AUTH token must be set — fail closed."""
    missing = _valid_nondev_settings(redis_password="").validate_required_for_auth()
    assert any("REDIS_PASSWORD" in m for m in missing)


def test_redis_ssl_required_outside_dev() -> None:
    missing = _valid_nondev_settings(redis_ssl=False).validate_required_for_auth()
    assert any("REDIS_SSL" in m for m in missing)


def test_redis_password_not_required_in_dev() -> None:
    """In development the AUTH/SSL guards are skipped so local Redis works
    unchanged."""
    missing = _valid_nondev_settings(
        environment="development", redis_password="", redis_ssl=False
    ).validate_required_for_auth()
    assert not any("REDIS_PASSWORD" in m or "REDIS_SSL" in m for m in missing)


def test_cors_origins_defaults_to_empty() -> None:
    # Default is intentionally empty — every environment must set CORS_ORIGINS
    # explicitly. A wildcard default would be a misconfiguration in production.
    s = Settings(**_NO_ENV_FILE)
    assert s.cors_origins == []


def test_debug_defaults_to_false() -> None:
    s = Settings(**_NO_ENV_FILE)
    assert s.debug is False


def test_port_default() -> None:
    s = Settings(**_NO_ENV_FILE)
    assert s.port == 8000


def test_okta_scopes_includes_offline_access() -> None:
    """offline_access is required for Okta to issue a refresh_token."""
    s = Settings(**_NO_ENV_FILE)
    assert "offline_access" in s.okta_scopes


def test_agent_scopes_accept_space_delimited_environment_value(monkeypatch) -> None:
    monkeypatch.setenv("OKTA_AGENT_SCOPES", "openid offline_access")

    settings = Settings(**_NO_ENV_FILE)

    assert settings.okta_agent_scopes == ["openid", "offline_access"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('[]', []),
        ('["Docs.Example.com", " *.atko.ai "]', ["docs.example.com", "*.atko.ai"]),
        ("a.com,b.com", None),
        ("a.com", None),
    ],
)
def test_trusted_link_hosts_accept_only_a_json_list_from_the_environment(
    monkeypatch, value: str, expected: list[str] | None
) -> None:
    monkeypatch.setenv("SLACK_TRUSTED_LINK_HOSTS", value)
    if expected is None:
        with pytest.raises(SettingsError):
            Settings(**_NO_ENV_FILE)
    else:
        assert Settings(**_NO_ENV_FILE).slack_trusted_link_hosts == expected


def test_session_ttl_default_is_one_day() -> None:
    """Session TTL must match the expected refresh_token lifetime."""
    s = Settings(**_NO_ENV_FILE)
    assert s.session_ttl_seconds == 86400


def test_access_token_refresh_buffer_default() -> None:
    """Proactive-refresh buffer defaults to 5 minutes."""
    s = Settings(**_NO_ENV_FILE)
    assert s.access_token_refresh_buffer_seconds == 300


def test_enabled_agent_delegation_requires_complete_configuration() -> None:
    missing = _valid_nondev_settings(agent_delegation_enabled=True).validate_required_for_auth()

    assert "OKTA_AGENT_CLIENT_ID" in missing
    assert "OKTA_AGENT_PRIVATE_JWK" in missing
    assert "OKTA_AGENT_REDIRECT_URI" in missing
    assert "OKTA_AGENT_CUSTOM_AS_ISSUER" in missing
    assert "OKTA_AGENT_CATEGORIES" in missing


def test_complete_agent_delegation_configuration_passes_validation() -> None:
    settings = _valid_nondev_settings(
        agent_delegation_enabled=True,
        okta_agent_client_id="dex-client",
        okta_agent_private_jwk={"kty": "RSA"},
        okta_agent_redirect_uri="https://one.uat.atko.ai/api/auth/callback",
        okta_agent_custom_as_issuer="https://example.okta.com/oauth2/custom",
        okta_agent_categories={
            "People": {
                "resource": "https://example.okta.com/oktaone/people",
                "scope": "oktaone.people.access",
            }
        },
    )

    assert settings.validate_required_for_auth() == []


def test_connector_sts_via_agent_drops_legacy_principal_requirement() -> None:
    settings = _valid_nondev_settings(
        connector_sts_via_agent=True,
        okta_principal_id="",
        okta_private_jwk={},
        agent_delegation_enabled=True,
        okta_agent_client_id="dex-client",
        okta_agent_private_jwk={"kty": "RSA"},
        okta_agent_redirect_uri="https://one.uat.atko.ai/api/auth/callback",
        okta_agent_custom_as_issuer="https://example.okta.com/oauth2/custom",
        okta_agent_categories={"People": {"resource": "r", "scope": "s"}},
    )

    assert settings.validate_required_for_auth() == []


def test_connector_sts_via_agent_requires_agent_delegation() -> None:
    missing = _valid_nondev_settings(connector_sts_via_agent=True).validate_required_for_auth()

    assert any("AGENT_DELEGATION_ENABLED" in m for m in missing)


def test_legacy_principal_still_required_by_default() -> None:
    missing = _valid_nondev_settings(okta_principal_id="", okta_private_jwk={}).validate_required_for_auth()

    assert "OKTA_PRINCIPAL_ID" in missing
    assert "OKTA_PRIVATE_JWK" in missing


_DELEGATION_COMPLETE: dict[str, object] = {
    "mcp_xaa_delegation_enabled": True,
    "mcp_enabled": True,
    "mcp_xaa_enabled": True,
    "agent_delegation_enabled": True,
    "connector_sts_via_agent": True,
    "mcp_agent_token_audience": "https://one.dev.atko.ai",
}


def test_mcp_xaa_delegation_active_when_complete() -> None:
    assert Settings(**_DELEGATION_COMPLETE, **_NO_ENV_FILE).mcp_xaa_delegation_active is True


def test_mcp_xaa_delegation_off_by_default() -> None:
    settings = Settings(**_NO_ENV_FILE)

    assert settings.mcp_xaa_delegation_active is False
    assert settings.missing_mcp_xaa_delegation_settings()


@pytest.mark.parametrize(
    ("unset", "reported"),
    [
        ({"mcp_xaa_enabled": False}, "MCP_ENABLED and MCP_XAA_ENABLED"),
        ({"connector_sts_via_agent": False}, "AGENT_DELEGATION_ENABLED and CONNECTOR_STS_VIA_AGENT"),
        ({"mcp_agent_token_audience": ""}, "MCP_AGENT_TOKEN_AUDIENCE"),
    ],
)
def test_incomplete_mcp_xaa_delegation_is_off_and_does_not_block_start_up(
    unset: dict[str, object], reported: str
) -> None:
    settings = _valid_nondev_settings(**{**_DELEGATION_COMPLETE, **unset})

    assert settings.mcp_xaa_delegation_active is False
    assert reported in settings.missing_mcp_xaa_delegation_settings()
    assert not any("MCP" in m for m in settings.validate_required_for_auth())
