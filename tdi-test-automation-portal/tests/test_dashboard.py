"""Tests for the Dashboard tab's state: pagination, the Tests dropdown and the default range.

The state is built directly, with made-up reports, so no S3 access or running
server is needed.
"""

import pytest

from tdi_portal.pages.dashboard import ALL, TABLE_PAGE_SIZE, ReportsState, _cutoff, _page_window


def report(project="okta_one", env="uat", test="ui_test", days_ago=0):
    # Only the fields the state reads; values that don't matter here are blank.
    return {
        "project": project,
        "env": env,
        "test": test,
        "uploaded_at": _cutoff(days_ago),
        "status": "Passed",
        "status_detail": "",
        "duration_s": 1,
        "score": -1,
        "failed_tests": [],
        "key": f"{project}/{env}/{test}/run/report.html",
        "link": "",
        "uploaded": "",
    }


@pytest.fixture
def state():
    return ReportsState(_reflex_internal_init=True)


# ---- pagination ----


@pytest.mark.parametrize(
    "page, page_count, expected",
    [
        (1, 1, [1]),
        (1, 3, [1, 2, 3]),
        (4, 7, [1, 2, 3, 4, 5, 6, 7]),
        (1, 23, [1, 2, 3, 0, 23]),
        # A gap of one page shows the page (2) instead of "…".
        (5, 23, [1, 2, 3, 4, 5, 6, 7, 0, 23]),
        (12, 23, [1, 0, 10, 11, 12, 13, 14, 0, 23]),
        (23, 23, [1, 0, 21, 22, 23]),
    ],
)
def test_page_window(page, page_count, expected):
    # 0 stands for skipped pages, shown as "…".
    assert _page_window(page, page_count) == expected


def test_page_size_is_50():
    assert TABLE_PAGE_SIZE == 50


@pytest.mark.parametrize("count, pages", [(0, 1), (1, 1), (50, 1), (51, 2), (125, 3)])
def test_page_count(state, count, pages):
    state._reports = [report()] * count
    assert state.page_count == pages


def test_first_page_shows_50_reports(state):
    state._reports = [report()] * 125
    assert len(state.table_reports) == 50
    assert state.page_summary == "Showing 1–50 of 125 reports"


def test_last_page_shows_the_remainder(state):
    state._reports = [report()] * 125
    state.set_page(3)
    assert len(state.table_reports) == 25
    assert state.page_summary == "Showing 101–125 of 125 reports"


def test_next_and_previous_stop_at_the_ends(state):
    state._reports = [report()] * 125
    state.previous_page()
    assert state.table_page == 1
    state.next_page()
    state.next_page()
    state.next_page()
    assert state.table_page == 3
    state.previous_page()
    assert state.table_page == 2


@pytest.mark.parametrize("requested, expected", [(0, 1), (2, 2), (99, 3)])
def test_set_page_keeps_within_range(state, requested, expected):
    state._reports = [report()] * 125
    state.set_page(requested)
    assert state.table_page == expected


@pytest.mark.parametrize(
    "change_filter",
    [
        lambda s: s.set_project_filter("okta_one"),
        lambda s: s.set_env_filter("uat"),
        lambda s: s.set_test_filter("ui_test"),
        lambda s: s.set_days_filter("30"),
    ],
    ids=["project", "env", "test", "days"],
)
def test_changing_a_filter_goes_back_to_page_1(state, change_filter):
    state._reports = [report()] * 250
    state.set_page(3)
    change_filter(state)
    assert state.table_page == 1


# ---- dynamic Tests dropdown ----


def test_tests_dropdown_only_offers_tests_with_reports(state):
    state._reports = [report("okta_one", test="ui_test"), report("external_cs", test="integration_test")]
    assert state.tests == [ALL, "integration_test", "ui_test"]


def test_tests_dropdown_follows_the_selected_project_and_env(state):
    state._reports = [
        report("okta_one", "uat", "ui_test"),
        report("okta_one", "dev", "smoke_test"),
        report("external_cs", "uat", "security_test"),
    ]
    state.set_project_filter("okta_one")
    assert state.tests == [ALL, "smoke_test", "ui_test"]
    state.set_env_filter("uat")
    assert state.tests == [ALL, "ui_test"]


def test_tests_dropdown_counts_reports_outside_the_date_range(state):
    # A test that ran 60 days ago is still offered; the charts just show empty.
    state._reports = [report("okta_one", "uat", "smoke_test", days_ago=60)]
    state.set_project_filter("okta_one")
    assert "smoke_test" in state.tests


@pytest.mark.parametrize(
    "change_filter",
    [lambda s: s.set_project_filter("external_cs"), lambda s: s.set_env_filter("dev")],
    ids=["project", "env"],
)
def test_changing_project_or_env_resets_the_test(state, change_filter):
    state._reports = [report("okta_one"), report("external_cs")]
    state.set_test_filter("ui_test")
    change_filter(state)
    assert state.test_filter == ALL


def test_changing_project_resets_the_env(state):
    state._reports = [report("okta_one"), report("external_cs")]
    state.set_env_filter("uat")
    state.set_project_filter("external_cs")
    assert state.env_filter == ALL


def test_not_configured_message_is_gone():
    assert "not_configured" not in ReportsState.computed_vars


# ---- default range and loading ----


def test_page_opens_on_the_last_24_hours(state):
    assert state.days_filter == "1"


def test_widening_the_range_loads_the_older_summaries(state):
    state._reports = [report()]
    state.loaded = True
    state._summarized_since = _cutoff(2)  # a 24-hour load also reads the 24 hours before it
    assert state.set_days_filter("7") is not None


def test_narrowing_the_range_needs_no_load(state):
    state._reports = [report()]
    state.loaded = True
    state._summarized_since = _cutoff(14)  # a 7-day load
    assert state.set_days_filter("1") is None


def test_no_extra_load_while_one_is_running(state):
    # load_reports checks the range again when it finishes.
    state.loaded, state.loading = True, True
    state._summarized_since = _cutoff(2)
    assert state.set_days_filter("30") is None


def test_no_load_before_the_first_one_finishes(state):
    assert state.loaded is False
    assert state.set_days_filter("30") is None
