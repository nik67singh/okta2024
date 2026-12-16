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
    assert [t["name"] for t in c.TEAM] == [
        "Saravanan Paramasivan", "Vi Dao", "Himanshu Tiwari", "Nikhil Singh", "Joseph Hauter",
    ]


def test_no_individual_slack_links():
    # The team is reached through #tdi-devprod-support only.
    # Names only: no job titles on the page.
    assert all(set(t) == {"name", "color"} for t in c.TEAM)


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


def test_updates_are_newest_first_and_the_card_shows_the_latest():
    from datetime import datetime
    days = [datetime.strptime(when + " 2026", "%b %d %Y") for when, _, _ in c.UPDATES]
    assert days == sorted(days, reverse=True)
    assert all(title and desc.endswith(".") for _, title, desc in c.UPDATES)
    from tdi_portal.pages.overview import updates
    text = str(updates().render())
    assert c.UPDATES[0][1] in text and c.UPDATES[c.UPDATES_SHOWN - 1][1] in text
    assert c.UPDATES[c.UPDATES_SHOWN][2][:40] not in text  # older entries stay in the list, not on the card


def test_roadmap_has_no_sprints():
    assert not any("Sprint" in name or "Sprint" in what for name, what, _ in c.ROADMAP)


def test_roadmap_statuses_are_known_and_one_phase_is_current():
    statuses = [status for _, _, status in c.ROADMAP]
    assert set(statuses) <= {"Done", "In progress", "Planned"}
    assert statuses.count("In progress") == 1
    # Done before current before planned, so the timeline reads top to bottom.
    order = {"Done": 0, "In progress": 1, "Planned": 2}
    assert [order[s] for s in statuses] == sorted(order[s] for s in statuses)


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


# ---- shareable Overview and Onboarding navigation ----


def _nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _nodes(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _nodes(child)


def _props(node):
    return {key.strip('"'): value for prop in node.get("props", [])
            for key, _, value in [prop.partition(":")]}


def _route_destinations(component):
    return [_props(node)["to"] for node in _nodes(component.render())
            if node.get("name") == "ReactRouterLink" and _props(node).get("target") != '"_blank"'
            and not _props(node)["to"].startswith(('"https://', '"http://'))]


def _load_guide(guide, monkeypatch, url):
    from reflex.istate.data import ReflexURL, RouterData
    monkeypatch.setattr(type(guide), "router", RouterData(url=ReflexURL(url)))
    return OnboardingState.event_handlers["load_from_link"].fn(guide)


@pytest.mark.parametrize("offer", [o for o in c.OFFERS if "soon" not in o], ids=lambda o: o["title"])
def test_overview_offers_are_links_to_known_destinations(offer):
    from tdi_portal.pages.overview import offer_card
    go = offer["go"]
    expected = "/" + go.removeprefix("tab:") if go.startswith("tab:") else f"/onboarding?step={go}#step-{go}"
    component = offer_card(offer)
    assert _route_destinations(component) == ['"' + expected + '"']
    assert "on_click" not in component.event_triggers
    assert "&:focus-visible" in str(component.style)
    assert not any(n.get("name") in ("button", "RadixThemesButton") for n in _nodes(component.render()))


def test_coming_soon_offers_remain_disabled_not_links():
    from tdi_portal.pages.overview import offer_card
    for offer in c.OFFERS:
        if "soon" in offer:
            component = offer_card(offer)
            assert _route_destinations(component) == []
            assert _props(component.render())["disabled"] == "true"


def test_overview_ctas_use_real_page_links():
    from tdi_portal.pages import overview
    assert _route_destinations(overview.hero()) == ['"/onboarding"', '"/dashboard"']
    # "Projects we handle" is the side column's first card. Its "every run" link goes to
    # Reports, the one page that lists them all; the Dashboard only summarises runs.
    assert _route_destinations(overview.projects_card()) == ['"/reports"']
    labels = [node.get("contents") for node in _nodes(overview.projects_card().render())]
    assert '"See every run in Reports"' in labels and '"See every run on the Dashboard"' not in labels
    assert _route_destinations(overview.work_with_us()) == ['"/onboarding?path=new#onboarding-steps"']


@pytest.mark.parametrize("variant,color", [("solid", "var(--accent-contrast)"), ("outline", "var(--accent-11)"),
                                            ("ghost", "var(--accent-11)")])
def test_internal_link_button_has_one_anchor_not_nested_interactive_markup(variant, color):
    from tdi_portal.pages.onboarding import link_button
    tree = link_button("Open Dashboard", href="/dashboard", is_external=False, variant=variant).render()
    assert tree["name"] == "RadixThemesButton"
    assert _props(tree)["asChild"] == "true"
    link = tree["children"][0]
    assert link["name"] == "RadixThemesLink" and _props(link)["asChild"] == "true"
    assert _props(link)["css"].count(color) == 2  # normal and hover retain button contrast
    assert link["children"][0]["name"] == "ReactRouterLink"
    assert not any(n.get("name") in ("a", "button") for n in _nodes(tree))
    assert not any("target" in _props(n) for n in _nodes(tree))


def test_onboarding_entry_opens_step_and_clears_only_incompatible_path(guide, monkeypatch):
    guide.path, guide.collapsed_csv, guide.done_csv = "debug", "reports,ci", "ci"
    event = _load_guide(guide, monkeypatch, "/onboarding?step=ci#step-ci")
    assert guide.path == "" and guide.collapsed == ["reports"]
    assert guide.done == ["ci"]
    assert "step-ci" in str(event.args)


def test_onboarding_entry_retains_path_containing_requested_step(guide, monkeypatch):
    guide.path, guide.collapsed_csv = "debug", "reports,local"
    _load_guide(guide, monkeypatch, "/onboarding?step=reports#step-reports")
    assert guide.path == "debug" and guide.collapsed == ["local"]


@pytest.mark.parametrize("url", ["/onboarding", "/onboarding?step=unknown", "/onboarding?step=tab:dashboard",
                                  "/onboarding?step=../ci&path=unknown"])
def test_onboarding_entry_ignores_unknown_step_and_path(guide, monkeypatch, url):
    guide.path, guide.collapsed_csv = "debug", "reports,local"
    assert _load_guide(guide, monkeypatch, url) is None
    assert guide.path == "debug" and guide.collapsed == ["reports", "local"]


def test_onboarding_entry_applies_repeated_query_changes(guide, monkeypatch):
    guide.collapsed_csv = "ci,local"
    _load_guide(guide, monkeypatch, "/onboarding?step=ci#step-ci")
    assert guide.collapsed == ["local"]
    _call(guide, "toggle_collapsed", "ci")
    _load_guide(guide, monkeypatch, "/onboarding?step=local#step-local")
    assert guide.collapsed == ["ci"]
    _load_guide(guide, monkeypatch, "/onboarding?step=ci#step-ci")
    assert guide.collapsed == []


def test_start_new_project_link_selects_path_on_each_visit(guide, monkeypatch):
    guide.path = "debug"
    event = _load_guide(guide, monkeypatch, "/onboarding?path=new#onboarding-steps")
    assert guide.path == "new" and "onboarding-steps" in str(event.args)
    _load_guide(guide, monkeypatch, "/onboarding?path=new#onboarding-steps")
    assert guide.path == "new"


def test_onboarding_dashboard_link_contains_selected_scope(guide):
    from tdi_portal.pages import onboarding as page
    guide.report_bot, guide.report_env = "okta_one_udp", "prod"
    assert guide.dashboard_link == "/dashboard?project=okta_one_udp&env=prod"
    assert _route_destinations(page.start_step()) == ['"/dashboard"']
    assert _route_destinations(page.reports_step()) == [str(OnboardingState.dashboard_link)]
    assert "open_dashboard" not in OnboardingState.event_handlers


@pytest.mark.parametrize("builder", ["start_step", "access_step", "ecr_existing", "ecr_new"])
def test_onboarding_callout_text_does_not_nest_paragraphs(builder):
    # Callout.Text already renders <p>. A nested Text must be inline, otherwise
    # the browser repairs SSR HTML and React cannot hydrate the same DOM (#418).
    from tdi_portal.pages import onboarding as page
    tree = getattr(page, builder)().render()
    callouts = [node for node in _nodes(tree) if node.get("name") == "RadixThemesCallout.Text"]
    assert callouts
    for callout in callouts:
        for node in _nodes(callout.get("children", [])):
            if node.get("name") == "RadixThemesText":
                assert _props(node).get("as") == '"span"', builder


def test_onboarding_step_scrolls_after_its_target_mounts():
    from tdi_portal.pages.onboarding import ci_step

    def components(component):
        yield component
        for child in component.children:
            yield from components(child)

    card = next(component for component in components(ci_step()) if component.id == "step-ci")
    assert "on_mount" in card.event_triggers
    assert "step-ci" in str(card.event_triggers["on_mount"])
    assert "scrollMarginTop" in card.style
