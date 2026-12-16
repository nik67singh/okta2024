"""Tests for the Overview tab's data and the Onboarding step collapse.

States are built directly, so no S3 access or running server is needed.
"""

import pytest

from tdi_portal import onboarding_content as onboarding
from tdi_portal import overview_content as c
from tdi_portal.pages.dashboard import ReportsState
from tdi_portal.pages.onboarding import OnboardingState


def report(project, status, test="ui_test", env="dev", uploaded_at="2026-10-14T00:00:00"):
    return {"project": project, "status": status, "test": test, "env": env,
            "uploaded_at": uploaded_at, "uploaded": uploaded_at[:10]}


# ---- Overview content ----


def test_every_bot_has_a_nightly_entry():
    assert set(c.NIGHTLY) == set(onboarding.BOT_IDS)


def test_offers_point_at_real_onboarding_steps():
    for o in c.OFFERS:
        go = o.get("go", "")
        assert not go or go.startswith("tab:") or go in onboarding.STEP_IDS, o["title"]


def test_team_order():
    assert [(t["name"], t["role"]) for t in c.TEAM] == [
        ("Saravanan Paramasivan", "Manager"),
        ("Vi Dao", "Staff Software Engineer"),
        ("Himanshu Tiwari", "Senior Software Engineer"),
        ("Nikhil Singh", "Senior Software Engineer"),
        ("Joseph Hauter", "Associate Software Engineer"),
    ]


def test_no_individual_slack_links():
    # The team is reached through #tdi-devprod-support only.
    assert all(set(t) == {"name", "role", "color"} for t in c.TEAM)


def test_support_channel_is_first_and_shared():
    from tdi_portal.pages.onboarding import HELP_LINKS
    from tdi_portal.pages.overview import _channels
    url = "https://okta.enterprise.slack.com/archives/C0C934BB5TP"
    assert onboarding.SUPPORT_URL == url
    assert _channels()[0]["href"] == url and _channels()[0]["label"] == "#tdi-devprod-support"
    assert any(h["href"] == url for h in HELP_LINKS)


def test_no_gating_claims_before_the_cicd_side():
    # Holding a promotion is GitOps Deployment's job (roadmap), not the tests'.
    text = " ".join(str(v) for v in (c.HERO_STATS, c.PRINCIPLES, c.OWNS, c.OFFERS, c.WORK_WITH_US, c.UPDATES))
    for word in ("ArgoCD", "gate", "block", "promotion"):
        assert word.lower() not in text.lower(), word


def test_argocd_is_called_gitops_deployment_on_both_tabs():
    from tdi_portal.pages.dashboard import TEST_LABELS
    text = str((onboarding.PATHS, onboarding.STEPS, onboarding.HERO_STATS, onboarding.TEST_CATEGORIES,
                onboarding.RUN_COMMANDS, c.OWNS, c.OFFERS, TEST_LABELS))
    assert "ArgoCD" not in text
    assert TEST_LABELS["pr_gate_test"] == "GitOps Deployment"


def test_initials():
    assert c.initials("Himanshu Tiwari") == "HT"
    assert c.initials("Vi Dao") == "VD"
    assert c.initials("Saravanan Paramasivan") == "SP"


def test_roadmap_has_no_sprints():
    assert not any("Sprint" in name or "Sprint" in what for name, what, _ in c.ROADMAP)


# ---- latest result per project ----


@pytest.fixture
def reports():
    return ReportsState(_reflex_internal_init=True)


def test_latest_by_project_takes_newest_judged_report(reports):
    # Newest first, as s3_reports returns them. A Scored eval report says
    # nothing about pass/fail, so the newest Passed/Failed one is used.
    reports._reports = [
        report("okta_one", "Scored", test="openevals_test", uploaded_at="2026-10-14T03:00:00"),
        report("okta_one", "Failed", env="uat", uploaded_at="2026-10-14T02:00:00"),
        report("okta_one", "Passed", uploaded_at="2026-10-13T02:00:00"),
        report("external_cs", "Passed", test="security_test"),
    ]
    latest = reports.latest_by_project
    assert latest["okta_one"]["status"] == "Failed"
    assert latest["okta_one"]["env"] == "UAT"
    assert latest["external_cs"]["status"] == "Passed"
    assert "okta_one_udp" not in latest


def test_latest_by_project_skips_unrecognised_only(reports):
    reports._reports = [report("okta_one_udp", "")]
    assert reports.latest_by_project == {}


def test_project_status_covers_every_project_with_reports(reports):
    # The Overview only reads project_status[bid] when it's present, so every
    # project with any report must have an entry, judged or not.
    reports._reports = [
        report("okta_one", "Passed", test="smoke_test", env="dev"),
        report("external_cs", "Scored", test="openevals_test"),
        report("okta_one_udp", ""),
    ]
    status = reports.project_status
    assert status["okta_one"] == {"state": "result", "status": "Passed", "detail": "Smoke · DEV"}
    assert status["external_cs"]["state"] == "unjudged"
    assert status["okta_one_udp"]["state"] == "unjudged"
    assert "okta_one_studio" not in status


def test_failed_report_open_is_not_a_load_error(reports, monkeypatch):
    # Opening one report can fail after the list loaded fine; the Overview
    # reads load_error, so that must stay empty.
    from botocore.exceptions import ClientError
    from tdi_portal import s3_reports

    def fail(key):
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "denied"}}, "GetObject")

    monkeypatch.setattr(s3_reports, "report_url", fail)

    async def allowed():
        return ["okta_one"]  # this user may see the project; the S3 signing is what fails

    import asyncio
    monkeypatch.setattr(type(reports), "_allowed", lambda self: allowed())
    asyncio.run(ReportsState.event_handlers["open_report"].fn(reports, "okta_one/dev/ui_test/run/report.html"))
    assert reports.error.startswith("Could not open report")
    assert reports.load_error == ""


def test_project_status_empty_without_reports(reports):
    reports._reports = []
    assert reports.project_status == {}


# ---- Onboarding collapse ----


@pytest.fixture
def guide():
    return OnboardingState(_reflex_internal_init=True)


def _call(state, name, *args):
    OnboardingState.event_handlers[name].fn(state, *args)


def test_marking_done_collapses_and_unmarking_opens(guide):
    _call(guide, "toggle_done", "start")
    assert "start" in guide.done and "start" in guide.collapsed
    _call(guide, "toggle_done", "start")
    assert "start" not in guide.done and "start" not in guide.collapsed


def test_chevron_toggles_one_card(guide):
    _call(guide, "toggle_collapsed", "access")
    assert guide.collapsed == ["access"]
    _call(guide, "toggle_collapsed", "access")
    assert guide.collapsed == []


def test_collapse_all_only_touches_visible_steps(guide):
    # "debug" shows reports, observe, local; a card closed elsewhere stays closed.
    _call(guide, "toggle_collapsed", "ecr")
    guide.path = "debug"
    _call(guide, "toggle_all_collapsed")
    assert set(guide.collapsed) == {"ecr", *onboarding.steps_for("debug")}
    assert guide.all_collapsed
    _call(guide, "toggle_all_collapsed")
    assert guide.collapsed == ["ecr"]


def test_jumping_to_a_step_opens_it(guide):
    _call(guide, "toggle_collapsed", "ci")
    _call(guide, "go_to", "ci")
    assert "ci" not in guide.collapsed


def test_unknown_step_ids_are_ignored(guide):
    _call(guide, "toggle_collapsed", "nope")
    _call(guide, "toggle_done", "nope")
    assert guide.collapsed == [] and guide.done == []


def test_roadmap_step_removed_from_onboarding():
    assert "roadmap" not in onboarding.STEP_IDS
