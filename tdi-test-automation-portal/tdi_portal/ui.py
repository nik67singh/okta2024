"""Style dicts shared by more than one tab.

Every component carries its own styles as props (`style=` or `**`-spread
dicts); keys like "&:hover", "&::before", "& .child" and "@media (...)" become
real selectors, so hover/focus/pseudo/responsive rules live next to the
element they style. Only what can't be per element stays as global CSS, in
styles.py.

Colour: scale_vars(colour) sets --c3/--c6/--c9/--c11 (tint, border, solid,
text) and --cc (the text colour that reads on --c9: white on most scales,
dark on amber) from one Radix scale. Rules read those, so one prop recolours a
card, and light and dark mode both come from the theme's own steps. The colour
may be a Python string or a Var (e.g. inside rx.foreach).
"""

import reflex as rx
from reflex_base.event import no_args_event_spec
from reflex_base.vars.base import Var
from reflex_components_core.el.elements.media import Iframe

# Media queries the layout was designed around. Only 480px matches a Reflex
# breakpoint, so the others are spelled out to keep the layout where it is.
PHONE = "@media (max-width: 480px)"
NARROW_700 = "@media (max-width: 700px)"
NARROW_900 = "@media (max-width: 900px)"
WIDE_901 = "@media (min-width: 901px)"
WIDE_1024 = "@media (min-width: 1024px)"
COMPACT = "@media (max-width: 1100px)"  # the two-row header


def scale_vars(color) -> dict:
    """--c3/--c6/--c9/--c11/--cc from one Radix colour scale; gray when empty."""
    if isinstance(color, Var):
        color = rx.cond(color != "", color, "gray")
    elif not color:
        color = "gray"

    def step(n) -> str | Var:
        return "var(--" + color + "-" + n + ")" if isinstance(color, Var) else f"var(--{color}-{n})"

    return {"--c3": step("3"), "--c6": step("6"), "--c9": step("9"), "--c11": step("11"), "--cc": step("contrast")}


def focus_ring(offset: str = "2px") -> dict:
    """The one keyboard focus ring. A smaller offset on small marks and dense
    rows, a larger one on the full-width fold headers."""
    return {"&:focus-visible": {"outline": "2px solid var(--accent-11)", "outline_offset": offset}}


FOCUS_RING = focus_ring()

# For cards that lift on hover: no movement for people who asked for less.
NO_MOTION = {"@media (prefers-reduced-motion: reduce)": {"&:hover": {"transform": "none"}}}

# A card: white and lightly raised in light mode, the gray-2 panel in dark mode.
# CARD (Overview/Onboarding) and PANEL (Dashboard/GitHub Actions/Workflows/Access)
# are the same card; both names are kept so call sites read naturally.
PANEL = {
    "background": "var(--color-panel-solid)",
    "border": "1px solid var(--gray-a5)",
    "border_radius": "12px",
    "box_shadow": "0 1px 2px var(--gray-a3)",
}

# Gradient banner at the top of each tab, and the pieces inside it. The
# !important ones beat Radix's own button/badge colours (including its hover).
HERO = {
    "width": "100%",  # fills the tab even in a start-aligned stack
    "position": "relative",
    "overflow": "hidden",
    "display": "grid",
    "grid_template_columns": "minmax(0,1.4fr) minmax(0,1fr)",
    "gap": "28px",
    "align_items": "center",
    "padding": "32px 34px",
    "margin_bottom": "32px",
    "border_radius": "18px",
    "color": "#fff",
    "background": "linear-gradient(120deg,var(--blue-9) 0%,var(--violet-9) 48%,var(--pink-9) 100%)",
    "box_shadow": "0 20px 40px -18px color-mix(in srgb,var(--violet-9) 70%,transparent)",
    NARROW_900: {"grid_template_columns": "1fr"},
}
HERO_BADGE = {
    "background": "rgba(255,255,255,.16) !important",
    "color": "#fff !important",
    "box_shadow": "inset 0 0 0 1px rgba(255,255,255,.28) !important",
}
GRAD_TEXT = {
    "background": "linear-gradient(90deg,#fff,#ffe3f3 60%,#c8fff4)",
    "-webkit-background-clip": "text",
    "background_clip": "text",
    "color": "transparent",
}
# The main hero action: white, with indigo-11 from the light theme. Not
# var(--accent-11): the button stays white in dark mode while that token turns
# pale (2:1); this stays 6:1 in both modes.
HERO_BTN = {"background": "#fff !important", "color": "#3a5bc7 !important"}
HERO_GHOST = {
    "color": "#fff !important",
    "box_shadow": "inset 0 0 0 1px rgba(255,255,255,.4) !important",
    "background": "rgba(255,255,255,.12) !important",
}
CARD = PANEL


# ---- Page layout shared by the tabs (the Accessibility tab's structure) ----
# A wide page (up to 1600px, small side margins, instead of the shared 1136px
# band in the middle), and a main column with a fixed-width side column of
# cards on the right. The side column stays in view while the main one
# scrolls, unless it's taller than the screen; below 1000px it stacks under.

WIDE_PAGE = {
    "padding_y": "2em",
    "width": "100%",
}
# The container around a tab is outside it, so its width is set from
# styles.GLOBAL_CSS (.portal-wide), the one rule that can't be a prop.
TWO_COLUMNS = {
    "display": "grid",
    "grid_template_columns": "minmax(0,1fr) clamp(320px,26%,400px)",
    "gap": "20px",
    "align_items": "start",
    "width": "100%",
    "@media (max-width: 1000px)": {"grid_template_columns": "minmax(0,1fr)"},
}
SIDE_COLUMN = {
    "position": "sticky",
    "top": "calc(var(--portal-header-height, 52px) + 16px)",
    "@media (max-height: 1300px)": {"position": "static"},
    "@media (max-width: 1000px)": {"position": "static"},
}


def wide_page(*children, **props) -> rx.Component:
    """A tab's root: wide, with the usual top and bottom padding."""
    return rx.box(*children, class_name="portal-wide", **{**WIDE_PAGE, **props})


def two_columns(main: list, side: list) -> rx.Component:
    """The main column, and the side column of cards on its right."""
    return rx.box(
        rx.vstack(*main, spacing="4", width="100%", min_width="0"),
        rx.vstack(*side, spacing="4", width="100%", min_width="0", style=SIDE_COLUMN),
        style=TWO_COLUMNS,
    )


# ---- Loading ----

def _loader(message: str) -> rx.Component:
    return rx.vstack(
        rx.spinner(size="3"),
        rx.text(message, size="2", color="var(--gray-11)"),
        align="center",
        spacing="3",
    )


def page_loader(message: str) -> rx.Component:
    """Fills a page's content area while it waits for something it can't show
    without, like who the user is. role=status announces the message once."""
    return rx.center(_loader(message), role="status", width="100%", min_height="50vh")


def overlay_loader(message: str) -> rx.Component:
    """Covers its nearest position:relative parent, e.g. a report frame that is
    still loading, so the frame isn't just blank."""
    return rx.center(
        _loader(message),
        role="status",
        style={"position": "absolute", "inset": "0", "border_radius": "8px",
               "background": "var(--color-panel-solid)"},
    )


class ReportFrame(Iframe):
    """An iframe with on_load, which Reflex's own doesn't offer: a report
    viewer's loading message stays up until the report has actually loaded."""

    on_load: rx.EventHandler[no_args_event_spec]
