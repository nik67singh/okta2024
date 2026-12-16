import json
import re
import shutil

import pytest


def blueprint(**overrides):
    data = {
        "intake_id": "dpe-1-demo",
        "title": "DPE-1: Demo access check",
        "label": "Requirements from DPE-1; expectations confirmed by tester",
        "ticket": {"key": "DPE-1", "url": "https://oktainc.atlassian.net/browse/DPE-1", "summary": "Demo"},
        "project": "Demo",
        "environment": "local",
        "dev_repo": {"path": "../demo", "commit": "abc1234"},
        "requirements": [
            {"id": "REQ-01", "type": "unit", "scenario": "known caller", "expected": "allowed", "status": "ready to generate"},
            {"id": "REQ-02", "type": "unit", "scenario": "unknown caller", "expected": "ValueError", "status": "ready to generate"},
            {"id": "REQ-03", "type": "api", "api_mode": "live", "scenario": "GET /health", "expected": "200", "status": "live"},
            {"id": "REQ-04", "type": "unit", "scenario": "flag off", "expected": "allowed", "status": "already covered"},
            {"id": "REQ-05", "type": "unit", "scenario": "lookalike", "expected": "denied", "status": "ready to generate"},
        ],
        "disagreements": [],
        "observations": ["Docstring says it warns; code returns silently."],
        "not_demonstrated": ["UI tests (not supported in v1)"],
        "runs": [
            {"label": "auto", "kind": "auto", "status": "ran", "junit": "junit-sample.xml", "command": "pytest ..."},
            {"label": "live", "kind": "live", "status": "not_run", "reason": "user declined", "junit": None},
        ],
    }
    data.update(overrides)
    return data


@pytest.fixture
def report_dir(tmp_path, fixtures_dir):
    shutil.copy(fixtures_dir / "junit-sample.xml", tmp_path / "junit-sample.xml")
    return tmp_path


@pytest.mark.parametrize(
    "name, expected",
    [
        ("test_x[REQ-02-flush_cache-with-rag:search]", "REQ-02"),
        ("test_req07_no_scope_claims_message_says_none", "REQ-07"),
        ("test_req113_many[case]", "REQ-113"),
        ("test_existing_behaviour", ""),
    ],
)
def test_requirement_is_read_from_the_test_name(render_mod, name, expected):
    assert render_mod.requirement_of(name) == expected


def test_junit_outcomes_are_parsed(render_mod, fixtures_dir):
    results = render_mod.read_junit(fixtures_dir / "junit-sample.xml", "auto")
    assert [r["outcome"] for r in results] == ["passed", "passed", "failed", "skipped", "failed"]
    assert [r["requirement"] for r in results] == ["REQ-01", "REQ-01", "REQ-02", "REQ-03", ""]
    assert results[2]["message"] == "AssertionError: expected ValueError"
    assert results[3]["message"] == "DEMO_TOKEN not set"
    assert results[4]["message"] == "fixture 'db' not found"


def test_not_run_runs_are_ignored_and_missing_junit_is_tolerated(render_mod, report_dir):
    bp = blueprint()
    bp["runs"].append({"label": "ghost", "kind": "auto", "status": "ran", "junit": "nope.xml"})
    assert len(render_mod.collect_results(bp, report_dir)) == 5


def test_requirement_verdicts(render_mod, report_dir):
    bp = blueprint()
    rows = {r["id"]: r for r in render_mod.requirement_rows(bp, render_mod.collect_results(bp, report_dir))}
    assert (rows["REQ-01"]["verdict"], rows["REQ-01"]["passed"]) == ("pass", 2)
    assert (rows["REQ-02"]["verdict"], rows["REQ-02"]["failed"]) == ("fail", 1)
    assert (rows["REQ-03"]["verdict"], rows["REQ-03"]["skipped"]) == ("skip", 1)
    assert rows["REQ-04"]["verdict"] == "covered"
    assert rows["REQ-05"]["verdict"] == "not run"


def test_blocked_requirement_is_not_reported_as_a_code_failure(render_mod, report_dir):
    bp = blueprint()
    bp["requirements"][1]["status"] = "blocked"  # REQ-02 failed in junit, but the blueprint says blocked
    rows = {r["id"]: r for r in render_mod.requirement_rows(bp, render_mod.collect_results(bp, report_dir))}
    assert rows["REQ-02"]["verdict"] == "blocked"
    bp["requirements"][0]["status"] = "blocked"  # REQ-01 has passing tests, so it is not blocked
    rows = {r["id"]: r for r in render_mod.requirement_rows(bp, render_mod.collect_results(bp, report_dir))}
    assert rows["REQ-01"]["verdict"] == "pass"


def test_disagreement_overrides_the_test_result(render_mod, report_dir):
    bp = blueprint(disagreements=[{"req_id": "REQ-01", "intake_expects": "rag:admin", "source_does": "rag:audit"}])
    rows = {r["id"]: r for r in render_mod.requirement_rows(bp, render_mod.collect_results(bp, report_dir))}
    assert rows["REQ-01"]["verdict"] == "disagreement"
    page = render_mod.render(bp, render_mod.collect_results(bp, report_dir), "03-Nov-2026 10:00 UTC")
    assert "1 intake/source disagreement(s)" in page
    assert "intake expects rag:admin; source does rag:audit" in page


def test_report_is_self_contained(render_mod, report_dir):
    bp = blueprint()
    page = render_mod.render(bp, render_mod.collect_results(bp, report_dir), "03-Nov-2026 10:00 UTC")
    assert "<link" not in page
    assert not re.search(r"<script[^>]+src=", page)
    assert "@import" not in page
    # The only URL is the ticket link itself.
    assert re.findall(r"https?://[^\s\"'<]+", page) == ["https://oktainc.atlassian.net/browse/DPE-1"]


def test_report_shows_counts_runs_and_sections(render_mod, report_dir):
    bp = blueprint()
    page = render_mod.render(bp, render_mod.collect_results(bp, report_dir), "03-Nov-2026 10:00 UTC")
    assert '<div class="v">5</div><div class="k">Tests run</div>' in page
    assert '<div class="v ok">2</div><div class="k">Passed (40%)</div>' in page
    assert '<div class="v bad">2</div><div class="k">Failed</div>' in page
    assert "user declined" in page
    assert "Docstring says it warns; code returns silently." in page
    assert "UI tests (not supported in v1)" in page
    assert "existing / unmapped" in page
    assert "Generated 03-Nov-2026 10:00 UTC" in page


def test_untrusted_ticket_text_is_escaped(render_mod, report_dir):
    bp = blueprint(
        ticket={"key": "DPE-1", "url": "javascript:alert(1)", "summary": "<img src=x onerror=alert(1)>"},
    )
    bp["requirements"][0]["scenario"] = "<script>alert('x')</script>"
    page = render_mod.render(bp, render_mod.collect_results(bp, report_dir), "now")
    assert "<img src=x" not in page
    assert "&lt;img src=x onerror=alert(1)&gt;" in page
    assert "<script>alert" not in page
    assert 'href="javascript:' not in page
    # Failure text from JUnit is escaped too.
    assert "AssertionError: expected ValueError &lt;script&gt;" in page


def test_main_writes_the_report(render_mod, report_dir, capsys):
    bp_path = report_dir / "blueprint.json"
    bp_path.write_text(json.dumps(blueprint()), encoding="utf-8")
    out = report_dir / "out" / "report.html"
    assert render_mod.main(["--blueprint", str(bp_path), "--out", str(out), "--generated-at", "fixed"]) == 0
    assert out.exists() and "<!DOCTYPE html>" in out.read_text(encoding="utf-8")
    assert capsys.readouterr().out.strip() == f"report: {out} (2 passed, 2 failed, 1 skipped)"


def test_no_tests_executed(render_mod):
    bp = blueprint(runs=[{"label": "auto", "kind": "auto", "status": "not_run", "reason": "BLOCKED: missing fastapi"}])
    page = render_mod.render(bp, [], "now")
    assert "No tests were executed" in page
    assert "BLOCKED: missing fastapi" in page


# A valid 1x1 PNG.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cfc0f01f0005fe02fea7a6"
    "bd0b0000000049454e44ae426082"
)

_UI_JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="2">
  <testcase classname="tests.generated.test_demo_ui_live" name="test_req12_login_errors[REQ-12-server_error]" time="1.2">
    <properties><property name="screenshot" value="screenshots/req12.png"/></properties>
  </testcase>
  <testcase classname="tests.generated.test_demo_ui_live" name="test_req13_callback" time="0.9">
    <properties><property name="screenshot" value="screenshots/missing.png"/></properties>
  </testcase>
</testsuite></testsuites>
"""


@pytest.fixture
def ui_report_dir(tmp_path):
    (tmp_path / "junit-ui.xml").write_text(_UI_JUNIT, encoding="utf-8")
    (tmp_path / "screenshots").mkdir()
    (tmp_path / "screenshots" / "req12.png").write_bytes(_PNG)
    return tmp_path


def _ui_blueprint():
    return blueprint(
        requirements=[{"id": "REQ-12", "type": "ui", "scenario": "login errors", "expected": "message", "status": "live"}],
        runs=[{"label": "ui", "kind": "live", "status": "ran", "junit": "junit-ui.xml"}],
    )


def test_screenshot_properties_are_read(render_mod, ui_report_dir):
    results = render_mod.read_junit(ui_report_dir / "junit-ui.xml", "ui")
    assert [r["screenshots"] for r in results] == [["screenshots/req12.png"], ["screenshots/missing.png"]]


def test_screenshots_are_embedded_inline(render_mod, ui_report_dir):
    bp = _ui_blueprint()
    page = render_mod.render(bp, render_mod.collect_results(bp, ui_report_dir), "now", ui_report_dir)
    import base64

    assert f'src="data:image/png;base64,{base64.b64encode(_PNG).decode()}"' in page
    assert "screenshot not found: screenshots/missing.png" in page
    assert not re.search(r'src="(?!data:)', page)  # nothing loaded from outside the file


def test_oversized_screenshot_is_not_embedded(render_mod, ui_report_dir, monkeypatch):
    monkeypatch.setattr(render_mod, "MAX_SCREENSHOT_BYTES", 10)
    bp = _ui_blueprint()
    page = render_mod.render(bp, render_mod.collect_results(bp, ui_report_dir), "now", ui_report_dir)
    assert "screenshot too large to embed: screenshots/req12.png" in page
    assert "data:image/png;base64" not in page
