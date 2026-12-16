#!/usr/bin/env python3
"""Check a Run tests selection before run-selected-tests.yml runs it.

Reads PROJECT_NAME, TEST_ENV, SECRET_NAME_LOCATOR, TESTS and MARKERS from the
environment. On success writes SELECTED_TESTS (the node ids, space-separated),
SELECTED_FILES (their files, one per line) and MARKER_EXPR (the -m expression,
with `not changes_data` added on PROD) to $GITHUB_ENV. On any problem prints
it as a workflow error and exits 1, so nothing runs.

The portal checks the same rules before it dispatches; this holds a dispatch
from anywhere else to them too. Standard library only.
"""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_index import markers  # noqa: E402

PROJECTS = {"okta_one", "okta_one_studio", "okta_one_udp", "external_cs"}
# Each project's test user (the Secrets Manager secret's name) and URL per
# environment: the same tables as run-selected-tests.yml's env: block, for
# local_runner.py. An environment missing here can't be run for that project.
SECRETS = {
    "okta_one": {"dev": "Okta_One_DEV_Credentials", "uat": "Okta_One_UAT_Credentials"},
    "okta_one_studio": {"dev": "Okta_One_Studio_DEV_Credentials", "uat": "Okta_One_Studio_UAT_Credentials"},
    "okta_one_udp": {"dev": "Okta_One_UDP_DEV_Credentials", "uat": "Okta_One_UDP_UAT_Credentials"},
    "external_cs": {"dev": "External_CS_DEV_Credentials", "uat": "External_CS_UAT_Credentials",
                    "prod": "External_CS_PROD_Credentials"},
}
TARGETS = {
    "okta_one": {"dev": "https://one.dev.atko.ai/", "uat": "https://one.uat.atko.ai/"},
    "okta_one_studio": {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai"},
    "okta_one_udp": {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai"},
    "external_cs": {"dev": "https://support.clouditude.com", "uat": "https://support.trexcloud.com",
                    "prod": "https://support.okta.com"},
}
MAX_TESTS = 300
MAX_MARKERS = 300
# A node id: a .py path under bot_tests/, then optional ::Class::test[params].
# Params are kept to what pytest itself generates for ids (no quotes, spaces,
# $, `, ;, |, & …), so nothing here can mean anything to a shell.
NODE = re.compile(r"bot_tests/[A-Za-z0-9_./-]+?(\.py)?(::[A-Za-z_][A-Za-z0-9_]*){0,2}(\[[A-Za-z0-9_.,:=+/@#%-]{0,200}\])?")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# On PROD only read-only tests run.
READ_ONLY = "not changes_data"


class Rejected(ValueError):
    """The selection can't be run; the message says why."""


def fail(msg: str) -> None:
    raise Rejected(msg)


def check_tests(raw: str, project: str, repo: Path) -> list[str]:
    tests = raw.split()
    if not tests:
        fail("No tests were selected.")
    if len(tests) > MAX_TESTS:
        fail(f"At most {MAX_TESTS} paths per run; pick a folder instead of its files.")
    for t in tests:
        if not NODE.fullmatch(t) or ".." in t.split("::")[0].split("/"):
            fail(f"Not a test path this workflow accepts: {t[:120]}")
        path = t.split("::")[0]
        if path.split("/")[1] != project:
            fail(f"{path} isn't in the {project} project.")
        if not (repo / path).exists():
            fail(f"{path} doesn't exist on this branch.")
    return list(dict.fromkeys(tests))


def check_markers(expr: str, known: set[str]) -> str:
    expr = " ".join(expr.split())
    if len(expr) > MAX_MARKERS:
        fail("The label expression is too long.")
    if not re.fullmatch(r"[A-Za-z0-9_() ]*", expr):
        fail("Labels can only be combined with and, or, not and brackets.")
    depth = 0
    for ch in expr:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth < 0:
            fail("The label expression's brackets don't match.")
    if depth:
        fail("The label expression's brackets don't match.")
    for word in WORD.findall(expr):
        if word not in ("and", "or", "not") and word not in known:
            fail(f"Unknown label: {word}")
    return expr


def check(repo: Path, project: str, env: str, has_secret: bool, tests: str, expr: str) -> tuple[list[str], str]:
    """(node ids, the -m expression to run with). Raises Rejected. Also used
    by local_runner.py, so a laptop run is held to the same rules as CI."""
    if project not in PROJECTS:
        fail(f"Unknown project: {project[:60]}")
    if not has_secret:
        fail(f"{project} has no test user for {env.upper()}, so it can't run there.")
    ids = check_tests(tests, project, repo)
    expr = check_markers(expr, set(markers(repo)))
    if env == "prod":
        expr = f"({expr}) and {READ_ONLY}" if expr else READ_ONLY
    return ids, expr


def main() -> int:
    project, env = os.environ.get("PROJECT_NAME", ""), os.environ.get("TEST_ENV", "")
    try:
        tests, expr = check(Path.cwd(), project, env, bool(os.environ.get("SECRET_NAME_LOCATOR")),
                            os.environ.get("TESTS", ""), os.environ.get("MARKERS", ""))
    except Rejected as e:
        print(f"::error title=Selection rejected::{e}")
        return 1
    files = list(dict.fromkeys(t.split("::")[0] for t in tests))
    out = os.environ.get("GITHUB_ENV")
    lines = [f"SELECTED_TESTS={' '.join(tests)}", f"MARKER_EXPR={expr}",
             "SELECTED_FILES<<EOF_FILES", *files, "EOF_FILES"]
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))
    print(f"✅ {len(tests)} path(s) in {project} on {env.upper()}" + (f", -m \"{expr}\"" if expr else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
