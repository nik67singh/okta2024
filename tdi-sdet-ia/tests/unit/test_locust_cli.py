"""
Unit tests for tdi_ai_testing.locust.cli — the `validate` subcommand.

Coverage
--------
1. _run_validate / _resolve_config_path — valid config, missing file, schema
   error, and env-var-based path resolution
2. main() — dispatches "validate" to _run_validate
"""

from unittest.mock import patch

import pytest
import yaml

import tdi_ai_testing.locust.cli as cli

MINIMAL_PROFILE = {
    "agent": {"slug": "test-agent", "host": "https://app.invalid"},
    "endpoints": {"chat": "/v1/chat", "stream": "/v1/chat/stream"},
}


class TestRunValidate:
    def test_valid_config_prints_summary(self, tmp_path, capsys):
        profile_path = tmp_path / "load_profile.yml"
        profile_path.write_text(yaml.safe_dump(MINIMAL_PROFILE))

        cli._run_validate([str(profile_path)])

        out = capsys.readouterr().out
        assert "✓" in out
        assert str(profile_path) in out
        assert "mode=rps" in out

    def test_missing_file_exits_with_error(self, tmp_path):
        missing_path = tmp_path / "does-not-exist.yml"
        with pytest.raises(SystemExit, match="file not found"):
            cli._run_validate([str(missing_path)])

    def test_invalid_config_exits_with_schema_error(self, tmp_path):
        profile = dict(MINIMAL_PROFILE)
        del profile["endpoints"]
        profile_path = tmp_path / "load_profile.yml"
        profile_path.write_text(yaml.safe_dump(profile))

        with pytest.raises(SystemExit, match="schema error"):
            cli._run_validate([str(profile_path)])

    def test_cross_field_error_exits_with_message(self, tmp_path):
        profile = dict(MINIMAL_PROFILE)
        profile["ip_spoofing"] = {
            "spoof": True,
            "address": {"network_3_min": 200, "network_3_max": 100},
        }
        profile_path = tmp_path / "load_profile.yml"
        profile_path.write_text(yaml.safe_dump(profile))

        with pytest.raises(SystemExit, match="network_3_max must be greater than or equal to network_3_min") as exc:
            cli._run_validate([str(profile_path)])
        assert str(profile_path) in str(exc.value)
        assert "ip_spoofing/address" in str(exc.value)

    def test_no_explicit_arg_resolves_path_from_env(self, tmp_path, monkeypatch, capsys):
        profile_path = tmp_path / "load_profile.yml"
        profile_path.write_text(yaml.safe_dump(MINIMAL_PROFILE))
        monkeypatch.setenv("LOCUST_CONFIG_PATH", str(profile_path))

        cli._run_validate([])

        out = capsys.readouterr().out
        assert "✓" in out
        assert str(profile_path) in out


class TestResolveConfigPath:
    def test_explicit_path_wins(self, monkeypatch):
        monkeypatch.setenv("LOCUST_CONFIG_PATH", "/env/path.yml")
        assert cli._resolve_config_path("/explicit/path.yml") == "/explicit/path.yml"

    def test_falls_back_to_env_vars_when_no_explicit_path(self, monkeypatch):
        monkeypatch.delenv("LOCUST_CONFIG_PATH", raising=False)
        monkeypatch.setenv("AGENT_NAME", "my_agent")
        monkeypatch.delenv("LOCUST_BASE_DIR", raising=False)
        assert cli._resolve_config_path(None) == "bot_tests/my_agent/locust/load_profile.yml"


class TestMainDispatch:
    def test_validate_mode_dispatches_to_run_validate(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["tdi-locust", "validate", "some/path.yml"])
        with patch.object(cli, "_run_validate") as mock_run_validate:
            cli.main()
        mock_run_validate.assert_called_once_with(["some/path.yml"])
