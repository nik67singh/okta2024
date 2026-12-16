"""TDI Test Automation Portal — spike build (DPE-688).

Shared page shell, URL routing and authenticated HTML report endpoints.
Each page's UI and state lives in its own module under pages/.
"""

import asyncio
import html as html_module
import json
import os
from pathlib import Path

import reflex as rx
from botocore.exceptions import BotoCoreError, ClientError
from reflex_base.constants.compiler import MemoizationMode
from reflex_base.utils.imports import ImportVar
from reflex_base.vars import VarData
from reflex_base.vars.function import FunctionVar
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from tdi_portal import axe_scan, axe_store, db, locust_reports, s3_reports, test_runs
from tdi_portal.auth import LOCAL_LOGIN, UserState, can_see_project, request_claims
from tdi_portal.roles import Role, in_team, role_from_groups
from tdi_portal.pages.access import AccessState, access_tab
from tdi_portal.pages.accessibility import AxeState, accessibility_tab, may_open_scan, parse_scan_id, report_meta
from tdi_portal.nav import MOVED, ROUTES, NavState
from tdi_portal.pages.dashboard import DEFAULT_DAYS, ReportsState, _since, dashboard_tab, reports_tab
from tdi_portal.pages.github_actions import ActionsState, github_actions_tab
from tdi_portal.pages.metrics import MetricsState, metrics_tab
from tdi_portal.pages.onboarding import OnboardingState, TroubleshootState, onboarding_tab
from tdi_portal.pages.overview import overview_tab
from tdi_portal.pages.performance import PerformanceState, performance_tab
from tdi_portal.pages.run_tests import RunTestsState, run_tests_tab
from tdi_portal.styles import GLOBAL_CSS
from tdi_portal.ui import COMPACT, PHONE, focus_ring, page_loader


# Layout copied from the TestForge UI mockup's .topbar / .nav CSS. Colours use
# Radix theme tokens (same as the table and dropdowns) so the header follows
# the page's light/dark mode instead of staying light.
SURFACE_2 = "var(--gray-4)"
TEXT_PRIMARY = "var(--gray-12)"
TEXT_SECONDARY = "var(--gray-11)"


def _nav_style(active: bool) -> dict:
    return {
        "display": "inline-flex",
        "align_items": "center",
        "box_sizing": "border-box",
        "flex": "none",
        "white_space": "nowrap",
        "min_height": "36px",
        "font_size": "13px",
        "padding": "6px 11px",
        "border": "0",
        "border_radius": "6px",
        "cursor": "pointer",
        "background": SURFACE_2 if active else "none",
        "color": TEXT_PRIMARY if active else TEXT_SECONDARY,
        "font_weight": "600" if active else "400",
        "_hover": {"background": SURFACE_2, "color": TEXT_PRIMARY},
        **focus_ring(),
    }


def nav_link(label: str, tab: str, active_tab: str) -> rx.Component:
    active = active_tab == tab
    return rx.link(
        label,
        href=ROUTES[tab],
        underline="none",
        aria_current="page" if active else "false",
        style=_nav_style(active),
    )


_NAV_ITEMS = {
    "dashboard": ("chart-no-axes-combined", "Trends and test results"),
    "reports": ("file-text", "Browse test run reports"),
    "metrics": ("activity", "Traffic, CPU and scaling per service"),
    "run-tests": ("play", "Run, debug and fix tests"),
    "accessibility": ("search", "Accessibility scans"),
    "performance": ("gauge", "Load-test results"),
}


def _nav_interaction() -> tuple[rx.Var, rx.Var]:
    """One local open group and a cancellable hover timer per mounted navbar."""
    opened = rx._x.client_state(default="", global_ref=False)
    name = "portalNav_" + str(opened.value)
    # Raw React callbacks preserve pointerType/relatedTarget, unlike the generic
    # Reflex mouse event spec. Refs distinguish keyboard ownership from Radix's
    # mouse-move item focus; focus-inside alone cannot make that distinction.
    hook = """
const __NAV__Ref = useRef({active: "", owner: "", timer: null,
    trigger: null, skipReturn: new Set()});
useEffect(() => () => clearTimeout(__NAV__Ref.current.timer), []);
const __NAV__ = {
    cancel() {
        clearTimeout(__NAV__Ref.current.timer);
        __NAV__Ref.current.timer = null;
    },
    within(node, group) {
        const part = node?.closest?.("[data-portal-nav-owner]");
        return part?.dataset.portalNavOwner === "__NAV__" &&
            part.dataset.portalNavGroup === group;
    },
    close(group, skipReturn = false) {
        const state = __NAV__Ref.current;
        if (state.active !== group) return;
        this.cancel();
        if (skipReturn) state.skipReturn.add(group);
        state.active = "";
        __SET__("");
    },
    change(open, group) {
        const state = __NAV__Ref.current;
        if (!open) { this.close(group); return; }
        this.cancel();
        if (state.active && state.active !== group) state.skipReturn.add(state.active);
        state.skipReturn.delete(group);
        state.active = group;
        state.owner ||= "pointer";
        __SET__(group);
        // Reopening from the keyboard while the panel is still fading out reuses it
        // (Presence), so Radix's mount autofocus doesn't run. Enter the menu ourselves.
        if (state.owner === "keyboard") requestAnimationFrame(() => this.enterMenu(group));
    },
    enterMenu(group) {
        const state = __NAV__Ref.current;
        const trigger = state.trigger;
        if (state.active !== group || state.owner !== "keyboard" || !trigger?.isConnected) return;
        // Only while focus is still on the trigger: a fresh mount has already moved it.
        if (trigger.ownerDocument.activeElement !== trigger) return;
        const content = trigger.ownerDocument.getElementById(trigger.getAttribute("aria-controls"));
        content?.querySelector('[role="menuitem"]:not([data-disabled])')?.focus({preventScroll: true});
    },
    enter(event, group) {
        const state = __NAV__Ref.current;
        if (event.pointerType !== "mouse") return;
        if (event.currentTarget.dataset.portalNavPart === "content") {
            if (state.active === group) this.cancel();
            return;
        }
        if (state.active !== group && state.owner === "keyboard" &&
            this.within(event.currentTarget.ownerDocument.activeElement, state.active)) return;
        this.cancel();
        state.trigger = event.currentTarget;
        if (state.active !== group) {
            state.owner = "hover";
            this.change(true, group);
        }
    },
    leave(event, group) {
        const state = __NAV__Ref.current;
        if (event.pointerType !== "mouse" || state.active !== group || state.owner === "keyboard") return;
        this.cancel();
        if (this.within(event.relatedTarget, group)) return;
        state.timer = setTimeout(() => {
            state.timer = null;
            if (state.active === group && state.owner !== "keyboard") this.close(group, true);
        }, 150);
    },
    pointer(event, group) {
        if (event.button !== 0 || event.ctrlKey) return;
        const state = __NAV__Ref.current;
        this.cancel();
        if (state.active && state.active !== group) state.skipReturn.add(state.active);
        state.owner = "pointer";
        if (event.currentTarget.dataset.portalNavPart === "trigger") state.trigger = event.currentTarget;
        // Do not toggle here: Radix owns the trigger's pointerdown, including touch.
    },
    key(event, group) {
        if (event.altKey || event.ctrlKey || event.metaKey) return;
        const state = __NAV__Ref.current;
        this.cancel();
        state.owner = "keyboard";
        if (event.currentTarget.dataset.portalNavPart === "trigger") {
            state.trigger = event.currentTarget;
            // Hover opening suppressed mount autofocus; ArrowDown now enters
            // the first item, after which Radix handles normal arrow navigation.
            if (event.key === "ArrowDown" && state.active === group) {
                const content = event.currentTarget.ownerDocument.getElementById(event.currentTarget.getAttribute("aria-controls"));
                content?.querySelector('[role="menuitem"]:not([data-disabled])')?.focus({preventScroll: true});
            }
        } else if (event.key === "Tab") {
            this.close(group, true);
            state.trigger?.focus({preventScroll: true});
            // Radix otherwise prevents Tab. Keep the browser default, using the
            // trigger as its origin rather than the end-of-document portal.
            event.stopPropagation();
        }
    },
    escape(event, group) {
        const state = __NAV__Ref.current;
        this.cancel();
        // A menu that only opened on hover never took focus. Leave focus where it is
        // (say, in a form field) instead of sending it to the trigger on close.
        const doc = event.target?.ownerDocument ?? document;
        if (state.owner === "hover" && !this.within(doc.activeElement, group)) return;
        state.owner = "keyboard";
    },
    outside(event, group) {
        // The trigger owns its toggle, even while Presence retains a closing
        // panel. Its old outside handler must not dismiss a rapid reopen.
        if (this.within(event.target, group)) event.preventDefault();
    },
    openFocus(event, group) {
        const state = __NAV__Ref.current;
        if (state.active !== group || state.owner === "hover") event.preventDefault();
    },
    closeFocus(event, group) {
        const state = __NAV__Ref.current;
        const skipReturn = state.skipReturn.delete(group);
        if (skipReturn || state.active || state.owner === "hover") event.preventDefault();
    },
};
""".replace("__NAV__", name).replace("__SET__", str(opened.set))
    interaction = rx.Var(
        _js_expr=name,
        _var_data=VarData.merge(
            opened._get_all_var_data(),
            VarData(
                imports={"react": [ImportVar(tag="useRef"), ImportVar(tag="useEffect")]},
                hooks={hook: None},
            ),
        ),
    )
    return opened, interaction


def _nav_callback(interaction: rx.Var, method: str, label: str) -> FunctionVar:
    return rx.Var(
        _js_expr=f"(event) => {interaction}.{method}(event, {rx.Var.create(label)})",
        _var_data=interaction._get_all_var_data(),
    ).to(FunctionVar)


def _nav_item(label: str, tab: str, active_tab: str) -> rx.Component:
    icon, description = _NAV_ITEMS[tab]
    return rx.dropdown_menu.item(
        rx.link(
            rx.box(rx.icon(icon, size=16, aria_hidden=True), class_name="portal-nav-icon", aria_hidden=True),
            rx.vstack(
                rx.text(label, class_name="portal-nav-label"),
                rx.text(description, class_name="portal-nav-description"),
                spacing="0",
                align="start",
                style={"min_width": "0", "flex": "1"},
            ),
            *([rx.icon("check", size=14, class_name="portal-nav-current", aria_hidden=True)] if active_tab == tab else []),
            href=ROUTES[tab],
            # Item's slot supplies an array; avoid a nested link slot.
            as_child=False,
            underline="none",
            aria_label=label,
            aria_current="page" if active_tab == tab else "false",
            class_name="portal-nav-item",
            style={"display": "flex", "width": "100%", "box_sizing": "border-box", **focus_ring()},
        ),
        as_child=True,
        text_value=label,
    )


def nav_group(
    label: str,
    links: tuple[tuple[str, str], ...],
    active_tab: str,
    interaction: tuple[rx.Var, rx.Var] | None = None,
) -> rx.Component:
    opened, controller = interaction if interaction is not None else _nav_interaction()
    active = any(active_tab == tab for _, tab in links)
    is_open = opened.value == label
    pointer_attrs = {
        "data-portal-nav-owner": str(controller),
        "data-portal-nav-group": label,
        "onPointerEnter": _nav_callback(controller, "enter", label),
        "onPointerLeave": _nav_callback(controller, "leave", label),
        "onPointerDownCapture": _nav_callback(controller, "pointer", label),
        "onKeyDownCapture": _nav_callback(controller, "key", label),
    }
    return rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(
            rx.el.button(
                label,
                rx.icon("chevron-down", size=14, class_name="portal-nav-chevron", aria_hidden=True),
                type="button",
                class_name="portal-nav-trigger",
                custom_attrs={**pointer_attrs, "data-portal-nav-part": "trigger"},
                style={**_nav_style(active), "gap": "4px", "font_family": "inherit"},
            ),
            as_child=True,
        ),
        rx.dropdown_menu.content(
            *[_nav_item(child_label, tab, active_tab) for child_label, tab in links],
            side="bottom",
            align="start",
            side_offset=4,
            class_name="portal-nav-menu",
            custom_attrs={
                **pointer_attrs,
                "data-portal-nav-part": "content",
                "onOpenAutoFocus": _nav_callback(controller, "openFocus", label),
                "onCloseAutoFocus": _nav_callback(controller, "closeFocus", label),
                "onEscapeKeyDown": _nav_callback(controller, "escape", label),
                "onInteractOutside": _nav_callback(controller, "outside", label),
                # Presence keeps closing content mounted for its CSS animation.
                "inert": ~is_open,
                "aria-hidden": rx.cond(is_open, "false", "true"),
            },
            # Content is portaled, clear of the scrolling nav and sticky filters.
            style={"z_index": "50"},
        ),
        open=is_open,
        modal=False,
        custom_attrs={"onOpenChange": _nav_callback(controller, "change", label)},
        _memoization_mode=MemoizationMode(recursive=False),
    )


def user_badge() -> rx.Component:
    """Avatar + email + role; click for the full team list and Log out."""
    trigger = rx.el.button(
        rx.icon("circle-user-round", size=26, color=TEXT_SECONDARY),
        rx.el.div(
            rx.el.div(
                UserState.email,
                style={"font_size": "12px", "color": TEXT_PRIMARY, "line_height": "1.2", "white_space": "nowrap",
                       "overflow": "hidden", "text_overflow": "ellipsis"},
            ),
            rx.el.div(
                UserState.role,
                style={"font_size": "11px", "color": TEXT_SECONDARY, "line_height": "1.2"},
            ),
            # On a phone only the avatar shows; the email stays in the label and the popover.
            style={"text_align": "left", "min_width": "0", PHONE: {"display": "none"}},
        ),
        rx.icon("chevron-down", size=14, color=TEXT_SECONDARY),
        type="button",
        aria_label="Account: " + UserState.email,
        style={
            "max_width": "100%",
            "& svg": {"flex": "none"},
            **focus_ring(),
            "display": "flex",
            "align_items": "center",
            "gap": "8px",
            "background": "none",
            "border": "0",
            "cursor": "pointer",
            "padding": "4px 6px",
            "border_radius": "6px",
            "_hover": {"background": SURFACE_2},
        },
    )
    menu = rx.popover.root(
        rx.popover.trigger(trigger),
        rx.popover.content(
            rx.vstack(
                rx.text(UserState.email, size="2", weight="bold"),
                rx.text("Signed in via Okta", size="1", color_scheme="gray"),
                rx.separator(),
                rx.text("Okta groups", size="1", color_scheme="gray"),
                rx.cond(
                    UserState.groups.length() > 0,
                    rx.hstack(
                        rx.foreach(
                            UserState.groups,
                            lambda g: rx.badge(g, variant="soft"),
                        ),
                        wrap="wrap",
                        spacing="1",
                    ),
                    rx.badge("No portal groups", variant="soft", color_scheme="gray"),
                ),
                rx.separator(),
                rx.text("Teams", size="1", color_scheme="gray"),
                rx.cond(
                    UserState.teams.length() > 0,
                    rx.hstack(
                        rx.foreach(
                            UserState.teams,
                            lambda t: rx.badge(t, variant="soft"),
                        ),
                        wrap="wrap",
                        spacing="1",
                    ),
                    rx.badge("No teams assigned", variant="soft", color_scheme="gray"),
                ),
                rx.cond(
                    UserState.logout_enabled,
                    rx.fragment(
                        rx.separator(),
                        rx.link(
                            rx.hstack(rx.icon("log-out", size=14), rx.text("Log out", size="2"), spacing="2"),
                            href="/api/logout",
                            reload_document=True,
                            underline="none",
                        ),
                    ),
                ),
                spacing="2",
                align="start",
            ),
            side="bottom",
            align="end",
            style={"min_width": "220px", "max_width": "min(360px, calc(100vw - 24px))", "overflow_wrap": "anywhere"},
        ),
    )
    return rx.el.div(
        rx.cond(
            UserState.user_checked,
            rx.cond(
                UserState.signed_in,
                menu,
                # Locally (scripts/local_login_proxy.py) Log in goes to its sign-in page;
                # behind the ALB any page load signs in, so "/" is enough.
                rx.link("Log in", href="/_login" if LOCAL_LOGIN else "/", size="2", reload_document=True),
            ),
            # Until load_user has run, the page doesn't know who this is yet: a
            # placeholder the badge's size, not a "Log in" that turns into it.
            rx.skeleton(rx.box(style={"width": "170px", "height": "34px", PHONE: {"width": "34px"}}), loading=True),
        ),
        style={"min_width": "0", "max_width": "260px", "justify_self": "end",
               COMPACT: {"grid_column": "2", "grid_row": "1", "max_width": "240px"}},
    )


def topbar(active_tab: str) -> rx.Component:
    interaction = _nav_interaction()
    return rx.el.header(
        rx.el.div(
            "TDI Devprod Portal",
            style={
                "min_width": "0",
                "white_space": "nowrap",
                "overflow": "hidden",
                COMPACT: {"grid_column": "1", "grid_row": "1"},
                "color": TEXT_PRIMARY,
                "display": "flex",
                "align_items": "center",
                "gap": "8px",
                "font_weight": "650",
                "letter_spacing": "-0.01em",
            },
        ),
        rx.el.nav(
            nav_link("Overview", "overview", active_tab),
            nav_link("Onboarding", "onboarding", active_tab),
            nav_group("Insights", (("Dashboard", "dashboard"), ("Reports", "reports"), ("Metrics", "metrics")), active_tab, interaction),
            nav_group("Testing Tools", (("Run tests", "run-tests"), ("Accessibility", "accessibility"), ("Performance", "performance")), active_tab, interaction),
            nav_link("GitOps", "gitops", active_tab),
            rx.cond(UserState.is_admin, nav_link("Admin", "access", active_tab)),
            aria_label="Primary navigation",
            # Keep both menus in one hook scope; independent memoized children
            # would each get their own copy of the local state and hover timer.
            _memoization_mode=MemoizationMode(recursive=False),
            # Scrolls sideways on its own row when the tabs don't fit.
            style={"display": "flex", "align_items": "center", "gap": "2px", "margin_left": "8px", "min_width": "0",
                   "height": "100%", "padding": "4px 2px", "overflow_x": "auto", "scrollbar_width": "thin",
                   "box_sizing": "border-box", COMPACT: {"grid_column": "1 / -1", "grid_row": "2", "margin_left": "0"}},
        ),
        user_badge(),
        # Along the header's bottom edge while a page is opening: from the click
        # on a tab until its on_load handlers have run (Reflex's is_hydrated).
        # Out of the grid (absolute); the animation is in styles.GLOBAL_CSS.
        rx.cond(~rx.State.is_hydrated, rx.el.div(class_name="portal-page-progress", aria_hidden="true")),
        # Desktop: one row, brand | tabs | account. At 1100px and below: brand and
        # account above, the tabs on a row of their own (--portal-header-height).
        style={"box_sizing": "border-box", "display": "grid", "grid_template_columns": "auto minmax(0,1fr) auto",
               "align_items": "center", "column_gap": "24px", "padding": "0 20px", "height": "var(--portal-header-height)",
               "background": "var(--gray-2)", "border_bottom": "1px solid var(--gray-a5)", "position": "sticky",
               "top": "0", "z_index": "40",
               COMPACT: {"grid_template_columns": "minmax(0,1fr) auto", "grid_template_rows": "51px 44px",
                         "column_gap": "12px", "padding": "0 12px"}},
    )


def page_shell(content: rx.Component, active_tab: str) -> rx.Component:
    return rx.box(
        rx.el.style(GLOBAL_CSS),
        # Native fragment navigation preserves deep-link query parameters.
        rx.el.elements.a(
            "Skip to main content",
            href="#main-content",
            # Off-screen until it has keyboard focus.
            style={"position": "fixed", "top": "8px", "left": "20px", "z_index": "100", "padding": "8px 12px",
                   "border_radius": "6px", "background": "var(--color-panel-solid)", "color": "var(--gray-12)",
                   "transform": "translateY(-160%)", "&:focus": {"transform": "none"}, **focus_ring()},
        ),
        topbar(active_tab),
        rx.el.main(
            rx.container(content, size="4"),
            id="main-content",
            tab_index=-1,
            # The progress bar is decoration; this tells screen readers instead.
            aria_busy=rx.cond(rx.State.is_hydrated, "false", "true"),
            style={"min_width": "0", "scroll_margin_top": "calc(var(--portal-header-height) + 16px)"},
        ),
        # Read by the sticky bars and scroll offsets on every tab.
        style={"--portal-header-height": "52px", COMPACT: {"--portal-header-height": "96px"}},
    )


def index() -> rx.Component:
    # Where the ALB lands people after the Okta sign-in, until it redirects to a tab.
    return page_shell(page_loader("Signing you in…"), "overview")


def overview_page() -> rx.Component:
    return page_shell(overview_tab(), "overview")


def onboarding_page() -> rx.Component:
    return page_shell(onboarding_tab(), "onboarding")


def dashboard_page() -> rx.Component:
    return page_shell(dashboard_tab(), "dashboard")


def reports_page() -> rx.Component:
    return page_shell(reports_tab(), "reports")


def metrics_page() -> rx.Component:
    return page_shell(metrics_tab(), "metrics")


def performance_page() -> rx.Component:
    return page_shell(performance_tab(), "performance")


def gitops_page() -> rx.Component:
    return page_shell(github_actions_tab(), "gitops")


def moved_page() -> rx.Component:
    """/actions and /workflows: renamed to /gitops; redirects there with the query."""
    return page_shell(page_loader("Opening GitOps…"), "gitops")


def run_tests_page() -> rx.Component:
    return page_shell(run_tests_tab(), "run-tests")


def accessibility_page() -> rx.Component:
    return page_shell(accessibility_tab(), "accessibility")


def access_page() -> rx.Component:
    return page_shell(access_tab(), "access")


async def open_report_link(request: Request) -> Response:
    # Signs on click, so a link in a long-open tab never hits an expired URL.
    # Only for someone who may see the report's project (auth.can_see_project:
    # Admins, the project's team), the same rule the Dashboard filters by; a
    # report you can't see is a 404, so its existence isn't confirmed either.
    key = request.path_params.get("key", request.query_params.get("key", ""))
    if not s3_reports.is_report_key(key):
        return PlainTextResponse("Not a report", status_code=404)
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    if not claims.get("email"):
        return PlainTextResponse("Sign in to open reports", status_code=401)
    if not can_see_project(claims, key.split("/", 1)[0]):
        return PlainTextResponse("Not a report", status_code=404)
    try:
        url = await asyncio.to_thread(s3_reports.report_url, key)
        return RedirectResponse(url, status_code=302, headers={"Cache-Control": "private, no-store"})
    except (BotoCoreError, ClientError) as e:
        return PlainTextResponse(f"Could not open report: {e}", status_code=502)


async def open_axe_report(request: Request) -> Response:
    """A saved accessibility scan's HTML report on its own page, so a team can
    share one link (Slack, Jira) instead of passing a downloaded file around.
    Same rule as opening it in the tab (may_open_scan): the person who ran it,
    Admins, the project's team. Anything else is a 404, so a scan's existence
    isn't confirmed to someone who can't see it."""
    raw = request.path_params.get("scan_id", "")
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    email = claims.get("email", "").lower()
    if not email:
        return PlainTextResponse("Sign in to open reports", status_code=401)
    scan_id = parse_scan_id(raw)
    if scan_id is None:
        return PlainTextResponse("No such report", status_code=404)
    scan = await asyncio.to_thread(axe_store.get_scan, scan_id)
    is_admin = role_from_groups(claims.get("groups")) is Role.ADMIN
    teams = (await asyncio.to_thread(db.get_grants, email))[0] if scan and not is_admin else []
    if scan is None or not may_open_scan(email, is_admin, lambda team: in_team(teams, team.key), scan):
        return PlainTextResponse("No such report", status_code=404)
    html = axe_scan.report_html(scan["result"], report_meta(scan))
    # The report is self-contained (inline styles, data: screenshots); nothing
    # in it needs to run or load from elsewhere.
    return Response(html, media_type="text/html", headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })


# The Locust report is static: inline styles, data: chart images, no scripts.
# Links may leave (Grafana, Splunk, the portal), but nothing loads from elsewhere.
LOCUST_REPORT_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
                               "base-uri 'none'; form-action 'none'",
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def _performance_target(request: Request) -> tuple[str, str, Response | None]:
    """The run a /reports/performance/... URL names, or the response refusing it.
    Signed out: 401. Unknown, malformed or not this user's team: 404, so a run's
    existence isn't confirmed to someone who can't see it."""
    project = request.path_params.get("project", "")
    run_id = request.path_params.get("run_id", "")
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    if not claims.get("email"):
        return project, run_id, PlainTextResponse("Sign in to open reports", status_code=401)
    if (project not in locust_reports.buckets() or not locust_reports.is_run_id(run_id)
            or not can_see_project(claims, project)):
        return project, run_id, PlainTextResponse("Not a report", status_code=404)
    return project, run_id, None


async def open_performance_report(request: Request) -> Response:
    """The run's report from the portal itself, so its History and Logs links
    stay on the portal (Locust points them at its own console)."""
    project, run_id, refusal = _performance_target(request)
    if refusal:
        return refusal
    try:
        html = await asyncio.to_thread(locust_reports.report_html, project, run_id)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return PlainTextResponse("Not a report", status_code=404)
        return PlainTextResponse(f"Could not open report: {type(e).__name__}", status_code=502)
    except (BotoCoreError, ValueError) as e:
        return PlainTextResponse(f"Could not open report: {type(e).__name__}", status_code=502)
    return Response(html, media_type="text/html", headers=LOCUST_REPORT_HEADERS)


LOGS_PAGE = """<!doctype html><html lang=en><meta charset=utf-8><title>Logs · {run}</title>
<style>body{{font:14px system-ui;margin:0;background:#111113;color:#eee}}header{{position:sticky;top:0;
background:#18191b;border-bottom:1px solid #333;padding:14px 20px}}h1{{font-size:18px;margin:0 0 4px}}
p{{margin:0;color:#aaa;font-size:12px}}a{{color:#9eb1ff}}main{{padding:12px 20px;font:12px/1.5 ui-monospace,Menlo,monospace}}
div.l{{padding:3px 0;border-bottom:1px solid #222;white-space:pre-wrap;overflow-wrap:anywhere}}
.s{{color:#3dd68c;font-weight:600}}.WARNING{{color:#ffca16}}.ERROR,.CRITICAL{{color:#ff977d}}</style>
<header><h1>Run logs · {run}</h1><p>{count} lines, oldest first. Contains test queries and agent responses.
<a href="{history}">View in History</a> · <a href="{report}">View report</a></p></header>
<main>{lines}</main></html>"""


RUN_PAGE = """<!doctype html><html lang=en><head><meta charset=utf-8><title>Run {run}</title>
<link rel="stylesheet" href="/locust/base.css">
<style>body{{font-family:-apple-system,sans-serif;background:var(--bg);color:var(--text);padding:2rem}}
h1{{font-size:1.3rem;color:#fff;margin-bottom:1rem;text-align:center}}th{{text-align:right;font-size:.78rem;cursor:help}}
td{{text-align:right;font-size:.83rem}}a{{color:var(--accent);text-decoration:none}}</style></head><body>
<h1>Run: {run}</h1>
<div class="stats-bar">
<div class="stat-tile"><div class="stat-label">Mode</div><div class="stat-value" id="mode">-</div></div>
<div class="stat-tile"><div class="stat-label">One Shot</div><div class="stat-value" id="one-shot">-</div></div>
<div class="stat-tile"><div class="stat-label">Timestamp</div><div class="stat-value" id="ts">-</div></div>
<div class="stat-tile"><div class="stat-label">Host</div><div class="stat-value" id="host">-</div></div>
<div class="stat-tile"><div class="stat-label">Auth Method</div><div class="stat-value" id="auth-method">-</div></div>
<div class="stat-tile"><div class="stat-label">Sent</div><div class="stat-value" id="sent">-</div></div>
<div class="stat-tile"><div class="stat-label">OK</div><div class="stat-value" id="ok">-</div></div>
<div class="stat-tile"><div class="stat-label">Failures</div><div class="stat-value" id="fails">-</div></div>
</div>
<div class="stats-bar">
<div class="stat-tile stat-tile-wide"><div class="stat-label">Targets</div><div class="stat-value" id="target">-</div></div>
<div class="stat-tile stat-tile-wide"><div class="stat-label">Grafana</div><div class="stat-value">{grafana}</div></div>
<div class="stat-tile stat-tile-wide"><div class="stat-label">Splunk</div><div class="stat-value">{splunk}</div></div>
<div class="stat-tile stat-tile-wide"><div class="stat-label">Report</div><div class="stat-value">
<a href="{report}" target="_blank" rel="noopener noreferrer">View Full Report ↗</a></div></div>
<div class="stat-tile stat-tile-wide"><div class="stat-label">Logs</div><div class="stat-value">
<a href="{logs}" target="_blank" rel="noopener noreferrer">View Logs ↗</a></div></div>
<div class="stat-tile"><div class="stat-label">TTFT Column Mode</div><div class="stat-value">
<select id="latency-mode-select" aria-label="TTFT column mode"><option value="ttft">TTFT</option><option value="adjusted">Adjusted</option></select></div></div>
</div>
<table><thead><tr>
<th style="text-align:left" data-tooltip="Phase number">#</th>
<th style="text-align:left" data-tooltip="RAMP = gradually spinning up users to target. HOLD = steady-state measurement at target load.">Stage</th>
<th id="th-duration" style="text-align:left;display:none;" data-tooltip="How long this stage actually ran for, in seconds.">Duration (s)</th>
<th data-tooltip="Phase start time in UTC">Start (UTC)</th><th data-tooltip="Phase end time in UTC">End (UTC)</th>
<th data-tooltip="Actual requests per second (total attempts / duration)">RPS</th>
<th data-tooltip="Total request attempts sent = OK + Fails + Incomplete.">Total Sent</th>
<th data-tooltip="Successful responses">OK</th>
<th data-tooltip="Failed responses. Hover each cell for a per-status-code breakdown">Fails</th>
<th data-tooltip="Success rate: OK / Total × 100">Success%</th>
<th id="th-inprogress" style="border-left:2px solid var(--purple);">Incomplete</th>
<th id="th-latency3-avg" style="border-left:2px solid var(--blue);">Avg (TTFT)</th>
<th id="th-latency3-p95">P95 (TTFT)</th><th id="th-latency3-p99">P99 (TTFT)</th>
<th style="border-left:2px solid var(--warning);" data-tooltip="Total completion time: send to the last streamed SSE event, in milliseconds.">Avg (Complete)</th>
<th data-tooltip="95th percentile total completion time, in milliseconds">P95 (Complete)</th>
<th data-tooltip="99th percentile total completion time, in milliseconds">P99 (Complete)</th>
</tr></thead><tbody id="tbody"><tr><td colspan="17" class="empty-state">Loading...</td></tr></tbody></table>
<div id="status-breakdown"></div>
<div id="charts" style="margin-top:2rem;display:grid;grid-template-columns:1fr 1fr;gap:1.5rem;"></div>
<div class="nav" style="margin-top:1.5rem;"><a href="{tab}">← Back to Performance</a></div>
<script type="application/json" id="run-data">{data}</script>
<script src="/locust/run_page.js"></script>
</body></html>"""

# Like LOCUST_REPORT_HEADERS, plus the portal's own run-page script and stylesheet.
# The run record is JSON data (type application/json), never executed.
RUN_PAGE_HEADERS = {
    **LOCUST_REPORT_HEADERS,
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src data:; base-uri 'none'; form-action 'none'",
}


def _json_for_script(value) -> str:
    """JSON safe to place inside <script type=application/json>: it can't close the tag."""
    return (json.dumps(value).replace("&", "\\u0026").replace("<", "\\u003c")
            .replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _dashboard_link(url: str, name: str) -> str:
    if not url:
        return '<span style="color:var(--text-faint);">N/A</span>'
    return (f'<a href="{html_module.escape(url)}" target="_blank" rel="noopener noreferrer">'
            f"View {name} Dashboard ↗</a>")


async def open_performance_run(request: Request) -> Response:
    """A run's own page, like the Locust console's /history/<run>: tiles, the stage
    table with endpoint rows, response breakdown and charts. Same access rule as
    the report; built from the saved results.json, so it needs no runner."""
    project, run_id, refusal = _performance_target(request)
    if refusal:
        return refusal
    try:
        record = await asyncio.to_thread(locust_reports.run_record, project, run_id)
        links = await asyncio.to_thread(locust_reports.dashboard_links, project, run_id)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return PlainTextResponse("Not a run", status_code=404)
        return PlainTextResponse(f"Could not open run: {type(e).__name__}", status_code=502)
    except (BotoCoreError, ValueError) as e:
        return PlainTextResponse(f"Could not open run: {type(e).__name__}", status_code=502)
    # Only what the page draws; the record's own runner URLs are dropped.
    keep = ("run_id", "timestamp", "host", "endpoints", "one_shot", "auth_method", "mode", "results",
            "total_sent", "total_ok", "total_failures", "status_breakdown_by_endpoint")
    data = {key: record[key] for key in keep if key in record}
    escape = html_module.escape
    page = RUN_PAGE.format(
        run=escape(run_id), data=_json_for_script(data),
        grafana=_dashboard_link(links.get("grafana", ""), "Grafana"),
        splunk=_dashboard_link(links.get("splunk", ""), "Splunk"),
        report=escape(locust_reports.report_link(project, run_id)),
        logs=escape(locust_reports.logs_link(project, run_id)),
        tab=escape(locust_reports.tab_link(run_id)),
    )
    return Response(page, media_type="text/html", headers=RUN_PAGE_HEADERS)


async def open_performance_logs(request: Request) -> Response:
    """A run's saved logs (logs.json), same access rule as its report."""
    project, run_id, refusal = _performance_target(request)
    if refusal:
        return refusal
    try:
        lines = await asyncio.to_thread(locust_reports.run_logs, project, run_id)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return PlainTextResponse("No logs were saved for this run", status_code=404)
        return PlainTextResponse(f"Could not open logs: {type(e).__name__}", status_code=502)
    except (BotoCoreError, ValueError) as e:
        return PlainTextResponse(f"Could not open logs: {type(e).__name__}", status_code=502)
    escape = html_module.escape
    body = "".join(
        f'<div class="l"><span class="s">[{escape(row["source"].upper())}]</span> '
        f'<span class="{escape(row["level"])}">{escape(row["text"])}</span></div>'
        for row in lines
    ) or "<p>No log lines were saved for this run.</p>"
    page = LOGS_PAGE.format(run=escape(run_id), count=len(lines), lines=body,
                            history=escape(locust_reports.history_link(project, run_id)),
                            report=escape(locust_reports.report_link(project, run_id)))
    return Response(page, media_type="text/html", headers=LOCUST_REPORT_HEADERS)


async def logout(request: Request) -> Response:
    """End the session. The ALB has no logout of its own, so expire its session
    cookies, then send the browser to Okta's logout endpoint if configured
    (TDI_OKTA_LOGOUT_URL, including post_logout_redirect_uri). Without it the
    Okta session survives and the next visit signs straight back in."""
    if LOCAL_LOGIN:
        # The local login proxy keeps the identity; its sign-out page clears it.
        return RedirectResponse("/_logout", status_code=302)
    resp = RedirectResponse(os.environ.get("TDI_OKTA_LOGOUT_URL") or "/", status_code=302)
    for name in request.cookies:
        if name.startswith("AWSELBAuthSessionCookie"):
            resp.delete_cookie(name, path="/")
    return resp


# ---- Run tests: traces, videos and the live view of a portal run ----
#
# Every request is checked like a report link: signed in, and the run's
# project (what the portal recorded when it started the run) is one this
# person may see. Anything else is a 404, so a run's existence isn't confirmed.

TRACE_VIEWER_DIR = Path(__file__).parent / "trace_viewer"
# Playwright's trace viewer (Apache-2.0, copied unchanged from the playwright
# package; see trace_viewer/LICENSE). It runs only in the browser: a service
# worker fetches the trace from the portal and renders it. Served from the
# portal itself, so a trace (it holds page snapshots and network data) never
# goes to trace.playwright.dev.
TRACE_VIEWER_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                      ".ttf": "font/ttf", ".webmanifest": "application/manifest+json"}
# The viewer renders recorded pages inside its own frames, from blob:/data: and
# its service worker; nothing loads from anywhere else.
TRACE_VIEWER_CSP = ("default-src 'self' blob: data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' blob: data:; "
                    "img-src 'self' blob: data:; media-src 'self' blob: data:; font-src 'self' blob: data:; "
                    "connect-src 'self' blob: data:; frame-src 'self' blob: data:; worker-src 'self'; "
                    "frame-ancestors 'self'; base-uri 'self'; form-action 'none'")
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}


async def _run_refusal(request: Request) -> tuple[int, Response | None]:
    """(run id, None) when this person may see the run's traces; else the refusal."""
    raw = request.path_params.get("run_id", "")
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    if not claims.get("email"):
        return 0, PlainTextResponse("Sign in to open this", status_code=401)
    if not raw.isdigit() or len(raw) > 20:
        return 0, PlainTextResponse("Not found", status_code=404)
    run_id = int(raw)
    project = await asyncio.to_thread(test_runs.run_project, run_id)
    if not project or not await asyncio.to_thread(can_see_project, claims, project):
        return run_id, PlainTextResponse("Not found", status_code=404)
    return run_id, None


async def open_run_artifact(request: Request) -> Response:
    """A failed test's trace (.zip) or video (.webm): a short-lived signed S3
    link, so large files don't pass through the portal."""
    run_id, refusal = await _run_refusal(request)
    if refusal:
        return refusal
    key = f"_portal/runs/{run_id}/{request.path_params.get('kind', '')}/{request.path_params.get('name', '')}"
    if not test_runs.is_artifact_key(run_id, key):
        return PlainTextResponse("Not found", status_code=404)
    try:
        url = await asyncio.to_thread(s3_reports.report_url, key)
    except (BotoCoreError, ClientError) as e:
        return PlainTextResponse(f"Could not open it: {type(e).__name__}", status_code=502)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "private, no-store"})


async def open_run_trace_file(request: Request) -> Response:
    """The trace itself, from the portal's own address: the viewer's service
    worker fetches it, and a cross-origin S3 link would need CORS on the
    bucket (Terraform-owned)."""
    run_id, refusal = await _run_refusal(request)
    if refusal:
        return refusal
    key = f"_portal/runs/{run_id}/traces/{request.path_params.get('name', '')}"
    if not test_runs.is_artifact_key(run_id, key):
        return PlainTextResponse("Not found", status_code=404)
    try:
        data = await asyncio.to_thread(test_runs.read_trace, key)
    except (BotoCoreError, ClientError, ValueError):
        return PlainTextResponse("Not found", status_code=404)
    return Response(data, media_type="application/zip", headers=PRIVATE)


async def open_live_frame(request: Request) -> Response:
    """The newest screenshot of the run's browser, or 204 when there's none."""
    run_id, refusal = await _run_refusal(request)
    if refusal:
        return refusal
    frame = await asyncio.to_thread(test_runs.live_frame, run_id)
    if frame is None:
        return Response(status_code=204, headers=PRIVATE)
    return Response(frame[0], media_type="image/jpeg", headers=PRIVATE)


async def trace_viewer_file(request: Request) -> Response:
    """The trace viewer's static files. Signed-in people only, though the
    files themselves are public Playwright code: the page reads traces."""
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    if not claims.get("email"):
        return PlainTextResponse("Sign in to open traces", status_code=401)
    name = request.path_params.get("path", "") or "index.html"
    path = (TRACE_VIEWER_DIR / name).resolve()
    if TRACE_VIEWER_DIR.resolve() not in path.parents or not path.is_file() or path.suffix not in TRACE_VIEWER_TYPES:
        return PlainTextResponse("Not found", status_code=404)
    headers = {"Content-Security-Policy": TRACE_VIEWER_CSP, "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "no-referrer", "Cache-Control": "private, max-age=3600"}
    if name == "sw.bundle.js":
        headers["Service-Worker-Allowed"] = "/trace-viewer/"
    return Response(path.read_bytes(), media_type=TRACE_VIEWER_TYPES[path.suffix], headers=headers)


async def add_page_slash(request: Request) -> Response:
    """The exported pages live at /<page>/. Starlette's own slash redirect is an
    absolute http:// URL built from the Host header, which the HTTPS-only ALB
    (and the local login proxy's port) can't serve. A relative Location keeps
    the browser's scheme, host and port."""
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(request.url.path + "/" + query, status_code=307)


PAGE_PATHS = (*ROUTES.values(), *(f"/{old}" for old in MOVED))

api = Starlette(
    routes=[
        *[Route(path, add_page_slash) for path in PAGE_PATHS],
        Route("/reports/axescan_{scan_id}.html", open_axe_report),
        Route("/reports/ci/{key:path}", open_report_link),
        Route("/reports/performance/{project}/{run_id}.html", open_performance_report),
        Route("/reports/performance/{project}/{run_id}/logs", open_performance_logs),
        Route("/reports/performance/{project}/{run_id}/history", open_performance_run),
        Route("/reports/runs/{run_id}/live.jpg", open_live_frame),
        Route("/reports/runs/{run_id}/trace-file/{name}", open_run_trace_file),
        Route("/reports/runs/{run_id}/{kind}/{name}", open_run_artifact),
        Route("/trace-viewer/", trace_viewer_file),
        Route("/trace-viewer/{path:path}", trace_viewer_file),
        Route("/api/report", open_report_link),
        Route("/api/axe-report/{scan_id}", open_axe_report),
        Route("/api/logout", logout),
    ]
)

async def warm_reports():
    """List the bucket and read the default range's summaries at server start,
    so the first visitor finds them in the shared cache instead of waiting.
    The rest are then read in the background (see s3_reports.get_reports)."""
    since = _since(DEFAULT_DAYS)
    try:
        await asyncio.get_running_loop().run_in_executor(None, lambda: s3_reports.get_reports(since))
    except (BotoCoreError, ClientError):
        pass  # the first page load fetches again and shows the error


async def warm_github():
    """Read the GitHub Actions runs and their jobs at server start (on a
    thread), so the first visitor to the tab doesn't wait for them."""
    from tdi_portal import github_actions as gh_data
    gh_data.warm()


async def warm_test_index():
    """Read the Run tests tab's list of tests at server start (S3, else
    GitHub), so the first visitor doesn't wait for it."""
    try:
        await asyncio.get_running_loop().run_in_executor(None, test_runs.get_index)
    except test_runs.IndexUnavailable:
        pass  # the tab says so when someone opens it


app = rx.App(api_transformer=api)
app.register_lifespan_task(warm_reports)
app.register_lifespan_task(warm_github)
app.register_lifespan_task(warm_test_index)
app.add_page(index, route="/", title="TDI Devprod Portal", on_load=NavState.open_from_link)
app.add_page(overview_page, route="/overview", title="Overview | TDI Devprod Portal",
             on_load=[UserState.load_user, ReportsState.load_page])
app.add_page(onboarding_page, route="/onboarding", title="Onboarding | TDI Devprod Portal",
             # The AI troubleshooter's allowance after the identity is known.
             on_load=[UserState.load_user, OnboardingState.load_from_link, TroubleshootState.load_allowance])
app.add_page(dashboard_page, route="/dashboard", title="Dashboard | TDI Devprod Portal",
             on_load=[UserState.load_user, ReportsState.load_page])
app.add_page(reports_page, route="/reports", title="Reports | TDI Devprod Portal",
             on_load=[UserState.load_user, ReportsState.load_page])
app.add_page(metrics_page, route="/metrics", title="Metrics | TDI Devprod Portal",
             on_load=[UserState.load_user, MetricsState.load_page])
app.add_page(performance_page, route="/performance", title="Performance | TDI Devprod Portal",
             on_load=[UserState.load_user, PerformanceState.load_if_needed, PerformanceState.open_default_runner,
                      PerformanceState.open_linked_run])
app.add_page(gitops_page, route="/gitops", title="GitOps | TDI Devprod Portal",
             on_load=[UserState.load_user, ActionsState.load_if_needed])
app.add_page(moved_page, route="/actions", title="GitOps | TDI Devprod Portal", on_load=NavState.open_moved)
app.add_page(moved_page, route="/workflows", title="GitOps | TDI Devprod Portal", on_load=NavState.open_moved)
app.add_page(run_tests_page, route="/run-tests", title="Run tests | TDI Devprod Portal",
             on_load=[UserState.load_user, RunTestsState.on_load])
app.add_page(accessibility_page, route="/accessibility", title="Accessibility | TDI Devprod Portal",
             on_load=[UserState.load_user, AxeState.load_if_needed])
app.add_page(access_page, route="/access", title="Admin | TDI Devprod Portal",
             on_load=[UserState.load_user, AccessState.load])
