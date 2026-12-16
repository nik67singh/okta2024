"""Focused rendering contracts for accessible controls and the portal shell."""

from types import SimpleNamespace

import pytest
import reflex as rx

from tdi_portal import tdi_portal as shell
from tdi_portal.nav import TABS, NavState
from tdi_portal.pages import access, accessibility, dashboard, github_actions, onboarding, overview, workflows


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
    [(workflows._input_field, workflows.RunInput, "wf"),
     (github_actions.run_field, github_actions.RunInput, "ga")],
    ids=["workflows", "github-actions"],
)
@pytest.mark.parametrize(
    "kind,tag",
    [("string", "DebounceInput"), ("choice", "RadixThemesSelect.Trigger"), ("boolean", "RadixThemesSwitch")],
)
@pytest.mark.parametrize("description", ["Choose an environment", ""], ids=["description", "no-description"])
def test_run_input_visible_labels_and_descriptions(factory, input_model, prefix, kind, tag, description):
    tree = factory(input_model(name="environment", type=kind, description=description,
                               options=["dev", "uat"], value="dev")).render()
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


def test_workflow_dialog_fixed_field_labels_and_descriptions():
    tree = workflows._run_dialog().render()
    for field, text in [("repository", "Repository"), ("workflow", "Workflow"), ("environment", "Environment")]:
        label_id = f"wf-run-{field}-label"
        _one(tree, id=label_id, text=text)
        control = _one(tree, tag="RadixThemesSelect.Trigger", id=f"wf-run-{field}")
        assert _props(control)["aria-labelledby"] == str(rx.Var.create(label_id))

    _one(tree, tag="label", text="Branch or tag", htmlFor="wf-run-ref")
    _one(tree, tag="DebounceInput", id="wf-run-ref")
    repository = _one(tree, tag="RadixThemesSelect.Trigger", id="wf-run-repository")
    assert _props(repository)["aria-describedby"] == str(rx.cond(
        workflows.WorkflowsState.run_hint != "", "wf-run-repository-description", ""
    ))
    _one(tree, id="wf-run-repository-description")
    environment = _one(tree, tag="RadixThemesSelect.Trigger", id="wf-run-environment")
    assert _props(environment)["aria-describedby"] == '"wf-run-environment-description"'
    _one(tree, id="wf-run-environment-description")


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


@pytest.mark.parametrize(
    "factory",
    [lambda: github_actions.segmented(github_actions.TRIGGER_FILTERS, github_actions.ActionsState.trigger,
                                      github_actions.ActionsState.set_trigger),
     github_actions.activity_card],
    ids=["trigger-filter", "activity-scope"],
)
def test_actions_segmented_control_root_has_responsive_class(factory):
    _one(factory().render(), tag="RadixThemesSegmentedControl.Root", className="ga-responsive-segments")


def test_access_email_has_persistent_name_without_new_browser_validation():
    tree = access.access_tab().render()
    email = _one(tree, tag="DebounceInput", **{"aria-label": "Add user by Okta email"})
    assert "type" not in _props(email)
    assert "required" not in _props(email)


@pytest.mark.parametrize(
    "factory,names",
    [(dashboard.filters, ["Project", "Environment", "Test type", "Date range"]),
     (workflows.workflows_tab, ["Repository filter", "Workflow filter", "Status filter"])],
    ids=["dashboard", "workflows"],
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
def test_navigation_button_announces_current_page(tab):
    tree = shell.nav_button(tab.title(), tab).render()
    button = _one(tree, tag="button", text=tab.title(), type="button")
    assert _props(button)["aria-current"] == str(rx.cond(NavState.active_tab == tab, "page", "false"))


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
def test_navigation_accepts_valid_tabs_and_defers_actions_loading(tab):
    state = NavState(_reflex_internal_init=True)
    result = NavState.event_handlers["set_active_tab"].fn(state, tab)
    assert state.active_tab == tab
    if tab == "actions":
        assert result is github_actions.ActionsState.event_handlers["load_if_needed"]
    elif tab == "accessibility":
        assert result is accessibility.AxeState.event_handlers["load_if_needed"]
    else:
        assert result is None


@pytest.mark.parametrize("tab", ["", "unknown", "Dashboard", "../actions"])
def test_navigation_ignores_invalid_tabs(tab):
    state = NavState(_reflex_internal_init=True)
    state.active_tab = "dashboard"
    assert NavState.event_handlers["set_active_tab"].fn(state, tab) is None
    assert state.active_tab == "dashboard"


@pytest.mark.parametrize("tab", ["dashboard", "actions", "", "unknown", "overview"])
def test_shared_link_only_schedules_a_valid_different_tab(tab):
    state = SimpleNamespace(active_tab="overview", router=SimpleNamespace(page=SimpleNamespace(params={"tab": tab})))
    result = NavState.event_handlers["open_from_link"].fn(state)
    assert state.active_tab == "overview"
    if tab in TABS and tab != "overview":
        assert result.handler is NavState.event_handlers["set_active_tab"]
        assert [(str(name), str(value)) for name, value in result.args] == [("tab", str(rx.Var.create(tab)))]
    else:
        assert result is None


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


def test_workflow_select_is_disabled_while_listing():
    tree = workflows._run_dialog().render()
    trigger = _one(tree, tag="RadixThemesSelect.Trigger", id="wf-run-workflow")
    assert _props(trigger)["placeholder"] == str(rx.cond(workflows.WorkflowsState.run_workflows_loading,
                                                            "Loading workflows…", "Select a workflow"))
    roots = [n for n in _nodes(tree) if n.get("name", "").strip('"') == "RadixThemesSelect.Root"
             and _props(n).get("disabled") == str(workflows.WorkflowsState.run_workflows_loading)]
    assert len(roots) == 1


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

@pytest.mark.parametrize("factory", [workflows.hero, access.hero], ids=["workflows", "access"])
def test_new_heroes_use_the_shared_banner_and_stat_grid(factory):
    tree = factory().render()
    grid = _one(tree, tag="RadixThemesGrid")
    assert _props(grid)["columns"] == str(rx.Var.create({"initial": "1", "xs": "2"}))


def test_workflows_hero_holds_the_run_and_refresh_actions():
    # The hero's button opens the dialog (the dialog has its own "Run workflow" submit).
    tree = workflows.workflows_tab().render()
    run = _one(workflows.hero().render(), tag="RadixThemesButton", text="Run workflow")
    assert "can_trigger" in _props(run)["disabled"]
    refresh = _one(tree, tag="RadixThemesButton", text="Refresh")
    assert _props(refresh)["loading"] == str(workflows.WorkflowsState.loading)


def test_workflows_stats_carry_hero_icon_and_colour():
    state = workflows.WorkflowsState(_reflex_internal_init=True)
    tiles = workflows.WorkflowsState.computed_vars["stats"].fget(state)
    assert [t["label"] for t in tiles] == ["Success rate", "Runs", "Failed", "Avg duration"]
    assert all({"value", "note", "icon", "color"} <= t.keys() for t in tiles)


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
    for page in [overview, onboarding, dashboard, github_actions, workflows, access]:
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
