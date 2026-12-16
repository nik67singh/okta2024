"""The Expert Agents listing page.

Every string below was read off the translation bundle Studio ships in its own
``/signin`` HTML payload (``studio.expertAgents.*``), so the states this page
object recognises are the ones the app actually renders:

  loading  "Loading expert agents"
  empty    title "No expert agents"  /  description "No expert agents to display"
  error    title "Unable to load expert agents"
  columns  Expert agent name | Category | Description | Owner | Status | Last edit time

Distinguishing *empty* from *error* is the point of this page object. A freshly
provisioned Dev environment legitimately has no expert agents, so treating an
empty list as failure would leave the canary permanently red for a non-bug;
whereas "Unable to load expert agents" is a genuine regression. Only the latter
should page anyone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from playwright.async_api import Page

# Rendered strings (from studio.expertAgents.* in the shipped i18n bundle).
_LOADING_TEXT = "Loading expert agents"
_EMPTY_TITLE = "No expert agents"
_ERROR_TITLE = "Unable to load expert agents"

# The listing paginates. Verified on Dev: the heading renders "Expert agents (67)"
# and the footer "1-10 of 67 rows"; clicking "Next page" advances to "11-20 of 67".
# Both are parsed so the two independently-reported totals can be cross-checked.
_HEADING_TOTAL_RE = re.compile(r"Expert agents?\s*\(\s*([\d,]+)\s*\)", re.IGNORECASE)
_RANGE_RE = re.compile(r"([\d,]+)\s*[-–]\s*([\d,]+)\s+of\s+([\d,]+)\s+rows?", re.IGNORECASE)

# Pagination controls, located by aria-label (verified on Dev and UAT). Note they
# are disabled via `aria-disabled="true"` rather than the `disabled` attribute, so
# Playwright's is_enabled() reports them as enabled and clicking one hangs until
# timeout — _next_page_enabled() below reads aria-disabled explicitly instead.
_NEXT_PAGE_LABEL = "Next page"

# Matched as substrings, deliberately. Verified against Dev and UAT: each header's
# textContent carries a trailing sort-indicator character (e.g. "Expert agent name0")
# and the rendering upper-cases them via CSS, so the DOM text is neither an exact
# nor a case-stable match for these labels. Keep this substring-based — switching to
# exact matching silently drops every column.
_EXPECTED_COLUMNS = [
    "Expert agent name",
    "Category",
    "Description",
    "Owner",
    "Status",
    "Last edit time",
]

class ListingState(str, Enum):
    """The terminal states the listing can settle into."""

    POPULATED = "populated"  # table rendered with >= 1 row
    EMPTY = "empty"          # legitimate "No expert agents" empty state
    ERROR = "error"          # "Unable to load expert agents"
    UNKNOWN = "unknown"      # none of the above matched — treated as a failure


@dataclass
class ListingSnapshot:
    """What the listing looked like once it stopped loading."""

    state: ListingState
    row_count: int
    columns: list[str]
    url: str

    @property
    def ok(self) -> bool:
        """True when the listing rendered — populated or legitimately empty."""
        return self.state in (ListingState.POPULATED, ListingState.EMPTY)


@dataclass
class AgentRow:
    """One expert agent as rendered in the listing."""

    name: str
    status: str = ""
    description: str = ""
    category: str = ""
    owner: str = ""
    last_edit_time: str = ""


@dataclass
class AgentInventory:
    """Every expert agent gathered by walking the listing's pages.

    ``reported_total`` is what the UI itself claims (from the "(67)" heading and
    the "1-10 of 67 rows" footer, which are cross-checked against each other);
    ``rows`` is what was actually collected. Comparing the two is the point:
    a mismatch means the UI is under-rendering its own data.
    """

    rows: list[AgentRow] = field(default_factory=list)
    reported_total: int | None = None
    pages_visited: int = 0
    page_ranges: list[str] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        return [r.name for r in self.rows]

    @property
    def duplicate_names(self) -> list[str]:
        """Names appearing more than once — a paging bug re-serving a page."""
        seen, dupes = set(), []
        for name in self.names:
            if name in seen and name not in dupes:
                dupes.append(name)
            seen.add(name)
        return dupes

    @property
    def blank_names(self) -> int:
        return sum(1 for r in self.rows if not r.name.strip())


class ExpertAgentsPage:
    """Reads the state of Studio's Expert Agents listing."""

    def __init__(self, page: Page):
        self.page = page

    async def wait_until_settled(self, timeout_ms: int = 45_000) -> ListingSnapshot:
        """Wait for the listing to reach a terminal state, then snapshot it.

        "Settled" means the loading indicator is gone AND one of the terminal
        states is on screen. Waiting only for the spinner to disappear would race
        the table's first paint and misreport an empty list.
        """
        await self._wait_for_loading_to_clear(timeout_ms)

        # Check error first: an error state is unambiguous, and on a partially
        # rendered page the table shell can be present alongside it.
        if await self._has_text(_ERROR_TITLE):
            return await self._snapshot(ListingState.ERROR, row_count=0)

        row_count = await self.row_count()
        if row_count > 0:
            return await self._snapshot(ListingState.POPULATED, row_count=row_count)

        if await self._has_text(_EMPTY_TITLE):
            return await self._snapshot(ListingState.EMPTY, row_count=0)

        return await self._snapshot(ListingState.UNKNOWN, row_count=0)

    async def _wait_for_loading_to_clear(self, timeout_ms: int) -> None:
        """Best-effort wait for the "Loading expert agents" indicator to go away.

        If it never appears (fast render, or cached data) this is a no-op — the
        absence of a spinner is not itself a failure.
        """
        loading = self.page.get_by_text(_LOADING_TEXT, exact=False)
        try:
            if await loading.count() > 0:
                await loading.first.wait_for(state="hidden", timeout=timeout_ms)
        except Exception:
            pass  # spinner never rendered, or vanished between count and wait

        # Give the terminal state a chance to paint: wait for whichever of the
        # three outcomes lands first rather than sleeping a fixed amount.
        try:
            await self.page.wait_for_function(
                """([errorTitle, emptyTitle]) => {
                    const body = document.body ? document.body.innerText : '';
                    if (body.includes(errorTitle) || body.includes(emptyTitle)) return true;
                    return document.querySelectorAll('table tbody tr, [role="row"]').length > 0;
                }""",
                arg=[_ERROR_TITLE, _EMPTY_TITLE],
                timeout=timeout_ms,
            )
        except Exception:
            pass  # fall through: _snapshot records UNKNOWN and the test fails loudly

    async def row_count(self) -> int:
        """Number of expert-agent rows currently rendered.

        This is the *visible page* of rows, not the total: the listing paginates
        (UAT shows "1-10 of 32 rows" by default), so expect 10 on a populated
        environment. The canary only needs "at least one row rendered", so the
        page size is not something to assert on.
        """
        body_rows = self.page.locator("table tbody tr")
        count = await body_rows.count()
        if count:
            return count

        # Fall back to ARIA grid semantics, minus the header row, for a listing
        # that isn't a literal <table>.
        aria_rows = await self.page.locator('[role="row"]').count()
        return max(aria_rows - 1, 0) if aria_rows else 0

    # ── Totals the UI reports about itself ────────────────────────────────────

    async def reported_total(self) -> int | None:
        """How many agents the UI says exist, or None if it does not say.

        Studio states the total twice — in the heading ("Expert agents (67)") and
        in the footer ("1-10 of 67 rows"). Both are read; if they disagree the
        footer wins, because it is the one tied to the rows being paged through.
        Their disagreement is itself worth knowing, so it is logged.
        """
        body = await self.page.locator("body").inner_text()

        heading_total = None
        if m := _HEADING_TOTAL_RE.search(body):
            heading_total = int(m.group(1).replace(",", ""))

        range_total = None
        if m := _RANGE_RE.search(body):
            range_total = int(m.group(3).replace(",", ""))

        if (
            heading_total is not None
            and range_total is not None
            and heading_total != range_total
        ):
            print(
                f"  [expert-agents] heading total ({heading_total}) disagrees with "
                f"footer total ({range_total}); using the footer",
                flush=True,
            )

        return range_total if range_total is not None else heading_total

    async def current_range_text(self) -> str:
        """The footer's "1-10 of 67 rows" string, or "" when absent."""
        body = await self.page.locator("body").inner_text()
        m = _RANGE_RE.search(body)
        return m.group(0) if m else ""

    # ── Reading rows, and walking every page ──────────────────────────────────

    async def visible_rows(self) -> list[AgentRow]:
        """Every agent row on the page currently shown.

        The name cell holds a link, so the name is read from that anchor (reading
        the ``<td>`` text instead yields "" — verified on Dev). Remaining cells are
        positional; column order is read from the header rather than assumed,
        because Dev and UAT render Status and Description in different positions.
        """
        order = await self._column_order()
        rows: list[AgentRow] = []

        row_loc = self.page.locator("table tbody tr")
        for i in range(await row_loc.count()):
            row = row_loc.nth(i)
            cells = row.locator("td")
            values: list[str] = []
            for c in range(await cells.count()):
                values.append((await cells.nth(c).inner_text()).strip())

            def cell_for(label: str) -> str:
                idx = order.get(label)
                return values[idx] if idx is not None and idx < len(values) else ""

            # Prefer the anchor for the name; fall back to the cell text.
            name_link = row.locator("td:first-child a")
            name = (
                (await name_link.first.inner_text()).strip()
                if await name_link.count()
                else cell_for("Expert agent name") or (values[0] if values else "")
            )

            rows.append(
                AgentRow(
                    name=name,
                    status=cell_for("Status"),
                    description=cell_for("Description"),
                    category=cell_for("Category"),
                    owner=cell_for("Owner"),
                    last_edit_time=cell_for("Last edit time"),
                )
            )
        return rows

    async def _column_order(self) -> dict[str, int]:
        """Map each expected column label to its rendered index.

        Column order is not stable across environments, so it is read rather than
        assumed. Matching is substring+case-insensitive for the reason given at
        _EXPECTED_COLUMNS: header text carries a trailing sort-indicator character.
        """
        order: dict[str, int] = {}
        headers = self.page.locator("table thead th")
        for i in range(await headers.count()):
            text = ((await headers.nth(i).text_content()) or "").strip().lower()
            for label in _EXPECTED_COLUMNS:
                if label not in order and label.lower() in text:
                    order[label] = i
                    break
        return order

    async def collect_all_agents(
        self, max_pages: int = 50, settle_timeout_ms: int = 30_000
    ) -> AgentInventory:
        """Walk every page of the listing and gather all agents.

        Advances with the "Next page" control until it reports ``aria-disabled``,
        which is how this UI marks the last page (it does *not* set the ``disabled``
        attribute, so Playwright considers the button enabled and clicking it would
        hang — hence the explicit aria check).

        ``max_pages`` is a guard against a paging bug looping forever; hitting it
        is reported via ``pages_visited`` so a test can tell "finished" from
        "gave up".
        """
        inventory = AgentInventory(reported_total=await self.reported_total())

        for _ in range(max_pages):
            if range_text := await self.current_range_text():
                inventory.page_ranges.append(range_text)

            inventory.rows.extend(await self.visible_rows())
            inventory.pages_visited += 1

            if not await self._next_page_enabled():
                break

            previous_range = await self.current_range_text()
            await self.page.get_by_role("button", name=_NEXT_PAGE_LABEL).first.click()
            await self._wait_for_page_change(previous_range, settle_timeout_ms)

        return inventory

    async def _next_page_enabled(self) -> bool:
        """Whether "Next page" can still advance.

        Reads ``aria-disabled`` rather than using is_enabled(): this UI disables
        the control with the ARIA attribute only, so is_enabled() returns True on
        the final page and the click would spin until timeout.
        """
        button = self.page.get_by_role("button", name=_NEXT_PAGE_LABEL)
        if not await button.count():
            return False
        target = button.first
        if (await target.get_attribute("aria-disabled")) == "true":
            return False
        if await target.get_attribute("disabled") is not None:
            return False
        return await target.is_visible()

    async def _wait_for_page_change(self, previous_range: str, timeout_ms: int) -> None:
        """Wait for the next page's rows to replace the current ones.

        Waits for the footer range text to change (e.g. "1-10 of 67" → "11-20 of
        67") rather than sleeping, so this neither races the re-render nor pads
        every page transition with a fixed delay. Falls back to networkidle where
        no range text is rendered.
        """
        if previous_range:
            try:
                await self.page.wait_for_function(
                    """(prev) => {
                        const body = document.body ? document.body.innerText : '';
                        const m = body.match(/[\\d,]+\\s*[-\\u2013]\\s*[\\d,]+\\s+of\\s+[\\d,]+\\s+rows?/i);
                        return m ? m[0] !== prev : false;
                    }""",
                    arg=previous_range,
                    timeout=timeout_ms,
                )
                return
            except Exception:
                pass
        try:
            await self.page.wait_for_load_state("networkidle", timeout=timeout_ms)
        except Exception:
            pass

    async def visible_columns(self) -> list[str]:
        """Which of the expected column headers are actually on screen."""
        present: list[str] = []
        for column in _EXPECTED_COLUMNS:
            if await self._has_text(column):
                present.append(column)
        return present

    async def _has_text(self, text: str) -> bool:
        try:
            return await self.page.get_by_text(text, exact=False).count() > 0
        except Exception:
            return False

    async def _snapshot(self, state: ListingState, row_count: int) -> ListingSnapshot:
        return ListingSnapshot(
            state=state,
            row_count=row_count,
            columns=await self.visible_columns(),
            url=self.page.url,
        )
