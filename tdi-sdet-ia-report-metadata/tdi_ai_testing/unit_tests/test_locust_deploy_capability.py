"""Exercise the deploy workflow's installed-wheel gate without imports or AWS."""

import builtins
from importlib import metadata
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml


NATIVE_FILES = {
    "portal_api.py": "raise AssertionError('Runtime modules must never be imported')\n",
    "terraform/variables.tf": 'variable "portal_secret_arn" {}\nvariable "portal_task_security_group_id" {}\n',
    "terraform/ecs.tf": '"TDI_LOCUST_PORTAL_SECRET_ARN" = var.portal_secret_arn\n',
    "terraform/iam.tf": 'resource "aws_iam_role_policy" "task_role_portal_secret" {}\n',
    "terraform/sg.tf": 'security_groups = [var.portal_task_security_group_id]\n',
    "terraform/outputs.tf": 'output "portal_control_url" {}\n',
}


@pytest.fixture
def capability_step():
    workflow = Path(__file__).parents[2] / ".github" / "workflows" / "locust-deploy.yml"
    steps = yaml.safe_load(workflow.read_text())["jobs"]["deploy"]["steps"]
    step = next(item for item in steps if item["name"] == "Check installed native Locust capability")
    return steps, step


@pytest.fixture
def installed_package(tmp_path, monkeypatch):
    root = tmp_path / "site-packages" / "tdi_ai_testing" / "locust"
    for relative, content in NATIVE_FILES.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    package = Mock()
    package.locate_file.return_value = root
    distribution = Mock(return_value=package)
    monkeypatch.setattr(metadata, "distribution", distribution)
    original_import = builtins.__import__

    def offline_import(name, *args, **kwargs):
        if name == "locust" or name.startswith(("locust.", "tdi_ai_testing.locust")):
            raise AssertionError("Capability inspection must not import runtime modules")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", offline_import)
    return root, distribution, package


def run_check(step):
    source = step["run"].split("python - <<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    exec(compile(source, "<installed-native-capability-check>", "exec"), {})


def test_gate_only_runs_for_native_configuration_before_deploy_setup(capability_step):
    steps, step = capability_step
    assert step["if"] == "env.TDI_LOCUST_PORTAL_SECRET_ARN != ''"
    names = [item["name"] for item in steps]
    assert names.index("Install tdi-ai-testing") < names.index(step["name"])
    assert names.index(step["name"]) < names.index("Set up Terraform") < names.index("Run deploy")


def test_supported_installed_package_passes_without_runtime_imports(capability_step, installed_package, capsys):
    _, step = capability_step
    _, distribution, package = installed_package
    run_check(step)
    distribution.assert_called_once_with("tdi-ai-testing")
    package.locate_file.assert_called_once_with("tdi_ai_testing/locust")
    assert "supports native Locust control" in capsys.readouterr().out


@pytest.mark.parametrize("relative", NATIVE_FILES)
def test_missing_installed_capability_fails_even_with_capable_checkout(
        capability_step, installed_package, relative):
    _, step = capability_step
    root, _, _ = installed_package
    (root / relative).unlink()
    with pytest.raises(SystemExit, match="Select a package_version") as error:
        run_check(step)
    assert relative in str(error.value)


@pytest.mark.parametrize("relative", [name for name in NATIVE_FILES if name.endswith(".tf")])
def test_old_terraform_files_without_native_resources_fail(capability_step, installed_package, relative):
    _, step = capability_step
    root, _, _ = installed_package
    (root / relative).write_text("# Old release has this file but no native capability\n")
    with pytest.raises(SystemExit) as error:
        run_check(step)
    assert relative in str(error.value)
