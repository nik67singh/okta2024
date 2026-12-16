"""Performance tab: every project's Locust load-test runs in one place.

Each project's Locust stack saves its runs to its own S3 bucket (see
locust_reports.py). This tab lists them, scoped like the Dashboard: a User
sees the runs of the projects their teams own, an Admin sees all, and a
report is only linked after the access check (re-run in every handler).

Runs are configured and controlled here through each project's private Locust
API. The existing masters/workers still execute the tests and publish reports.
"""

import asyncio
import math
import time
import uuid
from datetime import datetime, timedelta, timezone

import reflex as rx
from reflex_base.vars.base import Var

from tdi_portal import locust_reports, locust_runner
from tdi_portal.auth import UserState
from tdi_portal.pages.dashboard import (
    ALL, MUTED, TABLE_PAGE_SIZE, _page_window, _project_label, dash_card, empty_note,
    filter_select, project_label, table_footer,
)
from tdi_portal.pages.onboarding import hero_stat
from tdi_portal.roles import known_projects, team_for_project
from tdi_portal.ui import COMPACT, GRAD_TEXT, HERO, HERO_BADGE, PANEL, ReportFrame, overlay_loader, scale_vars, wide_page

RANGES = [("1", "Last 24 hours"), ("7", "Last 7 days"), ("30", "Last 30 days"), (ALL, "All time")]
DEFAULT_DAYS = ALL
DOUBLE_CLICK_SECONDS = 2.0  # a second View within this long of signing is the same click
PREVIEW_RENEW_SECONDS = locust_reports.URL_EXPIRY_SECONDS - 60  # a preview older than this is closed on page entry
RUN_PROJECTS = ("external_cs", "okta_one")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
LOG_SHOWN = 200
ACTIVE_STATES = frozenset({"accepted", "configuring", "preparing", "waiting", "waiting_workers", "spawning", "running", "stopping", "finalizing"})
TERMINAL_STATES = frozenset({"completed", "stopped", "failed", "cancelled", "error"})
# Status badge colours: getting ready (violet), started (cyan), running (blue),
# winding down (orange), then green/gray/red for how it ended.
STATE_COLORS = {
    "accepted": "violet", "configuring": "violet", "preparing": "violet", "waiting": "violet", "waiting_workers": "violet",
    "spawning": "cyan",
    "running": "blue",
    "stopping": "orange", "finalizing": "orange",
    "completed": "green",
    "stopped": "gray",
    "failed": "red", "cancelled": "red", "error": "red",
}
STAGE_FIELDS = {"rps": ("target_rps", "ramp_seconds", "hold_seconds"), "stress": ("users", "duration", "spawn_rate")}
MAX_STAGES = locust_runner.MAX_STAGES

# Like GitOps: the timer exists only while its dialog is mounted, and never polls a hidden browser tab.
RUNNER_POLL_JS = Var(_js_expr=(
    "(() => { const btn = document.getElementById('performance-run-poll');"
    " if (!btn || btn.dataset.on) return; btn.dataset.on = '1';"
    " const tick = () => {"
    "  if (!document.body.contains(btn)) { clearInterval(id); document.removeEventListener('visibilitychange', vis); return; }"
    "  if (document.visibilityState === 'visible') btn.click(); };"
    " const id = setInterval(tick, 5000);"
    " const vis = () => { if (document.visibilityState === 'visible') tick(); };"
    " document.addEventListener('visibilitychange', vis); })"
))


def _plain(value) -> str:
    """A number as the runner holds it. Round-trip text, so 1000001 stays 1000001 and
    0.123456789 stays 0.123456789 (the :g format keeps six digits and would change them
    on Start); only a needless ".0" is dropped, so 30.0 shows as 30."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _stage_number(value: str, label: str, *, integer: bool = False, zero: bool = False) -> float | int:
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be a number.") from None
    if not math.isfinite(number) or number < 0 or (not zero and number == 0):
        raise ValueError(f"{label} must be a finite {'non-negative' if zero else 'positive'} number.")
    if integer and not number.is_integer():
        raise ValueError(f"{label} must be a whole number.")
    return int(number) if integer else number

def _read_live(project: str):
    """Live metrics and logs are read-only extras: an older runner or a failed read
    must never block status, Start or Stop. Returns (metrics, error, logs, error)."""
    results = []
    for read, label in ((locust_runner.get_metrics, "Live stats"), (locust_runner.get_logs, "Logs")):
        try:
            results += [read(project), ""]
        except locust_runner.RunnerError as error:
            results += [None, f"{label} unavailable: {error}"]
        except Exception:  # noqa: BLE001 - never publish raw remote errors
            results += [None, f"{label} unavailable."]
    return tuple(results)


def _label(project: str) -> str:
    return _project_label(project)


def _since(days: str) -> str:
    """Start of a "Last x days" range as a UTC "YYYY-MM-DDTHH:MM:SS"; "" = all time."""
    if days == ALL:
        return ""
    return (datetime.now(timezone.utc) - timedelta(days=int(days))).strftime("%Y-%m-%dT%H:%M:%S")


def _envs(runs: list[dict], project: str, days: str) -> set[str]:
    """The environments with runs for this project filter and date range."""
    since = _since(days)
    return {r["env"] for r in runs if project in (ALL, r["project"]) and r["started"][:19] >= since}


def _when(iso: str) -> str:
    """A run's start as "2026-10-21 13:48 UTC"."""
    try:
        return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return iso


def _duration(seconds: int) -> str:
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes}m {secs}s" if minutes else f"{secs}s"


class PerformanceState(rx.State):
    # Every project's runs, kept on the server; `_runs` is what this user may see.
    _all_runs: list[dict] = []
    _runs: list[dict] = []
    allowed_projects: list[str] = []
    access_checked: bool = False
    signed_in: bool = False
    loaded: bool = False
    loading: bool = False
    loaded_at: str = ""
    error: str = ""
    project_filter: str = ALL
    env_filter: str = ALL
    days_filter: str = DEFAULT_DAYS
    table_page: int = 1
    selected_run: str = ""
    selected_url: str = ""
    selected_link: str = ""  # permanent portal URL; the preview still uses S3
    _signed_at: float = 0.0  # when selected_url was signed (time.time), server-side only
    _loaded_since: str = ""  # cutoff of the data last read; meaningful once `loaded` ("" = all time)
    _incomplete: bool = False  # the last read missed a project (e.g. its S3 listing failed)
    opening_run: str = ""  # the run whose View is being signed (its button spins)
    viewer_loading: bool = False  # the open report is still loading (from S3, via the portal) into its frame
    _linked_run: str = ""  # the ?run= link already opened, so a re-render doesn't reopen it
    _linked_widened: str = ""  # the ?run= link whose date range was already widened once

    run_open: bool = False
    run_project: str = ""
    run_connected: bool = False
    run_loading: bool = False
    run_busy: bool = False
    run_polling: bool = False
    run_error: str = ""
    run_poll_error: str = ""
    run_stale: bool = False
    run_unknown: bool = False
    run_may_trigger: bool = False
    run_may_stop: bool = False
    run_environment: str = ""
    run_environments: list[str] = []
    run_mode: str = "rps"
    run_one_shot: bool = False
    run_rps_stages: list[dict[str, str]] = []
    run_stress_stages: list[dict[str, str]] = []
    run_limits: str = ""
    run_warning: str = ""
    run_confirmed: bool = False
    run_stop_confirmed: bool = False
    current_run: dict[str, str] = {}
    run_workers: str = ""
    run_workers_ready: int = 0
    run_workers_expected: int = 0
    run_updated_at: str = ""
    # Read-only live data; a failed read keeps the last values and says so.
    run_metrics: dict[str, str] = {}
    run_metrics_error: str = ""
    run_logs: list[dict[str, str]] = []
    run_logs_error: str = ""
    run_log_level: str = ALL
    run_log_source: str = ALL
    run_log_search: str = ""
    run_safety: dict[str, str] = {}
    _run_defaults: dict = {}
    _live_busy: bool = False
    _run_revision: str = ""
    _run_generation: int = 0
    _run_actor: str = ""
    _run_admin: bool = False
    _run_instance: str = ""
    _run_stop_id: str = ""
    _run_pending: dict[str, dict[str, str]] = {}
    _run_report_checks: dict[str, tuple[int, float]] = {}

    # ---- access: the same rule as the Dashboard and GitHub Actions tabs ----

    async def _allowed(self) -> list[str]:
        """Projects this user may see, from their current grants (re-read from
        the database, so access changed on the Access tab applies at once)."""
        user = await self.get_state(UserState)
        user.refresh_grants()
        self.signed_in = bool(user.email)
        projects = {r["project"] for r in self._all_runs} | set(locust_reports.buckets()) | known_projects()
        return sorted(p for p in projects if user.can_see_team(team_for_project(p)))

    def _rescope(self, allowed: list[str], clamp_page: bool = True):
        """Show only the runs of projects this user may see, and reset filters
        or a selection that point at one they can no longer see. `clamp_page=False`
        leaves a page past the end for the caller to bound against its own target."""
        visible = set(allowed)
        if visible != set(self.allowed_projects):
            self.table_page = 1
        self.allowed_projects, self.access_checked = allowed, True
        self._runs = [r for r in self._all_runs if r["project"] in visible]
        if self.project_filter != ALL and self.project_filter not in visible:
            self.project_filter, self.env_filter = ALL, ALL
        self._drop_missing_env()
        selected = next((r for r in self._all_runs if r["run_id"] == self.selected_run), None)
        if self.selected_run and (selected is None or selected["project"] not in visible):
            self.selected_run = self.selected_url = self.selected_link = ""
        if self.run_project and self.run_project not in visible:
            self._clear_run()
        if clamp_page:
            self.table_page = max(1, min(self.table_page, self.page_count))

    def _drop_missing_env(self):
        """An environment the options no longer offer falls back to All, so the
        select never shows a blank choice over an empty table."""
        if self.env_filter != ALL and self.env_filter not in _envs(self._runs, self.project_filter, self.days_filter):
            self.env_filter = ALL

    @rx.var
    def no_access(self) -> bool:
        return self.access_checked and not self.allowed_projects

    @rx.var
    def sees_all(self) -> bool:
        """Same rule as the Dashboard: every project with a load-test bucket is visible."""
        return set(locust_reports.buckets()) <= set(self.allowed_projects)

    @rx.var
    def allowed_project_labels(self) -> str:
        return ", ".join(_label(p) for p in self.allowed_projects if p in locust_reports.buckets())

    @rx.var
    def project_options(self) -> list[str]:
        # A configured project stays selectable even when it has no runs in this range.
        return [ALL] + sorted(set(self.allowed_projects) & set(locust_reports.buckets()))

    @rx.var
    def env_options(self) -> list[str]:
        return [ALL] + sorted(_envs(self._runs, self.project_filter, self.days_filter))

    @rx.var
    def _filtered(self) -> list[dict]:
        # The range also narrows what's already loaded: a longer range was read
        # earlier, and narrowing it needs no new read.
        since = _since(self.days_filter)
        return [
            r for r in self._runs
            if self.project_filter in (ALL, r["project"]) and self.env_filter in (ALL, r["env"])
            and r["started"][:19] >= since
        ]

    @rx.var
    def rows(self) -> list[dict[str, str]]:
        """The current page's rows as display text, newest first."""
        start = (self.table_page - 1) * TABLE_PAGE_SIZE
        return [
            {
                "run_id": r["run_id"],
                "started": _when(r["started"]),
                "project": r["project"],
                "logs_link": locust_reports.logs_link(r["project"], r["run_id"]),
                "project_label": _label(r["project"]),
                "env": r["env"],
                "mode": r["mode"],
                "peak_rps": f"{r['peak_rps']:g}",
                "p95": f"{r['p95_ms'] / 1000:.1f}s" if r["p95_ms"] >= 1000 else f"{r['p95_ms']}ms",
                "success": f"{r['success_rate']:g}%",
                "healthy": "yes" if r["healthy"] else "no",
                "failures": f"{r['total_failures']:,} of {r['total_sent']:,}",
                "duration": _duration(r["duration_s"]),
            }
            for r in self._filtered[start : start + TABLE_PAGE_SIZE]
        ]

    @rx.var
    def run_count(self) -> int:
        return len(self._filtered)

    @rx.var
    def page_count(self) -> int:
        return max(1, -(-self.run_count // TABLE_PAGE_SIZE))

    @rx.var
    def page_numbers(self) -> list[int]:
        return _page_window(self.table_page, self.page_count)

    @rx.var
    def page_summary(self) -> str:
        first = (self.table_page - 1) * TABLE_PAGE_SIZE + 1 if self.run_count else 0
        last = min(self.table_page * TABLE_PAGE_SIZE, self.run_count)
        return f"Showing {first}–{last} of {self.run_count} reports"

    @rx.var
    def stats(self) -> list[dict[str, str]]:
        """The hero's four numbers, for the runs the filters leave."""
        runs = self._filtered
        latest = runs[0] if runs else None
        worst = max((r["p95_ms"] for r in runs), default=0)
        return [
            {"label": "Runs", "value": str(len(runs)), "icon": "gauge", "color": "blue"},
            {"label": "Latest success", "value": f"{latest['success_rate']:g}%" if latest else "—",
             "icon": "circle-check", "color": "green"},
            {"label": "Peak RPS", "value": f"{max((r['peak_rps'] for r in runs), default=0):g}" if runs else "—",
             "icon": "activity", "color": "indigo"},
            {"label": "Worst p95", "value": (f"{worst / 1000:.1f}s" if worst >= 1000 else f"{worst}ms") if runs else "—",
             "icon": "timer", "color": "orange"},
        ]

    @rx.var
    def runner_projects(self) -> list[dict[str, str]]:
        return [{"project": p, "label": _label(p)} for p in self.allowed_projects if p in RUN_PROJECTS]

    @rx.var
    def run_project_label(self) -> str:
        return _label(self.run_project)

    @rx.var
    def run_active(self) -> bool:
        return self.current_run.get("state", "") in ACTIVE_STATES

    @rx.var
    def run_can_start(self) -> bool:
        return bool(self.run_connected and self._run_revision and self.run_may_trigger
                    and not (self.run_active or self.run_loading or self.run_busy or self.run_polling or self.run_stale or self.run_unknown))

    @rx.var
    def run_editable(self) -> bool:
        return self.run_can_start

    @rx.var
    def run_status_label(self) -> str:
        if self.run_unknown:
            return "Outcome unknown — reconcile before starting another test"
        state = self.current_run.get("state", "")
        if state:
            return state.replace("_", " ").capitalize()
        return "Ready for a new test" if self._run_revision and not self.run_stale else "Status not yet available"

    @rx.var
    def run_reason_label(self) -> str:
        return {"stop_requested": "Stop requested.", "external_stop": "Stopped from the external runner.",
                "worker_timeout": "The workers did not become ready in time.",
                "preparation_failed": "The runner could not prepare the test.", "start_failed": "The runner could not start the test.",
                "duration_limit": "Stopped at the runner's maximum duration.",
                "low_success_abort": "Stopped automatically: the success rate stayed below the runner's abort threshold.", "no_requests": "The test ended without sending requests.",
                "report_upload_failed": "The report upload failed.", "report_disabled": "Report generation is disabled."}.get(
                    self.current_run.get("reason", ""), "")

    @rx.var
    def run_report_label(self) -> str:
        if (self.current_run.get("report_status") == "pending" and self.run_active
                and self.current_run.get("state") != "finalizing"):
            return "The report will be published after the test finishes."
        return {"pending": "Report is still being published.", "ready": "Report published — see Load test runs below.",
                "unavailable": "The test ended, but its report could not be published.",
                "not_generated": "No report was generated for this run."}.get(self.current_run.get("report_status", ""), "")

    @rx.var
    def run_status_color(self) -> str:
        """A distinct colour per phase, so Starting, Running and Completed differ at a glance."""
        if self.run_unknown or self.run_stale:
            return "amber"
        state = self.current_run.get("state", "")
        if state:
            return STATE_COLORS.get(state, "gray")
        return "teal" if self._run_revision else "gray"  # ready for a new test

    @rx.var
    def run_safety_rows(self) -> list[dict[str, str]]:
        config = self._run_defaults
        if not config:
            return []
        limits, warnings = config["limits"], config["warnings"]
        rows = [{"label": "Max users", "value": f"{limits['max_total_users']:g}"},
                {"label": "Max duration", "value": _duration(int(limits["max_duration"]))},
                {"label": "Confirm above", "value": (f"{warnings['user_threshold']:g} users or "
                                                     f"{_duration(int(warnings['duration_threshold']))}")
                 if warnings["warn"] else "Never"}]
        if self.run_safety:
            rows.insert(0, {"label": "Auto-abort",
                            "value": (f"Below {self.run_safety['threshold']} success"
                                      if self.run_safety["abort"] == "On" else "Off")})
        return rows

    @rx.var
    def run_workers_percent(self) -> int:
        if not self.run_workers_expected:
            return 0
        return min(100, round(self.run_workers_ready / self.run_workers_expected * 100))

    @rx.var
    def run_metric_tiles(self) -> list[dict[str, str]]:
        m = self.run_metrics
        return [
            {"label": "Users", "value": m.get("users", "—"), "color": "indigo"},
            {"label": "Requests", "value": m.get("sent", "—"), "color": "blue"},
            {"label": "Success", "value": m.get("success", "—"), "color": "green"},
            {"label": "p95", "value": m.get("p95", "—"), "color": "orange"},
        ]

    @rx.var
    def run_visible_logs(self) -> list[dict[str, str]]:
        search = self.run_log_search.lower()
        return [line for line in self.run_logs
                if self.run_log_level in (ALL, line["level"]) and self.run_log_source in (ALL, line["source"])
                and (not search or search in line["text"].lower())][-LOG_SHOWN:][::-1]

    @rx.var
    def run_log_summary(self) -> str:
        return f"{len(self.run_visible_logs)} of {len(self.run_logs)} lines"

    # ---- loading ----

    @rx.event
    async def load_if_needed(self):
        self._rescope(await self._allowed())
        if self.selected_url and time.time() - self._signed_at >= PREVIEW_RENEW_SECONDS:
            # Coming back to a preview whose one-hour link has (nearly) expired:
            # close it rather than show a broken frame. View signs a new one.
            self.selected_run = self.selected_url = self.selected_link = ""
        # Also when the chosen range reaches back further than the data read: a
        # follow-up load for a widened range can be cancelled by navigating away.
        if (not self.loaded or _since(self.days_filter) < self._loaded_since) and not self.loading:
            return PerformanceState.load(False)

    @rx.event
    def refresh(self):
        return PerformanceState.load(True)

    @rx.event(background=True)
    async def load(self, force: bool = False):
        owns_load = False
        try:
            async with self:
                if self.loading:
                    return
                # Checked before `loading` is set: if the database is down, nothing is
                # left busy, so the next Refresh can retry. The state lock is held
                # throughout, so no second load can slip in between.
                try:
                    self._rescope(await self._allowed())  # access applies even if the fetch fails
                except Exception as e:  # noqa: BLE001 - e.g. a database error: say so, stay retryable
                    self.error = f"Couldn't check your access: {type(e).__name__}"
                    return
                self.loading = owns_load = True
                since = _since(self.days_filter)
            try:
                runs, errors = await asyncio.get_running_loop().run_in_executor(
                    None, lambda: locust_reports.get_runs(since, force)
                )
                failure = ""
                if errors:
                    failure = "Couldn't read the runs of " + ", ".join(_label(p) for p in sorted(errors)) + "."
            except Exception as e:  # noqa: BLE001 - any failure: show it, keep the page working
                runs, failure = None, f"Couldn't load load-test runs: {type(e).__name__}"
            async with self:
                allowed = await self._allowed()
                if runs is not None:
                    self._all_runs = runs
                    self.table_page = 1  # New runs shift every page, as on the Dashboard.
                    self.loaded, self.loaded_at = True, time.strftime("%H:%M UTC", time.gmtime())
                    self._loaded_since = since
                    self._incomplete = bool(errors)
                self.error = failure
                self._rescope(allowed)
                # A wider range chosen during the fetch still needs its older runs.
                if runs is not None and _since(self.days_filter) < since:
                    return PerformanceState.load(False)
        finally:
            # Navigation can cancel on-load tasks; the next visit must be able to retry.
            if owns_load:
                async with self:
                    self.loading = False

    # ---- filters ----

    # Each handler re-reads the user's grants first, so a team an admin removed
    # while this tab stayed open can't reveal more of its runs by paging or filtering.

    @rx.event
    async def set_project_filter(self, value: str):
        self.project_filter, self.env_filter, self.table_page = value, ALL, 1
        self._rescope(await self._allowed())  # also resets a project the user can no longer see

    @rx.event
    async def set_env_filter(self, value: str):
        self.env_filter, self.table_page = value, 1
        self._rescope(await self._allowed())

    @rx.event
    async def set_days_filter(self, value: str):
        if value not in dict(RANGES):
            return
        self.days_filter, self.table_page = value, 1
        self._rescope(await self._allowed())  # includes dropping an environment the new range lacks
        # Fetch when the loaded data doesn't cover this range, or when a project was
        # missing from it: that read covered nothing for the project, so retry it.
        if self.loaded and not self.loading and (_since(self.days_filter) < self._loaded_since or self._incomplete):
            return PerformanceState.load(False)

    @rx.event
    async def set_page(self, page: int):
        self._rescope(await self._allowed())
        self.table_page = max(1, min(page, self.page_count))

    @rx.event
    async def next_page(self):
        self._rescope(await self._allowed())
        self.table_page = min(self.table_page + 1, self.page_count)

    @rx.event
    async def previous_page(self):
        # Step back from the page the user is looking at, then bound it once: clamping
        # first would turn a stale page 3 of 2 into page 2, and Previous into page 1.
        self._rescope(await self._allowed(), clamp_page=False)
        self.table_page = max(1, min(self.table_page - 1, self.page_count))

    # ---- native runner controls ----

    def _clear_run(self):
        self._run_generation += 1
        self.run_open = self.run_connected = self.run_loading = self.run_busy = self.run_polling = False
        self.run_project = self.run_environment = self._run_revision = self._run_instance = ""
        self.run_environments, self.run_rps_stages, self.run_stress_stages = [], [], []
        self.current_run = {}
        self.run_error = self.run_poll_error = self.run_warning = self.run_limits = self.run_workers = ""
        self.run_workers_ready = self.run_workers_expected = 0
        self.run_updated_at = self.run_metrics_error = self.run_logs_error = self.run_log_search = ""
        self.run_metrics, self.run_logs, self.run_safety, self._run_defaults = {}, [], {}, {}
        self.run_log_level = self.run_log_source = ALL
        self._live_busy = False
        self.run_confirmed = self.run_stop_confirmed = self.run_stale = self.run_unknown = False
        self.run_may_trigger = self.run_may_stop = False
        self._run_actor = self._run_stop_id = ""
        self._run_admin = False

    def _run_matches(self, generation: int, project: str) -> bool:
        return self.run_open and generation == self._run_generation and project == self.run_project

    async def _run_user(self):
        """Live grants, including after network work; never trust actor/role form inputs."""
        try:
            user = await self.get_state(UserState)
            user.refresh_grants()
            if self.run_project not in RUN_PROJECTS or not user.can_see_team(team_for_project(self.run_project)):
                self._clear_run()
                self.run_error = "You no longer have access to this project."
                return None
            self._run_actor, self._run_admin = user.email, user.is_admin
            self.run_may_trigger = user.can_trigger_team(team_for_project(self.run_project))
            self.run_may_stop = bool(self.run_active and self.run_may_trigger and (
                user.is_admin or (self.current_run.get("source") == "portal"
                                  and self.current_run.get("starter") == user.email)
            ))
            return user
        except Exception:  # noqa: BLE001 - authorization failure must not leave cached controls enabled
            self._clear_run()
            self.run_error = "Couldn't check your access. Reopen the runner to retry."
            return None

    @rx.event
    async def open_runner(self, project: str):
        self._clear_run()
        self.run_project = project
        if await self._run_user() is None:
            return
        self.run_open = True
        self.run_connected = locust_runner.configured(project)
        if not self.run_connected:
            self.run_error = "In-portal execution is not configured for this project yet. Historical reports remain available."
            return
        return PerformanceState.load_runner

    @rx.event
    async def select_run_project(self, project: str):
        """The run card's project picker. Switching never stops a test: an accepted
        run continues on its runner and is reconciled when its project is picked again."""
        self._rescope(await self._allowed())  # only projects the user may still see
        if project in {p["project"] for p in self.runner_projects}:
            return PerformanceState.open_runner(project)

    @rx.event
    async def open_default_runner(self):
        """Show the run card for the first runnable project when the page opens."""
        self._rescope(await self._allowed())
        if not self.run_open and self.runner_projects:
            return PerformanceState.open_runner(self.runner_projects[0]["project"])

    @rx.event
    def set_run_open(self, value: bool):
        if not value:
            self._clear_run()  # An accepted test continues on the runner; its submission remains reconcilable.

    @rx.event
    def leave_runner(self):
        self._clear_run()

    def _set_run_form(self, config: dict):
        self._run_defaults = config
        safety = config.get("safety")
        self.run_safety = {} if safety is None else {
            "abort": "On" if safety["abort_on_low_success"] else "Off",
            "threshold": f"{safety['fail_threshold']:g}%",
        }
        self._run_revision = config["revision"]
        self.run_environment, self.run_environments = config["environment"], config["environments"]
        self.run_mode, self.run_one_shot = config["mode"], config["one_shot"]
        self.run_rps_stages = [dict(zip(STAGE_FIELDS["rps"], map(_plain, stage))) for stage in config["rps_stages"]]
        self.run_stress_stages = [
            {field: _plain(stage[field]) for field in STAGE_FIELDS["stress"]} for stage in config["stress_stages"]
        ]
        limits, warnings = config["limits"], config["warnings"]
        self.run_limits = f"Maximum {limits['max_total_users']:g} users and {limits['max_duration']:g} seconds."
        if warnings["warn"]:
            self.run_limits += (f" Confirmation required above {warnings['user_threshold']:g} users or "
                                f"{warnings['duration_threshold']:g} seconds.")
        self.run_warning, self.run_confirmed = "", False

    def _apply_run_status(self, status: dict) -> bool:
        """Publish safe status and decide whether history needs a bounded refresh."""
        project = self.run_project
        pending = self._run_pending.get(project)
        previous = self.current_run
        instance = status["instance_id"]
        record = status.get("run") or {}
        self.run_stale, self.run_poll_error = False, ""
        was_unknown = self.run_unknown
        # A replacement master can accept this POST after the last status read.
        # An exact submission/run match proves acceptance even on a new instance.
        self.run_unknown = bool(pending and (
            not status["found"] or record.get("submission_id") != pending["submission_id"]
            or (pending.get("run_id") and record.get("run_id") != pending["run_id"])
        ))
        if was_unknown and not self.run_unknown:
            self.run_error = ""
        self._run_instance = instance
        if self.run_unknown:
            self.run_error = "The previous request's outcome is unknown. Select Refresh and check history; it will not be resubmitted automatically."
            self.current_run = {"run_id": pending.get("run_id", ""), "state": "unknown"}
        else:
            self.current_run = {k: str(record.get(k) or "") for k in (
                "run_id", "submission_id", "starter", "source", "state", "environment", "mode", "stage", "reason", "report_status"
            )} if record else {}
            if pending:
                if record.get("state") in TERMINAL_STATES:
                    self._run_pending.pop(project, None)
                else:
                    self._run_pending[project].update(run_id=record["run_id"], instance_id=instance)
        if previous.get("run_id") != self.current_run.get("run_id"):
            self.run_stop_confirmed, self._run_stop_id = False, ""
        workers = status["workers"]
        self.run_workers = f"Workers ready: {workers['ready']} of {workers['expected']}"
        self.run_workers_ready, self.run_workers_expected = workers["ready"], workers["expected"]
        self.run_updated_at = time.strftime("%H:%M:%S UTC", time.gmtime())
        run_id = self.current_run.get("run_id", "")
        terminal = self.current_run.get("state") in TERMINAL_STATES
        if not run_id or not terminal:
            return False
        count, checked = self._run_report_checks.get(run_id, (0, 0.0))
        transitioned = previous.get("run_id") == run_id and previous.get("state") in ACTIVE_STATES
        publication_changed = previous.get("report_status") != "ready" and record.get("report_status") == "ready"
        retry_publication = record.get("report_status") == "pending" and count < 4 and time.monotonic() - checked >= 15
        refresh = (count == 0 and (bool(pending) or transitioned)) or (count > 0 and (publication_changed or retry_publication))
        if refresh:
            self._run_report_checks[run_id] = (count + 1, time.monotonic())
            if len(self._run_report_checks) > 20:
                self._run_report_checks.pop(next(iter(self._run_report_checks)))
        return refresh

    @rx.event(background=True)
    async def load_runner(self):
        async with self:
            if not self.run_open or not self.run_connected or self.run_loading or self.run_busy or self.run_polling:
                return
            if await self._run_user() is None:
                return
            generation, project = self._run_generation, self.run_project
            submission = self._run_pending.get(project, {}).get("submission_id", "")
            self.run_loading, self.run_error = True, ""
        try:
            def fetch():
                return locust_runner.get_config(project), locust_runner.get_status(project, submission)
            config, status = await asyncio.get_running_loop().run_in_executor(None, fetch)
            async with self:
                if not self._run_matches(generation, project) or await self._run_user() is None:
                    return
                self._set_run_form(config)
                refresh = self._apply_run_status(status)
                await self._run_user()
                self.run_loading = False  # controls are usable now; live data follows on its own
                return [PerformanceState.refresh_live, *([PerformanceState.load(True)] if refresh else [])]
        except locust_runner.RunnerError as error:
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_error, self.run_stale = str(error), True
        except Exception:  # noqa: BLE001 - do not publish raw remote or credential errors
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_error, self.run_stale = "Couldn't load the runner. Select Refresh to retry.", True
        finally:
            async with self:
                if self._run_matches(generation, project):
                    self.run_loading = False

    def _apply_live(self, metrics, metrics_error: str, logs, logs_error: str):
        if metrics is not None:
            rate = metrics["success_rate"]
            self.run_metrics = {
                "users": str(metrics["users"]), "sent": f"{metrics['sent']:,}", "failed": f"{metrics['failed']:,}",
                "success": "—" if rate is None else f"{rate:g}%",
                "rps": f"{metrics['rps']:g}",
                "p95": "—" if not metrics["p95_ms"] else (f"{metrics['p95_ms'] / 1000:.1f}s" if metrics["p95_ms"] >= 1000
                                                         else f"{metrics['p95_ms']:.0f}ms"),
                "abort_warning": metrics["abort_warning"],
            }
        self.run_metrics_error = metrics_error
        if logs is not None:
            self.run_logs = [dict(line) for line in logs]
        self.run_logs_error = logs_error

    @rx.event
    def refresh_runner(self):
        if not self.run_open or not self.run_connected:
            return
        return PerformanceState.load_runner if not self._run_revision else PerformanceState.poll_runner

    @rx.event
    def reset_run_form(self):
        """Back to the runner's saved defaults. Only this form changes; the runner does not."""
        if self.run_editable and self._run_defaults:
            self._set_run_form(self._run_defaults)
            self.run_error = ""

    @rx.event
    def set_run_log_level(self, value: str):
        self.run_log_level = value if value in (ALL, *LOG_LEVELS) else ALL

    @rx.event
    def set_run_log_source(self, value: str):
        self.run_log_source = value if value in (ALL, "master", "worker") else ALL

    @rx.event
    def set_run_log_search(self, value: str):
        self.run_log_search = value[:100]

    def _run_form_changed(self):
        self.run_error = self.run_warning = ""
        self.run_confirmed = False

    @rx.event
    def set_run_environment(self, value: str):
        if self.run_editable and value in self.run_environments:
            self.run_environment = value
            self._run_form_changed()

    @rx.event
    def set_run_mode(self, value: str):
        if self.run_editable and value in STAGE_FIELDS:
            self.run_mode = value
            self._run_form_changed()

    @rx.event
    def set_run_one_shot(self, value: bool):
        if self.run_editable:
            self.run_one_shot = bool(value)
            self._run_form_changed()

    @rx.event
    def set_run_stage(self, mode: str, index: int, field: str, value: str):
        if not self.run_editable or mode not in STAGE_FIELDS or field not in STAGE_FIELDS[mode]:
            return
        rows = self.run_rps_stages if mode == "rps" else self.run_stress_stages
        if 0 <= index < len(rows):
            rows[index][field] = value[:32]
            self._run_form_changed()

    @rx.event
    def add_run_stage(self):
        rows = self.run_rps_stages if self.run_mode == "rps" else self.run_stress_stages
        if self.run_editable and len(rows) < MAX_STAGES:
            # An explicit blank stage, rather than silently inventing a load profile.
            rows.append({field: "" for field in STAGE_FIELDS[self.run_mode]})
            self._run_form_changed()

    @rx.event
    def remove_run_stage(self, index: int):
        rows = self.run_rps_stages if self.run_mode == "rps" else self.run_stress_stages
        if self.run_editable and len(rows) > 1 and 0 <= index < len(rows):
            rows.pop(index)
            self._run_form_changed()

    @rx.event
    def set_run_confirmed(self, value: bool):
        self.run_confirmed = bool(value)

    @rx.event
    def set_run_stop_confirmed(self, value: bool):
        self.run_stop_confirmed = bool(value)
        self._run_stop_id = self.current_run.get("run_id", "") if value else ""

    def _run_payload(self) -> dict:
        if self.run_environment not in self.run_environments or self.run_mode not in STAGE_FIELDS:
            raise ValueError("Choose a configured environment and load mode.")
        rows = self.run_rps_stages if self.run_mode == "rps" else self.run_stress_stages
        if not 1 <= len(rows) <= MAX_STAGES:
            raise ValueError(f"Use between 1 and {MAX_STAGES} stages.")
        stages = []
        for index, row in enumerate(rows):
            stage = {field: _stage_number(row[field], f"Stage {index + 1}: {field.replace('_', ' ')}",
                                         integer=field in ("users", "spawn_rate"))
                     for field in STAGE_FIELDS[self.run_mode]}
            stages.append(list(stage.values()) if self.run_mode == "rps" else stage)
        return {"revision": self._run_revision, "environment": self.run_environment, "mode": self.run_mode,
                "one_shot": self.run_one_shot, "stages": stages, "confirmed": self.run_confirmed}

    @rx.event(background=True)
    async def start_run(self):
        async with self:
            if not self.run_open or self.run_busy or self.run_loading or self.run_polling:
                return
            if await self._run_user() is None:
                return
            if not self.run_can_start:
                self.run_error = "Starting a test requires current Trigger jobs access and a ready, connected runner."
                return
            if self.run_warning and not self.run_confirmed:
                self.run_error = "Confirm the load warning before starting."
                return
            try:
                payload = self._run_payload()
            except (ValueError, KeyError) as error:
                self.run_error = str(error) if isinstance(error, ValueError) else "Complete every load stage."
                return
            generation, project = self._run_generation, self.run_project
            payload.update(submission_id=uuid.uuid4().hex, actor=self._run_actor, admin=self._run_admin)
            self._run_pending[project] = {"submission_id": payload["submission_id"], "instance_id": self._run_instance}
            self.run_busy, self.run_error = True, ""
        try:
            status = await asyncio.get_running_loop().run_in_executor(None, lambda: locust_runner.start_run(project, payload))
            async with self:
                if not self._run_matches(generation, project) or await self._run_user() is None:
                    return
                self._run_pending[project]["run_id"] = (status.get("run") or {}).get("run_id", "")
                refresh = self._apply_run_status(status)
                await self._run_user()
                self.run_warning, self.run_confirmed = "", False
                if refresh:
                    return PerformanceState.load(True)
        except locust_runner.RunnerError as error:
            async with self:
                # Keep an uncertain submission even if its dialog closed while the POST was in flight.
                if (not error.uncertain and self._run_pending.get(project, {}).get("submission_id")
                        == payload["submission_id"]):
                    self._run_pending.pop(project, None)
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_error = str(error)
                    if error.code == "confirmation_required":
                        self.run_warning, self.run_confirmed = str(error), False
                    if error.code in {"busy", "id_conflict", "revision_conflict"}:
                        self.run_stale = True
                    if error.code == "revision_conflict":
                        self._run_revision = ""
                    if error.uncertain:
                        self.run_unknown = self.run_stale = True
        except asyncio.CancelledError:
            # Cancelling the coroutine does not cancel an executor's HTTP request.
            async with self:
                if self._run_matches(generation, project):
                    self.run_error = "Start could not be confirmed. Select Refresh to check; do not submit another test."
                    self.run_unknown = self.run_stale = True
            raise
        except Exception:  # noqa: BLE001 - an unexpected acknowledgement is not evidence that Start failed
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_error = "Start could not be confirmed. Select Refresh to check; do not submit another test."
                    self.run_unknown = self.run_stale = True
        finally:
            async with self:
                if self._run_matches(generation, project):
                    self.run_busy = False

    @rx.event(background=True)
    async def refresh_live(self):
        """Live stats and logs, read-only and best effort. Separate from status so a slow or
        failing read never holds the control guard; late answers for a project the user has
        since left are dropped (generation check). One read at a time."""
        async with self:
            if not self.run_open or not self.run_connected or self._live_busy:
                return
            generation, project = self._run_generation, self.run_project
            self._live_busy = True
        try:
            live = await asyncio.get_running_loop().run_in_executor(None, lambda: _read_live(project))
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self._apply_live(*live)
        finally:
            async with self:
                self._live_busy = False

    @rx.event(background=True)
    async def poll_runner(self):
        async with self:
            if not self.run_open or not self.run_connected or self.run_loading or self.run_busy or self.run_polling:
                return
            if await self._run_user() is None:
                return
            generation, project = self._run_generation, self.run_project
            submission = self._run_pending.get(project, {}).get("submission_id", "")
            self.run_polling = True
        try:
            status = await asyncio.get_running_loop().run_in_executor(None, lambda: locust_runner.get_status(project, submission))
            async with self:
                if not self._run_matches(generation, project) or await self._run_user() is None:
                    return
                refresh = self._apply_run_status(status)
                await self._run_user()
                self.run_polling = False  # Start/Stop must not wait for the optional live read below
                return [PerformanceState.refresh_live, *([PerformanceState.load(True)] if refresh else [])]
        except Exception as error:  # noqa: BLE001 - retain last known status, but never label a disconnect as completion
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_poll_error = str(error) if isinstance(error, locust_runner.RunnerError) else "Couldn't refresh runner status."
                    self.run_stale = True
        finally:
            async with self:
                if self._run_matches(generation, project):
                    self.run_polling = False

    @rx.event(background=True)
    async def stop_run(self):
        async with self:
            if not self.run_open or self.run_busy or self.run_loading or self.run_polling:
                return
            if await self._run_user() is None:
                return
            run_id = self.current_run.get("run_id", "")
            if (not self.run_may_stop or self.run_stale or not self.run_stop_confirmed
                    or not run_id or run_id != self._run_stop_id):
                self.run_error = "Only the starter or an admin can stop this exact run, after confirmation."
                return
            generation, project = self._run_generation, self.run_project
            actor, admin = self._run_actor, self._run_admin
            self.run_busy, self.run_error = True, ""
        try:
            status = await asyncio.get_running_loop().run_in_executor(
                None, lambda: locust_runner.stop_run(project, run_id, actor, admin)
            )
            async with self:
                if not self._run_matches(generation, project) or await self._run_user() is None:
                    return
                refresh = self._apply_run_status(status)
                await self._run_user()
                self.run_stop_confirmed, self._run_stop_id = False, ""
                if refresh:
                    return PerformanceState.load(True)
        except asyncio.CancelledError:
            async with self:
                if self._run_matches(generation, project):
                    self.run_error = "Stop could not be confirmed. Select Refresh to check."
                    self.run_stale = True
            raise
        except Exception as error:  # noqa: BLE001 - a timed-out Stop is reconciled, never automatically repeated
            async with self:
                if self._run_matches(generation, project) and await self._run_user() is not None:
                    self.run_error = str(error) if isinstance(error, locust_runner.RunnerError) else "Stop could not be confirmed. Select Refresh to check."
                    self.run_stale = True
        finally:
            async with self:
                if self._run_matches(generation, project):
                    self.run_busy = False

    # ---- opening a report ----

    @rx.event
    def mark_opening(self, run_id: str):
        """Runs just before view_report, so View spins while the link is signed."""
        self.opening_run = run_id

    @rx.event
    async def view_report(self, run_id: str):
        try:
            if (self.selected_run == run_id and self.selected_url
                    and time.time() - self._signed_at < DOUBLE_CLICK_SECONDS):
                return  # a double click: the first one already opened it
            # Any later click signs again, so a preview whose one-hour link has
            # expired (after paging away or leaving the tab) can be renewed.
            if not locust_reports.is_run_id(run_id):
                self.error = "Could not open report: invalid run"
                return
            # Checked here, not only in the UI: the project comes from the server's
            # own copy of the run, never from the browser.
            allowed = await self._allowed()
            run = next((r for r in self._all_runs if r["run_id"] == run_id and r["project"] in allowed), None)
            if run is None:
                self.error = "Could not open report: you don't have access to this project"
                return
            # The portal-served report, not a signed S3 URL: the portal rewrites its
            # History and Logs links (S3's copy points at the Locust console) and
            # rechecks access on every load.
            link = locust_reports.report_link(run["project"], run_id)
            # A run's link never changes, so View on the open run again doesn't
            # reload the frame (or fire its on_load): only a new src shows the loader.
            if link != self.selected_url:
                self.viewer_loading = True
            self.selected_url = self.selected_link = link
            self.selected_run = run_id
            self._signed_at = time.time()
            self.error = ""
        finally:
            self.opening_run = ""

    @rx.event
    async def open_linked_run(self, waited: bool = False):
        """A report's "View in History" link (?run=<id>): open that run's row and report.

        The run may be older than the date range loaded so far, so the whole history is
        loaded first and only then is the run looked up. A load that never produced data
        ends here without another retry, leaving the page's own load error in place.
        A run the user can't see is reported as unavailable, nothing more."""
        run_id = self.router.url.query_parameters.get("run", "")
        if not isinstance(run_id, str) or not run_id or self._linked_run == run_id:
            return
        if not self.loaded:
            # Cold page: its history load is still to run or running. Wait once; if that
            # load fails, stop (waited) rather than queue another wait.
            return None if waited else PerformanceState.retry_linked_run
        allowed = await self._allowed()
        run = next((r for r in self._all_runs if r["run_id"] == run_id and r["project"] in allowed), None)
        if run is None and self._loaded_since != "" and self._linked_widened != run_id:
            # Only a recent range is loaded; an older run is outside it. Load everything, wait
            # for that, then look again (once: _linked_widened).
            self._linked_widened = run_id
            self.days_filter = ALL
            return [PerformanceState.load(False), PerformanceState.retry_linked_run]
        self._linked_run = run_id
        if run is None:
            self.error = "That run isn't in your history: it may have been removed, or you can't see its project."
            return
        self.project_filter, self.env_filter = ALL, ALL
        if run["started"][:19] < _since(self.days_filter):
            self.days_filter = ALL
        self._rescope(allowed)
        index = next((i for i, r in enumerate(self._filtered) if r["run_id"] == run_id), 0)
        self.table_page = index // TABLE_PAGE_SIZE + 1
        self.opening_run = run_id
        return [PerformanceState.view_report(run_id), rx.scroll_to("performance-run-" + run_id)]

    @rx.event(background=True)
    async def retry_linked_run(self):
        """Wait (bounded) for the history load to finish, then try the link once more."""
        for attempt in range(60):
            await asyncio.sleep(1)
            async with self:
                covered = self.loaded and _since(self.days_filter) >= self._loaded_since
                if not self.loading and (covered or attempt >= 3):
                    break  # finished; after a few seconds idle, a failed load won't recover
        return PerformanceState.open_linked_run(True)

    @rx.event
    def close_report(self):
        self.selected_run = self.selected_url = self.selected_link = ""

    @rx.event
    def viewer_loaded(self):
        """The report frame's on_load: it has the report, so the loader goes."""
        self.viewer_loading = False


# ---- UI ----

def hero() -> rx.Component:
    return rx.box(
        rx.box(
            rx.badge(rx.icon("gauge", size=12), "Performance · Load tests", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Load tests ", rx.el.span("across every project", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Every Locust run your teams have made: throughput, response times and failures, with the full "
                    "report one click away. Run a new test from the portal, below.",
                    size="3", opacity="0.88", max_width="560px"),
        ),
        # Only once runs have loaded: before that the stats would be zeros that look like real data.
        rx.cond(PerformanceState.loaded,
                rx.grid(rx.foreach(PerformanceState.stats, hero_stat), columns=rx.breakpoints(initial="1", xs="2"), spacing="3")),
        style=HERO,
    )


def run_stage_field(stage, index, mode: str, field: str, label: str) -> rx.Component:
    field_id = f"performance-{mode}-{field}-" + index.to(str)
    return rx.vstack(
        rx.text(rx.el.label(label, html_for=field_id), as_child=True, size="2", weight="medium"),
        rx.input(value=stage[field], type="number", min=1 if field in ("users", "spawn_rate") else 0.001,
                 step="1" if field in ("users", "spawn_rate") else "any", id=field_id,
                 on_change=lambda value: PerformanceState.set_run_stage(mode, index, field, value),
                 disabled=~PerformanceState.run_editable, width="100%"),
        align="stretch", spacing="1", width="100%",
    )


def run_stage(stage, index, mode: str) -> rx.Component:
    labels = {"rps": ("Target RPS", "Ramp (seconds)", "Hold (seconds)"),
              "stress": ("Concurrent users", "Duration (seconds)", "Users spawned / second")}
    rows = PerformanceState.run_rps_stages if mode == "rps" else PerformanceState.run_stress_stages
    return rx.box(
        rx.hstack(
            rx.text("Stage ", index + 1, size="2", weight="bold"), rx.spacer(),
            rx.icon_button(rx.icon("trash-2", size=14), aria_label="Remove stage " + (index + 1).to(str),
                           on_click=PerformanceState.remove_run_stage(index), variant="ghost", color_scheme="gray",
                           disabled=~PerformanceState.run_editable | (rows.length() <= 1)),
            align="center", width="100%", margin_bottom="8px",
        ),
        rx.grid(*[run_stage_field(stage, index, mode, field, label)
                  for field, label in zip(STAGE_FIELDS[mode], labels[mode])],
                columns=rx.breakpoints(initial="1", sm="3"), spacing="3", width="100%"),
        padding="12px", border="1px solid var(--gray-6)", border_radius="10px", width="100%",
    )


def run_form() -> rx.Component:
    state = PerformanceState
    return rx.vstack(
        rx.grid(
            rx.vstack(
                rx.text(rx.el.label("Project", html_for="performance-run-project"), as_child=True, size="2", weight="bold"),
                run_project_picker("performance-run-project"),
                align="stretch", spacing="2",
            ),
            rx.vstack(
                rx.text(rx.el.label("Environment", html_for="performance-run-environment"), as_child=True, size="2", weight="bold"),
                rx.select.root(
                    rx.select.trigger(id="performance-run-environment", aria_label="Run environment"),
                    rx.select.content(rx.foreach(state.run_environments, lambda env: rx.select.item(env.upper(), value=env))),
                    value=state.run_environment, on_change=state.set_run_environment, disabled=~state.run_editable,
                ), align="stretch", spacing="2",
            ),
            rx.vstack(
                rx.text(rx.el.label("Load mode", html_for="performance-run-mode"), as_child=True, size="2", weight="bold"),
                rx.select.root(
                    rx.select.trigger(id="performance-run-mode", aria_label="Load mode"),
                    rx.select.content(rx.select.item("RPS throughput", value="rps"), rx.select.item("Concurrent users", value="stress")),
                    value=state.run_mode, on_change=state.set_run_mode, disabled=~state.run_editable,
                ), align="stretch", spacing="2",
            ),
            columns=rx.breakpoints(initial="1", sm="3"), spacing="3", width="100%",
        ),
        rx.hstack(
            rx.checkbox(checked=state.run_one_shot, on_change=state.set_run_one_shot,
                        disabled=~state.run_editable, id="performance-one-shot", aria_label="One-shot mode"),
            rx.text(rx.el.label("One-shot mode", html_for="performance-one-shot"), as_child=True, size="2"),
            spacing="2", align="center",
        ),
        rx.cond(state.run_one_shot,
                rx.text("One-shot stages finish when their requests complete; the runner still enforces its maximum duration.",
                        size="1", color=MUTED)),
        rx.vstack(
            rx.cond(state.run_mode == "rps",
                    rx.foreach(state.run_rps_stages, lambda stage, index: run_stage(stage, index, "rps")),
                    rx.foreach(state.run_stress_stages, lambda stage, index: run_stage(stage, index, "stress"))),
            spacing="3", width="100%", align="stretch",
        ),
        rx.hstack(
            rx.button(rx.icon("plus", size=14), "Add stage", on_click=state.add_run_stage, variant="soft", size="2",
                      disabled=~state.run_editable | rx.cond(state.run_mode == "rps", state.run_rps_stages.length() >= MAX_STAGES,
                                                           state.run_stress_stages.length() >= MAX_STAGES)),
            rx.button(rx.icon("rotate-ccw", size=14), "Reset to defaults", on_click=state.reset_run_form,
                      variant="soft", color_scheme="gray", size="2", disabled=~state.run_editable,
                      title="Restore the runner's saved settings in this form. The runner itself is not changed."),
            spacing="2", wrap="wrap", align="center",
        ),
        rx.cond(state.run_warning != "", rx.callout(
            rx.vstack(
                rx.text(state.run_warning, size="2"),
                rx.checkbox("I reviewed this load and want to start the test.", checked=state.run_confirmed,
                            on_change=state.set_run_confirmed, aria_label="Confirm performance load warning"),
                spacing="2",
            ), icon="triangle_alert", color_scheme="amber", width="100%")),
        rx.spacer(),
        rx.cond(~state.run_may_trigger,
                rx.text("Starting a test needs Trigger jobs on this project's team.", size="1", color=MUTED)),
        rx.button(rx.icon("play", size=15), "Start test", on_click=state.start_run, loading=state.run_busy,
                  disabled=~state.run_can_start | ((state.run_warning != "") & ~state.run_confirmed),
                  size="3", style={"cursor": "pointer", "&:disabled": {"cursor": "not-allowed"}}),
        spacing="3", width="100%", align="stretch", height="100%",
    )


def section_label(text: str) -> rx.Component:
    return rx.text(text, size="1", weight="bold", color=MUTED, text_transform="uppercase", letter_spacing="0.06em")


def detail_row(label: str, value) -> rx.Component:
    return rx.hstack(
        rx.text(label, size="2", color=MUTED, min_width="92px", flex_shrink="0"),
        rx.text(value, size="2", weight="medium", overflow_wrap="anywhere", min_width="0"),
        spacing="2", align="baseline", width="100%",
    )


def metric_tile(tile) -> rx.Component:
    return rx.box(
        rx.text(tile["label"], size="1", color=MUTED),
        rx.text(tile["value"], size="4", weight="bold", letter_spacing="-0.02em", line_height="1.2"),
        style={**scale_vars(tile["color"]), "position": "relative", "overflow": "hidden", "padding": "8px 12px",
               "border": "1px solid var(--gray-a5)", "border_radius": "10px", "min_width": "0",
               "background": "var(--color-panel-solid)", "border_left": "3px solid var(--c9)"},
    )


def runner_status() -> rx.Component:
    """The right-hand status dashboard: state, workers, run details, live totals and safety."""
    state = PerformanceState
    run = state.current_run
    return rx.vstack(
        rx.hstack(
            # Not high_contrast: that whitens the text, leaving only the faint
            # background to tell Spawning, Running and Completed apart.
            rx.badge(rx.box(width="8px", height="8px", border_radius="50%", background="currentColor"),
                     state.run_status_label, color_scheme=state.run_status_color, variant="soft",
                     radius="full", size="2", style={"border": "1px solid var(--accent-a7)", "font_weight": "600"}),
            rx.spacer(),
            rx.cond(state.run_updated_at != "", rx.text("Updated ", state.run_updated_at, size="1", color=MUTED)),
            align="center", width="100%", wrap="wrap", spacing="2",
        ),
        rx.vstack(
            rx.hstack(rx.text("Workers ready", size="2", color=MUTED), rx.spacer(),
                      rx.text(state.run_workers_ready, " of ", state.run_workers_expected, size="2", weight="bold"),
                      width="100%"),
            rx.progress(value=state.run_workers_percent, max=100, size="1",
                        color_scheme=rx.cond(state.run_workers_percent == 100, "green", "amber"),
                        aria_label="Workers ready"),
            spacing="1", width="100%",
        ),
        rx.grid(
        rx.cond(run.get("run_id", "") != "",
                rx.vstack(
                    section_label("Current run"),
                    detail_row("Run ID", rx.code(run.get("run_id", ""), variant="ghost", size="1")),
                    rx.cond(run.get("starter", "") != "", detail_row("Started by", run.get("starter", ""))),
                    rx.cond(run.get("environment", "") != "", detail_row("Environment", run.get("environment", "").upper())),
                    rx.cond(run.get("stage", "") != "", detail_row("Stage", run.get("stage", ""))),
                    rx.cond(state.run_reason_label != "", rx.text(state.run_reason_label, size="2", color=MUTED)),
                    rx.cond(state.run_report_label != "", rx.text(state.run_report_label, size="1", color=MUTED)),
                    spacing="1", width="100%",
                ),
                rx.vstack(section_label("Current run"),
                          rx.text("No test has run on this runner since it started.", size="2", color=MUTED),
                          spacing="2", width="100%")),
        rx.cond(state.run_safety_rows.length() > 0,
                rx.vstack(
                    section_label("Safety (set on the runner)"),
                    rx.foreach(state.run_safety_rows, lambda row: detail_row(row["label"], row["value"])),
                    spacing="1", width="100%",
                )),
            # The run column is wider: run IDs are long.
            columns=rx.breakpoints(initial="1", md="minmax(0,3fr) minmax(0,2fr)"), spacing="4", width="100%",
        ),
        rx.vstack(
            rx.hstack(section_label("Live stats"), rx.spacer(),
                      rx.cond(state.run_active, rx.badge("Updating every 5s", color_scheme="blue", variant="soft", size="1")),
                      width="100%", align="center"),
            rx.grid(rx.foreach(state.run_metric_tiles, metric_tile), columns=rx.breakpoints(initial="2", md="4"),
                    spacing="2", width="100%"),
            rx.cond(state.run_metrics.get("abort_warning", "") != "",
                    rx.callout(state.run_metrics.get("abort_warning", ""), icon="triangle_alert", color_scheme="red",
                               size="1", width="100%")),
            rx.cond(state.run_metrics_error != "", rx.text(state.run_metrics_error, size="1", color=MUTED)),
            spacing="2", width="100%",
        ),
        rx.cond(state.run_stale, rx.callout("Status is out of date. Controls stay disabled until Refresh succeeds.",
                                          icon="wifi_off", color_scheme="amber", size="1", width="100%")),
        rx.cond(state.run_active,
                rx.cond(state.run_may_stop,
                        rx.vstack(
                            rx.checkbox("Stop this exact test on the shared runner.", checked=state.run_stop_confirmed,
                                        on_change=state.set_run_stop_confirmed, aria_label="Confirm stopping shared performance test"),
                            rx.button(rx.icon("square", size=13), "Stop test", on_click=state.stop_run, color_scheme="red", variant="soft",
                                      loading=state.run_busy, width="100%",
                                      disabled=~state.run_stop_confirmed | state.run_busy | state.run_loading | state.run_stale),
                            spacing="2", align="stretch", width="100%",
                        ),
                        rx.text("Only the starter with current Trigger jobs access, or a portal admin, can stop this test here.",
                                size="2", color=MUTED))),
        spacing="3", width="100%", height="100%", align="stretch", padding="16px", border_radius="12px",
        border="1px solid var(--gray-a5)", background="var(--gray-a2)", id="performance-run-status",
    )


def log_line(line) -> rx.Component:
    color = rx.match(line["level"], ("WARNING", "var(--amber-11)"), ("ERROR", "var(--red-11)"),
                     ("CRITICAL", "var(--red-11)"), "var(--gray-12)")
    return rx.el.div(
        rx.el.span("[" + line["source"].upper() + "] ", style={"color": "var(--green-11)", "font_weight": "600"}),
        rx.el.span(line["text"], style={"color": color}),
        style={"padding": "3px 0", "border_bottom": "1px solid var(--gray-a3)", "white_space": "pre-wrap",
               "overflow_wrap": "anywhere"},
    )


def run_logs() -> rx.Component:
    """Read-only logs of the current or last run, newest first, like the runner's Logs page."""
    state = PerformanceState
    return rx.vstack(
        rx.hstack(
            rx.vstack(rx.text("Run logs", size="3", weight="bold"),
                      rx.text("Current or last run, newest first. Contains test queries and agent responses.",
                              size="1", color=MUTED), spacing="0"),
            rx.spacer(),
            rx.select.root(
                rx.select.trigger(aria_label="Log level"),
                rx.select.content(rx.select.item("All levels", value=ALL),
                                  *[rx.select.item(level.capitalize(), value=level) for level in LOG_LEVELS]),
                value=state.run_log_level, on_change=state.set_run_log_level, size="1",
            ),
            rx.select.root(
                rx.select.trigger(aria_label="Log source"),
                rx.select.content(rx.select.item("All sources", value=ALL), rx.select.item("Master", value="master"),
                                  rx.select.item("Workers", value="worker")),
                value=state.run_log_source, on_change=state.set_run_log_source, size="1",
            ),
            rx.input(placeholder="Search logs…", value=state.run_log_search, on_change=state.set_run_log_search,
                     size="1", aria_label="Search logs", width="200px"),
            rx.text(state.run_log_summary, size="1", color=MUTED),
            align="center", wrap="wrap", spacing="2", width="100%",
        ),
        rx.cond(state.run_logs_error != "", rx.text(state.run_logs_error, size="1", color=MUTED)),
        rx.cond(
            state.run_visible_logs.length() > 0,
            rx.box(rx.foreach(state.run_visible_logs, log_line),
                   style={"font_family": "var(--code-font-family)", "font_size": "12px", "line_height": "1.45",
                          "max_height": "320px", "overflow_y": "auto", "padding": "8px 12px", "width": "100%",
                          "border": "1px solid var(--gray-a5)", "border_radius": "10px", "background": "var(--gray-a2)"},
                   role="log", aria_label="Run logs"),
            empty_note("No log lines to show."),
        ),
        spacing="2", width="100%",
    )


def run_project_picker(field_id: str = "") -> rx.Component:
    """`field_id` only on the labelled form copy; the fallbacks render when the form doesn't."""
    state = PerformanceState
    return rx.select.root(
        rx.select.trigger(placeholder="Choose a project", aria_label="Run project",
                          **({"id": field_id} if field_id else {})),
        rx.select.content(rx.foreach(state.runner_projects,
                                     lambda p: rx.select.item(p["label"], value=p["project"]))),
        value=state.run_project, on_change=state.select_run_project,
        disabled=state.run_busy,
    )


def run_card_actions() -> rx.Component:
    state = PerformanceState
    return rx.hstack(
        rx.button(rx.icon("refresh-cw", size=14), "Refresh", on_click=state.refresh_runner, variant="soft",
                  loading=state.run_loading | state.run_polling,
                  disabled=state.run_busy | ~state.run_connected,
                  title="Check the runner's status, live stats and logs. Your form changes are kept."),
        spacing="2", align="center",
    )


def run_card() -> rx.Component:
    """Below the banner, like the Dashboard's cards: pick a project, then configure,
    start and watch its test here. Switching project or leaving the page does not stop it."""
    state = PerformanceState
    return dash_card(
        "play", "indigo", "Run a load test",
        "Starts now on the project's Locust runner. Switching project or leaving the page does not stop an accepted test.",
        # Polls only while this card is on the page and the browser tab is visible.
        rx.el.button(id="performance-run-poll", type="button", tab_index=-1, aria_hidden="true",
                     style={"display": "none"}, on_click=state.poll_runner, on_mount=rx.call_function(RUNNER_POLL_JS)),
        rx.cond(
            state.run_open,
            rx.vstack(
                rx.cond(state.run_loading, rx.hstack(rx.spinner(size="1"), rx.text("Loading runner…", size="2"), spacing="2")),
                rx.cond(state.run_error != "", rx.callout(state.run_error, icon="triangle_alert", color_scheme="red", width="100%")),
                rx.cond(state.run_poll_error != "", rx.callout(state.run_poll_error, icon="wifi_off", color_scheme="amber", width="100%")),
                rx.cond(state.run_connected,
                        rx.vstack(
                            rx.grid(
                                rx.vstack(
                                    rx.cond(state.run_active, rx.callout("This project has a test in progress. New tests wait until it ends.",
                                                                       icon="info", color_scheme="blue", width="100%")),
                                    run_form(),
                                    spacing="3", width="100%", height="100%", align="stretch",
                                    id="performance-run-form",
                                ),
                                runner_status(),
                                columns=rx.breakpoints(initial="1", lg="2"), spacing="4", width="100%", align="stretch",
                            ),
                            rx.divider(),
                            run_logs(),
                            spacing="4", width="100%",
                        ),
                        rx.box(run_project_picker(), width="260px")),
                spacing="3", width="100%",
            ),
            rx.vstack(
                rx.box(run_project_picker(), width="260px"),
                rx.cond(state.run_error != "",
                        rx.callout(state.run_error, icon="triangle_alert", color_scheme="red", width="100%"),
                        empty_note("Choose a project to configure and start a test.")),
                spacing="3", width="100%",
            ),
        ),
        action=run_card_actions(),
    )


def filters() -> rx.Component:
    return rx.hstack(
        filter_select(PerformanceState.project_options, PerformanceState.project_filter,
                      PerformanceState.set_project_filter, "All projects", "", project_label, aria_label="Project"),
        filter_select(PerformanceState.env_options, PerformanceState.env_filter,
                      PerformanceState.set_env_filter, "All envs", "", lambda e: e.upper(), aria_label="Environment"),
        rx.select.root(
            rx.select.trigger(aria_label="Date range"),
            rx.select.content(*[rx.select.item(label, value=v) for v, label in RANGES]),
            value=PerformanceState.days_filter,
            on_change=PerformanceState.set_days_filter,
        ),
        rx.spacer(),
        rx.cond(
            PerformanceState.loading,
            rx.hstack(rx.spinner(size="1"), rx.text("Loading…", size="2", color=MUTED), align="center", spacing="2"),
            rx.cond(PerformanceState.loaded_at != "",
                    rx.text("Updated " + PerformanceState.loaded_at, size="2", color=MUTED)),
        ),
        rx.button(rx.icon("refresh-cw", size=14), "Refresh", on_click=PerformanceState.refresh,
                  loading=PerformanceState.loading, variant="soft"),
        align="center", wrap="wrap", spacing="3", width="100%",
        # Sticky under the top bar, as on the Dashboard; with the two-row header it scrolls.
        style={"position": "sticky", "top": "var(--portal-header-height,52px)", "z_index": "20", "padding": "10px 0",
               "background": "color-mix(in srgb,var(--color-background) 88%,transparent)",
               "backdrop_filter": "blur(8px)", COMPACT: {"position": "static"}},
    )


def access_note() -> rx.Component:
    """As on the Dashboard: a short line when the user sees only some projects."""
    return rx.cond(
        PerformanceState.access_checked & ~PerformanceState.sees_all & ~PerformanceState.no_access,
        rx.hstack(
            rx.icon("eye", size=13, color=MUTED),
            rx.text("Showing your team's projects: ",
                    rx.text.strong(PerformanceState.allowed_project_labels), size="1", color=MUTED),
            align="center", spacing="2",
        ),
    )


def status_badge(row) -> rx.Component:
    # Icon and word, not colour alone.
    return rx.cond(
        row["healthy"] == "yes",
        rx.badge(rx.icon("circle-check", size=12), "Healthy", color_scheme="green", variant="soft", radius="full"),
        rx.badge(rx.icon("triangle-alert", size=12), "Degraded", color_scheme="red", variant="soft", radius="full"),
    )


def run_row(row) -> rx.Component:
    expanded = (PerformanceState.selected_run == row["run_id"]) & (PerformanceState.selected_url != "")
    return rx.fragment(
        rx.table.row(
            rx.table.cell(row["started"], white_space="nowrap"),
            rx.table.cell(row["project_label"]),
            rx.table.cell(rx.code(row["env"], variant="ghost")),
            rx.table.cell(row["mode"]),
            rx.table.cell(row["peak_rps"]),
            rx.table.cell(row["p95"]),
            rx.table.cell(rx.hstack(status_badge(row), rx.text(row["success"], size="2"), align="center", spacing="2")),
            rx.table.cell(row["failures"], white_space="nowrap"),
            rx.table.cell(row["duration"], white_space="nowrap"),
            rx.table.cell(
                rx.button("View", size="1",
                          on_click=[PerformanceState.mark_opening(row["run_id"]), PerformanceState.view_report(row["run_id"])],
                          loading=PerformanceState.opening_run == row["run_id"], aria_expanded=expanded,
                          title="Open the report for " + row["run_id"].to(str)),
                text_align="right",
            ),
            rx.table.cell(
                # Same access check as the report; opens the run's saved logs.
                rx.link("View Logs ↗", href=row["logs_link"], is_external=True, size="2", white_space="nowrap",
                        title="Open the logs for " + row["run_id"].to(str)),
                text_align="right",
            ),
            id="performance-run-" + row["run_id"].to(str),
            # Clear of the sticky top bar and filter row when the History link scrolls here.
            scroll_margin_top="calc(var(--portal-header-height,52px) + 64px)",
        ),
        rx.cond(expanded, rx.table.row(rx.table.cell(report_viewer(), col_span=11, padding="1em"))),
        key=row["run_id"],
    )


def runs_table() -> rx.Component:
    return rx.table.root(
        rx.table.header(
            rx.table.row(
                *[rx.table.column_header_cell(h) for h in
                  ["Started", "Project", "Env", "Mode", "Peak RPS", "p95", "Success", "Failed requests", "Duration"]],
                rx.table.column_header_cell("Report", text_align="right"),
                rx.table.column_header_cell("Logs", text_align="right"),
            )
        ),
        rx.table.body(rx.foreach(PerformanceState.rows, run_row)),
        width="100%",
        class_name="portal-table",
    )


def report_viewer() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text(PerformanceState.selected_run, weight="bold", flex="1 1 240px", min_width="0", overflow_wrap="anywhere"),
            rx.hstack(
                rx.link("Open in new tab", href=PerformanceState.selected_link, is_external=True, reload_document=True),
                rx.button("Close", on_click=PerformanceState.close_report, variant="soft"),
                align="center", spacing="3", wrap="wrap",
            ),
            width="100%", align="center", wrap="wrap",
        ),
        rx.box(
            # Served by the portal under a no-script CSP; sandboxed too, so it can only
            # open its links in a new tab (no scripts, no same-origin access).
            ReportFrame.create(
                src=PerformanceState.selected_url,
                sandbox="allow-popups allow-popups-to-escape-sandbox",
                title="Load test report: " + PerformanceState.selected_run,
                width="100%", height="80vh",
                on_load=PerformanceState.viewer_loaded,
                style={"display": "block", "border": "1px solid var(--gray-6)", "border_radius": "8px"},
            ),
            rx.cond(PerformanceState.viewer_loading, overlay_loader("Loading report from S3…")),
            position="relative", width="100%",
        ),
        width="100%",
    )


def no_access_notice() -> rx.Component:
    """Same wording as the Dashboard: signed out, or a User who isn't on a team yet."""
    return rx.box(
        rx.hstack(
            rx.center(rx.icon("lock", size=22), width="44px", height="44px", border_radius="12px",
                      background="var(--amber-3)", color="var(--amber-11)", flex_shrink="0"),
            rx.vstack(
                rx.cond(
                    PerformanceState.signed_in,
                    rx.fragment(
                        rx.text("No projects to show yet", weight="bold", size="4"),
                        rx.text("You see the load tests of the teams you're a member of, and you aren't on any team "
                                "yet. Ask a portal admin to add you to your team on the Access tab.",
                                size="2", color="var(--gray-11)"),
                    ),
                    rx.fragment(
                        rx.text("Sign in to see load tests", weight="bold", size="4"),
                        rx.text("Each project's load tests are shown to the team that owns it. Sign in with Okta to "
                                "see your team's runs.", size="2", color="var(--gray-11)"),
                    ),
                ),
                spacing="1",
            ),
            align="center", spacing="4",
        ),
        padding="24px", width="100%", **PANEL,
    )


def performance_tab() -> rx.Component:
    return wide_page(
        rx.cond(
            PerformanceState.no_access,
            no_access_notice(),
            rx.vstack(
                filters(),
                access_note(),
                hero(),
                rx.cond(PerformanceState.runner_projects.length() > 0, run_card()),
                rx.cond(PerformanceState.error != "",
                        rx.callout(PerformanceState.error, icon="triangle_alert", color_scheme="red", width="100%")),
                rx.cond(
                    PerformanceState.loaded,
                    dash_card(
                        "gauge", "violet", "Load test runs", "newest first",
                        rx.cond(
                            PerformanceState.run_count > 0,
                            rx.vstack(
                                runs_table(),
                                table_footer(PerformanceState),
                                align="center", spacing="3", width="100%",
                            ),
                            empty_note("No load test runs in this range yet."),
                        ),
                    ),
                    rx.skeleton(rx.box(height="320px", **PANEL), loading=True, width="100%"),
                ),
                spacing="4", width="100%",
            ),
        ),
        on_unmount=PerformanceState.leave_runner,
    )
