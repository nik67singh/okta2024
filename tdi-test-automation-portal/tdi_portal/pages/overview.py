"""Overview tab: the portal's landing page. Who the team is, what it owns and
offers, how to work with it, who to talk to and what's next.

All content lives in overview_content.py. The page is static apart from the
"Projects we handle" card, which reads each bot's newest report from the Dashboard's
already-loaded list (no extra S3 call), and the offer cards, which open their
step on the Onboarding tab.
"""

from urllib.parse import urlencode

import reflex as rx

from tdi_portal import onboarding_content as onboarding
from tdi_portal import overview_content as c
from tdi_portal.nav import ROUTES
from tdi_portal.pages.dashboard import MUTED, ReportsState, _project_label
from tdi_portal.pages.onboarding import TOP_STRIP, hero_stat, icon_badge, link_button, tint
from tdi_portal.ui import (CARD, COMPACT, GRAD_TEXT, HERO, HERO_BADGE, HERO_BTN, HERO_GHOST, NO_MOTION, PHONE, WIDE_1024,
                           focus_ring, scale_vars, two_columns, wide_page)


def _offer_href(go: str) -> str:
    """Known destinations work with browser history, new tabs and copied links."""
    if go.startswith("tab:"):
        return ROUTES[go.removeprefix("tab:")]
    if go not in onboarding.STEP_IDS:
        raise ValueError(f"Unknown onboarding step: {go}")
    return ROUTES["onboarding"] + "?" + urlencode({"step": go}) + f"#step-{go}"


# The main column's sections, for the jump bar. Channels, the roadmap and
# news are in the side column, always in view beside them.
SECTIONS = [
    ("who", "Who We Are"), ("handle", "What we handle"), ("offer", "What we offer"),
    ("work", "How to work with us"), ("team", "Meet our team"),
]

# Every section: the gap below it, and room above it for the sticky header and
# jump bar when the jump bar scrolls to it (the jump bar stops sticking at 1100px).
SECTION = {
    # Full column width, so every section's cards line up on both edges.
    "width": "100%",
    "margin_bottom": "40px",
    "scroll_margin_top": "calc(var(--portal-header-height,52px) + 68px)",
    COMPACT: {"scroll_margin_top": "calc(var(--portal-header-height,52px) + 16px)"},
}


def section_head(eyebrow: str, title: str, color: str, *right) -> rx.Component:
    # eyebrow "" = the title stands alone.
    return rx.hstack(
        rx.vstack(
            *([rx.text(eyebrow, size="1", weight="bold", text_transform="uppercase", letter_spacing="0.08em", color=tint(color, 11))]
              if eyebrow else []),
            rx.heading(title, size="5", weight="bold", letter_spacing="-0.01em"),
            spacing="1",
        ),
        rx.spacer(),
        *right,
        align="end",
        width="100%",
        margin_bottom="14px",
    )


def hero() -> rx.Component:
    return rx.box(
        rx.box(
            rx.badge(rx.icon("users", size=12), "Overview · About the team", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("The team behind ", rx.el.span("AI agent quality", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("TDI DevProd owns test automation for Okta One, Studio, UDP and External CS. Here's who we are, "
                    "what we run for each project, what's coming next, and how to work with us.",
                    size="3", opacity="0.9", max_width="560px"),
            rx.hstack(
                link_button(rx.icon("rocket", size=15), "Get onboarded", href=ROUTES["onboarding"],
                            is_external=False, style=HERO_BTN),
                link_button(rx.icon("message-square", size=15), "Talk to us on Slack", href=onboarding.SUPPORT_URL,
                            variant="outline", style=HERO_GHOST, title="Opens #tdi-devprod-support in Slack"),
                link_button(rx.icon("chart-column", size=15), "Open Dashboard", href=ROUTES["dashboard"],
                            is_external=False, variant="outline", style=HERO_GHOST),
                spacing="2", margin_top="20px", wrap="wrap",
            ),
        ),
        rx.grid(*[hero_stat(s) for s in c.HERO_STATS], columns=rx.breakpoints(initial="1", xs="2"), spacing="3"),
        style=HERO,
    )


def jump_bar() -> rx.Component:
    return rx.el.nav(
        *[rx.el.button(label, on_click=rx.scroll_to(f"ov-{sid}"), type="button",
                       style={"all": "unset", "cursor": "pointer", "font_size": "13px", "padding": "5px 11px",
                              "border_radius": "7px", "color": "var(--gray-11)",
                              "&:hover": {"background": "var(--gray-a3)", "color": "var(--gray-12)"}, **focus_ring()})
          for sid, label in SECTIONS],
        aria_label="Sections",
        # Sticks under the header on desktop; on the two-row header it scrolls away.
        style={"position": "sticky", "top": "calc(var(--portal-header-height,52px) + 8px)", "z_index": "30",
               "display": "flex", "gap": "4px", "flex_wrap": "wrap", "padding": "8px", "margin": "-12px 0 32px",
               "border_radius": "12px", "background": "color-mix(in srgb,var(--color-background) 85%,transparent)",
               "backdrop_filter": "blur(8px)", "border": "1px solid var(--gray-a5)", COMPACT: {"position": "static"}},
    )


# ─────────────────────────────── who we are ───────────────────────────────

def bot_row(b: dict) -> rx.Component:
    bid = b["id"]
    time, runs = c.NIGHTLY[bid]
    known = ReportsState.project_status.contains(bid)
    # Only read inside the branch where the key is known to exist.
    row = ReportsState.project_status[bid]
    muted = lambda text: rx.text(text, size="1", color=MUTED)  # noqa: E731
    result = rx.vstack(
        rx.hstack(
            rx.box(style={"width": "7px", "height": "7px", "border_radius": "50%",
                          "background": rx.cond(row["status"] == "Passed", "var(--green-9)", "var(--red-9)")}),
            rx.text(row["status"], size="1", weight="medium"),
            align="center", spacing="2",
        ),
        muted(row["detail"]),
        spacing="0", align="end",
    )
    # Scored eval reports and unrecognised ones exist but don't say pass/fail.
    status = rx.cond(known, rx.cond(row["state"] == "result", result, muted("No pass/fail reports yet")),
                     muted(rx.cond(ReportsState.loaded, "No reports yet", "Loading…")))
    # A failed S3 load also sets `loaded` and leaves the list empty; that must
    # read as "couldn't load", not as a project with no history. Reports
    # already loaded stay shown when only a later refresh failed.
    status = rx.cond((ReportsState.load_error != "") & ~known,
                     rx.text("Couldn't load", size="1", color="var(--red-11)"), status)
    # Results are shown only for the projects this user may see (the Dashboard's rule).
    status = rx.cond(ReportsState.hidden_projects.contains(bid),
                     rx.hstack(rx.icon("lock", size=11, color=MUTED), muted("No access"), spacing="1", align="center"),
                     status)
    # The narrow side column: name and schedule take what's left, the result
    # keeps its own width on the right and doesn't break word by word.
    return rx.hstack(
        rx.box(style={**scale_vars(b["color"]), "width": "10px", "height": "10px", "border_radius": "50%", "flex": "none",
                      "background": "var(--c9)", "box_shadow": "0 0 0 4px var(--c3)", "margin_top": "5px"}),
        rx.vstack(rx.text(_project_label(bid), weight="bold", size="2"),
                  rx.text(f"{runs} · nightly {time} UTC", size="1", color=MUTED), spacing="0", flex="1", min_width="0"),
        rx.box(status, style={"flex": "none", "max_width": "45%", "text_align": "right", "white_space": "nowrap",
                              "& p": {"white_space": "nowrap"}}),
        align="start", spacing="3", width="100%",
        style={"padding": "10px 0", "border_bottom": "1px solid var(--gray-a5)", "&:last-of-type": {"border_bottom": "0"}},
    )


def who_we_are() -> rx.Component:
    return rx.el.section(
        section_head("Who We Are", "The DevProd Test Automation Team", "blue"),
        rx.box(
            rx.text("Our mission", weight="bold", size="3"),
            rx.text(c.MISSION, size="2", color="var(--gray-11)", margin_top="6px"),
            rx.vstack(
                *[rx.hstack(icon_badge(p["icon"], p["color"], size="30px", solid=False),
                            rx.vstack(rx.text(p["title"], weight="bold", size="2"),
                                      rx.text(p["desc"], size="1", color="var(--gray-11)"), spacing="0"),
                            align="start", spacing="3")
                  for p in c.PRINCIPLES],
                spacing="3", margin_top="16px",
            ),
            style={**CARD, "position": "relative", "overflow": "hidden", "padding": "22px", "&::before": TOP_STRIP},
            width="100%",
        ),
        id="ov-who", style=SECTION,
    )


def projects_card() -> rx.Component:
    """Side column: each project's latest result, at a glance."""
    return rx.box(
        rx.hstack(side_title("Projects we handle", "blue"), rx.spacer(),
                  rx.text("latest report", size="1", color=MUTED), width="100%", align="baseline"),
        *[bot_row(b) for b in onboarding.BOTS],
        rx.cond(
            ReportsState.load_error != "",
            rx.callout(
                rx.hstack(rx.text("Latest results couldn't be loaded from S3.", size="1"), rx.spacer(),
                          rx.button("Try again", on_click=ReportsState.refresh, loading=ReportsState.loading,
                                    size="1", variant="soft", color_scheme="red"),
                          align="center", width="100%"),
                icon="triangle_alert", color_scheme="red", size="1", margin_top="10px",
            ),
        ),
        link_button("See every run in Reports", rx.icon("arrow-right", size=14), href=ROUTES["reports"],
                    is_external=False, variant="ghost", size="1", margin_top="10px"),
        style=CARD, padding="18px 20px", width="100%",
    )


# ─────────────────────────────── what we handle ───────────────────────────────

def what_we_handle() -> rx.Component:
    def own(o: dict) -> rx.Component:
        return rx.box(
            icon_badge(o["icon"], o["color"], size="34px", solid=False),
            rx.text(o["title"], weight="bold", size="2", margin_top="10px"),
            rx.text(o["desc"], size="1", color="var(--gray-11)"),
            rx.el.ul(*[rx.el.li(i) for i in o["items"]],
                     style={"margin": "10px 0 0", "padding_left": "16px", "font_size": "12.5px", "color": "var(--gray-11)"}),
            style={**CARD, **scale_vars(o["color"]), "padding": "16px", "border_top": "3px solid var(--c9)"},
        )

    return rx.el.section(
        section_head("What we handle", "What the team owns", "violet"),
        rx.grid(*[own(o) for o in c.OWNS], columns=rx.breakpoints(initial="1", sm="2", lg="3"), spacing="3"),
        rx.hstack(
            rx.icon("info", size=16, color=tint("blue", 11), flex_shrink="0", margin_top="2px"),
            rx.text(rx.text.strong("Not ours. "), c.NOT_OURS, size="2", color="var(--gray-11)"),
            align="start", spacing="3",
            style={**CARD, "margin_top": "12px", "padding": "12px 16px", "border_style": "dashed"},
        ),
        id="ov-handle", style=SECTION,
    )


# ─────────────────────────────── what we offer ───────────────────────────────

def offer_card(o: dict) -> rx.Component:
    soon = "soon" in o
    component = rx.el.button if soon else rx.link
    destination = {"disabled": True, "type": "button"} if soon else {"href": _offer_href(o["go"]), "underline": "none"}
    return component(
        icon_badge(o["icon"], o["color"], size="34px", solid=False),
        rx.text(o["title"], weight="bold", size="2", margin_top="6px"),
        rx.text(o["desc"], size="1", color="var(--gray-11)", flex="1"),
        rx.badge(o.get("soon", "Available"), color_scheme="purple" if soon else "green", radius="full",
                 margin_top="8px", align_self="start"),
        **destination,
        style={
            "all": "unset",  # first, so the rules below win over it
            **scale_vars(o["color"]),
            "box_sizing": "border-box", "display": "flex", "flex_direction": "column", "gap": "4px", "padding": "14px",
            "cursor": "pointer", "border_radius": "12px", "border": "1px solid var(--gray-a5)",
            "background": "var(--color-panel-solid)", "transition": "border-color .15s,box-shadow .2s,transform .2s",
            **focus_ring(),
            # A "coming soon" card is striped and doesn't react to the pointer.
            **({"cursor": "default",
                "background": "repeating-linear-gradient(135deg,var(--color-panel-solid),var(--color-panel-solid) 10px,"
                              "var(--gray-2) 10px,var(--gray-2) 20px)"} if soon else
               {"color": "inherit", "&:hover": {"color": "inherit", "border_color": "var(--c6)", "transform": "translateY(-1px)",
                            "box_shadow": "0 10px 24px -14px var(--c9)"}, **NO_MOTION}),
        },
    )


def what_we_offer() -> rx.Component:
    return rx.el.section(
        section_head("What we offer", "Ready to use today, and coming soon", "teal",
                     rx.text("Select one to open its guide", size="1", color=MUTED)),
        rx.grid(*[offer_card(o) for o in c.OFFERS], columns=rx.breakpoints(initial="2", lg="4"), spacing="3"),
        id="ov-offer", style=SECTION,
    )


# ─────────────────────────────── how to work with us ───────────────────────────────

def work_with_us() -> rx.Component:
    def step(i: int, s: dict) -> rx.Component:
        return rx.box(
            rx.center(str(i), style={"width": "34px", "height": "34px", "border_radius": "50%", "font_weight": "700",
                                     "background": "var(--c3)", "color": "var(--c11)", "border": "1px solid var(--c6)",
                                     "position": "relative", "z_index": "1"}),
            rx.text(s["title"], weight="bold", size="2", margin_top="12px"),
            rx.text(s["desc"], size="1", color="var(--gray-11)"),
            rx.text(s["when"], size="1", weight="bold", color=tint(s["color"], 11), margin_top="6px"),
            # On a wide screen a line joins each step's number to the next step.
            style={**scale_vars(s["color"]), "position": "relative", "padding": "16px",
                   WIDE_1024: {"&:not(:last-child)::after": {
                       "content": '""', "position": "absolute", "top": "33px", "left": "58px", "right": "-8px",
                       "height": "2px", "background": "linear-gradient(90deg,var(--c6),var(--gray-a5))"}}},
        )

    return rx.el.section(
        section_head("How to work with us", "From first message to GitOps Deployment checks", "amber",
                     link_button(rx.icon("folder-plus", size=14), "Start a new project", variant="outline", color_scheme="gray", size="1",
                                 href=ROUTES["onboarding"] + "?path=new#onboarding-steps", is_external=False)),
        rx.grid(*[step(i + 1, s) for i, s in enumerate(c.WORK_WITH_US)],
                columns=rx.breakpoints(initial="1", sm="2", lg="4"), style={**CARD, "padding": "6px"}),
        id="ov-work", style=SECTION,
    )


# ─────────────────────────────── team ───────────────────────────────

def person(p: dict) -> rx.Component:
    return rx.vstack(
        rx.center(c.initials(p["name"]),
                  style={**scale_vars(p["color"]), "width": "56px", "height": "56px", "border_radius": "50%",
                         "font_weight": "700", "font_size": "18px", "color": "var(--cc)",
                         "background": "linear-gradient(135deg,var(--c9),var(--c6))",
                         "box_shadow": "0 0 0 3px var(--color-panel-solid),0 0 0 5px var(--c6)"}),
        rx.text(p["name"], weight="bold", size="2", margin_top="6px"),
        align="center", spacing="2",
        style={**CARD, "padding": "18px 14px 14px", "text_align": "center", "height": "100%"},
    )


def support_banner(compact: bool = False) -> rx.Component:
    """The one way to reach the team. Full size under the hero; compact under
    Meet the team, where people look for who to contact."""
    name = onboarding.SUPPORT_CHANNEL["name"]
    # !important beats Radix's own button colours (including its hover). On a
    # phone the label may wrap, so the button grows instead of overflowing.
    open_btn = link_button(rx.icon("message-square", size=15), "Open " + name, rx.icon("external-link", size=13),
                           href=onboarding.SUPPORT_URL, size="2" if compact else "3",
                           style={"background": "var(--plum-9) !important", "color": "#fff !important",
                                  "&:hover": {"background": "var(--plum-10) !important"},
                                  PHONE: {"max_width": "100%", "height": "auto", "min_height": "40px",
                                          "white_space": "normal", "padding_top": "8px", "padding_bottom": "8px",
                                          "& svg": {"flex": "none"}}})
    banner = {"margin": "-12px 0 28px", "padding": "18px 20px", "border_radius": "14px", "border": "1px solid var(--plum-6)",
              "background": "linear-gradient(90deg,var(--plum-3),var(--color-panel-solid) 75%)",
              "box_shadow": "0 10px 28px -18px var(--plum-9)"}
    if compact:
        return rx.hstack(
            rx.icon("message-square", size=16, color=tint("plum", 11), flex_shrink="0"),
            rx.text("To reach any of us, post in ", rx.text.strong(name), ". The whole team watches it.", size="2"),
            rx.spacer(),
            open_btn,
            align="center", spacing="3", wrap="wrap",
            style={**banner, "margin": "14px 0 0", "padding": "12px 16px", "box_shadow": "none"},
        )
    return rx.hstack(
        rx.center(rx.icon("message-square", size=22),
                  style={"width": "46px", "height": "46px", "border_radius": "12px", "flex": "none",
                         "background": "var(--plum-9)", "color": "#fff", "box_shadow": "0 8px 18px -8px var(--plum-9)"}),
        rx.vstack(
            rx.text("Need help? Talk to the team", weight="bold", size="4"),
            rx.text("Questions, new project intake, access problems or a failing pipeline: post in ",
                    rx.text.strong(name), " on Slack. The whole team watches it, so you'll get the fastest answer there.",
                    size="2", color="var(--gray-11)"),
            spacing="1", flex="1", min_width="240px",
        ),
        open_btn,
        align="center", spacing="4", wrap="wrap", id="ov-support", style=banner,
    )


def _channels() -> list[dict]:
    """The support channel first, then one row per reports channel, labelled
    with every bot that posts there (Okta One and Studio share one), same as
    Onboarding's help links."""
    channels: dict[str, list[dict]] = {}
    for b in onboarding.BOTS:
        channels.setdefault(b["slack"], []).append(b)
    support = {"label": onboarding.SUPPORT_CHANNEL["name"], "desc": "Talk to the team: questions, intake, access problems",
               "href": onboarding.SUPPORT_URL, "color": "plum", "main": True}
    return [support] + [
        {"label": " & ".join(_project_label(b["id"]) for b in bots) + " reports",
         "desc": next((c.CHANNEL_DESCS[b["id"]] for b in bots if b["id"] in c.CHANNEL_DESCS), ""),
         "href": onboarding.SLACK_ARCHIVE + ch, "color": bots[0]["color"]}
        for ch, bots in channels.items()
    ]


def team() -> rx.Component:
    return rx.el.section(
        section_head("Meet our team", "The people behind the portal", "pink"),
        rx.grid(*[person(p) for p in c.TEAM], columns=rx.breakpoints(initial="2", md="3", lg="5"), spacing="3"),
        support_banner(compact=True),
        id="ov-team", style=SECTION,
    )


# ─────────────────────────────── channels + roadmap ───────────────────────────────

def channels_card() -> rx.Component:
    """Side column: the support channel first, then each reports channel."""
    return rx.box(
        rx.box(
            side_title("Find us on Slack", "plum"),
            *[rx.link(
                rx.hstack(
                    rx.center("#", style={**scale_vars(ch["color"]), "width": "30px", "height": "30px", "border_radius": "8px",
                                          "flex": "none", "font_weight": "700", "background": "var(--c3)",
                                          "color": "var(--c11)"}),
                    rx.vstack(rx.hstack(rx.text(ch["label"], weight="bold", size="2"),
                                        *([rx.badge("Start here", color_scheme="plum", variant="soft", radius="full")] if ch.get("main") else []),
                                        align="center", spacing="2"),
                              rx.text(ch["desc"], size="1", color="var(--gray-11)"), spacing="0"),
                    rx.spacer(),
                    rx.icon("external-link", size=14, color=MUTED),
                    align="center", spacing="3", width="100%",
                ),
                href=ch["href"], is_external=True, rel="noopener noreferrer", underline="none",
                style={"display": "block", "padding": "10px", "margin": "0 -10px", "border_radius": "8px",
                       "color": "var(--gray-12)", "&:hover": {"background": "var(--gray-a3)"}},
            ) for ch in _channels()],
            style=CARD, padding="16px 18px 10px",
        ),
        width="100%",
    )


def roadmap_card() -> rx.Component:
    """Side column: the phases, done ones ticked and the current one highlighted."""
    # Done: a green dot with a tick; in progress: blue with a halo; planned: an empty ring.
    badge_color = {"Done": "green", "In progress": "blue"}

    def phase_dot(status: str) -> dict:
        if status == "Done":
            colours = {"border": "2px solid var(--green-9)", "background": "var(--green-9)", "color": "#fff"}
        elif status == "In progress":
            colours = {"border": "2px solid var(--blue-9)", "background": "var(--blue-9)", "box_shadow": "0 0 0 4px var(--blue-3)"}
        else:
            colours = {"border": "2px solid var(--gray-6)", "background": "var(--color-panel-solid)"}
        return {"width": "18px", "height": "18px", "border_radius": "50%", **colours, "margin_top": "2px",
                "position": "relative", "z_index": "1", "display": "flex", "align_items": "center", "justify_content": "center"}

    return rx.box(
        rx.box(
            side_title("What's next", "orange"),
            *[rx.box(
                rx.box(*([rx.icon("check", size=11, stroke_width=3)] if status == "Done" else []), style=phase_dot(status)),
                rx.box(
                    rx.hstack(rx.text(name, weight="bold", size="2"),
                              rx.badge(status, color_scheme=badge_color.get(status, "gray"), radius="full"),
                              align="center", spacing="2"),
                    rx.text(what, size="1", color="var(--gray-11)", margin_top="2px"),
                ),
                # A line runs down from each dot to the next phase.
                style={"display": "grid", "grid_template_columns": "18px minmax(0,1fr)", "gap": "12px",
                       "position": "relative", "padding_bottom": "16px", "&:last-child": {"padding_bottom": "0"},
                       "&:not(:last-child)::after": {"content": '""', "position": "absolute", "left": "8px", "top": "20px",
                                                     "bottom": "0", "width": "2px", "background": "var(--gray-5)"}},
            ) for name, what, status in c.ROADMAP],
            style=CARD, padding="16px 18px 18px",
        ),
        id="ov-next", width="100%",
    )


def updates() -> rx.Component:
    """Side column: the latest changes."""
    return rx.box(
        side_title("What's new", "green"),
        *[rx.hstack(rx.text(when, size="1", color=MUTED, width="56px", flex_shrink="0", padding_top="1px"),
                    rx.vstack(rx.text(title, weight="bold", size="2"), rx.text(desc, size="1", color="var(--gray-11)"), spacing="0"),
                    align="start", spacing="3",
                    style={"padding": "10px 0", "border_bottom": "1px solid var(--gray-a5)",
                           "&:last-child": {"border_bottom": "0"}})
          for when, title, desc in c.UPDATES[:c.UPDATES_SHOWN]],
        style=CARD, padding="16px 18px 8px", width="100%",
    )


def side_title(text: str, color: str) -> rx.Component:
    """A side-column card's small coloured heading."""
    return rx.text(text, size="1", weight="bold", style={**scale_vars(color), "color": "var(--c11)",
                                                          "text_transform": "uppercase", "letter_spacing": ".08em",
                                                          "margin_bottom": "8px"})


def overview_tab() -> rx.Component:
    # The Accessibility tab's structure: wide, the long sections in the main
    # column, the at-a-glance cards (status, channels, roadmap, news) beside them.
    return wide_page(
        hero(),
        support_banner(),
        jump_bar(),
        two_columns(
            main=[who_we_are(), what_we_handle(), what_we_offer(), work_with_us(), team()],
            side=[projects_card(), channels_card(), roadmap_card(), updates()],
        ),
    )
