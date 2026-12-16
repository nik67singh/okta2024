"""Dashboard tab: S3 test reports, run trends and the embedded report viewer.

ReportsState holds the reports and filters; everything below it is the UI that
reads from it. S3 access lives in s3_reports.py.
"""

import asyncio
import functools
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import reflex as rx
from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import db, failure_analysis, jira, s3_reports
from tdi_portal.auth import UserState
from tdi_portal.roles import all_teams, known_projects, team_for_project
from tdi_portal.ui import (  # PANEL re-exported
    COMPACT, GRAD_TEXT, HERO, HERO_BADGE, HERO_BTN, NARROW_900, PANEL, WIDE_901, WIDE_1024, ReportFrame, focus_ring,
    overlay_loader, scale_vars, wide_page,
)

ALL = "all"

# (value, label) for the "Last x days" dropdown. Radix select values can't be
# empty strings, hence the "all" sentinel here and in the other dropdowns.
DAY_OPTIONS = [
    ("1", "Last 24 hours"),
    ("7", "Last 7 days"),
    ("14", "Last 14 days"),
    ("30", "Last 30 days"),
    (ALL, "All time"),
]

# Categorical series colours from the TestForge mockup; readable in light and dark mode.
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]


DEFAULT_DAYS = "1"


def _cutoff(days_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S")


def _since(days_filter: str) -> str:
    # Start of a "Last x days" range ("" = all time). The stats tiles compare
    # with the window of the same length just before it, so that is read too.
    return "" if days_filter == ALL else _cutoff(2 * int(days_filter))


def _in_scope(report: dict, project: str, env: str, test: str) -> bool:
    return project in (ALL, report["project"]) and env in (ALL, report["env"]) and test in (ALL, report["test"])


def _pretty(name: str) -> str:
    return name.replace("_", " ")


# Display names for the standard test folders ({project}/{env}/{test}/...).
# Any other folder (e.g. integration_test) is shown with spaces for underscores.
TEST_LABELS = {
    "pr_gate_test": "GitOps Deployment",
    "smoke_test": "Smoke",
    "ui_test": "UI",
    "security_test": "Security",
    "openevals_test": "Openevals",
}


def _test_label(name: str) -> str:
    return TEST_LABELS.get(name, _pretty(name))


# A triage clears itself once its test case passes in this many runs in a row
# after it was set (newest runs of its project/env/test), so a case that comes
# back weeks later for a new reason shows Not triaged again. One with a linked
# JIRA ticket stays until someone clears it.
TRIAGE_CLEAR_AFTER_PASSES = 3


def _stale_triage(triage: dict[str, dict], reports: list[dict]) -> list[str]:
    """Keys ("project/env/test/case") of triage records whose case passed in its
    TRIAGE_CLEAR_AFTER_PASSES newest runs since the record was set.

    A run is one {project}/{env}/{test}/{run}/ folder. The case failed in it if
    any of its reports lists it as failing, and passed only if a report lists it
    as passing (s3_reports' passed_tests). Not being listed as failing isn't a
    pass: the case may have been skipped, deselected or not run. A run that
    can't tell is skipped: the case isn't listed either way, a summary isn't read
    yet, or a failed report names no cases (e.g. a card report whose names are
    further in than the summary) with no other report in the run naming them.
    reports are newest first, as s3_reports returns them.
    """
    runs: dict[str, dict] = {}  # run folder -> {"folder", "at", "failed", "passed", "unnamed", "unread"}
    for r in reports:
        run = runs.setdefault(r["key"].rsplit("/", 1)[0], {
            "folder": "/".join((r["project"], r["env"], r["test"])), "at": r["uploaded_at"],
            "failed": set(), "passed": set(), "unnamed": False, "unread": False})
        run["at"] = max(run["at"], r["uploaded_at"])
        run["unread"] |= not r.get("summarized", True)
        run["failed"].update(r["failed_tests"])
        run["passed"].update(r.get("passed_tests", []))
        if r["status"] == "Failed" and not r["failed_tests"]:
            run["unnamed"] = True
    by_folder: dict[str, list[dict]] = {}
    for run in sorted(runs.values(), key=lambda x: x["at"], reverse=True):
        by_folder.setdefault(run["folder"], []).append(run)

    stale = []
    for key, t in triage.items():
        if t.get("jira_key") or "set_at_utc" not in t:
            continue
        # Split on the three structural slashes only: a case name may have its own
        # ("test_request[/login]").
        project, env, test, case = key.split("/", 3)
        outcomes = []
        for run in by_folder.get("/".join((project, env, test)), []):
            if run["at"] <= t["set_at_utc"] or len(outcomes) == TRIAGE_CLEAR_AFTER_PASSES:
                break
            if case in run["failed"]:
                outcomes.append(False)
            elif case in run["passed"] and not run["unread"] and not (run["unnamed"] and not run["failed"]):
                outcomes.append(True)
        if len(outcomes) == TRIAGE_CLEAR_AFTER_PASSES and all(outcomes):
            stale.append(key)
    return stale


def _absolute(link: str) -> str:
    """A report link a person outside the portal can open. Report links are
    root-relative ("/reports/ci/..."); the container is told its public origin
    in REFLEX_API_URL (terraform/ecs.tf), which Reflex also uses for its
    WebSocket. Left as it is when no origin is set (local runs)."""
    origin = os.environ.get("REFLEX_API_URL", "").rstrip("/")
    return origin + link if origin and link.startswith("/") else link


# What a failure needs, set per test case (db.Triage.kind). Product bugs are
# what get a JIRA ticket; a test fix goes to the team that owns the test.
TRIAGE_LABELS = {"product_bug": "Product bug", "test_fix": "Test fix", "flaky": "Flaky"}


# Display names for the project folders; any other project is shown with spaces for underscores.
PROJECT_LABELS = {
    "external_cs": "External CS",
    "okta_one": "Okta One",
    "okta_one_studio": "Okta One Studio",
    "okta_one_udp": "Okta One UDP",
}


def _project_label(name: str) -> str:
    return PROJECT_LABELS.get(name, _pretty(name))


def _dashboard_scope(reports: list[dict], project: str, env: str, days: str) -> tuple[str, str, str]:
    """Resolve the onboarding Dashboard link after its report dataset is loaded.

    Fall back to all envs and widen to the smallest range containing the latest
    report when needed, with a notice explaining any change.
    """
    if not reports:
        return env, days, ""
    mine = [r for r in reports if r["project"] == project]
    if not mine:
        return ALL, days, f"No reports for {_project_label(project)} yet."
    notes = []
    if env != ALL and not any(r["env"] == env for r in mine):
        notes.append(f"No {env.upper()} reports for {_project_label(project)}, so showing all envs.")
        env = ALL
    scoped = [r for r in mine if env in (ALL, r["env"])]
    latest = max(r["uploaded_at"] for r in scoped)
    if days != ALL and latest < _cutoff(int(days)):
        widened = next((v for v, _ in DAY_OPTIONS if v != ALL and latest >= _cutoff(int(v))), ALL)
        label = dict(DAY_OPTIONS)[widened].lower()
        notes.append(f"Its latest report is older than the current range, so showing {label}.")
        days = widened
    return env, days, " ".join(notes)


# Each project's colour, the same one the Overview and GitHub Actions tabs use.
PROJECT_COLORS = {"okta_one": "blue", "okta_one_studio": "violet", "okta_one_udp": "teal", "external_cs": "pink"}


def _failed_label(r: dict) -> str:
    """How many of a failed run's tests failed ("1 of 1 tests failed"). Reports
    without counts (axe, unrecognised) give their own summary instead."""
    passed, failed = r.get("passed", -1), r.get("failed", -1)
    if passed >= 0 and failed >= 0:
        return f"{failed} of {passed + failed} tests failed"
    return r.get("status_detail", "") or "Failed"


def _row_facts(project: str, env: str, test: str, result: str, when: str) -> dict[str, str]:
    """A failure row's details as separate fields, each shown as its own chip."""
    return {
        "project_label": _project_label(project),
        "project_color": PROJECT_COLORS.get(project, "gray"),
        "env_label": env.upper(),
        "test_label": _test_label(test),
        "result": result,
        "when": when,
    }


def _analysis_project(item_id: str) -> str:
    # "case:<project>/…", "runcase:<project>/…::<name>" or "run:<project>/…".
    return item_id.partition(":")[2].split("/", 1)[0]


def _pass_rate(reports: list[dict]) -> float | None:
    # By report, not by test case: each report counts once. Scored (eval) and
    # unrecognised reports have no pass/fail, so they are left out.
    judged = [r for r in reports if r["status"] in ("Passed", "Failed")]
    if not judged:
        return None
    return 100 * sum(r["status"] == "Passed" for r in judged) / len(judged)


def _avg_duration(reports: list[dict]) -> float | None:
    durations = [r["duration_s"] for r in reports if r["duration_s"] >= 0]
    return sum(durations) / len(durations) if durations else None


def _delta(now, before, fmt, higher_is_better: bool | None) -> tuple[str, str]:
    """Text and tone ("good"/"bad"/"flat") for a stat tile's change line."""
    if now is None or before is None:
        return "no prior data", "flat"
    diff = now - before
    if diff == 0:
        return "■ no change", "flat"
    arrow = "▲" if diff > 0 else "▼"
    if higher_is_better is None:
        tone = "flat"
    else:
        tone = "good" if (diff > 0) == higher_is_better else "bad"
    return f"{arrow} {fmt(abs(diff))}", tone


def _bucket_keys(days_filter: str, reports: list[dict]) -> list[str]:
    """Every hour (Last 24 hours) or day in the selected window, oldest first,
    including ones with no reports, so count sparklines show the quiet days as 0."""
    now = datetime.now(timezone.utc)
    if days_filter == "1":
        # 25 clock hours, not 24: the filter starts at now - 24h, which falls
        # inside the clock hour 24 hours ago (at 07:32 it starts at yesterday
        # 07:32), so that partial hour needs a bucket too.
        return [(now - timedelta(hours=h)).strftime("%Y-%m-%dT%H") for h in range(24, -1, -1)]
    if days_filter == ALL:
        if not reports:
            return []
        first = datetime.fromisoformat(min(r["uploaded_at"] for r in reports)[:10]).replace(tzinfo=timezone.utc)
        days = (now - first).days
    else:
        days = int(days_filter)
    return [(now - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(days, -1, -1)]


def _bucketed(reports: list[dict], keys: list[str]) -> list[list[dict]]:
    buckets: dict[str, list[dict]] = {k: [] for k in keys}
    width = len(keys[0]) if keys else 10
    for r in reports:
        if (k := r["uploaded_at"][:width]) in buckets:
            buckets[k].append(r)
    return [buckets[k] for k in keys]


def _bucket_label(key: str) -> str:
    if "T" in key:
        # Day prefix keeps yesterday's partial first hour distinct from the
        # current hour, which has the same "HH:00".
        return datetime.strptime(key, "%Y-%m-%dT%H").strftime("%a %H:00")
    return datetime.fromisoformat(key).strftime("%a %d")


def _spark(values: list) -> str:
    """SVG path for a banner stat's background sparkline: a smooth line over
    each hour (24 hours) or day, in a 120x40 box. "" with fewer than 2 points."""
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return ""
    width, height, pad = 120, 40, 4
    lo, hi = min(vals), max(vals)
    pts = [(i * width / (len(vals) - 1),
            height / 2 if hi == lo else height - pad - (v - lo) * (height - 2 * pad) / (hi - lo))
           for i, v in enumerate(vals)]
    # Midpoint quadratic curves: smooth, passing near every point without overshooting.
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        d += f" Q{x0:.1f},{y0:.1f} {(x0 + x1) / 2:.1f},{(y0 + y1) / 2:.1f}"
    return d + f" T{pts[-1][0]:.1f},{pts[-1][1]:.1f}"


def _eval_scores(reports: list[dict]) -> list[tuple[str, dict]]:
    """(series name, report) for each eval report, oldest first. A series is one
    env + test, since an openevals run and a PR-gate run score different question sets."""
    scored = [r for r in reports if r["score"] >= 0]
    multi_project = len({r["project"] for r in scored}) > 1
    named = [
        ((_project_label(r["project"]) + " · " if multi_project else "") + f"{r['env'].upper()} · {_test_label(r['test'])}", r)
        for r in scored
    ]
    return sorted(named, key=lambda pair: pair[1]["uploaded_at"])


TABLE_PAGE_SIZE = 50


def _page_window(page: int, page_count: int) -> list[int]:
    """Page numbers to show: first, last and the two either side of the current
    page, with 0 where pages are skipped (shown as "…"), e.g. page 12 of 23 is [1, 0, 10, 11, 12, 13, 14, 0, 23]."""
    shown = sorted({1, page_count} | {n for n in range(page - 2, page + 3) if 1 <= n <= page_count})
    window = []
    for n in shown:
        if window and n - window[-1] == 2:
            window.append(n - 1)  # a gap of one page shows the page, not "…"
        elif window and n - window[-1] > 2:
            window.append(0)
        window.append(n)
    return window


class ReportsState(rx.State):
    # Backend-only (leading underscore): the full list never goes to the browser,
    # only what the charts and the paged table below are computed from it.
    # Every report in the bucket (the shared S3 cache). Never read directly by
    # the page: _reports is what this user may see, so other projects' data
    # never reaches the browser (see _rescope).
    _all_reports: list[dict[str, Any]] = []
    _reports: list[dict[str, Any]] = []
    # Projects this user may see: Admins every project, a User their teams'
    # (Access tab), anonymous none. Re-read on every load, so a change an Admin
    # makes applies without a reload.
    allowed_projects: list[str] = []
    # Whether the access check has run, so "no projects" isn't shown before it has.
    access_checked: bool = False
    # How far back _reports has summaries (status, duration, failing cases)
    # for every report: the start of the widest range loaded so far. Older
    # reports may still be summarized=False until the background read is done.
    _summarized_since: str = "~"  # sorts after any date: nothing loaded yet
    loaded: bool = False
    loading_done: int = 0
    loading_total: int = 0
    loaded_at: str = ""
    table_page: int = 1
    project_filter: str = ALL
    env_filter: str = ALL
    test_filter: str = ALL
    # Last 24 hours: the range the page opens on, and the only one whose
    # summaries a first visit has to wait for (see s3_reports.get_reports).
    days_filter: str = DEFAULT_DAYS
    selected_key: str = ""
    selected_url: str = ""
    opening_key: str = ""      # the report whose View is being signed (its button spins)
    viewer_loading: bool = False  # the open report is still downloading from S3 into its frame
    error: str = ""
    # Set only when listing reports from S3 fails, cleared when a list load
    # succeeds. `error` also carries a failed report open; the Overview reads
    # this one so that can't look like a missing history or offer a list reload.
    load_error: str = ""
    loading: bool = False
    show_trend_table: bool = False
    show_group_table: bool = False
    # AI analysis of the failure rows, keyed by row id ("run:<report key>" for a
    # recent failure, "case:<project/env/test/name>" for a frequent one): which
    # rows have their analysis expanded, and each result. A result is
    # {"state": "loading" | "done" | "error", "error": message, plus when done
    # the answer's fields (failure_analysis.ANSWER_SCHEMA, "sources", "gaps")}.
    # Several can be open at once. Each result remembers the reports it was built
    # from (_analysis_inputs); when a row's reports change (Refresh, another
    # range), the old result isn't shown and the row is analysed again.
    analysis_open: list[str] = []
    analyses: dict[str, dict[str, Any]] = {}
    # Row id -> the report keys its result in `analyses` was built from. Backend-only.
    _analysis_inputs: dict[str, list[str]] = {}
    # Triage of failing test cases, from the database (db.Triage), keyed by
    # "project/env/test/case". Shared by everyone; set by the owning team.
    _triage: dict[str, dict[str, str]] = {}
    # Teams whose failures this user may triage (refreshed with the triage).
    _triage_teams: list[str] = []
    # Whether a verified user is signed in, so a read-only triage can say why.
    signed_in: bool = False
    triage_error: str = ""
    triage_pending: str = ""   # triage_key being saved: its menu button spins until the reload
    jira_pending: str = ""     # case row id whose Create JIRA is in flight: its button spins
    # Recent failures runs (row id) the user folded (False) or unfolded (True).
    # The rest are open while a case still needs triage, folded once all are triaged.
    run_folds: dict[str, bool] = {}
    # Cards folded down to their header ("frequent", "recent", "reports"). Open by default.
    collapsed_cards: list[str] = []
    # A cold Dashboard link waits for the S3 listing before choosing fallback
    # filters. Read the live URL at completion so an older load cannot reapply
    # a link the user has since left or replaced.
    _pending_dashboard_scope: bool = False

    @rx.var
    def selected_report_link(self) -> str:
        return s3_reports.report_link(self.selected_key) if self.selected_key else ""

    # Each dropdown only offers values that exist under the filters to its left,
    # so picking a project never leaves a test selected that it doesn't have.
    @rx.var
    def projects(self) -> list[str]:
        return [ALL] + sorted({r["project"] for r in self._reports})

    @rx.var
    def envs(self) -> list[str]:
        return [ALL] + sorted(
            {r["env"] for r in self._reports if self.project_filter in (ALL, r["project"])}
        )

    @rx.var
    def tests(self) -> list[str]:
        return [ALL] + sorted(
            {
                r["test"]
                for r in self._reports
                if self.project_filter in (ALL, r["project"]) and self.env_filter in (ALL, r["env"])
            }
        )

    @rx.var
    def _filtered_reports(self) -> list[dict[str, Any]]:
        start = "" if self.days_filter == ALL else _cutoff(int(self.days_filter))
        return [
            r
            for r in self._reports
            if _in_scope(r, self.project_filter, self.env_filter, self.test_filter) and r["uploaded_at"] >= start
        ]

    @rx.var
    def report_count(self) -> int:
        return len(self._filtered_reports)

    @rx.var
    def page_count(self) -> int:
        return max(1, -(-self.report_count // TABLE_PAGE_SIZE))  # ceiling division

    @rx.var
    def table_reports(self) -> list[dict[str, Any]]:
        # Charts use every report; only the table is paged, since the browser
        # slows down rendering thousands of rows.
        start = (self.table_page - 1) * TABLE_PAGE_SIZE
        # passed_tests is only for triage auto-clear: no need to send every
        # passing case's name to the browser with each row.
        return [{k: v for k, v in r.items() if k != "passed_tests"}
                for r in self._filtered_reports[start : start + TABLE_PAGE_SIZE]]

    @rx.var
    def page_numbers(self) -> list[int]:
        return _page_window(self.table_page, self.page_count)

    @rx.var
    def page_summary(self) -> str:
        first = (self.table_page - 1) * TABLE_PAGE_SIZE + 1
        last = min(self.table_page * TABLE_PAGE_SIZE, self.report_count)
        return f"Showing {first}–{last} of {self.report_count} reports"

    @rx.event
    def set_page(self, page: int):
        self.table_page = max(1, min(page, self.page_count))

    @rx.event
    def next_page(self):
        self.table_page = min(self.table_page + 1, self.page_count)

    @rx.event
    def previous_page(self):
        self.table_page = max(self.table_page - 1, 1)

    @rx.var
    def latest_by_project(self) -> dict[str, dict[str, str]]:
        """Newest Passed/Failed report per project, for the Overview tab. Scored
        and unrecognised reports are skipped: they don't say whether it's green."""
        latest: dict[str, dict[str, str]] = {}
        for r in self._reports:  # newest first
            if r["project"] not in latest and r["status"] in ("Passed", "Failed"):
                latest[r["project"]] = {"status": r["status"], "test": _test_label(r["test"]),
                                        "env": r["env"].upper(), "uploaded": r["uploaded"]}
        return latest

    @rx.var
    def hidden_projects(self) -> list[str]:
        """Projects in the bucket this user can't see, for the Overview's "No access"."""
        if not self.access_checked:
            return []
        return sorted({r["project"] for r in self._all_reports} - set(self.allowed_projects)
                      | (known_projects() - set(self.allowed_projects)))

    @rx.var
    def project_status(self) -> dict[str, dict[str, str]]:
        """One entry for every project with reports (or a judged one), so the
        Overview never reads a key that isn't there. "state" is "result" (a
        Passed/Failed report exists), "unjudged" (only Scored or unrecognised
        reports) or "none". Projects missing here have no reports at all."""
        latest = self.latest_by_project
        out: dict[str, dict[str, str]] = {}
        for project in {r["project"] for r in self._reports}:
            if project in latest:
                out[project] = {"state": "result", "status": latest[project]["status"],
                                "detail": latest[project]["test"] + " · " + latest[project]["env"]}
            else:
                out[project] = {"state": "unjudged", "status": "", "detail": ""}
        return out

    @rx.var
    def show_coverage(self) -> bool:
        # Only on the default, unfiltered view: the table is the map of every project.
        return bool(self._reports) and self.project_filter == self.env_filter == self.test_filter == ALL

    @rx.var
    def coverage(self) -> list[dict[str, str]]:
        """One row per project: "yes" for each standard test that has ever
        uploaded a report for it, in any env, else "no". Ignores the date range,
        like the Tests dropdown."""
        have = {(r["project"], r["test"]) for r in self._reports}
        return [
            {"project": _project_label(p), **{t: "yes" if (p, t) in have else "no" for t in TEST_LABELS}}
            for p in sorted({r["project"] for r in self._reports})
        ]

    # ---- dashboard (upper half): everything below follows the same filters ----

    @rx.var
    def stats(self) -> list[dict[str, str]]:
        now = self._filtered_reports
        before = None
        if self.days_filter != ALL:
            # The window of the same length immediately before the selected one.
            days = int(self.days_filter)
            start, end = _cutoff(2 * days), _cutoff(days)
            before = [
                r
                for r in self._reports
                if _in_scope(r, self.project_filter, self.env_filter, self.test_filter)
                and start <= r["uploaded_at"] < end
            ]

        # Short, so the change fits on one line in the banner: "vs prior 24h", "vs prior 7d".
        prior = {"1": "24h"}.get(self.days_filter, f"{self.days_filter}d")
        buckets = _bucketed(now, _bucket_keys(self.days_filter, now))

        def failed(rs):
            return sum(r["status"] == "Failed" for r in rs)

        # The oldest upload in scope, for "no reports before Sep 22".
        scoped = [r["uploaded_at"] for r in self._reports
                  if _in_scope(r, self.project_filter, self.env_filter, self.test_filter)]
        first_upload = datetime.fromisoformat(min(scoped)).strftime("%b %d") if scoped else ""

        def tile(label, value, delta, icon, color, spark_values):
            # "delta" is the coloured part (▲ 2.1pp), "note" the muted rest.
            if before is None:
                text, tone, note = "", "flat", "all time"
            elif not before:
                # Nothing in the window before this one, usually because the reports
                # don't go back that far (e.g. Last 30 days when S3 has 4 weeks): say so.
                text, tone, note = "", "flat", f"no reports before {first_upload}" if first_upload else "no prior data"
            else:
                (text, tone), note = delta, f"vs prior {prior}"
            # The change without its ▲/▼ (the banner shows its own arrow), and which way it went.
            direction = "up" if text.startswith("▲") else "down" if text.startswith("▼") else "same" if text else ""
            return {"label": label, "value": value, "delta": text, "tone": tone, "note": note,
                    "change": text.lstrip("▲▼■ ").replace("no change", "Same"), "direction": direction,
                    "icon": icon, "color": color, "spark": _spark(spark_values)}

        rate_now = _pass_rate(now)
        dur_now = _avg_duration(now)
        return [
            tile(
                "Pass rate",
                "—" if rate_now is None else f"{rate_now:.1f}%",
                _delta(rate_now, _pass_rate(before or []), lambda d: f"{d:.1f}pp", True),
                "circle-check",
                "green",
                [_pass_rate(b) for b in buckets],
            ),
            tile(
                "Reports",
                str(len(now)),
                _delta(len(now), len(before or []), lambda d: str(int(d)), None),
                "file-text",
                "blue",
                [len(b) for b in buckets],
            ),
            tile(
                "Failed",
                str(failed(now)),
                _delta(failed(now), failed(before or []), lambda d: str(int(d)), False),
                "circle-x",
                "red",
                [failed(b) for b in buckets],
            ),
            tile(
                "Avg duration",
                "—" if dur_now is None else s3_reports.format_duration(dur_now),
                _delta(dur_now, _avg_duration(before or []), s3_reports.format_duration, False),
                "clock",
                "indigo",
                [_avg_duration(b) for b in buckets],
            ),
        ]

    @rx.var
    def pass_rate_trend(self) -> list[dict[str, Any]]:
        # Hourly buckets for "Last 24 hours" so the line has more than two points.
        # Hours/days with no pass/fail reports are left out rather than drawn as 0%.
        rs = self._filtered_reports
        keys = _bucket_keys(self.days_filter, rs)
        points = []
        for key, bucket in zip(keys, _bucketed(rs, keys)):
            rate = _pass_rate(bucket)
            if rate is not None:
                judged = sum(r["status"] in ("Passed", "Failed") for r in bucket)
                points.append(
                    {"when": _bucket_label(key), "pass_rate": round(rate, 1), "label": f"{rate:.1f}%", "reports": judged}
                )
        return points

    @rx.var
    def trend_last(self) -> dict[str, Any]:
        points = self.pass_rate_trend
        return points[-1] if points else {"when": "", "pass_rate": 0, "label": ""}

    @rx.var
    def trend_ticks(self) -> list[int]:
        # Zoom the y-axis to the data, like the mockup's 80–100% axis, but never below 0.
        low = min((p["pass_rate"] for p in self.pass_rate_trend), default=0)
        floor = max(0, int((low - 5) // 10) * 10)
        step = 5 if 100 - floor <= 25 else 10 if 100 - floor <= 50 else 20
        return list(range(floor, 101, step))

    @rx.event
    def toggle_run_cases(self, run_id: str, is_open: bool):
        """Fold or unfold a run's failing cases."""
        self.run_folds = {**self.run_folds, run_id: not is_open}

    @rx.event
    def toggle_card(self, card: str):
        if card in self.collapsed_cards:
            self.collapsed_cards = [c for c in self.collapsed_cards if c != card]
        else:
            self.collapsed_cards = self.collapsed_cards + [card]

    @rx.event
    def toggle_trend_table(self):
        self.show_trend_table = not self.show_trend_table

    @rx.event
    def toggle_group_table(self):
        self.show_group_table = not self.show_group_table

    @rx.var
    def group_field(self) -> str:
        # One project selected: break it down by test instead of showing a single bar.
        return "test" if self.project_filter != ALL else "project"

    @rx.var
    def pass_rate_by_group(self) -> list[dict[str, Any]]:
        groups: dict[str, list[dict]] = {}
        for r in self._filtered_reports:
            groups.setdefault(r[self.group_field], []).append(r)
        # Colour by name order, not by rank, so a project keeps its colour as rates change.
        colors = {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(sorted(groups))}
        rows = [
            {
                "name": _test_label(name) if self.group_field == "test" else _project_label(name),
                "pass_rate": round(rate, 1),
                "label": f"{rate:.0f}%",
                "reports": sum(r["status"] in ("Passed", "Failed") for r in rs),
                "color": colors[name],
            }
            for name, rs in groups.items()
            if (rate := _pass_rate(rs)) is not None
        ]
        return sorted(rows, key=lambda row: row["pass_rate"])

    @rx.var
    def group_chart_height(self) -> int:
        # 34px per bar (20px bar + 14px gap), as in the mockup.
        return max(120, 34 * len(self.pass_rate_by_group) + 20)

    @rx.var
    def _failed_runs(self) -> list[dict[str, Any]]:
        """Failed runs in range, newest first: one per {project}/{env}/{test}/{run}
        folder, its failed reports merged (a run often has a pytest-html report
        that names the failing cases and a card report that doesn't). Backend-only."""
        runs: dict[str, dict] = {}
        for r in self._filtered_reports:  # newest first
            if r["status"] != "Failed":
                continue
            folder = r["key"].rsplit("/", 1)[0]
            run = runs.setdefault(folder, {"folder": folder, "reports": [], "cases": []})
            run["reports"].append(r)
            run["cases"] += [n for n in r["failed_tests"] if n not in run["cases"]]
        return list(runs.values())

    @rx.var
    def failed_run_count(self) -> int:
        return len(self._failed_runs)

    @rx.var
    def failures(self) -> list[dict[str, Any]]:
        """Recent failures: the 8 newest failed runs, each with its failing test
        cases. Triage and JIRA belong to a case (it carries over to the case's
        next failures), so each case has its own; the run row has the AI
        analysis of the whole run and the report link."""
        # How often each case failed in the selected range, for "failed 4× recently".
        counts: dict[str, int] = {}
        for run in self._failed_runs:
            r = run["reports"][0]
            for name in run["cases"]:
                key = "/".join((r["project"], r["env"], r["test"], name))
                counts[key] = counts.get(key, 0) + 1
        rows = []
        for run in self._failed_runs[:8]:
            # The report that names the cases, if any, else the first; link the
            # card report when there is one (it's the one with the screenshots).
            named = next((r for r in run["reports"] if r["failed_tests"]), run["reports"][0])
            card = next((r for r in run["reports"] if not r["failed_tests"]), named)
            cases = []
            for name in run["cases"]:
                case = self._case_triage(named["project"], named["env"], named["test"], name)
                times = counts.get(case["triage_key"], 1)
                cases.append(self._with_analysis({
                    "id": "runcase:" + named["key"] + "::" + name,
                    "name": name,
                    "recent": f"failed {times}× in this range" if times > 1 else "first failure in this range",
                    **case,
                    "has_cases": True, "triage_summary": "", "triage_count": "",
                }))
            untriaged, n = sum(not c["triage"] for c in cases), len(cases)
            row_id = "run:" + named["key"]
            rows.append(self._with_analysis({
                "id": row_id,
                "where": f"{_project_label(named['project'])} · {named['env'].upper()} · {_test_label(named['test'])}",
                "detail": f"{_failed_label(named)} · {named['uploaded']}",
                "link": card["link"],
                **_row_facts(named["project"], named["env"], named["test"], named["status_detail"], named["uploaded"]),
                "test": named["test"],
                "cases": cases,
                "case_count": n,
                "cases_label": f"{n} failing test case" + ("" if n == 1 else "s"),
                "untriaged": untriaged,
                # "all triaged" shows quietly; "2 not triaged" stands out.
                "triage_state": "none" if not cases else "done" if not untriaged else "open",
                "triage_status": ("" if not cases else "All triaged" if not untriaged
                                  else f"{untriaged} not triaged" if untriaged < len(cases) or len(cases) > 1 else "Not triaged"),
                # How far the run's triage has got, next to its case count (so it shows when folded).
                "triage_progress": ("" if not cases else ("all triaged" if n > 1 else "triaged") if not untriaged
                                    else "needs triage" if n == 1 else f"{n - untriaged} of {n} triaged"),
                "cases_open": self.run_folds.get(row_id, untriaged > 0),
            }))
        return rows

    def _case_triage(self, project: str, env: str, test: str, name: str) -> dict[str, Any]:
        """Triage fields for one test case's row. Every field is always present."""
        key = "/".join((project, env, test, name))
        t = self._triage.get(key, {})
        return {
            "triage_key": key,
            "triage": t.get("kind", ""),
            "triage_by": f"{t['set_by']} · {t['set_at']}" if t else "",
            "jira_key": "" if t.get("jira_key") == db.JIRA_CLAIM else t.get("jira_key", ""),
            "jira_busy": t.get("jira_key") == db.JIRA_CLAIM,
            "can_triage": team_for_project(project).key in self._triage_teams,
        }

    def _with_analysis(self, item: dict[str, Any]) -> dict[str, Any]:
        # The row's analysis, read by its collapsible panel in the browser. Every
        # field is always present, so the panel never reads a missing key. A
        # result built from other reports than the row has now isn't shown.
        result = self.analyses.get(item["id"], {})
        if result and self._analysis_inputs.get(item["id"]) != self._analysis_keys(item["id"]):
            result = {}
        return {
            **item,
            "open": item["id"] in self.analysis_open,
            "analysis_state": result.get("state", ""),
            "analysis_error": result.get("error", ""),
            "summary": result.get("summary", ""),
            "confidence": result.get("confidence", ""),
            "ai_triage": result.get("triage", ""),
            "ai_triage_reason": result.get("triage_reason", ""),
            "evidence": result.get("evidence", []),
            "likely_causes": result.get("likely_causes", []),
            "next_steps": result.get("next_steps", []),
            "sources": " · ".join(result.get("sources", [])),
            "gaps": result.get("gaps", []),
        }

    @rx.var
    def failure_count(self) -> int:
        return sum(r["status"] == "Failed" for r in self._filtered_reports)

    @rx.var
    def show_eval_trend(self) -> bool:
        # Only when the filters select eval reports alone. With any pass/fail
        # reports in view (e.g. All projects), the card shows frequent failures.
        rs = self._filtered_reports
        return any(r["score"] >= 0 for r in rs) and not any(r["status"] in ("Passed", "Failed") for r in rs)

    @rx.var
    def frequent_failures(self) -> list[dict[str, Any]]:
        """Test cases that failed in 2+ runs in the selected range, most failures first."""
        return [
            self._with_analysis({
                **{k: v for k, v in case.items() if k not in ("keys", "project", "env", "test")},
                **self._case_triage(case["project"], case["env"], case["test"], case["name"]),
                "triage_summary": "",
                "triage_count": "",
                "has_cases": True,
            })
            for case in self._frequent_cases
        ]

    @rx.var
    def _frequent_cases(self) -> list[dict[str, Any]]:
        # Backend-only: also carries each case's failed report keys (newest
        # first) for the AI analysis, which the browser has no use for.
        cases: dict[tuple[str, str, str, str], dict] = {}
        # A run folder can hold two reports of the same failures: the plain
        # pytest-html report (where failing names are read from) and the
        # enhanced report next to it (e.g. beacon_ui_cases_report_guest.html,
        # whose cases sit after MBs of screenshots). Link to the enhanced one.
        enhanced = {}
        for r in self._filtered_reports:
            if r["status"] == "Failed" and not r["failed_tests"]:
                enhanced[r["key"].rsplit("/", 1)[0]] = r["link"]
        for r in self._filtered_reports:
            # Count each run once, even when two reports in it list the failure.
            run_id = r["key"].rsplit("/", 1)[0]
            for name in r["failed_tests"]:
                case = cases.setdefault(
                    (r["project"], r["env"], r["test"], name),
                    {"runs": set(), "last_at": "", "last_uploaded": "", "link": "", "keys": []},
                )
                if run_id not in case["runs"]:
                    case["keys"].append(r["key"])  # reports are newest first
                case["runs"].add(run_id)
                if r["uploaded_at"] > case["last_at"]:
                    case.update(
                        last_at=r["uploaded_at"], last_uploaded=r["uploaded"], link=enhanced.get(run_id, r["link"])
                    )
        frequent = [(key, c) for key, c in cases.items() if len(c["runs"]) >= 2]
        frequent.sort(key=lambda kc: (len(kc[1]["runs"]), kc[1]["last_at"]), reverse=True)
        return [
            {
                "id": "case:" + "/".join((project, env, test, name)),
                "name": name,
                "where": f"{_project_label(project)} · {env.upper()} · {_test_label(test)}",
                "count": f"{len(c['runs'])}×",
                "detail": f"failed in {len(c['runs'])} runs · last {c['last_uploaded']}",
                "link": c["link"],
                **_row_facts(project, env, test, f"{len(c['runs'])} failed runs", f"last {c['last_uploaded']}"),
                "keys": c["keys"],
                "project": project,
                "env": env,
                "test": test,
            }
            for (project, env, test, name), c in frequent[:8]
        ]

    def _analysis_job(self, item_id: str) -> tuple[Callable[[], dict], list[str]] | None:
        """The call that analyses one row, built from copies of its data so it
        can run without the state lock, and the report keys it reads. None if
        the row is no longer in view (which includes a project this user can no
        longer see: rows come from the rescoped reports)."""
        if item_id.startswith("case:"):
            case = next((c for c in self._frequent_cases if c["id"] == item_id), None)
            if case is None:
                return None
            name, keys = str(case["name"]), [str(k) for k in case["keys"][: failure_analysis.MAX_RUNS]]
            context = f"The test case {name} ({case['where']}) {case['detail']}."
            return functools.partial(failure_analysis.analyze, name, context, keys), keys
        if item_id.startswith("runcase:"):
            # One failing case in one run: that run's reports, cut down to the case.
            key, _, name = item_id.removeprefix("runcase:").partition("::")
            run = next((run for run in self._failed_runs if any(r["key"] == key for r in run["reports"])), None)
            if run is None or name not in run["cases"]:
                return None
            r = next(r for r in run["reports"] if r["key"] == key)
            where = f"{_project_label(r['project'])} · {r['env'].upper()} · {_test_label(r['test'])}"
            context = f"The test case {name} failed in one run of {where}, uploaded {r['uploaded']}."
            keys = [str(x["key"]) for x in run["reports"]]
            return functools.partial(failure_analysis.analyze, name, context, keys), keys
        key = item_id.removeprefix("run:")
        run = next((run for run in self._failed_runs if any(r["key"] == key for r in run["reports"])), None)
        if run is None:
            return None
        r = next(r for r in run["reports"] if r["key"] == key)
        names = [str(n) for n in run["cases"]]
        where = f"{_project_label(r['project'])} · {r['env'].upper()} · {_test_label(r['test'])}"
        context = f"This is one failed run of {where}, uploaded {r['uploaded']}: {r['status_detail']}." + (
            f" Failing test cases: {', '.join(names)}. Say which of them share a cause." if len(names) > 1
            else f" Failing test case: {names[0]}." if names else ""
        )
        return functools.partial(failure_analysis.analyze_run, context, key, names), [key]

    def _analysis_keys(self, item_id: str) -> list[str] | None:
        """The report keys a row's analysis would read now (None: not in view)."""
        job = self._analysis_job(item_id)
        return job[1] if job else None

    async def _allowed(self) -> list[str]:
        """Projects this user may see, from their current grants (re-read from
        the database, so access changed on the Access tab applies at once).
        The same rule as the GitHub Actions tab."""
        user = await self.get_state(UserState)
        # Access notices must not depend on a successful triage database read.
        self.signed_in = bool(user.email)
        user.refresh_grants()
        projects = {r["project"] for r in self._all_reports} | known_projects()
        return sorted(p for p in projects if user.can_see_team(team_for_project(p)))

    def _rescope(self, allowed: list[str]):
        """Show only the reports of projects this user may see, and reset
        filters that point at a project they can no longer see."""
        if allowed != self.allowed_projects:
            self.table_page = 1
        self.allowed_projects, self.access_checked = allowed, True
        visible = set(allowed)
        self._reports = [r for r in self._all_reports if r["project"] in visible]
        if self.project_filter != ALL and self.project_filter not in visible:
            self.project_filter, self.env_filter, self.test_filter = ALL, ALL, ALL
        if self.selected_key and self.selected_key.split("/", 1)[0] not in visible:
            self.selected_key = self.selected_url = ""
        # Analyses of projects this user can no longer see: the answers quote
        # their logs and code, so they're dropped from the session, not just hidden.
        revoked = [i for i in self.analyses if _analysis_project(i) not in visible]
        if revoked:
            self.analyses = {i: a for i, a in self.analyses.items() if i not in revoked}
            self._analysis_inputs = {i: k for i, k in self._analysis_inputs.items() if i not in revoked}
            self.analysis_open = [i for i in self.analysis_open if i not in revoked]

    @rx.var
    def no_access(self) -> bool:
        return self.access_checked and not self.allowed_projects

    @rx.var
    def sees_all(self) -> bool:
        return known_projects() <= set(self.allowed_projects)

    @rx.var
    def allowed_project_labels(self) -> str:
        return ", ".join(_project_label(p) for p in self.allowed_projects)

    @rx.event
    async def load_triage(self):
        """Read every triage record, and which teams' failures this user may
        triage: Admins all, a User their teams (Access tab). Anonymous: none."""
        try:
            user = await self.get_state(UserState)
            user.refresh_grants()
            self._triage_teams = [t.key for t in all_teams() if user.can_see_team(t)]
            self.signed_in = bool(user.email)
            self._rescope(await self._allowed())
            triage = {"/".join(k): v for k, v in db.get_triage().items()}
            # Clear the ones whose case has passed in its recent runs. Checked over
            # every report, not just this user's, so the result doesn't depend on who looks.
            for key in _stale_triage(triage, self._all_reports):
                project, env, test, name = key.split("/", 3)
                if db.clear_stale_triage(project, env, test, name, triage[key]["set_at_utc"]):
                    triage.pop(key)
            self._triage = triage
            self.triage_error = ""
        except Exception as e:  # noqa: BLE001 - any database failure: show it, keep the Dashboard working
            self.triage_error = f"Triage couldn't be loaded: {e}"
        finally:
            self.triage_pending = ""

    @rx.var
    def jira_enabled(self) -> bool:
        return jira.is_configured()

    @rx.event
    def mark_triage_pending(self, triage_key: str):
        """Runs just before set_triage, so the menu shows the save in progress."""
        self.triage_pending = triage_key

    @rx.event
    async def set_triage(self, triage_key: str, kind: str):
        """Set (or with the current kind, clear) a test case's triage. Checked
        here, not only in the UI: the user must own the project's team."""
        if kind not in TRIAGE_LABELS or triage_key.count("/") < 3:
            self.triage_pending = ""
            return
        project, env, test, name = triage_key.split("/", 3)
        try:
            user = await self.get_state(UserState)
            user.refresh_grants()  # an Admin may have changed this user's teams since page load
            if not user.can_see_team(team_for_project(project)):
                self.triage_pending = ""
                return rx.toast.error("Only the team that owns this project can triage its failures.")
            if self._triage.get(triage_key, {}).get("kind") == kind:
                kind = ""  # clicking the current choice clears it
            # Keep the case's runs folded or open as they are now: marking a run's
            # last case mustn't fold its list away from under the user.
            self.run_folds = {**self.run_folds, **{row["id"]: row["cases_open"] for row in self.failures
                                                   if any(c["triage_key"] == triage_key for c in row["cases"])}}
            if not db.set_triage(project, env, test, name, kind, user.email):
                return [ReportsState.load_triage, rx.toast.warning(
                    "Triage wasn't cleared: it changed or Jira creation is pending verification. "
                    "Refresh and check Jira before asking a portal maintainer to reconcile it.")]
        except Exception as e:  # noqa: BLE001
            self.triage_pending = ""
            return rx.toast.error(f"Triage wasn't saved: {e}")
        return ReportsState.load_triage  # clears triage_pending when it's done

    @rx.event(background=True)
    async def create_jira(self, item_id: str):
        """File a Jira bug for a product-bug case and link its key to the case's
        triage. The row is looked up here, not trusted from the browser, and the
        team check is repeated: only the team that owns the project may file."""
        async with self:
            if item_id.startswith("runcase:"):
                run = next((r for r in self.failures if any(c["id"] == item_id for c in r["cases"])), None)
                row = next((c for c in run["cases"] if c["id"] == item_id), None) if run else None
                where, link = (run["where"], run["link"]) if run else ("", "")
            elif item_id.startswith("case:"):
                row = next((c for c in self.frequent_failures if c["id"] == item_id), None)
                where, link = (row["where"], row["link"]) if row else ("", "")
            else:
                return
            # jira_pending refuses a second click from this browser; the claim in the
            # database (below) refuses one from anyone else's.
            if self.jira_pending or row is None or row["triage"] != "product_bug" or row["jira_key"] or row["jira_busy"]:
                return
            user = await self.get_state(UserState)
            user.refresh_grants()
            project, env, test, name = row["triage_key"].split("/", 3)
            if not user.can_see_team(team_for_project(project)):
                return rx.toast.error("Only the team that owns this project can create its tickets.")
            email = user.email
            lines = [f"Failing test case: {name}", f"Where: {where}", f"History: {row.get('recent') or row['detail']}",
                     f"Report: {_absolute(link)}"]
            if row["analysis_state"] == "done":
                lines += ["", "AI analysis (suggested, not verified):", row["summary"]]
                lines += [f"Likely cause: {c}" for c in row["likely_causes"]]
                lines += [f"Next step: {n}" for n in row["next_steps"]]
            lines += ["", f"Filed from the TDI DevProd Portal by {email}."]
            self.jira_pending = item_id
        try:
            loop = asyncio.get_running_loop()
            try:
                # Claim the current database row, not this page's possibly stale copy.
                if not await loop.run_in_executor(None, functools.partial(db.claim_jira, project, env, test, name)):
                    return [ReportsState.load_triage, rx.toast.warning(
                        "A ticket exists or its creation is pending verification, or the triage changed. Refresh first.")]
            except Exception as e:  # noqa: BLE001
                return [ReportsState.load_triage, rx.toast.error(f"JIRA ticket wasn't created: {e}")]
            try:
                key = await loop.run_in_executor(None, functools.partial(
                    jira.create_bug, f"[{_project_label(project)} {env.upper()}] {name}", "\n".join(lines), ["tdi-devprod-portal"]))
            except Exception as e:  # noqa: BLE001 - an uncertain POST must not be retried
                if not isinstance(e, jira.JiraError) or not e.not_created:
                    return [ReportsState.load_triage, rx.toast.error(
                        f"JIRA creation couldn't be confirmed; the ticket may already exist: {e}. "
                        "The reservation was kept. Refresh, check Jira, and ask a portal maintainer "
                        "to reconcile it before retrying.")]
                try:
                    await loop.run_in_executor(None, functools.partial(db.release_jira, project, env, test, name))
                except Exception as cleanup_error:  # noqa: BLE001
                    return [ReportsState.load_triage, rx.toast.error(
                        f"JIRA ticket wasn't created: {e}. Reservation cleanup also failed: {cleanup_error}. "
                        "Refresh and ask a portal maintainer to reconcile the reservation before retrying.")]
                return [ReportsState.load_triage, rx.toast.error(f"JIRA ticket wasn't created: {e}")]
            # The ticket exists: a link failure must name it and keep the reservation.
            try:
                linked = await loop.run_in_executor(None, functools.partial(db.link_jira, project, env, test, name, key))
            except Exception as e:  # noqa: BLE001
                return [ReportsState.load_triage,
                        rx.toast.error(f"{key} was created in JIRA but couldn't be linked here: {e}")]
            if not linked:
                return [ReportsState.load_triage, rx.toast.warning(
                    f"{key} was created in JIRA but couldn't be linked here (the case changed meanwhile).")]
            return [ReportsState.load_triage, rx.toast.success(f"Created {key}")]
        finally:
            async with self:
                self.jira_pending = ""

    @rx.event(background=True)
    async def toggle_analysis(self, item_id: str):
        """Expand or collapse a row's AI analysis. The first expand asks the
        model; later ones show the answer already fetched. Background task, like
        load_reports: the Bedrock call takes several seconds and mustn't hold up
        the rest of the page, or the other rows' analyses."""
        async with self:
            if item_id in self.analysis_open:
                self.analysis_open = [i for i in self.analysis_open if i != item_id]
                return
            self.analysis_open = self.analysis_open + [item_id]
        await self._analyze(item_id)

    @rx.event(background=True)
    async def retry_analysis(self, item_id: str):
        await self._analyze(item_id)

    async def _analyze(self, item_id: str):
        async with self:
            # Current grants first: a team removed on the Access tab since the
            # page loaded mustn't still get its project's logs and code analysed.
            self._rescope(await self._allowed())
            job = self._analysis_job(item_id)
            if job is None:
                return
            call, keys = job
            asked = self._analysis_inputs.get(item_id) == keys
            if asked and self.analyses.get(item_id, {}).get("state") in ("loading", "done"):
                return  # already asked for these reports; only a failed analysis is asked again
            self.analyses = {**self.analyses, item_id: {"state": "loading"}}
            self._analysis_inputs = {**self._analysis_inputs, item_id: keys}

        loop = asyncio.get_running_loop()
        try:
            result = {**await loop.run_in_executor(None, call), "state": "done"}
        except (BotoCoreError, ClientError, ValueError) as e:
            result = {"state": "error", "error": f"AI analysis unavailable: {e}"}

        async with self:
            # Publish only if the row still reads the same reports and this user may
            # still see it: access may have been removed, or the reports changed
            # (Refresh, another range) while the model was answering.
            try:
                allowed = await self._allowed()
            except Exception:  # noqa: BLE001 - never publish an answer without verifying access
                if self._analysis_inputs.get(item_id) == keys:
                    self.analyses = {**self.analyses, item_id: {
                        "state": "error", "error": "AI analysis unavailable: project access could not be checked. Try again."
                    }}
                return
            self._rescope(allowed)
            if self._analysis_inputs.get(item_id) == keys and self._analysis_keys(item_id) == keys:
                self.analyses = {**self.analyses, item_id: result}

    @rx.var
    def eval_series(self) -> list[dict[str, str]]:
        names = sorted({name for name, _ in _eval_scores(self._filtered_reports)})
        return [{"name": name, "color": PALETTE[i % len(PALETTE)]} for i, name in enumerate(names)]

    @rx.var
    def eval_points(self) -> list[dict[str, Any]]:
        # One row per eval report, holding only its own series' value; the lines
        # use connect_nulls so each series still draws as a continuous line.
        return [
            {"when": datetime.fromisoformat(r["uploaded_at"]).strftime("%a %d · %H:%M"), name: r["score"]}
            for name, r in _eval_scores(self._filtered_reports)
        ]

    def _apply_dashboard_query(self) -> list:
        if not self._pending_dashboard_scope:
            return []
        self._pending_dashboard_scope = False
        if self.router.url.path.rstrip("/") != "/dashboard":
            return []
        params = self.router.url.query_parameters
        if "project" not in params and "env" not in params:
            return []
        project = params.get("project", self.project_filter)
        if project != ALL and project not in self.allowed_projects:
            self.set_project_filter(ALL)
            return [rx.toast.info("The requested project is unavailable. Showing your available projects.", duration=6000)]
        env = params.get("env", ALL)
        self.set_project_filter(project)
        days, note = self.days_filter, ""
        if project != ALL:
            env, days, note = _dashboard_scope(self._reports, project, env, days)
        elif env not in self.envs:
            env, note = ALL, "The requested environment has no reports, so showing all envs."
        self.set_env_filter(env)
        self.days_filter = days
        return [rx.toast.info(note, duration=6000)] if note else []

    @rx.event
    async def load_page(self):
        """Refresh route access, then reuse reports or let their loader finish.

        UserState.load_user runs first. No-query visits keep the current filters
        and page; explicit Dashboard links are applied even to cached data.
        """
        self._rescope(await self._allowed())
        params = self.router.url.query_parameters
        path = self.router.url.path.rstrip("/")
        self._pending_dashboard_scope = path == "/dashboard" and ("project" in params or "env" in params)
        if self.loading:
            return  # the active load applies the latest URL and loads triage
        if not self.loaded or self.load_error:
            return ReportsState.load_reports
        events = self._apply_dashboard_query()
        self.table_page = max(1, min(self.table_page, self.page_count))
        if _since(self.days_filter) < self._summarized_since:
            events.append(ReportsState.load_reports)  # completion already queues triage
        elif path in ("/dashboard", "/reports"):
            events.append(ReportsState.load_triage)
        return events

    @rx.event(background=True)
    async def load_reports(self, force: bool = False):
        # Background task: the S3 fetch runs without holding this tab's state
        # lock, so filters and tabs keep working on the data already loaded.
        # State may only be changed inside `async with self`.
        owns_load = False
        try:
            async with self:
                if self.loading:
                    return
                self.loading = True
                owns_load = True
                self.loading_done = self.loading_total = 0
                # Apply current grants now too, not only after S3 answers: if the
                # fetch fails, a team removed since page load mustn't stay visible.
                self._rescope(await self._allowed())

            loop = asyncio.get_running_loop()
            latest = [0, 0]

            def progress(done: int, total: int):
                latest[0], latest[1] = done, total

            async with self:
                since = _since(self.days_filter)
            fetch = loop.run_in_executor(None, lambda: s3_reports.get_reports(since, force=force, progress=progress))
            # Push progress to the browser a few times a second while the fetch runs.
            while not fetch.done():
                await asyncio.sleep(0.3)
                async with self:
                    self.loading_done, self.loading_total = latest

            async with self:
                try:
                    reports, fetched_at = fetch.result()
                    self._all_reports = reports
                    self._rescope(await self._allowed())
                    self._summarized_since = since
                    # New reports shift every page, so start again from the first.
                    self.table_page = 1
                    self.loaded_at = datetime.fromtimestamp(fetched_at, timezone.utc).strftime("%H:%M UTC")
                    self.error = self.load_error = ""
                except (BotoCoreError, ClientError) as e:
                    self.error = self.load_error = f"Could not list reports from S3: {e}"
                self.loaded = True
                self.loading = False
                owns_load = False
                if self.load_error:
                    return []
                events = self._apply_dashboard_query()
                # The range may have widened while loading, or when the scoped link
                # found an older report. Read those summaries before checking triage
                # once, rather than scheduling it for both loads.
                if _since(self.days_filter) < self._summarized_since:
                    events.append(ReportsState.load_reports)
                else:
                    events.append(ReportsState.load_triage)
                return events
        finally:
            # A newer route cancels the previous on_load chain, including this
            # background child. Release only this invocation's guard, so the
            # next visit can retry instead of remaining on a disabled spinner.
            if owns_load:
                async with self:
                    self.loading = False

    @rx.event
    def refresh(self):
        return ReportsState.load_reports(True)

    # Changing a dropdown resets the ones to its right, since they only offer
    # values that exist under it.
    @rx.event
    def set_project_filter(self, value: str):
        self.project_filter = value
        self.env_filter = ALL
        self.test_filter = ALL
        self.table_page = 1

    @rx.event
    def set_env_filter(self, value: str):
        self.env_filter = value
        self.test_filter = ALL
        self.table_page = 1

    @rx.event
    def set_test_filter(self, value: str):
        self.test_filter = value
        self.table_page = 1

    @rx.event
    def set_days_filter(self, value: str):
        self.days_filter = value
        self.table_page = 1
        # A longer range needs older summaries; load_reports reads only those
        # still missing (usually none: they're read in the background).
        if self.loaded and not self.loading and _since(value) < self._summarized_since:
            return ReportsState.load_reports

    @rx.event
    async def open_report(self, key: str):
        try:
            if not s3_reports.is_report_key(key):
                self.error = "Could not open report: invalid report key"
                return
            if key.split("/", 1)[0] not in await self._allowed():
                self.error = "Could not open report: you don't have access to this project"
                return
            try:
                url = s3_reports.report_url(key)
                # Only a new src reloads the frame (and fires its on_load).
                if url != self.selected_url:
                    self.viewer_loading = True
                self.selected_url = url
                self.selected_key = key
            except (BotoCoreError, ClientError) as e:
                self.error = f"Could not open report: {e}"
        finally:
            self.opening_key = ""

    @rx.event
    def mark_opening(self, key: str):
        """Runs just before open_report, so View spins while the link is signed."""
        self.opening_key = key

    @rx.event
    def close_report(self):
        self.selected_key = ""
        self.selected_url = ""

    @rx.event
    def viewer_loaded(self):
        """The report frame's on_load: it has the report, so the loader goes."""
        self.viewer_loading = False


def report_viewer() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text(ReportsState.selected_key, weight="bold", flex="1 1 240px", min_width="0", overflow_wrap="anywhere"),
            rx.hstack(
                rx.link("Open in new tab", href=ReportsState.selected_report_link, is_external=True,
                        reload_document=True, rel="noopener noreferrer"),
                rx.button("Close", on_click=ReportsState.close_report, variant="soft"),
                align="center", spacing="3", wrap="wrap",
            ),
            width="100%",
            align="center",
            wrap="wrap",
        ),
        rx.box(
            # The src is a presigned S3 URL, so the report is served from S3's
            # origin and its scripts stay isolated from the portal page.
            ReportFrame.create(
                src=ReportsState.selected_url,
                title="Test report: " + ReportsState.selected_key,
                width="100%",
                height="80vh",
                on_load=ReportsState.viewer_loaded,
                style={"display": "block", "border": "1px solid var(--gray-6)", "border_radius": "8px"},
            ),
            rx.cond(ReportsState.viewer_loading, overlay_loader("Loading report from S3…")),
            position="relative",
            width="100%",
        ),
        width="100%",
    )


def label_var(name, labels: dict[str, str]) -> rx.Var:
    # Dictionary lookup for values only known in the browser (dropdown options, table cells).
    name = name.to(str)
    return rx.match(name, *labels.items(), name.replace("_", " ")).to(str)


def test_label(name) -> rx.Var:
    return label_var(name, TEST_LABELS)


def project_label(name) -> rx.Var:
    return label_var(name, PROJECT_LABELS)


def env_label(name) -> rx.Var:
    return name.to(str).upper()


def filter_select(options, value, on_change, all_label: str, prefix: str = "", label=None, *, aria_label: str) -> rx.Component:
    # Only the label is prettified; the value stays the raw S3 folder name so
    # filtering still matches the report keys.
    label = label or (lambda opt: opt.replace("_", " "))
    return rx.select.root(
        rx.select.trigger(aria_label=aria_label, max_width="100%", min_width="0"),
        rx.select.content(
            rx.foreach(
                options,
                lambda opt: rx.select.item(rx.cond(opt == ALL, all_label, prefix + label(opt)), value=opt),
            )
        ),
        value=value,
        on_change=on_change,
    )


def days_select() -> rx.Component:
    return rx.select.root(
        rx.select.trigger(aria_label="Date range"),
        rx.select.content(*[rx.select.item(label, value=v) for v, label in DAY_OPTIONS]),
        value=ReportsState.days_filter,
        on_change=ReportsState.set_days_filter,
    )


def status_cell(report: dict) -> rx.Component:
    return rx.cond(
        report["status"] == "",
        rx.text("—", color_scheme="gray"),
        rx.hstack(
            rx.badge(
                report["status"],
                color_scheme=rx.match(report["status"], ("Passed", "green"), ("Failed", "red"), "blue"),
            ),
            rx.text(report["status_detail"], size="1", color_scheme="gray"),
            align="center",
            spacing="2",
        ),
    )


def report_row(report: dict) -> rx.Component:
    return rx.table.row(
        rx.table.cell(project_label(report["project"])),
        rx.table.cell(rx.badge(env_label(report["env"]))),
        rx.table.cell(test_label(report["test"])),
        rx.table.cell(status_cell(report)),
        rx.table.cell(rx.cond(report["duration"] == "", "—", report["duration"])),
        rx.table.cell(report["uploaded"], white_space="nowrap"),
        rx.table.cell(
            # One column: View opens the report in the page; the icon opens it in a new tab.
            # The file name is kept as a tooltip: several tests upload more than one report per run.
            rx.hstack(
                rx.button("View", size="1", on_click=[ReportsState.mark_opening(report["key"]), ReportsState.open_report(report["key"])],
                          loading=ReportsState.opening_key == report["key"], title=report["file"]),
                rx.tooltip(
                    rx.icon_button(
                        rx.el.a(rx.icon("external-link", size=14), href=report["link"], target="_blank", reload_document=True,
                                rel="noopener noreferrer", aria_label="Open " + report["file"].to(str) + " in a new tab"),
                        as_child=True, size="1", variant="soft", color_scheme="gray",
                    ),
                    content="Open in a new tab",
                ),
                spacing="2", align="center", justify="end",
            ),
            text_align="right",
        ),
    )


def reports_table() -> rx.Component:
    return rx.table.root(
        rx.table.header(
            rx.table.row(
                rx.table.column_header_cell("Project"),
                rx.table.column_header_cell("Env"),
                rx.table.column_header_cell("Test"),
                rx.table.column_header_cell("Status"),
                rx.table.column_header_cell("Duration"),
                rx.table.column_header_cell("Uploaded"),
                rx.table.column_header_cell("View report", text_align="right"),
            )
        ),
        rx.table.body(rx.foreach(ReportsState.table_reports, report_row)),
        width="100%",
        class_name="portal-table",
    )


def page_button(n, state=ReportsState) -> rx.Component:
    # 0 marks skipped pages in page_numbers.
    return rx.cond(
        n == 0,
        rx.text("…", size="2", color=MUTED),
        rx.button(
            n.to_string(),
            on_click=state.set_page(n),
            variant=rx.cond(n == state.table_page, "solid", "outline"),
            # The current page takes the theme accent ("" = inherit); the others stay neutral.
            color_scheme=rx.cond(n == state.table_page, "", "gray"),
            aria_current=rx.cond(n == state.table_page, "page", "false"),
            size="1",
        ),
    )


def table_footer(state=ReportsState) -> rx.Component:
    return rx.cond(
        state.page_count > 1,
        rx.hstack(
            rx.text(state.page_summary, size="2", color=MUTED),
            rx.button(
                "Previous",
                on_click=state.previous_page,
                disabled=state.table_page == 1,
                variant="outline",
                color_scheme="gray",
                size="1",
            ),
            rx.foreach(state.page_numbers, lambda n: page_button(n, state)),
            rx.button(
                "Next",
                on_click=state.next_page,
                disabled=state.table_page == state.page_count,
                variant="outline",
                color_scheme="gray",
                size="1",
            ),
            justify="center",
            align="center",
            spacing="3",
            wrap="wrap",
            width="100%",
            padding_y="8px",
        ),
    )


def table_skeleton() -> rx.Component:
    return rx.vstack(
        *[rx.skeleton(rx.box(height="36px"), loading=True, width="100%") for _ in range(8)],
        spacing="2",
        width="100%",
    )


# Styling follows the TestForge mockup's .tile / .card / chart CSS. Colours use
# Radix tokens so both halves of the page switch with light/dark mode together.
TONE_COLORS = {"good": "var(--green-11)", "bad": "var(--red-11)", "flat": "var(--gray-10)"}
MUTED = "var(--gray-10)"
GRID = "var(--gray-a4)"
# Recharts SVG props reach the DOM unconverted, so these use camelCase and go
# through custom_attrs where Reflex's typed props don't cover them.
TICK = {"fill": "var(--gray-10)", "fontSize": 11}
MARK_LABEL = {"fill": "var(--gray-12)", "fontSize": 12, "fontWeight": 600}
AXIS_LINE = {"axisLine": {"stroke": "var(--gray-a6)"}}
TOOLTIP = {
    "content_style": {
        "background": "var(--color-panel-solid)",
        "border": "1px solid var(--gray-a6)",
        "borderRadius": "6px",
        "boxShadow": "0 6px 20px rgba(0,0,0,0.12)",
        "fontSize": "12px",
    },
    "label_style": {"color": "var(--gray-10)", "fontSize": "11px"},
    "item_style": {"color": "var(--gray-12)", "fontWeight": 650},
}


def card(title, subtitle, *children, action=None) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.text(title, size="2", weight="bold", letter_spacing="-0.005em"),
            rx.text(subtitle, size="1", color=MUTED),
            rx.spacer(),
            *([action] if action is not None else []),
            align="baseline",
            spacing="3",
            margin_bottom="14px",
        ),
        *children,
        padding="16px",
        width="100%",
        **PANEL,
    )


def table_toggle(showing, on_click) -> rx.Component:
    return rx.button(rx.cond(showing, "Chart view", "Table view"), on_click=on_click, variant="outline", color_scheme="gray", size="1")


def empty_note(text: str) -> rx.Component:
    return rx.center(rx.text(text, size="2", color=MUTED), height="200px")


# card() and empty_note() above are also used by the Workflows tab, so the
# Dashboard's own cards use these: an icon badge (as on the Overview and
# Onboarding tabs) beside the title and subtitle, and a green check when
# "nothing here" is good news.

def fold_style(is_open) -> dict:
    """A chevron that points down while its section is open, right while folded."""
    return {"transition": "transform .15s", "transform": rx.cond(is_open, "none", "rotate(-90deg)")}


def card_head(icon: str, color: str, title, subtitle, action=None, *, attention: bool = False) -> rx.Component:
    return rx.hstack(
        rx.center(rx.icon(icon, size=16),
                  style={**scale_vars(color), "width": "32px", "height": "32px", "flex": "none", "border_radius": "9px",
                         "background": "var(--c3)", "color": "var(--c11)", "border": "1px solid var(--c6)"}),
        rx.vstack(rx.text(title, size="4" if attention else "3", weight="bold", letter_spacing="-0.01em", line_height="1.25",
                          style={"color": "var(--gray-12)", "overflow_wrap": "anywhere"} if attention else {}),
                  rx.text(subtitle, size="2" if attention else "1", color="var(--gray-11)" if attention else MUTED,
                          style={"line_height": "1.5", "overflow_wrap": "anywhere"} if attention else {}),
                  spacing="1" if attention else "0", min_width="0"),
        rx.spacer(),
        *([action] if action is not None else []),
        align="center",
        spacing="3",
        width="100%",
    )


def dash_card(icon: str, color: str, title, subtitle, *children, action=None, **props) -> rx.Component:
    return rx.box(
        rx.box(card_head(icon, color, title, subtitle, action), margin_bottom="14px"),
        *children,
        padding="16px",
        width="100%",
        min_width="0",
        **PANEL,
        **props,
    )


def collapsible_card(card: str, icon: str, color: str, title, subtitle, body) -> rx.Component:
    """A dash_card whose header folds it down to just the header. Open by
    default; ReportsState.collapsed_cards holds the folded ones."""
    folded = ReportsState.collapsed_cards.contains(card)
    return rx.box(
        rx.el.button(
            card_head(icon, color, title, subtitle,
                      # gray-11, not MUTED: on the hovered red/amber header (--c6) gray-10 is under 3:1.
                      rx.icon("chevron-down", size=18, color="var(--gray-11)", style={**fold_style(~folded), "flex": "none"}),
                      attention=True),
            on_click=ReportsState.toggle_card(card),
            type="button",
            aria_expanded=rx.cond(folded, "false", "true"),
            aria_controls="card-" + card,
            title=rx.cond(folded, "Show", "Hide"),
            style={"all": "unset", "box_sizing": "border-box", "display": "block", "width": "100%", "cursor": "pointer",
                   "padding": "12px", "background": "var(--c3)", "border_radius": "8px",
                   "&:hover": {"background": "var(--c6)"}, **focus_ring("4px")},
        ),
        rx.cond(~folded, rx.box(body, id="card-" + card, margin_top="14px")),
        padding="16px",
        width="100%",
        min_width="0",
        style={**PANEL, **scale_vars(color), "border": "1px solid var(--c6)", "border_top": "3px solid var(--c9)"},
    )


def link_button(*children, href, **button_props) -> rx.Component:
    # Same as onboarding.link_button (one <a> styled as a button), which can't be
    # imported here: onboarding.py imports this module.
    return rx.button(
        rx.el.a(*children, href=href, target="_blank", reload_document=True, rel="noopener noreferrer"),
        as_child=True, **button_props,
    )


def all_clear(text: str) -> rx.Component:
    return rx.center(
        rx.hstack(rx.icon("circle-check", size=16, color="var(--green-11)"), rx.text(text, size="2", color="var(--green-11)"), spacing="2"),
        height="200px",
    )


def small_table(headers: list[str], rows, cells) -> rx.Component:
    return rx.table.root(
        rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in headers])),
        rx.table.body(rx.foreach(rows, lambda row: rx.table.row(*[rx.table.cell(c) for c in cells(row)]))),
        size="1",
        width="100%",
    )


def pass_rate_trend_chart() -> rx.Component:
    last = ReportsState.trend_last
    chart = rx.recharts.area_chart(
        rx.recharts.cartesian_grid(stroke=GRID, vertical=False),
        rx.recharts.area(
            data_key="pass_rate",
            name="Pass rate",
            unit="%",
            type_="linear",
            stroke=PALETTE[0],
            stroke_width=2,
            fill=PALETTE[0],
            dot=False,
            active_dot={"r": 4.5, "stroke": "var(--gray-2)", "strokeWidth": 2},
            custom_attrs={"fillOpacity": 0.1},
        ),
        # End dot with a surface-coloured ring and one selective label, as in the mockup.
        rx.recharts.reference_dot(
            rx.recharts.label(value=last["label"], position="top", offset=10, custom_attrs=MARK_LABEL),
            x=last["when"],
            y=last["pass_rate"],
            r=5,
            fill=PALETTE[0],
            stroke="var(--gray-2)",
            custom_attrs={"strokeWidth": 2},
        ),
        rx.recharts.x_axis(data_key="when", tick=TICK, tick_line=False, custom_attrs=AXIS_LINE, min_tick_gap=16),
        rx.recharts.y_axis(
            ticks=ReportsState.trend_ticks,
            domain=[ReportsState.trend_ticks[0], 100],
            unit="%",
            tick=TICK,
            tick_line=False,
            axis_line=False,
            width=48,
        ),
        rx.recharts.graphing_tooltip(**TOOLTIP, cursor={"stroke": "var(--gray-a7)"}),
        data=ReportsState.pass_rate_trend,
        height=240,
        width="100%",
        margin={"top": 24, "right": 24, "left": 0, "bottom": 0},
    )
    table = small_table(
        ["When", "Pass rate", "Reports"],
        ReportsState.pass_rate_trend,
        lambda p: [p["when"], p["label"], p["reports"]],
    )
    return dash_card(
        "trending-up", "blue",
        "Pass rate over time",
        "% of reports passed per " + rx.cond(ReportsState.days_filter == "1", "hour", "day"),
        rx.cond(
            ReportsState.pass_rate_trend.length() > 0,
            rx.cond(ReportsState.show_trend_table, table, chart),
            empty_note("No pass/fail reports in this range"),
        ),
        action=table_toggle(ReportsState.show_trend_table, ReportsState.toggle_trend_table),
    )


def pass_rate_by_group_chart() -> rx.Component:
    chart = rx.recharts.bar_chart(
        rx.recharts.bar(
            rx.foreach(ReportsState.pass_rate_by_group, lambda row: rx.recharts.cell(fill=row["color"])),
            rx.recharts.label_list(data_key="label", position="right", custom_attrs=MARK_LABEL),
            data_key="pass_rate",
            name="Pass rate",
            unit="%",
            bar_size=20,
            radius=[0, 4, 4, 0],
            # The grey track behind each bar, like the mockup's surface-2 rect.
            custom_attrs={"background": {"fill": "var(--gray-a3)", "radius": 3}},
        ),
        rx.recharts.x_axis(type_="number", domain=[0, 100], hide=True),
        rx.recharts.y_axis(
            data_key="name",
            type_="category",
            width=130,
            tick={"fill": "var(--gray-11)", "fontSize": 12},
            tick_line=False,
            axis_line=False,
        ),
        rx.recharts.graphing_tooltip(**TOOLTIP, cursor=False),
        data=ReportsState.pass_rate_by_group,
        layout="vertical",
        height=ReportsState.group_chart_height,
        width="100%",
        margin={"top": 0, "right": 48, "left": 0, "bottom": 0},
    )
    table = small_table(
        [rx.cond(ReportsState.group_field == "test", "Test", "Project"), "Pass rate", "Reports"],
        ReportsState.pass_rate_by_group,
        lambda r: [r["name"], r["label"], r["reports"]],
    )
    return dash_card(
        "chart-bar", "violet",
        rx.cond(ReportsState.group_field == "test", "Pass rate by test", "Pass rate by project"),
        "Worst first",
        rx.cond(
            ReportsState.pass_rate_by_group.length() > 0,
            rx.cond(ReportsState.show_group_table, table, chart),
            empty_note("No pass/fail reports in this range"),
        ),
        action=table_toggle(ReportsState.show_group_table, ReportsState.toggle_group_table),
    )


CONFIDENCE_COLORS = {"high": "green", "medium": "amber", "low": "gray"}


def analysis_section(icon: str, title: str, items, numbered: bool = False) -> rx.Component:
    """One heading over its short points: evidence, likely causes or next steps. Hidden when empty."""
    point = rx.el.ol if numbered else rx.el.ul
    return rx.cond(
        items.length() > 0,
        rx.box(
            rx.hstack(rx.icon(icon, size=12), rx.text(title), align="center", spacing="1",
                      style={"font_size": "12px", "font_weight": "600", "color": "var(--gray-11)", "margin_bottom": "6px"}),
            point(rx.foreach(items, lambda x: rx.el.li(x)),
                  style={"margin": "0", "padding_left": "18px", "display": "flex", "flex_direction": "column",
                         "gap": "4px", "font_size": "13px", "line_height": "1.45", "color": "var(--gray-12)",
                         "overflow_wrap": "anywhere", "list_style": "decimal" if numbered else "disc",
                         "& li::marker": {"color": "var(--gray-9)"}}),
            style={"padding": "10px 12px", "border_radius": "8px", "background": "var(--gray-a2)",
                   "border": "1px solid var(--gray-a4)"},
        ),
    )


def analysis_answer(item) -> rx.Component:
    return rx.fragment(
        rx.text(item["summary"], style={"font_size": "14px", "font_weight": "500", "line_height": "1.5",
                                        "color": "var(--gray-12)"}),
        # The three sections side by side when there's room.
        rx.box(
            analysis_section("search", "Evidence", item["evidence"].to(list[str])),
            analysis_section("list-ordered", "Likely causes", item["likely_causes"].to(list[str]), numbered=True),
            analysis_section("wrench", "Next steps", item["next_steps"].to(list[str])),
            style={"display": "grid", "grid_template_columns": "repeat(3,minmax(0,1fr))", "gap": "12px",
                   "margin_top": "12px", COMPACT: {"grid_template_columns": "minmax(0,1fr)"}},
        ),
        rx.box(
            rx.text(rx.text.strong("Sources: "), item["sources"]),
            rx.cond(item["gaps"].to(list[str]).length() > 0,
                    rx.text(rx.text.strong("Not included: "), item["gaps"].to(list[str]).join("; "))),
            rx.text("AI-generated: a starting point, not a verdict. Check the report before acting."),
            style={"margin_top": "12px", "font_size": "12px", "line_height": "1.5", "color": "var(--gray-10)",
                   "display": "flex", "flex_direction": "column", "gap": "2px", "overflow_wrap": "anywhere"},
        ),
    )


def analysis_panel(item, in_case: bool = False) -> rx.Component:
    """The row's AI analysis, expanded below it across the row's full width,
    lined up with the row's text (with the case's name, in_case). Shown only
    while open; full width below 900px."""
    body = rx.match(
        item["analysis_state"],
        ("done", analysis_answer(item)),
        ("error", rx.hstack(
            rx.text(item["analysis_error"], size="2", color="var(--red-11)", flex="1", min_width="0"),
            rx.button(rx.icon("refresh-cw", size=12), "Try again", on_click=ReportsState.retry_analysis(item["id"]),
                      size="1", variant="soft", color_scheme="red", flex_shrink="0"),
            align="center", spacing="3", width="100%",
        )),
        rx.hstack(rx.spinner(size="1"),
                  rx.text("Reading the reports, CI logs and test code, and asking the model for a likely cause…",
                          size="2", color=MUTED),
                  align="center", spacing="2"),
    )
    return rx.cond(
        item["open"],
        rx.box(
            rx.hstack(
                rx.icon("sparkles", size=13, color="var(--violet-11)"),
                rx.text("Possible cause", style={"font_size": "11px", "font_weight": "700", "letter_spacing": ".06em",
                                                 "text_transform": "uppercase", "color": "var(--violet-11)"}),
                rx.spacer(),
                rx.cond(
                    item["ai_triage"] != "",
                    rx.badge("Suggests: ", rx.match(item["ai_triage"], *TRIAGE_LABELS.items(), ("unclear", "Unclear"), ""),
                             color_scheme="violet", variant="outline", radius="full", size="1",
                             title=item["ai_triage_reason"]),
                ),
                rx.cond(
                    item["confidence"] != "",
                    rx.badge(item["confidence"].to(str).capitalize() + " confidence",
                             color_scheme=rx.match(item["confidence"], *CONFIDENCE_COLORS.items(), "gray"),
                             variant="soft", radius="full", size="1"),
                ),
                align="center", spacing="2", width="100%", style={"margin_bottom": "8px"},
            ),
            body,
            id="ai-" + item["id"].to(str),
            style={"margin": "12px 0 2px " + ("24px" if in_case else "56px"), "padding": "14px 16px",
                   "border_radius": "10px", "border": "1px solid var(--violet-6)",
                   "background": "linear-gradient(180deg,var(--violet-2),var(--color-panel-solid))",
                   NARROW_900: {"margin_left": "0"}},
        ),
    )


TRIAGE_STYLES = {
    "product_bug": ("bug", "red"),
    "test_fix": ("wrench", "amber"),
    "flaky": ("shuffle", "gray"),
}
# Every button and badge in a row's actions: one line each, never squeezed.
BTN = {"white_space": "nowrap", "flex": "none"}
# Where a linked ticket opens.
JIRA_BROWSE_URL = "https://oktainc.atlassian.net/browse/"


def triage_label(kind) -> rx.Var:
    return rx.match(kind, *TRIAGE_LABELS.items(), "Not triaged")


def triage_control(item) -> rx.Component:
    """The row's triage, as one compact control in its actions.

    The owning team gets a menu (Product bug / Test fix / Flaky / Clear); others
    see the status as a badge. A run with several failing cases shows how many
    are triaged instead, since one control can't stand for all of them."""
    status_color = rx.match(item["triage"], *[(k, c) for k, (_, c) in TRIAGE_STYLES.items()], "orange")
    status_icon = rx.match(
        item["triage"],
        *[(k, rx.icon(icon, size=12)) for k, (icon, _) in TRIAGE_STYLES.items()],
        rx.icon("circle-alert", size=12),
    )
    # Untriaged: an orange "Triage ▾" to act on. Once set: the choice, in its colour.
    # The trigger must be one button (Radix needs a single child to open the menu),
    # so only its contents switch.
    untriaged = item["triage"] == ""
    menu = rx.dropdown_menu.root(
        rx.dropdown_menu.trigger(
            rx.button(
                rx.cond(~untriaged, status_icon),
                rx.cond(untriaged, "Triage", triage_label(item["triage"])),
                rx.icon("chevron-down", size=12),
                size="1",
                variant="soft",
                color_scheme=status_color,
                loading=ReportsState.triage_pending == item["triage_key"],
                # One save at a time: a second pick while one is saving could save twice.
                disabled=ReportsState.triage_pending != "",
                style=BTN,
                title=rx.cond(untriaged, "Not triaged yet: set what this failure needs",
                              "Set by " + item["triage_by"].to(str)),
            ),
        ),
        rx.dropdown_menu.content(
            *[rx.dropdown_menu.item(rx.hstack(rx.icon(icon, size=13), rx.text(TRIAGE_LABELS[k]), align="center", spacing="2"),
                                    on_click=[ReportsState.mark_triage_pending(item["triage_key"]),
                                              ReportsState.set_triage(item["triage_key"], k)])
              for k, (icon, _) in TRIAGE_STYLES.items()],
            rx.cond(item["triage"] != "", rx.fragment(
                rx.dropdown_menu.separator(),
                rx.dropdown_menu.item("Clear", color_scheme="gray",
                                      on_click=[ReportsState.mark_triage_pending(item["triage_key"]),
                                                ReportsState.set_triage(item["triage_key"], item["triage"])]),
            )),
            size="1",
        ),
    )
    # Read-only: a lock says why it can't be changed (signed out, or another team's project).
    badge = rx.tooltip(
        rx.badge(status_icon, triage_label(item["triage"]), rx.icon("lock", size=11), color_scheme=status_color,
                 variant="soft", radius="full", size="1", style=BTN),
        content=rx.cond(
            ReportsState.signed_in,
            "Only the team that owns this project (or an Admin) can triage it. Ask an Admin to add you on the Access tab.",
            "Sign in to triage failures.",
        ) + rx.cond(item["triage_by"] != "", " Set by " + item["triage_by"].to(str) + ".", ""),
    )
    return rx.cond(
        item["triage_summary"] != "",
        rx.badge(rx.icon("list-checks", size=12), item["triage_count"], color_scheme="gray", variant="soft",
                 radius="full", size="1", style=BTN, title=item["triage_summary"]),
        rx.cond(item["has_cases"], rx.cond(item["can_triage"], menu, badge)),
    )


def jira_slot(item) -> rx.Component:
    """A linked ticket, or the placeholder for creating one. Only product bugs
    get a ticket from here; a test fix is the owning team's to make."""
    return rx.cond(
        item["jira_key"] != "",
        link_button(rx.icon("ticket", size=12), item["jira_key"], rx.icon("external-link", size=11),
                    href=JIRA_BROWSE_URL + item["jira_key"].to(str), size="1", variant="soft", color_scheme="blue",
                    style=BTN),
        rx.cond(
            item["triage"] == "product_bug",
            rx.cond(
                item["jira_busy"],
                # The request is in flight or its result needs verification.
                rx.tooltip(
                    rx.button(rx.icon("ticket-plus", size=12), "JIRA pending", size="1", variant="outline",
                              disabled=True, loading=True, style=BTN),
                    content="Ticket creation is pending or awaiting verification. Refresh to see the latest triage. "
                            "If it remains pending, check Jira and ask a portal maintainer to reconcile it before retrying. "
                            "Do not clear and reapply triage to retry.",
                ),
            rx.cond(
                item["can_triage"] & ReportsState.jira_enabled,
                rx.tooltip(
                    rx.button(rx.icon("ticket-plus", size=12), "Create JIRA", size="1", variant="outline", style=BTN,
                              loading=ReportsState.jira_pending == item["id"],
                              disabled=ReportsState.jira_pending != "",
                              on_click=ReportsState.create_jira(item["id"])),
                    content="Creates a JIRA bug with this failure, its report and the AI analysis (if run), "
                            "and links it here.",
                ),
                rx.tooltip(
                    rx.button(rx.icon("ticket-plus", size=12), "Create JIRA", size="1", variant="outline",
                              disabled=True, style=BTN),
                    content=rx.cond(item["can_triage"],
                                    "JIRA isn't connected for this portal yet.",
                                    "Only the team that owns this project can create its tickets."),
                ),
            ),
            ),
        ),
    )


# Failure rows. One grid per row, so every row's badge, text and actions line
# up whatever the title's length: a fixed badge column, the text (which wraps),
# and the actions on one line. Below 900px the actions drop under the text
# instead of squeezing it.
ROW = {"padding": "12px 14px", "margin": "0 -14px", "border_top": "1px solid var(--gray-a4)",
       "&:first-child": {"border_top": "0"}, "&:hover": {"background": "var(--gray-a2)"}}
ROW_MAIN = {"display": "grid", "grid_template_columns": "44px minmax(0,1fr) auto", "column_gap": "12px",
            "row_gap": "8px", "align_items": "center", NARROW_900: {"grid_template_columns": "44px minmax(0,1fr)"}}
ROW_BADGE = {"width": "44px"}
ROW_TEXT = {"min_width": "0"}
ROW_TITLE = {"font_size": "14px", "font_weight": "600", "line_height": "1.35", "overflow_wrap": "anywhere"}
ROW_TITLE_MONO = {"font_family": "var(--code-font-family)", "font_weight": "500", "font_size": "13px"}
ROW_SUB = {"font_size": "12px", "line_height": "1.4", "color": "var(--gray-10)", "margin_top": "2px"}
ROW_ACTIONS = {"display": "flex", "align_items": "center", "justify_content": "flex-end", "gap": "6px",
               "flex_wrap": "nowrap",
               NARROW_900: {"grid_column": "2", "justify_content": "flex-start", "flex_wrap": "wrap"}}


def failure_item(badge, title, subtitle, item, title_mono: bool = False) -> rx.Component:
    """One failure row, shared by both failure cards so they line up the same:
    a fixed-width badge, the title over its subtitle, then the row's actions
    (triage, JIRA, AI analysis, report) in one line on the right. The analysis
    expands underneath, across the whole row."""
    return rx.box(
        rx.box(
            rx.center(badge, style=ROW_BADGE),
            rx.box(
                rx.text(title, style={**ROW_TITLE, **(ROW_TITLE_MONO if title_mono else {})}),
                subtitle if isinstance(subtitle, rx.Component) else rx.text(subtitle, style=ROW_SUB),
                style=ROW_TEXT,
            ),
            rx.box(
                triage_control(item),
                jira_slot(item),
                analyze_button(item, "Analyze", "AI analysis of this test case's latest failures"),
                link_button("Report", rx.icon("external-link", size=12), href=item["link"],
                            size="1", variant="outline", color_scheme="gray", style=BTN,
                            title="Open the latest report"),
                style=ROW_ACTIONS,
            ),
            style=ROW_MAIN,
        ),
        analysis_panel(item),
        style=ROW,
    )


# Chips: project, env and test type. Only the four project scales tint theirs;
# any other project keeps the plain gray chip.
CHIP = {"display": "inline-flex", "align_items": "center", "gap": "5px", "height": "20px", "padding": "0 7px",
        "border_radius": "6px", "font_size": "11.5px", "font_weight": "500", "color": "var(--gray-11)",
        "background": "var(--gray-a3)", "white_space": "nowrap"}
TINTED_CHIPS = ["blue", "violet", "teal", "pink"]


def row_chips(item, rest) -> rx.Component:
    """The row's details: project (in its colour), env and test type as chips,
    then the rest (result and time) as plain muted text."""
    color = item["project_color"].to(str)
    tinted = rx.match(color, *[(c, True) for c in TINTED_CHIPS], False)
    return rx.box(
        rx.box(
            # The dot only has a colour on the tinted chips, as before.
            rx.box(style={"width": "6px", "height": "6px", "border_radius": "50%",
                          "background": rx.cond(tinted, "var(--c9)", "transparent")}),
            item["project_label"],
            style={**scale_vars(color), **CHIP,
                   "background": rx.cond(tinted, "var(--c3)", "var(--gray-a3)"),
                   "color": rx.cond(tinted, "var(--c11)", "var(--gray-11)")},
        ),
        rx.box(item["env_label"], style={**CHIP, "font_family": "var(--code-font-family)", "font_weight": "600",
                                         "letter_spacing": ".03em", "background": "var(--blue-a3)",
                                         "color": "var(--blue-11)"}),
        rx.box(item["test_label"], style=CHIP),
        # ROW_SUB, but beside the chips instead of under the title.
        rx.text(rest, style={"font_size": "12px", "line_height": "1.4", "color": "var(--gray-10)", "margin": "0 0 0 2px"}),
        style={"display": "flex", "flex_wrap": "wrap", "align_items": "center", "gap": "6px", "margin_top": "5px"},
    )


def analyze_button(item, label: str, tip: str) -> rx.Component:
    """The one AI button on a line. Its chevron points down like the Triage
    menu's, and up while the analysis is open."""
    return rx.tooltip(
        rx.button(
            rx.icon("sparkles", size=13), label,
            rx.icon(rx.cond(item["open"], "chevron-up", "chevron-down"), size=12),
            on_click=ReportsState.toggle_analysis(item["id"]),
            size="1", variant=rx.cond(item["open"], "solid", "soft"), color_scheme="violet",
            aria_expanded=rx.cond(item["open"], "true", "false"), aria_controls="ai-" + item["id"].to(str),
            style=BTN,
        ),
        content=tip,
    )


def case_line(case) -> rx.Component:
    """One failing test case of a run, with the case's own actions: triage (it
    carries over to the case's next failures), JIRA and Analyze."""
    return rx.box(
        rx.box(
            # Orange until the case is triaged, then gray.
            rx.box(style={"width": "8px", "height": "8px", "border_radius": "50%",
                          "background": rx.cond(case["triage"] == "", "var(--orange-9)", "var(--gray-8)")}),
            rx.box(
                rx.text(case["name"], style={"font_family": "var(--code-font-family)", "font_size": "12.5px",
                                             "font_weight": "500", "overflow_wrap": "anywhere"}),
                rx.text(case["recent"], style=ROW_SUB),
                style=ROW_TEXT,
            ),
            rx.box(
                triage_control(case),
                jira_slot(case),
                analyze_button(case, "Analyze", "AI analysis of this test case's failure"),
                style=ROW_ACTIONS,
            ),
            style={"display": "grid", "grid_template_columns": "14px minmax(0,1fr) auto", "column_gap": "10px",
                   "align_items": "center", NARROW_900: {"grid_template_columns": "14px minmax(0,1fr)"}},
        ),
        analysis_panel(case, in_case=True),
        # A dashed line between cases.
        style={"padding": "6px 0", "& + &": {"border_top": "1px dashed var(--gray-a4)"}},
    )


def run_cases(item) -> rx.Component:
    """The run's failing cases, under a toggle that folds them away and says how
    far their triage has got; or why there are none. Both line up with the
    run's text, and go full width below 900px."""
    is_open = item["cases_open"].to(bool)
    list_id = "cases-" + item["id"].to(str)
    return rx.cond(
        item["case_count"].to(int) > 0,
        rx.fragment(
            rx.el.button(
                rx.icon("chevron-down", size=14, style=fold_style(is_open)),
                item["cases_label"],
                rx.el.span("· ", item["triage_progress"],
                           style={"color": rx.cond(item["triage_state"] == "done", "var(--gray-10)", "var(--orange-11)")}),
                on_click=ReportsState.toggle_run_cases(item["id"], is_open),
                type="button",
                aria_expanded=rx.cond(is_open, "true", "false"),
                aria_controls=list_id,
                style={"all": "unset", "box_sizing": "border-box", "display": "inline-flex", "align_items": "center",
                       "gap": "4px", "margin": "6px 0 0 50px", "padding": "2px 6px", "border_radius": "6px",
                       "font_size": "12px", "color": "var(--gray-11)", "cursor": "pointer",
                       "&:hover": {"background": "var(--gray-a3)", "color": "var(--gray-12)"}, **focus_ring("1px"),
                       NARROW_900: {"margin_left": "-6px"}},
            ),
            rx.cond(is_open, rx.box(rx.foreach(item["cases"].to(list[dict[str, Any]]), case_line),
                                    id=list_id,
                                    style={"margin": "4px 0 2px 56px", "border_left": "2px solid var(--gray-a4)",
                                           "padding_left": "12px", NARROW_900: {"margin_left": "0"}})),
        ),
        # Nothing to triage: the report's summary doesn't name its failing cases.
        rx.box(
            rx.icon("info", size=13),
            rx.text("This report doesn't name its failing test cases, so they can't be triaged here. "
                    "Open the report to see them."),
            style={"display": "flex", "align_items": "center", "gap": "6px", "margin": "8px 0 2px 56px",
                   "font_size": "12px", "color": "var(--gray-10)", NARROW_900: {"margin_left": "0"}},
        ),
    )


def failure_row(item: dict) -> rx.Component:
    """One failed run: where it ran, how many of its tests failed and when, and
    its report. What to do lives on each failing case underneath. Only a run with
    several cases gets its own analysis (what they have in common), since for one
    case it would repeat the case's own."""
    several = item["case_count"].to(int) > 1
    # A run whose cases are all triaged has a quieter title.
    done = item["triage_state"] == "done"
    return rx.box(
        rx.box(
            rx.center(rx.icon("circle-x", size=16), style={**ROW_BADGE, "color": "var(--red-10)"}),
            rx.box(rx.text(item["where"], style={**ROW_TITLE, "color": rx.cond(done, "var(--gray-11)", "inherit")}),
                   rx.text(item["detail"], style=ROW_SUB), style=ROW_TEXT),
            rx.box(
                # No named cases: the run-level analysis is the only one there is.
                rx.cond(several | (item["case_count"].to(int) == 0),
                        analyze_button(item, "Analyze run", "AI analysis of the whole run: what its failures have in common")),
                link_button("Report", rx.icon("external-link", size=12), href=item["link"],
                            size="1", variant="outline", color_scheme="gray", style=BTN,
                            title="Open this run's report"),
                style=ROW_ACTIONS,
            ),
            style=ROW_MAIN,
        ),
        analysis_panel(item),
        run_cases(item),
        style=ROW,
    )


def failures_card() -> rx.Component:
    return collapsible_card(
        "recent", "circle-x", "red",
        "Recent failures",
        rx.cond(
            ReportsState.failed_run_count > 8,
            "Latest 8 of " + ReportsState.failed_run_count.to_string() + " failed runs",
            ReportsState.failed_run_count.to_string() + " failed runs in this range",
        ),
        rx.cond(
            ReportsState.failed_run_count > 0,
            rx.box(rx.foreach(ReportsState.failures, failure_row), width="100%"),
            all_clear("No failed runs in this range"),
        ),
    )


def eval_scores_chart() -> rx.Component:
    return dash_card(
        "gauge", "teal",
        "Eval score trend",
        "Agent score per run · higher is better",
        rx.cond(
            ReportsState.eval_points.length() > 0,
            rx.recharts.line_chart(
                rx.recharts.cartesian_grid(stroke=GRID, vertical=False),
                rx.foreach(
                    ReportsState.eval_series,
                    lambda s: rx.recharts.line(
                        data_key=s["name"],
                        name=s["name"],
                        stroke=s["color"],
                        stroke_width=2,
                        type_="linear",
                        connect_nulls=True,
                        dot={"r": 3, "fill": s["color"], "stroke": "var(--gray-2)", "strokeWidth": 1.5},
                    ),
                ),
                rx.recharts.x_axis(data_key="when", tick=TICK, tick_line=False, custom_attrs=AXIS_LINE, min_tick_gap=24),
                rx.recharts.y_axis(domain=[0, 1], ticks=[0, 0.25, 0.5, 0.75, 1], tick=TICK, tick_line=False, axis_line=False, width=40),
                rx.recharts.graphing_tooltip(**TOOLTIP, cursor={"stroke": "var(--gray-a7)"}),
                rx.recharts.legend(icon_type="plainline", custom_attrs={"wrapperStyle": {"fontSize": "12px", "color": "var(--gray-11)"}}),
                data=ReportsState.eval_points,
                height=260,
                width="100%",
                margin={"top": 10, "right": 16, "left": 0, "bottom": 0},
            ),
            empty_note("No eval reports in this range"),
        ),
    )


def frequent_failure_row(item: dict) -> rx.Component:
    return failure_item(
        rx.box(item["count"], title=item["detail"],
               style={"min_width": "32px", "height": "24px", "padding": "0 8px", "border_radius": "999px",
                      "display": "inline-flex", "align_items": "center", "justify_content": "center",
                      "font_size": "12px", "font_weight": "700", "color": "var(--red-11)",
                      "background": "var(--red-a3)"}),
        item["name"],
        row_chips(item, item["detail"]),
        item,
        title_mono=True,
    )


def frequent_failures_card() -> rx.Component:
    return collapsible_card(
        "frequent", "triangle-alert", "amber",
        "Frequent failures that need attention",
        rx.cond(
            ReportsState.frequent_failures.length() > 0,
            ReportsState.frequent_failures.length().to_string() + " test cases failing in 2+ runs, most failures first",
            "Test cases failing in 2+ runs",
        ),
        rx.cond(
            ReportsState.frequent_failures.length() > 0,
            rx.box(rx.foreach(ReportsState.frequent_failures, frequent_failure_row), width="100%"),
            all_clear("No test case failed more than once in this range"),
        ),
    )


COV_MARK = {"width": "28px", "height": "28px", "margin": "0 auto", "border_radius": "50%"}


def coverage_cell(covered) -> rx.Component:
    return rx.table.cell(
        rx.cond(
            covered == "yes",
            rx.center(rx.icon("circle-check", size=18), role="img", aria_label="Covered",
                      title="Covered: has uploaded reports",
                      style={**COV_MARK, "background": "var(--green-3)", "color": "var(--green-11)"}),
            rx.center(rx.icon("circle-x", size=18), role="img", aria_label="Not covered",
                      title="Not covered: no reports yet",
                      style={**COV_MARK, "background": "var(--red-3)", "color": "var(--red-11)"}),
        ),
        text_align="center",
    )


def coverage_card() -> rx.Component:
    return dash_card(
        "shield-check", "green",
        "Test coverage",
        "Which types of test each project has reported, in any env and at any time",
        rx.box(
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("Project"),
                    *[rx.table.column_header_cell(label, text_align="center") for label in TEST_LABELS.values()],
                )),
                rx.table.body(rx.foreach(
                    ReportsState.coverage,
                    lambda row: rx.table.row(
                        rx.table.row_header_cell(row["project"], white_space="nowrap"),
                        *[coverage_cell(row[test]) for test in TEST_LABELS],
                        align="center",
                    ),
                )),
                size="2",
                width="100%",
            ),
            overflow_x="auto",
        ),
        rx.hstack(
            rx.hstack(rx.icon("circle-check", size=14, color="var(--green-11)"), rx.text("covered", size="1", color=MUTED),
                      spacing="1", align="center"),
            rx.hstack(rx.icon("circle-x", size=14, color="var(--red-11)"), rx.text("no reports yet", size="1", color=MUTED),
                      spacing="1", align="center"),
            rx.text("· Pick a project, env or test above to drill in", size="1", color=MUTED),
            spacing="3", align="center", wrap="wrap", margin_top="10px",
        ),
    )


def two_columns(left, right, wide_left: bool) -> rx.Component:
    # One column on narrow screens; from 1024px two, the left one wider if wide_left.
    wide = "minmax(0,1.55fr) minmax(0,1fr)" if wide_left else "repeat(2,minmax(0,1fr))"
    return rx.box(left, right, style={"display": "grid", "grid_template_columns": "minmax(0,1fr)", "gap": "12px",
                                      "width": "100%", WIDE_1024: {"grid_template_columns": wide}})


def insights_section() -> rx.Component:
    return rx.vstack(
        two_columns(pass_rate_trend_chart(), pass_rate_by_group_chart(), wide_left=True),
        # Full width, one under the other: a failure row carries a title, its
        # triage, two buttons and an expanding analysis, which half a page can't fit.
        rx.cond(ReportsState.show_eval_trend, eval_scores_chart(), frequent_failures_card()),
        failures_card(),
        spacing="3",
        width="100%",
    )


def load_status() -> rx.Component:
    return rx.cond(
        ReportsState.loading,
        rx.hstack(
            rx.spinner(size="1"),
            rx.text(
                # First load has nothing on screen yet; a refresh keeps the old data visible.
                rx.cond(ReportsState.loaded, "Refreshing…", "Loading…"),
                rx.cond(
                    ReportsState.loading_total > 0,
                    rx.text.span(
                        " reading " + ReportsState.loading_done.to_string() + " / " + ReportsState.loading_total.to_string() + " reports"
                    ),
                    rx.text.span(" listing S3"),
                ),
                size="2",
                color=MUTED,
            ),
            align="center",
            spacing="2",
        ),
        rx.text(
            ReportsState.report_count.to_string() + " reports",
            rx.cond(ReportsState.loaded_at != "", " · updated " + ReportsState.loaded_at, ""),
            size="2",
            color=MUTED,
        ),
    )


def insights_skeleton() -> rx.Component:
    # Same grid as insights_section, so the page doesn't jump when data arrives.
    def block(height: str) -> rx.Component:
        return rx.skeleton(rx.box(height=height, **PANEL), loading=True, width="100%")

    return rx.vstack(
        two_columns(block("300px"), block("300px"), wide_left=True),
        block("220px"),
        block("300px"),
        spacing="3",
        width="100%",
    )


def hero() -> rx.Component:
    # The same gradient banner as the other tabs (ui.HERO), with this page's
    # headline numbers: they follow the filters above it.
    def stat(s) -> rx.Component:
        # Arrow and colour say which way it moved and whether that's good:
        # green better, red worse, grey neutral (Reports) or unchanged.
        change = rx.box(
            rx.cond(
                s["direction"] != "",
                rx.box(
                    rx.match(
                        s["direction"],
                        ("up", rx.icon("arrow-up-right", size=13)),
                        ("down", rx.icon("arrow-down-right", size=13)),
                        rx.icon("equal", size=13),
                    ),
                    rx.text(s["change"]),
                    style={"display": "inline-flex", "align_items": "center", "gap": "4px", "padding": "1px 8px 1px 6px",
                           "border_radius": "999px", "font_size": "12px", "font_weight": "700", "line_height": "18px",
                           "white_space": "nowrap",
                           "background": rx.match(s["tone"], ("good", "#dcfce7"), ("bad", "#fecaca"), "rgba(255,255,255,.22)"),
                           "color": rx.match(s["tone"], ("good", "#166534"), ("bad", "#991b1b"), "#fff")},
                ),
            ),
            rx.text(s["note"], style={"font_size": "12px", "opacity": ".85", "white_space": "normal", "overflow_wrap": "anywhere"}),
            style={"display": "flex", "flex_wrap": "wrap", "align_items": "center", "column_gap": "6px", "row_gap": "3px",
                   "margin_top": "6px", "min_width": "0"},
        )
        red = s["color"] == "red"
        return rx.box(
            rx.cond(
                s["spark"] != "",
                # A faint sparkline of the range, behind the numbers on the right.
                rx.el.svg(
                    rx.el.path(d=s["spark"] + " L120,40 L0,40 Z",
                               style={"fill": rx.cond(red, "rgba(252,165,165,.10)", "rgba(255,255,255,.07)"), "stroke": "none"}),
                    rx.el.path(d=s["spark"], style={"fill": "none", "stroke": rx.cond(red, "#fca5a5", "rgba(255,255,255,.85)"),
                                                    "stroke_width": "1.6", "vector_effect": "non-scaling-stroke"}),
                    view_box="0 0 120 40", preserve_aspect_ratio="none", aria_hidden="true",
                    style={"position": "absolute", "right": "12px", "top": "14px", "width": "30%", "height": "24px",
                           "opacity": ".45", "pointer_events": "none"},
                ),
            ),
            # A glassy icon tile that glows in the stat's colour; the icon is a pale tint of it.
            rx.center(
                rx.icon(s["icon"], size=18),
                style={**scale_vars(s["color"].to(str)), "position": "relative", "width": "44px", "height": "44px",
                       "border_radius": "12px", "color": "#fff",
                       "background": "linear-gradient(160deg,rgba(255,255,255,.28),rgba(255,255,255,.08))",
                       "border": "1px solid rgba(255,255,255,.3)",
                       "box_shadow": "inset 0 1px 0 rgba(255,255,255,.35),0 0 18px -4px var(--c9)",
                       "& svg": {"color": rx.match(s["color"], ("green", "#bbf7d0"), ("blue", "#bfdbfe"), ("red", "#fecaca"),
                                                   ("indigo", "#c7d2fe"), "#fff"),
                                 "filter": "drop-shadow(0 0 6px var(--c9))"}},
            ),
            rx.box(
                rx.text(s["value"], style={"font_size": "26px", "font_weight": "700", "line_height": "1.1",
                                           "letter_spacing": "-.02em"}),
                rx.text(s["label"], style={"font_size": "13px", "opacity": ".85", "margin_top": "1px"}),
                change,
                min_width="0",
                position="relative",
            ),
            # Soft "glass" tile: icon, value, label and the change, over the sparkline.
            style={"position": "relative", "overflow": "hidden", "display": "grid",
                   "grid_template_columns": "44px minmax(0,1fr)", "gap": "14px", "align_items": "center",
                   "padding": "14px 16px", "border_radius": "14px", "background": "rgba(255,255,255,.10)",
                   "border": "1px solid rgba(255,255,255,.18)", "backdrop_filter": "blur(6px)"},
        )

    return rx.box(
        rx.box(
            rx.badge(rx.icon("chart-column", size=12), "Dashboard · Test results", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Test results ", rx.el.span("across every project", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Every report the test pipelines upload to S3: pass rates, trends, what's failing and why. "
                    "Running and watching the CI pipelines is on the GitOps tab.", size="3", opacity="0.88", max_width="560px"),
            rx.hstack(
                rx.button(
                    rx.link(rx.icon("play", size=15), "Run or check workflows", href="/gitops#ga-workflows"),
                    as_child=True,
                    title="Start a new run or see recent runs, on the GitOps tab",
                    cursor="pointer", style=HERO_BTN,
                ),
                spacing="2", margin_top="20px", wrap="wrap",
            ),
        ),
        # Only once reports have loaded: before that the stats would be zeros that look like real data.
        rx.cond(ReportsState.loaded,
                rx.grid(rx.foreach(ReportsState.stats, stat), columns=rx.breakpoints(initial="1", xs="2"), spacing="3")),
        # The shared banner gives its right column 1fr of 2.4; these stats need about half the width.
        style={**HERO, WIDE_901: {"grid_template_columns": "minmax(0,1fr) minmax(0,1fr)"}},
    )


def filters() -> rx.Component:
    # Sticky under the top bar, like the GitHub Actions tab's filter row; in
    # the two-row header (1100px and below) it scrolls with the page.
    return rx.hstack(
        filter_select(
            ReportsState.projects, ReportsState.project_filter, ReportsState.set_project_filter, "All projects", "", project_label,
            aria_label="Project",
        ),
        filter_select(ReportsState.envs, ReportsState.env_filter, ReportsState.set_env_filter, "All envs", "Env: ", env_label,
                      aria_label="Environment"),
        filter_select(
            ReportsState.tests, ReportsState.test_filter, ReportsState.set_test_filter, "All tests", "Tests: ", test_label,
            aria_label="Test type",
        ),
        days_select(),
        rx.spacer(),
        load_status(),
        rx.button(rx.icon("refresh-cw", size=14), "Refresh", on_click=ReportsState.refresh, loading=ReportsState.loading,
                  variant="soft"),
        align="center", wrap="wrap", spacing="3", width="100%",
        style={"position": "sticky", "top": "var(--portal-header-height,52px)", "z_index": "20", "padding": "10px 0",
               "margin_bottom": "16px", "background": "color-mix(in srgb,var(--color-background) 88%,transparent)",
               "backdrop_filter": "blur(8px)", COMPACT: {"position": "static"}},
    )


def report_list_body() -> rx.Component:
    """The Reports page's list and embedded viewer."""
    return rx.box(
        rx.cond(ReportsState.selected_url != "", rx.box(report_viewer(), margin_bottom="16px")),
        rx.cond(
            ReportsState.loaded,
            rx.cond(
                ReportsState.report_count > 0,
                rx.fragment(reports_table(), table_footer()),
                rx.callout("No reports match these filters. Try another project, environment, test type or date range.",
                           icon="file-search", width="100%"),
            ),
            table_skeleton(),
        ),
        width="100%",
    )


def no_access_notice() -> rx.Component:
    """Shown instead of the data to someone who may see no project: signed out,
    or a User who isn't on a team yet. Same wording as the GitHub Actions tab."""
    return rx.box(
        rx.hstack(
            rx.center(rx.icon("lock", size=22), width="44px", height="44px", border_radius="12px",
                      background="var(--amber-3)", color="var(--amber-11)", flex_shrink="0"),
            rx.vstack(
                rx.cond(
                    ReportsState.signed_in,
                    rx.fragment(
                        rx.text("No projects to show yet", weight="bold", size="4"),
                        rx.text("You see the reports of the teams you're a member of, and you aren't on any team "
                                "yet. Ask a portal admin to add you to your team on the Access tab.",
                                size="2", color="var(--gray-11)"),
                    ),
                    rx.fragment(
                        rx.text("Sign in to see test reports", weight="bold", size="4"),
                        rx.text("Each project's reports are shown to the team that owns it. Sign in with Okta to "
                                "see your team's reports. If you still see nothing, ask a portal admin to add you "
                                "to your team on the Access tab.", size="2", color="var(--gray-11)"),
                    ),
                ),
                spacing="1",
            ),
            align="center", spacing="4",
        ),
        padding="24px",
        width="100%",
        **PANEL,
    )


def access_note() -> rx.Component:
    """A short line under the filters when the user sees only some projects."""
    return rx.cond(
        ReportsState.access_checked & ~ReportsState.sees_all & ~ReportsState.no_access,
        rx.hstack(
            rx.icon("eye", size=13, color=MUTED),
            rx.text("Showing your team's projects: ",
                    rx.text.strong(ReportsState.allowed_project_labels), size="1", color=MUTED),
            align="center", spacing="2", margin_bottom="12px",
        ),
    )


def dashboard_tab() -> rx.Component:
    return wide_page(
        rx.cond(
            ReportsState.no_access,
            no_access_notice(),
            rx.fragment(
                # Filters first: everything below them, the banner's numbers included, follows them.
                filters(),
                access_note(),
                hero(),
                dashboard_body(),
            ),
        ),
    )


def report_errors() -> rx.Component:
    return rx.fragment(
        rx.cond(
            ReportsState.error != "",
            rx.callout(ReportsState.error, icon="triangle_alert", color_scheme="red", width="100%"),
        ),
        rx.cond(
            ReportsState.triage_error != "",
            rx.callout(ReportsState.triage_error, icon="triangle_alert", color_scheme="amber", size="1", width="100%"),
        ),
    )


def reports_hero() -> rx.Component:
    return rx.box(
        rx.box(
            rx.badge(rx.icon("file-text", size=12), "Reports · Test runs", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Test reports ", rx.el.span("in one place", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Browse your teams' test reports by project, environment and test type, and open the full report.",
                    size="3", opacity="0.88", max_width="560px"),
        ),
        style={**HERO, "grid_template_columns": "minmax(0,1fr)"},
    )


def reports_tab() -> rx.Component:
    return wide_page(
        rx.cond(
            ReportsState.no_access,
            no_access_notice(),
            rx.fragment(
                filters(),
                access_note(),
                reports_hero(),
                rx.vstack(
                    report_errors(),
                    dash_card(
                        "file-text", "blue", "Test reports",
                        ReportsState.report_count.to_string() + " reports in the selected range, newest first",
                        report_list_body(),
                    ),
                    spacing="4", width="100%",
                ),
            ),
        ),
    )


def dashboard_body() -> rx.Component:
    return rx.box(
        rx.vstack(
            report_errors(),
            rx.cond(ReportsState.show_coverage, coverage_card()),
            rx.cond(ReportsState.loaded, insights_section(), insights_skeleton()),
            spacing="4",
            width="100%",
        ),
        width="100%",
    )
