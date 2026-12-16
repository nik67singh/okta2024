import shutil
import subprocess
import zipfile

import pytest


@pytest.fixture(scope="session")
def exp():
    from conftest import _load  # noqa: E402
    return _load("export_bundle")


@pytest.fixture
def generated(tmp_path):
    """A fake repo with one generated test folder (text files, a no-newline file, an empty file, a png, a pycache)."""
    repo = tmp_path / "repo"
    folder = repo / "tests" / "generated" / "demo"
    (folder / "__pycache__").mkdir(parents=True)
    (folder / "test_demo_unit.py").write_text("def test_ok():\n    assert 1 + 1 == 2\n")
    (folder / "intake.json").write_text('{"intake_id": "demo"}')  # no trailing newline
    (folder / "__init__.py").write_text("")
    (folder / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00binary")
    (folder / "__pycache__" / "x.cpython-312.pyc").write_bytes(b"junk")
    return repo, folder


INTAKE = {"intake_id": "demo", "feature_description": "Demo feature", "environment": "uat",
          "test_types": ["api", "ui"], "requirements": [{"id": "REQ-01"}], "label": "MOCK"}
BLUEPRINT = {"title": "Demo", "runs": [{"label": "live API", "kind": "live", "command": "pytest tests/generated/demo"}]}


def test_bundle_contains_tests_and_run_docs(exp, generated, tmp_path):
    repo, folder = generated
    result = exp.write_bundle(repo, [folder], tmp_path / "out", "demo", INTAKE, BLUEPRINT)
    with zipfile.ZipFile(result["zip"]) as zf:
        names = sorted(zf.namelist())
        assert names == sorted([
            "tests/generated/demo/__init__.py",
            "tests/generated/demo/intake.json",
            "tests/generated/demo/shot.png",
            "tests/generated/demo/test_demo_unit.py",
            "tests/generated/demo/RUN_TESTS.md",
            "tests/generated/demo/requirements-tests.txt",
        ])
        run_md = zf.read("tests/generated/demo/RUN_TESTS.md").decode()
        assert "ocm auth artifactory" in run_md and "aws sso login --profile okta-bt-ia-devprod-cicd" in run_md
        assert "pip install -r tests/generated/demo/requirements-tests.txt" in run_md
        assert "### live API (live: confirm with the environment owner first)" in run_md
        assert "pytest tests/generated/demo" in run_md
        assert zf.read("tests/generated/demo/requirements-tests.txt").decode() == "tdi-ai-testing[regression-tests]>=0.9.0\n"
    assert result["zip_only"] == ["tests/generated/demo/shot.png"]


def test_same_input_gives_the_same_zip(exp, generated, tmp_path):
    repo, folder = generated
    first = exp.write_bundle(repo, [folder], tmp_path / "a", "demo", INTAKE, BLUEPRINT)
    second = exp.write_bundle(repo, [folder], tmp_path / "b", "demo", INTAKE, BLUEPRINT)
    assert open(first["zip"], "rb").read() == open(second["zip"], "rb").read()


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_patch_applies_cleanly_with_git(exp, generated, tmp_path):
    repo, folder = generated
    result = exp.write_bundle(repo, [folder], tmp_path / "out", "demo", INTAKE, BLUEPRINT)

    target = tmp_path / "clean-clone"
    target.mkdir()
    git = lambda *args: subprocess.run(["git", *args], cwd=target, check=True, capture_output=True, text=True)
    git("init", "-q")
    git("apply", "--check", result["patch"])
    git("apply", result["patch"])

    for rel in result["patched"]:
        original = repo / rel
        expected = original.read_bytes() if original.exists() else None
        applied = (target / rel).read_bytes()
        if expected is not None:
            assert applied == expected, rel
    assert (target / "tests/generated/demo/intake.json").read_text() == '{"intake_id": "demo"}'
    assert (target / "tests/generated/demo/__init__.py").read_text() == ""
    assert not (target / "tests/generated/demo/shot.png").exists()  # binary: zip only


def test_new_file_patch_format(exp):
    assert exp.new_file_patch("a.txt", b"x\ny\n") == (
        "diff --git a/a.txt b/a.txt\nnew file mode 100644\n--- /dev/null\n+++ b/a.txt\n@@ -0,0 +1,2 @@\n+x\n+y\n"
    )
    assert exp.new_file_patch("b.txt", b"z").endswith("+z\n\\ No newline at end of file\n")
