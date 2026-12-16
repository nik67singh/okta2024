"""Run tests tab: selection rules, the tree, labels, fixes (no AWS or GitHub)."""

import base64
from pathlib import Path

import pytest

from tdi_portal import test_fixes as tf
from tdi_portal import test_runs as tr

TEST_REPO = Path(__file__).parents[2] / "tdi-regression-tests-ai-agents"


def _tests():
    return [
        {"id": "bot_tests/okta_one/smoke/test_a.py::test_one", "project": "okta_one", "file": "bot_tests/okta_one/smoke/test_a.py",
         "cls": "", "name": "test_one", "doc": "", "markers": ["smoke"], "params": 1, "skip": False},
        {"id": "bot_tests/okta_one/smoke/test_a.py::test_two", "project": "okta_one", "file": "bot_tests/okta_one/smoke/test_a.py",
         "cls": "", "name": "test_two", "doc": "", "markers": ["smoke", "slow"], "params": 1, "skip": False},
        {"id": "bot_tests/okta_one/ui/test_b.py::test_three", "project": "okta_one", "file": "bot_tests/okta_one/ui/test_b.py",
         "cls": "", "name": "test_three", "doc": "", "markers": ["ui"], "params": 1, "skip": False},
        {"id": "bot_tests/okta_one/smoke/smoke_c.py::test_four", "project": "okta_one", "file": "bot_tests/okta_one/smoke/smoke_c.py",
         "cls": "", "name": "test_four", "doc": "", "markers": [], "params": 1, "skip": False},
    ]


@pytest.mark.parametrize("expr,markers,expected", [
    ("smoke", ["smoke"], True), ("smoke and not slow", ["smoke", "slow"], False), ("not smoke or ui", ["smoke", "ui"], True),
    ("(smoke or ui) and not slow", ["ui"], True), ("not (a or b)", ["b"], False), ("a and", ["a"], False), ("", [], True),
    ("a or b and c", ["a"], True), ("(a or b) and c", ["a"], False),
])
def test_marker_expressions_match_like_pytest(expr, markers, expected):
    assert tr.matches(expr, markers) is expected


@pytest.mark.parametrize("expr", ["smoke; rm -rf /", "smoke and $(id)", "(smoke", "smoke)", "bogus"])
def test_marker_expressions_the_workflow_wouldnt_accept_are_refused(expr):
    with pytest.raises(tr.SelectionError):
        tr.check_marker_expr(expr, {"smoke", "slow"})


def test_prod_never_runs_tests_that_change_data():
    assert tr.effective_expr("", "prod") == "not changes_data"
    assert tr.effective_expr("smoke", "prod") == "(smoke) and not changes_data"
    assert tr.effective_expr("smoke", "uat") == "smoke"


@pytest.mark.parametrize("project,env,paths", [
    ("okta_one", "prod", ["bot_tests/okta_one/"]),          # no PROD test user
    ("okta_one", "dev", ["bot_tests/external_cs/"]),        # another project's tests
    ("okta_one", "dev", ["bot_tests/okta_one/x.py;id"]),    # shell syntax
    ("okta_one", "dev", ["bot_tests/okta_one/../../etc"]),  # path tricks
    ("okta_one", "dev", []),
])
def test_selections_the_workflow_wouldnt_accept_are_refused(project, env, paths):
    with pytest.raises(tr.SelectionError):
        tr.check_selection(project, env, paths, "", set())


def test_the_shortest_paths_run_exactly_the_selection():
    tree = tr.build_tree(_tests(), "okta_one")
    root = "bot_tests/okta_one/"
    every = set(tree[root].tests)
    # Everything but a folder holding a smoke_*.py file collapses to the root;
    # that folder is listed by file, since pytest only collects smoke_*.py by path.
    paths = tr.paths_for(every, tree, root)
    assert "bot_tests/okta_one/ui/" in paths and "bot_tests/okta_one/smoke/smoke_c.py" in paths
    assert tr.paths_for({"bot_tests/okta_one/smoke/test_a.py::test_one"}, tree, root) == ["bot_tests/okta_one/smoke/test_a.py::test_one"]
    both = {"bot_tests/okta_one/smoke/test_a.py::test_one", "bot_tests/okta_one/smoke/test_a.py::test_two"}
    assert tr.paths_for(both, tree, root) == ["bot_tests/okta_one/smoke/test_a.py"]


def test_the_terminal_command_names_the_secret_never_its_values():
    cmd = tr.command("okta_one", "uat", ["bot_tests/okta_one/smoke/"], "smoke", "4")
    assert "SECRET_NAME_LOCATOR=Okta_One_UAT_Credentials" in cmd and "-n 4" in cmd and "-m smoke" in cmd


@pytest.mark.parametrize("link,key", [
    ("https://tdi-devprod-portal.atko.ai/reports/ci/okta_one/uat/ui_test/2026-11-02T01-00-00.000Z/r.html",
     "okta_one/uat/ui_test/2026-11-02T01-00-00.000Z/r.html"),
    ("<https://d1abc.cloudfront.net/okta_one/uat/ui_test/2026-11-02T01-00-00.000Z/r.html?Expires=1&Signature=x|View report>",
     "okta_one/uat/ui_test/2026-11-02T01-00-00.000Z/r.html"),
    ("/api/report?key=external_cs%2Fdev%2Fsmoke_test%2Frun%2Fr.html", "external_cs/dev/smoke_test/run/r.html"),
])
def test_report_links_from_the_portal_and_slack_name_the_report(link, key):
    assert tf.report_key_from_link(link) == key


@pytest.mark.parametrize("link", ["hello", "https://evil.example/../../etc/passwd", ""])
def test_anything_else_isnt_a_report(link):
    with pytest.raises(tf.FixError):
        tf.report_key_from_link(link)


def test_edits_apply_only_when_their_text_is_in_the_file_once():
    path = "bot_tests/okta_one/x/test_a.py"
    files = {path: "def test_a(page):\n    assert page.title == 'Old'\n"}
    changed, failed = tf.apply_edits(files, [
        {"path": path, "find": "'Old'", "replace": "'New'"},
        {"path": path, "find": "missing", "replace": "x"},
        {"path": ".github/workflows/x.yml", "find": "a", "replace": "b"},
    ])
    assert changed[path].endswith("== 'New'\n") and len(failed) == 2
    patch = tf.make_patch(files, changed)
    assert tf.check_patch(patch) == [path]


def test_a_fix_pr_never_touches_anything_outside_bot_tests():
    patch = "diff --git a/.github/workflows/x.yml b/.github/workflows/x.yml\n--- a/.github/workflows/x.yml\n+++ b/.github/workflows/x.yml\n@@ -1 +1 @@\n-a\n+b\n"
    with pytest.raises(tf.FixError):
        tf.check_patch(patch)


def test_fix_pr_inputs_round_trip():
    inputs = tf.dispatch_inputs("a" * 40, "portal-fix/me/x-1", "Fix x", "body", "patch\n", "me@okta.com")
    assert base64.b64decode(inputs["patch_b64"]).decode() == "patch\n" and inputs["base"] == "a" * 40


def test_the_failing_cases_traceback_is_split_out_of_the_runner_log():
    log = ("=== FAILURES ===\n___ test_a ___\nE   AssertionError: a\n___ test_b ___\nE   AssertionError: b\n=== short summary ===\n")
    f = tf.failure_from_local("okta_one", "dev", [{"id": "bot_tests/okta_one/t.py::test_b", "message": ""}], log,
                              {"bot_tests/okta_one/t.py::test_b": {"url": "u", "title": "t", "aria": "- button \"Go\""}})
    text = f["cases"][0]["text"]
    assert "AssertionError: b" in text and "AssertionError: a" not in text and 'button "Go"' in text


@pytest.mark.skipif(not (TEST_REPO / "scripts/portal/test_index.py").exists(), reason="no test repo checkout")
def test_the_vendored_index_script_matches_the_test_repo():
    from tdi_portal.vendor import test_index
    ours = Path(test_index.__file__).read_text(encoding="utf-8").split("\n", 4)[4]
    assert ours == (TEST_REPO / "scripts/portal/test_index.py").read_text(encoding="utf-8")


def test_a_fix_pr_may_only_change_its_own_projects_folder():
    patch = ("diff --git a/bot_tests/external_cs/x.py b/bot_tests/external_cs/x.py\n--- a/bot_tests/external_cs/x.py\n"
             "+++ b/bot_tests/external_cs/x.py\n@@ -1 +1 @@\n-a\n+b\n")
    assert tf.check_patch(patch, "external_cs") == ["bot_tests/external_cs/x.py"]
    with pytest.raises(tf.FixError, match="only change files under bot_tests/okta_one/"):
        tf.check_patch(patch, "okta_one")


def test_a_deleted_or_renamed_file_outside_the_project_is_refused():
    patch = ("diff --git a/bot_tests/external_cs/x.py b/bot_tests/external_cs/x.py\ndeleted file mode 100644\n"
             "--- a/bot_tests/external_cs/x.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-a\n"
             "diff --git a/bot_tests/okta_one/y.py b/bot_tests/okta_one/y.py\n--- a/bot_tests/okta_one/y.py\n"
             "+++ b/bot_tests/okta_one/y.py\n@@ -1 +1 @@\n-a\n+b\n")
    with pytest.raises(tf.FixError):
        tf.check_patch(patch, "okta_one")


def test_the_code_looked_up_for_a_fix_is_only_the_failures_projects(monkeypatch):
    failure = {"source": "upload", "project": "okta_one", "env": "", "test": "", "run_folder": "", "report_key": "",
               "commit": "", "logs": [], "code_files": [],
               "cases": [{"name": "test_x", "text": "bot_tests/external_cs/t.py::test_x"}]}
    monkeypatch.setattr(tf, "_from_github", lambda f, names, printed: {
        "bot_tests/external_cs/t.py": "def test_x():\n    pass\n", "bot_tests/okta_one/t.py": "def test_x():\n    pass\n"})
    monkeypatch.setattr(tf, "_github_file", lambda path, ref: None)
    monkeypatch.setattr(tf, "_repo_checkout", lambda: None)
    assert list(tf.locate(failure)) == ["bot_tests/okta_one/t.py"]


def test_an_upload_from_an_unknown_project_isnt_looked_up(monkeypatch):
    monkeypatch.setattr(tf, "_repo_checkout", lambda: None)
    failure = {"source": "upload", "project": "", "env": "", "test": "", "run_folder": "", "report_key": "", "commit": "",
               "logs": [], "code_files": [], "cases": [{"name": "test_x", "text": "suite/t.py::test_x"}]}
    assert tf._from_github(failure, ["test_x"], {}) == {}


def test_labels_alone_keep_smoke_files_explicit():
    tree = tr.build_tree(_tests(), "okta_one")
    paths = tr.paths_for(set(tree["bot_tests/okta_one/"].tests), tree, "bot_tests/okta_one/")
    assert "bot_tests/okta_one/smoke/smoke_c.py" in paths
