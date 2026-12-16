"""Performance tab: reading Locust runs from S3 (fake client, no AWS) and who
may see which project's runs and reports."""

import asyncio
import io
import json
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from botocore.exceptions import ClientError

from tdi_portal import locust_reports as lr
from tdi_portal.pages import performance
from tdi_portal.pages.performance import PerformanceState

NOW = datetime.now(timezone.utc)


def stamp(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S")


def record(run_id="one-20261021-101530-ab12cd", days_ago=0.1, sent=1000, ok=980, env="uat", stages=None):
    """A results.json as Locust writes it (locustfile.py: run_record)."""
    return {
        "run_id": run_id, "timestamp": (NOW - timedelta(days=days_ago)).isoformat(), "host": "https://one.uat.atko.ai/api",
        "mode": "rps", "environment": env, "total_sent": sent, "total_ok": ok, "total_failures": sent - ok,
        "results": stages if stages is not None else [
            {"duration_sec": 60, "elapsed_sec": 60, "actual_rps": 4.5, "p95_ms": 1200, "ttft_p95_ms": 300},
            {"duration_sec": 120, "elapsed_sec": 120, "actual_rps": 9.6, "p95_ms": 2400, "ttft_p95_ms": 500},
        ],
    }


def obj(run_id, days_ago):
    key = f"{lr.PREFIX}/{run_id}/results.json"
    return {"Key": key, "ETag": f'"{key}"', "LastModified": NOW - timedelta(days=days_ago)}


class FakeS3:
    """Two buckets' worth of objects; a bucket in `broken` raises on list."""

    def __init__(self, data, broken=()):
        self.data, self.broken, self.reads, self.signed = data, set(broken), [], []
        self.lists = []
        self.lock = threading.Lock()

    def get_paginator(self, name):
        outer = self

        class Paginator:
            def paginate(self, Bucket, Prefix):
                with outer.lock:
                    outer.lists.append((Bucket, Prefix))
                if Bucket in outer.broken:
                    raise ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "ListObjectsV2")
                return [{"Contents": [o for o, _ in outer.data.get(Bucket, [])]}]

        return Paginator()

    def get_object(self, Bucket, Key):
        with self.lock:
            self.reads.append((Bucket, Key))
        body = next(rec for o, rec in self.data[Bucket] if o["Key"] == Key)
        return {"Body": io.BytesIO(json.dumps(body).encode())}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        self.signed.append((Params["Bucket"], Params["Key"]))
        return f"https://signed/{Params['Bucket']}/{Params['Key']}"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("TDI_LOCUST_BUCKETS", raising=False)
    lr._run_cache.clear()
    lr._listings.clear()


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3({
        "tdi-test-locust-reports-okta-one": [(obj("one-new", 0.1), record("one-new")), (obj("one-old", 20), record("one-old", 20))],
        "tdi-test-locust-reports-external-cs": [(obj("cs-1", 1), record("cs-1", 1, env="dev"))],
    })
    monkeypatch.setattr(lr, "_client", lambda: fake)
    return fake


@pytest.fixture
def fixed_now(monkeypatch):
    now = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)
    monkeypatch.setitem(globals(), "NOW", now)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)

    monkeypatch.setattr(performance, "datetime", FixedDateTime)
    return now


@pytest.fixture
def range_s3(monkeypatch, fixed_now):
    fake = FakeS3({
        "tdi-test-locust-reports-okta-one": [
            (obj("one-new", 0.1), record("one-new", 0.1)),
            (obj("one-week", 3), record("one-week", 3)),
            (obj("one-old", 20), record("one-old", 20)),
        ],
        "tdi-test-locust-reports-external-cs": [
            (obj("cs-new", 0.2), record("cs-new", 0.2)),
            (obj("cs-week", 6), record("cs-week", 6)),
        ],
    })
    monkeypatch.setattr(lr, "_client", lambda: fake)
    return fake


# ---- reading ----

def test_summarize_reads_locusts_own_fields():
    row = lr.summarize(record(), "okta_one")
    assert row["project"] == "okta_one" and row["env"] == "uat" and row["mode"] == "rps"
    assert row["duration_s"] == 180 and row["peak_rps"] == 9.6 and row["p95_ms"] == 2400 and row["ttft_p95_ms"] == 500
    assert row["total_sent"] == 1000 and row["total_failures"] == 20 and row["success_rate"] == 98.0
    assert row["healthy"] is True


def test_duration_is_how_long_it_ran_not_the_one_shot_placeholder():
    # As in real one-shot runs: planned for a day, finished in 16 s.
    one_shot = record(stages=[{"duration_sec": 86400, "elapsed_sec": 16.4, "actual_rps": 0.4, "p95_ms": 230}])
    assert lr.summarize(one_shot, "okta_one")["duration_s"] == 16


def test_summarize_degraded_below_the_threshold_and_empty_runs():
    assert lr.summarize(record(sent=100, ok=70), "okta_one")["healthy"] is False
    empty = lr.summarize(record(sent=0, ok=0, stages=[]), "okta_one")
    assert empty["healthy"] is False and empty["peak_rps"] == 0 and empty["duration_s"] == 0 and empty["success_rate"] == 0
    assert lr.summarize({"no": "run id"}, "okta_one") is None


def test_get_runs_reads_every_project_and_filters_by_range(s3):
    runs, errors = lr.get_runs(stamp(7))
    assert errors == {}
    assert {(r["project"], r["run_id"]) for r in runs} == {("okta_one", "one-new"), ("external_cs", "cs-1")}
    assert [r["run_id"] for r in runs] == ["one-new", "cs-1"]  # newest first
    everything, _ = lr.get_runs("")
    assert {r["run_id"] for r in everything} == {"one-new", "one-old", "cs-1"}


def test_each_run_is_read_once(s3):
    lr.get_runs("")
    first = list(s3.reads)
    listings = list(s3.lists)
    assert len(first) == 3 and len(listings) == 2
    lr.get_runs("", force=True)
    assert s3.reads == first  # unchanged ETags reuse the JSON even on Refresh
    assert s3.lists == listings * 2  # Refresh still lists both buckets


@pytest.mark.parametrize("days,ids", [(1, ["one-new", "cs-new"]),
                                     (7, ["one-new", "cs-new", "one-week", "cs-week"])])
def test_cold_ranges_list_the_same_buckets_but_read_fewer_bodies_for_one_day(range_s3, days, ids):
    # Each parameter starts with cold caches, and no run is on a date boundary.
    runs, errors = lr.get_runs(stamp(days))
    assert errors == {} and [r["run_id"] for r in runs] == ids
    assert len(range_s3.reads) == len(ids)
    assert range_s3.lists == [(bucket, lr.PREFIX + "/") for bucket in range_s3.data]


def test_widening_reads_only_missing_bodies_and_reuses_the_bucket_listings(range_s3):
    lr.get_runs(stamp(1))
    first_reads, first_lists = list(range_s3.reads), list(range_s3.lists)
    runs, errors = lr.get_runs(stamp(7))
    assert errors == {} and {r["run_id"] for r in runs} == {"one-new", "cs-new", "one-week", "cs-week"}
    assert range_s3.reads[:2] == first_reads and range_s3.lists == first_lists
    assert {key for _, key in range_s3.reads[2:]} == {
        f"{lr.PREFIX}/one-week/results.json", f"{lr.PREFIX}/cs-week/results.json",
    }
    assert len(range_s3.reads) == 4


def test_a_recently_reuploaded_historical_run_is_filtered_by_its_json_timestamp(range_s3):
    historical = obj("reuploaded-old", 0.1)
    range_s3.data["tdi-test-locust-reports-okta-one"].append((historical, record("reuploaded-old", 20)))
    runs, errors = lr.get_runs(stamp(1))
    assert errors == {} and {r["run_id"] for r in runs} == {"one-new", "cs-new"}
    assert ("tdi-test-locust-reports-okta-one", historical["Key"]) in range_s3.reads
    assert len(range_s3.reads) == 3  # LastModified requires reading it; the JSON date excludes it


def test_one_unreadable_bucket_does_not_hide_the_others(s3):
    s3.broken.add("tdi-test-locust-reports-external-cs")
    runs, errors = lr.get_runs("")
    assert set(errors) == {"external_cs"} and {r["project"] for r in runs} == {"okta_one"}


def test_a_corrupt_results_file_is_skipped(s3):
    s3.data["tdi-test-locust-reports-okta-one"][0] = (obj("one-new", 0.1), "not a run record")
    runs, _ = lr.get_runs("")
    assert "one-new" not in {r["run_id"] for r in runs} and len(runs) == 2


def test_bucket_override_from_the_environment(monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_BUCKETS", "okta_one=custom-a, external_cs = custom-b,bad")
    assert lr.buckets() == {"okta_one": "custom-a", "external_cs": "custom-b"}


@pytest.mark.parametrize("run_id, ok", [("one-20261021-101530-ab12cd", True), ("", False), ("a/b", False), ("..", False), ("x" * 200, False)])
def test_run_ids_cannot_leave_their_folder(run_id, ok):
    assert lr.is_run_id(run_id) is ok


# ---- who may see what ----

class FakeUser:
    def __init__(self, email="dev@okta.com", teams=(), admin=False):
        self.email, self.teams, self.admin = email, set(teams), admin
        self.refreshed = 0

    def refresh_grants(self):
        self.refreshed += 1

    def can_see_team(self, team):
        return bool(self.email) and (self.admin or team.key in self.teams)


def runs_for(*projects):
    return [lr.summarize(record(f"{p}-run"), p) for p in projects]


@pytest.fixture
def state(monkeypatch):
    s = PerformanceState(_reflex_internal_init=True)
    s._all_runs = runs_for("okta_one", "external_cs")
    return s


def as_user(state, monkeypatch, user):
    async def get_state(self, cls):
        return user
    monkeypatch.setattr(PerformanceState, "get_state", get_state)


def run(handler, state, *args):
    return asyncio.run(PerformanceState.event_handlers[handler].fn(state, *args))


def scoped(state, monkeypatch, user):
    as_user(state, monkeypatch, user)
    state._rescope(asyncio.run(state._allowed()))
    return state


def test_a_team_member_sees_only_their_teams_runs(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(teams=("external_cs",)))
    assert {r["project"] for r in state._runs} == {"external_cs"}
    assert state.allowed_projects == ["external_cs"] and state.no_access is False


def test_an_admin_sees_every_project(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(admin=True))
    assert {r["project"] for r in state._runs} == {"okta_one", "external_cs"}


def test_signed_out_or_teamless_users_see_nothing(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(email=""))
    assert state._runs == [] and state.no_access is True and state.signed_in is False
    scoped(state, monkeypatch, FakeUser(teams=()))
    assert state._runs == [] and state.no_access is True and state.signed_in is True


def test_filters_and_open_report_reset_when_access_is_revoked(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.project_filter, state.selected_run, state.selected_url = "okta_one", "okta_one-run", "https://signed"
    scoped(state, monkeypatch, FakeUser(teams=("external_cs",)))
    assert state.project_filter == "all" and state.selected_run == "" and state.selected_url == ""


def test_grants_are_re_read_on_every_check(state, monkeypatch):
    user = FakeUser(admin=True)
    scoped(state, monkeypatch, user)
    before = user.refreshed
    asyncio.run(state._allowed())
    assert user.refreshed == before + 1


# ---- opening a report ----

@pytest.fixture
def signing(monkeypatch):
    """The inline preview is the portal-served report now; nothing may sign an S3 URL."""
    signed = []
    monkeypatch.setattr(lr, "report_url", lambda project, run_id: signed.append((project, run_id)) or "https://signed/" + run_id)
    return signed


def test_view_signs_a_link_for_a_project_the_user_may_see(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    state.opening_run = "okta_one-run"
    run("view_report", state, "okta_one-run")
    assert signing == []
    assert state.selected_url == "/reports/performance/okta_one/okta_one-run.html" and state.error == "" and state.opening_run == ""


def test_view_refuses_another_projects_run_and_signs_nothing(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("external_cs",)))
    state.opening_run = "okta_one-run"
    run("view_report", state, "okta_one-run")
    assert signing == [] and state.selected_url == "" and "don't have access" in state.error and state.opening_run == ""


def test_view_refuses_unknown_or_malformed_runs(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(admin=True))
    for bad in ("nope", "../../etc/passwd", ""):
        state.opening_run = bad
        run("view_report", state, bad)
        assert state.selected_url == "" and state.opening_run == ""
    assert signing == []


def test_view_needs_no_s3_call_so_s3_errors_cannot_block_it(state, monkeypatch):
    # S3 is read (and its errors shown) by the portal route when the frame loads.
    as_user(state, monkeypatch, FakeUser(admin=True))

    def boom(project, run_id):
        raise ClientError({"Error": {"Code": "403", "Message": "no"}}, "GetObject")
    monkeypatch.setattr(lr, "report_url", boom)
    state.opening_run = "okta_one-run"
    run("view_report", state, "okta_one-run")
    assert state.opening_run == "" and state.error == ""
    assert state.selected_url == "/reports/performance/okta_one/okta_one-run.html"


# ---- the table ----

def test_rows_are_display_text_newest_first_and_paged_like_dashboard(state, monkeypatch):
    state._all_runs = [lr.summarize(record(f"r{i}", days_ago=i), "okta_one") for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = "all"
    assert state.run_count == 125 and len(state.rows) == 50 and state.page_count == 3
    assert state.page_summary == "Showing 1–50 of 125 reports" and state.page_numbers == [1, 2, 3]
    first = state.rows[0]
    assert first["project_label"] == "Okta One" and first["peak_rps"] == "9.6" and first["p95"] == "2.4s"
    assert first["success"] == "98%" and first["failures"] == "20 of 1,000" and first["duration"] == "3m 0s"
    run("set_page", state, 2)
    assert state.page_summary == "Showing 51–100 of 125 reports"
    assert state.run_count == 125 and len(state.rows) == 50
    run("set_page", state, 3)
    assert [r["run_id"] for r in state.rows] == [f"r{i}" for i in range(100, 125)]
    assert state.page_summary == "Showing 101–125 of 125 reports"
    assert state.run_count == 125 and len(state.rows) == 25
    assert {s["label"]: s["value"] for s in state.stats}["Runs"] == "125"


def test_stats_follow_the_filters(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(admin=True))
    assert {s["label"]: s["value"] for s in state.stats}["Runs"] == "2"
    state.project_filter = "okta_one"
    assert {s["label"]: s["value"] for s in state.stats}["Runs"] == "1"
    state.project_filter = "nothing"
    assert {s["label"]: s["value"] for s in state.stats}["Latest success"] == "—"


def test_each_visible_project_has_a_native_runner_action(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(teams=("external_cs",)))
    assert state.runner_projects == [{"project": "external_cs", "label": "External CS"}]


# ---- fixes from the browser check ----

def test_narrowing_the_range_filters_runs_already_loaded(state, monkeypatch):
    state._all_runs = [lr.summarize(record(f"r{d}", days_ago=d), "okta_one") for d in (0.1, 0.5, 3, 20)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = "all"
    assert state.run_count == 4
    state.days_filter = "7"
    assert state.run_count == 3
    state.days_filter = "1"
    assert [r["run_id"] for r in state.rows] == ["r0.1", "r0.5"]


def test_a_double_click_on_view_opens_the_report_once(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(admin=True))
    run("view_report", state, "okta_one-run")
    opened = state._signed_at
    run("view_report", state, "okta_one-run")
    assert state._signed_at == opened and signing == [] and state.opening_run == ""


def test_an_environment_no_run_has_any_more_falls_back_to_all(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.env_filter = "prod"
    state._rescope(state.allowed_projects)
    assert state.env_filter == "all"


def test_env_resets_when_the_selected_project_has_no_runs_there_in_range(state, monkeypatch):
    # The browser check's case: Okta One still has UAT runs today, External CS's UAT run is older.
    state.days_filter = "7"
    state._all_runs = [lr.summarize(record("one-uat", days_ago=0.1, env="uat"), "okta_one"),
                       lr.summarize(record("cs-uat", days_ago=3, env="uat"), "external_cs"),
                       lr.summarize(record("cs-dev", days_ago=0.2, env="dev"), "external_cs")]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.project_filter, state.env_filter = "external_cs", "uat"
    assert state.env_options == ["all", "dev", "uat"]
    run("set_days_filter", state, "1")
    assert state.env_filter == "all" and state.env_options == ["all", "dev"]
    assert [r["run_id"] for r in state.rows] == ["cs-dev"]


@pytest.mark.parametrize("projects", [(), ("okta_one",)])
def test_configured_projects_stay_selectable_without_recent_runs(state, monkeypatch, projects):
    state._all_runs = runs_for(*projects)
    scoped(state, monkeypatch, FakeUser(admin=True))
    assert state.project_options == ["all", "external_cs", "okta_one"]
    state.project_filter = "external_cs"
    state._rescope(state.allowed_projects)
    assert state.project_filter == "external_cs" and state.run_count == 0 and state.rows == []
    assert state.env_options == ["all"]


def test_project_options_are_scoped_even_when_the_users_project_has_no_runs(state, monkeypatch):
    state._all_runs = runs_for("okta_one")
    scoped(state, monkeypatch, FakeUser(teams=("external_cs",)))
    assert state.project_options == ["all", "external_cs"] and state.no_access is False
    assert state.rows == []


def test_project_options_only_include_currently_configured_locust_projects(state, monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_BUCKETS", "external_cs=custom-cs")
    scoped(state, monkeypatch, FakeUser(admin=True))
    assert state.project_options == ["all", "external_cs"]


@pytest.fixture
def load_context(monkeypatch):
    # The handler normally gets its async context from Reflex's state manager.
    async def enter(self):
        return self

    async def leave(self, *args):
        return False

    monkeypatch.setattr(PerformanceState, "__aenter__", enter)
    monkeypatch.setattr(PerformanceState, "__aexit__", leave)


def test_failed_refresh_preserves_configured_project_options_and_page(state, monkeypatch, load_context):
    def fail(since, force):
        raise RuntimeError("S3 unavailable")

    monkeypatch.setattr(lr, "get_runs", fail)
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(75)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    run("set_page", state, 2)
    run("load", state, True)
    assert state.error == "Couldn't load load-test runs: RuntimeError" and state.loading is False
    assert state.project_options == ["all", "external_cs", "okta_one"] and state.table_page == 2


def test_successful_refresh_resets_the_page(state, monkeypatch, load_context):
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(75)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    run("set_page", state, 2)
    monkeypatch.setattr(lr, "get_runs", lambda since, force: (runs_for("okta_one"), {}))
    run("load", state, True)
    assert state.table_page == 1 and state.page_count == 1 and state.loaded is True
    assert [r["run_id"] for r in state.rows] == ["okta_one-run"]


@pytest.mark.parametrize("count,pages", [(0, 1), (1, 1), (50, 1), (51, 2), (125, 3)])
def test_performance_page_count(state, monkeypatch, count, pages):
    state._all_runs = runs_for("okta_one") * count
    scoped(state, monkeypatch, FakeUser(admin=True))
    assert state.page_count == pages
    if not count:
        assert state.page_summary == "Showing 0–0 of 0 reports"


def test_page_navigation_is_bounded_and_never_fetches_or_signs(state, monkeypatch, signing):
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    calls = []
    monkeypatch.setattr(lr, "get_runs", lambda *args: calls.append(args))
    run("previous_page", state)
    assert state.table_page == 1
    run("next_page", state)
    assert state.table_page == 2
    run("set_page", state, 99)
    run("next_page", state)
    assert state.table_page == 3
    run("previous_page", state)
    assert state.table_page == 2
    run("set_page", state, 0)
    assert state.table_page == 1 and calls == [] and signing == []


@pytest.mark.parametrize("handler,value", [("set_project_filter", "okta_one"), ("set_env_filter", "uat"), ("set_days_filter", "1")])
def test_filter_changes_reset_the_page(state, monkeypatch, handler, value):
    state.days_filter = "7"
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    run("set_page", state, 3)
    run(handler, state, value)
    assert state.table_page == 1


def test_access_changes_reset_the_page(state, monkeypatch):
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(125)] + runs_for("external_cs")
    scoped(state, monkeypatch, FakeUser(admin=True))
    run("set_page", state, 3)
    scoped(state, monkeypatch, FakeUser(teams=("external_cs",)))
    assert state.table_page == 1 and state.page_count == 1
    assert [r["run_id"] for r in state.rows] == ["external_cs-run"]


def test_widening_range_reveals_older_runs_of_the_selected_project(state, monkeypatch, load_context):
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.loaded = True
    state._loaded_since = stamp(1)
    state.project_filter = "external_cs"
    state._all_runs = runs_for("okta_one")
    state._rescope(state.allowed_projects)
    assert state.project_filter == "external_cs" and state.rows == []
    old = lr.summarize(record("cs-old", days_ago=60), "external_cs")
    monkeypatch.setattr(lr, "get_runs", lambda since, force: ([old], {}))
    assert run("set_days_filter", state, "all") is not None
    run("load", state)
    assert state.project_filter == "external_cs" and [r["run_id"] for r in state.rows] == ["cs-old"]


def test_initial_load_defaults_to_all_time_and_includes_old_runs(state, monkeypatch, load_context, fixed_now):
    as_user(state, monkeypatch, FakeUser(admin=True))
    calls = []
    old = lr.summarize(record("older-run", days_ago=60), "okta_one")
    monkeypatch.setattr(lr, "get_runs", lambda since, force: calls.append((since, force)) or ([old], {}))
    assert state.days_filter == "all"
    run("load", state)
    assert calls == [("", False)]
    assert state.loaded and state._loaded_since == ""
    assert [row["run_id"] for row in state.rows] == ["older-run"]


@pytest.mark.parametrize("initial", ["all", "30"])
def test_widening_within_loaded_coverage_does_not_reload(state, monkeypatch, load_context, fixed_now, initial):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = initial
    available = [lr.summarize(record(f"r{d}", days_ago=d), "okta_one") for d in (0.1, 3, 20, 60)]
    calls = []

    def fetch(since, force):
        calls.append((since, force))
        return ([r for r in available if r["started"][:19] >= since], {})

    monkeypatch.setattr(lr, "get_runs", fetch)
    run("load", state)
    loaded_since = state._loaded_since
    assert run("set_days_filter", state, "1") is None
    assert [r["run_id"] for r in state.rows] == ["r0.1"]
    assert run("set_days_filter", state, "7") is None
    assert [r["run_id"] for r in state.rows] == ["r0.1", "r3"]
    assert calls == [(loaded_since, False)] and state._loaded_since == loaded_since
    assert run("load_if_needed", state) is None


@pytest.mark.parametrize("initial,target,ids", [("1", "7", ["r0.1", "r3"]),
                                                ("7", "30", ["r0.1", "r3", "r20"]),
                                                ("30", "all", ["r0.1", "r3", "r20", "r60"])])
def test_widening_beyond_loaded_coverage_requests_the_missing_range(state, monkeypatch, load_context, fixed_now,
                                                                  initial, target, ids):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = initial
    available = [lr.summarize(record(f"r{d}", days_ago=d), "okta_one") for d in (0.1, 3, 20, 60)]
    calls = []

    def fetch(since, force):
        calls.append((since, force))
        return ([r for r in available if r["started"][:19] >= since], {})

    monkeypatch.setattr(lr, "get_runs", fetch)
    run("load", state)
    first_cutoff = state._loaded_since
    run("set_days_filter", state, "1")  # narrowing does not change what the cache covers
    followup = run("set_days_filter", state, target)
    assert followup.handler is PerformanceState.event_handlers["load"]
    assert calls == [(first_cutoff, False)] and state._loaded_since == first_cutoff
    run("load", state)
    assert calls == [(first_cutoff, False), (performance._since(target), False)]
    assert [r["run_id"] for r in state.rows] == ids
    assert state._loaded_since == performance._since(target)


@pytest.mark.parametrize("remaining,pages", [(0, 1), (25, 1), (75, 2)])
def test_cached_revisit_clamps_a_stale_last_page_when_runs_age_out(state, monkeypatch, fixed_now, remaining, pages):
    state._all_runs = [lr.summarize(record(f"r{i}", days_ago=0.1 if i < remaining else 0.95), "okta_one")
                       for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.loaded, state._loaded_since = True, ""
    run("set_page", state, 3)
    assert state.table_page == 3
    calls = []
    monkeypatch.setattr(lr, "get_runs", lambda *args: calls.append(args))
    # On a later visit, the rolling 24-hour cutoff has advanced past the older rows.
    monkeypatch.setattr(performance, "_since", lambda days: stamp(0.9))
    assert run("load_if_needed", state) is None
    assert state.table_page == pages and state.page_count == pages and calls == []
    assert state.run_count == remaining and {s["label"]: s["value"] for s in state.stats}["Runs"] == str(remaining)
    first = (pages - 1) * 50 + 1 if remaining else 0
    assert state.page_summary == f"Showing {first}–{remaining} of {remaining} reports"
    assert len(state.rows) == (remaining - (pages - 1) * 50)


@pytest.mark.parametrize("stale_page,expected", [(3, 2), (5, 2)])
def test_previous_steps_from_the_page_shown_when_runs_aged_out_under_it(state, monkeypatch, fixed_now, stale_page, expected):
    state._all_runs = [lr.summarize(record(f"r{i}", days_ago=0.1 if i < 75 else 0.95), "okta_one")
                       for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.loaded, state._loaded_since = True, ""
    state.table_page = stale_page  # what the open tab shows while the rolling 24 hours moves on
    state._clean()
    monkeypatch.setattr(performance, "_since", lambda days: stamp(0.9))
    run("previous_page", state)
    # One step back from the page the user saw, kept inside the 75 runs that are left.
    assert state.table_page == expected and state.page_count == 2
    assert state.page_summary == "Showing 51–75 of 75 reports"


def test_a_range_change_after_a_partial_load_asks_again_instead_of_trusting_its_coverage(
        state, monkeypatch, load_context, range_s3):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state._all_runs = []
    state.days_filter = "all"
    range_s3.broken.add("tdi-test-locust-reports-external-cs")
    run("load", state)
    assert state.loaded and state._loaded_since == "" and "External CS" in state.error
    assert {r["project"] for r in state._runs} == {"okta_one"}

    range_s3.broken.clear()  # the bucket is back, but the cached rows still miss its runs
    for value in ["1", "7"]:
        assert run("set_days_filter", state, value) is not None
        run("load", state)
        assert state.error == ""
    assert {r["run_id"] for r in state._runs} == {"one-new", "one-week", "cs-new", "cs-week"}
    # A complete load is trusted again: narrowing and re-widening within it don't fetch.
    assert run("set_days_filter", state, "1") is None
    assert run("set_days_filter", state, "7") is None


@pytest.mark.parametrize("page", [1, 2, 3])
def test_cached_revisit_preserves_a_still_valid_page_without_fetching(state, monkeypatch, fixed_now, page):
    state._all_runs = [lr.summarize(record(f"r{i}"), "okta_one") for i in range(125)]
    scoped(state, monkeypatch, FakeUser(admin=True))
    state.loaded, state._loaded_since = True, ""
    run("set_page", state, page)
    calls = []
    monkeypatch.setattr(lr, "get_runs", lambda *args: calls.append(args))
    assert run("load_if_needed", state) is None
    assert state.table_page == page and state.page_count == 3 and calls == []
    assert state.run_count == 125 and {s["label"]: s["value"] for s in state.stats}["Runs"] == "125"


# ---- routing and PR #35 regressions ----

@pytest.mark.parametrize("force", [False, True])
def test_failed_s3_reads_are_retried_with_the_same_etag(s3, monkeypatch, force):
    original = s3.get_object
    attempts = []
    key = lr.report_key("one-new").replace("report.html", "results.json")

    def read(Bucket, Key):
        if Key == key:
            attempts.append(Key)
            if len(attempts) == 1:
                raise ClientError({"Error": {"Code": "SlowDown", "Message": "retry"}}, "GetObject")
        return original(Bucket=Bucket, Key=Key)

    monkeypatch.setattr(s3, "get_object", read)
    first, _ = lr.get_runs("")
    assert "one-new" not in {r["run_id"] for r in first}
    assert not any(cache_key[0].endswith(key) for cache_key in lr._run_cache)
    second, _ = lr.get_runs("", force=force)
    assert "one-new" in {r["run_id"] for r in second}
    lr.get_runs("", force=True)
    assert len(attempts) == 2  # the successful read, unlike the failure, is cached


def test_cached_page_entry_picks_up_new_grants_without_refetching(state, monkeypatch):
    user = FakeUser()
    scoped(state, monkeypatch, user)
    state.loaded, state._loaded_since = True, ""
    assert state.no_access
    user.teams.add("okta_one")
    before = user.refreshed
    assert run("load_if_needed", state) is None
    assert user.refreshed == before + 1
    assert state.no_access is False
    assert [r["project"] for r in state.rows] == ["okta_one"]
    assert state.project_options == ["all", "okta_one"]


def test_cached_page_entry_drops_revoked_reports_and_links(state, monkeypatch, signing):
    user = FakeUser(teams=("okta_one",))
    scoped(state, monkeypatch, user)
    state.loaded, state._loaded_since = True, ""
    run("view_report", state, "okta_one-run")
    assert state.selected_link == "/reports/performance/okta_one/okta_one-run.html"
    user.teams.clear()
    assert run("load_if_needed", state) is None
    assert state.no_access and state.rows == []
    assert state.selected_run == state.selected_url == state.selected_link == ""


def test_preview_and_shared_link_are_the_portal_served_report(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    run("view_report", state, "okta_one-run")
    assert state.selected_url == state.selected_link == "/reports/performance/okta_one/okta_one-run.html"
    assert signing == []
    PerformanceState.event_handlers["close_report"].fn(state)
    assert state.selected_url == state.selected_link == ""


def test_the_report_viewer_shows_a_loader_until_the_report_has_loaded(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    run("view_report", state, "okta_one-run")
    assert state.viewer_loading is True
    PerformanceState.event_handlers["viewer_loaded"].fn(state)   # the frame's on_load
    assert state.viewer_loading is False
    # A run's link never changes: View again (past the double-click window) keeps
    # the same src, the frame doesn't reload, so no loader that would never go.
    state._signed_at -= performance.DOUBLE_CLICK_SECONDS + 1
    run("view_report", state, "okta_one-run")
    assert state.viewer_loading is False
    # Closed and opened again, the frame mounts afresh and loads again.
    PerformanceState.event_handlers["close_report"].fn(state)
    run("view_report", state, "okta_one-run")
    assert state.viewer_loading is True


@pytest.mark.parametrize("initial,days,failed,refetch", [("7", "all", False, True), ("7", "7", False, False),
                                                        ("7", "1", False, False), ("7", "all", True, False),
                                                        ("1", "7", False, True)])
def test_range_changes_during_fetch_are_reconciled(state, monkeypatch, load_context, fixed_now,
                                                   initial, days, failed, refetch):
    state.days_filter = initial
    scoped(state, monkeypatch, FakeUser(admin=True))
    if initial == "1":
        state.loaded, state._loaded_since = True, stamp(1)  # Refresh of an already loaded 24-hour range
    entered, release = threading.Event(), threading.Event()
    cutoffs = []
    old = lr.summarize(record("older", days_ago=60), "okta_one")
    week = lr.summarize(record("this-week", days_ago=3), "okta_one")

    def fetch(since, force):
        cutoffs.append(since)
        if len(cutoffs) == 1:
            entered.set()
            assert release.wait(5), "test did not release fetch"
            if failed:
                raise RuntimeError("S3 unavailable")
        return ([r for r in runs_for("okta_one") + [week, old] if r["started"][:19] >= since], {})

    monkeypatch.setattr(lr, "get_runs", fetch)

    async def exercise():
        loading = asyncio.create_task(PerformanceState.event_handlers["load"].fn(state))
        try:
            assert await asyncio.to_thread(entered.wait, 3), "fetch did not start"
            assert state.loading
            assert await PerformanceState.event_handlers["set_days_filter"].fn(state, days) is None
        finally:
            release.set()
        followup = await loading
        if refetch:
            assert followup.handler is PerformanceState.event_handlers["load"]
            await PerformanceState.event_handlers["load"].fn(state, False)
        else:
            assert followup is None

    asyncio.run(exercise())
    assert len(cutoffs) == (2 if refetch else 1)
    assert cutoffs[0] == performance._since(initial)
    if refetch:
        assert cutoffs[1] == performance._since(days) and state._loaded_since == cutoffs[1]
        assert "this-week" in {r["run_id"] for r in state.rows}
        assert ("older" in {r["run_id"] for r in state.rows}) is (days == "all")
    assert state.loading is False


@pytest.mark.parametrize("phase", ["access", "fetch", "publish"])
def test_cancelled_initial_load_can_retry_on_next_visit(state, monkeypatch, load_context, phase):
    as_user(state, monkeypatch, FakeUser(admin=True))
    before = list(state._all_runs)
    monkeypatch.setattr(lr, "get_runs", lambda since, force: (runs_for("okta_one"), {}))

    async def exercise():
        entered = asyncio.Event()
        original_allowed = PerformanceState._allowed
        access_calls = 0

        async def pending_access(self):
            nonlocal access_calls
            access_calls += 1
            if phase == "access" or access_calls == 2:
                entered.set()
                await asyncio.Future()
            return await original_allowed(self)

        def pending_fetch(*args):
            entered.set()
            return asyncio.Future()

        with monkeypatch.context() as patch:
            if phase in ("access", "publish"):
                patch.setattr(PerformanceState, "_allowed", pending_access)
            else:
                patch.setattr(asyncio.get_running_loop(), "run_in_executor", pending_fetch)
            loading = asyncio.create_task(PerformanceState.event_handlers["load"].fn(state))
            await asyncio.wait_for(entered.wait(), timeout=2)
            if phase == "access":
                # Access is checked before the tab is marked busy, so nothing is held yet.
                assert not state.loading
            else:
                assert state.loading
                # A duplicate caller must not clear the real owner's loading flag.
                assert await PerformanceState.event_handlers["load"].fn(state) is None
                assert state.loading
            loading.cancel()
            with pytest.raises(asyncio.CancelledError):
                await loading

        assert not state.loading and not state.loaded and not state.loaded_at
        assert state._all_runs == before and not state.error
        retry = await PerformanceState.event_handlers["load_if_needed"].fn(state)
        assert retry.handler is PerformanceState.event_handlers["load"]
        await PerformanceState.event_handlers["load"].fn(state)
        assert state.loaded and not state.loading
        assert [r["run_id"] for r in state.rows] == ["okta_one-run"]

    asyncio.run(exercise())


@pytest.mark.parametrize("run_id", [".", "a\\b", "run\n", "run\x00"])
def test_report_routes_reject_unsafe_run_segments(run_id):
    assert not lr.is_run_id(run_id)


def test_performance_link_encodes_a_run_without_changing_its_identity():
    assert lr.report_link("okta_one", "run +#?") == "/reports/performance/okta_one/run%20%2B%23%3F.html"


# ---- PR #35 second review: reading, health, and access on every interaction ----

def test_s3_read_errors_are_reported_for_the_project_not_shown_as_empty_history(s3, monkeypatch):
    original = s3.get_object

    def read(Bucket, Key):
        if Bucket == "tdi-test-locust-reports-okta-one":
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "GetObject")
        return original(Bucket=Bucket, Key=Key)

    monkeypatch.setattr(s3, "get_object", read)
    runs, errors = lr.get_runs("")
    assert set(errors) == {"okta_one"}  # reported, so the page can say so
    assert {r["run_id"] for r in runs} == {"cs-1"}  # the other project still loads


def test_a_results_file_that_is_not_json_is_still_skipped(s3, monkeypatch):
    original = s3.get_object

    def read(Bucket, Key):
        if Key.endswith("one-new/results.json"):
            return {"Body": io.BytesIO(b'{"run_id": "one-new", "total_sent": ')}  # half-written
        return original(Bucket=Bucket, Key=Key)

    monkeypatch.setattr(s3, "get_object", read)
    runs, errors = lr.get_runs("")
    assert errors == {} and {r["run_id"] for r in runs} == {"one-old", "cs-1"}


@pytest.mark.parametrize("sent,ok,healthy", [(2500, 1999, False), (2500, 2000, True), (100, 80, True), (1000, 799, False)])
def test_health_compares_the_unrounded_success_rate(sent, ok, healthy):
    row = lr.summarize(record(sent=sent, ok=ok), "okta_one")
    assert row["healthy"] is healthy
    if (sent, ok) == (2500, 1999):
        assert row["success_rate"] == 80.0  # displayed rounded, yet 79.96% is below the threshold


@pytest.mark.parametrize("bad", [{"total_sent": "bad"}, {"results": 42}, {"total_failures": [1]},
                                 {"total_sent": float("inf")}, {"results": [{"p95_ms": "slow"}]}])
def test_one_record_with_malformed_fields_does_not_hide_the_valid_runs(s3, bad):
    corrupt = {**record("corrupt", 0.2), **bad}
    s3.data["tdi-test-locust-reports-okta-one"].append((obj("corrupt", 0.2), corrupt))
    for force in (False, True):  # the corrupt record is cached; Refresh must cope with it too
        runs, errors = lr.get_runs("", force=force)
        assert errors == {} and {r["run_id"] for r in runs} == {"one-new", "one-old", "cs-1"}


def test_access_check_failure_does_not_leave_the_tab_busy(state, monkeypatch, load_context):
    user = FakeUser(admin=True)
    real_refresh, database_down = user.refresh_grants, [True]

    def refresh():
        if database_down[0]:
            raise RuntimeError("database unavailable")
        real_refresh()

    user.refresh_grants = refresh
    as_user(state, monkeypatch, user)
    fetched = []
    monkeypatch.setattr(lr, "get_runs", lambda since, force: fetched.append(since) or (runs_for("okta_one"), {}))
    run("load", state)
    assert state.loading is False and state.loaded is False and fetched == []
    assert state.error == "Couldn't check your access: RuntimeError"
    database_down[0] = False
    run("load", state, True)  # Refresh works again once the database recovers
    assert state.loaded and not state.loading and state.error == ""


@pytest.mark.parametrize("handler,args", [("next_page", ()), ("previous_page", ()), ("set_page", (2,)),
                                          ("set_project_filter", ("external_cs",)), ("set_env_filter", ("uat",)),
                                          ("set_days_filter", ("all",))])
def test_paging_and_filtering_apply_grants_removed_while_the_tab_is_open(state, monkeypatch, handler, args):
    state._all_runs = ([lr.summarize(record(f"cs{i}"), "external_cs") for i in range(60)]
                       + [lr.summarize(record(f"one{i}"), "okta_one") for i in range(60)])
    user = FakeUser(teams=("okta_one", "external_cs"))
    scoped(state, monkeypatch, user)
    run("set_page", state, 2)
    user.teams.discard("external_cs")  # an admin removes the team; this tab never reloaded
    run(handler, state, *args)
    assert state.allowed_projects == ["okta_one"] and state.project_filter != "external_cs"
    assert {r["project"] for r in state._runs} == {"okta_one"}
    assert {r["project"] for r in state.rows} == {"okta_one"}


def test_a_later_view_click_renews_an_expired_preview(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(admin=True))
    run("view_report", state, "okta_one-run")
    state._signed_at = time.time() - 3600  # paged away or left the tab; the S3 link has since expired
    run("view_report", state, "okta_one-run")
    assert signing == []
    assert state.selected_url == "/reports/performance/okta_one/okta_one-run.html" and state.opening_run == ""


# ---- PR #36 review: revisits after a cancelled widening, and an expired preview ----

def test_revisit_reloads_when_the_range_reaches_further_back_than_the_data(state, monkeypatch, load_context):
    """The follow-up load for a widened range can be cancelled by navigating away;
    `loaded` is still true then, so the entry check must compare the cutoffs."""
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = "1"
    cutoffs = []
    monkeypatch.setattr(lr, "get_runs", lambda since, force: cutoffs.append(since) or (runs_for("okta_one"), {}))
    run("load", state)
    assert state.loaded and state._loaded_since != "" and cutoffs == [state._loaded_since]
    assert run("load_if_needed", state) is None  # same range as the data: nothing to fetch
    state.days_filter = "all"  # widened, but the follow-up load never ran
    retry = run("load_if_needed", state)
    assert retry is not None and retry.handler is PerformanceState.event_handlers["load"]
    run("load", state)
    assert cutoffs[-1] == "" and state._loaded_since == ""
    assert run("load_if_needed", state) is None  # all time is covered now


def test_a_failed_load_does_not_claim_a_wider_range_was_read(state, monkeypatch, load_context):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.days_filter = "1"
    monkeypatch.setattr(lr, "get_runs", lambda since, force: (runs_for("okta_one"), {}))
    run("load", state)
    narrow = state._loaded_since
    state.days_filter = "all"

    def fail(since, force):
        raise RuntimeError("S3 unavailable")
    monkeypatch.setattr(lr, "get_runs", fail)
    run("load", state)
    assert state._loaded_since == narrow  # still describes the data actually held
    assert run("load_if_needed", state).handler is PerformanceState.event_handlers["load"]


@pytest.mark.parametrize("age,closed", [(10, False), (lr.URL_EXPIRY_SECONDS - 30, True), (lr.URL_EXPIRY_SECONDS + 600, True)])
def test_returning_to_a_stale_preview_closes_it_and_view_signs_a_new_one(state, monkeypatch, signing, age, closed):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.loaded = True
    state._loaded_since = ""
    run("view_report", state, "okta_one-run")
    state._signed_at = time.time() - age  # the user left the tab, then came back
    assert run("load_if_needed", state) is None
    assert (state.selected_url == "") is closed
    assert (state.selected_run == "") is closed and (state.selected_link == "") is closed
    if closed:
        run("view_report", state, "okta_one-run")
        assert signing == [] and state.selected_url


# ---- a report's "View in History" link: /performance/?run=<id> ----

def linked(state, monkeypatch, run_id):
    class Url:
        query_parameters = {"run": run_id}

    class Router:
        url = Url()
    monkeypatch.setattr(PerformanceState, "router", property(lambda self: Router()))


def test_history_link_opens_that_runs_row_and_report(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("okta_one",)))
    state.loaded, state.project_filter = True, "external_cs"
    linked(state, monkeypatch, "okta_one-run")
    events = run("open_linked_run", state)
    assert state.project_filter == "all" and state.opening_run == "okta_one-run"
    assert events[0].handler is PerformanceState.event_handlers["view_report"]
    run("view_report", state, "okta_one-run")
    assert state.selected_run == "okta_one-run" and signing == []


def test_history_link_widens_the_range_and_finds_the_page(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(admin=True))
    old = lr.summarize(record("okta_one-old", days_ago=40), "okta_one")
    state._all_runs = [lr.summarize(record(f"okta_one-{i}", days_ago=0.01 * i), "okta_one") for i in range(60)] + [old]
    state.loaded, state.days_filter = True, "7"
    linked(state, monkeypatch, "okta_one-old")
    run("open_linked_run", state)
    assert state.days_filter == "all" and state.table_page == 2


def test_history_link_for_another_teams_run_reveals_nothing(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(teams=("external_cs",)))
    state.loaded = True
    linked(state, monkeypatch, "okta_one-run")
    assert run("open_linked_run", state) is None
    assert "isn't in your history" in state.error and state.selected_run == "" and signing == []


def test_history_link_waits_for_the_load_and_opens_once(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(admin=True))
    linked(state, monkeypatch, "okta_one-run")
    retry = run("open_linked_run", state)
    assert retry is PerformanceState.event_handlers["retry_linked_run"]
    state.loaded = True
    assert run("open_linked_run", state) is not None
    assert run("open_linked_run", state) is None  # already opened: a re-render doesn't reopen it


def test_page_without_a_run_link_does_nothing(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.loaded = True
    linked(state, monkeypatch, "")
    assert run("open_linked_run", state) is None and state.selected_run == ""


def test_each_row_has_a_logs_link_built_from_the_server_copy(state, monkeypatch):
    scoped(state, monkeypatch, FakeUser(admin=True))
    links = {row["run_id"]: row["logs_link"] for row in state.rows}
    assert links["okta_one-run"] == "/reports/performance/okta_one/okta_one-run/logs"


# ---- Copilot review: ?run= lookup order and retry ----

def test_history_link_to_a_run_older_than_the_loaded_range_loads_everything_first(state, monkeypatch, signing):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state._all_runs = [lr.summarize(record("okta_one-new", days_ago=1), "okta_one")]  # last 7 days only
    state.loaded, state._loaded_since, state.days_filter = True, "2026-10-21T00:00:00", "7"
    linked(state, monkeypatch, "okta_one-old")
    events = run("open_linked_run", state)
    # Not "unavailable": it widens the range, loads it, and looks again afterwards.
    assert state.error == "" and state.days_filter == "all" and state._linked_run == ""
    assert [getattr(e, "handler", e) for e in events] == [PerformanceState.event_handlers["load"],
                                                           PerformanceState.event_handlers["retry_linked_run"]]
    # The load brings the older run in; the second look finds it and opens it.
    state._all_runs.append(lr.summarize(record("okta_one-old", days_ago=40), "okta_one"))
    state._loaded_since = ""
    events = run("open_linked_run", state, True)
    assert state._linked_run == "okta_one-old" and state.opening_run == "okta_one-old"
    assert events[0].handler is PerformanceState.event_handlers["view_report"]


def test_history_link_widens_only_once_then_reports_unavailable(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.loaded, state._loaded_since = True, "2026-10-21T00:00:00"
    linked(state, monkeypatch, "okta_one-missing")
    run("open_linked_run", state)
    assert state._linked_widened == "okta_one-missing"
    state._loaded_since = ""  # now everything is loaded and the run still isn't there
    assert run("open_linked_run", state, True) is None
    assert "isn't in your history" in state.error and state._linked_run == "okta_one-missing"


def test_history_link_stops_waiting_when_the_history_never_loads(state, monkeypatch):
    as_user(state, monkeypatch, FakeUser(admin=True))
    state.loaded, state.error = False, "Couldn't load load-test runs: RuntimeError"
    linked(state, monkeypatch, "okta_one-run")
    assert run("open_linked_run", state, True) is None        # no second wait queued
    assert state.error.startswith("Couldn't load")             # the page's own error is kept
    first = run("open_linked_run", state)                       # a cold visit waits exactly once
    assert first is PerformanceState.event_handlers["retry_linked_run"]


def test_retry_hands_back_to_open_linked_run_as_the_final_wait(state, monkeypatch):
    async def fast_sleep(_):
        return None
    monkeypatch.setattr("asyncio.sleep", fast_sleep)

    async def enter(self):
        return self

    async def leave(self, *args):
        return False
    monkeypatch.setattr(PerformanceState, "__aenter__", enter)
    monkeypatch.setattr(PerformanceState, "__aexit__", leave)
    state.loaded, state.loading = False, False
    result = asyncio.run(PerformanceState.event_handlers["retry_linked_run"].fn(state))
    # Idle and still not loaded after the grace period: it hands over, marked as already waited.
    assert result.handler is PerformanceState.event_handlers["open_linked_run"]
    assert result.args[0][1]._var_value is True
