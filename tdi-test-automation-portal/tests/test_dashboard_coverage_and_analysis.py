"""Tests for the Dashboard's Test coverage table and the frequent failures' AI analysis.

Reports are made up and S3 and Bedrock are replaced with fakes, so no AWS
access, model call or running server is needed.
"""

import html
import io
import json

import pytest

from tdi_portal import failure_analysis, s3_reports
from tdi_portal.pages.dashboard import ALL, TEST_LABELS, ReportsState, _cutoff


def report(project="okta_one", env="uat", test="ui_test", days_ago=0, run="run1", failed_tests=()):
    return {
        "project": project,
        "env": env,
        "test": test,
        "uploaded_at": _cutoff(days_ago),
        "status": "Failed" if failed_tests else "Passed",
        "status_detail": "",
        "duration_s": 1,
        "score": -1,
        "failed_tests": list(failed_tests),
        "key": f"{project}/{env}/{test}/{run}/report.html",
        "link": f"/api/report?key={run}",
        "uploaded": "",
    }


@pytest.fixture
def state():
    return ReportsState(_reflex_internal_init=True)


# ---- Test coverage table ----


def test_coverage_marks_each_test_a_project_has_reported(state):
    state._reports = [report("okta_one", "dev", "ui_test"), report("okta_one", "uat", "smoke_test"),
                      report("external_cs", "dev", "security_test")]
    rows = {row["project"]: row for row in state.coverage}
    assert set(rows) == {"Okta One", "External CS"}
    assert rows["Okta One"]["ui_test"] == "yes"
    assert rows["Okta One"]["smoke_test"] == "yes"
    assert rows["Okta One"]["security_test"] == "no"
    assert rows["External CS"]["security_test"] == "yes"
    assert rows["External CS"]["ui_test"] == "no"


def test_coverage_has_a_column_for_every_standard_test(state):
    state._reports = [report()]
    assert set(state.coverage[0]) == {"project", *TEST_LABELS}


def test_coverage_ignores_env(state):
    # A test reported only in PROD still counts: the table has no env column.
    state._reports = [report("okta_one", "prod", "pr_gate_test")]
    assert state.coverage[0]["pr_gate_test"] == "yes"


def test_coverage_ignores_the_date_range(state):
    # Like the Tests dropdown: a smoke run from 60 days ago is still coverage.
    state._reports = [report("okta_one", "uat", "smoke_test", days_ago=60)]
    state.days_filter = "7"
    assert state.coverage[0]["smoke_test"] == "yes"


def test_non_standard_test_folders_are_not_columns(state):
    state._reports = [report("external_cs", "dev", "integration_test")]
    assert "integration_test" not in state.coverage[0]
    assert all(state.coverage[0][t] == "no" for t in TEST_LABELS)


def test_coverage_shows_on_the_default_view(state):
    state._reports = [report()]
    assert (state.project_filter, state.env_filter, state.test_filter) == (ALL, ALL, ALL)
    assert state.show_coverage is True


@pytest.mark.parametrize(
    "change_filter",
    [
        lambda s: s.set_project_filter("okta_one"),
        lambda s: s.set_env_filter("uat"),
        lambda s: s.set_test_filter("ui_test"),
    ],
    ids=["project", "env", "test"],
)
def test_coverage_hides_when_any_filter_is_set(state, change_filter):
    state._reports = [report()]
    change_filter(state)
    assert state.show_coverage is False


def test_days_filter_does_not_hide_coverage(state):
    state._reports = [report()]
    state.set_days_filter("30")
    assert state.show_coverage is True


def test_no_coverage_before_reports_load(state):
    assert state.show_coverage is False


def test_banner_shows_the_filtered_pass_rate_reports_failed_and_duration(state):
    state._reports = [report(), {**report(), "status": "Failed"}, report("external_cs", days_ago=5)]
    stats = {s["label"]: s for s in state.stats}
    assert list(stats) == ["Pass rate", "Reports", "Failed", "Avg duration"]
    assert stats["Reports"]["value"] == "2" and stats["Failed"]["value"] == "1"
    assert stats["Pass rate"]["value"] == "50.0%"
    # Compared with the 24 hours before: no reports there, so no change is shown,
    # and the note says how far back the reports go.
    assert stats["Reports"]["delta"] == "" and stats["Reports"]["note"].startswith("no reports before ")


def test_banner_follows_the_filters(state):
    state._reports = [report("okta_one"), report("external_cs"), {**report("external_cs"), "status": "Failed"}]
    state.set_project_filter("external_cs")
    assert {s["label"]: s["value"] for s in state.stats}["Reports"] == "2"


def test_banner_change_vs_the_prior_window(state):
    # 2 reports today, 1 in the 24 hours before (1.5 days ago).
    state._reports = [report(), report(), report(days_ago=1.5)]
    reports = next(s for s in state.stats if s["label"] == "Reports")
    assert reports["delta"] == "▲ 1" and reports["note"] == "vs prior 24h"


def test_banner_stats_carry_a_sparkline_of_the_range(state):
    # 24 hours: one point per hour, so reports in two different hours give a line.
    state._reports = [report(), {**report(), "uploaded_at": _cutoff(0.5)}]
    tiles = {s["label"]: s for s in state.stats}
    assert tiles["Reports"]["spark"].startswith("M0.0,")


def test_no_sparkline_with_one_point(state):
    state.days_filter = "all"
    state._reports = [report()]
    assert all(s["spark"] == "" for s in state.stats)


# ---- collapsing the failure cards ----


def test_failure_cards_start_open(state):
    assert state.collapsed_cards == []


def test_a_card_collapses_and_opens_again(state):
    state.toggle_card("frequent")
    assert state.collapsed_cards == ["frequent"]
    state.toggle_card("recent")
    assert state.collapsed_cards == ["frequent", "recent"]
    state.toggle_card("frequent")
    assert state.collapsed_cards == ["recent"]


# ---- frequent failures: report keys for the analysis ----


def test_frequent_failure_keeps_one_report_per_run_newest_first(state):
    # Newest first, as s3_reports returns them; run2 holds two reports listing the failure.
    state.days_filter = "7"
    state._reports = [
        report(run="run3", days_ago=0, failed_tests=["test_login"]),
        {**report(run="run2", days_ago=1, failed_tests=["test_login"]), "key": "okta_one/uat/ui_test/run2/a.html"},
        {**report(run="run2", days_ago=1, failed_tests=["test_login"]), "key": "okta_one/uat/ui_test/run2/b.html"},
        report(run="run1", days_ago=2, failed_tests=["test_login"]),
    ]
    (case,) = state._frequent_cases
    assert case["keys"] == [
        "okta_one/uat/ui_test/run3/report.html",
        "okta_one/uat/ui_test/run2/a.html",
        "okta_one/uat/ui_test/run1/report.html",
    ]
    assert case["id"] == "case:okta_one/uat/ui_test/test_login"


def test_browser_list_leaves_out_the_report_keys(state):
    state._reports = [report(run="run2", failed_tests=["test_x"]), report(run="run1", days_ago=1, failed_tests=["test_x"])]
    (item,) = state.frequent_failures
    assert "keys" not in item
    assert item["id"] == "case:okta_one/uat/ui_test/test_x"
    assert item["open"] is False and item["analysis_state"] == ""


# ---- picking the failing case out of a report ----


def pytest_html(tests: dict) -> str:
    blob = html.escape(json.dumps({"tests": tests}), quote=True)
    return f'<html><body><div id="data-container" data-jsonblob="{blob}"></div></body></html>'


def test_case_text_takes_the_pytest_html_traceback():
    page = pytest_html({
        "tests/test_a.py::test_login": [{"result": "Failed", "log": "E   AssertionError: no chat button"}],
        "tests/test_a.py::test_other": [{"result": "Failed", "log": "E   unrelated"}],
    })
    # The test id is kept: it says which file the test is in.
    assert failure_analysis.case_text(page, "test_login") == "tests/test_a.py::test_login\nE   AssertionError: no chat button"


def test_case_text_skips_passed_runs_of_the_case():
    page = pytest_html({"t.py::test_login": [{"result": "Passed", "log": "ok"}, {"result": "Failed", "log": "boom"}]})
    assert failure_analysis.case_text(page, "test_login") == "t.py::test_login\nboom"


def test_case_text_card_report_starts_at_the_case_card():
    # The name appears twice: in the "Failed tests" list at the top, then on its card.
    page = (
        '<style>.x{}</style><div class="failed-list"><a href="#card-0">test_login</a></div>'
        '<div class="card fail"><span class="test-name">test_login</span>'
        '<img src="data:image/png;base64,AAAA"><div class="error-box"><pre>TimeoutError: page.click</pre></div></div>'
    )
    text = failure_analysis.case_text(page, "test_login")
    assert text.startswith("test_login")
    assert "TimeoutError: page.click" in text
    assert "base64,AAAA" not in text and ".x{}" not in text and "<" not in text


def test_case_text_card_report_stops_at_the_next_case():
    # Two failing cards with different errors: test_a's text must not carry test_b's.
    page = (
        '<div class="failed-list"><a href="#card-0">test_a</a><a href="#card-1">test_b</a></div>'
        '<div class="card fail" id="card-0"><div class="card-header"><span class="test-name">test_a</span></div>'
        '<div class="error-box"><pre>error A: login timed out</pre></div></div>'
        '<div class="card fail" id="card-1"><div class="card-header"><span class="test-name">test_b</span></div>'
        '<div class="error-box"><pre>error B: wrong answer</pre></div></div>'
    )
    a, b = failure_analysis.case_text(page, "test_a"), failure_analysis.case_text(page, "test_b")
    assert "error A" in a and "error B" not in a
    assert "error B" in b and "error A" not in b


def test_case_text_does_not_take_a_longer_names_card():
    page = ('<div class="card fail"><span class="test-name">test_ab</span><pre>error AB</pre></div>'
            '<div class="card fail"><span class="test-name">test_a</span><pre>error A</pre></div>'
            '<div class="card pass"><span class="test-name">test_abc</span></div>')
    text = failure_analysis.case_text(page, "test_a")
    assert "error A" in text and "error AB" not in text


def test_case_text_finds_a_parametrised_case_by_its_bare_name():
    text = failure_analysis.case_text("<p>Summary</p><div>test_login TimeoutError</div>", "test_login[guest]")
    assert text == "test_login TimeoutError"


def test_case_text_falls_back_to_the_whole_report():
    assert failure_analysis.case_text("<p>Run summary</p>", "test_missing") == "Run summary"


def test_run_text_gives_each_failing_case_its_traceback():
    page = pytest_html({
        "t.py::test_a": [{"result": "Failed", "log": "E   error A"}],
        "t.py::test_b": [{"result": "Failed", "log": "E   error B"}],
        "t.py::test_ok": [{"result": "Passed", "log": "fine"}],
    })
    text = failure_analysis.run_text(page, ["test_a", "test_b"])
    assert "[test_a]\nt.py::test_a\nE   error A" in text and "[test_b]\nt.py::test_b\nE   error B" in text
    assert "fine" not in text


def test_run_text_shares_the_budget_between_cases():
    page = pytest_html({f"t.py::test_{i}": [{"result": "Failed", "log": "x" * 9000}] for i in range(2)})
    text = failure_analysis.run_text(page, ["test_0", "test_1"])
    # Each case gets half, including its "t.py::test_0" id line.
    share = failure_analysis.MAX_CHARS_PER_REPORT // 2
    assert text.count("x") == 2 * (share - len("t.py::test_0\n"))


def test_run_text_without_case_names_is_the_whole_report():
    assert failure_analysis.run_text("<p>3 checks failed</p>", []) == "3 checks failed"


# ---- picking the failing cases out of a CI log ----

PYTEST_LOG = """============================= test session starts ==============================
collected 3 items
bot_tests/x/test_chat.py::test_1_opens PASSED
bot_tests/x/test_chat.py::test_14_stop_chat[guest] FAILED
=================================== FAILURES ===================================
___________________________ test_14_stop_chat[guest] ___________________________
bot_tests/x/test_chat.py:502: in test_14_stop_chat
    assert stop_msg, "stop message did not appear"
E   AssertionError: stop message did not appear
___________________________ test_15_other[guest] _______________________________
E   AssertionError: unrelated
=========================== short test summary info ============================
FAILED bot_tests/x/test_chat.py::test_14_stop_chat[guest] - AssertionError
"""


def test_log_text_takes_the_failing_case_block():
    text = failure_analysis.log_text(PYTEST_LOG, ["test_14_stop_chat[guest]"])
    assert text.startswith("____") and "stop message did not appear" in text
    assert "unrelated" not in text and "test session starts" not in text


def test_log_text_does_not_match_a_longer_name():
    # test_1 must not pick up test_14's block: it falls back to the whole section.
    text = failure_analysis.log_text(PYTEST_LOG, ["test_1"])
    assert text.startswith("=") and "unrelated" in text


def test_log_text_matches_setup_errors():
    log = ("==================================== ERRORS ====================================\n"
           "____________ ERROR at setup of test_02_terms[guest] _____________\nE   TimeoutError: login\n")
    assert "TimeoutError: login" in failure_analysis.log_text(log, ["test_02_terms[guest]"])


def test_log_text_without_a_failures_section_keeps_the_end():
    log = "start\n" + "x" * 10_000 + "\nthe end"
    text = failure_analysis.log_text(log, ["test_a"])
    assert text.endswith("the end") and len(text) == failure_analysis.MAX_CHARS_PER_LOG


# ---- finding the failing test's code ----

TEST_FILE = '''import pytest


def helper():
    return 1


@pytest.mark.ui
@pytest.mark.smoke
async def test_14_stop_chat(page):
    """Stop button ends the chat."""
    await page.click("#stop")

    assert stop_msg, "stop message did not appear"


def test_15_other():
    pass
'''


def test_function_source_takes_decorators_and_body_only():
    source = failure_analysis._function_source(TEST_FILE, "test_14_stop_chat")
    assert source.startswith("@pytest.mark.ui") and source.rstrip().endswith('"stop message did not appear"')
    assert "helper" not in source and "test_15_other" not in source


def test_function_source_missing_function_is_empty():
    assert failure_analysis._function_source(TEST_FILE, "test_99") == ""


MULTILINE_SIGNATURE = '''import pytest


@pytest.mark.parametrize(
    "probe", ["a", "b"],
)
async def test_no_action_hallucination(
    endpoint, auth_headers, probe,
):
    reply = await ask(endpoint, probe)
    assert "done" not in reply


def test_next():
    pass
'''


def test_function_source_keeps_the_body_after_a_multiline_signature():
    # "):" under the def, as in test_advanced_probes.py: the body must still be included.
    source = failure_analysis._function_source(MULTILINE_SIGNATURE, "test_no_action_hallucination")
    assert source.startswith("@pytest.mark.parametrize(")
    assert source.rstrip().endswith('assert "done" not in reply') and "test_next" not in source


def test_function_source_of_a_cut_off_file_falls_back_to_indentation():
    # A file cut off at MAX_CODE_BYTES doesn't parse: indentation still finds the function.
    cut = MULTILINE_SIGNATURE + "def test_broken(\n"
    source = failure_analysis._function_source(cut, "test_no_action_hallucination")
    assert source.rstrip().endswith('assert "done" not in reply') and "test_next" not in source


CODE_KEY = "x/uat/ui_test/r1/test_code/bot_tests/x/test_chat.py"


@pytest.fixture
def s3_files(monkeypatch):
    """S3 reads answered from a dict of key -> text, with each read recorded."""
    files, reads = {}, []

    def read(key, max_bytes, tail=False):
        reads.append(key)
        return files[key]

    monkeypatch.setattr(s3_reports, "read_text", read)
    return files, reads


def test_code_uses_the_file_pytest_printed_first(s3_files):
    files, reads = s3_files
    other = "x/uat/ui_test/r1/test_code/bot_tests/other/test_chat.py"
    files[CODE_KEY], files[other] = TEST_FILE, TEST_FILE.replace("stop message", "OTHER")
    code, missing = failure_analysis._code([other, CODE_KEY], ["test_14_stop_chat[guest]"], [PYTEST_LOG])
    assert code == [("bot_tests/x/test_chat.py::test_14_stop_chat", failure_analysis._function_source(TEST_FILE, "test_14_stop_chat"))]
    assert missing == [] and reads == [CODE_KEY]


def test_code_searches_the_uploaded_files_when_no_path_was_printed(s3_files):
    files, _ = s3_files
    empty = "x/uat/ui_test/r1/test_code/bot_tests/x/conftest.py"
    files[empty], files[CODE_KEY] = "import pytest\n", TEST_FILE
    code, missing = failure_analysis._code([empty, CODE_KEY], ["test_14_stop_chat"], ["no paths here"])
    assert [name for name, _ in code] == ["bot_tests/x/test_chat.py::test_14_stop_chat"] and missing == []


def test_code_lists_functions_it_could_not_find(s3_files):
    files, _ = s3_files
    files[CODE_KEY] = TEST_FILE
    code, missing = failure_analysis._code([CODE_KEY], ["test_gone"], [])
    assert code == [] and missing == ["test_gone"]


def test_an_unreadable_code_file_is_a_gap_not_a_failure(monkeypatch):
    from botocore.exceptions import ClientError

    run_folder = CODE_KEY.split("/test_code/")[0]
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: [CODE_KEY])

    def read(key, max_bytes, tail=False):
        raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "gone"}}, "GetObject")

    monkeypatch.setattr(s3_reports, "read_text", read)
    logs, code, gaps = failure_analysis._run_inputs([run_folder + "/report.html"], ["test_14_stop_chat"], [])
    assert code == [] and any(g.startswith("Test code: couldn't be read") for g in gaps)


def test_concurrent_asks_for_the_same_answer_make_one_call(monkeypatch):
    import threading
    import time

    calls, started = [], threading.Event()

    def slow_ask(context, reports, report_keys, names, shots=()):
        calls.append(names)
        started.set()
        time.sleep(0.2)
        return dict(ANSWER)

    monkeypatch.setattr(failure_analysis, "_cache", {})
    monkeypatch.setattr(failure_analysis, "_ask", slow_ask)
    monkeypatch.setattr(s3_reports, "read_text", lambda *a, **k: "")
    results = []
    first = threading.Thread(target=lambda: results.append(failure_analysis.analyze("test_x", "", ["k1"])))
    first.start()
    started.wait(2)
    # A second user asks for the same case while the first call is running...
    second = threading.Thread(target=lambda: results.append(failure_analysis.analyze("test_x", "", ["k1"])))
    second.start()
    # ...and a different case doesn't wait for it.
    other = failure_analysis.analyze("test_y", "", ["k2"])
    first.join(), second.join()
    assert sorted(map(tuple, calls)) == [("test_x",), ("test_y",)] and len(results) == 2 and other


def test_a_failed_call_isnt_cached(monkeypatch):
    attempts = []

    def flaky_ask(*args):
        attempts.append(1)
        if len(attempts) == 1:
            raise ValueError("the model returned an empty answer")
        return dict(ANSWER)

    monkeypatch.setattr(failure_analysis, "_cache", {})
    monkeypatch.setattr(failure_analysis, "_ask", flaky_ask)
    monkeypatch.setattr(s3_reports, "read_text", lambda *a, **k: "")
    with pytest.raises(ValueError):
        failure_analysis.analyze("test_x", "", ["k1"])
    assert failure_analysis.analyze("test_x", "", ["k1"])["summary"] == ANSWER["summary"]
    assert len(attempts) == 2


def test_a_shared_file_is_read_once(s3_files):
    files, reads = s3_files
    files[CODE_KEY] = TEST_FILE
    failure_analysis._code([CODE_KEY], ["test_14_stop_chat", "test_15_other"], [])
    assert reads == [CODE_KEY]


# ---- the prompt ----


def test_prompt_keeps_the_ci_rules_and_asks_for_sections():
    system, user = failure_analysis.build_prompts(
        "The test case test_x failed in 3 runs.",
        [("a/k1.html", "err one"), ("a/k2.html", "x" * 9000)],
        [("a/run/test.log", "E   boom")],
        [("bot_tests/t.py::test_x", "def test_x(): ...")],
    )
    assert system.startswith("You are an expert QA engineer analyzing a failing test. The test case test_x failed in 3 runs.")
    assert "list at least 2 possibilities for the cause" in system
    assert "do NOT attribute the failure to the test code merely because the relevant output is missing" in system
    assert "Readers scan this on a dashboard: be brief" in system and "at most 30 words" in system
    for field in failure_analysis.ANSWER_SCHEMA["required"]:
        assert f"- {field}:" in system
    assert "--- a/k1.html ---\nerr one" in user and "--- a/k2.html (truncated) ---" in user
    assert "=== CI Execution Log(s) ===\n--- a/run/test.log ---\nE   boom" in user
    assert "=== Test Code (as uploaded with the run) ===\n--- bot_tests/t.py::test_x ---" in user


def test_prompt_leaves_out_empty_sections():
    _, user = failure_analysis.build_prompts("", [("a/k1.html", "err")])
    assert "CI Execution Log" not in user and "Test Code" not in user


# ---- the Bedrock call ----

ANSWER = {
    "summary": "The login page timed out.",
    "confidence": "high",
    "triage": "product_bug",
    "triage_reason": "UAT login is slow.",
    "evidence": ["TimeoutError: page.click"],
    "likely_causes": ["Slow UAT login", "Changed selector"],
    "next_steps": ["Check UAT login latency"],
}


class FakeBedrock:
    def __init__(self, body: dict):
        self.body, self.requests = body, []

    def invoke_model(self, modelId, body):
        self.requests.append({"modelId": modelId, **json.loads(body)})
        return {"body": io.BytesIO(json.dumps(self.body).encode())}


@pytest.fixture
def bedrock(monkeypatch):
    fake = FakeBedrock({"stop_reason": "end_turn", "content": [
        {"type": "thinking", "thinking": ""}, {"type": "text", "text": json.dumps(ANSWER)}]})
    monkeypatch.setattr(failure_analysis.boto3, "client", lambda *a, **k: fake)
    monkeypatch.setattr(s3_reports, "read_text", lambda key, max_bytes, tail=False: (
        PYTEST_LOG if key.endswith(".log") else f"<p>{key}: test_14_stop_chat TimeoutError</p>"))
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: [
        f"{folder}/ui_test.log", f"{folder}/report.html", f"{folder}/screenshots/x.log",
        f"{folder}/test_code/bot_tests/x/test_chat.py"])
    monkeypatch.setattr(failure_analysis, "_code", lambda files, names, texts, sources=None: (
        [("bot_tests/x/test_chat.py::test_14_stop_chat", "def test_14_stop_chat(): ...")], []))
    failure_analysis._cache.clear()
    return fake


def test_analyze_returns_the_answer_with_its_sources(bedrock):
    result = failure_analysis.analyze("test_14_stop_chat[guest]", "ctx", ["p/e/t/r1/a.html"])
    assert {k: result[k] for k in ANSWER} == ANSWER
    # The log in screenshots/ isn't the run's own; only the top-level one is sent.
    assert result["sources"] == ["1 report", "CI log (ui_test.log)", "test code (test_chat.py::test_14_stop_chat)"]
    assert result["gaps"] == []


def test_request_asks_for_the_answer_schema(bedrock):
    failure_analysis.analyze("test_14_stop_chat[guest]", "ctx", ["p/e/t/r1/a.html"])
    (req,) = bedrock.requests
    assert req["modelId"] == failure_analysis.MODEL_ID
    assert req["anthropic_version"] == "bedrock-2023-05-31"
    assert req["output_config"]["format"] == {"type": "json_schema", "schema": failure_analysis.ANSWER_SCHEMA}
    # Sonnet 5.5 rejects sampling settings and a disabled-thinking setting.
    assert "temperature" not in req and "thinking" not in req
    content = req["messages"][0]["content"]
    # The report shows the case without its parameter; it's cut from there.
    assert "--- p/e/t/r1/a.html ---\ntest_14_stop_chat TimeoutError" in content
    assert "--- p/e/t/r1/ui_test.log ---\n____" in content and "stop message did not appear" in content
    assert "def test_14_stop_chat(): ..." in content


def test_missing_log_and_code_are_listed_as_gaps(bedrock, monkeypatch):
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: [f"{folder}/a.html"])
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/a.html", ["test_x"])
    assert result["sources"] == ["1 report"]
    assert result["gaps"] == ["CI log: this suite doesn't upload one", "Test code: this suite doesn't upload it yet"]


def test_uploaded_code_without_the_function_is_a_gap(bedrock, monkeypatch):
    monkeypatch.setattr(failure_analysis, "_code", lambda *a: ([], ["test_x"]))
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/a.html", ["test_x"])
    assert result["gaps"] == ["Test code: not found for test_x"]


def test_s3_failure_leaves_out_log_and_code_but_still_analyses(bedrock, monkeypatch):
    from botocore.exceptions import ClientError

    def fail(folder):
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "denied"}}, "ListObjectsV2")

    monkeypatch.setattr(s3_reports, "run_files", fail)
    result = failure_analysis.analyze_run("ctx", "p/e/t/r1/a.html", ["test_x"])
    assert result["summary"] == ANSWER["summary"] and result["gaps"][0].startswith("CI log and test code: couldn't be read")


def test_each_run_folder_log_is_read_once(bedrock, monkeypatch):
    folders = []
    monkeypatch.setattr(s3_reports, "run_files", lambda folder: folders.append(folder) or [])
    failure_analysis.analyze("test_x", "ctx", ["p/e/t/r1/a.html", "p/e/t/r1/b.html", "p/e/t/r2/a.html"])
    assert folders == ["p/e/t/r1", "p/e/t/r2"]


def test_same_reports_are_analysed_once(bedrock):
    failure_analysis.analyze("test_x", "ctx", ["k/a/b/c/d.html"])
    failure_analysis.analyze("test_x", "ctx", ["k/a/b/c/d.html"])
    failure_analysis.analyze("test_x", "ctx", ["k/a/b/e/d.html"])  # a new failed run: asked again
    assert len(bedrock.requests) == 2


def test_run_and_case_answers_are_cached_separately(bedrock):
    failure_analysis.analyze("test_x", "ctx", ["k/a/b/c/d.html"])
    failure_analysis.analyze_run("ctx", "k/a/b/c/d.html", ["test_x"])
    assert len(bedrock.requests) == 2


@pytest.mark.parametrize(
    "body, message",
    [
        ({"stop_reason": "refusal", "content": []}, "declined"),
        ({"stop_reason": "max_tokens", "content": [{"type": "text", "text": "{"}]}, "cut off"),
        ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "  "}]}, "empty"),
        ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "not json"}]}, "expected format"),
    ],
    ids=["refusal", "cut-off", "empty", "not-json"],
)
def test_unusable_answers_are_errors(bedrock, body, message):
    bedrock.body = body
    with pytest.raises(ValueError, match=message):
        failure_analysis.analyze("test_x", "ctx", ["k/a/b/c/d.html"])


# ---- expanding a row's analysis ----


async def background_event(state, name, *args):
    """Run a background handler on a plain state, allowing task cancellation."""
    import contextlib

    class Locked:
        # Stands in for `async with self` (the state lock) outside a server.
        def __getattr__(self, attr):
            return getattr(state, attr)

        def __setattr__(self, attr, value):
            setattr(state, attr, value)

        def __aenter__(self):
            return contextlib.nullcontext().__aenter__()

        async def __aexit__(self, *exc):
            return False

    return await ReportsState.event_handlers[name].fn(Locked(), *args)


def run_event(state, name, *args):
    """Run a background event handler to completion on a plain state object."""
    import asyncio
    return asyncio.run(background_event(state, name, *args))


@pytest.fixture
def calls(monkeypatch):
    # What was sent for analysis, with the S3 and Bedrock calls replaced.
    sent = []
    monkeypatch.setattr(failure_analysis, "analyze_run",
                        lambda ctx, key, names: sent.append((key, names)) or {**ANSWER, "summary": "cause"})
    monkeypatch.setattr(failure_analysis, "analyze",
                        lambda name, ctx, keys: sent.append((name, keys)) or {**ANSWER, "summary": "case cause"})
    return sent


@pytest.fixture
def run_state(state, calls, monkeypatch):
    state.days_filter = "7"
    # The full list, as for a signed-in Okta One user: analysis re-checks access first.
    state._all_reports = state._reports = [report(run="r2", failed_tests=["test_x"]),
                                           report(run="r1", days_ago=1, failed_tests=["test_x"])]
    as_user(state, monkeypatch, FakeUser())
    return state


def test_expanding_a_recent_failure_analyses_that_run(run_state, calls):
    item_id = run_state.failures[0]["id"]
    run_event(run_state, "toggle_analysis", item_id)
    assert calls == [("okta_one/uat/ui_test/r2/report.html", ["test_x"])]
    row = run_state.failures[0]
    assert row["open"] is True and row["analysis_state"] == "done" and row["summary"] == "cause"
    assert row["confidence"] == "high" and row["likely_causes"] == ANSWER["likely_causes"]


def test_expanding_a_frequent_failure_analyses_that_case(run_state, calls):
    item_id = run_state.frequent_failures[0]["id"]
    run_event(run_state, "toggle_analysis", item_id)
    assert calls == [("test_x", ["okta_one/uat/ui_test/r2/report.html", "okta_one/uat/ui_test/r1/report.html"])]
    assert run_state.frequent_failures[0]["summary"] == "case cause"


def test_several_rows_can_be_open(run_state):
    first, second = run_state.failures[0]["id"], run_state.failures[1]["id"]
    run_event(run_state, "toggle_analysis", first)
    run_event(run_state, "toggle_analysis", second)
    assert [row["open"] for row in run_state.failures] == [True, True]


def test_collapse_and_reopen_does_not_ask_again(run_state, calls):
    item_id = run_state.failures[0]["id"]
    for _ in range(3):  # open, close, open
        run_event(run_state, "toggle_analysis", item_id)
    assert len(calls) == 1
    assert run_state.failures[0]["open"] is True


def test_new_reports_for_a_case_get_a_new_analysis(run_state, calls):
    item_id = run_state.frequent_failures[0]["id"]
    run_event(run_state, "toggle_analysis", item_id)
    assert run_state.frequent_failures[0]["summary"] == "case cause"
    # Refresh brings a newer failure of the same case: the old answer isn't shown,
    # and opening the row asks again, for the new set of reports.
    newer = report(run="r3", days_ago=-0.01, failed_tests=["test_x"])
    run_state._all_reports = run_state._reports = [newer] + run_state._reports
    row = run_state.frequent_failures[0]
    assert row["id"] == item_id and row["analysis_state"] == "" and row["summary"] == ""
    run_event(run_state, "toggle_analysis", item_id)  # close
    run_event(run_state, "toggle_analysis", item_id)  # open again
    assert len(calls) == 2 and calls[-1][1][0] == newer["key"]
    assert run_state.frequent_failures[0]["summary"] == "case cause"


def test_an_answer_for_old_reports_is_dropped(run_state, monkeypatch):
    item_id = run_state.frequent_failures[0]["id"]
    newer = report(run="r3", days_ago=-0.01, failed_tests=["test_x"])

    def answer_after_a_refresh(*args):
        run_state._all_reports = run_state._reports = [newer] + run_state._reports  # Refresh landed meanwhile
        return {**ANSWER, "summary": "about the old reports"}

    monkeypatch.setattr(failure_analysis, "analyze", answer_after_a_refresh)
    run_event(run_state, "toggle_analysis", item_id)
    assert run_state.frequent_failures[0]["summary"] == ""


def test_a_failed_analysis_can_be_retried(run_state, monkeypatch):
    from botocore.exceptions import ClientError

    def fail(*args):
        raise ClientError({"Error": {"Code": "ThrottlingException", "Message": "slow down"}}, "InvokeModel")

    monkeypatch.setattr(failure_analysis, "analyze_run", fail)
    item_id = run_state.failures[0]["id"]
    run_event(run_state, "toggle_analysis", item_id)
    assert run_state.failures[0]["analysis_state"] == "error"
    assert "slow down" in run_state.failures[0]["analysis_error"]

    monkeypatch.setattr(failure_analysis, "analyze_run", lambda *a: ANSWER)
    run_event(run_state, "retry_analysis", item_id)
    assert run_state.failures[0]["analysis_state"] == "done"


def test_unopened_rows_have_every_panel_field(run_state):
    # The panel reads every field on every row, so none may be missing.
    row = run_state.failures[0]
    for field in ("analysis_state", "analysis_error", "summary", "confidence", "evidence",
                  "likely_causes", "next_steps", "sources", "gaps"):
        assert field in row
    assert row["evidence"] == [] and row["sources"] == ""


# ---- triage ----


class FakeUser:
    """Stands in for UserState: an email and the teams the user belongs to."""

    def __init__(self, email="dev@okta.com", teams=("okta_one",), admin=False):
        self.email, self.teams, self.admin, self.refreshed = email, set(teams), admin, 0

    def refresh_grants(self):
        self.refreshed += 1

    def can_see_team(self, team):
        return bool(self.email) and (self.admin or team.key in self.teams)


@pytest.fixture
def triage_db(monkeypatch):
    """db.get_triage / db.set_triage backed by a dict, with each write recorded."""
    from tdi_portal import db

    rows, writes = {}, []

    def set_triage(project, env, test, name, kind, set_by):
        """Like db.set_triage: True if saved, False if a clear hit a Jira claim."""
        writes.append((project, env, test, name, kind, set_by))
        key = (project, env, test, name)
        if kind:
            jira_key = rows.get(key, {}).get("jira_key", "")  # a kind change keeps the ticket
            rows[key] = {"kind": kind, "jira_key": jira_key, "set_by": set_by, "set_at": "2026-10-16 10:00 UTC"}
        elif rows.get(key, {}).get("jira_key") == db.JIRA_CLAIM:
            return False
        else:
            rows.pop(key, None)
        return True

    monkeypatch.setattr(db, "get_triage", lambda: dict(rows))
    monkeypatch.setattr(db, "set_triage", set_triage)
    return rows, writes


def as_user(state, monkeypatch, user):
    async def get_state(cls):
        return user

    monkeypatch.setattr(type(state), "get_state", lambda self, cls: get_state(cls))


def run(handler, state, *args):
    import asyncio
    return asyncio.run(ReportsState.event_handlers[handler].fn(state, *args))


@pytest.fixture
def triage_state(state, triage_db, monkeypatch):
    state.days_filter = "7"
    # The full list: load_triage rescopes it to what this user may see.
    state._all_reports = [report(run="r2", failed_tests=["test_x"]), report(run="r1", days_ago=1, failed_tests=["test_x"])]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    return state


def test_untriaged_case_shows_buttons_for_the_owning_team(triage_state):
    (item,) = triage_state.frequent_failures
    assert item["triage"] == "" and item["can_triage"] is True
    assert item["triage_key"] == "okta_one/uat/ui_test/test_x"


def test_setting_triage_saves_it_for_everyone(triage_state, triage_db):
    rows, writes = triage_db
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert writes == [("okta_one", "uat", "ui_test", "test_x", "flaky", "dev@okta.com")]
    run("load_triage", triage_state)
    (item,) = triage_state.frequent_failures
    assert item["triage"] == "flaky" and item["triage_by"] == "dev@okta.com · 2026-10-16 10:00 UTC"


def test_clicking_the_current_triage_clears_it(triage_state, triage_db):
    rows, writes = triage_db
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "product_bug")
    run("load_triage", triage_state)
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "product_bug")
    assert writes[-1][4] == "" and rows == {}


def test_another_team_neither_sees_nor_triages_the_failure(triage_state, triage_db, monkeypatch):
    _, writes = triage_db
    as_user(triage_state, monkeypatch, FakeUser(teams=("external_cs",)))
    run("load_triage", triage_state)
    # Okta One's failures aren't shown to an External CS user at all...
    assert triage_state.frequent_failures == [] and triage_state.failures == []
    # ...and a crafted triage request for one is still refused on the server.
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert writes == []


def test_anonymous_cannot_triage(triage_state, triage_db, monkeypatch):
    _, writes = triage_db
    as_user(triage_state, monkeypatch, FakeUser(email=""))
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert writes == []


def test_admin_can_triage_any_project(triage_state, triage_db, monkeypatch):
    _, writes = triage_db
    as_user(triage_state, monkeypatch, FakeUser(teams=(), admin=True))
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "test_fix")
    assert writes[-1][4] == "test_fix"


def test_team_is_rechecked_when_triaging(triage_state, triage_db, monkeypatch):
    user = FakeUser()
    as_user(triage_state, monkeypatch, user)
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert user.refreshed == 1  # grants re-read from the database, not the page-load copy


@pytest.mark.parametrize("key, kind", [("okta_one/uat/ui_test/test_x", "nonsense"), ("bad-key", "flaky")])
def test_invalid_triage_is_ignored(triage_state, triage_db, key, kind):
    _, writes = triage_db
    run("set_triage", triage_state, key, kind)
    assert writes == []


def test_triage_carries_over_to_the_cases_runs(triage_state, triage_db):
    run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "test_fix")
    run("load_triage", triage_state)
    # Both failed runs of test_x show its triage on test_x's line under Recent failures.
    assert [row["cases"][0]["triage"] for row in triage_state.failures] == ["test_fix", "test_fix"]
    assert [row["triage_status"] for row in triage_state.failures] == ["All triaged", "All triaged"]

def test_a_run_with_several_cases_lists_each_case(state, triage_db, monkeypatch):
    rows, _ = triage_db
    rows[("okta_one", "uat", "ui_test", "test_a")] = {"kind": "flaky", "jira_key": "", "set_by": "x", "set_at": "t"}
    state._all_reports = [report(failed_tests=["test_a", "test_b"])]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    (row,) = state.failures
    # Triage lives on each case, not the run.
    assert [(c["name"], c["triage"], c["can_triage"]) for c in row["cases"]] == [
        ("test_a", "flaky", True), ("test_b", "", True)]
    assert row["case_count"] == 2 and row["untriaged"] == 1
    assert row["triage_state"] == "open" and row["triage_status"] == "1 not triaged"

def test_a_run_without_case_names_has_no_triage(state, triage_db, monkeypatch):
    state._all_reports = [{**report(), "status": "Failed", "failed_tests": []}]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    (row,) = state.failures
    assert row["cases"] == [] and row["triage_state"] == "none" and row["triage_status"] == ""

def test_a_database_error_is_shown_not_raised(state, monkeypatch):
    from tdi_portal import db

    def broken():
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db, "get_triage", broken)
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    assert "connection refused" in state.triage_error


def test_ai_triage_suggestion_reaches_the_row(run_state):
    item_id = run_state.frequent_failures[0]["id"]
    run_event(run_state, "toggle_analysis", item_id)
    row = run_state.frequent_failures[0]
    assert row["ai_triage"] == "product_bug" and row["ai_triage_reason"] == "UAT login is slow."


# ---- banner change markers and row chips ----


@pytest.mark.parametrize(
    "today, before, label, direction, tone, change",
    [
        (2, 1, "Reports", "up", "flat", "1"),  # more reports: neither good nor bad
        (1, 2, "Reports", "down", "flat", "1"),
        (1, 1, "Reports", "same", "flat", "Same"),
    ],
)
def test_banner_change_direction(state, today, before, label, direction, tone, change):
    state._reports = [report() for _ in range(today)] + [report(days_ago=1.5) for _ in range(before)]
    tile = next(s for s in state.stats if s["label"] == label)
    assert (tile["direction"], tile["tone"], tile["change"]) == (direction, tone, change)


def test_more_failures_is_bad_and_a_higher_pass_rate_is_good(state):
    state._reports = [report(), {**report(), "status": "Failed"}, {**report(days_ago=1.5), "status": "Failed"},
                      {**report(days_ago=1.5), "status": "Failed"}]
    tiles = {s["label"]: s for s in state.stats}
    assert tiles["Pass rate"]["direction"] == "up" and tiles["Pass rate"]["tone"] == "good"
    assert tiles["Failed"]["direction"] == "down" and tiles["Failed"]["tone"] == "good"


def test_no_prior_window_shows_no_marker(state):
    state._reports = [report()]
    assert all(s["direction"] == "" for s in state.stats)


def test_failure_rows_carry_their_chip_fields(run_state):
    case = run_state.frequent_failures[0]
    assert (case["project_label"], case["project_color"], case["env_label"], case["test_label"]) == (
        "Okta One", "blue", "UAT", "UI")
    assert case["result"] == "2 failed runs" and case["when"].startswith("last ")
    run = run_state.failures[0]
    assert run["project_label"] == "Okta One" and run["when"] == run_state._filtered_reports[0]["uploaded"]
    assert run["test"] == "ui_test"  # the row tile shows the test type's icon


# ---- triage clears itself after passing runs ----

from tdi_portal.pages.dashboard import TRIAGE_CLEAR_AFTER_PASSES, _stale_triage  # noqa: E402

TRIAGE_SET = "2026-10-10T00:00:00"


def run_report(run: str, hours_after: int, failed=(), status=None, passed=("test_x",), **extra):
    """A report in okta_one/uat/ui_test/<run>, uploaded hours_after the triage was
    set. test_x is listed as passed unless it failed (or passed= says otherwise)."""
    from datetime import datetime, timedelta
    at = (datetime.fromisoformat(TRIAGE_SET) + timedelta(hours=hours_after)).strftime("%Y-%m-%dT%H:%M:%S")
    return {**report(run=run, failed_tests=failed), "uploaded_at": at,
            "status": status or ("Failed" if failed else "Passed"),
            "passed_tests": [n for n in passed if n not in failed], **extra}


def triage_row(kind="flaky", jira_key=""):
    return {"okta_one/uat/ui_test/test_x": {"kind": kind, "jira_key": jira_key, "set_by": "a", "set_at": "",
                                            "set_at_utc": TRIAGE_SET}}


def newest_first(reports):
    return sorted(reports, key=lambda r: r["uploaded_at"], reverse=True)


def test_three_passing_runs_after_triage_clear_it():
    reports = newest_first([run_report(f"r{i}", i) for i in range(1, TRIAGE_CLEAR_AFTER_PASSES + 1)])
    assert _stale_triage(triage_row(), reports) == ["okta_one/uat/ui_test/test_x"]


def test_fewer_passing_runs_keep_it():
    reports = newest_first([run_report("r1", 1), run_report("r2", 2)])
    assert _stale_triage(triage_row(), reports) == []


def test_a_failure_among_the_newest_runs_keeps_it():
    reports = newest_first([run_report("r1", 1), run_report("r2", 2, failed=["test_x"]), run_report("r3", 3)])
    assert _stale_triage(triage_row(), reports) == []


def test_an_older_failure_does_not_count():
    # Failed, then passed in the 3 newest runs: those are what count.
    reports = newest_first([run_report("r0", 1, failed=["test_x"])] + [run_report(f"r{i}", i + 1) for i in range(1, 4)])
    assert _stale_triage(triage_row(), reports) == ["okta_one/uat/ui_test/test_x"]


def test_runs_before_the_triage_was_set_do_not_count():
    reports = newest_first([run_report(f"r{i}", -i) for i in range(1, 5)])
    assert _stale_triage(triage_row(), reports) == []


def test_a_linked_jira_ticket_keeps_it():
    reports = newest_first([run_report(f"r{i}", i) for i in range(1, 4)])
    assert _stale_triage(triage_row(jira_key="OKTAONE-1"), reports) == []


def test_other_cases_failing_in_the_run_still_count_as_a_pass():
    reports = newest_first([run_report(f"r{i}", i, failed=["test_other"]) for i in range(1, 4)])
    assert _stale_triage(triage_row(), reports) == ["okta_one/uat/ui_test/test_x"]


def test_runs_that_cannot_tell_are_skipped():
    reports = newest_first([
        run_report("r1", 1), run_report("r2", 2),
        run_report("r3", 3, status="Failed", passed=()),  # failed, but names no cases: can't tell
        run_report("r4", 4, summarized=False),  # summary not read yet
        run_report("r5", 5, status="Scored", passed=()),  # no pass/fail result
    ])
    assert _stale_triage(triage_row(), reports) == []  # only 2 runs that can tell
    reports.append(run_report("r0", 0.5))
    assert _stale_triage(triage_row(), newest_first(reports)) == ["okta_one/uat/ui_test/test_x"]


def test_a_skipped_or_unlisted_case_is_not_a_pass():
    # Three passing runs that don't list test_x at all (skipped, deselected, not run).
    reports = newest_first([run_report(f"r{i}", i, passed=("test_other",)) for i in range(1, 4)])
    assert _stale_triage(triage_row(), reports) == []


def test_a_case_name_with_a_slash_still_clears():
    key = "okta_one/uat/ui_test/test_request[/login]"
    triage = {key: {**triage_row()["okta_one/uat/ui_test/test_x"]}}
    reports = newest_first([run_report(f"r{i}", i, passed=("test_request[/login]",)) for i in range(1, 4)])
    assert _stale_triage(triage, reports) == [key]


def test_a_card_report_names_the_failures_of_its_pytest_sibling():
    # One run, two reports: the card report names no cases, its pytest-html sibling does.
    reports = []
    for i in range(1, 4):
        reports += [run_report(f"r{i}", i, status="Failed", passed=(), key=f"okta_one/uat/ui_test/r{i}/card.html"),
                    run_report(f"r{i}", i, failed=["test_other"], key=f"okta_one/uat/ui_test/r{i}/pytest.html")]
    assert _stale_triage(triage_row(), newest_first(reports)) == ["okta_one/uat/ui_test/test_x"]


def test_load_triage_clears_stale_records(state, monkeypatch):
    from tdi_portal import db

    cleared = []
    monkeypatch.setattr(db, "get_triage", lambda: {("okta_one", "uat", "ui_test", "test_x"): triage_row()["okta_one/uat/ui_test/test_x"]})
    monkeypatch.setattr(db, "clear_stale_triage", lambda *a: cleared.append(a) or True)
    state._all_reports = newest_first([run_report(f"r{i}", i) for i in range(1, 4)])
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    assert cleared == [("okta_one", "uat", "ui_test", "test_x", TRIAGE_SET)]
    assert state._triage == {}


def test_a_record_changed_meanwhile_is_kept(tmp_path, monkeypatch):
    # Real database: clear_stale_triage only removes the row if it wasn't re-set since it was read.
    import importlib
    monkeypatch.setenv("TDI_DATABASE_URL", f"sqlite:///{tmp_path / 't.db'}")
    from tdi_portal import db
    fresh = importlib.reload(db)
    try:
        fresh.set_triage("p", "e", "t", "c", "flaky", "a")
        read = fresh.get_triage()[("p", "e", "t", "c")]["set_at_utc"]
        assert fresh.clear_stale_triage("p", "e", "t", "c", "1999-01-01T00:00:00") is False  # changed since
        assert fresh.clear_stale_triage("p", "e", "t", "c", read) is True
        assert fresh.get_triage() == {}
        # Re-set between the read and the delete: the conditional delete keeps the new mark.
        fresh.set_triage("p", "e", "t", "c", "flaky", "a")
        read = fresh.get_triage()[("p", "e", "t", "c")]["set_at_utc"]
        real_execute = fresh.Session.execute

        def resets_first(session, statement, *args, **kwargs):
            if getattr(statement, "is_delete", False):
                from datetime import timedelta
                row = session.scalars(fresh.select(fresh.Triage)).first()
                row.kind, row.set_by, row.set_at = "test_fix", "b", row.set_at + timedelta(seconds=5)
                session.flush()
            return real_execute(session, statement, *args, **kwargs)

        monkeypatch.setattr(fresh.Session, "execute", resets_first)
        assert fresh.clear_stale_triage("p", "e", "t", "c", read) is False
        monkeypatch.setattr(fresh.Session, "execute", real_execute)
        assert fresh.get_triage()[("p", "e", "t", "c")]["kind"] == "test_fix"
    finally:
        monkeypatch.delenv("TDI_DATABASE_URL")
        importlib.reload(db)



def test_a_range_longer_than_the_history_says_how_far_back_reports_go(state):
    # Reports go back 10 days: Last 30 days has nothing to compare with 30-60 days ago.
    from datetime import datetime
    state._reports = [report(), report(days_ago=10)]
    state.days_filter = "30"
    first = datetime.fromisoformat(state._reports[1]["uploaded_at"]).strftime("%b %d")
    assert all(s["note"] == f"no reports before {first}" and s["direction"] == "" for s in state.stats)



# ---- project access ----


def multi_project_reports():
    return [report("okta_one", failed_tests=["test_a"]), report("okta_one", run="r0", days_ago=0.1, failed_tests=["test_a"]),
            report("external_cs", test="security_test", failed_tests=["test_b"]),
            report("external_cs", test="security_test", run="r0", days_ago=0.1, failed_tests=["test_b"]),
            report("okta_one_udp", test="smoke_test")]


@pytest.fixture
def scoped(state, monkeypatch, triage_db):
    """A state with reports from three projects, as a given user."""
    def as_(user):
        state._all_reports = multi_project_reports()
        as_user(state, monkeypatch, user)
        run("load_triage", state)
        return state
    return as_


def projects_in(rows):
    return {r["project_label"] for r in rows}


def test_a_team_member_sees_only_their_projects(scoped):
    s = scoped(FakeUser(teams=("external_cs",)))
    assert s.allowed_projects == ["external_cs"]
    assert {r["project"] for r in s._reports} == {"external_cs"}
    assert s.projects == [ALL, "external_cs"]
    assert projects_in(s.failures) == {"External CS"} and projects_in(s.frequent_failures) == {"External CS"}
    assert [row["project"] for row in s.coverage] == ["External CS"]
    assert {x["label"]: x["value"] for x in s.stats}["Reports"] == "2"
    assert s.sees_all is False and s.allowed_project_labels == "External CS"


def test_a_member_of_two_teams_sees_both(scoped):
    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    assert set(s.allowed_projects) == {"external_cs", "okta_one"}
    assert {r["project"] for r in s._reports} == {"external_cs", "okta_one"}


def test_an_admin_sees_every_project(scoped):
    s = scoped(FakeUser(teams=(), admin=True))
    assert {r["project"] for r in s._reports} == {"okta_one", "external_cs", "okta_one_udp"}
    assert s.sees_all is True and s.no_access is False


def test_a_user_on_no_team_sees_nothing(scoped):
    s = scoped(FakeUser(teams=()))
    assert s._reports == [] and s.no_access is True and s.signed_in is True


def test_anonymous_sees_nothing(scoped):
    s = scoped(FakeUser(email=""))
    assert s._reports == [] and s.no_access is True and s.signed_in is False


def test_no_access_isnt_shown_before_the_check_runs(state):
    assert state.no_access is False


def test_losing_a_team_drops_its_data_and_filter(scoped, monkeypatch):
    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    s.set_project_filter("okta_one")
    as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))  # an Admin removed okta_one
    run("load_triage", s)
    assert {r["project"] for r in s._reports} == {"external_cs"}
    assert s.project_filter == ALL


def test_a_failed_refresh_still_applies_a_removed_team(scoped, monkeypatch):
    from botocore.exceptions import EndpointConnectionError

    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    s.loaded = True
    as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))  # okta_one removed meanwhile

    def down(*a, **k):
        raise EndpointConnectionError(endpoint_url="s3")

    monkeypatch.setattr(s3_reports, "get_reports", down)
    run_event(s, "load_reports", True)
    assert "Could not list reports" in s.error
    assert {r["project"] for r in s._reports} == {"external_cs"}


def test_analysis_rechecks_access_before_asking(scoped, monkeypatch, calls):
    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    item_id = next(r["id"] for r in s.failures if r["project_label"] == "Okta One")
    as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))  # okta_one removed since page load
    run_event(s, "toggle_analysis", item_id)
    assert calls == []


def test_an_answer_isnt_published_after_access_is_removed(scoped, monkeypatch):
    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    item_id = next(r["id"] for r in s.failures if r["project_label"] == "Okta One")

    def answer_then_lose_access(*args):
        as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))  # removed while the model answers
        return {**ANSWER, "summary": "okta one's logs"}

    monkeypatch.setattr(failure_analysis, "analyze_run", answer_then_lose_access)
    run_event(s, "toggle_analysis", item_id)
    assert item_id not in s.analyses


def test_losing_a_team_drops_its_analyses(scoped, monkeypatch, calls):
    s = scoped(FakeUser(teams=("external_cs", "okta_one")))
    item_id = next(r["id"] for r in s.failures if r["project_label"] == "Okta One")
    run_event(s, "toggle_analysis", item_id)
    assert s.analyses[item_id]["state"] == "done"
    as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))
    run("load_triage", s)
    assert item_id not in s.analyses and item_id not in s.analysis_open


def test_gaining_a_team_shows_its_data_at_once(scoped, monkeypatch):
    s = scoped(FakeUser(teams=("external_cs",)))
    as_user(s, monkeypatch, FakeUser(teams=("external_cs", "udp")))  # UDP's team key is "udp"
    run("load_triage", s)
    assert "okta_one_udp" in {r["project"] for r in s._reports}


def test_overview_marks_hidden_projects(scoped):
    s = scoped(FakeUser(teams=("external_cs",)))
    assert "okta_one" in s.hidden_projects and "external_cs" not in s.hidden_projects
    assert set(s.project_status) == {"external_cs"}  # no result leaks for the others


def test_a_report_from_another_project_cannot_be_opened(scoped, monkeypatch):
    s = scoped(FakeUser(teams=("external_cs",)))
    monkeypatch.setattr(s3_reports, "report_url", lambda key: pytest.fail("must not sign a URL"))
    import asyncio
    asyncio.run(ReportsState.event_handlers["open_report"].fn(s, "okta_one/uat/ui_test/run1/report.html"))
    assert "don't have access" in s.error and s.selected_url == ""


def test_the_report_viewer_shows_a_loader_until_the_report_has_loaded(scoped, monkeypatch):
    import asyncio
    s = scoped(FakeUser())
    urls = iter(["https://s3/signed-1", "https://s3/signed-1", "https://s3/signed-2"])
    monkeypatch.setattr(s3_reports, "report_url", lambda key: next(urls))
    key = "okta_one/uat/ui_test/run1/report.html"
    asyncio.run(ReportsState.event_handlers["open_report"].fn(s, key))
    assert s.selected_url == "https://s3/signed-1" and s.viewer_loading is True
    ReportsState.event_handlers["viewer_loaded"].fn(s)      # the frame's on_load
    assert s.viewer_loading is False
    # Same src: the frame doesn't reload or fire on_load again, so no loader that would never go.
    asyncio.run(ReportsState.event_handlers["open_report"].fn(s, key))
    assert s.viewer_loading is False
    asyncio.run(ReportsState.event_handlers["open_report"].fn(s, key))
    assert s.selected_url == "https://s3/signed-2" and s.viewer_loading is True


def test_ai_analysis_cannot_reach_another_projects_run(scoped, calls):
    s = scoped(FakeUser(teams=("external_cs",)))
    run_event(s, "toggle_analysis", "run:okta_one/uat/ui_test/run1/report.html")
    run_event(s, "toggle_analysis", "case:okta_one/uat/ui_test/test_a")
    assert calls == []  # rows outside the user's projects can't be analysed


# ---- /api/report ----


def test_report_link_needs_access_to_the_project(monkeypatch):
    import asyncio
    from starlette.requests import Request
    from tdi_portal import auth
    from tdi_portal import tdi_portal as app

    monkeypatch.setattr(s3_reports, "report_url", lambda key: "https://signed.example/" + key)
    monkeypatch.setattr(auth.db, "get_grants", lambda email: (["external_cs"], []))

    def get(key, claims):
        monkeypatch.setattr(app, "request_claims", lambda headers: claims)
        scope = {"type": "http", "method": "GET", "path": "/api/report", "headers": [],
                 "query_string": f"key={key}".encode()}
        return asyncio.run(app.open_report_link(Request(scope)))

    mine = "external_cs/uat/security_test/run1/report.html"
    theirs = "okta_one/uat/ui_test/run1/report.html"
    member = {"email": "m@okta.com", "groups": []}
    admin = {"email": "a@okta.com", "groups": ["tdi-devprod-portal-admin"]}
    assert get(mine, member).status_code == 302
    assert get(theirs, member).status_code == 404  # same answer as a missing report
    assert get(theirs, admin).status_code == 302
    assert get(mine, {}).status_code == 401



# ---- Recent failures: runs and their failing cases ----


def run_reports():
    """Two runs: r2 (newest) has a pytest-html report naming two cases plus a card
    report naming none; r1 failed test_a too."""
    return [
        {**report(run="r2", failed_tests=["test_a", "test_b"]), "key": "okta_one/uat/ui_test/r2/pytest.html"},
        {**report(run="r2"), "status": "Failed", "failed_tests": [], "key": "okta_one/uat/ui_test/r2/card.html",
         "link": "/api/report?key=card"},
        report(run="r1", days_ago=1, failed_tests=["test_a"]),
    ]


@pytest.fixture
def runs_state(state, triage_db, monkeypatch):
    state.days_filter = "7"
    state._all_reports = run_reports()
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    return state


def test_a_runs_reports_merge_into_one_row(runs_state):
    rows = runs_state.failures
    assert len(rows) == 2 and runs_state.failed_run_count == 2
    newest = rows[0]
    assert newest["id"] == "run:okta_one/uat/ui_test/r2/pytest.html"
    assert [c["name"] for c in newest["cases"]] == ["test_a", "test_b"]
    assert newest["link"] == "/api/report?key=card"  # the card report, with the screenshots


def test_case_lines_say_how_often_the_case_failed(runs_state):
    a, b = runs_state.failures[0]["cases"]
    assert a["recent"] == "failed 2× in this range" and b["recent"] == "first failure in this range"


def test_every_case_line_has_its_own_analysis_fields(runs_state):
    case = runs_state.failures[0]["cases"][0]
    assert case["id"] == "runcase:okta_one/uat/ui_test/r2/pytest.html::test_a"
    for field in ("open", "analysis_state", "summary", "ai_triage", "evidence"):
        assert field in case


def test_whole_run_analysis_covers_every_case_and_asks_for_shared_causes(runs_state, monkeypatch):
    sent = []
    monkeypatch.setattr(failure_analysis, "analyze_run", lambda ctx, key, names: sent.append((ctx, key, names)) or ANSWER)
    run_event(runs_state, "toggle_analysis", "run:okta_one/uat/ui_test/r2/pytest.html")
    ((ctx, key, names),) = sent
    assert names == ["test_a", "test_b"] and "share a cause" in ctx


def test_a_cases_analysis_reads_all_of_its_runs_reports(runs_state, monkeypatch):
    sent = []
    monkeypatch.setattr(failure_analysis, "analyze", lambda name, ctx, keys: sent.append((name, keys)) or ANSWER)
    run_event(runs_state, "toggle_analysis", "runcase:okta_one/uat/ui_test/r2/pytest.html::test_b")
    assert sent == [("test_b", ["okta_one/uat/ui_test/r2/pytest.html", "okta_one/uat/ui_test/r2/card.html"])]
    case = runs_state.failures[0]["cases"][1]
    assert case["open"] and case["ai_triage"] == "product_bug"


def test_analysis_of_a_case_not_in_the_run_is_ignored(runs_state, calls):
    run_event(runs_state, "toggle_analysis", "runcase:okta_one/uat/ui_test/r2/pytest.html::test_zzz")
    assert calls == []


def test_a_runs_cases_are_open_while_any_needs_triage(runs_state):
    assert [r["cases_open"] for r in runs_state.failures] == [True, True]


def test_a_fully_triaged_run_starts_folded(runs_state):
    for name in ("test_a", "test_b"):
        runs_state._triage[f"okta_one/uat/ui_test/{name}"] = {"kind": "flaky", "set_by": "x", "set_at": "t"}
    assert [r["cases_open"] for r in runs_state.failures] == [False, False]


def test_the_cases_toggle_folds_and_unfolds_one_run(runs_state):
    newest, older = runs_state.failures
    runs_state.toggle_run_cases(newest["id"], True)
    assert [r["cases_open"] for r in runs_state.failures] == [False, True]
    runs_state.toggle_run_cases(newest["id"], False)
    assert runs_state.failures[0]["cases_open"] is True


def test_triaging_a_runs_last_case_keeps_its_list_open(runs_state):
    # r1 has only test_a: marking it mustn't fold the list the user is working in.
    run("set_triage", runs_state, "okta_one/uat/ui_test/test_a", "flaky")
    run("load_triage", runs_state)
    older = runs_state.failures[1]
    assert older["cases"][0]["triage"] == "flaky" and older["cases_open"] is True


def test_every_case_is_listed_when_open(state, triage_db, monkeypatch):
    state._all_reports = [report(failed_tests=[f"test_{i}" for i in range(6)])]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    (row,) = state.failures
    assert len(row["cases"]) == 6 and row["cases_label"] == "6 failing test cases"


def test_a_fully_triaged_run_stays_listed(runs_state, triage_db):
    for name in ("test_a", "test_b"):
        run("set_triage", runs_state, f"okta_one/uat/ui_test/{name}", "flaky")
    run("load_triage", runs_state)
    assert [r["triage_status"] for r in runs_state.failures] == ["All triaged", "All triaged"]
    assert len(runs_state.failures) == 2


# ---- local login: Log out goes to the local sign-out ----


@pytest.mark.parametrize("local, expected", [(True, "/_logout"), (False, "/")])
def test_log_out_redirect(monkeypatch, local, expected):
    import asyncio
    from starlette.requests import Request
    from tdi_portal import tdi_portal as app

    monkeypatch.setattr(app, "LOCAL_LOGIN", local)
    monkeypatch.delenv("TDI_OKTA_LOGOUT_URL", raising=False)
    resp = asyncio.run(app.logout(Request({"type": "http", "method": "GET", "path": "/api/logout", "headers": []})))
    assert resp.status_code == 302 and resp.headers["location"] == expected


@pytest.mark.parametrize("env, enabled", [
    ({"TDI_LOCAL_LOGIN": "1"}, False),  # TDI_LOCAL_LOGIN alone never enables it
    ({"TDI_LOCAL_LOGIN": "1", "TDI_ALLOW_UNSIGNED_DEV": "1", "TDI_ALB_ARN": "arn:x"}, False),  # behind an ALB
    ({"TDI_ALLOW_UNSIGNED_DEV": "1"}, False),
    ({"TDI_LOCAL_LOGIN": "1", "TDI_ALLOW_UNSIGNED_DEV": "1"}, True),
])
def test_local_login_needs_unsigned_dev_mode(env, enabled):
    from tdi_portal.auth import local_login_enabled
    assert local_login_enabled(env) is enabled


# ---- Recent failures: the run's failure count and triage progress ----


@pytest.mark.parametrize("passed, failed, label", [(0, 1, "1 of 1 tests failed"), (3, 2, "2 of 5 tests failed")])
def test_run_subtitle_says_how_many_tests_failed_then_when(state, triage_db, monkeypatch, passed, failed, label):
    state._all_reports = [{**report(failed_tests=["test_a"]), "passed": passed, "failed": failed,
                           "uploaded": "2026-10-19 08:49 UTC"}]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    assert state.failures[0]["detail"] == f"{label} · 2026-10-19 08:49 UTC"


def test_a_report_without_counts_gives_its_own_summary(state, triage_db, monkeypatch):
    state._all_reports = [{**report(failed_tests=["test_a"]), "passed": -1, "failed": -1, "status_detail": "3 violations"}]
    as_user(state, monkeypatch, FakeUser())
    run("load_triage", state)
    assert state.failures[0]["detail"].startswith("3 violations · ")


def test_the_cases_toggle_says_how_far_triage_has_got(runs_state, triage_db):
    two, one = runs_state.failures  # r2 has test_a and test_b, r1 only test_a
    assert (two["cases_label"], two["triage_progress"]) == ("2 failing test cases", "0 of 2 triaged")
    assert (one["cases_label"], one["triage_progress"]) == ("1 failing test case", "needs triage")
    run("set_triage", runs_state, "okta_one/uat/ui_test/test_a", "flaky")
    run("load_triage", runs_state)
    two, one = runs_state.failures
    assert two["triage_progress"] == "1 of 2 triaged" and one["triage_progress"] == "triaged"
    run("set_triage", runs_state, "okta_one/uat/ui_test/test_b", "flaky")
    run("load_triage", runs_state)
    assert runs_state.failures[0]["triage_progress"] == "all triaged"


def test_triage_pending_spins_until_the_reload(triage_state, triage_db, monkeypatch):
    from tdi_portal import db

    key = "okta_one/uat/ui_test/test_x"
    read_triage = db.get_triage
    pending_during_reload = []

    def reload_triage():
        pending_during_reload.append(triage_state.triage_pending)
        return read_triage()

    monkeypatch.setattr(db, "get_triage", reload_triage)
    ReportsState.event_handlers["mark_triage_pending"].fn(triage_state, key)
    assert triage_state.triage_pending == key
    out = run("set_triage", triage_state, key, "flaky")
    assert triage_state.triage_pending == key  # still saving: the reload clears it
    assert out is ReportsState.load_triage
    run("load_triage", triage_state)
    assert pending_during_reload == [key]
    assert triage_state.triage_pending == ""
    assert triage_state._triage[key]["kind"] == "flaky"


@pytest.mark.parametrize("failure_point", ["get_state", "first_refresh", "allowed_refresh", "_allowed", "_rescope"])
def test_triage_load_cleans_up_when_permissions_fail(triage_state, monkeypatch, failure_point):
    from tdi_portal import db

    def broken(*args):
        raise RuntimeError("permissions unavailable")

    async def broken_async(*args):
        broken()

    user = FakeUser()
    as_user(triage_state, monkeypatch, user)
    if failure_point == "get_state":
        monkeypatch.setattr(type(triage_state), "get_state", broken_async)
    elif failure_point == "_allowed":
        monkeypatch.setattr(type(triage_state), "_allowed", broken_async)
    elif failure_point == "_rescope":
        monkeypatch.setattr(type(triage_state), "_rescope", broken)
    else:
        refresh_grants = user.refresh_grants
        fail_on_refresh = 1 if failure_point == "first_refresh" else 2

        def refresh():
            refresh_grants()
            if user.refreshed == fail_on_refresh:
                broken()

        monkeypatch.setattr(user, "refresh_grants", refresh)

    monkeypatch.setattr(db, "get_triage", lambda: pytest.fail("must not read triage after a permission failure"))
    ReportsState.event_handlers["mark_triage_pending"].fn(triage_state, "okta_one/uat/ui_test/test_x")
    run("load_triage", triage_state)
    assert triage_state.triage_error == "Triage couldn't be loaded: permissions unavailable"
    assert triage_state.triage_pending == ""


@pytest.mark.parametrize("failure_point", ["get_state", "refresh_grants"])
def test_triage_save_cleans_up_when_permissions_fail(triage_state, triage_db, monkeypatch, failure_point):
    _, writes = triage_db

    def broken(*args):
        raise RuntimeError("permissions unavailable")

    async def broken_async(*args):
        broken()

    user = FakeUser()
    as_user(triage_state, monkeypatch, user)
    if failure_point == "get_state":
        monkeypatch.setattr(type(triage_state), "get_state", broken_async)
    else:
        monkeypatch.setattr(user, "refresh_grants", broken)

    ReportsState.event_handlers["mark_triage_pending"].fn(triage_state, "okta_one/uat/ui_test/test_x")
    out = run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert "Triage wasn't saved: permissions unavailable" in str(out)
    assert triage_state.triage_pending == ""
    assert writes == []


def test_triage_pending_clears_when_the_save_fails(triage_state, monkeypatch):
    from tdi_portal import db

    def down(*a):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "set_triage", down)
    ReportsState.event_handlers["mark_triage_pending"].fn(triage_state, "okta_one/uat/ui_test/test_x")
    out = run("set_triage", triage_state, "okta_one/uat/ui_test/test_x", "flaky")
    assert triage_state.triage_pending == "" and "wasn't saved" in str(out)


@pytest.mark.parametrize("key, teams", [("okta_one/uat/ui_test/run1/report.html", ("external_cs",)),  # refused
                                        ("not-a-report", ("okta_one",))])                               # invalid
def test_view_stops_spinning_even_when_the_report_cant_open(scoped, key, teams):
    import asyncio
    s = scoped(FakeUser(teams=teams))
    ReportsState.event_handlers["mark_opening"].fn(s, key)
    assert s.opening_key == key
    asyncio.run(ReportsState.event_handlers["open_report"].fn(s, key))
    assert s.opening_key == "" and s.error.startswith("Could not open report")


# ---- routed Dashboard / Reports entry and stable report links ----


def set_report_route(state, path):
    import reflex as rx
    from reflex.istate.data import ReflexURL, RouterData

    if state.parent_state is None:
        state.parent_state = rx.State(_reflex_internal_init=True, init_substates=False)
    state.router = RouterData(url=ReflexURL("https://portal.example" + path))


@pytest.fixture
def cached_page(state, monkeypatch):
    state._all_reports = multi_project_reports()
    state.loaded = True
    state._summarized_since = ""  # all existing summaries are already cached
    as_user(state, monkeypatch, FakeUser(teams=("okta_one", "external_cs", "udp")))
    set_report_route(state, "/dashboard")
    run("load_page", state)
    return state


def test_cold_page_load_refreshes_sign_in_before_scheduling_reports(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser())
    set_report_route(state, "/dashboard")
    out = run("load_page", state)
    assert state.signed_in and state.access_checked
    assert out == ReportsState.load_reports  # load completion, not entry, schedules triage


@pytest.mark.parametrize("path", ["/dashboard", "/reports"])
def test_cached_page_entry_preserves_valid_filters_and_pagination(cached_page, path):
    s = cached_page
    s._all_reports = [report(run=f"r{i}") for i in range(120)]
    s._rescope(s.allowed_projects)
    s.project_filter, s.env_filter, s.test_filter, s.days_filter = "okta_one", "uat", "ui_test", "7"
    s.table_page = 2
    set_report_route(s, path)
    out = run("load_page", s)
    assert (s.project_filter, s.env_filter, s.test_filter, s.days_filter, s.table_page) == (
        "okta_one", "uat", "ui_test", "7", 2)
    assert out == [ReportsState.load_triage]  # no repeated S3 fetch


def test_cached_overview_entry_refreshes_access_without_dashboard_query_or_triage(cached_page, monkeypatch):
    s = cached_page
    as_user(s, monkeypatch, FakeUser(teams=("external_cs",)))
    set_report_route(s, "/overview?project=okta_one&env=prod")
    assert run("load_page", s) == []
    assert {r["project"] for r in s._reports} == {"external_cs"}
    assert s.project_filter == ALL and s.days_filter == "1"


@pytest.mark.parametrize("email, signed_in", [("", False), ("dev@okta.com", True)])
def test_cached_entry_revokes_reports_and_refreshes_sign_in_without_triage(cached_page, monkeypatch, email, signed_in):
    s = cached_page
    s.project_filter = "okta_one"
    s.selected_key, s.selected_url = report()["key"], "https://signed.example/report"
    as_user(s, monkeypatch, FakeUser(email=email, teams=()))
    set_report_route(s, "/reports")
    run("load_page", s)
    assert s.no_access and s.signed_in is signed_in
    assert s._reports == [] and s.project_filter == ALL
    assert s.selected_key == s.selected_url == s.selected_report_link == ""


def test_sign_in_notice_survives_a_failed_triage_read(state, monkeypatch):
    from tdi_portal import db

    as_user(state, monkeypatch, FakeUser(teams=()))
    set_report_route(state, "/reports")
    run("load_page", state)

    def down():
        raise RuntimeError("triage unavailable")

    monkeypatch.setattr(db, "get_triage", down)
    run("load_triage", state)
    assert state.signed_in and state.no_access
    assert "triage unavailable" in state.triage_error


def test_failed_report_entry_retries_without_queuing_duplicate_triage(cached_page):
    cached_page.load_error = "S3 unavailable"
    assert run("load_page", cached_page) == ReportsState.load_reports


@pytest.mark.parametrize("cancel_at", ["access_check", "fetch", "publish"])
def test_cancelled_route_report_load_releases_guard_and_next_visit_retries(state, monkeypatch, cancel_at):
    import asyncio

    as_user(state, monkeypatch, FakeUser())
    set_report_route(state, "/overview")
    original_allowed = ReportsState._allowed

    async def exercise():
        entered = asyncio.Event()
        block = True
        access_checks = 0
        waiting_fetch = None
        loop = asyncio.get_running_loop()

        async def allowed(self):
            nonlocal access_checks
            access_checks += 1
            result = await original_allowed(self)
            if block and ((cancel_at == "access_check" and access_checks == 1)
                          or (cancel_at == "publish" and access_checks == 2)):
                entered.set()
                await asyncio.Event().wait()
            return result

        def submit(executor, callback):
            nonlocal waiting_fetch
            future = loop.create_future()
            if block and cancel_at == "fetch":
                waiting_fetch = future
                entered.set()
            else:
                future.set_result(([report()], 0))
            return future

        monkeypatch.setattr(ReportsState, "_allowed", allowed)
        monkeypatch.setattr(loop, "run_in_executor", submit)
        task = asyncio.create_task(background_event(state, "load_reports"))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            assert state.loading and not state.loaded
            # A duplicate load must not clear the first invocation's guard.
            assert await background_event(state, "load_reports") is None
            assert state.loading
            task.cancel()  # Reflex cancels an older on_load chain on navigation.
            with pytest.raises(asyncio.CancelledError):
                await task
            assert not state.loading and not state.loaded and not state.loaded_at

            block = False
            set_report_route(state, "/reports")
            assert await ReportsState.event_handlers["load_page"].fn(state) == ReportsState.load_reports
            assert await background_event(state, "load_reports") == [ReportsState.load_triage]
            assert state.loaded and not state.loading and state.loaded_at
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if waiting_fetch is not None:
                waiting_fetch.cancel()

    asyncio.run(exercise())


def test_report_load_exception_does_not_leave_the_loading_guard_set(state, monkeypatch):
    async def unavailable(self):
        raise RuntimeError("access unavailable")

    monkeypatch.setattr(ReportsState, "_allowed", unavailable)
    with pytest.raises(RuntimeError, match="access unavailable"):
        run_event(state, "load_reports")
    assert not state.loading and not state.loaded


def test_cached_scoped_link_applies_dependent_filters_without_refetch(cached_page):
    s = cached_page
    s.test_filter = "ui_test"
    s.table_page = 2
    set_report_route(s, "/dashboard?project=external_cs&env=uat")
    assert run("load_page", s) == [ReportsState.load_triage]
    assert (s.project_filter, s.env_filter, s.test_filter, s.table_page) == ("external_cs", "uat", ALL, 1)
    assert {r["project"] for r in s._filtered_reports} == {"external_cs"}


def test_cached_scoped_link_widens_range_and_schedules_only_the_needed_load(cached_page):
    s = cached_page
    s._all_reports = [report("okta_one_udp", env="dev", days_ago=10)]
    s._summarized_since = _cutoff(2)
    set_report_route(s, "/dashboard?project=okta_one_udp&env=prod")
    out = run("load_page", s)
    assert (s.project_filter, s.env_filter, s.days_filter) == ("okta_one_udp", ALL, "14")
    assert "No PROD reports" in str(out) and "last 14 days" in str(out)
    assert out[-1] == ReportsState.load_reports
    assert ReportsState.load_triage not in out


def test_cold_scoped_link_waits_for_reports_then_loads_older_summaries_once(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(teams=("udp",)))
    set_report_route(state, "/dashboard?project=okta_one_udp&env=prod")
    fetched = []

    def get_reports(since, **kwargs):
        fetched.append(since)
        return [report("okta_one_udp", env="dev", days_ago=10)], 0

    monkeypatch.setattr(s3_reports, "get_reports", get_reports)
    assert run("load_page", state) == ReportsState.load_reports
    assert (state.project_filter, state.env_filter, state.days_filter) == (ALL, ALL, "1")
    out = run_event(state, "load_reports")
    assert (state.project_filter, state.env_filter, state.test_filter, state.days_filter) == ("okta_one_udp", ALL, ALL, "14")
    assert "No PROD reports" in str(out) and "last 14 days" in str(out)
    assert out[-1] == ReportsState.load_reports and ReportsState.load_triage not in out
    assert run_event(state, "load_reports") == [ReportsState.load_triage]
    assert len(fetched) == 2 and fetched[1] < fetched[0]
    revisit = run("load_page", state)
    assert revisit[-1] == ReportsState.load_triage and ReportsState.load_reports not in revisit


def test_scoped_query_changes_in_one_session_are_applied_each_time(cached_page):
    for project in ("okta_one", "external_cs", "okta_one"):
        set_report_route(cached_page, f"/dashboard?project={project}&env=uat")
        run("load_page", cached_page)
        assert cached_page.project_filter == project and cached_page.env_filter == "uat"


def test_latest_scoped_query_wins_while_reports_are_loading(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one", "external_cs")))
    set_report_route(state, "/dashboard?project=okta_one&env=prod")
    run("load_page", state)

    def get_reports(*args, **kwargs):
        # The user follows another link before the earlier S3 request completes.
        set_report_route(state, "/dashboard?project=external_cs&env=uat")
        assert run("load_page", state) is None
        return [report("okta_one", days_ago=10), report("external_cs")], 0

    monkeypatch.setattr(s3_reports, "get_reports", get_reports)
    assert run_event(state, "load_reports") == [ReportsState.load_triage]
    assert (state.project_filter, state.env_filter, state.days_filter) == ("external_cs", "uat", "1")


@pytest.mark.parametrize("destination", ["/dashboard", "/reports", "/actions"])
def test_leaving_scoped_link_during_fetch_does_not_reapply_it(state, monkeypatch, destination):
    as_user(state, monkeypatch, FakeUser())
    set_report_route(state, "/dashboard?project=okta_one&env=prod")
    run("load_page", state)

    def get_reports(*args, **kwargs):
        set_report_route(state, destination)
        return [report(days_ago=10)], 0

    monkeypatch.setattr(s3_reports, "get_reports", get_reports)
    assert run_event(state, "load_reports") == [ReportsState.load_triage]
    assert (state.project_filter, state.env_filter, state.days_filter) == (ALL, ALL, "1")


def test_unauthorized_scoped_project_does_not_leak_or_select_its_reports(cached_page, monkeypatch):
    as_user(cached_page, monkeypatch, FakeUser(teams=("external_cs",)))
    set_report_route(cached_page, "/dashboard?project=okta_one&env=uat")
    out = run("load_page", cached_page)
    assert "requested project is unavailable" in str(out)
    assert cached_page.project_filter == ALL
    assert {r["project"] for r in cached_page._reports} == {"external_cs"}


def test_all_env_scoped_link_has_no_false_fallback_notice(cached_page):
    set_report_route(cached_page, "/dashboard?project=okta_one")
    assert run("load_page", cached_page) == [ReportsState.load_triage]
    assert cached_page.env_filter == ALL


def test_report_link_is_stable_while_the_iframe_stays_signed(cached_page, monkeypatch):
    key = "okta_one/uat/ui_test/run 1/report #1.html"
    monkeypatch.setattr(s3_reports, "report_url", lambda key: "https://s3.example/report?signature=short-lived")
    run("open_report", cached_page, key)
    assert cached_page.selected_url == "https://s3.example/report?signature=short-lived"
    assert cached_page.selected_report_link == "/reports/ci/okta_one/uat/ui_test/run%201/report%20%231.html"
    cached_page.close_report()
    assert cached_page.selected_report_link == ""


def test_report_viewer_uses_document_navigation_for_stable_link_only():
    from tdi_portal.pages.dashboard import report_viewer

    rendered = str(report_viewer().render())
    assert "reloadDocument:true" in rendered
    assert "to:" + str(ReportsState.selected_report_link) in rendered
    assert "src:" + str(ReportsState.selected_url) in rendered
    assert "to:" + str(ReportsState.selected_url) not in rendered


def test_report_row_uses_document_navigation_for_canonical_report_link():
    import reflex as rx
    from tdi_portal.pages.dashboard import report_row

    key = report()["key"]
    row = rx.Var.create({"key": key, "file": "report.html", "link": s3_reports.report_link(key)}).to(dict)
    rendered = str(report_row(row).render())
    # Reflex also wraps rx.el.a in its router; this prop forces an HTTP request.
    assert "reloadDocument:true" in rendered
    assert "to:" + str(row["link"]) in rendered
    assert 'target:"_blank"' in rendered


def test_failure_report_buttons_use_document_navigation():
    from tdi_portal.pages.dashboard import link_button

    rendered = str(link_button("Report", href=s3_reports.report_link(report()["key"])).render())
    assert "reloadDocument:true" in rendered
    assert 'to:"/reports/ci/okta_one/uat/ui_test/run1/report.html"' in rendered


def test_report_browser_is_only_on_the_dedicated_reports_page():
    from tdi_portal.pages.dashboard import dashboard_tab, reports_tab

    reports = str(reports_tab().render())
    dashboard = str(dashboard_tab().render())
    assert "collapsed_cards" not in reports and "toggle_card" not in reports
    assert str(ReportsState.table_reports) not in dashboard
    assert str(ReportsState.selected_url) not in dashboard
    assert 'id:"card-reports"' not in dashboard
    for var in (ReportsState.table_reports, ReportsState.selected_url, ReportsState.page_count,
                ReportsState.no_access, ReportsState.signed_in, ReportsState.allowed_project_labels,
                ReportsState.loading, ReportsState.error, ReportsState.triage_error):
        assert str(var) in reports
    assert "No reports match these filters" in reports
    assert "Skeleton" in reports


def test_dashboard_workflow_control_is_a_real_fragment_link():
    from tdi_portal.pages.dashboard import hero

    rendered = str(hero().render())
    assert 'to:"/gitops#ga-workflows"' in rendered
    assert "set_active_tab" not in rendered
