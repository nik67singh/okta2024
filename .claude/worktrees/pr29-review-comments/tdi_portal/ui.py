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
from reflex_base.vars.base import Var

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
