"""Page destinations and compatibility for links shared before URL routing."""

import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import reflex as rx


TABS = ("overview", "onboarding", "dashboard", "metrics", "run-tests", "performance", "reports", "gitops", "accessibility", "access")
ROUTES = {tab: f"/{tab}" for tab in TABS}
# Pages that were renamed or merged: GitHub Actions became GitOps, and the
# Workflows tab's runs and Run button moved into it. Old links still land.
MOVED = {"actions": "gitops", "workflows": "gitops"}


def legacy_destination(url: str) -> str:
    """Keep old root links working without accepting arbitrary redirect targets."""
    parts = urlsplit(url)
    params = parse_qsl(parts.query, keep_blank_values=True)
    tab = dict(params).get("tab", "overview")
    query = urlencode([(key, value) for key, value in params if key != "tab"])
    return urlunsplit(("", "", ROUTES.get(MOVED.get(tab, tab), "/overview"), query, parts.fragment))


def moved_destination(url: str) -> str:
    """/actions?project=x#y (or /workflows) -> /gitops?project=x#y."""
    parts = urlsplit(url)
    old = parts.path.strip("/")
    return urlunsplit(("", "", ROUTES[MOVED.get(old, "gitops")], parts.query, parts.fragment))


def scroll_to_fragment(target: str, sticky_bar: str = ""):
    """Run when a known section mounts, including after authenticated hydration.

    `sticky_bar` is a CSS selector for a bar that pins itself under the header.
    While it is pinned (its height is measured, since it can wrap) the section
    is scrolled clear of it too; where the layout lets it scroll away, it isn't."""
    return rx.call_script(
        "requestAnimationFrame(() => {"
        f"const id = {json.dumps(target)}, selector = {json.dumps(sticky_bar)};"
        "if (window.location.hash !== '#' + id) return;"
        "const el = document.getElementById(id);"
        "if (!el) return;"
        "const bar = selector ? document.querySelector(selector) : null;"
        "if (bar && getComputedStyle(bar).position === 'sticky') {"
        "const margin = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;"
        "window.scrollTo({top: el.getBoundingClientRect().top + window.scrollY - margin - bar.offsetHeight});"
        "} else {"
        "el.scrollIntoView({block: 'start'});"
        "}})"
    )


class NavState(rx.State):
    @rx.event
    def open_from_link(self):
        return rx.redirect(legacy_destination(str(self.router.url)), replace=True)

    @rx.event
    def open_moved(self):
        return rx.redirect(moved_destination(str(self.router.url)), replace=True)
