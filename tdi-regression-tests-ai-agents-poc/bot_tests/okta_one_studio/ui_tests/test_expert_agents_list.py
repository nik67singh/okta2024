"""P0: the Expert Agents listing loads.

This is the hourly Dev/UAT canary. It asserts the single most load-bearing thing
about Studio's UI: that an authenticated user can reach the Expert Agents list
and that the list renders.

Run with:
    TEST_ENV=dev pytest bot_tests/okta_one_studio/ui_tests/test_expert_agents_list.py -v -s

    # visible browser
    TEST_ENV=dev PLAYWRIGHT_HEADLESS=0 \\
        pytest bot_tests/okta_one_studio/ui_tests/test_expert_agents_list.py -v -s
"""

from __future__ import annotations

import pytest

from bot_tests.okta_one_studio.pages import ExpertAgentsPage, StudioNav
from bot_tests.okta_one_studio.pages.expert_agents_page import ListingState


@pytest.mark.asyncio
@pytest.mark.ui
@pytest.mark.smoke
@pytest.mark.p0
@pytest.mark.canary
@pytest.mark.studio
async def test_expert_agents_list_loads(authenticated_page, studio_base_url, report_ctx):
    """An authenticated user can open Expert Agents and the list renders.

    Passes when the listing is populated **or** legitimately empty; fails when it
    reports "Unable to load expert agents", when no terminal state is reached, or
    when the nav entry is missing altogether. See the ExpertAgentsPage docstring
    for why empty is a pass: a fresh Dev environment has no agents yet, and
    failing on that would keep the canary red for a non-bug.
    """
    _, page = authenticated_page

    nav = StudioNav(page)
    listing = ExpertAgentsPage(page)

    # 1. Navigate by clicking the nav entry (no hardcoded route — see StudioNav).
    #    StudioNav raises AssertionError with the nav entries it did find, so the
    #    failure explains itself; this only adds the report card before re-raising.
    try:
        await nav.open_expert_agents()
    except AssertionError as exc:
        report_ctx(
            {
                "final_answer": f"Navigation failed at {page.url}\n{exc}",
                "reason": "The 'Expert Agents' nav entry could not be resolved",
            },
            question="Open Studio → Expert Agents",
        )
        raise

    # 2. Wait for the listing to reach a terminal state and snapshot it.
    snapshot = await listing.wait_until_settled()

    # 3. Report what was seen. Recording the resolved URL here is deliberate:
    #    it is how the real Expert Agents route gets discovered from a CI run,
    #    since it cannot be probed from outside (Studio 307s every unauth path).
    #    Healed selectors are reported too: a heal means the nav selector in source
    #    is stale, which passes the test but still needs a human to fix it.
    healed_note = (
        f"\n⚠ AI-healed selectors: {nav.healed_selectors}" if nav.healed_selectors else ""
    )
    report_ctx(
        {
            "final_answer": (
                f"Studio: {studio_base_url}\n"
                f"Resolved URL: {snapshot.url}\n"
                f"State: {snapshot.state.value}\n"
                f"Rows: {snapshot.row_count}\n"
                f"Columns present: {snapshot.columns or 'none'}"
                f"{healed_note}"
            ),
            "reason": (
                f"{snapshot.state.value} — {snapshot.row_count} expert agent(s)"
                if snapshot.ok
                else f"listing did not render ({snapshot.state.value})"
            ),
        },
        question="Open Studio → Expert Agents and confirm the list renders",
    )

    # 4. Assert.
    assert snapshot.state is not ListingState.ERROR, (
        f"Studio reported 'Unable to load expert agents' at {snapshot.url}. "
        "The page was reached and authenticated, so this is a Studio-side "
        "failure loading the expert agent list."
    )
    assert snapshot.state is not ListingState.UNKNOWN, (
        f"The Expert Agents listing never reached a recognisable state at "
        f"{snapshot.url} — no rows, no 'No expert agents' empty state, and no "
        "error banner. The page may have changed shape; check the screenshot on "
        "this test's report card."
    )
    assert snapshot.ok, f"Unexpected listing state: {snapshot.state.value} at {snapshot.url}"

    # When rows exist the table chrome should be there too. Asserted only in the
    # populated case: the empty state legitimately renders no column headers.
    if snapshot.state is ListingState.POPULATED:
        assert snapshot.columns, (
            f"{snapshot.row_count} row(s) rendered at {snapshot.url} but none of the "
            "expected column headers (Expert agent name, Category, Description, "
            "Owner, Status, Last edit time) were found."
        )

    print(
        f"✓ Expert Agents listing OK — state={snapshot.state.value}, "
        f"rows={snapshot.row_count}, url={snapshot.url}",
        flush=True,
    )
