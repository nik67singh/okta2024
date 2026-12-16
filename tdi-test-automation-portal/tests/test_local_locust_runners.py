"""Offline safety checks for real local engines; no AWS or target requests."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
import yaml

spec = importlib.util.spec_from_file_location(
    "local_locust_runners", Path(__file__).parents[1] / "scripts/local_locust_runners.py",
)
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


def settings():
    return {
        project: {"url": f"http://127.0.0.1:{18089 + index}",
                  "secret_arn": f"arn:aws:secretsmanager:us-west-2:000000000000:secret:{project}"}
        for index, project in enumerate(launcher.PROJECTS)
    }


def profile(tmp_path, *, auth=True):
    data = {
        "agent": {"slug": "okta-one", "host": "https://one.dev.example/api"},
        "auth": {"method": "cookie" if auth else "none", "secret_name": "UAT_credentials",
                 "login_url": "https://one.uat.example/api/login", "use_static_cookie": True},
        "environments": [
            {"name": "dev", "host": "https://one.dev.example/api", "secret": "DEV_credentials",
             "login_url": "https://one.dev.example/api/login"},
            {"name": "uat", "host": "https://one.uat.example/api"},
        ],
        "stress_stages": [{"users": 500, "duration": 900, "spawn_rate": 50}],
        "worker_pool": {"expected_workers": 8, "max_total_users": 1200},
        "reporting": {"bucket": "fixture-reports", "slack": {"mode": "all_runs"}},
    }
    path = tmp_path / "profile.yml"
    path.write_text(yaml.safe_dump(data))
    return path, data


def test_loopback_map():
    assert launcher.runner_settings(json.dumps(settings())) == settings()


@pytest.mark.parametrize("url", [
    "http://example.com:8089", "https://127.0.0.1:18089", "http://0.0.0.0:18089",
    "http://127.0.0.1:18089/path", "http://user@127.0.0.1:18089", "http://127.0.0.1:0",
    "http://127.0.0.1:18089?token=value", "http://127.0.0.1:18089#fragment",
    "http://127.0.0.1:18089?", "http://127.0.0.1:18089#",
])
def test_rejects_non_loopback_origins(url):
    value = settings()
    value["external_cs"]["url"] = url
    with pytest.raises(ValueError):
        launcher.runner_settings(json.dumps(value))


@pytest.mark.parametrize("field", ["url", "secret_arn"])
def test_requires_distinct_ports_and_secrets(field):
    value = settings()
    value["okta_one"][field] = value["external_cs"][field]
    with pytest.raises(ValueError):
        launcher.runner_settings(json.dumps(value))


def test_dev_auth_resolved_before_start_and_source_unchanged(tmp_path):
    path, original = profile(tmp_path)
    result = launcher.dev_profile(path, "okta_one")
    assert yaml.safe_load(path.read_text()) == original
    assert result["auth"]["secret_name"] == "DEV_credentials"
    assert result["auth"]["login_url"] == "https://one.dev.example/api/login"
    assert result["auth"]["use_static_cookie"] is False
    assert [e["name"] for e in result["environments"]] == ["dev"]
    assert result["test_mode"] == "stress"
    assert result["stress_stages"] == [{"duration": 30, "users": 1, "spawn_rate": 1}]
    assert result["one_shot"] is False
    assert result["worker_pool"]["expected_workers"] == 1
    assert "max_total_users" not in result["worker_pool"]
    assert result["guardrails"]["max_total_users"] == 1
    assert result["reporting"]["bucket"] == "fixture-reports"
    assert result["reporting"]["generate_reports"] is True
    assert result["reporting"]["slack"]["mode"] == "disabled"
    assert result["ip_spoofing"]["spoof"] is False


def test_tiny_stages_satisfy_framework_minimums(tmp_path):
    # The framework schema requires ramp_seconds > 0; a zero ramp failed real validation.
    path, _ = profile(tmp_path)
    result = launcher.dev_profile(path, "okta_one")
    assert all(stage["ramp_seconds"] > 0 for stage in result["rps_stages"])


@pytest.mark.parametrize("missing", ["secret", "login_url"])
def test_missing_dev_auth_does_not_fall_back_to_uat(tmp_path, missing):
    path, data = profile(tmp_path)
    del data["environments"][0][missing]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        launcher.dev_profile(path, "okta_one")


def test_mismatched_dev_login_is_rejected(tmp_path):
    path, data = profile(tmp_path)
    data["environments"][0]["login_url"] = "https://one.uat.example/api/login"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        launcher.dev_profile(path, "okta_one")


def test_identity_is_checked(tmp_path):
    path, _ = profile(tmp_path)
    with pytest.raises(ValueError):
        launcher.dev_profile(path, "external_cs")


def test_child_drops_dangerous_inherited_options(monkeypatch, tmp_path):
    for key in ("LOCUST_HEADLESS", "LOCUST_AUTOSTART", "SECRET_NAME", "SESSION_COOKIE", "LOCUST_ENV_FILE"):
        monkeypatch.setenv(key, "unrelated-override")
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    env = launcher.child_environment(tmp_path, tmp_path, tmp_path / "profile.yml", "secret-arn")
    assert env["TDI_LOCUST_LOCAL_CONFIG_ONLY"] == "1"
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
    assert env["AUTH_CACHE_FILE"] == launcher.os.devnull
    assert not any(key in env for key in ("LOCUST_HEADLESS", "LOCUST_AUTOSTART", "SECRET_NAME", "SESSION_COOKIE", "LOCUST_ENV_FILE"))


@pytest.mark.parametrize("state", ["accepted", "preparing", "waiting", "running", "stopping", "finalizing"])
def test_shutdown_refuses_active_run(state):
    child = Mock()
    child.poll.return_value = None
    assert not launcher.can_stop({"external_cs": child}, lambda _: {"run": {"state": state}})
    child.send_signal.assert_not_called()


def test_shutdown_refuses_unknown_status():
    child = Mock()
    child.poll.return_value = None
    assert not launcher.can_stop({"external_cs": child}, Mock(side_effect=RuntimeError("unavailable")))


def test_shutdown_allows_idle_and_terminal_children():
    child = Mock()
    child.poll.return_value = None
    for run in (None, {"state": "completed"}, {"state": "failed"}, {"state": "stopped"}):
        assert launcher.can_stop({"external_cs": child}, lambda _: {"run": run})
    launcher.stop_children({"external_cs": child})
    child.send_signal.assert_called_once_with(launcher.signal.SIGINT)
    child.wait.assert_called_once_with(timeout=20)


@pytest.mark.parametrize("crashed", [False, True])
def test_main_uses_idle_cli_and_preserves_venv_interpreter(monkeypatch, tmp_path, crashed):
    source = tmp_path / "framework"
    code = source / "tdi_ai_testing/locust"
    code.mkdir(parents=True)
    (code / "portal_api.py").touch()
    (code / "s3.py").write_text("# TDI_LOCUST_LOCAL_CONFIG_ONLY")
    python = tmp_path / "venv-python"
    python.symlink_to(launcher.sys.executable)
    path, data = profile(tmp_path)
    cs = tmp_path / "cs.yml"
    data["agent"]["slug"] = "external-cs"
    data["auth"]["method"] = "none"
    cs.write_text(yaml.safe_dump(data))
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    monkeypatch.setenv("TDI_LOCUST_RUNNERS", json.dumps(settings()))
    monkeypatch.setattr(launcher.sys, "argv", [
        "launcher", "--framework-source", str(source), "--runner-python", str(python),
        "--external-cs-profile", str(cs), "--okta-one-profile", str(path),
    ])
    runtime = tmp_path / "private-runtime"
    runtime.mkdir()
    monkeypatch.setattr(launcher.tempfile, "mkdtemp", lambda **_: str(runtime))
    validations = Mock()
    monkeypatch.setattr(launcher.subprocess, "run", validations)
    spawned = []

    def spawn(command, **kwargs):
        child = Mock()
        state = {"stopped": crashed}
        child.poll.side_effect = lambda: 0 if state["stopped"] else None
        child.send_signal.side_effect = lambda _: state.update(stopped=True)
        spawned.append((command, kwargs, child))
        return child

    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    monkeypatch.setattr(launcher.time, "sleep", Mock(side_effect=None if crashed else KeyboardInterrupt))
    from tdi_portal import locust_runner
    monkeypatch.setattr(locust_runner, "get_status", lambda _: {"run": None})
    # Bind is checked, but tests must not open listeners.
    monkeypatch.setattr(launcher.socket, "socket", MagicMock())
    if crashed:
        with pytest.raises(RuntimeError, match="Both local runners exited"):
            launcher.main()
    else:
        launcher.main()
    assert validations.call_count == 2
    assert len(spawned) == 2
    for command, kwargs, child in spawned:
        assert command[:4] == [str(python), "-m", "tdi_ai_testing.locust.cli", "run"]
        assert "--headless" not in command and "--autostart" not in command
        assert command[command.index("--web-host") + 1] == "127.0.0.1"
        assert kwargs["env"]["TDI_LOCUST_LOCAL_CONFIG_ONLY"] == "1"
        assert kwargs["env"]["PYTHONPATH"] == str(source)
        if crashed:
            child.send_signal.assert_not_called()
        else:
            child.send_signal.assert_called_once_with(launcher.signal.SIGINT)
