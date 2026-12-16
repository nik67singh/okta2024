"""Unit tests for tdi_ai_testing.services.target — no network access."""

import json
from unittest.mock import MagicMock, patch

import pytest

from tdi_ai_testing.services.errors import ServiceTargetNotConfigured
from tdi_ai_testing.services.target import resolve_target

_ENV_VARS = [
    "SERVICE_TARGET_CONFIG",
    "SERVICE_BASE_URL",
    "SERVICE_MCP_URL",
    "WIDGET_BASE_URL",
    "WIDGET_MCP_URL",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in _ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_raises_when_nothing_configured():
    with pytest.raises(ServiceTargetNotConfigured):
        resolve_target("widget")


def test_tier4_generic_env_vars(monkeypatch):
    monkeypatch.setenv("SERVICE_BASE_URL", "https://generic.example.com")
    target = resolve_target("widget")
    assert target.base_url == "https://generic.example.com"
    assert target.name == "widget"


def test_tier4_name_prefixed_env_vars_win_over_generic(monkeypatch):
    monkeypatch.setenv("SERVICE_BASE_URL", "https://generic.example.com")
    monkeypatch.setenv("WIDGET_BASE_URL", "https://widget.example.com")
    target = resolve_target("widget")
    assert target.base_url == "https://widget.example.com"


def test_tier2_json_config_file(tmp_path, monkeypatch):
    config = tmp_path / "target.json"
    config.write_text(json.dumps({"base_url": "https://from-file.example.com", "timeout_s": 5}))
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))

    target = resolve_target("widget")

    assert target.base_url == "https://from-file.example.com"
    assert target.timeout_s == 5.0


def test_tier2_multi_target_file_selects_by_name(tmp_path, monkeypatch):
    config = tmp_path / "targets.json"
    config.write_text(json.dumps({
        "widget": {"base_url": "https://widget.example.com"},
        "gadget": {"base_url": "https://gadget.example.com"},
    }))
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))

    target = resolve_target("widget")

    assert target.base_url == "https://widget.example.com"


def test_tier2_env_var_interpolation(tmp_path, monkeypatch):
    config = tmp_path / "target.json"
    config.write_text(json.dumps({"base_url": "https://${WIDGET_HOST}/api"}))
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))
    monkeypatch.setenv("WIDGET_HOST", "widget.internal")

    target = resolve_target("widget")

    assert target.base_url == "https://widget.internal/api"


def test_tier2_missing_interpolation_var_raises(tmp_path, monkeypatch):
    config = tmp_path / "target.json"
    config.write_text(json.dumps({"base_url": "https://${MISSING_VAR}/api"}))
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))

    with pytest.raises(ValueError, match="MISSING_VAR"):
        resolve_target("widget")


def test_tier2_missing_file_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(tmp_path / "nope.json"))

    with pytest.raises(ValueError, match="does not exist"):
        resolve_target("widget")


def test_tier2_yaml_config_file(tmp_path, monkeypatch):
    pytest.importorskip("yaml")
    config = tmp_path / "target.yaml"
    config.write_text("base_url: https://from-yaml.example.com\n")
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))

    target = resolve_target("widget")

    assert target.base_url == "https://from-yaml.example.com"


def test_tier2_takes_precedence_over_tier4(tmp_path, monkeypatch):
    config = tmp_path / "target.json"
    config.write_text(json.dumps({"base_url": "https://from-file.example.com"}))
    monkeypatch.setenv("SERVICE_TARGET_CONFIG", str(config))
    monkeypatch.setenv("WIDGET_BASE_URL", "https://from-env.example.com")

    target = resolve_target("widget")

    assert target.base_url == "https://from-file.example.com"


@patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper")
def test_tier3_secrets_manager(mock_helper_cls):
    mock_helper = MagicMock()
    mock_helper.fetch_secrets.return_value = {
        "BASE_URL": "https://from-secret.example.com",
        "AUTH_HEADER_NAME": "Authorization",
        "AUTH_TOKEN": "Bearer abc123",
    }
    mock_helper_cls.return_value = mock_helper

    target = resolve_target("widget", secret_name="Widget_Credentials")

    assert target.base_url == "https://from-secret.example.com"
    assert target.headers == {"Authorization": "Bearer abc123"}
    mock_helper.fetch_secrets.assert_called_once_with(["Widget_Credentials"])


@patch("tdi_ai_testing.aws.secret_manager_helper.SecretManagerHelper")
def test_tier3_falls_through_to_tier4_when_secret_empty(mock_helper_cls, monkeypatch):
    mock_helper = MagicMock()
    mock_helper.fetch_secrets.return_value = {}
    mock_helper_cls.return_value = mock_helper
    monkeypatch.setenv("WIDGET_BASE_URL", "https://from-env.example.com")

    target = resolve_target("widget", secret_name="Widget_Credentials")

    assert target.base_url == "https://from-env.example.com"
