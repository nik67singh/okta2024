"""Top-level tab state, shared by the app shell and any page that links to another tab."""

import reflex as rx


# Every tab the shell renders (tdi_portal.index). A name not listed here is
# ignored, so add new tabs here too.
TABS = ("overview", "onboarding", "dashboard", "workflows", "actions", "accessibility", "access")


class NavState(rx.State):
    # The landing page; any unknown tab also falls back to it in index().
    active_tab: str = "overview"

    @rx.event
    def open_from_link(self):
        """A shared link (?tab=actions&project=…&days=…&branch=…) opens that
        tab, and the GitHub Actions tab applies the rest once it's loaded.
        Unknown values are ignored, so a bad link just opens the default."""
        params = self.router.page.params or {}
        tab = params.get("tab", "")
        if tab in TABS and tab != self.active_tab:
            return NavState.set_active_tab(tab)

    @rx.event
    def set_active_tab(self, tab: str):
        if tab not in TABS:
            return
        self.active_tab = tab
        if tab == "actions":
            # GitHub runs load the first time the tab is opened, not on page
            # load: the Dashboard shouldn't wait on, or spend, GitHub calls.
            # Imported here because pages/ imports this module.
            from tdi_portal.pages.github_actions import ActionsState

            return ActionsState.load_if_needed
        if tab == "accessibility":
            from tdi_portal.pages.accessibility import AxeState

            return AxeState.load_if_needed
