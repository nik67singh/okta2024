# Copied unchanged from atko-bt/tdi-regression-tests-ai-agents
# scripts/portal/test_index.py, so the portal indexes the repo exactly as the
# test repo's own portal-test-index.yml does. Keep the two in step; the
# portal's tests check they match (tests/test_run_tests.py).
#!/usr/bin/env python3
"""Write the test index for the TDI portal's Run tests tab.

The portal can't read this repo's files (its GitHub App has no Contents: read),
so this script lists every test here and the workflow publishes the list to
S3, where the portal reads it (portal-test-index.yml).

Read from the source with `ast`, not `pytest --collect-only`: collecting
imports every conftest, which needs the framework, AWS credentials and some
suites' secrets. A parametrized test is listed once (its node id runs every
case), with the number of cases when they're written out literally.

Output: {"schema": 1, "generated_at": <unix>, "commit": sha, "markers":
{name: description}, "tests": [{"id", "project", "file", "cls", "name",
"doc", "markers", "params", "skip"}]}. id is the pytest node id
(bot_tests/x/test_y.py::TestZ::test_w), what run-selected-tests.yml accepts.

Standard library only: the workflow runs it without installing dependencies.
"""

import argparse
import ast
import configparser
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = 1
ROOT = "bot_tests"
SKIP_DIRS = {"data", "reports", "__pycache__", ".pytest_cache"}
# Decorators that aren't labels someone would pick tests by.
NOT_LABELS = {"parametrize", "asyncio", "usefixtures", "filterwarnings", "skip", "skipif", "xfail", "timeout",
              "dependency", "order", "flaky"}
MAX_DOC = 160


def _mark(node: ast.expr) -> tuple[str, ast.Call | None] | None:
    """("smoke", None) for @pytest.mark.smoke, ("parametrize", call) for
    @pytest.mark.parametrize(...); None for anything else."""
    call = node if isinstance(node, ast.Call) else None
    target = call.func if call else node
    parts = []
    while isinstance(target, ast.Attribute):
        parts.append(target.attr)
        target = target.value
    if isinstance(target, ast.Name):
        parts.append(target.id)
    parts.reverse()
    if len(parts) >= 3 and parts[-3:-1] == ["pytest", "mark"] or len(parts) == 2 and parts[0] == "mark":
        return parts[-1], call
    return None


def _marks(nodes) -> list[tuple[str, ast.Call | None]]:
    out = []
    for node in nodes:
        # pytestmark = [pytest.mark.a, pytest.mark.b] or a single mark
        items = node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node]
        out += [m for m in (_mark(i) for i in items) if m]
    return out


def _cases(call: ast.Call) -> int:
    """How many cases a parametrize writes out; 0 when they're computed."""
    if len(call.args) >= 2 and isinstance(call.args[1], (ast.List, ast.Tuple)):
        return len(call.args[1].elts)
    return 0


def _doc(node) -> str:
    doc = (ast.get_docstring(node) or "").strip().splitlines()
    return (doc[0] if doc else "")[:MAX_DOC]


def _test(rel: str, cls: str, fn, inherited: list) -> dict:
    marks = inherited + _marks(fn.decorator_list)
    params = 1
    for name, call in marks:
        if name == "parametrize" and call is not None:
            params *= _cases(call) or 1
    labels = sorted({name for name, _ in marks if name not in NOT_LABELS})
    return {
        "id": f"{rel}::{cls}::{fn.name}" if cls else f"{rel}::{fn.name}",
        "project": rel.split("/")[1],
        "file": rel,
        "cls": cls,
        "name": fn.name,
        "doc": _doc(fn),
        "markers": labels,
        "params": params,
        "skip": any(name == "skip" for name, _ in marks),
    }


def tests_in(path: Path, rel: str) -> list[dict]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    except (SyntaxError, UnicodeDecodeError) as e:
        print(f"::warning file={rel}::not indexed: {e}", file=sys.stderr)
        return []
    module = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets):
            module = _marks([node.value])
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            out.append(_test(rel, "", node, module))
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            inherited = module + _marks(node.decorator_list)
            for item in node.body:
                if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in item.targets):
                    inherited = inherited + _marks([item.value])
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    out.append(_test(rel, node.name, item, inherited))
    return out


def markers(repo: Path) -> dict[str, str]:
    """Registered markers and their descriptions, from every pytest.ini."""
    out = {}
    for ini in [repo / "pytest.ini", *sorted((repo / ROOT).rglob("pytest.ini"))]:
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(ini, encoding="utf-8")
        except configparser.Error:
            continue
        for line in cp.get("pytest", "markers", fallback="").splitlines():
            name, _, desc = line.strip().partition(":")
            name = name.split("(")[0].strip()
            if name and name not in out:
                out[name] = desc.strip()
    return out


def build(repo: Path) -> dict:
    tests = []
    # smoke_*.py too: pytest.ini doesn't collect them, but the smoke workflows
    # pass them by path, and pytest runs a file given by path whatever its name.
    for path in sorted({*(repo / ROOT).rglob("test_*.py"), *(repo / ROOT).rglob("smoke_*.py")}):
        rel = path.relative_to(repo).as_posix()
        if SKIP_DIRS & set(rel.split("/")):
            continue
        tests += tests_in(path, rel)
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    return {"schema": SCHEMA, "generated_at": int(time.time()), "commit": os.environ.get("GITHUB_SHA", commit),
            "markers": markers(repo), "tests": tests}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--repo", default=".", help="the repo root (default: .)")
    p.add_argument("--out", required=True, help="where to write the JSON")
    args = p.parse_args()
    index = build(Path(args.repo).resolve())
    Path(args.out).write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    projects = sorted({t["project"] for t in index["tests"]})
    print(f"Indexed {len(index['tests'])} tests in {len(projects)} projects ({', '.join(projects)}).")
    return 0 if index["tests"] else 1


if __name__ == "__main__":
    sys.exit(main())
