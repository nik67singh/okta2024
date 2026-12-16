"""Studio left-hand navigation.

The nav labels below were read off the translation bundle Studio ships in its
own ``/signin`` HTML payload (``studio.nav``), so they match what the app
actually renders rather than being guessed:

    Dashboard | Data | Expert Agents | Observability | Test | TEST UDP RAG
    Toolkit   | Tools | UDP Data

Navigation is done by *clicking the nav link*, not by visiting a URL. Studio's
middleware 307-redirects every unauthenticated path to ``/signin?returnTo=<path>``
— including paths that do not exist — so a hardcoded route cannot be verified from
outside, and a wrong guess would look identical to a working one until it silently
broke. Clicking the nav also exercises the journey a real user takes.

Verified against Dev and UAT: clicking "Expert Agents" lands on
``/expert-agents``. That is recorded here for orientation only — the click is
still what the tests use, so a future route change does not break them.

Locators resolve through this suite's own self-healing helper
(``bot_tests.okta_one_studio.self_healing.resolve_locator``), the same logic
okta_one's ``login_page.py`` uses: it tries a cached AI-healed selector, then the
candidate list below, and only then asks Bedrock to propose one. Healed selectors
land in this suite's own cache file (see ``_CACHE_PATH``) rather than okta_one's,
so a heal here is reviewable on its own and cannot be shadowed by a same-named
key from another suite.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from playwright.async_api import Locator, Page

from bot_tests.okta_one_studio.self_healing import LocatorResolutionError, resolve_locator

# Studio keeps its own healed-selector cache. Checked into git on purpose (same
# rationale as okta_one's): a healed entry showing up in a PR diff is a prompt to
# fix the real selector in source, not a permanent substitute for it.
_CACHE_PATH = Path(__file__).parent / "selector_cache.json"

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "studio"

_EXPERT_AGENTS_LABEL = "Expert Agents"


class StudioNav:
    """Clicks entries in Studio's primary navigation."""

    def __init__(self, page: Page):
        self.page = page
        # Populated when a selector had to be AI-healed; tests surface this on the
        # report card so a silent heal doesn't pass unnoticed.
        self.healed_selectors: List[Dict] = []

    async def open_expert_agents(self, timeout_ms: int = 30_000) -> str:
        """Click the "Expert Agents" nav entry; return the resulting URL.

        Raises AssertionError naming what was tried if the entry cannot be
        resolved even after healing — on a canary, "the nav item is gone" is
        itself a real failure that deserves a clear message, not a skip.
        """
        return await self._click_nav(_EXPERT_AGENTS_LABEL, timeout_ms=timeout_ms)

    async def _click_nav(self, label: str, timeout_ms: int) -> str:
        try:
            target = await self._resolve_nav(label, timeout_ms)
        except LocatorResolutionError as exc:
            nav_labels = await self.visible_nav_labels()
            raise AssertionError(
                f"Could not resolve the {label!r} entry in Studio's navigation at "
                f"{self.page.url}, even after AI healing.\n"
                f"Nav entries actually present: {nav_labels}\n"
                f"Underlying error: {exc}"
            ) from exc

        url_before = self.page.url
        await target.click()

        # Studio is a Next.js client-side router, so no navigation event fires and
        # no document load happens. Waiting on networkidle alone is NOT enough: if
        # the network is already quiet, it returns instantly — before the router has
        # pushed the new URL — and page.url still reads the old route. Wait for the
        # URL itself to change instead.
        #
        # Tolerates a timeout rather than failing: clicking the nav entry for the
        # page you are already on legitimately leaves the URL unchanged. The caller
        # then waits for the listing's own terminal state, which is the real check.
        try:
            await self.page.wait_for_function(
                "(before) => window.location.href !== before",
                arg=url_before,
                timeout=timeout_ms,
            )
        except Exception:
            pass

        try:
            await self.page.wait_for_load_state("networkidle", timeout=timeout_ms)
        except Exception:
            pass  # long-polling can keep the network busy indefinitely

        print(f"  [studio-nav] clicked {label!r} → {self.page.url}", flush=True)
        return self.page.url

    async def _resolve_nav(self, label: str, timeout_ms: int) -> Locator:
        """Resolve a nav entry to a clickable locator, self-healing if needed.

        The candidate list is the same chain that was here before healing was
        wired in — role-based first (how the app is meant to be navigable), then
        DOM/text fallbacks. `resolve_locator` waits for visibility per candidate,
        so the per-candidate budget is kept short: five candidates each waiting
        the full timeout would otherwise stack up to minutes before healing is
        even attempted.
        """
        per_candidate_ms = max(timeout_ms // 5, 2_000)
        return await resolve_locator(
            self.page,
            key=f"studio.nav.{label.lower().replace(' ', '_')}",
            candidates=[
                f'role=link[name="{label}"]',
                f'role=button[name="{label}"]',
                f'nav a:has-text("{label}")',
                f'a:has-text("{label}")',
                f'text="{label}"',
            ],
            description=(
                f"the {label!r} entry in the Okta One Studio left-hand navigation "
                f"sidebar (nav labels: Dashboard, Data, Expert Agents, Observability, "
                f"Test, Toolkit, Tools, UDP Data)"
            ),
            screenshot_dir=_SCREENSHOT_DIR,
            healed_selectors=self.healed_selectors,
            timeout_ms=per_candidate_ms,
            cache_path=_CACHE_PATH,
        )

    async def visible_nav_labels(self) -> list[str]:
        """Every nav link's text — used to report what *was* present when a
        lookup fails, so a failure says what the nav looked like instead of
        just that one item was missing."""
        labels: list[str] = []
        links = self.page.locator("nav a, nav button")
        for i in range(min(await links.count(), 25)):
            text = (await links.nth(i).inner_text()).strip()
            if text:
                labels.append(text)
        return labels
