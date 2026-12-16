#!/usr/bin/env python3
"""Tests for GitHub App installation-token mint scopes.

  python3 scripts/test-github-app-token-scope.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "appset-plugin"))

from github_token_scope import installation_token_body  # noqa: E402

SHARED_TEMPLATE = (
    ROOT
    / "k8s/charts/agents-platform-workflow-templates/templates/shared-workflow-templates.yaml"
)
DEPLOYMENT = ROOT / "k8s/base/appset-plugin/deployment.yaml"
SCAN_ROOTS = [ROOT / "k8s", ROOT / "appset-plugin"]

failures: list[str] = []


def check(cond: bool, message: str) -> None:
    if cond:
        print(f"  PASS  {message}")
    else:
        print(f"  FAIL  {message}")
        failures.append(message)


def shared_builder_script() -> str:
    text = SHARED_TEMPLATE.read_text()
    start = text.index("# ---- Build the scoping body")
    end = text.index("# ---- Mint", start)
    block = text[start:end]
    block = re.sub(
        r"^(\s*)SCOPE_REPOS='[^']*'",
        r'\1SCOPE_REPOS="$TEST_REPOS"',
        block,
        count=1,
        flags=re.M,
    )
    block = re.sub(
        r"^(\s*)SCOPE_PERMS='[^']*'",
        r'\1SCOPE_PERMS="$TEST_PERMS"',
        block,
        count=1,
        flags=re.M,
    )
    return "set -euo pipefail\n" + block + '\nprintf \'%s\\n\' "$REQ_BODY"\n'


def run_shared_builder(repos: str, permissions: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", shared_builder_script()],
        text=True,
        capture_output=True,
        env={**os.environ, "TEST_REPOS": repos, "TEST_PERMS": permissions},
        check=False,
    )


def test_python_body() -> None:
    print("installation_token_body")
    check(installation_token_body("", "") == {}, "empty inputs omit both fields")
    check(
        installation_token_body("", '{"contents":"read"}')
        == {"permissions": {"contents": "read"}},
        "permissions only when repos are empty",
    )
    check(
        installation_token_body("atko-bt/okta-one", "")
        == {"repositories": ["okta-one"]},
        "owner prefix is stripped and permissions omitted when empty",
    )
    check(
        installation_token_body(
            " atko-bt/okta-one , atko-bt/okta-one-studio ",
            '{"pull_requests":"read"}',
        )
        == {
            "repositories": ["okta-one", "okta-one-studio"],
            "permissions": {"pull_requests": "read"},
        },
        "comma list trims whitespace and strips every owner prefix",
    )
    for repos, perms, label in (
        (" , ", '{"contents":"read"}', "whitespace-only repos"),
        ("okta-one", "not-json", "invalid permissions JSON"),
        ("okta-one", "[]", "permissions array"),
        ("okta-one", "{}", "empty permissions object"),
        ("okta-one", "null", "permissions null"),
        ("okta-one", '"contents"', "permissions string"),
    ):
        try:
            installation_token_body(repos, perms)
        except ValueError:
            check(True, f"rejects {label}")
        else:
            check(False, f"rejects {label}")


def test_shared_template_matches_python() -> None:
    print("shared generate-github-token builder")
    cases = [
        ("", ""),
        ("", '{"contents":"read"}'),
        ("atko-bt/okta-one", '{"statuses":"write"}'),
        (
            "atko-bt/okta-one, atko-bt/okta-one-studio,rag-infra",
            '{"pull_requests":"write","statuses":"write"}',
        ),
        ("okta-one", ""),
        (
            "https://github.com/atko-bt/bt-devprod-ai-platform-internal.git",
            '{"contents":"read"}',
        ),
    ]
    for repos, perms in cases:
        proc = run_shared_builder(repos, perms)
        expected = installation_token_body(repos, perms)
        got_lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
        check(
            proc.returncode == 0 and got_lines and json.loads(got_lines[-1]) == expected,
            f"bash matches python for repos={repos!r} perms={perms!r}"
            + ("" if proc.returncode == 0 else f" rc={proc.returncode} stderr={proc.stderr!r}"),
        )
    for repos, perms, label in (
        (" , ", '{"contents":"read"}', "whitespace-only repos"),
        ("okta-one", "not-json", "invalid permissions JSON"),
        ("okta-one", "[]", "permissions array"),
        ("okta-one", "{}", "empty permissions object"),
    ):
        proc = run_shared_builder(repos, perms)
        check(proc.returncode != 0, f"bash rejects {label}")


def test_inline_scope_bodies_are_derived() -> None:
    print("inline SCOPE_BODY expressions")
    sample_repo = "atko-bt/example-repo-from-config"
    for path in SCAN_ROOTS[0].rglob("*.yaml"):
        text = path.read_text()
        for line in text.splitlines():
            if "SCOPE_BODY=$(jq" not in line:
                continue
            stripped = line.strip()
            env = {
                **os.environ,
                "REPO": sample_repo,
                "REPO_NAME": sample_repo.rsplit("/", 1)[-1],
                "SCOPE_REPOS": '["example-repo-from-config","another-repo"]',
            }
            proc = subprocess.run(
                ["bash", "-c", "set -euo pipefail\n" + stripped + "\nprintf '%s\\n' \"$SCOPE_BODY\""],
                text=True,
                capture_output=True,
                env=env,
                check=False,
            )
            label = f"{path.relative_to(ROOT)}: {stripped}"
            if proc.returncode != 0:
                check(False, f"jq scope body runs: {label} stderr={proc.stderr!r}")
                continue
            body = json.loads(proc.stdout.strip().splitlines()[-1])
            repos = body.get("repositories") or []
            check(
                repos
                and "example-repo-from-config" in repos
                and all("/" not in name for name in repos),
                f"scope follows the input repo ({path.relative_to(ROOT)})",
            )
            check("permissions" in body and body["permissions"], f"scope sets permissions ({path.relative_to(ROOT)})")


def test_no_hardcoded_mint_repo() -> None:
    print("mint sites do not hardcode a repository")
    literal = re.compile(r"""SCOPE_BODY\s*=\s*['"]\{""")
    embedded = re.compile(r'"repositories"\s*:\s*\[\s*"')
    seen = False
    for root in SCAN_ROOTS:
        for path in root.rglob("*"):
            if path.suffix not in {".yaml", ".yml", ".py"} or not path.is_file():
                continue
            text = path.read_text()
            if "access_tokens" not in text and "SCOPE_BODY" not in text and "generate-github-token" not in text:
                continue
            seen = True
            check(
                literal.search(text) is None,
                f"no literal SCOPE_BODY JSON in {path.relative_to(ROOT)}",
            )
            check(
                embedded.search(text) is None,
                f"no hardcoded repositories array in {path.relative_to(ROOT)}",
            )
    check(seen, "found mint sites to scan")


def test_every_mint_is_scoped() -> None:
    print("every mint passes repositories and permissions")
    for path in SCAN_ROOTS[0].rglob("*.yaml"):
        lines = path.read_text().splitlines()
        rel = path.relative_to(ROOT)
        for i, line in enumerate(lines):
            if "access_tokens" not in line:
                continue
            window = "\n".join(lines[max(0, i - 30) : i + 8])
            check(
                "-d " in window or "json=" in window or "json:" in window,
                f"{rel}:{i + 1} sends a request body",
            )
        for i, line in enumerate(lines):
            if "template: generate-github-token" not in line:
                continue
            collected: list[str] = []
            for follow in lines[i + 1 : i + 40]:
                if re.match(r"\s*- - name: ", follow):
                    break
                if re.match(r"\s*- name: (?!repositories\b|permissions\b)", follow):
                    break
                collected.append(follow)
            blob = "\n".join(collected)
            check("name: repositories" in blob, f"{rel}:{i + 1} passes repositories")
            check("name: permissions" in blob, f"{rel}:{i + 1} passes permissions")


def test_repo_parameter_is_declared() -> None:
    print("repo parameter exists wherever a mint reads it")
    ref = re.compile(r"workflow\.parameters\.repo(?![\w-])")
    for path in (ROOT / "k8s").rglob("*.yaml"):
        text = path.read_text()
        if not ref.search(text):
            continue
        declared = any(re.match(r"\s*- name: repo(\s|$)", line) for line in text.splitlines())
        check(declared, f"{path.relative_to(ROOT)} declares parameter repo")


def test_storybook_can_clone_the_platform_repo() -> None:
    print("storybook platform clone")
    text = (
        ROOT / "k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-storybook.yaml"
    ).read_text()
    helm = text.split("- name: helm-deploy", 1)[1].split("- name: github-comment-ready", 1)[0]
    check("generate-platform-token.outputs.parameters.github-token" in helm, "helm-deploy uses the platform token")
    check("generate-github-token.outputs" not in helm, "helm-deploy does not reuse the PR-comment token")
    platform = text.split("- name: generate-platform-token", 1)[1].split("- name: check-storybook", 1)[0]
    check("platform-repo-url" in platform, "platform token follows platform-repo-url")
    check('{"contents":"read"}' in platform, "platform token is contents:read")


def test_plugin_config_and_fail_closed() -> None:
    print("appset plugin config")
    dep = DEPLOYMENT.read_text()
    check("name: GITHUB_TOKEN_REPOS" in dep, "deployment exposes GITHUB_TOKEN_REPOS")
    check(
        'name: GITHUB_TOKEN_PERMISSIONS' in dep and '{"contents":"read"}' in dep,
        "deployment sets contents:read",
    )
    main = (ROOT / "appset-plugin/main.py").read_text()
    check("installation_token_body(" in main, "plugin delegates the body to github_token_scope")
    check("unscoped token" not in main, "invalid config does not fall open to an unscoped token")
    dockerfile = (ROOT / "appset-plugin/Dockerfile").read_text()
    check("github_token_scope.py" in dockerfile, "image copies github_token_scope.py")


def main() -> int:
    test_python_body()
    test_shared_template_matches_python()
    test_inline_scope_bodies_are_derived()
    test_no_hardcoded_mint_repo()
    test_every_mint_is_scoped()
    test_repo_parameter_is_declared()
    test_storybook_can_clone_the_platform_repo()
    test_plugin_config_and_fail_closed()
    print()
    if failures:
        print(f"{len(failures)} failed")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
