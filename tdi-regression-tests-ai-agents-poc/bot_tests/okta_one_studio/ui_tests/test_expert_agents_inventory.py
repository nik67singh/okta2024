"""Verify every expert agent the UI claims to have is actually rendered.

Where test_expert_agents_list.py asks the cheap canary question ("does the list
load at all?"), this asks the thorough one: walk **every page** of the listing and
check the agents that come back against the total the UI reports about itself
("Expert agents (67)" / "1-10 of 67 rows").

That self-reported total is what makes this a real assertion rather than a
tautology. The page count and the row count come from different parts of the UI,
so if paging drops, duplicates, or blanks a row, the two disagree and this fails —
whereas simply counting whatever rows appeared could never notice.

Markers: ``smoke`` (so okta-one-studio-smoke.yml picks it up) and ``regression``.
Deliberately NOT ``canary`` — it pages through the whole listing (67 agents ≈ 7 pages
on Dev), which is too slow and too chatty for the hourly gate.

Run with:
    TEST_ENV=dev pytest bot_tests/okta_one_studio/ui_tests/test_expert_agents_inventory.py -v -s

    # watch it page through
    TEST_ENV=dev PLAYWRIGHT_HEADLESS=0 \\
        pytest bot_tests/okta_one_studio/ui_tests/test_expert_agents_inventory.py -v -s
"""

from __future__ import annotations

import pytest

from bot_tests.okta_one_studio.pages import ExpertAgentsPage, StudioNav
from bot_tests.okta_one_studio.pages.expert_agents_page import ListingState


@pytest.mark.asyncio
@pytest.mark.ui
@pytest.mark.smoke
@pytest.mark.regression
@pytest.mark.studio
async def test_all_expert_agents_are_listed(authenticated_page, studio_base_url, report_ctx):
    """Every expert agent the UI reports is present and well-formed on screen.

    Asserts, in order of what each would tell you:
      1. the listing loaded (not the error state);
      2. the collected agent count equals the total the UI reports;
      3. no row rendered with a blank name;
      4. no agent appears twice (a paging bug re-serving a page);
      5. every row carries a status.

    Skips rather than fails when the environment has no agents at all — an empty
    Studio is a valid state, and there is then nothing to verify. The canary test
    is what watches for the list breaking.
    """
    _, page = authenticated_page
    nav, listing = StudioNav(page), ExpertAgentsPage(page)

    # 1. Reach the listing and confirm it rendered.
    await nav.open_expert_agents()
    snapshot = await listing.wait_until_settled()

    assert snapshot.state is not ListingState.ERROR, (
        f"Studio reported 'Unable to load expert agents' at {snapshot.url} — "
        "cannot verify the inventory against a listing that failed to load."
    )

    if snapshot.state is ListingState.EMPTY:
        report_ctx(
            {
                "final_answer": f"Studio: {studio_base_url}\nListing is empty.",
                "reason": "no expert agents exist in this environment",
            },
            question="Are all expert agents listed in the UI?",
        )
        pytest.skip(
            f"No expert agents exist at {snapshot.url} — nothing to verify. "
            "This is a valid state, not a failure."
        )

    # 2. Walk every page.
    inventory = await listing.collect_all_agents()
    collected = len(inventory.rows)

    # Report before asserting, so the card shows the full picture even on failure.
    preview = ", ".join(inventory.names[:10])
    if collected > 10:
        preview += f", … (+{collected - 10} more)"

    report_ctx(
        {
            "final_answer": (
                f"Studio: {studio_base_url}\n"
                f"Resolved URL: {snapshot.url}\n"
                f"UI-reported total: {inventory.reported_total}\n"
                f"Agents collected:  {collected}\n"
                f"Pages visited:     {inventory.pages_visited}\n"
                f"Page ranges:       {inventory.page_ranges}\n"
                f"Blank names:       {inventory.blank_names}\n"
                f"Duplicates:        {inventory.duplicate_names or 'none'}\n\n"
                f"Agents: {preview}"
            ),
            "reason": (
                f"{collected} agent(s) across {inventory.pages_visited} page(s)"
                + (
                    f"; UI reports {inventory.reported_total}"
                    if inventory.reported_total is not None
                    else "; UI reports no total"
                )
            ),
        },
        question="Are all expert agents listed in the UI?",
    )

    assert collected > 0, (
        f"The listing reported state '{snapshot.state.value}' but no agent rows "
        f"could be read at {snapshot.url}."
    )

    # 3. Collected count must match what the UI says it has. This is the assertion
    #    that actually catches a paging defect; the checks after it explain *how*
    #    a mismatch happened.
    if inventory.reported_total is not None:
        assert collected == inventory.reported_total, (
            f"Studio reports {inventory.reported_total} expert agents but only "
            f"{collected} were rendered across {inventory.pages_visited} page(s) "
            f"({inventory.page_ranges}).\n"
            f"Missing: {inventory.reported_total - collected} agent(s). "
            "Either the listing is dropping rows while paging, or it stopped "
            "advancing before the last page."
        )
    else:
        # No total on screen means the strongest check is unavailable. Say so
        # loudly rather than passing a weaker test silently.
        print(
            "  ⚠ The UI reported no total ('Expert agents (N)' / 'N of M rows' "
            "both absent) — count verification was skipped; the integrity checks "
            "below still ran.",
            flush=True,
        )

    # 4. Integrity of what was collected.
    assert inventory.blank_names == 0, (
        f"{inventory.blank_names} of {collected} agent row(s) rendered with an "
        f"empty name at {snapshot.url} — the name cell failed to render."
    )
    assert not inventory.duplicate_names, (
        f"These agents appear more than once: {inventory.duplicate_names}. "
        "The listing most likely re-served a page while advancing."
    )

    missing_status = [r.name for r in inventory.rows if not r.status.strip()]
    assert not missing_status, (
        f"{len(missing_status)} agent(s) rendered without a status: "
        f"{missing_status[:10]}"
    )

    print(
        f"✓ All {collected} expert agents listed "
        f"(UI total: {inventory.reported_total}, pages: {inventory.pages_visited})",
        flush=True,
    )
