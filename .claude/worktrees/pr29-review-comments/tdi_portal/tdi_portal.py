"""TDI Test Automation Portal — spike build (DPE-688).

App shell: the top bar, tab switching and the /api/report route. Each tab's
UI and state lives in its own module under pages/.
"""

import asyncio
import os

import reflex as rx
from botocore.exceptions import BotoCoreError, ClientError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from tdi_portal import axe_scan, axe_store, db, s3_reports
from tdi_portal.auth import LOCAL_LOGIN, UserState, can_see_project, request_claims
from tdi_portal.roles import Role, in_team, role_from_groups
from tdi_portal.pages.access import AccessState, access_tab
from tdi_portal.pages.accessibility import accessibility_tab, may_open_scan, report_meta
from tdi_portal.nav import NavState
from tdi_portal.pages.dashboard import DEFAULT_DAYS, ReportsState, _since, dashboard_tab
from tdi_portal.pages.github_actions import github_actions_tab
from tdi_portal.pages.onboarding import onboarding_tab
from tdi_portal.pages.overview import overview_tab
from tdi_portal.pages.workflows import WorkflowsState, workflows_tab
from tdi_portal.styles import GLOBAL_CSS
from tdi_portal.ui import COMPACT, PHONE, focus_ring


# Layout copied from the TestForge UI mockup's .topbar / .nav CSS. Colours use
# Radix theme tokens (same as the table and dropdowns) so the header follows
# the page's light/dark mode instead of staying light.
SURFACE_2 = "var(--gray-4)"
TEXT_PRIMARY = "var(--gray-12)"
TEXT_SECONDARY = "var(--gray-11)"


def nav_button(label: str, tab: str) -> rx.Component:
    active = NavState.active_tab == tab
    return rx.el.button(
        label,
        on_click=NavState.set_active_tab(tab),
        type="button",
        aria_current=rx.cond(active, "page", "false"),
        style={
            "flex": "none",
            "white_space": "nowrap",
            "min_height": "36px",
            "font_size": "13px",
            "padding": "6px 11px",
            "border": "0",
            "border_radius": "6px",
            "cursor": "pointer",
            "background": rx.cond(active, SURFACE_2, "none"),
            "color": rx.cond(active, TEXT_PRIMARY, TEXT_SECONDARY),
            "font_weight": rx.cond(active, "600", "400"),
            "_hover": {"background": SURFACE_2, "color": TEXT_PRIMARY},
            **focus_ring(),
        },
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
            UserState.signed_in,
            menu,
            # Locally (scripts/local_login_proxy.py) Log in goes to its sign-in page;
            # behind the ALB any page load signs in, so "/" is enough.
            rx.link("Log in", href="/_login" if LOCAL_LOGIN else "/", size="2", reload_document=True),
        ),
        style={"min_width": "0", "max_width": "260px", "justify_self": "end",
               COMPACT: {"grid_column": "2", "grid_row": "1", "max_width": "240px"}},
    )


def topbar() -> rx.Component:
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
            nav_button("Overview", "overview"),
            nav_button("Onboarding", "onboarding"),
            nav_button("Dashboard", "dashboard"),
            nav_button("Workflows", "workflows"),
            nav_button("GitHub Actions", "actions"),
            nav_button("Accessibility", "accessibility"),
            rx.cond(UserState.is_admin, nav_button("Admin", "access")),
            aria_label="Primary navigation",
            # Scrolls sideways on its own row when the tabs don't fit.
            style={"display": "flex", "align_items": "center", "gap": "2px", "margin_left": "8px", "min_width": "0",
                   "height": "100%", "padding": "4px 2px", "overflow_x": "auto", "scrollbar_width": "thin",
                   "box_sizing": "border-box", COMPACT: {"grid_column": "1 / -1", "grid_row": "2", "margin_left": "0"}},
        ),
        user_badge(),
        # Desktop: one row, brand | tabs | account. At 1100px and below: brand and
        # account above, the tabs on a row of their own (--portal-header-height).
        style={"box_sizing": "border-box", "display": "grid", "grid_template_columns": "auto minmax(0,1fr) auto",
               "align_items": "center", "column_gap": "24px", "padding": "0 20px", "height": "var(--portal-header-height)",
               "background": "var(--gray-2)", "border_bottom": "1px solid var(--gray-a5)", "position": "sticky",
               "top": "0", "z_index": "40",
               COMPACT: {"grid_template_columns": "minmax(0,1fr) auto", "grid_template_rows": "51px 44px",
                         "column_gap": "12px", "padding": "0 12px"}},
    )


def index() -> rx.Component:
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
        topbar(),
        rx.el.main(
            rx.container(
                rx.match(
                    NavState.active_tab,
                    ("dashboard", dashboard_tab()),
                    ("workflows", workflows_tab()),
                    ("actions", github_actions_tab()),
                    ("accessibility", accessibility_tab()),
                    ("access", access_tab()),
                    ("onboarding", onboarding_tab()),
                    overview_tab(),
                ),
                size="4",
            ),
            id="main-content",
            tab_index=-1,
            style={"min_width": "0", "scroll_margin_top": "calc(var(--portal-header-height) + 16px)"},
        ),
        # Read by the sticky bars and scroll offsets on every tab.
        style={"--portal-header-height": "52px", COMPACT: {"--portal-header-height": "96px"}},
    )


async def open_report_link(request: Request) -> Response:
    # Signs on click, so a link in a long-open tab never hits an expired URL.
    # Only for someone who may see the report's project (auth.can_see_project:
    # Admins, the project's team), the same rule the Dashboard filters by; a
    # report you can't see is a 404, so its existence isn't confirmed either.
    key = request.query_params.get("key", "")
    if not s3_reports.is_report_key(key):
        return PlainTextResponse("Not a report", status_code=404)
    claims = request_claims({k.lower(): v for k, v in request.headers.items()})
    if not claims.get("email"):
        return PlainTextResponse("Sign in to open reports", status_code=401)
    if not can_see_project(claims, key.split("/", 1)[0]):
        return PlainTextResponse("Not a report", status_code=404)
    try:
        return RedirectResponse(s3_reports.report_url(key), status_code=302)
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
    if not raw.isdigit():
        return PlainTextResponse("No such report", status_code=404)
    scan = await asyncio.to_thread(axe_store.get_scan, int(raw))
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


api = Starlette(
    routes=[Route("/api/report", open_report_link), Route("/api/axe-report/{scan_id}", open_axe_report),
            Route("/api/logout", logout)]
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


app = rx.App(api_transformer=api)
app.register_lifespan_task(warm_reports)
app.add_page(index, title="TDI Devprod Portal", on_load=[UserState.load_user, AccessState.load, ReportsState.load_reports, ReportsState.load_triage,
                                                          WorkflowsState.load_runs, NavState.open_from_link])
