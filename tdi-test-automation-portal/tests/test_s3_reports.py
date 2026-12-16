"""Tests for s3_reports.get_reports: only the requested range's summaries are
read before it returns, and the rest are read in the background.

S3 is replaced with a fake, so no AWS access is needed.
"""

import io
import threading
from datetime import datetime, timedelta, timezone

import pytest

from tdi_portal import s3_reports

NOW = datetime.now(timezone.utc)


def stamp(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S")


def obj(key: str, days_ago: float) -> dict:
    return {"Key": key, "ETag": f'"{key}"', "LastModified": NOW - timedelta(days=days_ago), "Size": 100}


PASSED = '<div class="num">3</div><div class="lbl">Passed</div><div class="num">0</div><div class="lbl">Failed</div>'


class FakeS3:
    def __init__(self, objects):
        self.objects, self.reads = objects, []
        self.lock = threading.Lock()

    def get_paginator(self, name):
        objects = self.objects

        class Paginator:
            def paginate(self, Bucket):
                return [{"Contents": objects}]

        return Paginator()

    def get_object(self, Bucket, Key, Range):
        with self.lock:
            self.reads.append(Key)
        when = next(o["LastModified"] for o in self.objects if o["Key"] == Key)
        return {"Body": io.BytesIO(PASSED.encode()), "Metadata": {}, "LastModified": when}


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3([
        obj("okta_one/uat/ui_test/r1/new.html", 0.1),
        obj("okta_one/uat/ui_test/r0/older.html", 3),
        obj("okta_one/uat/ui_test/rm1/oldest.html", 20),
        obj("external_cs/dev/smoke_test/r9/only.html", 40),  # a folder whose newest run is old
        obj("terraform/state.json", 0),  # not a report
    ])
    monkeypatch.setattr(s3_reports, "_client", lambda: fake)
    # No background reads in these tests unless one asks for them.
    monkeypatch.setattr(s3_reports, "_start_backfill", lambda: None)
    monkeypatch.setattr(s3_reports, "_summary_cache", {})
    monkeypatch.setattr(s3_reports, "_objects", [])
    monkeypatch.setattr(s3_reports, "_listed_at", 0.0)
    monkeypatch.setattr(s3_reports, "NEWEST_RUNS_PER_FOLDER", 1)
    return fake


def by_key(reports):
    return {r["key"]: r for r in reports}


def test_every_report_is_listed_but_only_the_range_is_read(s3):
    reports, _ = s3_reports.get_reports(stamp(1))
    rs = by_key(reports)
    assert set(rs) == {o["Key"] for o in s3.objects[:4]}
    # The last day, plus each folder's newest run (external_cs's is 40 days old).
    assert sorted(s3.reads) == ["external_cs/dev/smoke_test/r9/only.html", "okta_one/uat/ui_test/r1/new.html"]
    assert rs["okta_one/uat/ui_test/r1/new.html"]["summarized"] and rs["okta_one/uat/ui_test/r1/new.html"]["status"] == "Passed"
    assert not rs["okta_one/uat/ui_test/r0/older.html"]["summarized"]


def test_reports_not_read_yet_still_have_every_field(s3):
    reports, _ = s3_reports.get_reports(stamp(1))
    unread = by_key(reports)["okta_one/uat/ui_test/rm1/oldest.html"]
    for field in ("status", "status_detail", "duration", "duration_s", "score", "failed_tests", "passed_tests",
                  "uploaded", "uploaded_at"):
        assert field in unread
    assert unread["status"] == "" and unread["uploaded_at"] == stamp(20)


# ---- passing cases, for triage auto-clear ----


def test_pytest_html_lists_only_cases_whose_every_run_passed():
    import html
    import json
    blob = html.escape(json.dumps({"tests": {
        "t.py::test_ok": [{"result": "Passed"}],
        "t.py::test_retried": [{"result": "Failed"}, {"result": "Passed"}],
        "t.py::test_skip": [{"result": "Skipped"}],
        "t.py::test_bad": [{"result": "Failed"}],
    }}), quote=True)
    page = (f'<p class="run-count">4 tests took 00:00:05.</p><span class="passed">2 Passed</span>'
            f'<span class="failed">1 Failed</span><div data-jsonblob="{blob}"></div>')
    summary = s3_reports._parse_summary(page)
    assert summary["passed_tests"] == ["test_ok"] and summary["failed_tests"] == ["test_retried", "test_bad"]


def test_card_report_lists_its_pass_cards():
    # The card report's own markup (pytest_card_report.py): a "pass bypass" card isn't a pass.
    card = ('<div class="card {cls}" id="card-{i}"><div class="card-header"><span class="badge {s}">X</span>'
            '<span class="test-name">{name}</span></div><div class="card-body"></div></div>')
    page = ('<div class="num">2</div><div class="lbl">Passed</div><div class="num">1</div><div class="lbl">Failed</div>'
            + card.format(cls="pass", i=0, s="pass", name="test_a[guest]")
            + card.format(cls="fail", i=1, s="fail", name="test_b")
            + card.format(cls="pass bypass", i=2, s="pass", name="test_c")
            + card.format(cls="pass", i=3, s="pass", name="test_d"))
    assert s3_reports._parse_summary(page)["passed_tests"] == ["test_a[guest]", "test_d"]


def test_table_report_lists_its_passed_cards():
    page = ('<td><strong>Passed</strong></td><td>1</td><td><strong>Failed</strong></td><td>0</td>'
            '<div class="test-card test-passed">\n<h3>✅ test_protected_thread_create_requires_auth</h3></div>')
    assert s3_reports._parse_summary(page)["passed_tests"] == ["test_protected_thread_create_requires_auth"]


def test_a_report_that_doesnt_name_its_cases_lists_no_passes():
    page = '<div class="num">4</div><div class="lbl">Passed</div><div class="num">0</div><div class="lbl">Failed</div>'
    assert s3_reports._parse_summary(page)["passed_tests"] == []


def test_a_wider_range_reads_only_whats_missing(s3):
    s3_reports.get_reports(stamp(1))
    s3.reads.clear()
    reports, _ = s3_reports.get_reports(stamp(7))
    assert s3.reads == ["okta_one/uat/ui_test/r0/older.html"]
    assert by_key(reports)["okta_one/uat/ui_test/r0/older.html"]["summarized"]


def test_all_time_reads_everything(s3):
    reports, _ = s3_reports.get_reports("")
    assert all(r["summarized"] for r in reports)


def test_the_listing_is_reused_within_the_ttl(s3, monkeypatch):
    lists = []
    real = s3_reports._list
    monkeypatch.setattr(s3_reports, "_list", lambda: lists.append(1) or real())
    s3_reports.get_reports(stamp(1))
    s3_reports.get_reports(stamp(7))
    assert len(lists) == 1
    s3_reports.get_reports(stamp(1), force=True)
    assert len(lists) == 2


def test_newest_first(s3):
    reports, _ = s3_reports.get_reports("")
    assert [r["uploaded_at"] for r in reports] == sorted((r["uploaded_at"] for r in reports), reverse=True)


def test_background_read_fills_in_the_rest(s3, monkeypatch):
    monkeypatch.setattr(s3_reports, "_backfill_lock", threading.Lock())
    s3_reports.get_reports(stamp(1))
    s3_reports._backfill_lock.acquire()  # stands in for _start_backfill
    s3_reports._backfill()  # runs inline here; releases the lock when done
    assert not s3_reports._backfill_lock.locked()
    s3.reads.clear()
    reports, _ = s3_reports.get_reports("")
    assert s3.reads == [] and all(r["summarized"] for r in reports)


def test_progress_counts_only_the_summaries_read(s3):
    seen = []
    s3_reports.get_reports(stamp(1), progress=lambda done, total: seen.append((done, total)))
    assert seen[0] == (0, 2) and seen[-1] == (2, 2)


def test_run_files_lists_everything_in_the_run_folder(monkeypatch):
    class Lister:
        def get_paginator(self, name):
            class Paginator:
                def paginate(self, Bucket, Prefix):
                    return [{"Contents": [{"Key": Prefix + "test.log"}, {"Key": Prefix + "test_code/bot_tests/t.py"}]}]

            return Paginator()

    monkeypatch.setattr(s3_reports, "_client", lambda: Lister())
    assert s3_reports.run_files("p/e/t/r1") == ["p/e/t/r1/test.log", "p/e/t/r1/test_code/bot_tests/t.py"]


def test_a_cached_range_does_not_wait_for_another_callers_reads(s3, monkeypatch):
    # One caller reading many summaries mustn't hold up one whose range is read.
    import time

    s3_reports.get_reports(stamp(1))  # the 24-hour range is now cached
    started, finished = threading.Event(), {}
    real = s3_reports._summary

    def slow(client, key, etag):
        started.set()
        time.sleep(0.5)
        return real(client, key, etag)

    monkeypatch.setattr(s3_reports, "_summary", slow)
    wide = threading.Thread(target=lambda: s3_reports.get_reports(""))
    wide.start()
    started.wait(2)
    t = time.time()
    s3_reports.get_reports(stamp(1))
    finished["cached"] = time.time() - t
    wide.join()
    assert finished["cached"] < 0.3
