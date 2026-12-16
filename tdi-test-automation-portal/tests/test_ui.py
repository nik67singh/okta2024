"""Focused rendering contracts for accessible controls and the portal shell."""

from types import SimpleNamespace

import pytest
import reflex as rx

from tdi_portal import tdi_portal as shell
from tdi_portal.nav import MOVED, ROUTES, TABS, NavState, legacy_destination, moved_destination
from tdi_portal.pages import access, accessibility, dashboard, github_actions, onboarding, overview, performance


def _nodes(value):
    """Walk Reflex's rendered dicts, including conditional and match branches."""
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


def _one(tree, *, tag=None, text=None, **props):
    matches = [
        node for node in _nodes(tree)
        if (tag is None or node.get("name", "").strip('"') == tag)
        and (text is None or str(rx.Var.create(text)) in [child.get("contents") for child in _nodes(node)])
        and all(_props(node).get(key) == str(rx.Var.create(value)) for key, value in props.items())
    ]
    assert len(matches) == 1, (tag, text, props, len(matches))
    return matches[0]


@pytest.mark.parametrize(
    "factory,input_model,prefix",
    [(github_actions.run_field, github_actions.RunInput, "ga")],
    ids=["github-actions"],
)
@pytest.mark.parametrize(
    "kind,tag",
    [("string", "DebounceInput"), ("choice", "RadixThemesSelect.Trigger"), ("boolean", "RadixThemesSwitch")],
)
@pytest.mark.parametrize("description", ["Choose an environment", ""], ids=["description", "no-description"])
def test_run_input_visible_labels_and_descriptions(factory, input_model, prefix, kind, tag, description):
    tree = factory(github_actions.run_input({"name": "environment", "type": kind, "description": description,
                                             "options": ["dev", "uat"], "required": False}, "dev")).render()
    field_id = f"{prefix}-input-environment"
    label_id = f"{prefix}-label-environment"
    description_id = f"{prefix}-description-environment"
    _one(tree, tag="label", text="environment", id=label_id, htmlFor=field_id)

    match = next(node for node in _nodes(tree) if "match_cases" in node)
    assert match["cond"] == str(rx.Var.create(kind))
    branches = {values[0]: branch for values, branch in match["match_cases"]}
    branch = branches.get(str(rx.Var.create(kind)), match["default"])
    control = _one(branch, tag=tag, id=field_id)
    props = _props(control)
    if kind != "string":
        assert props["aria-labelledby"] == str(rx.Var.create(label_id))
    else:
        assert props["element"] == "RadixThemesTextField.Root"
    assert props["aria-describedby"] == str(rx.cond(bool(description), description_id, ""))
    _one(tree, id=description_id, text=description)
    description_condition = next(
        node for node in _nodes(tree) if "cond_state" in node
        and any(_props(child).get("id") == str(rx.Var.create(description_id))
                for child in _nodes(node["true_value"]))
    )
    assert description_condition["cond_state"] == str(rx.Var.create(bool(description)))


def test_choices_are_a_described_dropdown():
    suite = github_actions.run_input({"name": "test_suite", "type": "choice", "description": "Suite", "required": True,
                                      "options": ["rate_limit - Burst behaviour (5 tests)", "all - Every test"]},
                                     "rate_limit - Burst behaviour (5 tests)")
    assert suite.title == "Test suite" and suite.icon == "list-checks"
    assert [(c.key, c.detail) for c in suite.choices] == [("rate_limit", "Burst behaviour (5 tests)"), ("all", "Every test")]
    assert (suite.value_key, suite.value_detail) == ("rate_limit", "Burst behaviour (5 tests)")
    tree = github_actions.run_field(suite).render()
    trigger = _one(tree, tag="RadixThemesSelect.Trigger", id="ga-input-test_suite")
    assert _props(trigger)["aria-labelledby"] == '"ga-label-test_suite"'
    env = github_actions.run_input({"name": "environment", "type": "choice", "description": "", "required": True,
                                    "options": ["dev", "uat", "prod"]}, "uat")
    assert [c.color for c in env.choices] == ["blue", "amber", "red"]
    assert (env.value_color, env.value_icon) == ("amber", "test-tube-diagonal")
    _one(github_actions.run_field(env).render(), tag="RadixThemesSelect.Trigger", id="ga-input-environment")
    assert github_actions.run_input({"name": "build_sha", "type": "string", "description": "", "required": False,
                                     "options": []}, "").title == "Build SHA"


def test_picker_filters_by_project_chip_and_search():
    state = github_actions.ActionsState(_reflex_internal_init=True)
    state.allowed_projects, state.contents = ["okta_one", "external_cs"], False
    state._present = ["okta-one-smoke.yml", "external-cs-eval-tests.yml"]
    state.pick_project = "external_cs"
    assert [w["file"] for w in github_actions.ActionsState.computed_vars["pick_rows"].fget(state)] == ["external-cs-eval-tests.yml"]
    state.pick_project, state.pick_search = "", "smoke"
    assert [w["file"] for w in github_actions.ActionsState.computed_vars["pick_rows"].fget(state)] == ["okta-one-smoke.yml"]
    chips = github_actions.ActionsState.computed_vars["pick_projects"].fget(state)
    assert [(c["label"], c["count"]) for c in chips] == [("All", "2"), ("Okta One", "1"), ("External CS", "1")]
    github_actions.ActionsState.event_handlers["set_pick_project"].fn(state, "all")
    assert state.pick_project == ""


def test_actions_dialog_branch_help_and_preset_name():
    tree = github_actions.run_dialog().render()
    _one(tree, tag="label", text="Branch", htmlFor="ga-run-ref")
    branch = _one(tree, tag="DebounceInput", id="ga-run-ref")
    assert _props(branch)["aria-describedby"] == '"ga-run-ref-description"'
    _one(tree, id="ga-run-ref-description", text="Type to search recent branches, or enter any branch name.")
    _one(tree, tag="DebounceInput", **{"aria-label": "Preset name"})


def test_actions_activity_update_toolbar_wraps():
    toolbar = _one(github_actions.activity_card().render(), tag="RadixThemesFlex", text="Update", direction="row")
    assert _props(toolbar)["wrap"] == '"wrap"'


def test_actions_calendar_legend_wraps_without_separating_swatches_and_labels():
    legend = _one(github_actions.calendar_card().render(), tag="RadixThemesFlex", text="today", direction="row")
    assert _props(legend)["wrap"] == '"wrap"'
    for state, label in [("pass", "all passed"), ("fail", "something failed"), ("none", "no scheduled run")]:
        pair = _one(legend["children"], tag="RadixThemesFlex", text=label, direction="row")
        assert len(pair["children"]) == 2
        assert _props(pair).get("wrap") in (None, '"nowrap"')
        _one(pair["children"], tag="RadixThemesBox", className=f"ga-cal c-{state}")
        _one(pair["children"], tag="RadixThemesText", text=label)


def test_actions_segmented_control_root_has_responsive_class():
    _one(github_actions.activity_card().render(), tag="RadixThemesSegmentedControl.Root", className="ga-responsive-segments")


def test_gitops_view_is_chosen_with_named_dropdowns():
    bar = github_actions.filters().render()
    for name in ["Project", "Environment", "Time range", "Branches"]:
        _one(bar, tag="RadixThemesSelect.Trigger", **{"aria-label": name})
    _one(github_actions.workflows_card().render(), tag="RadixThemesSelect.Trigger", **{"aria-label": "Trigger"})
    assert [o["value"] for o in github_actions.RANGE_OPTIONS] == [v for v, _ in github_actions.RANGES]
    assert [o["value"] for o in github_actions.TRIGGER_OPTIONS] == [v for v, _ in github_actions.TRIGGER_FILTERS]
    assert [e for e, *_ in github_actions.ENVS] == ["all", "dev", "uat", "prod"]


def test_access_email_has_persistent_name_without_new_browser_validation():
    tree = access.access_tab().render()
    email = _one(tree, tag="DebounceInput", **{"aria-label": "Add user by Okta email"})
    assert "type" not in _props(email)
    assert "required" not in _props(email)


@pytest.mark.parametrize(
    "factory,names",
    [(dashboard.filters, ["Project", "Environment", "Test type", "Date range"])],
    ids=["dashboard"],
)
def test_filter_names_are_on_interactive_triggers(factory, names):
    tree = factory().render()
    for name in names:
        _one(tree, tag="RadixThemesSelect.Trigger", **{"aria-label": name})


@pytest.mark.parametrize("factory", [overview.hero, onboarding.hero, dashboard.hero, github_actions.hero],
                         ids=["overview", "onboarding", "dashboard", "github-actions"])
def test_hero_stats_use_one_column_until_xs_breakpoint(factory):
    grid = _one(factory().render(), tag="RadixThemesGrid")
    assert _props(grid)["columns"] == str(rx.Var.create({"initial": "1", "xs": "2"}))


def test_shell_skip_link_targets_focusable_main_and_names_navigation():
    tree = shell.index().render()
    # A native anchor preserves query parameters and avoids a document reload.
    _one(tree, tag="a", text="Skip to main content", href="#main-content")
    _one(tree, tag="main", id="main-content", tabIndex=-1)
    _one(tree, tag="nav", **{"aria-label": "Primary navigation"})


@pytest.mark.parametrize("tab", TABS)
@pytest.mark.parametrize("active", [True, False])
def test_navigation_link_announces_current_page(tab, active):
    tree = shell.nav_link(tab.title(), tab, tab if active else "other").render()
    link = _one(tree, tag="RadixThemesLink", text=tab.title())
    assert _props(link)["aria-current"] == str(rx.Var.create("page" if active else "false"))
    _one(tree, tag="ReactRouterLink", to=ROUTES[tab])
    assert not any(node.get("name") == "button" for node in _nodes(tree))


def test_dashboard_pagination_announces_current_page_and_wraps():
    page = rx.Var.create(2)
    button = _one(dashboard.page_button(page).render(), tag="RadixThemesButton")
    assert _props(button)["aria-current"] == str(rx.cond(page == dashboard.ReportsState.table_page, "page", "false"))

    footer = dashboard.table_footer().render()
    _one(footer, tag="RadixThemesFlex", wrap="wrap")
    previous = _one(footer, tag="RadixThemesButton", text="Previous")
    following = _one(footer, tag="RadixThemesButton", text="Next")
    assert _props(previous)["disabled"] == str(dashboard.ReportsState.table_page == 1)
    assert _props(following)["disabled"] == str(dashboard.ReportsState.table_page == dashboard.ReportsState.page_count)


@pytest.mark.parametrize("tab", TABS)
def test_legacy_links_redirect_to_registered_pages(tab):
    assert legacy_destination(f"/?tab={tab}") == ROUTES[tab]


@pytest.mark.parametrize("tab", ["", "unknown", "Dashboard", "../actions", "//example.com"])
def test_legacy_links_never_accept_arbitrary_destinations(tab):
    assert legacy_destination(f"/?tab={tab}") == "/overview"


@pytest.mark.parametrize("tab", ["dashboard", "gitops", "", "unknown", "overview"])
def test_root_redirect_replaces_the_compatibility_history_entry(tab):
    state = SimpleNamespace(router=SimpleNamespace(url=f"/?tab={tab}"))
    result = NavState.event_handlers["open_from_link"].fn(state)
    args = {str(name): value._var_value for name, value in result.args}
    assert args["path"] == ROUTES.get(tab, "/overview")
    assert args["replace"] is True


@pytest.mark.parametrize("old", sorted(MOVED))
def test_renamed_tabs_land_on_gitops_with_their_filters(old):
    assert legacy_destination(f"/?tab={old}&project=okta_one#ga-workflows") == "/gitops?project=okta_one#ga-workflows"
    assert moved_destination(f"https://portal.example/{old}?project=okta_one&days=30#ga-workflows") \
        == "/gitops?project=okta_one&days=30#ga-workflows"
    state = SimpleNamespace(router=SimpleNamespace(url=f"/{old}?days=1"))
    result = NavState.event_handlers["open_moved"].fn(state)
    args = {str(name): value._var_value for name, value in result.args}
    assert args["path"] == "/gitops?days=1" and args["replace"] is True


def test_nav_has_gitops_and_no_workflows_or_github_actions_tab():
    nav = _one(shell.topbar("overview").render(), tag="nav", **{"aria-label": "Primary navigation"})
    labels = [c["contents"].strip('"') for b in _nodes(nav) if b.get("name", "").strip('"') == "ReactRouterLink"
              for c in _nodes(b) if "contents" in c]
    assert "GitOps" in labels and "Workflows" not in labels and "GitHub Actions" not in labels


def _loading(node):
    return _props(node).get("loading")


def test_my_run_row_buttons_spin_for_their_own_row():
    row = rx.Var.create(github_actions.MyRun(key="run-6", run_id=6, color="red", name="Smoke")).to(github_actions.MyRun)
    tree = github_actions.my_run_row(row).render()
    busy = str(github_actions.ActionsState.row_busy == row.key)
    for tag, label in [("RadixThemesButton", "Re-run failed jobs of "), ("RadixThemesIconButton", "Cancel "),
                       ("RadixThemesIconButton", "Run ")]:
        button = next(n for n in _nodes(tree) if n.get("name", "").strip('"') == tag
                      and label in _props(n).get("aria-label", ""))
        assert _loading(button) == busy, label
    # The row and its actions wrap, so the buttons drop under the run on a phone.
    rows = [n for n in _nodes(tree) if n.get("name", "").strip('"') == "RadixThemesFlex" and _props(n).get("wrap") == '"wrap"']
    assert any("ga-myrun" in _props(n).get("className", "") for n in rows) and len(rows) >= 3


def test_activity_update_spins_and_first_load_isnt_shown_as_empty():
    tree = github_actions.activity_card().render()
    update = _one(tree, tag="RadixThemesButton", text="Update")
    assert _loading(update) == str(github_actions.ActionsState.activity_loading)
    loading_text = str(rx.Var.create("Loading team activity…"))
    loading = next(node for node in _nodes(tree) if "cond_state" in node
                   and any(child.get("contents") == loading_text for child in _nodes(node["true_value"])))
    assert loading["cond_state"] == str(github_actions.ActionsState.activity_loading)
    empty = next(node for node in _nodes(loading["false_value"]) if "cond_state" in node)
    assert empty["cond_state"] == str(github_actions.ActionsState.activity_loaded &
                                      (github_actions.ActionsState.activity_error == ""))
    _one(empty["true_value"], tag="RadixThemesText", text="No activity yet.")


def test_preset_and_older_runs_buttons_show_progress():
    dialog = github_actions.run_dialog().render()
    save = _one(dialog, tag="RadixThemesButton", text="Save as preset")
    assert _loading(save) == str(github_actions.ActionsState.preset_busy)
    older = _one(github_actions.my_runs_card().render(), tag="RadixThemesButton", text="Show older runs")
    assert _loading(older) == str(github_actions.ActionsState.my_runs_busy)


def test_access_buttons_spin_and_table_has_loading_and_empty_states():
    tab = access.access_tab().render()
    add = _one(tab, tag="RadixThemesButton", text="Add & assign")
    assert _props(add)["disabled"] == str((access.AccessState.new_email.strip() == "") | access.AccessState.busy)
    assert "busy" in _loading(add)
    for empty in ["No users yet.", "No teams yet.", "No permissions yet."]:
        _one(tab, tag="RadixThemesText", text=empty)
    for dialog, label in [(access._dialog(), "Save"), (access._delete_dialog(), "Delete"),
                          (access._team_dialog(), "Save"), (access._delete_team_dialog(), "Delete"),
                          (access._permission_dialog(), "Save"), (access._delete_permission_dialog(), "Delete")]:
        tree = dialog.render()
        assert _loading(_one(tree, tag="RadixThemesButton", text=label)) == str(access.AccessState.busy)
        assert _props(_one(tree, tag="RadixThemesButton", text="Cancel"))["disabled"] == str(access.AccessState.busy)


@pytest.mark.parametrize("section, items, empty", [
    (access._users_section, access.AccessState.users, "No users yet."),
    (access._teams_section, access.AccessState.teams, "No teams yet."),
    (access._permissions_section, access.AccessState.permissions, "No permissions yet."),
], ids=["users", "teams", "permissions"])
def test_access_load_error_precedes_success_and_progress_with_retry_binding(section, items, empty):
    tree = section().render()
    retry = _one(tree, tag="RadixThemesButton", text="Retry")
    assert f'"{access.AccessState.get_full_name()}.load"' in _props(retry)["onClick"]

    error = next(node for node in _nodes(tree) if "cond_state" in node
                 and any(child.get("contents") == '"Retry"' for child in _nodes(node["true_value"]))
                 and node["cond_state"] == str(access.AccessState.load_error != ""))
    _one(error["true_value"], tag="RadixThemesCallout.Text", text=access.AccessState.load_error)
    assert not any(node.get("name", "").strip('"') in {"RadixThemesSkeleton", "RadixThemesTable.Root"}
                   for node in _nodes(error["true_value"]))

    loaded = next(node for node in _nodes(error["false_value"]) if "cond_state" in node)
    assert loaded["cond_state"] == str(access.AccessState.loaded)
    _one(loaded["false_value"], tag="RadixThemesSkeleton")
    rows = next(node for node in _nodes(loaded["true_value"]) if "cond_state" in node)
    assert rows["cond_state"] == str(items.length() > 0)
    _one(rows["true_value"], tag="RadixThemesTable.Root")
    _one(rows["false_value"], tag="RadixThemesText", text=empty)


@pytest.mark.parametrize("section, label", [(access._teams_section, "Add team"),
                                            (access._permissions_section, "Add permission")])
def test_access_add_waits_for_the_lists(section, label):
    add = _one(section().render(), tag="RadixThemesButton", text=label)
    assert _props(add)["disabled"] == str(~access.AccessState.loaded)


def test_dashboard_view_and_triage_show_progress():
    row = rx.Var.create({"key": "k", "file": "f", "link": "l"}).to(dict)
    view = _one(dashboard.report_row(row).render(), tag="RadixThemesButton", text="View")
    assert _loading(view) == str(dashboard.ReportsState.opening_key == row["key"])
    item = rx.Var.create({"triage": "", "triage_key": "p/e/t/c", "triage_by": "", "triage_summary": "", "has_cases": True,
                          "can_triage": True, "triage_count": ""}).to(dict)
    # The label switches at runtime ("Triage" or the kind set), so match the one menu button by its binding.
    _one(dashboard.triage_control(item).render(), tag="RadixThemesButton",
         loading=dashboard.ReportsState.triage_pending == item["triage_key"])


# ---- design round 3: styles as props, theme, new heroes ----

@pytest.mark.parametrize("factory", [github_actions.hero, access.hero], ids=["gitops", "access"])
def test_new_heroes_use_the_shared_banner_and_stat_grid(factory):
    tree = factory().render()
    grid = _one(tree, tag="RadixThemesGrid")
    assert _props(grid)["columns"] == str(rx.Var.create({"initial": "1", "xs": "2"}))


def test_gitops_hero_run_button_opens_the_workflow_picker():
    # The header's button opens the picker; picking one opens the usual run form.
    run = _one(github_actions.hero().render(), tag="RadixThemesButton", text="Run workflows")
    assert "can_trigger" in _props(run)["disabled"]
    assert "set_pick_open" in str(run)
    tree = github_actions.github_actions_tab().render()
    assert "pick_open" in str(tree)


def test_gitops_picker_lists_only_runnable_workflows_of_allowed_projects():
    state = github_actions.ActionsState(_reflex_internal_init=True)
    state.allowed_projects = ["okta_one"]
    state.contents = True
    state._present = ["okta-one-smoke.yml", "okta-one-regression.yml", "udp-smoke.yml"]
    state._triggers = {"okta-one-smoke.yml": {"events": ["workflow_dispatch"], "crons": []},
                       "okta-one-regression.yml": {"events": ["schedule"], "crons": []},
                       "udp-smoke.yml": {"events": ["workflow_dispatch"], "crons": []}}
    rows = github_actions.ActionsState.computed_vars["runnable"].fget(state)
    assert [r["file"] for r in rows] == ["okta-one-smoke.yml"]
    # Without the files, any present workflow is offered (GitHub answers 422 otherwise).
    state.contents = False
    rows = github_actions.ActionsState.computed_vars["runnable"].fget(state)
    assert {r["file"] for r in rows} == {"okta-one-smoke.yml", "okta-one-regression.yml"}


def test_picking_a_workflow_closes_the_picker_and_opens_the_run_form():
    state = github_actions.ActionsState(_reflex_internal_init=True)
    state.pick_open = True
    event = github_actions.ActionsState.event_handlers["pick_workflow"].fn(state, "okta-one-smoke.yml")
    assert state.pick_open is False
    assert "open_run" in str(event)


def test_access_stats_come_from_the_loaded_users():
    state = access.AccessState(_reflex_internal_init=True)
    state.users = [
        {"email": "a@okta.com", "role": "Admin", "teams": "—", "permissions": "—", "last_login": "2026-10-01 09:00"},
        {"email": "b@okta.com", "role": "User", "teams": "—", "permissions": "—", "last_login": "Never"},
        {"email": "c@okta.com", "role": "User", "teams": "Okta One", "permissions": "Trigger jobs", "last_login": "Never"},
    ]
    stats = {s["label"]: s["value"] for s in access.AccessState.computed_vars["access_stats"].fget(state)}
    # Admins have every team from Okta, so only b counts as "without teams".
    assert stats == {"Users": "3", "Admins": "1", "Without teams": "1", "Never logged in": "2"}


def test_scale_vars_with_a_string_a_var_and_nothing():
    from tdi_portal.ui import scale_vars
    assert scale_vars("amber") == {"--c3": "var(--amber-3)", "--c6": "var(--amber-6)", "--c9": "var(--amber-9)",
                                   "--c11": "var(--amber-11)", "--cc": "var(--amber-contrast)"}
    assert scale_vars("")["--c9"] == "var(--gray-9)"
    dynamic = scale_vars(rx.Var.create("teal"))["--c9"]
    assert "teal" in str(dynamic) and "gray" in str(dynamic)  # falls back to gray when empty


def test_pages_no_longer_inject_their_own_css():
    import inspect
    for page in [overview, onboarding, dashboard, github_actions, access]:
        source = inspect.getsource(page)
        assert "rx.el.style(" not in source, page.__name__
        assert not [n for n in vars(page) if n.endswith("_CSS")], page.__name__


def test_selected_page_takes_the_theme_accent():
    page = rx.Var.create(2)
    button = _one(dashboard.page_button(page).render(), tag="RadixThemesButton")
    assert _props(button)["color"] == str(rx.cond(page == dashboard.ReportsState.table_page, "", "gray"))


def test_theme_is_indigo_for_contrast():
    import rxconfig
    from reflex_components_radix.plugin import RadixThemesPlugin
    (plugin,) = [p for p in rxconfig.config.plugins if isinstance(p, RadixThemesPlugin)]
    rendered = str(plugin.theme.render())
    assert '"indigo"' in rendered and '"slate"' in rendered


def test_busy_buttons_are_disabled_while_spinning():
    save = _one(github_actions.run_dialog().render(), tag="RadixThemesButton", text="Save as preset")
    assert _props(save)["disabled"] == str((github_actions.ActionsState.preset_name.strip() == "")
                                           | github_actions.ActionsState.preset_busy)


def test_accessibility_uses_the_shared_hero_and_colour_styles():
    # The global ob-hero / c-<scale> CSS is gone; the page must style itself.
    hero = accessibility.hero().render()
    assert not any("ob-" in str(n.get("props", "")) for n in _nodes(hero))
    assert any("linear-gradient(120deg" in p for n in _nodes(hero) for p in n.get("props", []))
    kpi = accessibility.kpi("Violations", "3", "", "red").render()
    assert not any(" c-" in str(n.get("props", "")) for n in _nodes(kpi))
    assert any("--c9" in p and "red-9" in p for n in _nodes(kpi) for p in n.get("props", []))


@pytest.mark.parametrize("factory", [dashboard.dashboard_tab, dashboard.reports_tab, performance.performance_tab],
                         ids=["dashboard", "reports", "performance"])
def test_data_pages_use_the_shared_wide_layout(factory):
    tree = factory().render()
    assert _props(tree)["className"] == '"portal-wide"'
    _one(tree, tag="RadixThemesBox", className="portal-wide")


def test_reports_banner_uses_the_shared_hero_styles_without_new_stats():
    tree = dashboard.reports_hero().render()
    _one(tree, tag="RadixThemesBadge", text="Reports · Test runs")
    _one(tree, tag="RadixThemesHeading", text="Test reports ")
    assert any("linear-gradient(120deg" in p for n in _nodes(tree) for p in n.get("props", []))
    assert not any(n.get("name") == "RadixThemesGrid" for n in _nodes(tree))


# ---- Performance tab ----

def test_primary_navigation_groups_insights_and_testing_tools():
    nav = _one(shell.topbar("overview").render(), tag="nav", **{"aria-label": "Primary navigation"})
    children = nav["children"]
    for index, label, tab in [(0, "Overview", "overview"), (1, "Onboarding", "onboarding"), (4, "GitOps", "gitops")]:
        _one(children[index], tag="ReactRouterLink", text=label, to=ROUTES[tab])
    for index, label, links in [
        (2, "Insights", [("Dashboard", "dashboard"), ("Reports", "reports"), ("Metrics", "metrics")]),
        (3, "Testing Tools", [("Run tests", "run-tests"), ("Accessibility", "accessibility"), ("Performance", "performance")]),
    ]:
        group = children[index]
        assert group["name"] == "RadixThemesDropdownMenu.Root"
        trigger = _one(group, tag="RadixThemesDropdownMenu.Trigger", asChild=True)
        _one(trigger, tag="button", text=label, type="button")
        content = _one(group, tag="RadixThemesDropdownMenu.Content", side="bottom", align="start", sideOffset=4)
        assert len(content["children"]) == len(links)
        for item, (child_label, tab) in zip(content["children"], links):
            assert _props(item)["asChild"] == "true"
            link = _one(item, tag="RadixThemesLink", text=child_label, href=ROUTES[tab], asChild=False,
                        className="portal-nav-item", **{"aria-label": child_label})
            _one(link, className="portal-nav-label", text=child_label)
            _one(link, className="portal-nav-icon", **{"aria-hidden": True})
            descriptions = {"dashboard": "Trends and test results", "reports": "Browse test run reports",
                            "metrics": "Traffic, CPU and scaling per service",
                            "run-tests": "Run, debug and fix tests",
                            "accessibility": "Accessibility scans", "performance": "Load-test results"}
            _one(link, className="portal-nav-description", text=descriptions[tab])
            assert not any(n.get("name") == "ReactRouterLink" for n in _nodes(item))
    admin = next(node for node in _nodes(children[5]) if "cond_state" in node)
    assert admin["cond_state"] == str(shell.UserState.is_admin)
    _one(admin["true_value"], tag="ReactRouterLink", text="Admin", to=ROUTES["access"])
    assert '"overflowX"' in _props(nav)["css"]


@pytest.mark.parametrize("active_tab", TABS)
@pytest.mark.parametrize("label,links", [
    ("Insights", (("Dashboard", "dashboard"), ("Reports", "reports"), ("Metrics", "metrics"))),
    ("Testing Tools", (("Run tests", "run-tests"), ("Accessibility", "accessibility"), ("Performance", "performance"))),
])
def test_navigation_groups_highlight_the_current_parent_and_child(label, links, active_tab):
    group = shell.nav_group(label, links, active_tab)
    active = active_tab in [tab for _, tab in links]
    trigger = group.children[0].children[0]
    assert str(trigger.style["background"]) == str(rx.Var.create(shell.SURFACE_2 if active else "none"))
    assert str(trigger.style["fontWeight"]) == str(rx.Var.create("600" if active else "400"))
    tree = group.render()
    for child_label, tab in links:
        link = _one(tree, tag="RadixThemesLink", text=child_label)
        assert _props(link)["aria-current"] == str(rx.Var.create("page" if active_tab == tab else "false"))
        assert _props(link)["href"] == str(rx.Var.create(ROUTES[tab]))
        assert _props(link)["asChild"] == "false"
        checks = [node for node in _nodes(link) if _props(node).get("className") == '"portal-nav-current"']
        assert len(checks) == int(active_tab == tab)
        if checks:
            assert _props(checks[0])["aria-hidden"] == "true"


def test_navigation_hover_uses_one_browser_local_controller_for_both_groups():
    nav = shell.topbar("overview").children[1]
    hooks = "\n".join(nav._get_all_hooks())
    assert hooks.count('useState("")') == 1
    assert hooks.count('useRef({active:') == 1
    assert "<reflex.Var>" not in hooks  # Raw hook identifiers must be valid JavaScript.
    assert 'event.pointerType !== "mouse"' in hooks
    assert "}, 150)" in hooks
    assert "useEffect(() => () => clearTimeout(" in hooks
    assert "addEventListener" not in hooks
    # Escape on a hover-only menu keeps focus where it is; a keyboard reopen during the
    # closing animation enters the menu itself, since Presence skips mount autofocus.
    escape = hooks.split("escape(event, group) {", 1)[1].split("    },", 1)[0]
    assert 'state.owner === "hover" && !this.within(doc.activeElement, group)) return;' in escape
    assert escape.index("return;") < escape.index('state.owner = "keyboard"')
    assert 'if (state.owner === "keyboard") requestAnimationFrame(() => this.enterMenu(group));' in hooks
    assert "trigger.ownerDocument.activeElement !== trigger) return;" in hooks
    assert nav._memoization_mode.recursive is False
    groups = [nav.children[2], nav.children[3]]
    opened = [_props(group.render())["open"] for group in groups]
    assert opened[0].replace('"Insights"', '"Testing Tools"') == opened[1]
    for group in groups:
        tree = group.render()
        assert _props(tree)["modal"] == "false"
        assert "addEvents" not in _props(tree)["onOpenChange"]
        button = _one(tree, tag="button", className="portal-nav-trigger")
        content = _one(tree, tag="RadixThemesDropdownMenu.Content", className="portal-nav-menu")
        for part in [button, content]:
            props = _props(part)
            for event in ["onPointerEnter", "onPointerLeave", "onPointerDownCapture", "onKeyDownCapture"]:
                assert "(event) => portalNav_" in props[event]
                assert "addEvents" not in props[event]
            assert "onClick" not in props  # Radix owns the existing pointerdown toggle.
        for event in ["onOpenAutoFocus", "onCloseAutoFocus", "onEscapeKeyDown", "onInteractOutside"]:
            assert "(event) => portalNav_" in _props(content)[event]
        assert "inert" in _props(content)
        assert "aria-hidden" in _props(content)


@pytest.mark.parametrize("factory,card,color,title,empty", [
    (dashboard.frequent_failures_card, "frequent", "amber", "Frequent failures that need attention",
     "No test case failed more than once in this range"),
    (dashboard.failures_card, "recent", "red", "Recent failures", "No failed runs in this range"),
])
def test_dashboard_failure_sections_have_readable_highlights_and_keep_collapse_behavior(factory, card, color, title, empty):
    component = factory()
    assert str(component.style["background"]) == str(rx.Var.create("var(--color-panel-solid)"))
    assert str(component.style["border"]) == str(rx.Var.create("1px solid var(--c6)"))
    assert str(component.style["borderTop"]) == str(rx.Var.create("3px solid var(--c9)"))
    assert str(component.style["--c3"]) == str(rx.Var.create(f"var(--{color}-3)"))
    tree = component.render()
    button = _one(tree, tag="button", type="button", **{"aria-controls": "card-" + card})
    folded = dashboard.ReportsState.collapsed_cards.contains(card)
    assert _props(button)["aria-expanded"] == str(rx.cond(folded, "false", "true"))
    assert "toggle_card" in _props(button)["onClick"]
    assert str(rx.Var.create(card)) in _props(button)["onClick"]
    button_css = _props(button)["css"]
    assert '"background"] : "var(--c3)"' in button_css
    assert '"&:focus-visible"' in button_css
    assert '"overflow"] : "hidden"' not in button_css
    # The chevron sits on --c3, and on --c6 when hovered; gray-10 falls below 3:1 on the
    # hovered red/amber tint, so it uses gray-11 (3.7:1 or better on both tints, light and dark).
    chevron = _one(button, tag="LucideChevronDown")
    assert "var(--gray-11)" in _props(chevron)["css"] and "var(--gray-10)" not in _props(chevron)["css"]
    heading = _one(button, tag="RadixThemesText", text=title, size="4", weight="bold")
    assert "var(--gray-12)" in _props(heading)["css"]
    assert '"overflowWrap"] : "anywhere"' in _props(heading)["css"]
    subtitle = _one(button, tag="RadixThemesText", size="2")
    assert "var(--gray-11)" in _props(subtitle)["css"]
    assert '"lineHeight"] : "1.5"' in _props(subtitle)["css"]
    _one(tree, id="card-" + card)
    _one(tree, tag="RadixThemesText", text=empty)


def test_default_dashboard_card_headers_keep_their_existing_typography():
    tree = dashboard.card_head("gauge", "teal", "Chart title", "Chart subtitle").render()
    title = _one(tree, tag="RadixThemesText", text="Chart title", size="3")
    subtitle = _one(tree, tag="RadixThemesText", text="Chart subtitle", size="1")
    assert "overflowWrap" not in _props(title)["css"]
    assert dashboard.MUTED in _props(subtitle)["css"]


def test_navigation_motion_is_scoped_and_respects_reduced_motion():
    from tdi_portal.styles import GLOBAL_CSS

    assert '.portal-nav-menu[data-state="open"]{animation:portal-nav-in ' in GLOBAL_CSS
    assert '.portal-nav-menu[data-state="closed"]{animation:portal-nav-out ' in GLOBAL_CSS
    assert 'pointer-events:none' in GLOBAL_CSS
    assert 'transform-origin:var(--radix-dropdown-menu-content-transform-origin)' in GLOBAL_CSS
    assert '.portal-nav-trigger[data-state="open"] .portal-nav-chevron{transform:rotate(180deg)}' in GLOBAL_CSS
    reduced_motion = GLOBAL_CSS.split('@media(prefers-reduced-motion:reduce)', 1)[1]
    assert '.portal-nav-menu{animation:none!important}' in reduced_motion


def test_performance_hero_grid_and_filters_are_named():
    tree = performance.performance_tab().render()
    grid = _one(performance.hero().render(), tag="RadixThemesGrid")
    assert _props(grid)["columns"] == str(rx.Var.create({"initial": "1", "xs": "2"}))
    for name in ["Project", "Environment", "Date range"]:
        _one(tree, tag="RadixThemesSelect.Trigger", **{"aria-label": name})


def test_performance_filters_and_refresh_precede_the_banner():
    state = performance.PerformanceState
    tree = performance.performance_tab().render()
    nodes = list(_nodes(tree))
    heading = _one(tree, tag="RadixThemesHeading", text="Load tests ")
    # The history toolbar's Refresh; the run card has its own, below the banner.
    refresh = _one(performance.filters().render(), tag="RadixThemesButton", text="Refresh")
    refresh = next(node for node in nodes if node.get("name") == "RadixThemesButton"
                   and _props(node) == _props(refresh))
    for name in ["Project", "Environment", "Date range"]:
        trigger = _one(tree, tag="RadixThemesSelect.Trigger", **{"aria-label": name})
        assert nodes.index(trigger) < nodes.index(heading)
    assert nodes.index(refresh) < nodes.index(heading)

    toolbar = performance.filters().render()
    button = _one(toolbar, tag="RadixThemesButton", text="Refresh", variant="soft")
    assert state.get_full_name() + ".refresh" in _props(button)["onClick"]
    assert _loading(button) == str(state.loading)
    _one(toolbar, tag="RadixThemesSpinner")
    banner = performance.hero().render()
    assert not any(node.get("contents") == '"Refresh"' for node in _nodes(banner))
    assert not any(node.get("name") in {"a", "RadixThemesLink"} for node in _nodes(banner))


def test_performance_banner_has_no_run_controls_and_the_run_card_follows_it():
    state = performance.PerformanceState
    banner = performance.hero().render()
    assert not any(node.get("name") == "RadixThemesButton" for node in _nodes(banner))
    assert not any(node.get("iterable_state") == str(state.runner_projects) for node in _nodes(banner))
    assert not any(state.get_full_name() + ".open_runner" in str(_props(node).get("onClick", ""))
                   for node in _nodes(banner))
    tree = performance.performance_tab().render()
    nodes = list(_nodes(tree))
    heading = _one(tree, tag="RadixThemesHeading", text="Load tests ")
    card = _one(tree, tag="RadixThemesText", text="Run a load test")
    runs = _one(tree, tag="RadixThemesText", text="Load test runs")
    assert nodes.index(heading) < nodes.index(card) < nodes.index(runs)
    assert not any(node.get("name", "").startswith("RadixThemesDialog") for node in nodes)


def test_performance_view_button_spins_for_its_own_row():
    row = rx.Var.create({"run_id": "r1", "started": "", "project_label": "", "env": "", "mode": "", "peak_rps": "",
                         "p95": "", "success": "", "healthy": "yes", "failures": "", "duration": ""}).to(dict)
    view = _one(performance.run_row(row).render(), tag="RadixThemesButton", text="View")
    assert _loading(view) == str(performance.PerformanceState.opening_run == row["run_id"])


def test_performance_shows_a_lock_notice_without_access_and_a_skeleton_while_loading():
    tree = performance.performance_tab().render()
    _one(tree, tag="RadixThemesText", text="No projects to show yet")
    _one(tree, tag="RadixThemesSkeleton")
    _one(tree, tag="RadixThemesText", text="No load test runs in this range yet.")


def test_performance_report_expands_directly_after_its_data_row():
    row = rx.Var.create({"run_id": "r1", "started": "", "project_label": "", "env": "", "mode": "", "peak_rps": "",
                         "p95": "", "success": "", "healthy": "yes", "failures": "", "duration": ""}).to(dict)
    component = performance.run_row(row)
    tree = component.render()
    assert tree["name"] == "Fragment" and str(component.key) == str(row["run_id"])
    data_row, detail = tree["children"]
    assert data_row["name"] == "RadixThemesTable.Row" and len(data_row["children"]) == 11  # incl. Logs
    expanded = (performance.PerformanceState.selected_run == row["run_id"]) & (performance.PerformanceState.selected_url != "")
    assert _props(_one(data_row, tag="RadixThemesButton", text="View"))["aria-expanded"] == str(expanded)
    condition = next(node for node in _nodes(detail) if "cond_state" in node)
    assert condition["cond_state"] == str(expanded)
    detail_row = _one(condition["true_value"], tag="RadixThemesTable.Row")
    cell = _one(detail_row, tag="RadixThemesTable.Cell", colSpan=11)
    _one(cell, tag="iframe")
    _one(cell, tag="RadixThemesButton", text="Close")
    _one(cell, tag="RadixThemesLink", text="Open in new tab")


def test_performance_has_no_report_viewer_outside_the_table():
    tree = performance.performance_tab().render()
    table = _one(tree, tag="RadixThemesTable.Root")
    assert _one(tree, tag="iframe") is _one(table, tag="iframe")


def test_performance_reuses_dashboard_pagination_with_its_own_state():
    state = performance.PerformanceState
    page = rx.Var.create(2)
    button = _one(dashboard.page_button(page, state).render(), tag="RadixThemesButton")
    assert _props(button)["aria-current"] == str(rx.cond(page == state.table_page, "page", "false"))
    assert state.get_full_name() + ".set_page" in _props(button)["onClick"]
    footer = dashboard.table_footer(state).render()
    _one(footer, tag="RadixThemesFlex", wrap="wrap")
    previous = _props(_one(footer, tag="RadixThemesButton", text="Previous"))
    following = _props(_one(footer, tag="RadixThemesButton", text="Next"))
    assert previous["disabled"] == str(state.table_page == 1)
    assert following["disabled"] == str(state.table_page == state.page_count)
    assert state.get_full_name() + ".previous_page" in previous["onClick"]
    assert state.get_full_name() + ".next_page" in following["onClick"]
    tree = performance.performance_tab().render()
    _one(tree, tag="RadixThemesButton", text="Next")
    assert not any(node.get("contents") == '"Show older runs"' for node in _nodes(tree))


def test_performance_run_card_has_project_picker_native_configuration_and_guarded_actions():
    state = performance.PerformanceState
    tree = performance.run_card().render()
    _one(tree, tag="RadixThemesText", text="Run a load test")
    picker = _one(performance.run_project_picker().render(), tag="RadixThemesSelect.Root")
    assert _props(picker)["value"] == str(state.run_project)
    assert state.get_full_name() + ".select_run_project" in _props(picker)["onValueChange"]
    assert _props(picker)["disabled"] == str(state.run_busy)
    # Labelled in the form with Environment and Load mode; header keeps only Refresh.
    _one(tree, tag="RadixThemesSelect.Trigger", id="performance-run-project")
    _one(tree, tag="label", text="Project", htmlFor="performance-run-project")
    form_tree = performance.run_form().render()
    form = list(_nodes(form_tree))
    order = [form.index(_one(form_tree, tag="label", text=text)) for text in ("Project", "Environment", "Load mode")]
    assert order == sorted(order)
    actions = performance.run_card_actions().render()
    assert not any(n.get("name") == "RadixThemesSelect.Root" for n in _nodes(actions))
    start = _one(tree, tag="RadixThemesButton", text="Start test")
    assert "pointer" in str(_props(start).get("css", ""))
    assert any(node.get("iterable_state") == str(state.runner_projects) for node in _nodes(tree))
    _one(tree, tag="RadixThemesText", text="Choose a project to configure and start a test.")
    assert not any(node.get("name", "").startswith("RadixThemesDialog") for node in _nodes(tree))
    for name in ["Run environment", "Load mode", "One-shot mode", "Confirm performance load warning",
                 "Confirm stopping shared performance test"]:
        _one(tree, **{"aria-label": name})
    for label, target in [("Environment", "performance-run-environment"), ("Load mode", "performance-run-mode")]:
        _one(tree, tag="label", text=label, htmlFor=target)
    start = _one(tree, tag="RadixThemesButton", text="Start test")
    assert state.get_full_name() + ".start_run" in _props(start)["onClick"]
    assert _props(start)["disabled"] == str(~state.run_can_start | ((state.run_warning != "") & ~state.run_confirmed))
    stop = _one(tree, tag="RadixThemesButton", text="Stop test")
    assert state.get_full_name() + ".stop_run" in _props(stop)["onClick"]
    assert _props(stop)["disabled"] == str(~state.run_stop_confirmed | state.run_busy | state.run_loading | state.run_stale)
    # One Refresh in the card header replaces "Refresh configuration" and "Refresh status".
    refresh = _one(tree, tag="RadixThemesButton", text="Refresh")
    assert state.get_full_name() + ".refresh_runner" in _props(refresh)["onClick"]
    for old in ("Refresh configuration", "Refresh status"):
        assert not any(node.get("contents") == f'"{old}"' for node in _nodes(tree))
    reset = _one(tree, tag="RadixThemesButton", text="Reset to defaults")
    assert state.get_full_name() + ".reset_run_form" in _props(reset)["onClick"]
    assert not any(node.get("name") in {"a", "iframe", "RadixThemesLink"} for node in _nodes(tree))


@pytest.mark.parametrize("mode,values,labels", [
    ("rps", {"target_rps": "1", "ramp_seconds": "0", "hold_seconds": "10"},
     ["Target RPS", "Ramp (seconds)", "Hold (seconds)"]),
    ("stress", {"users": "1", "duration": "10", "spawn_rate": "1"},
     ["Concurrent users", "Duration (seconds)", "Users spawned / second"]),
])
def test_performance_load_stages_have_labeled_numeric_inputs(mode, values, labels):
    stage = rx.Var.create(values).to(dict[str, str])
    tree = performance.run_stage(stage, rx.Var.create(0), mode).render()
    for field, label in zip(performance.STAGE_FIELDS[mode], labels):
        field_id = f"performance-{mode}-{field}-" + rx.Var.create(0).to(str)
        _one(tree, tag="label", text=label, htmlFor=field_id)
        control = _one(tree, id=field_id, type="number")
        assert "set_run_stage" in _props(control)["onChange"]
    _one(tree, **{"aria-label": "Remove stage " + (rx.Var.create(0) + 1).to(str)})


def test_performance_polling_is_card_mounted_and_visibility_aware():
    tree = performance.run_card().render()
    trigger = _one(tree, tag="button", id="performance-run-poll", type="button", tabIndex=-1, **{"aria-hidden": "true"})
    assert performance.PerformanceState.get_full_name() + ".poll_runner" in _props(trigger)["onClick"]
    javascript = str(performance.RUNNER_POLL_JS)
    assert "document.body.contains(btn)" in javascript and "clearInterval(id)" in javascript
    assert "document.visibilityState === 'visible'" in javascript and "5000" in javascript


def test_performance_status_dashboard_shows_workers_details_live_stats_and_safety():
    state = performance.PerformanceState
    tree = performance.runner_status().render()
    _one(tree, tag="RadixThemesProgress", **{"aria-label": "Workers ready"})
    for text in ["Workers ready", "Live stats", "Safety (set on the runner)"]:
        _one(tree, tag="RadixThemesText", text=text)
    # "Current run" heads both the run-details and the nothing-yet branches.
    assert sum(1 for n in _nodes(tree) if n.get("contents") == '"Current run"') == 2
    assert any(node.get("iterable_state") == str(state.run_metric_tiles) for node in _nodes(tree))
    assert any(node.get("iterable_state") == str(state.run_safety_rows) for node in _nodes(tree))
    stop = _one(tree, tag="RadixThemesButton", text="Stop test")
    assert state.get_full_name() + ".stop_run" in _props(stop)["onClick"]


def test_performance_run_logs_have_level_source_and_search_filters():
    state = performance.PerformanceState
    tree = performance.run_logs().render()
    for name, handler in [("Log level", "set_run_log_level"), ("Log source", "set_run_log_source")]:
        _one(tree, tag="RadixThemesSelect.Trigger", **{"aria-label": name})
        assert any(state.get_full_name() + "." + handler in str(_props(node).get("onValueChange", ""))
                   for node in _nodes(tree))
    search = _one(tree, **{"aria-label": "Search logs"})
    assert state.get_full_name() + ".set_run_log_search" in _props(search)["onChange"]
    _one(tree, role="log", **{"aria-label": "Run logs"})
    assert any(node.get("iterable_state") == str(state.run_visible_logs) for node in _nodes(tree))


def test_performance_run_card_includes_logs_below_form_and_status():
    tree = performance.run_card().render()
    nodes = list(_nodes(tree))
    start = _one(tree, tag="RadixThemesButton", text="Start test")
    progress = _one(tree, tag="RadixThemesProgress", **{"aria-label": "Workers ready"})
    logs = _one(tree, role="log", **{"aria-label": "Run logs"})
    assert nodes.index(start) < nodes.index(progress) < nodes.index(logs)


def test_performance_filters_are_sticky_like_the_dashboard():
    toolbar = performance.filters().render()
    css = str(toolbar.get("props"))
    assert "sticky" in css and "--portal-header-height" in css


def test_performance_shows_dashboard_style_team_scope_note():
    tree = performance.performance_tab().render()
    _one(tree, tag="RadixThemesText", text="Showing your team's projects: ")
    nodes = list(_nodes(tree))
    note = _one(tree, tag="RadixThemesText", text="Showing your team's projects: ")
    heading = _one(tree, tag="RadixThemesHeading", text="Load tests ")
    assert nodes.index(note) < nodes.index(heading)


def test_reset_to_defaults_matches_add_stage_size_and_variant():
    tree = performance.run_form().render()
    add = _props(_one(tree, tag="RadixThemesButton", text="Add stage"))
    reset = _props(_one(tree, tag="RadixThemesButton", text="Reset to defaults"))
    assert add["size"] == reset["size"] and add["variant"] == reset["variant"]


def test_performance_history_has_a_logs_column_after_report():
    table = performance.runs_table().render()
    headers = [n for n in _nodes(table) if n.get("name") == "RadixThemesTable.ColumnHeaderCell"]
    texts = [str(next((c.get("contents") for c in _nodes(h) if "contents" in c), "")) for h in headers]
    assert texts[-2:] == ['"Report"', '"Logs"']
    row = rx.Var.create({"run_id": "r1", "started": "", "project_label": "", "env": "", "mode": "", "peak_rps": "",
                         "p95": "", "success": "", "healthy": "yes", "failures": "", "duration": "",
                         "logs_link": "/reports/performance/okta_one/r1/logs"}).to(dict)
    data_row = performance.run_row(row).render()["children"][0]
    assert len(data_row["children"]) == 11
    link = _one(data_row, text="View Logs ↗", title="Open the logs for " + row["run_id"].to(str))
    assert str(row["logs_link"]) in str(link)


# ---- Loading states ----

def _branches(tree, var):
    """The (true, false) branches of the one rx.cond in tree that tests var."""
    conds = [node for node in _nodes(tree) if str(var) in node.get("cond_state", "")]
    assert len(conds) == 1, (str(var), len(conds))
    return conds[0]["true_value"], conds[0]["false_value"]


def _has_text(tree, text):
    return str(rx.Var.create(text)) in [node.get("contents") for node in _nodes(tree)]


def test_header_shows_a_placeholder_not_log_in_until_the_user_is_known():
    from tdi_portal.auth import UserState
    known, unknown = _branches(shell.user_badge().render(), UserState.user_checked)
    assert _has_text(known, "Log in") and not _has_text(unknown, "Log in")
    _one(unknown, tag="RadixThemesSkeleton")


@pytest.mark.parametrize("tab,refusal", [
    (lambda: access.access_tab(), "Admins only."),
    (lambda: accessibility.accessibility_tab(), "Sign in to the portal to run accessibility scans."),
])
def test_signed_in_only_tabs_wait_for_the_identity_before_refusing(tab, refusal):
    from tdi_portal.auth import UserState
    known, unknown = _branches(tab().render(), UserState.user_checked)
    assert _has_text(known, refusal) and not _has_text(unknown, refusal)
    _one(unknown, role="status")


def test_the_landing_page_says_it_is_signing_you_in():
    tree = shell.index().render()
    assert _has_text(tree, "Signing you in…")
    assert any(_props(node).get("role") == str(rx.Var.create("status")) for node in _nodes(tree))


def test_a_progress_bar_shows_while_a_page_opens():
    opening, _ = _branches(shell.topbar("overview").render(), ~rx.State.is_hydrated)
    _one(opening, tag="div", className="portal-page-progress")
    main = _one(shell.index().render(), tag="main", id="main-content")
    assert str(rx.State.is_hydrated) in _props(main)["aria-busy"]


@pytest.mark.parametrize("viewer,state", [
    (lambda: dashboard.report_viewer(), dashboard.ReportsState),
    (lambda: performance.report_viewer(), performance.PerformanceState),
], ids=["reports", "performance"])
def test_report_viewers_show_a_loader_until_the_frame_has_loaded(viewer, state):
    tree = viewer().render()
    frame = _one(tree, tag="iframe")
    assert "viewer_loaded" in _props(frame)["onLoad"]
    loading, _ = _branches(tree, state.viewer_loading)
    assert _has_text(loading, "Loading report from S3…")
