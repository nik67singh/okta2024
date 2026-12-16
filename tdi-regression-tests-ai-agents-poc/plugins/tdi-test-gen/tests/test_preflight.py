import json
import subprocess
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="session")
def pre(request):
    from conftest import _load  # noqa: E402  (tests/conftest.py helper)
    return _load("preflight")


@pytest.mark.parametrize(
    "version, editable, ok",
    [("0.10.0", False, True), ("0.9.0", False, True), ("0.8.1", False, False), ("0.0.0", True, True),
     ("0.0.0", False, False), (None, False, False), ("1.2", False, True)],
)
def test_version_ok(pre, version, editable, ok):
    assert pre.version_ok(version, editable) is ok


def _fake_runner(payload, returncode=0, stderr=""):
    def run(cmd, **kwargs):
        assert cmd[1] == "-I" and kwargs.get("cwd") == "/"  # isolated, never from inside the repo
        return SimpleNamespace(returncode=returncode, stdout=json.dumps(payload), stderr=stderr)
    return run


def test_framework_installed_with_extras(pre):
    payload = {"installed": True, "version": "0.10.0", "editable": False, "pytest_plugin": True, "python": "3.12.4",
               "packages": {"playwright": "1.58.0", "pytest-playwright": "0.7.2", "pyotp": "2.9.0", "mcp": None, "pytest": "9.0.2"}}
    info = pre.check_framework("python", runner=_fake_runner(payload))
    assert info["version_ok"] is True
    assert info["extras_inferred"] == ["regression-tests"]


def test_framework_not_installed(pre):
    info = pre.check_framework("python", runner=_fake_runner({"installed": False, "packages": {}}))
    assert info["installed"] is False and info["version_ok"] is False


def test_framework_check_reports_a_broken_interpreter(pre):
    info = pre.check_framework("python", runner=_fake_runner({}, returncode=1, stderr="boom"))
    assert info == {"installed": False, "error": "boom"}


def test_framework_check_runs_against_a_real_interpreter(pre):
    info = pre.check_framework(sys.executable)
    assert set(info) >= {"installed", "python", "packages", "version_ok", "extras_inferred"}
    assert info["packages"]["pytest"]  # the interpreter running these tests has pytest


def _repo(tmp_path):
    (tmp_path / ".git").mkdir()
    return tmp_path


@pytest.mark.parametrize(
    "filename, content",
    [("requirements.txt", "requests\ntdi-ai-testing[regression-tests]>=0.9.0\n"),
     ("pyproject.toml", '[project]\ndependencies = ["tdi_ai_testing>=0.9"]\n'),
     ("uv.lock", '[[package]]\nname = "tdi-ai-testing"\n'),
     ("requirements-dev.txt", "TDI.AI.Testing==0.10.0\n")],
)
def test_declarations_are_found(pre, tmp_path, filename, content):
    repo = _repo(tmp_path)
    (repo / filename).write_text(content)
    found = pre.find_declarations(repo)
    assert [d["file"] for d in found["declared_in"]] == [filename]


def test_comment_lines_are_not_declarations(pre, tmp_path):
    repo = _repo(tmp_path)
    (repo / "requirements.txt").write_text("# install tdi-ai-testing from JFrog first\nrequests\n")
    (repo / "Dockerfile").write_text("# tdi-ai-testing resolves from JFrog\nRUN pip install tdi-ai-testing\n")
    found = pre.find_declarations(repo)
    assert [(d["file"], d["line"]) for d in found["declared_in"]] == [("Dockerfile", 2)]


def test_virtualenvs_and_node_modules_are_skipped(pre, tmp_path):
    repo = _repo(tmp_path)
    venv = repo / "anyname"  # a venv under an unusual name is still skipped (it has pyvenv.cfg)
    (venv / "lib").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr\n")
    (venv / "lib" / "requirements.txt").write_text("tdi-ai-testing\n")
    (repo / "node_modules" / "x").mkdir(parents=True)
    (repo / "node_modules" / "x" / "requirements.txt").write_text("tdi-ai-testing\n")
    (repo / "app.py").write_text("from tdi_ai_testing.services import RestClient\n")
    found = pre.find_declarations(repo)
    assert found == {"declared_in": [], "imported_in": ["app.py"]}


def test_aws_profile_check_lists_names_only(pre, monkeypatch):
    monkeypatch.setattr(pre.shutil, "which", lambda name: "/usr/local/bin/aws")
    runner = lambda cmd, **kw: SimpleNamespace(stdout="default\nokta-bt-ia-devprod-cicd\n", returncode=0)
    assert pre.check_aws_profile("okta-bt-ia-devprod-cicd", runner=runner)["configured"] is True
    assert pre.check_aws_profile("other", runner=runner)["configured"] is False


def test_missing_aws_cli(pre, monkeypatch):
    monkeypatch.setattr(pre.shutil, "which", lambda name: None)
    assert pre.check_aws_profile("x") == {"aws_cli": False, "profile": "x", "configured": None}


def _result(installed=True, version_ok=True, declared=True, configured=True, chromium=True, extras=("regression-tests",)):
    return {
        "framework": {"installed": installed, "version_ok": version_ok, "version": "0.10.0", "extras_inferred": list(extras)},
        "declarations": {"declared_in": [{"file": "requirements.txt", "line": 1, "text": "x"}] if declared else [], "imported_in": []},
        "aws": {"aws_cli": True, "profile": "okta-bt-ia-devprod-cicd", "configured": configured},
        "tools": {"ocm": "/usr/local/bin/ocm"},
        "playwright": {"chromium": chromium},
    }


def test_summary_pass(pre):
    status = pre.summarize(_result())
    assert status["framework"] == "PASS" and status["aws_profile"] == "CONFIGURED" and status["next_steps"] == []


def test_summary_blocked_when_framework_missing(pre):
    status = pre.summarize(_result(installed=False, version_ok=False, declared=False, extras=()))
    assert status["framework"] == "BLOCKED"
    assert any("Install tdi-ai-testing" in s for s in status["next_steps"])
    assert any("Declare it for the team" in s for s in status["next_steps"])


def test_summary_highlights_missing_aws_profile_and_browser(pre):
    status = pre.summarize(_result(configured=False, chromium=False))
    assert status["framework"] == "PASS" and status["aws_profile"] == "MISSING"
    assert any("not configured" in s for s in status["next_steps"])
    assert any("playwright install chromium" in s for s in status["next_steps"])


def test_cli_exit_code_and_json(pre, tmp_path, capsys):
    repo = _repo(tmp_path)
    code = pre.main(["--repo", str(repo), "--python", sys.executable, "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == (0 if out["status"]["framework"] == "PASS" else 2)
    assert out["repo"] == str(repo.resolve())


# ── framework helpers (capabilities) ──────────────────────────────────────────

def test_capabilities_from_the_dist_file_list(pre):
    caps = pre.capabilities(["tdi_ai_testing/pytest_fixtures.py", "tdi_ai_testing/clients/studio.py"])
    assert caps["fixtures"] is True and caps["studio_client"] is True
    assert caps["okta_web_login"] is False and set(caps) == set(pre.CAPABILITY_FILES)


def test_capabilities_of_an_editable_checkout_read_its_source_folder(pre, tmp_path):
    (tmp_path / "tdi_ai_testing" / "ui").mkdir(parents=True)
    (tmp_path / "tdi_ai_testing" / "ui" / "web_login.py").write_text("")
    caps = pre.capabilities([], source_url=tmp_path.as_uri())
    assert caps["okta_web_login"] is True and caps["fixtures"] is False


def test_summary_lists_missing_helpers(pre):
    result = _result()
    result["framework"]["capabilities"] = {"fixtures": False, "studio_client": True}
    status = pre.summarize(result)
    assert status["missing_helpers"] == ["fixtures"]
    assert any("UPSTREAM.md" in s for s in status["next_steps"])


# ── sandbox ───────────────────────────────────────────────────────────────────

def _nono_runner(statuses):
    def run(cmd, **kw):
        host = cmd[cmd.index("--host") + 1]
        return SimpleNamespace(returncode=0, stdout=json.dumps({"status": statuses[host]}), stderr="")
    return run


def test_sandbox_outside_sbx0_runs_nothing(pre):
    def boom(*a, **k):
        raise AssertionError("nono must not be called outside the sandbox")
    assert pre.check_sandbox(["one.uat.atko.ai"], runner=boom, environ={}) == {"sandboxed": False}
    assert pre.summarize(_result())["sandbox"] == "NOT_SANDBOXED"


def test_sandbox_reports_blocked_hosts_and_missing_route(pre):
    sbx = pre.check_sandbox(["one.uat.atko.ai", "ooo-ai.oktapreview.com"],
                            runner=_nono_runner({"one.uat.atko.ai": "allowed", "ooo-ai.oktapreview.com": "denied"}),
                            environ={"SBX0": "1", "SBX0_PROFILE": "general"})
    assert sbx["hosts"] == {"one.uat.atko.ai": "allowed", "ooo-ai.oktapreview.com": "denied"}
    assert sbx["secrets_route"] is False and sbx["secrets_route_env"] == "AWS_SM_USW2_BASE_URL"
    result = _result()
    result["sandbox"] = sbx
    status = pre.summarize(result)
    assert status["sandbox"] == "BLOCKED"
    assert any("ooo-ai.oktapreview.com" in s and "e2e" in s for s in status["next_steps"])
    assert any("AWS_SM_USW2_BASE_URL not set" in s for s in status["next_steps"])


def test_sandbox_ok_with_e2e_route_and_never_echoes_the_route_value(pre):
    env = {"SBX0": "1", "SBX0_PROFILE": "e2e", "AWS_SM_USW2_BASE_URL": "http://127.0.0.1:9/route-secret-ish"}
    sbx = pre.check_sandbox(["one.uat.atko.ai"], runner=_nono_runner({"one.uat.atko.ai": "allowed"}), environ=env)
    assert sbx["secrets_route"] is True and "route-secret-ish" not in json.dumps(sbx)
    result = _result()
    result["sandbox"] = sbx
    assert pre.summarize(result)["sandbox"] == "OK"


def test_sandbox_nono_failure_is_unknown_not_allowed(pre):
    def broken(*a, **k):
        raise OSError("nono missing")
    sbx = pre.check_sandbox(["x.test"], runner=broken, environ={"SBX0": "1"})
    assert sbx["hosts"]["x.test"].startswith("unknown")
    result = _result()
    result["sandbox"] = sbx
    assert pre.summarize(result)["sandbox"] == "BLOCKED"


def test_sandbox_route_makes_the_aws_cli_irrelevant(pre):
    result = _result(configured=None)
    result["aws"] = {"aws_cli": False, "profile": "okta-bt-ia-devprod-cicd", "configured": None}
    result["sandbox"] = {"sandboxed": True, "secrets_route": True, "secrets_route_env": "AWS_SM_USW2_BASE_URL", "hosts": {}}
    status = pre.summarize(result)
    assert status["aws_profile"] == "SANDBOX_ROUTE"
    assert not any("AWS CLI" in s for s in status["next_steps"])


def test_sandbox_without_route_still_flags_the_missing_aws_cli(pre):
    result = _result()
    result["aws"] = {"aws_cli": False, "profile": "okta-bt-ia-devprod-cicd", "configured": None}
    result["sandbox"] = {"sandboxed": True, "secrets_route": False, "secrets_route_env": "AWS_SM_USW2_BASE_URL", "hosts": {}}
    status = pre.summarize(result)
    assert any("AWS CLI not found" in s for s in status["next_steps"])
