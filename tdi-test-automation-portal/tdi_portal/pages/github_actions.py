"""GitOps tab: run the CI pipelines and see their health, per project.

ActionsState loads the runs (github_actions.py) and computes everything shown
from them (github_metrics.py). Every workflow links to its GitHub page.

Data is read live through the portal's GitHub App (see github_actions.py).
Runs can be started from the tab (Actions: write): start_run dispatches the
workflow, only for users with Permission.TRIGGER_JOB on the team that owns
it (UserState.can_trigger_team), checked
server-side.
Choosing a run's inputs needs Contents: read (the App has it); if the files
can't be read, a run starts with the workflow's default inputs.

While the tab is open and the browser tab visible, it polls about once a
minute (POLL_JS clicks a hidden button that runs ActionsState.poll), so new
runs and status changes appear without a refresh. See github_actions.poll for
how that stays cheap.

Project access: each project belongs to a team (roles.team_for_project). An
Admin sees every project; a User sees only the projects of the teams they're a
member of (UserState.can_see_team). The filter is applied on the server, to the
runs copied into this session, so other projects' runs never reach the browser.

Without the App configured the tab shows a "not connected" notice.
"""

import asyncio
import dataclasses
import json
import re
import time
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
import reflex as rx
from reflex_base.vars.base import Var

from tdi_portal import db
from tdi_portal import github_actions as gh
from tdi_portal.auth import UserState
from tdi_portal.nav import ROUTES, scroll_to_fragment
from tdi_portal.roles import Permission, team_for_project
from tdi_portal import github_metrics as m
from tdi_portal.pages.dashboard import (GRID, MUTED, PANEL, TICK, TONE_COLORS, TOOLTIP, AXIS_LINE, _delta,
                                       _project_label, _test_label)
from tdi_portal.pages.onboarding import hero_stat, link_button
from tdi_portal import s3_reports
from tdi_portal.s3_reports import format_duration
from tdi_portal.ui import COMPACT, GRAD_TEXT, HERO, HERO_BADGE, HERO_BTN, HERO_GHOST, NARROW_900, PHONE, focus_ring, scale_vars, two_columns, wide_page

PROJECTS = [
    {"id": "okta_one", "color": "blue", "icon": "layers"},
    {"id": "okta_one_studio", "color": "violet", "icon": "sparkles"},
    {"id": "okta_one_udp", "color": "teal", "icon": "database"},
    {"id": "external_cs", "color": "pink", "icon": "activity"},
    {"id": "infra", "color": "amber", "icon": "package"},
]
PROJECT_IDS = [p["id"] for p in PROJECTS]
RANGES = [("1", "24h"), ("7", "7 days"), ("30", "30 days")]
ENVS = [("all", "All", "layers", "gray"), ("dev", "DEV", "flask-conical", "blue"),
        ("uat", "UAT", "test-tube-diagonal", "amber"), ("prod", "PROD", "rocket", "red")]
ENV_IDS = [e for e, *_ in ENVS]
TRIGGER_FILTERS = [("all", "All"), ("scheduled", "Scheduled"), ("manual", "Manual")]
STATUS = {"success": ("Passed", "green"), "failure": ("Failed", "red"), "cancelled": ("Cancelled", "gray"),
          "timed_out": ("Timed out", "red"), "running": ("Running", "blue")}
OK_COLOR, FAIL_COLOR = "var(--green-9)", "var(--red-9)"
# Rows shown in Recent failures / Stage health before "Show all".
COMPACT_ROWS = 4
# Sections that can be collapsed, in page order.
SECTIONS = ("charts", "myruns", "activity", "workflows")
MIN_COMPARE_RUNS = 5


@dataclasses.dataclass
class RunMark:
    ok: bool = False
    state: str = ""
    url: str = ""
    title: str = ""


@dataclasses.dataclass
class MyRun:
    """A run the signed-in user started from the portal, with its live status."""
    key: str = ""           # stable id for the row: run id, or the DB row
    run_id: int = 0
    workflow: str = ""
    name: str = ""
    project: str = ""       # project label, for the filter and the badge
    ref: str = ""
    inputs: str = ""        # "environment=dev · notify_slack=true"
    started: str = ""       # "5m ago"
    started_full: str = ""  # "Oct 16 12:22 UTC", on hover
    status: str = ""        # Queued / Running / Passed / Failed / …
    color: str = "gray"
    duration: str = ""      # final duration, or elapsed so far while running
    url: str = ""
    active: bool = False    # queued or in progress: keep following it
    detail: str = ""        # "Running: smoke › Run tests" or "Failed: beacon-ui"
    attempt: int = 1
    report_url: str = ""    # the run's newest Dashboard report, if one matched
    report_label: str = ""  # "UI report · UAT"
    reports: int = 0        # how many matched


@dataclasses.dataclass
class ActivityRow:
    """One start / re-run / cancel, for Team activity and the admin log."""
    who: str = ""
    action: str = ""        # Started / Re-ran failed jobs / Cancelled
    workflow: str = ""
    project: str = ""
    ref: str = ""
    detail: str = ""
    when: str = ""
    when_full: str = ""
    ok: bool = True
    url: str = ""


ACTION_LABELS = {"start": "Started", "start_local": "Debugged on a laptop", "fix_pr": "Opened a fix PR", "rerun_failed": "Re-ran failed jobs", "cancel": "Cancelled"}


@dataclasses.dataclass
class RunChoice:
    # One option of a choice input: "rate_limit - Burst behaviour (5 tests)"
    # is shown as its key ("rate_limit") with the rest as a description.
    value: str = ""
    key: str = ""
    detail: str = ""
    color: str = "gray"
    icon: str = "circle"


@dataclasses.dataclass
class RunInput:
    # One workflow_dispatch input, as the run form renders it.
    name: str = ""
    type: str = "string"
    description: str = ""
    options: list[str] = dataclasses.field(default_factory=list)
    required: bool = False
    value: str = ""
    # Display only: a readable title and icon, the options split for the
    # dropdown, and the selected option's parts for the closed dropdown.
    title: str = ""
    icon: str = "sliders-horizontal"
    choices: list[RunChoice] = dataclasses.field(default_factory=list)
    value_key: str = ""
    value_detail: str = ""
    value_color: str = "gray"
    value_icon: str = "circle-dot"


@dataclasses.dataclass
class WorkflowRow:
    # Typed (not a dict) so the nested run strip can be rendered with foreach.
    name: str = ""
    file: str = ""
    url: str = ""
    orchestrator: bool = False
    trigger: str = ""
    rate: str = ""
    rate_tone: str = "flat"
    strip: list[RunMark] = dataclasses.field(default_factory=list)
    runs_label: str = ""
    last_status: str = ""
    last_color: str = "gray"
    last_when: str = ""
    last_url: str = ""
    last_actor: str = ""
    schedule: str = ""
    # Has a workflow_dispatch trigger, so the run form can offer it.
    dispatchable: bool = False
    pinned: bool = False
    flaky: bool = False
    flaky_why: str = ""         # "5 pass/fail flips in 14 runs"
    next_run: str = ""          # "Next: in 3h 12m (02:00 UTC)"
    trend: str = ""             # "▲ 32% slower" / "▼ 12% faster"
    trend_tone: str = "flat"


def _workflow_title(wf: str) -> str:
    """A name for a workflow with no runs to take its real name from."""
    return wf.removesuffix(".yml").replace("-", " ").title()


# ---- run form display: titles, icons and colours for workflow inputs ----

_WORDS = {"sha": "SHA", "ui": "UI", "id": "ID", "cs": "CS", "pii": "PII", "llm": "LLM"}
# By the input's name (whole name first, then any word in it).
_INPUT_ICONS = {"environment": "globe", "build_sha": "git-commit-horizontal", "deploy_sha": "git-commit-horizontal",
                "image_tag": "tag", "limit": "hash", "dataset": "database", "persona": "user-round",
                "test_suite": "list-checks", "test_batch": "layers", "bot_suite": "bot", "notify_slack": "message-square",
                "strict": "shield-alert"}
_WORD_ICONS = {"run": "play", "sha": "git-commit-horizontal", "slack": "message-square", "suite": "list-checks"}
_ENV_STYLE = {"dev": ("blue", "flask-conical"), "uat": ("amber", "test-tube-diagonal"), "prod": ("red", "rocket"),
              "both": ("violet", "copy")}
# Shown under an environment option that has no description of its own.
_ENV_DETAIL = {"dev": "Development: safe for trying things", "uat": "User acceptance: closest to production",
               "prod": "Production: public pages only, use with care", "both": "Runs against dev and uat"}
_CHOICE_COLORS = ["blue", "violet", "teal", "pink", "amber", "green", "cyan", "orange"]


def _input_title(name: str) -> str:
    words = [_WORDS.get(w, w) for w in name.split("_") if w]
    return " ".join([words[0][:1].upper() + words[0][1:], *words[1:]]) if words else name


def _input_icon(name: str) -> str:
    if name in _INPUT_ICONS:
        return _INPUT_ICONS[name]
    return next((_WORD_ICONS[w] for w in name.split("_") if w in _WORD_ICONS), "sliders-horizontal")


def _split_option(option: str) -> tuple[str, str]:
    key, sep, detail = option.partition(" - ")
    return (key.strip(), detail.strip()) if sep else (option, "")


def _choices(options: list[str]) -> list[RunChoice]:
    out = []
    for n, o in enumerate(options):
        key, detail = _split_option(o)
        color, icon = _ENV_STYLE.get(key.lower(), (_CHOICE_COLORS[n % len(_CHOICE_COLORS)], "circle-dot"))
        if key.lower() == "all":
            color, icon = "gray", "layers"
        detail = detail or _ENV_DETAIL.get(key.lower(), "")
        out.append(RunChoice(value=o, key=key, detail=detail, color=color, icon=icon))
    return out


def run_input(i: dict, value: str) -> RunInput:
    choices = _choices(i["options"]) if i["type"] == "choice" else []
    chosen = next((c for c in choices if c.value == value), None)
    key, detail = (chosen.key, chosen.detail) if chosen else _split_option(value)
    return RunInput(
        name=i["name"], type=i["type"], description=i["description"], options=i["options"], required=i["required"],
        value=value, title=_input_title(i["name"]), icon=_input_icon(i["name"]), choices=choices,
        value_key=key, value_detail=detail,
        value_color=chosen.color if chosen else "gray", value_icon=chosen.icon if chosen else "circle-dot",
    )


def _label(project: str) -> str:
    return "Infra" if project == "infra" else _project_label(project)


_DOW = {"0": "Sunday", "1": "Monday", "2": "Tuesday", "3": "Wednesday", "4": "Thursday", "5": "Friday", "6": "Saturday", "7": "Sunday"}


def _cron_label(cron: str) -> str:
    """'0 3 * * *' -> 'Daily 03:00 UTC'; '23 * * * *' -> 'Hourly at :23'. Shapes
    it doesn't recognise are shown as the raw cron, never guessed."""
    parts = cron.split()
    if len(parts) != 5:
        return cron
    minute, hour, dom, mon, dow = parts
    if minute.startswith("*/") and minute[2:].isdigit() and hour == dom == mon == dow == "*":
        step = int(minute[2:])
        # Steps restart each hour, so only a divisor of 60 is really "every N min".
        if step and 60 % step == 0:
            return f"Every {step} min"
        return "Hourly at " + ", ".join(f":{m:02d}" for m in range(0, 60, step)) if step else f"cron {cron}"
    if not minute.isdigit():
        return f"cron {cron}"
    if hour == "*" and dom == mon == dow == "*":
        return f"Hourly at :{int(minute):02d}"
    if hour.isdigit() and dom == mon == "*":
        at = f"{int(hour):02d}:{int(minute):02d} UTC"
        if dow == "*":
            return f"Daily {at}"
        if dow in ("1-5", "MON-FRI"):
            return f"Weekdays {at}"
        if dow in _DOW:
            return f"{_DOW[dow]}s {at}"
    return f"cron {cron}"


def _actor(run: dict | None, started_by: dict[int, str]) -> str:
    """Who started a run: the person, for runs started from the portal (GitHub
    only knows the portal's GitHub App); else GitHub's actor."""
    if not run:
        return ""
    return started_by.get(run["id"]) or run.get("actor", "")


def _extras(wf: str, runs: list[dict], info: dict | None, now_ts: float) -> dict:
    flaky = m.flakiness(runs)
    why = ""
    if flaky["flaky"]:
        bits = []
        if flaky["flips"] >= m.FLAKY_FLIPS:
            bits.append(f"{flaky['flips']} pass/fail flips")
        if flaky["retried_ok"] >= 2:
            bits.append(f"passed only on a re-run {flaky['retried_ok']}×")
        why = " · ".join(bits) + f" in {len(m.judged(runs))} runs"
    next_run = ""
    for cron in (info or {}).get("crons") or []:
        t = m.next_cron_run(cron)
        if t and (not next_run or t.timestamp() < next_run[0]):
            next_run = (t.timestamp(), f"Next {m.until(t.timestamp(), now_ts)} ({t:%H:%M} UTC)")
    change = m.trend_change(runs)
    trend, tone = "", "flat"
    if change and abs(change - 1) >= 0.15:
        pct = round(abs(change - 1) * 100)
        trend, tone = (f"▲ {pct}% slower", "bad") if change > 1 else (f"▼ {pct}% faster", "good")
    return {"flaky": flaky["flaky"], "flaky_why": why, "next_run": next_run[1] if next_run else "",
            "trend": trend, "trend_tone": tone}


def _audit(email: str, action: str, workflow: str, ref: str = "", run_id: int | None = None,
           ok: bool = True, detail: str = "") -> None:
    """Record one action; never let the audit write break the action itself."""
    try:
        db.record_action(email, action, gh.REPOS[0], workflow, ref, run_id, ok, detail)
    except Exception:
        pass


def _run_failed(state, msg: str, row_key: str = ""):
    """A row's failure is toasted; a form's goes inline. A dialog opened later
    mustn't receive the row's error. Called inside `async with state`."""
    if row_key:
        return rx.toast.error(msg, duration=8000)
    state.run_error = msg
    if not state.run_open:
        return rx.toast.error(msg, duration=8000)


def _row_key(row: dict) -> str:
    return f"run-{row['run_id']}" if row.get("run_id") else f"at-{row['started_at']:.3f}-{row['workflow']}"


def _my_run(row: dict, run: dict | None, now: float, progress: dict | None = None) -> MyRun:
    name = (run or {}).get("name") or row["workflow"].removesuffix(".yml").replace("-", " ").title()
    inputs = " · ".join(f"{k}={v}" for k, v in (row.get("inputs") or {}).items()) or "default inputs"
    progress = progress or {}
    detail = ""
    if run is None:
        status, color, active = ("Started" if row["run_id"] is None else "Queued"), "gray", row["run_id"] is not None
    elif run["status"] != "completed":
        queued = run["status"] in ("queued", "requested", "waiting", "pending")
        status, color, active = ("Queued" if queued else "Running"), "blue", True
        if progress.get("current"):
            detail = "Now: " + progress["current"]
    else:
        status, color = STATUS.get(run["conclusion"], (run["conclusion"].replace("_", " ").title(), "gray"))
        active = False
        if progress.get("failed"):
            detail = "Failed: " + ", ".join(progress["failed"][:3]) + (f" +{len(progress['failed']) - 3}" if len(progress["failed"]) > 3 else "")
    if (run or {}).get("duration_s"):
        duration = format_duration(run["duration_s"])
    elif active and run and run["status"] != "completed":
        duration = format_duration(max(0.0, now - row["started_at"])) + " so far"
    else:
        duration = ""
    project = gh.WORKFLOW_PROJECTS.get(row["workflow"], "")
    return MyRun(key=_row_key(row), run_id=int(row["run_id"] or 0), workflow=row["workflow"], name=name,
                 project=_label(project) if project else "", ref=row["ref"], inputs=inputs,
                 started=m.ago(row["started_at"], now),
                 started_full=datetime.fromtimestamp(row["started_at"], timezone.utc).strftime("%b %d %H:%M UTC"),
                 status=status, color=color, duration=duration, url=(run or {}).get("url") or row["url"],
                 active=active, detail=detail, attempt=int((run or {}).get("attempt") or 1))


def _shell_quote(value: str) -> str:
    # Single-quote anything that isn't plainly safe, so a copied command runs as shown.
    return value if re.fullmatch(r"[A-Za-z0-9._/:=@%+-]+", value or "") else "'" + (value or "").replace("'", "'\\''") + "'"


def _round(value: float | None, digits: int = 0) -> float | None:
    return None if value is None else round(value, digits)


def _rounded_delta(now, before, fmt, higher_is_better):
    # Compare at the precision shown, so 23.4 vs 23.1 minutes reads "no change"
    # rather than "▲ 0" in the bad colour.
    return _delta(now, before, fmt, higher_is_better)


def _rate_text(rate: float | None) -> str:
    return "—" if rate is None else f"{rate:.0f}%"


class ActionsState(rx.State):
    # Backend-only: every run stays on the server; the browser only receives
    # what the cards and the workflow list are computed from it.
    _runs: list[dict[str, Any]] = []
    connected: bool = True
    loaded: bool = False
    loading: bool = False
    error: str = ""
    loaded_at: str = ""
    # "app" (the portal's GitHub App) or "token" (a local GITHUB_TOKEN / gh login).
    source: str = ""
    # Whether the workflow files could be read (Contents: read). Without it the
    # triggers come from the runs, and runs start with default inputs.
    contents: bool = True
    _as_of: float = 0.0
    # From the fetch: each workflow's real triggers and each repo's default branch.
    _triggers: dict[str, dict] = {}
    _default_branch: dict[str, str] = {}
    # Tracked workflow files that exist in the repo (from the Actions API).
    _present: list[str] = []
    project: str = PROJECT_IDS[0]
    # Projects this user may see, set from UserState on every load/poll.
    allowed_projects: list[str] = []
    days: str = "7"
    trigger: str = "all"
    search: str = ""
    # Health is about the default branch; feature-branch experiments (push,
    # PR, manual runs on a branch) are opt-in.
    branch_scope: str = "default"
    # "all", or dev / uat / prod: runs with a job on that environment (job
    # names say it: "Studio Smoke [uat]", "P0 Smoke - dev"). Within those runs
    # only that environment's jobs count, so stage health follows it too.
    env: str = "all"
    # Run form (see github_actions.dispatch).
    run_open: bool = False
    # The header's "Run workflows" picker, which hands off to the run form.
    pick_open: bool = False
    pick_project: str = ""
    pick_search: str = ""
    run_workflow: str = ""
    run_name: str = ""
    run_ref: str = "main"
    run_values: dict[str, str] = {}
    run_error: str = ""
    run_busy: bool = False
    # Safeguards shown in the run form before Start run: other runs of this
    # workflow already in progress, and why this run deserves a second look.
    run_in_progress: int = 0
    run_warnings: list[str] = []
    run_confirmed: bool = False
    # Run again's saved inputs stay separate from a dialog opened meanwhile.
    _run_again_request: dict[str, Any] = {}
    # The "details" drawer for one of the user's runs: why it failed (from the
    # run's JUnit artifacts) and the last lines of a job's log.
    detail_open: bool = False
    detail_key: str = ""
    detail_title: str = ""
    detail_loading: bool = False
    detail_error: str = ""
    detail_tests: int = 0
    detail_failures: list[dict[str, str]] = []
    detail_more: int = 0
    detail_source: str = ""
    detail_jobs: list[dict[str, str]] = []
    detail_job: str = ""
    detail_log: list[str] = []
    detail_url: str = ""
    # Saved branch + inputs for the open workflow, and the name being typed.
    run_presets: list[dict[str, str]] = []
    _run_presets: list[dict] = []
    preset_name: str = ""
    preset_busy: bool = False         # saving or deleting a preset
    dispatch_enabled: bool = gh.DISPATCH_ENABLED
    # Whether the signed-in user may start this workflow (Trigger jobs + owning
    # team), set by open_run. Only shapes the form: start_run checks again.
    may_trigger: bool = False
    run_team: str = ""
    # Runs this user started from the portal, newest first, with live status.
    my_runs: list[MyRun] = []
    my_runs_limit: int = db.RECENT_RUNS_LIMIT
    my_runs_more: bool = False        # more stored than shown
    my_runs_filter: str = "all"       # all | active | failed
    my_runs_updated: str = ""         # "12:24:08 UTC"
    my_runs_busy: bool = False
    # Key of the run a Re-run failed / Cancel / Run again is working on, so its
    # buttons spin and a second click on any of them does nothing meanwhile.
    row_busy: str = ""
    # Compact cards show COMPACT_ROWS; "Show all" expands them.
    failures_all: bool = False
    stages_all: bool = False
    # Collapsed sections, kept in the browser (comma-separated, like the
    # Onboarding steps): charts, myruns, activity, workflows.
    collapsed_csv: str = rx.LocalStorage("", name="tdi_ga_collapsed", sync=True)
    # Workflows this user pinned to the top of the list, and who started
    # portal runs (GitHub only shows the portal's bot).
    pinned: list[str] = []
    _started_by: dict[int, str] = {}
    # Team activity (runs started by people on the user's teams) and, for
    # admins, the full audit log of who started / re-ran / cancelled what.
    activity: list[ActivityRow] = []
    activity_scope: str = "team"      # team | all (all = admin audit log)
    activity_open: bool = False
    activity_loading: bool = False
    activity_loaded: bool = False     # first read done: "No activity yet" is true from here
    activity_error: str = ""
    is_admin_view: bool = False
    # Last status seen per run, to toast once when one finishes.
    _my_last_status: dict[str, str] = {}
    # Run id -> the attempt a re-run started from the portal will be. Until
    # GitHub reports it, the cached (finished) earlier attempt isn't trusted.
    _awaiting_attempt: dict[int, int] = {}
    # Reports for finished runs: refreshed when one of the user's runs
    # finishes, then a few more times (uploads lag the run's end).
    _report_checks: dict[int, int] = {}
    _reports_checked_at: float = 0.0
    # Live cold start: runs show first; job-based cards fill in after.
    jobs_pending: int = 0
    _filling_jobs: bool = False

    # ---- scoping ----

    def _on_scope(self, r: dict) -> bool:
        # A run with no recorded branch counts.
        if self.branch_scope == "all" or not r.get("branch"):
            return True
        return r["branch"] == self._default_branch.get(r["repo"], "main")

    def _env_view(self, runs: list[dict]) -> list[dict]:
        """Runs on the chosen environment, each with only that environment's
        jobs (shared jobs such as a summary, with none named, are kept)."""
        if self.env == "all":
            return runs
        out = []
        for r in runs:
            mine = [j for j in r["jobs"] if m.job_env(j["name"]) == self.env]
            if not mine:
                continue
            run = {**r, "jobs": [j for j in r["jobs"] if m.job_env(j["name"]) in ("", self.env)]}
            # A run that tests dev and uat passes on UAT when its uat jobs pass.
            if r["status"] == "completed":
                # Fixed precedence, not job order: a real failure outranks a cancelled job.
                seen = {j["conclusion"] for j in mine}
                run["conclusion"] = next((c for c in ("failure", "timed_out", "cancelled") if c in seen), "success")
            out.append(run)
        return out

    def _scoped(self, start_days_ago: int, end_days_ago: int = 0, project: str | None = None) -> list[dict]:
        now = time.time()
        lo, hi = now - start_days_ago * m.DAY, now - end_days_ago * m.DAY
        project = project or self.project
        return self._env_view([r for r in self._runs
                               if r["project"] == project and lo <= r["created_at"] < hi and self._on_scope(r)])

    @rx.var
    def _current(self) -> list[dict[str, Any]]:
        return self._scoped(int(self.days))

    @rx.var
    def _previous(self) -> list[dict[str, Any]]:
        d = int(self.days)
        # Only when the fetch reaches back far enough to cover the whole prior
        # period; otherwise a partial period would read as a big swing.
        if 2 * d > gh.WINDOW_DAYS:
            return []
        return self._scoped(2 * d, d)

    # ---- source ----

    @rx.var
    def source_label(self) -> str:
        if self.source == "app":
            return "Live from GitHub · auto-updating"
        if self.source == "token":
            return "Live · your GitHub login"
        return ""

    # ---- header ----

    @rx.var
    def project_tabs(self) -> list[dict[str, str]]:
        return [
            {
                "id": p["id"],
                "label": _label(p["id"]),
                "color": p["color"],
                "icon": p["icon"],
                "rate": _rate_text(m.success_rate(self._scoped(int(self.days), project=p["id"]))),
            }
            for p in PROJECTS if p["id"] in self.allowed_projects
        ]

    @rx.var
    def project_choice(self) -> dict[str, str]:
        """The project dropdown's closed value: the chosen project's tab."""
        return next((t for t in self.project_tabs if t["id"] == self.project),
                    {"id": self.project, "label": _label(self.project), "color": "gray", "icon": "layers", "rate": "—"})

    @rx.var
    def no_access(self) -> bool:
        return self.loaded and not self.allowed_projects

    @rx.var
    def sees_all(self) -> bool:
        return len(self.allowed_projects) == len(PROJECT_IDS)

    @rx.var
    def project_label(self) -> str:
        return _label(self.project)

    @rx.var
    def project_color(self) -> str:
        return next(p["color"] for p in PROJECTS if p["id"] == self.project)

    @rx.var
    def project_stroke(self) -> str:
        return f"var(--{self.project_color}-9)"

    @rx.var
    def summary(self) -> list[dict[str, str]]:
        cutoff = time.time() - int(self.days) * m.DAY
        everything = self._env_view([r for r in self._runs if r["created_at"] >= cutoff and self._on_scope(r)])
        # Latest judged run per workflow, within the range: a manual workflow
        # whose last run failed a month ago and hasn't run since isn't "failing now".
        latest: dict[str, dict] = {}
        for r in m.judged(everything):
            latest.setdefault(r["workflow"], r)
        return [
            {"value": f"{len(everything):,}", "label": f"runs · last {dict(RANGES)[self.days]}", "icon": "play", "color": "blue"},
            {"value": _rate_text(m.success_rate(everything)), "label": "success, all projects" if self.sees_all else "success, your projects", "icon": "circle-check", "color": "green"},
            {"value": str(sum(r["conclusion"] != "success" for r in latest.values())), "label": "failing now (last run red)", "icon": "triangle-alert", "color": "red"},
            {"value": str(len({r["workflow"] for r in everything})), "label": "workflows active in range", "icon": "layers", "color": "violet"},
        ]

    # ---- KPIs ----

    @rx.var
    def kpis(self) -> list[dict[str, str]]:
        now, before = self._current, self._previous
        # Comparing against one or two runs reads as a huge swing (Infra: one
        # failed run before, two passes now = "▲ 100 pts"), so only compare
        # when both periods have enough runs to mean something.
        has_prior = len(m.judged(before)) >= MIN_COMPARE_RUNS and len(m.judged(now)) >= MIN_COMPARE_RUNS
        # Why there's no comparison, when there isn't one: no history yet for the
        # previous period (a new repo or workflow), or too few runs in either.
        why = "" if has_prior else ("no history for the previous period yet" if not before
                                    else f"too few runs to compare (under {MIN_COMPARE_RUNS})")

        def tile(label, value, delta, note, icon, color):
            text, tone = delta if has_prior and delta else ("", "flat")
            if why and not note and now:
                note = why
            return {"label": label, "value": value, "delta": text, "tone": tone,
                    "note": note if not text else "vs previous", "icon": icon, "color": color}

        rate, prate = m.success_rate(now), m.success_rate(before)
        fix = m.time_to_fix(now)
        queue, pqueue = m.median_or_none(r["queue_s"] for r in now), m.median_or_none(r["queue_s"] for r in before)
        mins, pmins = m.ci_minutes(now), m.ci_minutes(before)
        dur, pdur = m.median_or_none(r["duration_s"] for r in now), m.median_or_none(r["duration_s"] for r in before)
        return [
            tile("Pipeline success", _rate_text(rate) if rate is None else f"{rate:.1f}%",
                 _rounded_delta(_round(rate, 1), _round(prate, 1), lambda d: f"{d:.1f} pts", True), "no runs yet" if rate is None else "", "circle-check", "green"),
            tile("Time to fix red", "—" if fix is None else format_duration(fix),
                 _rounded_delta(_round(fix), _round(m.time_to_fix(before)), format_duration, False),
                 "median, failure → next green" if fix is not None else "no failures fixed in range", "activity", "pink"),
            tile("Median run time", "—" if dur is None else format_duration(dur),
                 _rounded_delta(_round(dur), _round(pdur), format_duration, False), "", "clock", "indigo"),
            tile("Queue wait", "—" if queue is None else format_duration(queue),
                 _rounded_delta(_round(queue), _round(pqueue), format_duration, False), "first job waiting for a runner", "hourglass", "teal"),
            tile("CI minutes", f"{mins:,.0f}",
                 _rounded_delta(round(mins), round(pmins), lambda d: f"{d:,.0f}", False) if pmins else None,
                 "runner time used", "gauge", "orange"),
        ]

    # ---- charts ----

    @rx.var
    def chart_rows(self) -> list[dict[str, Any]]:
        return m.daily(self._current, m.bucket_keys(int(self.days)))

    @rx.var
    def has_runs(self) -> bool:
        return bool(self._current)

    @rx.var
    def has_durations(self) -> bool:
        # Two points draw a filled slab, not a trend.
        return sum(r["median_min"] is not None for r in self.chart_rows) >= 3

    @rx.var
    def triggers(self) -> list[dict[str, Any]]:
        return [
            {**t, "width": f"{t['pct']}%", "pct_label": f"{t['pct']}%", "title": f"{t['name']}: {t['count']} runs ({t['pct']}%)"}
            for t in m.trigger_mix(self._current)
        ]

    @rx.var
    def trigger_note(self) -> str:
        mix = self.triggers
        manual = next((t for t in mix if t["name"] == "Manual"), None)
        if manual and manual["pct"] > 40:
            return f"{manual['pct']}% of runs are started by hand. Scheduling the common ones would save effort."
        return f"Most runs come from {mix[0]['name'].lower()} triggers." if mix else ""

    @rx.var
    def slow_jobs(self) -> list[dict[str, str]]:
        return [{"name": j["name"], "time": format_duration(j["median_s"]), "width": f"{j['pct']}%"} for j in m.slowest_jobs(self._current)]

    @rx.var
    def failing(self) -> list[dict[str, str]]:
        return [{"name": f["name"], "failed_label": str(f["failed"]), "of_label": f"/ {f['total']}", "width": f"{f['pct']}%"}
                for f in m.most_failing(self._current)]

    @rx.var
    def env_compare(self) -> list[dict[str, str]]:
        """Pass rate per environment for the selected project and range, from
        job names ("… [uat]"). Empty when jobs don't name an environment."""
        out = []
        for env, d in sorted(m.by_environment(self._current).items(), key=lambda x: ("dev", "uat", "prod").index(x[0])):
            rate = d["rate"]
            out.append({"env": env.upper(), "rate": _rate_text(rate), "jobs": f"{d['jobs']} jobs",
                        "width": f"{max(2, round(rate))}%",
                        "color": "var(--green-9)" if rate >= 90 else "var(--red-9)" if rate < 75 else "var(--amber-9)"})
        return out

    @rx.var
    def env_gap(self) -> str:
        """A one-line read of the comparison, when the gap is worth noticing."""
        d = m.by_environment(self._current)
        if "dev" in d and "uat" in d and d["dev"]["jobs"] >= 5 and d["uat"]["jobs"] >= 5:
            gap = d["uat"]["rate"] - d["dev"]["rate"]
            if abs(gap) >= 10:
                worse = "UAT" if gap < 0 else "DEV"
                return f"{worse} is {abs(round(gap))} points lower: likely an environment issue rather than the tests."
        return ""

    @rx.var
    def calendar(self) -> list[dict[str, str]]:
        """The last 30 days of scheduled runs for the selected project: one
        cell per UTC day, pass / fail / none."""
        runs = self._scoped(30)
        return [{"day": c["day"], "label": c["label"], "state": c["state"],
                 "title": (f"{c['label']}: no scheduled run" if c["state"] == "none"
                           else f"{c['label']}: {c['runs'] - c['failed']} passed, {c['failed']} failed")}
                for c in m.nightly_calendar(runs, 30)]

    @rx.var
    def calendar_summary(self) -> str:
        cells = m.nightly_calendar(self._scoped(30), 30)
        ran = [c for c in cells if c["state"] != "none"]
        if not ran:
            return "No scheduled runs in the last 30 days."
        green = sum(c["state"] == "pass" for c in ran)
        return f"{green} of {len(ran)} scheduled days fully green"

    # ---- run form ----

    def _run_spec(self, workflow: str = "") -> list[dict]:
        return (self._triggers.get(workflow or self.run_workflow) or {}).get("inputs") or []

    @rx.var
    def branch_options(self) -> list[str]:
        """Branches to pick from: the default branch, then branches this
        workflow (and the repo) ran on recently, newest first. Listing every
        branch needs Contents: read."""
        default = next(iter(self._default_branch.values()), "main")
        seen: list[str] = [default]
        for wf_first in (True, False):
            for r in self._runs:
                b = r.get("branch") or ""
                if b and b not in seen and ((r["workflow"] == self.run_workflow) == wf_first):
                    seen.append(b)
                if len(seen) >= 15:
                    return seen
        return seen

    @rx.var
    def can_start(self) -> bool:
        return self.dispatch_enabled and self.may_trigger

    @rx.var
    def run_inputs(self) -> list[RunInput]:
        return [run_input(i, self.run_values.get(i["name"], gh.choice_default(i)) or "") for i in self._run_spec()]

    @rx.var
    def run_gh_url(self) -> str:
        # GitHub's own "Run workflow" page, the way to start a run until this is on.
        return gh.workflow_url(gh.REPOS[0], self.run_workflow) if self.run_workflow else ""

    @rx.var
    def run_cli(self) -> str:
        """The same run as a gh command, built from the form, so it can be
        started from a terminal today with exactly these inputs."""
        if not self.run_workflow:
            return ""
        try:
            # Without the workflow file no inputs are sent; the defaults apply.
            inputs = gh.validate_dispatch(self._run_spec(), self.run_values) if self.contents else {}
        except gh.DispatchError:
            inputs = {}
        flags = "".join(f" \\\n  -f {k}={_shell_quote(v)}" for k, v in inputs.items())
        return f"gh workflow run {self.run_workflow} -R {gh.REPOS[0]} --ref {_shell_quote(self.run_ref or 'main')}{flags}"

    # ---- "Run workflows" in the header: pick one, then the run form above ----

    @rx.var
    def runnable(self) -> list[dict[str, str]]:
        """Workflows the header's picker offers: every project this user may
        see, workflows that are in the repo and can be started by hand. Who may
        actually start one is open_run's and start_run's check."""
        names: dict[str, str] = {}
        seen_events: dict[str, set[str]] = {}
        for r in self._runs:
            names.setdefault(r["workflow"], r["name"])
            seen_events.setdefault(r["workflow"], set()).add(r["event"])
        rows = []
        for wf, project in gh.WORKFLOW_PROJECTS.items():
            if project not in self.allowed_projects:
                continue
            if wf not in names and wf not in self._triggers and wf not in self._present:
                continue
            info = self._triggers.get(wf)
            events = set(info["events"]) if info else seen_events.get(wf, set())
            if self.contents and "workflow_dispatch" not in events:
                continue
            style = next(p for p in PROJECTS if p["id"] == project)
            inputs = len((info or {}).get("inputs") or [])
            rows.append({"file": wf, "project": _label(project), "project_id": project,
                         "color": style["color"], "icon": style["icon"],
                         "name": names.get(wf) or _workflow_title(wf),
                         "inputs": f"{inputs} input{'' if inputs == 1 else 's'}" if info else "",
                         "kind": "Orchestrator" if wf in gh.ORCHESTRATORS else ""})
        return sorted(rows, key=lambda w: (w["project"], w["name"].lower()))

    @rx.var
    def pick_projects(self) -> list[dict[str, str]]:
        """The picker's project chips: "All", then each project it lists."""
        counts: dict[str, int] = {}
        for w in self.runnable:
            counts[w["project_id"]] = counts.get(w["project_id"], 0) + 1
        return [{"id": "", "label": "All", "count": str(sum(counts.values())), "color": "gray", "icon": "layout-grid"}] + [
            {"id": p["id"], "label": _label(p["id"]), "count": str(counts[p["id"]]), "color": p["color"], "icon": p["icon"]}
            for p in PROJECTS if p["id"] in counts]

    @rx.var
    def pick_rows(self) -> list[dict[str, str]]:
        q = self.pick_search.strip().lower()
        return [w for w in self.runnable
                if (not self.pick_project or w["project_id"] == self.pick_project)
                and (not q or q in w["name"].lower() or q in w["file"])]

    @rx.var
    def pick_project_choice(self) -> dict[str, str]:
        return next((p for p in self.pick_projects if p["id"] == self.pick_project), self.pick_projects[0])

    @rx.var
    def pick_project_label(self) -> str:
        return self.pick_project_choice["label"]

    @rx.var
    def pick_project_icon(self) -> str:
        return self.pick_project_choice["icon"]

    @rx.var
    def pick_project_color(self) -> str:
        return self.pick_project_choice["color"]

    @rx.event
    def set_pick_project(self, value: str):
        # The dropdown can't hold an empty value, so "All" is "all".
        self.pick_project = "" if value == "all" else value

    @rx.event
    def set_pick_search(self, value: str):
        self.pick_search = value[:100]

    @rx.event
    def set_pick_open(self, value: bool):
        self.pick_open = value
        if value:
            # Open on the project being looked at, with no leftover search.
            self.pick_project = self.project if self.project in self.allowed_projects else ""
            self.pick_search = ""

    @rx.event
    def pick_workflow(self, workflow: str):
        self.pick_open = False
        return ActionsState.open_run(workflow)

    @rx.event
    async def open_run(self, workflow: str):
        # Without Contents: read there's no file to read inputs from; the run
        # still starts, with the workflow's own defaults.
        if gh.WORKFLOW_PROJECTS.get(workflow) not in self.allowed_projects:
            return rx.toast.error("You don't have access to this project.")
        if workflow not in gh.WORKFLOW_PROJECTS or (self.contents and workflow not in self._triggers):
            return rx.toast.error("This workflow's inputs couldn't be read.")
        self.run_workflow = workflow
        self.run_name = next((r["name"] for r in self._runs if r["workflow"] == workflow), _workflow_title(workflow))
        self.run_ref = next(iter(self._default_branch.values()), "main")
        self.run_values = {}
        self.run_error = ""
        team = gh.workflow_team(workflow)
        self.run_team = team.label
        user = await self.get_state(UserState)
        user.refresh_grants()
        self.may_trigger = user.can_trigger_team(team)
        self.run_in_progress = sum(1 for r in gh._runs if r["workflow"] == workflow and r["status"] != "completed")
        self.run_confirmed = False
        self._update_run_warnings()
        self.preset_name = ""
        self.run_open = True
        return ActionsState.load_presets

    @rx.event(background=True)
    async def load_presets(self):
        async with self:
            email = (await self.get_state(UserState)).email
            workflow = self.run_workflow
        if not email or not workflow:
            return
        try:
            found = await asyncio.get_running_loop().run_in_executor(None, lambda: db.presets(email, workflow))
        except Exception:
            found = []
        async with self:
            if self.run_workflow == workflow:
                self._run_presets = found
                self.run_presets = [{"name": p["name"], "summary": p["ref"] + " · " + (
                    " · ".join(f"{k}={v}" for k, v in p["inputs"].items()) or "default inputs")} for p in found]

    @rx.event
    def use_preset(self, name: str):
        p = next((p for p in self._run_presets if p["name"] == name), None)
        if p is None:
            return
        known = {i["name"] for i in self._run_spec()}
        self.run_ref = p["ref"]
        # Only inputs the workflow still declares; a removed one is dropped.
        self.run_values = {k: str(v) for k, v in p["inputs"].items() if not self.contents or k in known}
        self.run_error = ""
        self._update_run_warnings()
        return rx.toast.info(f"Loaded preset “{name}”.", duration=2000)

    @rx.event
    def set_preset_name(self, value: str):
        self.preset_name = value[:60]

    @rx.event(background=True)
    async def save_preset(self):
        async with self:
            if self.preset_busy:
                return
            name = self.preset_name.strip()
            email = (await self.get_state(UserState)).email
            workflow, ref = self.run_workflow, self.run_ref or "main"
            try:
                inputs = gh.validate_dispatch(self._run_spec(), self.run_values) if self.contents else dict(self.run_values)
            except gh.DispatchError as e:
                return rx.toast.error(str(e))
            if not name:
                return rx.toast.error("Give the preset a name.")
            self.preset_busy = True
        try:
            await asyncio.get_running_loop().run_in_executor(None, lambda: db.save_preset(email, workflow, name, ref, inputs))
        except ValueError as e:
            return rx.toast.error(str(e))
        except Exception:
            return rx.toast.error("Couldn't save the preset.")
        finally:
            async with self:
                self.preset_busy = False
        async with self:
            self.preset_name = ""
        return [rx.toast.success(f"Saved preset “{name}”.", duration=2000), ActionsState.load_presets]

    @rx.event(background=True)
    async def delete_preset(self, name: str):
        async with self:
            if self.preset_busy:
                return
            email = (await self.get_state(UserState)).email
            workflow = self.run_workflow
            self.preset_busy = True
        try:
            await asyncio.get_running_loop().run_in_executor(None, lambda: db.delete_preset(email, workflow, name))
        except Exception:
            return rx.toast.error("Couldn't delete the preset.")
        finally:
            async with self:
                self.preset_busy = False
        return [rx.toast.success(f"Deleted preset “{name}”.", duration=2000), ActionsState.load_presets]

    @rx.event
    def set_run_open(self, value: bool):
        self.run_open = value

    @rx.event
    def set_run_value(self, name: str, value: str | bool):
        if any(i["name"] == name for i in self._run_spec()):
            self.run_values = {**self.run_values, name: str(value).lower() if isinstance(value, bool) else str(value)[:500]}
            self.run_error = ""
            self._update_run_warnings()

    @rx.event
    def set_run_ref(self, value: str):
        self.run_ref = value.strip()[:200]
        self._update_run_warnings()

    def _update_run_warnings(self):
        """Why this run deserves a second look; each one must be confirmed."""
        out = []
        if self.run_in_progress:
            out.append(f"{self.run_in_progress} run(s) of this workflow are already in progress. Starting another runs them side by side.")
        if self.run_workflow in gh.ORCHESTRATORS:
            out.append("This is a full orchestrator: it starts every suite it covers and can take a long time.")
        values = {**{i["name"]: gh.choice_default(i) for i in self._run_spec()}, **self.run_values}
        env = (values.get("environment") or values.get("test_env") or "").lower()
        if env in ("uat", "prod", "both"):
            out.append(f"It runs against {env.upper()}.")
        elif not self.contents and self.run_workflow.endswith("prod-chat-smoke.yml"):
            out.append("It runs against PROD.")
        self.run_warnings = out
        self.run_confirmed = False

    @rx.event
    def set_run_confirmed(self, value: bool):
        self.run_confirmed = bool(value)

    @rx.event(background=True)
    async def start_run(self, row_key: str = ""):
        # Authorisation is enforced here, server-side: the disabled button is
        # only a hint. dispatch() also refuses when GITHUB_ACTIONS_DISPATCH=0.
        async with self:
            if self.run_busy:
                return
            if row_key:
                request = self._run_again_request
                if self.row_busy != row_key or request.get("key") != row_key:
                    return
                self._run_again_request = {}  # consume the row's continuation once
                workflow, ref, values = request["workflow"], request["ref"], request["values"]
            else:
                if self.row_busy:
                    return  # Run again is still reading its inputs or waiting to start
                workflow, ref, values = self.run_workflow, self.run_ref, dict(self.run_values)
            # A different dialog may open before the next lock: capture this
            # request's schema and safeguards together with its inputs.
            spec = deepcopy(self._run_spec(workflow) if row_key else self._run_spec())
            contents = self.contents
            confirmed = bool(row_key) or not self.run_warnings or self.run_confirmed
            self.run_busy = True
        try:
            async with self:
                try:
                    user = await self.get_state(UserState)
                    # Current grants, not the ones read at page load: a revoked
                    # team or Trigger jobs permission must stop this start.
                    user.refresh_grants()
                except Exception:
                    return _run_failed(self, "Project access couldn't be checked, so the run wasn't started. Try again shortly.", row_key)
                if not user.can(Permission.TRIGGER_JOB):
                    return _run_failed(self, "You don't have permission to start runs (Trigger jobs). Ask a portal admin.", row_key)
                team = gh.workflow_team(workflow)
                if not user.can_trigger_team(team):
                    return _run_failed(self, f"Only the {team.label} team (or an admin) can start this workflow.", row_key)
                try:
                    # Without Contents: read there's no spec to check against, so
                    # nothing is sent and GitHub applies the workflow's defaults.
                    inputs = gh.validate_dispatch(spec, values) if contents else {}
                except gh.DispatchError as e:
                    return _run_failed(self, str(e), row_key)
                # Run again re-uses a run the user already confirmed once.
                if not confirmed:
                    return _run_failed(self, "Tick the box to confirm, then start the run.")
                ref, email = ref or "main", user.email
            # Per-person limit, so a slip can't flood GitHub (and Slack alerts).
            # The start is reserved before dispatching, in one transaction with the
            # count, so two tabs can't both slip past it.
            loop = asyncio.get_running_loop()
            try:
                reservation = await loop.run_in_executor(None, lambda: db.reserve_run(email, gh.REPOS[0], workflow, ref, inputs))
            except db.RunLimitReached as e:
                async with self:
                    return _run_failed(self, f"You've started {e.count} runs in the last hour (limit {db.RUNS_PER_HOUR}). "
                                             "Try again later, or ask in #tdi-devprod-support.", row_key)
            except Exception:
                # Without the database there's no limit to check and no record to
                # follow the run by; starting anyway would leave it untracked.
                async with self:
                    return _run_failed(self, "The portal's database isn't reachable, so the run wasn't started. Try again shortly.", row_key)
            run_id, url = None, ""
            try:
                started = await loop.run_in_executor(None, lambda: gh.dispatch_run(gh.REPOS[0], workflow, ref, inputs))
                url, error, run_id = started["url"], "", started["run_id"]
            except (gh.DispatchError, gh.GitHubError) as e:
                error = str(e)
            except httpx.HTTPError as e:
                error = f"Couldn't reach GitHub: {type(e).__name__}"
            tracked = True
            try:
                if error:
                    await loop.run_in_executor(None, lambda: db.release_run(reservation))
                else:
                    await loop.run_in_executor(None, lambda: db.finish_run(reservation, run_id, url))
            except Exception:
                # GitHub already accepted the run: say so, and don't invite a second start.
                tracked = error != ""
            detail = error or (" · ".join(f"{k}={v}" for k, v in inputs.items()) or "default inputs")
            await loop.run_in_executor(None, lambda: _audit(email, "start", workflow, ref, run_id, not error, detail))
            async with self:
                if error:
                    return _run_failed(self, error, row_key)
                if not row_key:
                    self.run_open = False
            if not tracked:
                warning = rx.toast.warning("The run started on GitHub, but the portal couldn't record it, so it won't appear "
                                           "under “Runs you started”. Opening it on GitHub; don't start it again.", duration=12000)
                return [warning, rx.redirect(url, is_external=True)] if url else warning
            # Stay on the tab: the run shows under "Runs you started" and is
            # followed live from there. Its GitHub page is one click away.
            return [rx.toast.success("Run started. Follow it under “Runs you started”.", duration=5000),
                    ActionsState.refresh_my_runs]
        finally:
            async with self:
                self.run_busy = False
                if row_key and self.row_busy == row_key:
                    self.row_busy = ""

    @rx.event(background=True)
    async def refresh_my_runs(self):
        """Read this user's portal-started runs and each one's live status.
        Finished runs come from the shared cache when it has them; queued and
        running ones are asked about directly (status plus the job running now),
        so their state is current. A run that finishes since the last refresh
        gets one toast, so the user notices without watching the list."""
        async with self:
            if self.my_runs_busy:
                return
            user = await self.get_state(UserState)
            email = user.email
            allowed = set(self.allowed_projects)
            limit = self.my_runs_limit
            self.my_runs_busy = True
        if not email:
            async with self:
                self.my_runs_busy = False
            return
        loop = asyncio.get_running_loop()
        try:
            # One extra row tells whether "Show more" has anything to show.
            rows = await loop.run_in_executor(None, lambda: db.triggered_runs(email, limit + 1))
        except Exception:  # the DB being unreachable mustn't break the tab
            async with self:
                self.my_runs_busy = False
            return
        more, rows = len(rows) > limit, rows[:limit]
        cached = {r["id"]: r for r in gh._runs}
        async with self:
            awaiting = dict(self._awaiting_attempt)
        now = time.time()
        out, followed = [], {}
        for row in rows:
            if gh.WORKFLOW_PROJECTS.get(row["workflow"]) not in allowed:
                continue  # access was removed since: don't show it
            run = cached.get(row["run_id"]) if row["run_id"] else None
            progress = None
            want = awaiting.get(row["run_id"])
            stale = run is not None and want is not None and (run.get("attempt") or 1) < want
            if row["run_id"] and (run is None or run["status"] != "completed" or stale):
                try:
                    fresh = await loop.run_in_executor(None, lambda r=row: gh.run_status(r["repo"], r["run_id"]))
                    if fresh and want is not None and (fresh.get("attempt") or 1) < want:
                        # GitHub hasn't registered the re-run yet: show it as queued.
                        fresh = {**fresh, "status": "queued", "conclusion": "running", "duration_s": None,
                                 "attempt": want}
                    elif fresh:
                        awaiting.pop(row["run_id"], None)
                        await loop.run_in_executor(None, lambda f=fresh: gh.remember_run(f))
                    run = fresh or run
                    if run and run["status"] != "completed":
                        progress = await loop.run_in_executor(None, lambda r=row: gh.run_progress(r["repo"], r["run_id"]))
                except (gh.GitHubError, httpx.HTTPError):
                    pass  # keep what we have; the next refresh tries again
            followed[row["run_id"]] = run
            if run and run["status"] == "completed" and run["conclusion"] in ("failure", "timed_out") and not progress:
                cached_run = cached.get(row["run_id"]) or {}
                failed = [j["name"] for j in (cached_run.get("jobs") or run.get("jobs") or [])
                          if j.get("conclusion") in ("failure", "timed_out")]
                progress = {"current": "", "failed": failed}
            out.append((row, run, _my_run(row, run, now, progress)))
        all_reports = await self._reports_for(out, loop)
        for row, run, mine in out:
            if run and run.get("status") == "completed":
                matched = m.reports_for_run(run, all_reports)
                if matched:
                    top = matched[0]
                    mine.report_url, mine.reports = top["link"], len(matched)
                    mine.report_label = f"{_test_label(top['test'])} report · {top['env'].upper()}"
        out = [mine for _, _, mine in out]
        toasts = []
        async with self:
            self._awaiting_attempt = {k: v for k, v in awaiting.items() if k in followed}
            seen = dict(self._my_last_status)
            for r in out:
                before = seen.get(r.key)
                if before in ("Queued", "Running") and not r.active:
                    message = f"{r.name} passed." if r.color == "green" else f"{r.name}: {r.status.lower()}." + (f" {r.detail}" if r.detail else "")
                    toasts.append(rx.toast.success(message) if r.color == "green" else rx.toast.error(message))
                    toasts.append(rx.call_function(Var(_js_expr=(
                        "(() => { if (!('Notification' in window) || Notification.permission !== 'granted') return;"
                        f" const n = new Notification({json.dumps('GitHub Actions: ' + r.status)}, {{body: {json.dumps(message)}}});"
                        f" n.onclick = () => {{ window.open({json.dumps(r.url)}, '_blank'); n.close(); }}; }})"))))
                seen[r.key] = r.status
            self._my_last_status = seen
            self.my_runs, self.my_runs_more = out, more
            self.my_runs_updated = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
            self.my_runs_busy = False
        return toasts

    async def _reports_for(self, rows: list, loop) -> list[dict]:
        """The Dashboard's report list, re-read from S3 while one of these runs
        has recently finished and has no report yet: reports upload at the end
        of a job, and the list loaded with the page doesn't change by itself.
        A run gets REPORT_CHECKS reads at most, REPORT_CHECK_SECONDS apart."""
        # Read here, not from the Dashboard's state: a direct visit to /actions
        # never loads that, and a background task can't read another state outside
        # `async with self`. Matching a run needs only each report's project,
        # upload time and link, so this asks for no date range. s3_reports shares
        # and caches the listing (a few minutes), so it is cheap after the first
        # read. Rows are already limited to the user's projects, and a run only
        # matches reports of its own project.
        try:
            reports, _ = await loop.run_in_executor(None, lambda: s3_reports.get_reports(LISTING_ONLY))
        except Exception:
            reports = []  # S3 unreachable: no report links this time
        now = time.time()
        async with self:
            checks = dict(self._report_checks)
            due = now - self._reports_checked_at >= REPORT_CHECK_SECONDS
        waiting = [run["id"] for row, run, _ in rows
                   if run and run.get("status") == "completed" and run.get("finished_at")
                   and now - run["finished_at"] < m.REPORT_GRACE_SECONDS
                   and not m.reports_for_run(run, reports) and checks.get(run["id"], 0) < REPORT_CHECKS]
        if not waiting or not due:
            return reports
        try:
            reports, _ = await loop.run_in_executor(None, lambda: s3_reports.get_reports(force=True))
        except Exception:
            return reports  # S3 unreachable: keep the list we have
        async with self:
            self._reports_checked_at = now
            self._report_checks = {**{k: v for k, v in checks.items() if k in {r["id"] for _, r, _ in rows if r}},
                                   **{i: checks.get(i, 0) + 1 for i in waiting}}
        return reports

    @rx.event(background=True)
    async def refresh_activity(self):
        """Team activity: actions by anyone, on workflows of projects this
        user may see. The admin view ("all") also shows failed attempts and
        every project; only admins get it, checked here."""
        async with self:
            user = await self.get_state(UserState)
            user.refresh_grants()
            admin = user.is_admin
            scope = self.activity_scope if admin else "team"
            allowed = set(self.allowed_projects)
            self.is_admin_view = admin
            self.activity_loading = True
        loop = asyncio.get_running_loop()
        try:
            rows = await loop.run_in_executor(None, lambda: db.recent_actions(db.AUDIT_LIMIT))
        except Exception:
            async with self:
                self.activity_loading = False
                self.activity_error = "Team activity couldn't be loaded. Try Update again shortly."
            return
        now = time.time()
        out = []
        for r in rows:
            project = gh.WORKFLOW_PROJECTS.get(r["workflow"], "")
            if scope == "team" and (project not in allowed or not r["ok"]):
                continue
            out.append(ActivityRow(
                who=r["email"], action=ACTION_LABELS.get(r["action"], r["action"]), workflow=r["workflow"],
                project=_label(project) if project else "", ref=r["ref"], detail=r["detail"], ok=r["ok"],
                when=m.ago(r["at"], now), when_full=datetime.fromtimestamp(r["at"], timezone.utc).strftime("%b %d %H:%M UTC"),
                url=f"https://github.com/{r['repo']}/actions/runs/{r['run_id']}" if r["run_id"] else gh.workflow_url(r["repo"], r["workflow"]),
            ))
        async with self:
            self.activity = out[:50]
            self.activity_loading, self.activity_loaded, self.activity_error = False, True, ""

    @rx.event
    def set_activity_open(self, value: bool):
        self.activity_open = bool(value)
        if self.activity_open:
            return ActionsState.refresh_activity

    @rx.event
    async def set_activity_scope(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value == "all" and not (await self.get_state(UserState)).is_admin:
            return  # server-side: only admins see the full log
        if value in ("team", "all"):
            self.activity_scope = value
            return ActionsState.refresh_activity

    @rx.event(background=True)
    async def toggle_pin(self, workflow: str):
        async with self:
            email = (await self.get_state(UserState)).email
            if not email or workflow not in gh.WORKFLOW_PROJECTS:
                return
            now_pinned = workflow not in self.pinned
            self.pinned = [w for w in self.pinned if w != workflow] + ([workflow] if now_pinned else [])
        try:
            await asyncio.get_running_loop().run_in_executor(None, lambda: db.set_pinned(email, workflow, now_pinned))
        except Exception:
            return rx.toast.error("Couldn't save that pin.")

    @rx.event(background=True)
    async def refresh_people(self):
        """Pinned workflows and who started each portal run (for "by …")."""
        async with self:
            email = (await self.get_state(UserState)).email
            ids = [r["id"] for r in self._runs]
        loop = asyncio.get_running_loop()
        try:
            pins = await loop.run_in_executor(None, lambda: db.pinned_workflows(email)) if email else []
            who = await loop.run_in_executor(None, lambda: db.started_by(ids))
        except Exception:
            return
        async with self:
            self.pinned, self._started_by = pins, who

    @rx.event(background=True)
    async def open_details(self, key: str):
        """Why it failed (failed tests + messages) and its job log tail."""
        async with self:
            row = next((r for r in self.my_runs if r.key == key and r.run_id), None)
            if row is None:
                return
            if gh.WORKFLOW_PROJECTS.get(row.workflow) not in await self._allowed():
                return rx.toast.error("You no longer have access to this project.")
            self.detail_open, self.detail_key, self.detail_title, self.detail_url = True, key, row.name, row.url
            self.detail_loading, self.detail_error = True, ""
            self.detail_failures, self.detail_tests, self.detail_more, self.detail_source = [], 0, 0, ""
            self.detail_jobs, self.detail_log, self.detail_job = [], [], ""
            run_id, failed = row.run_id, row.color == "red"
        loop = asyncio.get_running_loop()
        repo = gh.REPOS[0]
        try:
            jobs = await loop.run_in_executor(None, lambda: gh.run_jobs_brief(repo, run_id))
            # The job worth reading: the one running now, else the first failed, else the last.
            pick = (next((j for j in jobs if j["status"] == "in_progress"), None)
                    or next((j for j in jobs if j["conclusion"] in ("failure", "timed_out")), None)
                    or (jobs[-1] if jobs else None))
            tail = await loop.run_in_executor(None, lambda: gh.job_log_tail(repo, pick["id"])) if pick else []
            summary = await loop.run_in_executor(None, lambda: gh.failure_summary(repo, run_id)) if failed else None
        except (gh.GitHubError, httpx.HTTPError) as e:
            async with self:
                self.detail_loading = False
                self.detail_error = str(e) if isinstance(e, gh.GitHubError) else f"Couldn't reach GitHub: {type(e).__name__}"
            return
        async with self:
            if self.detail_key != key:
                return  # the user opened another run meanwhile
            self.detail_jobs = [{"id": str(j["id"]), "name": j["name"],
                                 "state": j["conclusion"] or j["status"]} for j in jobs]
            self.detail_job, self.detail_log = (str(pick["id"]) if pick else ""), tail
            if summary:
                self.detail_tests, self.detail_failures = summary["tests"], summary["failures"]
                self.detail_more, self.detail_source = summary["more"], summary["source"]
            self.detail_loading = False

    @rx.event(background=True)
    async def show_job_log(self, job_id: str):
        async with self:
            if not job_id.isdigit() or job_id not in {j["id"] for j in self.detail_jobs}:
                return
            # The job list was read when the drawer opened; access may have
            # been removed since. Re-check the run's project now.
            row = next((r for r in self.my_runs if r.key == self.detail_key), None)
            allowed = await self._allowed()
            if row is None or gh.WORKFLOW_PROJECTS.get(row.workflow) not in allowed:
                self.detail_jobs, self.detail_log, self.detail_failures = [], [], []
                self.detail_error = "You no longer have access to this project."
                return
            self.detail_job, self.detail_loading = job_id, True
        try:
            tail = await asyncio.get_running_loop().run_in_executor(None, lambda: gh.job_log_tail(gh.REPOS[0], int(job_id)))
            error = ""
        except (gh.GitHubError, httpx.HTTPError) as e:
            tail, error = [], str(e)
        async with self:
            if self.detail_job == job_id:
                self.detail_log, self.detail_error, self.detail_loading = tail, error, False

    @rx.event
    def set_detail_open(self, value: bool):
        self.detail_open = bool(value)

    @rx.event
    def show_more_runs(self):
        self.my_runs_limit = min(self.my_runs_limit + db.RECENT_RUNS_STEP, db.RECENT_RUNS_MAX)
        return ActionsState.refresh_my_runs

    @rx.event
    def set_my_runs_filter(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value in ("all", "active", "failed"):
            self.my_runs_filter = value

    @rx.var
    def my_runs_shown(self) -> list[MyRun]:
        if self.my_runs_filter == "active":
            return [r for r in self.my_runs if r.active]
        if self.my_runs_filter == "failed":
            return [r for r in self.my_runs if r.color == "red"]
        return self.my_runs

    @rx.var
    def my_runs_counts(self) -> dict[str, int]:
        return {"all": len(self.my_runs), "active": sum(r.active for r in self.my_runs),
                "failed": sum(r.color == "red" for r in self.my_runs)}

    @rx.var
    def my_runs_active(self) -> bool:
        """Something is queued or running: the page checks more often."""
        return any(r.active for r in self.my_runs)

    @rx.event(background=True)
    async def run_again(self, key: str):
        """Start the same workflow again, with the same branch and inputs."""
        async with self:
            if self.row_busy or self.run_busy:
                return  # a click on this row (or a start from the dialog) is still being handled
            row = next((r for r in self.my_runs if r.key == key), None)
            user = await self.get_state(UserState)
            email = user.email
            if row is None or not email:
                return
            self.row_busy = key
        handed_off = False
        try:
            try:
                stored = await asyncio.get_running_loop().run_in_executor(None, lambda: db.triggered_runs(email, db.RECENT_RUNS_MAX))
            except Exception:
                stored = None
            original = next((r for r in stored or [] if _row_key(r) == key), None)
            if original is None:
                return rx.toast.error("Couldn't read that run's inputs." if stored is None else "Couldn't find that run's inputs.")
            async with self:
                self._run_again_request = {"key": key, "workflow": original["workflow"], "ref": original["ref"],
                                           "values": {k: str(v) for k, v in (original.get("inputs") or {}).items()}}
            event = ActionsState.start_run(row_key=key)
            handed_off = True
            return event
        finally:
            if not handed_off:
                async with self:
                    if self.row_busy == key:
                        self.row_busy = ""

    @rx.event(background=True)
    async def rerun_failed_jobs(self, key: str):
        """Re-run only the failed jobs of one of the user's finished runs.
        Same rule as starting: Trigger jobs on the workflow's team, checked
        here against current grants."""
        async with self:
            if self.row_busy:
                return
            row = next((r for r in self.my_runs if r.key == key and r.run_id and not r.active and r.color == "red"), None)
            if row is None:
                return
            user = await self.get_state(UserState)
            user.refresh_grants()
            if not user.can_trigger_team(gh.workflow_team(row.workflow)):
                return rx.toast.error("You no longer have permission to change runs of this workflow.")
            run_id, name, workflow, ref, email = row.run_id, row.name, row.workflow, row.ref, user.email
            attempt = row.attempt or 1
            self.row_busy = key
        loop = asyncio.get_running_loop()
        try:
            try:
                await loop.run_in_executor(None, lambda: gh.rerun_failed(gh.REPOS[0], run_id))
            except (gh.DispatchError, gh.GitHubError, httpx.HTTPError) as e:
                msg = str(e) if not isinstance(e, httpx.HTTPError) else f"Couldn't reach GitHub: {type(e).__name__}"
                async with self:
                    self.row_busy = ""
                await loop.run_in_executor(None, lambda: _audit(email, "rerun_failed", workflow, ref, run_id, False, msg))
                return rx.toast.error(msg)
            # Still busy until the row shows the retry: a second click would re-run again.
            await loop.run_in_executor(None, lambda: _audit(email, "rerun_failed", workflow, ref, run_id))
            async with self:
                self._my_last_status = {**self._my_last_status, key: "Queued"}  # toast again when the retry finishes
                # Follow the new attempt directly; the cache still holds the old one.
                self._awaiting_attempt = {**self._awaiting_attempt, run_id: attempt + 1}
                self._report_checks = {k: v for k, v in self._report_checks.items() if k != run_id}
                self.row_busy = ""
            return [rx.toast.info(f"Re-running the failed jobs of {name}.", duration=4000), ActionsState.refresh_my_runs]
        finally:
            async with self:
                if self.row_busy == key:
                    self.row_busy = ""

    @rx.event(background=True)
    async def cancel_my_run(self, key: str):
        """Cancel one of the user's own queued/running runs. Same rule as
        starting: Trigger jobs on the workflow's team, checked here."""
        async with self:
            if self.row_busy:
                return
            row = next((r for r in self.my_runs if r.key == key and r.active and r.run_id), None)
            if row is None:
                return
            user = await self.get_state(UserState)
            user.refresh_grants()
            if not user.can_trigger_team(gh.workflow_team(row.workflow)):
                return rx.toast.error("You no longer have permission to change runs of this workflow.")
            run_id, workflow, ref, email = row.run_id, row.workflow, row.ref, user.email
            self.row_busy = key
        loop = asyncio.get_running_loop()
        try:
            try:
                await loop.run_in_executor(None, lambda: gh.cancel_run(gh.REPOS[0], run_id))
            except (gh.DispatchError, gh.GitHubError, httpx.HTTPError) as e:
                msg = str(e) if not isinstance(e, httpx.HTTPError) else f"Couldn't reach GitHub: {type(e).__name__}"
                async with self:
                    self.row_busy = ""
                await loop.run_in_executor(None, lambda: _audit(email, "cancel", workflow, ref, run_id, False, msg))
                return rx.toast.error(msg)
            # Still busy through the audit: the row looks active until the refresh.
            await loop.run_in_executor(None, lambda: _audit(email, "cancel", workflow, ref, run_id))
            return [rx.toast.info(f"Cancelling {workflow}…", duration=4000), ActionsState.refresh_my_runs]
        finally:
            async with self:
                if self.row_busy == key:
                    self.row_busy = ""

    # ---- failures and stages ----

    @rx.var
    def recent_failures(self) -> list[dict[str, str]]:
        now_ts = time.time()
        return [
            {
                "name": f["run"]["name"],
                "when": m.ago(f["run"]["created_at"], now_ts),
                "status": STATUS.get(f["run"]["conclusion"], ("Failed", "red"))[0],
                "jobs": ", ".join(f["failed_jobs"]) if f["failed_jobs"] else "No job detail",
                "branch": f["run"].get("branch") or "",
                "actor": f["run"].get("actor") or "",
                "attempt": f"attempt {f['run']['attempt']}" if (f["run"].get("attempt") or 1) > 1 else "",
                "url": f["run"]["url"],
            }
            for f in m.recent_failures(self._current)
        ]

    @rx.var
    def failures_shown(self) -> list[dict[str, str]]:
        return self.recent_failures if self.failures_all else self.recent_failures[:COMPACT_ROWS]

    @rx.var
    def stages_shown(self) -> list[dict[str, str]]:
        return self.stages if self.stages_all else self.stages[:COMPACT_ROWS]

    @rx.event
    def toggle_failures_all(self):
        self.failures_all = not self.failures_all

    @rx.event
    def toggle_stages_all(self):
        self.stages_all = not self.stages_all

    @rx.var
    def collapsed(self) -> list[str]:
        return [x for x in self.collapsed_csv.split(",") if x in SECTIONS]

    @rx.event
    def toggle_section(self, name: str):
        if name not in SECTIONS:
            return
        now = set(self.collapsed) ^ {name}
        self.collapsed_csv = ",".join(x for x in SECTIONS if x in now)

    @rx.var
    def stages(self) -> list[dict[str, str]]:
        return [
            {"name": st["name"], "rate": f"{st['rate']:.0f}%", "detail": f"{st['failed']} of {st['runs']} failed",
             "width": f"{st['rate']:.0f}%", "tone": "good" if st["rate"] >= 90 else "bad" if st["rate"] < 75 else "flat"}
            for st in m.stage_health(self._current)
        ]

    @rx.var
    def window_note(self) -> str:
        # The range is rolling (now minus N×24h), not whole calendar days, which
        # is why a GitHub UI count filtered by date can differ by a run or two.
        start = datetime.fromtimestamp(time.time() - int(self.days) * m.DAY, timezone.utc)
        return f"Runs since {start:%b %d %H:%M} UTC (rolling {dict(RANGES)[self.days]})"

    @rx.var
    def branch_note(self) -> str:
        if self.branch_scope == "all":
            return "All branches"
        branches = sorted(set(self._default_branch.values())) or ["main"]
        cutoff = time.time() - int(self.days) * m.DAY
        hidden = sum(1 for r in self._runs
                     if r["project"] == self.project and r["created_at"] >= cutoff and not self._on_scope(r))
        return f"{', '.join(branches)} only" + (f" · {hidden} other-branch runs hidden" if hidden else "")

    # ---- workflow list ----

    @rx.var
    def workflows(self) -> list[WorkflowRow]:
        now_ts = time.time()
        cur = self._current
        # Every workflow the project tracks (WORKFLOW_PROJECTS), whether or not
        # it ran in the fetched window, so a quiet one still shows up and can
        # be opened or run. Runs only add the "newest" details on top.
        newest: dict[str, dict] = {}
        seen_events: dict[str, set[str]] = {}
        # Job names per workflow, so searching "eval" also finds the
        # orchestrator that runs the eval tests as a child job.
        job_text: dict[str, str] = {}
        for r in self._runs:
            if r["project"] == self.project and self._on_scope(r):
                newest.setdefault(r["workflow"], r)
                seen_events.setdefault(r["workflow"], set()).add(r["event"])
                if r["workflow"] not in job_text and r["jobs"]:
                    job_text[r["workflow"]] = " ".join(j["name"] for j in r["jobs"]).lower()
        tracked = [wf for wf, p in gh.WORKFLOW_PROJECTS.items() if p == self.project]
        # A tracked file that isn't in the repo (not listed, no triggers read, no
        # runs) is skipped. The repo's own list keeps never-run workflows in.
        workflows = [wf for wf in tracked if wf in newest or wf in self._triggers or wf in self._present]
        in_range: dict[str, list[dict]] = {}
        for r in cur:
            in_range.setdefault(r["workflow"], []).append(r)
        q = self.search.strip().lower()
        rows = []
        for wf in workflows:
            last_any = newest.get(wf)
            # The file's own triggers when known; else what its runs show.
            info = self._triggers.get(wf)
            events = set(info["events"]) if info else seen_events.get(wf, set())
            is_sched, is_manual = "schedule" in events, "workflow_dispatch" in events
            # Each filter asks about its own event: a workflow with both a
            # schedule and workflow_dispatch is in both Scheduled and Manual.
            if self.trigger == "scheduled" and not is_sched or self.trigger == "manual" and not is_manual:
                continue
            name = last_any["name"] if last_any else _workflow_title(wf)
            if q and q not in name.lower() and q not in wf and q not in job_text.get(wf, ""):
                continue
            runs = in_range.get(wf, [])
            rate = m.success_rate(runs)
            # "Last run" is the newest run in the selected range, so it never
            # contradicts "No runs in range"; outside it, say when it last ran.
            last = max(runs, key=lambda r: r["created_at"]) if runs else None
            status, color = STATUS.get(last["conclusion"], ("—", "gray")) if last else ("None in range", "gray")
            if last:
                when = m.ago(last["created_at"], now_ts)
            elif last_any:
                when = "last " + m.ago(last_any["created_at"], now_ts)
            else:
                when = f"no runs in {gh.WINDOW_DAYS} days"
            rows.append(WorkflowRow(
                name=name,
                file=wf,
                url=gh.workflow_url(gh.REPOS[0] if not last_any else last_any["repo"], wf),
                orchestrator=wf in gh.ORCHESTRATORS,
                trigger=" + ".join(t for t, on in (("Scheduled", is_sched), ("Manual", is_manual)) if on) or "Other",
                # Without the files (no Contents: read) a manual trigger can't be
                # seen unless a run used it; every tracked workflow has one, and
                # GitHub answers 422, shown in the form, for one that doesn't.
                dispatchable=is_manual or not self.contents,
                schedule=", ".join(_cron_label(cr) for cr in info["crons"]) if info and info["crons"] else "",
                rate=_rate_text(rate),
                rate_tone="flat" if rate is None else "good" if rate >= 90 else "bad" if rate < 75 else "flat",
                strip=[RunMark(**x) for x in m.recent_strip(runs)],
                runs_label=f"Last {min(12, len(runs))} runs" if runs else "No runs in range",
                last_status=status,
                last_color=color,
                last_when=when,
                last_url=(last or last_any or {}).get("url") or gh.workflow_url(gh.REPOS[0], wf),
                last_actor=_actor(last, self._started_by),
                pinned=wf in self.pinned,
                **_extras(wf, runs, info, now_ts),
            ))
        # Pinned first, then failing, then by name, so the list is stable between refreshes.
        return sorted(rows, key=lambda w: (not w.pinned, w.last_status != "Failed", w.name))

    @rx.var
    def has_list_filter(self) -> bool:
        return self.trigger != "all" or bool(self.search.strip())

    @rx.var
    def empty_reason(self) -> str:
        # Say which filter hid the rows, instead of a bare "no match".
        if self.search.strip():
            return f"No {self.project_label} workflow matches “{self.search.strip()}”."
        if self.trigger != "all":
            return f"No {dict(TRIGGER_FILTERS)[self.trigger].lower()} {self.project_label} workflows."
        if self.branch_scope == "default":
            return f"No {self.project_label} runs on the default branch. Switch to All branches to see the others."
        return f"No {self.project_label} runs in the fetched window."

    @rx.event
    def clear_list_filters(self):
        self.trigger, self.search = "all", ""

    @rx.var
    def workflow_count(self) -> str:
        # The same inventory the unfiltered list is built from (see workflows):
        # tracked files with runs, known triggers, or present in the repo. So
        # never-run workflows count, and "2 of 1" can't happen.
        newest = {r["workflow"] for r in self._runs if r["project"] == self.project and self._on_scope(r)}
        total = len([wf for wf, p in gh.WORKFLOW_PROJECTS.items()
                     if p == self.project and (wf in newest or wf in self._triggers or wf in self._present)])
        return f"{len(self.workflows)} of {total} {self.project_label} workflows"

    # ---- events ----

    @rx.event(background=True)
    async def load(self, force: bool = False):
        # Background task: the GitHub fetch runs without holding the state lock,
        # so the other tabs keep working. State only changes inside `async with self`.
        started = False
        try:
            async with self:
                if self.loading:
                    return
                # Same as poll: apply a change of access before fetching, so a
                # failed fetch can't leave a revoked project's runs on screen.
                self._rescope(await self._allowed())
                if not self.allowed_projects:
                    # No team access: nothing to fetch or show.
                    self.loaded, self._runs = True, []
                    return
                self.loading = True
                started = True
            loop = asyncio.get_running_loop()
            runs, meta, error = None, {}, ""
            try:
                runs, meta = await loop.run_in_executor(None, lambda: gh.get_runs(force=force))
            except gh.NotConnected:
                error = "not-connected"
            except gh.GitHubError as e:
                error = str(e)
            except httpx.HTTPError as e:
                error = f"Couldn't reach GitHub: {type(e).__name__}"
            async with self:
                if error == "not-connected":
                    self.connected, self.error = False, ""
                elif runs is not None:
                    self._apply(runs, meta)
                    self.connected, self.error = True, ""
                else:
                    # Keep whatever was loaded before; say why it isn't fresh.
                    self.error = error
                self.loaded = True
                self.jobs_pending = gh.jobs_pending(set(self.allowed_projects)) if runs is not None else 0
                fill = self.jobs_pending > 0
            if fill:
                return [ActionsState.fill_jobs, ActionsState.refresh_my_runs, ActionsState.refresh_people]
            return [ActionsState.refresh_my_runs, ActionsState.refresh_people]
        finally:
            # Route changes cancel on-load children. Release only this task's
            # spinner, without swallowing cancellation or claiming a successful load.
            if started:
                async with self:
                    self.loading = False

    @rx.event(background=True)
    async def fill_jobs(self):
        """Read missing job data, retryable after an on-load chain is cancelled."""
        started = False
        try:
            async with self:
                if self._filling_jobs or not self.jobs_pending or not self.allowed_projects:
                    return
                self._filling_jobs = True
                started = True
            loop = asyncio.get_running_loop()
            try:
                # The shared reader also locks/rechecks its cache: a cancelled
                # executor await needn't mean its worker thread has stopped.
                await loop.run_in_executor(None, gh.fill_jobs)
            except (gh.GitHubError, httpx.HTTPError):
                pass  # remaining job reads can be retried on the next visit
            async with self:
                self._runs = self._visible(list(gh._runs))
                # gh.fill_jobs counts every project; show only this user's.
                self.jobs_pending = gh.jobs_pending(set(self.allowed_projects))
        finally:
            if started:
                async with self:
                    self._filling_jobs = False

    @rx.event(background=True)
    async def poll(self):
        """One cheap update, from the browser's timer. Skipped until the first
        load is done or while another fetch runs; a failed poll keeps the data
        on screen and says so, and the next one tries again."""
        async with self:
            if not self.loaded or self.loading or not self.connected:
                return
            # Re-read every poll, so access an admin changes on the Access tab
            # applies without a reload, and takes effect here and now, not only
            # when GitHub next sends something new (or if this poll fails).
            self._rescope(await self._allowed())
            if not self.allowed_projects:
                self._runs = []
                return
        loop = asyncio.get_running_loop()
        try:
            changed, meta = await loop.run_in_executor(None, gh.poll)
            error = ""
        except gh.NotConnected:
            return
        except gh.GitHubError as e:
            changed, meta, error = False, {}, str(e)
        except httpx.HTTPError as e:
            changed, meta, error = False, {}, f"Couldn't reach GitHub: {type(e).__name__}"
        async with self:
            if error:
                self.error = error
                return
            self.error = ""
            # The cache is shared: another viewer's poll may have updated it, in
            # which case this one sees changed=False (or a 304) but still has
            # older runs. Sync whenever the cache is newer than this session.
            if changed or meta.get("as_of", 0) > self._as_of:
                self._apply(list(gh._runs), meta)
                return [ActionsState.refresh_my_runs, ActionsState.refresh_people]
        return ActionsState.refresh_my_runs

    async def _allowed(self) -> list[str]:
        """Projects this user may see, from their current grants (re-read from
        the database, so access changed on the Access tab applies at once)."""
        user = await self.get_state(UserState)
        user.refresh_grants()
        return [p for p in PROJECT_IDS if user.can_see_team(team_for_project(p))]

    def _rescope(self, allowed: list[str]):
        """Apply a change of access straight away, whatever GitHub answers.

        Runs are rebuilt from the shared cache, not from this session's copy,
        so both directions work: a removed team's runs drop out, and a team
        that's added (or restored) gets its history back at once rather than
        waiting for GitHub to change. Also moves off a hidden project and
        recounts pending job reads."""
        if allowed == self.allowed_projects:
            return
        self.allowed_projects = allowed
        if self.loaded_at:  # something was loaded; else the fetch fills it in
            self._runs = self._visible(list(gh._runs))
        if allowed and self.project not in allowed:
            self.project = allowed[0]
        self.jobs_pending = gh.jobs_pending(set(allowed))

    def _visible(self, runs: list[dict]) -> list[dict]:
        """Only the runs of projects this user may see."""
        allowed = set(self.allowed_projects)
        return [r for r in runs if r["project"] in allowed]

    def _apply(self, runs: list[dict], meta: dict):
        """Take runs and everything the fetch learned about the repo. An hourly
        full read can change the triggers, default branch, workflow list and
        whether Contents: read is granted, so all of it is copied, as load() does.
        Runs of projects the user can't see are dropped here."""
        self._runs, self._as_of = self._visible(runs), meta.get("as_of", time.time())
        if self.allowed_projects and self.project not in self.allowed_projects:
            self.project = self.allowed_projects[0]
        self.source = meta.get("source") or self.source
        self._triggers = meta.get("triggers") or {}
        self._default_branch = meta.get("default_branch") or {}
        self.contents = bool(meta.get("contents", True))
        self._present = meta.get("workflows") or []
        self.loaded_at = datetime.fromtimestamp(self._as_of, timezone.utc).strftime("%H:%M UTC")

    @rx.event
    async def load_if_needed(self):
        # Cached data skips a fetch, not authorization or the current URL. In
        # particular, another link can select a project with unchanged grants.
        self._rescope(await self._allowed())
        self._apply_link()
        if not self.loaded and not self.loading:
            return ActionsState.load(False)
        if self.loaded and not self.loading and self.jobs_pending and not self._filling_jobs:
            return [ActionsState.fill_jobs, _scroll_to_workflows()]
        return _scroll_to_workflows()

    def _apply_link(self):
        """Apply supported query values only after current access is known."""
        params = self.router.url.query_parameters
        days, branch, project = params.get("days"), params.get("branch"), params.get("project")
        env = params.get("env")
        if isinstance(env, str) and env in ENV_IDS:
            self.env = env
        elif params.get("project") or params.get("days") or params.get("branch"):
            # A copied view link with no env is an "All environments" view; a bare
            # /gitops visit keeps what this session had chosen.
            self.env = "all"
        if isinstance(days, str) and days in dict(RANGES):
            self.days = days
        if isinstance(branch, str) and branch in ("default", "all"):
            self.branch_scope = branch
        if isinstance(project, str) and project in PROJECT_IDS and project in self.allowed_projects:
            if project != self.project:
                self.search = ""
            self.project = project
        if self.router.url.fragment == "ga-workflows":
            self.collapsed_csv = ",".join(s for s in self.collapsed if s != "workflows")

    @rx.var
    def share_link(self) -> str:
        """Canonical portal route for the current authorized filters."""
        query = {"project": self.project, "days": self.days, "branch": self.branch_scope}
        if self.env != "all":
            query["env"] = self.env
        return ROUTES["gitops"] + "?" + urlencode(query)

    @rx.event
    def refresh(self):
        return ActionsState.load(True)

    @rx.event
    def set_project(self, value: str):
        if value in PROJECT_IDS and value in self.allowed_projects:
            self.project = value
            self.search = ""

    @rx.event
    def set_days(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value in dict(RANGES):
            self.days = value

    @rx.event
    def set_trigger(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value in dict(TRIGGER_FILTERS):
            self.trigger = value

    @rx.event
    def set_env(self, value: str):
        if value in ENV_IDS:
            self.env = value

    @rx.var
    def env_counts(self) -> dict[str, str]:
        """Runs per environment for the project, range and branches, so each
        pill says how much it holds ("UAT · 42")."""
        base = [r for r in self._runs if r["project"] == self.project
                and r["created_at"] >= time.time() - int(self.days) * m.DAY and self._on_scope(r)]
        out = {"all": str(len(base))}
        for e in ENV_IDS[1:]:
            out[e] = str(sum(1 for r in base if any(m.job_env(j["name"]) == e for j in r["jobs"])))
        return out

    @rx.event
    def set_branch_scope(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value in ("default", "all"):
            self.branch_scope = value

    @rx.event
    def set_search(self, value: str):
        self.search = value[:80]


# ─────────────────────────────── components ───────────────────────────────

# Styles used by more than one component on this tab (see ui.py for how the
# "&:hover" / "@media" keys work).
# Small grey "when / by / message" lines: wrap anywhere instead of overflowing.
LAST_WHEN = {"overflow_wrap": "anywhere", "line_height": "1.35"}
# One line, cut with "…" when it doesn't fit.
ELLIPSIS = {"white_space": "nowrap", "overflow": "hidden", "text_overflow": "ellipsis", "min_width": "0",
            "max_width": "100%", "display": "block"}
# A row in "Runs you started" and "Team activity": a divider between rows, tinted on hover.
MYRUN = {"padding": "10px 8px", "border_top": "1px solid var(--gray-a4)", "border_radius": "6px",
         "&:first-child": {"border_top": "0"}, "&:hover": {"background": "var(--gray-a3)"}}
# A nightly-calendar square (the strip cells and the legend swatches).
CAL = {"aspect_ratio": "1", "border_radius": "4px", "min_height": "14px"}
CAL_COLORS = {"pass": "var(--green-9)", "fail": "var(--red-9)", "none": "var(--gray-a4)"}
# Workflow-row columns that drop out on narrow screens. !important beats the
# Radix Flex display of the stacks it's on.
HIDE_SM = {NARROW_900: {"display": "none !important"}}
COLHEAD = {"font_size": "11px", "font_weight": "600", "letter_spacing": ".04em", "text_transform": "uppercase",
           "color": "var(--gray-10)"}
# Lets a segmented control shrink and its labels wrap instead of overflowing.
# The class stays on the root as a marker (tests look for it).
RESPONSIVE_SEGMENTS = {"max_width": "100%", "min_width": "0",
                       "& .rt-SegmentedControlItem": {"min_width": "0"},
                       "& .rt-SegmentedControlItemLabel": {"white_space": "normal"}}

def card(title, subtitle, *children, action=None, **props) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(rx.text(title, size="2", weight="bold"), rx.text(subtitle, size="1", color=MUTED), spacing="0"),
            rx.spacer(),
            *([action] if action is not None else []),
            align="start",
            margin_bottom="12px",
            width="100%",
        ),
        *children,
        padding="16px",
        width="100%",
        min_width="0",
        **PANEL,
        **props,
    )


def empty_note(text: str, height: str = "180px") -> rx.Component:
    return rx.center(rx.text(text, size="2", color=MUTED), height=height)


def hero() -> rx.Component:
    run_button = rx.tooltip(
        rx.button(
            rx.icon("play", size=15),
            "Run workflows",
            on_click=ActionsState.set_pick_open(True),
            disabled=~ActionsState.connected | ~ActionsState.loaded | ~UserState.can_trigger,
            style=HERO_BTN,
        ),
        content=rx.cond(
            UserState.can_trigger,
            "Pick a workflow your team owns and start it on GitHub",
            "You need the Trigger jobs permission (or the Admin role). Ask a portal admin.",
        ),
    )
    return rx.box(
        rx.box(
            rx.badge(rx.icon("git-branch", size=12), "GitOps · CI pipelines", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Run and watch ", rx.el.span("our test pipelines", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Every project's GitHub Actions workflows in one place: start a run, follow it, and see how "
                    "reliable, fast and queued the pipelines are. Test results and reports are on the Dashboard.",
                    size="3", opacity="0.88", max_width="560px"),
            rx.hstack(
                run_button,
                link_button(rx.icon("external-link", size=15), "Open Actions on GitHub",
                            href=f"https://github.com/{gh.REPOS[0]}/actions", variant="outline", style=HERO_GHOST),
                spacing="2", margin_top="20px", wrap="wrap",
            ),
        ),
        # Only once runs have loaded: before that (or after an error with nothing
        # cached) the four stats would be zeros that look like real data.
        rx.cond(ActionsState.loaded_at != "",
                rx.grid(rx.foreach(ActionsState.summary, hero_stat), columns=rx.breakpoints(initial="1", xs="2"), spacing="3")),
        style=HERO,
    )


def pick_dialog() -> rx.Component:
    """The header's "Run workflows": choose one, then the usual run form."""
    def project_item(p) -> rx.Component:
        return rx.select.item(
            rx.hstack(_choice_dot(p["icon"], p["color"]), rx.text(p["label"], size="2", weight="medium"),
                      rx.text(p["count"] + " workflows", size="1", class_name="ga-choice-detail"),
                      align="center", spacing="2"),
            value=rx.cond(p["id"] == "", "all", p["id"]),
            style={"height": "auto", "padding_top": "6px", "padding_bottom": "6px",
                   "& .ga-choice-detail": {"color": "var(--gray-11)"},
                   "&[data-highlighted] .ga-choice-detail": {"color": "var(--accent-contrast)", "opacity": "0.85"}},
        )

    def row(w: rx.Var) -> rx.Component:
        return rx.el.button(
            rx.center(rx.icon(w["icon"], size=16), flex_shrink="0",
                      style={"width": "34px", "height": "34px", "border_radius": "9px",
                             "background": "var(--c3)", "color": "var(--c11)"}),
            rx.vstack(
                rx.text(w["name"], size="2", weight="medium"),
                rx.hstack(rx.code(w["file"], variant="ghost", size="1", color=MUTED),
                          rx.cond(w["inputs"] != "", rx.text("· " + w["inputs"], size="1", color=MUTED)),
                          spacing="1", align="center", wrap="wrap"),
                spacing="0", align="start", flex="1", min_width="0",
            ),
            rx.cond(w["kind"] != "", rx.badge(w["kind"], variant="soft", color_scheme="gray", radius="full")),
            rx.badge(w["project"], variant="soft", radius="full", flex_shrink="0", color_scheme=w["color"]),
            rx.icon("chevron-right", size=16, color=MUTED, flex_shrink="0"),
            on_click=ActionsState.pick_workflow(w["file"]),
            type="button",
            style={**scale_vars(w["color"]), "display": "flex", "align_items": "center", "gap": "12px",
                   "width": "100%", "padding": "10px 12px", "border_radius": "10px", "text_align": "left",
                   "background": "var(--gray-a2)", "border": "1px solid var(--gray-a4)", "cursor": "pointer",
                   "color": "inherit", "transition": "all .15s",
                   "&:hover": {"background": "var(--c3)", "border_color": "var(--c7)"}, **focus_ring()},
        )

    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.hstack(rx.icon("play", size=18), rx.text("Run a workflow"), align="center", spacing="2")),
            rx.dialog.description("Workflows of your teams' projects that can be started by hand. "
                                  "Next you choose the branch and inputs.", size="2", color=MUTED),
            rx.flex(
                rx.select.root(
                    rx.select.trigger(
                        rx.hstack(_choice_dot(ActionsState.pick_project_icon, ActionsState.pick_project_color),
                                  rx.text(ActionsState.pick_project_label, weight="medium"), align="center", spacing="2"),
                        aria_label="Project", style={"height": "auto", "min_height": "36px", "min_width": "200px"}),
                    rx.select.content(rx.foreach(ActionsState.pick_projects, project_item), position="popper", side_offset=4),
                    value=rx.cond(ActionsState.pick_project == "", "all", ActionsState.pick_project),
                    on_change=ActionsState.set_pick_project, size="2",
                ),
                rx.input(rx.input.slot(rx.icon("search", size=14)), placeholder="Search workflows", value=ActionsState.pick_search,
                         on_change=ActionsState.set_pick_search, flex="1", min_width="180px", aria_label="Search workflows",
                         size="2", style={"min_height": "36px"}),
                gap="2", wrap="wrap", margin_top="14px", width="100%",
            ),
            rx.cond(
                ActionsState.pick_rows.length() > 0,
                rx.vstack(rx.foreach(ActionsState.pick_rows, row), spacing="2", margin_top="14px",
                          max_height="52vh", overflow_y="auto", width="100%", padding_right="2px"),
                rx.callout(rx.cond(ActionsState.runnable.length() > 0, "No workflows match this search.",
                                   "No workflows to start: your teams' projects have none that can be run by hand."),
                           icon="info", size="1", color_scheme="gray", margin_top="14px"),
            ),
            rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                    justify="end", margin_top="16px"),
            max_width="600px",
        ),
        open=ActionsState.pick_open,
        on_open_change=ActionsState.set_pick_open,
    )


def not_connected() -> rx.Component:
    def step(*parts) -> rx.Component:
        return rx.el.li(rx.text(*parts, size="2"))

    return rx.box(
        rx.hstack(
            rx.center(rx.icon("plug-zap", size=22), width="44px", height="44px", border_radius="12px",
                      background="var(--amber-3)", color="var(--amber-11)", flex_shrink="0"),
            rx.vstack(
                rx.text("GitHub isn't connected", weight="bold", size="4"),
                rx.text("The portal's GitHub App isn't configured on this server, so it can't read runs. "
                        "Nothing else in the portal is affected.", size="2", color="var(--gray-11)"),
                spacing="1",
            ),
            align="center", spacing="4",
        ),
        rx.separator(size="4", margin_y="16px"),
        rx.el.ol(
            step("Set ", rx.code("TDI_GITHUB_APP_SECRET_ARN"), " to the secret holding the ", rx.code("tdi-devprod-portal-gh-app"),
                 " credentials (", rx.code("app_id"), ", ", rx.code("private_key"), ", ", rx.code("installation_id"), "). "
                 "On ECS this is the ", rx.code("github_app_secret_arn"), " Terraform variable."),
            step("Locally, ", rx.code("AWS_PROFILE"), " must be able to read that secret. Or set ", rx.code("GITHUB_TOKEN"),
                 " (or log in with ", rx.code("gh auth login"), ") to use your own access instead."),
            step("Reload the tab."),
            style={"padding_left": "20px", "display": "flex", "flex_direction": "column", "gap": "6px", "margin": "0"},
        ),
        rx.hstack(
            link_button("Open Actions on GitHub", rx.icon("external-link", size=14),
                        href=f"https://github.com/{gh.REPOS[0]}/actions", variant="outline", color_scheme="gray"),
            rx.button(rx.icon("refresh-cw", size=14), "Check again", on_click=ActionsState.refresh, loading=ActionsState.loading,
                      variant="soft"),
            margin_top="18px", spacing="2",
        ),
        padding="24px",
        **PANEL,
    )


def no_access_notice() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.center(rx.icon("lock", size=22), width="44px", height="44px", border_radius="12px",
                      background="var(--amber-3)", color="var(--amber-11)", flex_shrink="0"),
            rx.vstack(
                rx.text("No projects to show yet", weight="bold", size="4"),
                rx.text("You see the projects of the teams you're a member of, and you aren't on any team yet. "
                        "Ask a portal admin to add you to your team on the Access tab.", size="2", color="var(--gray-11)"),
                spacing="1",
            ),
            align="center", spacing="4",
        ),
        padding="24px",
        **PANEL,
    )


def contents_note() -> rx.Component:
    """When the workflow files can't be read: what's missing and what still works."""
    return rx.callout(
        rx.text(rx.text.strong("Workflow files can't be read. "),
                "The portal couldn't read them through its GitHub App (", rx.code("Contents: read"), "). "
                "Until then, triggers and schedules come from the runs themselves, and runs start with each workflow's "
                "default inputs. To pick inputs, use “Run on GitHub”.", size="2"),
        icon="info", color_scheme="blue", width="100%",
    )


# WAI-ARIA tabs keyboard model: Left/Right move and select, Home/End jump to
# the ends; selecting = clicking, so the server handler runs. Reflex 0.9 has no
# on_key_down on these elements, so one listener is attached on mount (guarded
# so a remount doesn't add a second).
# Polls while the tab is mounted and the page is visible. The interval clears
# itself once the button is gone (another top-level tab was opened), and a
# return to a hidden-then-visible page polls straight away if it's been a while.
POLL_JS = Var(_js_expr=(
    "(() => { const btn = document.getElementById('ga-poll');"
    " if (!btn || btn.dataset.on) return; btn.dataset.on = '1';"
    f" let last = Date.now(); const every = {gh.POLL_SECONDS * 1000};"
    " const tick = (force) => {"
    "  if (!document.body.contains(btn)) { clearInterval(id); document.removeEventListener('visibilitychange', vis); return; }"
    "  if (document.visibilityState !== 'visible') return;"
    "  if (!force && Date.now() - last < every - 1000) return;"
    "  last = Date.now(); btn.click(); };"
    " const id = setInterval(() => tick(false), every);"
    " const vis = () => tick(false);"
    " document.addEventListener('visibilitychange', vis); })"
))


# Ask the browser for permission to show desktop notifications when a run
# finishes (the toast only shows while this tab is open and visible).
ENABLE_NOTIFY = rx.call_function(Var(_js_expr=(
    "(() => { const toast = refs['__toast'];"
    " if (!('Notification' in window)) { toast?.error(\"This browser can’t show notifications.\"); return; }"
    " if (Notification.permission === 'granted') { toast?.success('Notifications are on.', {duration: 2000}); return; }"
    " if (Notification.permission === 'denied') { toast?.error('Notifications are blocked for this site. Allow them in the browser settings.'); return; }"
    " Notification.requestPermission().then(p => p === 'granted' ? toast?.success(\"You’ll be notified when your runs finish.\")"
    " : toast?.info('Notifications stay off.')); })"
)))


# While one of the user's own runs is queued or running, follow it more
# closely: every MY_RUNS_FAST_SECONDS, click the hidden button that refreshes
# just "Runs you started" (one call per active run). The button only exists
# while something is active, so the timer does nothing otherwise.
MY_RUNS_FAST_SECONDS = 15
# Re-read the report list for a run that finished without a report yet: at
# most this many times per run, and at most once per this many seconds.
REPORT_CHECKS = 4
REPORT_CHECK_SECONDS = 90
LISTING_ONLY = "~"  # get_reports(since): later than any date, so only the newest runs of each folder are summarized
MY_RUNS_JS = Var(_js_expr=(
    "(() => { if (window.__gaMyRuns) return; window.__gaMyRuns = true;"
    f" setInterval(() => {{ const b = document.getElementById('ga-myruns-tick');"
    # Keep following while the tab is hidden if the user turned notifications
    # on: that's when the desktop notification is worth having.
    "  const notify = 'Notification' in window && Notification.permission === 'granted';"
    "  if (b && (document.visibilityState === 'visible' || notify)) b.click(); },"
    f" {MY_RUNS_FAST_SECONDS * 1000}); }})"
))


# ---- the view bar: project, environment, range and branches as dropdowns ----

RANGE_OPTIONS = [{"value": "1", "label": "Last 24 hours", "detail": "Hourly runs", "icon": "clock"},
                 {"value": "7", "label": "Last 7 days", "detail": "Daily runs, the default", "icon": "calendar-days"},
                 {"value": "30", "label": "Last 30 days", "detail": "Daily runs, longer trends", "icon": "calendar-range"}]
BRANCH_OPTIONS = [{"value": "default", "label": "Default branch", "detail": "main only: the health that counts", "icon": "git-branch"},
                  {"value": "all", "label": "All branches", "detail": "Includes feature-branch runs (push, PR, manual)",
                   "icon": "git-fork"}]
TRIGGER_OPTIONS = [{"value": "all", "label": "All triggers", "detail": "Every workflow", "icon": "list"},
                   {"value": "scheduled", "label": "Scheduled", "detail": "Run on a timer", "icon": "calendar-clock"},
                   {"value": "manual", "label": "Manual", "detail": "Can be started by hand", "icon": "hand"}]
_ITEM = {"height": "auto", "padding_top": "6px", "padding_bottom": "6px",
         "& .ga-choice-detail": {"color": "var(--gray-11)"},
         "&[data-highlighted] .ga-choice-detail": {"color": "var(--accent-contrast)", "opacity": "0.85"}}
_TRIGGER_BOX = {"height": "auto", "min_height": "40px", "padding": "4px 10px"}


def _dot(icon, color, size="26px") -> rx.Component:
    return rx.center(rx.icon(icon, size=13), flex_shrink="0",
                     style={"width": size, "height": size, "border_radius": "7px",
                            "background": "var(--" + color + "-a3)", "color": "var(--" + color + "-11)"})


def _labelled(caption: str, control: rx.Component) -> rx.Component:
    """A small caption over a dropdown, so the bar reads "Project / Range / Branches"."""
    return rx.vstack(rx.text(caption, size="1", weight="medium", color=MUTED, padding_left="2px"), control,
                     spacing="1", align="start")


def view_select(caption: str, options: list[dict], value, on_change, width: str = "200px") -> rx.Component:
    """A described dropdown for a fixed list (range, branches, trigger)."""
    def item(o: dict) -> rx.Component:
        return rx.select.item(
            rx.hstack(_dot(o["icon"], "gray"),
                      rx.vstack(rx.text(o["label"], size="2", weight="medium"),
                                rx.text(o["detail"], size="1", class_name="ga-choice-detail"), spacing="0", align="start"),
                      align="center", spacing="3"),
            value=o["value"], style=_ITEM,
        )

    def closed(o: dict) -> rx.Component:
        return rx.hstack(rx.icon(o["icon"], size=14, color=MUTED), rx.text(o["label"], size="2", weight="medium"),
                         align="center", spacing="2")

    return _labelled(caption, rx.select.root(
        rx.select.trigger(rx.match(value, *[(o["value"], closed(o)) for o in options], closed(options[0])),
                          aria_label=caption, style={**_TRIGGER_BOX, "width": width}),
        rx.select.content(*[item(o) for o in options], position="popper", side_offset=4),
        value=value, on_change=on_change, size="2",
    ))


def project_select() -> rx.Component:
    """The page's project: each one in its colour, with its success rate."""
    def item(p) -> rx.Component:
        return rx.select.item(
            rx.hstack(_dot(p["icon"], p["color"]),
                      rx.vstack(rx.text(p["label"], size="2", weight="medium"),
                                rx.text("Success " + p["rate"], size="1", class_name="ga-choice-detail"),
                                spacing="0", align="start"),
                      align="center", spacing="3"),
            value=p["id"], style=_ITEM,
        )

    chosen = ActionsState.project_choice
    return _labelled("Project", rx.select.root(
        rx.select.trigger(
            rx.hstack(_dot(chosen["icon"], chosen["color"], "24px"), rx.text(chosen["label"], size="2", weight="bold"),
                      rx.text(chosen["rate"], size="1", weight="bold",
                              style={"padding": "1px 7px", "border_radius": "99px", "background": "var(--gray-a3)",
                                     "color": "var(--gray-11)"}),
                      align="center", spacing="2"),
            aria_label="Project", id="ga-project",
            style={**_TRIGGER_BOX, "min_width": "240px", **scale_vars(chosen["color"]),
                   "box_shadow": "inset 0 0 0 1px var(--c7)", "background": "linear-gradient(180deg,var(--c2),var(--color-panel-solid))"},
        ),
        rx.select.content(rx.foreach(ActionsState.project_tabs, item), position="popper", side_offset=4),
        value=ActionsState.project, on_change=ActionsState.set_project, size="2",
    ))


def env_select() -> rx.Component:
    """The environment: each in its colour, with its number of runs."""
    def item(env: str, label: str, icon: str, color: str) -> rx.Component:
        return rx.select.item(
            rx.hstack(_dot(icon, color),
                      rx.vstack(rx.text(rx.cond(env == "all", "All environments", label), size="2", weight="medium"),
                                rx.text(ActionsState.env_counts[env] + " runs", size="1", class_name="ga-choice-detail"),
                                spacing="0", align="start"),
                      align="center", spacing="3"),
            value=env, style=_ITEM,
        )

    def closed(env: str, label: str, icon: str, color: str) -> rx.Component:
        return rx.hstack(_dot(icon, color, "24px"), rx.text("All environments" if env == "all" else label, size="2", weight="bold"),
                         align="center", spacing="2")

    return _labelled("Environment", rx.select.root(
        rx.select.trigger(rx.match(ActionsState.env, *[(e[0], closed(*e)) for e in ENVS], closed(*ENVS[0])),
                          aria_label="Environment", id="ga-env", style={**_TRIGGER_BOX, "min_width": "190px"}),
        rx.select.content(*[item(*e) for e in ENVS], position="popper", side_offset=4),
        value=ActionsState.env, on_change=ActionsState.set_env, size="2",
    ))


def copy_link(path) -> rx.event.EventSpec:
    """Copy the canonical route from the click and report clipboard failures."""
    return rx.call_function(Var(_js_expr=(
        "(() => { const toast = refs['__toast'];"
        f" const url = window.location.origin + {path};"
        " if (!navigator.clipboard?.writeText) { toast?.error('Copy failed. Link: ' + url); return; }"
        " navigator.clipboard.writeText(url).then(() => toast?.success('Link copied', { duration: 1500 }),"
        " () => toast?.error('Copy failed. Link: ' + url)); })"
    )))


def _scroll_to_workflows():
    # The filter bar below sticks under the header on wide screens (not on the
    # compact layout), so a link to the Workflows card has to clear it as well.
    return scroll_to_fragment("ga-workflows", ".ga-filters")


def filters() -> rx.Component:
    """One panel with the view's dropdowns: project, environment, range, branches."""
    return rx.box(
        rx.flex(
            rx.flex(
                project_select(),
                env_select(),
                view_select("Time range", RANGE_OPTIONS, ActionsState.days, ActionsState.set_days),
                rx.tooltip(view_select("Branches", BRANCH_OPTIONS, ActionsState.branch_scope, ActionsState.set_branch_scope),
                           content="Health counts the default branch; switch to include feature-branch runs (push, PR, manual on a branch)."),
                gap="3", wrap="wrap", align="end",
            ),
            rx.hstack(
                rx.badge(
                    rx.icon("radio", size=12), ActionsState.source_label,
                    color_scheme=rx.cond(ActionsState.source == "app", "green", "blue"), variant="soft", radius="full", size="2",
                    title=rx.cond(ActionsState.source == "app", "Read live from the GitHub API with the portal's GitHub App",
                                  "Read live with your own GitHub login (local development)"),
                ),
                rx.tooltip(rx.icon_button(rx.icon("link", size=14), on_click=copy_link(ActionsState.share_link), variant="soft",
                                          color_scheme="gray", aria_label="Copy a link to this view", size="3"),
                           content="Copy a link to this project, environment, range and branch"),
                rx.button(rx.icon("refresh-cw", size=14), "Refresh", on_click=ActionsState.refresh,
                          loading=ActionsState.loading, variant="soft", size="3"),
                spacing="2", align="center", wrap="wrap",
            ),
            gap="4", wrap="wrap", justify="between", align="end",
        ),
        # The class stays: the Dashboard's SCROLL_TO_WORKFLOWS_JS measures this bar by it.
        class_name="ga-filters", width="100%", padding="14px 18px", **PANEL,
    )


def kpi_tile(k) -> rx.Component:
    return rx.box(
        rx.hstack(rx.center(rx.icon(k["icon"], size=13),
                            style={"width": "24px", "height": "24px", "border_radius": "7px", "background": "var(--c3)",
                                   "color": "var(--c11)"}),
                  rx.text(k["label"], size="2", color="var(--gray-11)"),
                  align="center", spacing="2"),
        rx.text(k["value"], font_size="26px", weight="bold", letter_spacing="-0.02em", margin_top="8px", line_height="1.1"),
        rx.hstack(
            rx.text(k["delta"], weight="bold", color=rx.match(k["tone"], *TONE_COLORS.items(), TONE_COLORS["flat"])),
            rx.text(k["note"], color=MUTED),
            spacing="1", font_size="12px", margin_top="4px",
        ),
        # A 3px bar down the left edge in the tile's colour.
        style={**scale_vars(k["color"]), "position": "relative", "overflow": "hidden",
               "&::before": {"content": '""', "position": "absolute", "left": "0", "top": "0", "bottom": "0", "width": "3px",
                             "background": "var(--c9)"}},
        padding="16px 18px",
        **PANEL,
    )


def runs_chart() -> rx.Component:
    return card(
        rx.cond(ActionsState.days == "1", "Hourly runs", "Daily runs"),
        "Passed and failed runs",
        rx.cond(
            ActionsState.has_runs,
            rx.recharts.bar_chart(
                rx.recharts.cartesian_grid(stroke=GRID, vertical=False),
                rx.recharts.bar(data_key="passed", name="Passed", stack_id="runs", fill=OK_COLOR, max_bar_size=24),
                rx.recharts.bar(data_key="failed", name="Failed", stack_id="runs", fill=FAIL_COLOR, max_bar_size=24, radius=[4, 4, 0, 0]),
                rx.recharts.x_axis(data_key="when", tick=TICK, tick_line=False, custom_attrs=AXIS_LINE, min_tick_gap=16),
                rx.recharts.y_axis(tick=TICK, tick_line=False, axis_line=False, allow_decimals=False, width=32),
                rx.recharts.graphing_tooltip(**TOOLTIP, cursor={"fill": "var(--gray-a3)"}),
                rx.recharts.legend(icon_type="square", custom_attrs={
                    "wrapperStyle": {"fontSize": "12px", "color": "var(--gray-11)"},
                    "payload": [{"value": "Passed", "type": "square", "color": OK_COLOR, "id": "passed"},
                                {"value": "Failed", "type": "square", "color": FAIL_COLOR, "id": "failed"}],
                }),
                data=ActionsState.chart_rows, height=230, width="100%", margin={"top": 8, "right": 8, "left": 0, "bottom": 0},
            ),
            empty_note("No runs in this range", "230px"),
        ),
        grid_column=rx.breakpoints(initial="auto", md="span 2"),
    )


def duration_chart() -> rx.Component:
    color = ActionsState.project_stroke
    return card(
        "Duration trend",
        rx.cond(ActionsState.days == "1", "Median run time per hour", "Median run time per day"),
        rx.cond(
            ActionsState.has_durations,
            rx.recharts.area_chart(
                rx.recharts.cartesian_grid(stroke=GRID, vertical=False),
                rx.recharts.area(data_key="median_min", name="Median", unit=" min", type_="linear", stroke=color, stroke_width=2,
                                 fill=color, dot=False, connect_nulls=True,
                                 active_dot={"r": 4.5, "stroke": "var(--gray-2)", "strokeWidth": 2}, custom_attrs={"fillOpacity": 0.1}),
                rx.recharts.x_axis(data_key="when", tick=TICK, tick_line=False, custom_attrs=AXIS_LINE, min_tick_gap=24),
                rx.recharts.y_axis(tick=TICK, tick_line=False, axis_line=False, width=44, unit="m"),
                rx.recharts.graphing_tooltip(**TOOLTIP, cursor={"stroke": "var(--gray-a7)"}),
                data=ActionsState.chart_rows, height=180, width="100%", margin={"top": 8, "right": 12, "left": 0, "bottom": 0},
            ),
            empty_note("Needs completed runs on at least 3 days (or hours)"),
        ),
    )


def trigger_card() -> rx.Component:
    def segment(t) -> rx.Component:
        return rx.box(width=t["width"], background=t["color"], height="100%", title=t["title"])

    def row(t) -> rx.Component:
        return rx.hstack(
            rx.box(width="10px", height="10px", border_radius="3px", background=t["color"], flex_shrink="0"),
            rx.text(t["name"], size="2"), rx.spacer(),
            rx.text(t["count"], size="2", weight="bold"),
            rx.text(t["pct_label"], size="1", color=MUTED, width="40px", text_align="right"),
            align="center", width="100%",
        )

    return card(
        "What triggers runs", "Share of runs by trigger",
        rx.cond(
            ActionsState.triggers.length() > 0,
            rx.box(
                rx.hstack(rx.foreach(ActionsState.triggers, segment), spacing="0", gap="2px", height="14px", border_radius="5px",
                          overflow="hidden", width="100%", margin_bottom="14px"),
                rx.vstack(rx.foreach(ActionsState.triggers, row), spacing="2", width="100%"),
                rx.cond(ActionsState.trigger_note != "",
                        rx.callout(ActionsState.trigger_note, icon="info", size="1", color_scheme="gray", margin_top="14px")),
            ),
            empty_note("No runs in this range"),
        ),
    )


def bar_list(items, color, value, sub=None) -> rx.Component:
    def item(x) -> rx.Component:
        return rx.box(
            rx.hstack(
                rx.text(x["name"], size="2", white_space="nowrap", overflow="hidden", text_overflow="ellipsis", title=x["name"], min_width="0"),
                rx.spacer(),
                rx.text(value(x), size="2", weight="bold", white_space="nowrap"),
                *([rx.text(sub(x), size="1", color=MUTED, white_space="nowrap")] if sub else []),
                align="baseline", spacing="1", width="100%",
            ),
            rx.box(rx.box(width=x["width"], height="100%", background=color, border_radius="99px"),
                   height="6px", border_radius="99px", background="var(--gray-a3)", margin_top="5px", overflow="hidden"),
            width="100%",
        )

    return rx.vstack(rx.foreach(items, item), spacing="3", width="100%")


def slow_jobs_card() -> rx.Component:
    return card(
        "Slowest jobs", "Median job time, longest first",
        rx.cond(ActionsState.slow_jobs.length() > 0,
                bar_list(ActionsState.slow_jobs, "var(--c9)", lambda x: x["time"]),
                empty_note("No job data in this range")),
        style=scale_vars(ActionsState.project_color),
    )


def failing_card() -> rx.Component:
    return card(
        "Failing workflows", "Failed runs in range, most first",
        rx.cond(ActionsState.failing.length() > 0,
                bar_list(ActionsState.failing, FAIL_COLOR, lambda x: x["failed_label"], lambda x: x["of_label"]),
                rx.center(rx.hstack(rx.icon("circle-check", size=16, color="var(--green-11)"),
                                    rx.text("No failed runs in this range", size="2", color="var(--green-11)"), spacing="2"),
                          height="180px")),
    )


def env_card() -> rx.Component:
    return card(
        "DEV vs UAT", "Pass rate per environment, from job names",
        rx.cond(
            ActionsState.env_compare.length() > 0,
            rx.vstack(
                rx.foreach(ActionsState.env_compare, lambda e: rx.vstack(
                    rx.hstack(rx.text(e["env"], weight="bold", size="2"), rx.spacer(),
                              rx.text(e["rate"], weight="bold", size="2"), rx.text(e["jobs"], size="1", color=MUTED),
                              width="100%", align="center", spacing="2"),
                    rx.box(rx.box(width=e["width"], height="8px", background=e["color"], border_radius="4px"),
                           width="100%", background="var(--gray-a3)", border_radius="4px"),
                    spacing="1", width="100%")),
                rx.cond(ActionsState.env_gap != "", rx.callout(ActionsState.env_gap, icon="info", size="1", color_scheme="amber")),
                spacing="3", width="100%"),
            rx.center(rx.text("These jobs don't name an environment.", size="2", color=MUTED), height="120px"),
        ),
    )


def calendar_card() -> rx.Component:
    return card(
        "Nightly calendar", ActionsState.calendar_summary,
        rx.grid(
            rx.foreach(ActionsState.calendar, lambda c: rx.tooltip(
                # A day cell: as wide as its column, 24px tall.
                rx.box(aria_label=c["title"],
                       style={**CAL, "aspect_ratio": "auto", "height": "24px",
                              "background": rx.match(c["state"], *CAL_COLORS.items(), "")}),
                content=c["title"])),
            columns=rx.breakpoints(initial="10", md="30"), spacing="1", width="100%",
        ),
        # The legend swatches keep their class as a marker (tests look for it).
        rx.hstack(rx.text(ActionsState.calendar[0]["label"], size="1", color=MUTED),
                  rx.spacer(),
                  rx.hstack(rx.box(class_name="ga-cal c-pass", width="10px", height="10px",
                                   style={**CAL, "background": CAL_COLORS["pass"]}),
                            rx.text("all passed", size="1", color=MUTED), spacing="2", align="center", flex_shrink="0"),
                  rx.hstack(rx.box(class_name="ga-cal c-fail", width="10px", height="10px",
                                   style={**CAL, "background": CAL_COLORS["fail"]}),
                            rx.text("something failed", size="1", color=MUTED), spacing="2", align="center", flex_shrink="0"),
                  rx.hstack(rx.box(class_name="ga-cal c-none", width="10px", height="10px",
                                   style={**CAL, "background": CAL_COLORS["none"]}),
                            rx.text("no scheduled run", size="1", color=MUTED), spacing="2", align="center", flex_shrink="0"),
                  rx.spacer(),
                  rx.text("today", size="1", color=MUTED),
                  spacing="2", align="center", wrap="wrap", margin_top="10px", width="100%"),
        grid_column=rx.breakpoints(initial="auto", md="span 3"),
    )


def run_mark(r) -> rx.Component:
    # The link is the 14x26 hit area; the mark inside is the coloured bar. A
    # failed run also gets a notch, so the strip doesn't rely on colour alone.
    # "Other" (cancelled / timed out) marks are hollow, so state isn't carried by colour alone.
    fail = ~r.ok & (r.state == "failure")
    other = ~r.ok & (r.state != "failure")
    return rx.el.a(
        rx.box(style={"width": "9px", "height": "18px", "border_radius": "3px", "transition": "transform .12s",
                      "background": rx.cond(r.ok, "var(--green-9)", rx.cond(fail, "var(--red-9)", "transparent")),
                      "clip_path": rx.cond(fail, "polygon(0 0,100% 0,100% 100%,50% 78%,0 100%)", "none"),
                      "box_shadow": rx.cond(other, "inset 0 0 0 2px var(--gray-8)", "none")}),
        href=r.url, target="_blank", rel="noopener noreferrer", title=r.title, aria_label=r.title,
        # The mark (its only child, a div) grows a little on hover.
        style={"display": "inline-flex", "align_items": "center", "justify_content": "center", "width": "14px",
               "height": "26px", "border_radius": "4px", "&:hover > div": {"transform": "scaleY(1.2)"}, **focus_ring("1px")},
    )


def workflow_row(w) -> rx.Component:
    def head(label: str, *children) -> rx.Component:
        return rx.vstack(rx.text(label, style=COLHEAD), *children, spacing="1", style=HIDE_SM)

    return rx.box(
        rx.vstack(
            rx.hstack(rx.tooltip(rx.icon_button(rx.icon("pin", size=12, fill=rx.cond(w.pinned, "currentColor", "none")),
                                                on_click=ActionsState.toggle_pin(w.file), size="1", variant="ghost",
                                                color_scheme=rx.cond(w.pinned, "amber", "gray"),
                                                aria_label=rx.cond(w.pinned, "Unpin ", "Pin ") + w.name),
                                 content=rx.cond(w.pinned, "Pinned to the top. Click to unpin.", "Pin to the top of the list")),
                      rx.text(w.name, weight="bold", size="2"),
                      rx.cond(w.orchestrator, rx.badge("Orchestrator", color_scheme="blue", size="1", radius="full")),
                      rx.cond(w.flaky, rx.tooltip(rx.badge(rx.icon("zap", size=11), "Flaky", color_scheme="orange", size="1", radius="full"),
                                                  content=w.flaky_why)),
                      align="center", spacing="2", wrap="wrap"),
            rx.text(w.file, size="1", color=MUTED, font_family="var(--code-font-family)"),
            rx.cond(w.trend != "", rx.text(w.trend, " median run time", size="1",
                                           color=rx.match(w.trend_tone, *TONE_COLORS.items(), "var(--gray-11)"))),
            spacing="1", min_width="0",
        ),
        # One badge per trigger, wrapping inside the column: "Scheduled + Manual"
        # as a single badge was wider than the column and ran into the next one.
        rx.vstack(
            rx.hstack(
                rx.cond(w.trigger.contains("Scheduled"),
                        rx.badge(rx.icon("calendar", size=12), "Scheduled", variant="surface", color_scheme="gray", radius="full")),
                rx.cond(w.trigger.contains("Manual"),
                        rx.badge(rx.icon("play", size=11), "Manual", variant="surface", color_scheme="gray", radius="full")),
                rx.cond(w.trigger == "Other", rx.badge("Other", variant="surface", color_scheme="gray", radius="full")),
                spacing="1", wrap="wrap",
            ),
            rx.cond(w.schedule != "", rx.text(w.schedule, size="1", color=MUTED, style=LAST_WHEN)),
            rx.cond(w.next_run != "", rx.text(w.next_run, size="1", color="var(--blue-11)", style=LAST_WHEN)),
            spacing="1", min_width="0", style=HIDE_SM,
        ),
        head("", rx.text(w.runs_label, style=COLHEAD),
             rx.hstack(rx.foreach(w.strip, run_mark), spacing="0", gap="3px", align="center", wrap="wrap",
                       style={"max_width": "100%", "row_gap": "3px"})),
        head("Success", rx.text(w.rate, weight="bold", size="2", color=rx.match(w.rate_tone, *TONE_COLORS.items(), "var(--gray-12)"))),
        # Status badge, then "when" and "by" on their own lines: the badge alone
        # never outgrows the column, and the text wraps inside it instead of
        # running under the Run / Open on GitHub buttons.
        head("Last run",
             rx.el.a(rx.badge(w.last_status, color_scheme=w.last_color, radius="full"),
                     href=w.last_url, target="_blank", rel="noopener noreferrer", style={"max_width": "100%"}),
             rx.text(w.last_when, size="1", color=MUTED, style=LAST_WHEN),
             rx.cond(w.last_actor != "", rx.text("by " + w.last_actor, size="1", color=MUTED, style=LAST_WHEN))),
        rx.hstack(
            rx.cond(w.dispatchable,
                    rx.button(rx.icon("play", size=13), "Run", size="1", variant="soft", color_scheme="gray",
                              on_click=ActionsState.open_run(w.file), aria_label="Run " + w.name)),
            # Takes the project's colour on hover; --c3/--c9/--c11 are inherited from the row.
            link_button(rx.icon("git-branch", size=14), "Open on GitHub", rx.icon("external-link", size=12),
                        href=w.url, aria_label="Open " + w.name + " on GitHub",
                        size="1", variant="outline", color_scheme="gray",
                        style={"&:hover": {"border_color": "var(--c9)", "color": "var(--c11)", "background": "var(--c3)"}}),
            spacing="2", justify="end", wrap="wrap",
        ),
        # Six columns on a wide screen; at 900px the ones marked HIDE_SM drop out
        # (name + actions), at 480px everything stacks. A bar in the project's
        # colour shows on the left edge on hover.
        style={
            **scale_vars(ActionsState.project_color),
            "position": "relative", "display": "grid",
            "grid_template_columns": "minmax(0,2.2fr) 120px minmax(0,1.4fr) 70px minmax(150px,170px) auto",
            "gap": "14px", "align_items": "center", "padding": "12px 16px", "border_bottom": "1px solid var(--gray-a4)",
            "transition": "background .12s",
            "&:last-child": {"border_bottom": "0"},
            "& > *": {"min_width": "0"},
            "&:hover": {"background": "color-mix(in srgb,var(--c9) 5%,transparent)"},
            "&::before": {"content": '""', "position": "absolute", "left": "0", "top": "10px", "bottom": "10px", "width": "3px",
                          "border_radius": "0 3px 3px 0", "background": "var(--c9)", "opacity": "0",
                          "transition": "opacity .15s"},
            "&:hover::before": {"opacity": "1"},
            NARROW_900: {"grid_template_columns": "minmax(0,1fr) auto"},
            PHONE: {"grid_template_columns": "minmax(0,1fr)"},
        },
    )


def my_run_row(r: MyRun) -> rx.Component:
    icon = rx.cond(
        r.active, rx.spinner(size="2"),
        rx.icon(rx.cond(r.color == "green", "circle-check", rx.cond(r.color == "red", "circle-x", "circle-dot")),
                size=18, color=rx.match(r.color, ("green", "var(--green-11)"), ("red", "var(--red-11)"), "var(--gray-10)")),
    )
    return rx.hstack(
        rx.center(icon, width="22px", flex_shrink="0"),
        rx.vstack(
            rx.hstack(
                rx.el.a(rx.text(r.name, weight="bold", size="2"), href=r.url, target="_blank", rel="noopener noreferrer",
                        style={"color": "inherit", "text_decoration": "none", "&:hover": {"text_decoration": "underline"}}),
                rx.badge(r.project, variant="surface", color_scheme="gray", radius="full", size="1"),
                rx.cond(r.attempt > 1, rx.badge("attempt " + r.attempt.to_string(), color_scheme="amber", radius="full", size="1")),
                spacing="2", align="center", wrap="wrap",
            ),
            rx.text(r.workflow + " · " + r.ref + " · " + r.inputs, size="1", color=MUTED, style=LAST_WHEN),
            rx.cond(r.detail != "", rx.text(r.detail, size="1", style=LAST_WHEN,
                                            color=rx.cond(r.color == "red", "var(--red-11)", "var(--blue-11)"))),
            spacing="1", min_width="0", flex="1 1 220px",
        ),
        rx.vstack(
            rx.badge(r.status, color_scheme=r.color, radius="full"),
            rx.tooltip(rx.text(r.started + rx.cond(r.duration != "", " · " + r.duration, ""), size="1", color=MUTED),
                       content="Started " + r.started_full),
            spacing="1", align="end", flex_shrink="0",
        ),
        rx.hstack(
            rx.cond((r.color == "red") & (r.run_id > 0),
                    rx.tooltip(rx.button(rx.icon("rotate-cw", size=13), "Re-run failed", on_click=ActionsState.rerun_failed_jobs(r.key),
                                         loading=ActionsState.row_busy == r.key, size="1", variant="soft", color_scheme="red", aria_label="Re-run failed jobs of " + r.name),
                               content="Re-run only the jobs that failed (same run, next attempt)")),
            rx.cond(r.active & (r.run_id > 0),
                    rx.tooltip(rx.icon_button(rx.icon("square", size=13), on_click=ActionsState.cancel_my_run(r.key), size="1",
                                              loading=ActionsState.row_busy == r.key, variant="soft", color_scheme="red", aria_label="Cancel " + r.name),
                               content="Cancel this run"),
                    rx.tooltip(rx.icon_button(rx.icon("rotate-ccw", size=13), on_click=ActionsState.run_again(r.key), size="1",
                                              loading=ActionsState.row_busy == r.key, variant="soft", color_scheme="gray", aria_label="Run " + r.name + " again"),
                               content="Run again with the same branch and inputs")),
            rx.cond(r.run_id > 0,
                    rx.tooltip(rx.button(rx.icon(rx.cond(r.color == "red", "search", "scroll-text"), size=13),
                                         rx.cond(r.color == "red", "Why?", "Log"), on_click=ActionsState.open_details(r.key),
                                         size="1", variant="soft", color_scheme=rx.cond(r.color == "red", "red", "gray"),
                                         aria_label="Details for " + r.name),
                               content=rx.cond(r.color == "red", "Which tests failed, and the end of the failing job's log",
                                               "The latest lines of the job's log"))),
            rx.cond(r.report_url != "",
                    rx.tooltip(link_button(rx.icon("file-text", size=13), "Report", href=r.report_url, size="1",
                                           variant="soft", color_scheme="teal", aria_label="Open the report for " + r.name),
                               content=r.report_label + rx.cond(r.reports > 1, " (+" + (r.reports - 1).to_string() + " more on the Dashboard)", ""))),
            rx.tooltip(link_button(rx.icon("external-link", size=13), href=r.url, size="1", variant="soft", color_scheme="gray",
                                   aria_label="Open " + r.name + " on GitHub"),
                       content="Open on GitHub"),
            spacing="1", flex_shrink="0", wrap="wrap",
        ),
        # Wraps on narrow screens: the actions drop under the run instead of squeezing its name.
        # The class stays as a marker (tests look for it).
        align="center", spacing="3", width="100%", wrap="wrap", class_name="ga-myrun", style=MYRUN,
    )


def details_dialog() -> rx.Component:
    s = ActionsState
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.hstack(rx.icon("search", size=18), rx.text(s.detail_title), align="center", spacing="2")),
            rx.dialog.description(rx.link("Open this run on GitHub", href=s.detail_url, is_external=True, size="1")),
            rx.cond(s.detail_error != "", rx.callout(s.detail_error, icon="triangle_alert", color_scheme="red", size="1", margin_top="10px")),
            rx.cond(s.detail_failures.length() > 0,
                    rx.box(
                        rx.text("Failed tests", weight="bold", size="2", margin_top="12px"),
                        rx.text(s.detail_failures.length().to_string() + " of " + s.detail_tests.to_string() + " tests failed",
                                rx.cond(s.detail_source != "", " · from " + s.detail_source, ""), size="1", color=MUTED),
                        rx.vstack(rx.foreach(s.detail_failures, lambda f: rx.box(
                            rx.text(f["test"], weight="bold", size="2", font_family="var(--code-font-family)"),
                            rx.text(f["message"], size="1", color="var(--red-11)", style=LAST_WHEN),
                            padding="8px 10px", border="1px solid var(--red-a5)", border_radius="6px", width="100%")),
                                  spacing="2", width="100%", margin_top="8px"),
                        rx.cond(s.detail_more > 0, rx.text("+" + s.detail_more.to_string() + " more on GitHub", size="1", color=MUTED)),
                    )),
            rx.hstack(
                rx.text("Job log", weight="bold", size="2"),
                rx.cond(s.detail_jobs.length() > 1,
                        rx.select.root(rx.select.trigger(),
                                       rx.select.content(rx.foreach(s.detail_jobs, lambda j: rx.select.item(j["name"] + " · " + j["state"], value=j["id"]))),
                                       value=s.detail_job, on_change=s.show_job_log, size="1")),
                rx.cond(s.detail_loading, rx.spinner(size="1")),
                align="center", spacing="2", margin_top="14px",
            ),
            rx.text("Last " + gh.LOG_TAIL_LINES.__str__() + " lines", size="1", color=MUTED),
            rx.el.pre(rx.foreach(s.detail_log, lambda l: rx.el.div(l)),
                      style={"max_height": "300px", "overflow": "auto", "margin": "6px 0 0", "padding": "10px 12px",
                             "background": "var(--gray-2)", "border": "1px solid var(--gray-a5)", "border_radius": "8px",
                             "font": "11.5px/1.5 var(--code-font-family)", "white_space": "pre-wrap", "word_break": "break-all"}),
            rx.hstack(rx.dialog.close(rx.button("Close", variant="soft", color_scheme="gray")), justify="end", margin_top="12px"),
            max_width="760px",
        ),
        open=s.detail_open, on_open_change=s.set_detail_open,
    )


def my_runs_card() -> rx.Component:
    """Runs the signed-in user started from the portal, followed live: every
    ~15 s while one is queued or running, else with the minute poll."""
    counts = ActionsState.my_runs_counts
    return rx.cond(
        ActionsState.my_runs.length() > 0,
        rx.box(
            # Fast refresh only while something is active (see MY_RUNS_JS).
            rx.cond(ActionsState.my_runs_active,
                    rx.el.button(on_click=ActionsState.refresh_my_runs, id="ga-myruns-tick", type="button", tab_index=-1,
                                 aria_hidden="true", style={"display": "none"})),
            rx.hstack(
                rx.cond(counts["active"] > 0,
                        rx.badge(rx.spinner(size="1"), counts["active"].to_string() + " in progress", color_scheme="blue", radius="full")),
                rx.spacer(),
                # Its own full-width row on a phone: the three labels don't fit beside the buttons at 320px.
                rx.segmented_control.root(
                    rx.segmented_control.item("All · " + counts["all"].to_string(), value="all"),
                    rx.segmented_control.item("In progress · " + counts["active"].to_string(), value="active"),
                    rx.segmented_control.item("Failed · " + counts["failed"].to_string(), value="failed"),
                    value=ActionsState.my_runs_filter, on_change=ActionsState.set_my_runs_filter, size="1",
                    width=rx.breakpoints(initial="100%", xs="auto"), order=rx.breakpoints(initial="1", xs="0"),
                    # Radix sizes it to max-content; on a 320px phone that's wider than the card,
                    # so let the three items share the row and tighten their labels there.
                    min_width="0",
                    style={PHONE: {"grid_template_columns": "repeat(3,minmax(0,1fr))",
                                   "& [role=radio]": {"min_width": "0"},
                                   "& .rt-SegmentedControlItemLabel": {"padding_inline": "4px", "font_size": "11px"}}},
                ),
                rx.tooltip(rx.icon_button(rx.icon("bell", size=13), on_click=ENABLE_NOTIFY, size="1", variant="soft",
                                          color_scheme="gray", aria_label="Notify me when my runs finish"),
                           content="Get a desktop notification when one of your runs finishes, even on another tab"),
                rx.tooltip(rx.button(rx.icon("refresh-cw", size=13), "Update", on_click=ActionsState.refresh_my_runs,
                                     loading=ActionsState.my_runs_busy, size="1", variant="soft", color_scheme="gray"),
                           content=rx.cond(ActionsState.my_runs_updated != "", "Last updated " + ActionsState.my_runs_updated, "Update now")),
                align="center", spacing="2", width="100%", wrap="wrap", margin_bottom="6px",
            ),
            rx.text(rx.cond(ActionsState.my_runs_active,
                            "Following runs in progress every 15 seconds.",
                            "Updates about every minute while this tab is open."),
                    " Only you see this list.", size="1", color=MUTED, margin_bottom="6px"),
            rx.cond(
                ActionsState.my_runs_shown.length() > 0,
                rx.vstack(rx.foreach(ActionsState.my_runs_shown, my_run_row), spacing="0", width="100%"),
                rx.text(rx.cond(ActionsState.my_runs_filter == "active", "Nothing in progress right now.",
                                "None of your recent runs failed."), size="2", color=MUTED, padding="10px 4px"),
            ),
            rx.cond(ActionsState.my_runs_more,
                    rx.button("Show older runs", rx.icon("chevron-down", size=14), on_click=ActionsState.show_more_runs,
                              loading=ActionsState.my_runs_busy, variant="ghost", color_scheme="gray", size="1", margin_top="6px")),
            padding="16px", width="100%", on_mount=rx.call_function(MY_RUNS_JS), **PANEL,
        ),
    )


def activity_row(a: ActivityRow) -> rx.Component:
    return rx.hstack(
        rx.icon(rx.match(a.action, ("Started", "play"), ("Cancelled", "square"), "rotate-cw"), size=14,
                color=rx.cond(a.ok, "var(--gray-11)", "var(--red-11)"), flex_shrink="0"),
        rx.vstack(
            rx.text(rx.text.strong(a.who), " ", a.action.lower(), " ", rx.code(a.workflow, variant="ghost"),
                    rx.cond(a.ref != "", " on " + a.ref, ""), size="2"),
            rx.text(rx.cond(a.ok, a.detail, "Failed: " + a.detail), size="1",
                    color=rx.cond(a.ok, MUTED, "var(--red-11)"), style=LAST_WHEN),
            spacing="0", min_width="0", flex="1 1 220px",
        ),
        rx.badge(a.project, variant="surface", color_scheme="gray", radius="full", size="1"),
        rx.tooltip(rx.text(a.when, size="1", color=MUTED, flex_shrink="0"), content=a.when_full),
        link_button(rx.icon("external-link", size=12), href=a.url, size="1", variant="ghost", color_scheme="gray",
                    aria_label="Open on GitHub"),
        align="center", spacing="3", width="100%", wrap="wrap", style=MYRUN,
    )


def activity_card() -> rx.Component:
    """Who started, re-ran or cancelled what from the portal. GitHub only
    shows the portal's bot, so this is where the person is visible."""
    return rx.box(
                rx.vstack(
                    rx.hstack(
                        rx.cond(ActionsState.is_admin_view,
                                rx.segmented_control.root(
                                    rx.segmented_control.item("Your teams", value="team"),
                                    rx.segmented_control.item("Audit log · everyone", value="all"),
                                    value=ActionsState.activity_scope, on_change=ActionsState.set_activity_scope, size="1",
                                    class_name="ga-responsive-segments", style=RESPONSIVE_SEGMENTS)),
                        rx.spacer(),
                        rx.button(rx.icon("refresh-cw", size=13), "Update", on_click=ActionsState.refresh_activity,
                                  loading=ActionsState.activity_loading, size="1", variant="soft", color_scheme="gray"),
                        width="100%", align="center", wrap="wrap",
                    ),
                    rx.cond(ActionsState.activity_error != "",
                            rx.callout(ActionsState.activity_error, icon="triangle_alert", color_scheme="red", size="1", width="100%")),
                    rx.cond(ActionsState.activity_scope == "all",
                            rx.text("Every start, re-run and cancel made from the portal, including ones GitHub refused. "
                                    "Admins only.", size="1", color=MUTED)),
                    rx.cond(ActionsState.activity.length() > 0,
                            rx.vstack(rx.foreach(ActionsState.activity, activity_row), spacing="0", width="100%",
                                      opacity=rx.cond(ActionsState.activity_loading, "0.55", "1"),
                                      aria_busy=ActionsState.activity_loading),
                            # An empty list is settled only after a successful read.
                            rx.cond(ActionsState.activity_loading,
                                    rx.hstack(rx.spinner(size="1"), rx.text("Loading team activity…", size="2", color=MUTED),
                                              align="center", spacing="2"),
                                    rx.cond(ActionsState.activity_loaded & (ActionsState.activity_error == ""),
                                            rx.text("No activity yet.", size="2", color=MUTED)))),
                    spacing="2", width="100%",
                ),
        padding="12px 14px", width="100%", on_mount=ActionsState.refresh_activity, **PANEL,
    )


def workflows_card() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.spacer(),
            rx.input(rx.input.slot(rx.icon("search", size=14)), placeholder="Search workflows", value=ActionsState.search,
                     on_change=ActionsState.set_search.debounce(250), width="240px"),
            view_select("Trigger", TRIGGER_OPTIONS, ActionsState.trigger, ActionsState.set_trigger, width="180px"),
            align="end", wrap="wrap", spacing="3", padding="14px 16px", border_bottom="1px solid var(--gray-a5)", width="100%",
        ),
        rx.cond(ActionsState.workflows.length() > 0,
                rx.box(rx.foreach(ActionsState.workflows, workflow_row)),
                rx.center(
                    rx.vstack(
                        rx.text(ActionsState.empty_reason, size="2", color=MUTED, text_align="center"),
                        rx.cond(ActionsState.has_list_filter,
                                rx.button("Clear filters", on_click=ActionsState.clear_list_filters, size="1", variant="soft")),
                        align="center", spacing="2",
                    ),
                    height="120px",
                )),
        overflow="hidden",
        width="100%",
        # The Dashboard's "Run or check workflows" scrolls here.
        id="ga-workflows",
        on_mount=_scroll_to_workflows(),
        scroll_margin_top="calc(var(--portal-header-height,52px) + 28px)",
        **PANEL,
    )


def show_all_button(total, expanded, on_click) -> rx.Component:
    """"Show all N" / "Show less" under a compact list, only when it's cut."""
    return rx.cond(total > COMPACT_ROWS,
                   rx.button(rx.cond(expanded, "Show less", "Show all " + total.to_string()),
                             rx.icon(rx.cond(expanded, "chevron-up", "chevron-down"), size=13),
                             on_click=on_click, variant="ghost", color_scheme="gray", size="1", margin_top="6px"))


def failures_card() -> rx.Component:
    # One line per failure: name and when, then the failed jobs, truncated
    # (full text on hover). Branch and actor are in the run on GitHub.
    def row(f) -> rx.Component:
        return rx.el.a(
            rx.hstack(
                rx.icon("circle-x", size=14, color="var(--red-11)", flex_shrink="0"),
                rx.vstack(
                    rx.hstack(rx.text(f["name"], size="1", weight="bold", style=ELLIPSIS),
                              rx.text(f["when"], size="1", color=MUTED, flex_shrink="0"),
                              rx.cond(f["attempt"] != "", rx.badge(f["attempt"], size="1", color_scheme="amber", radius="full")),
                              align="baseline", spacing="2", width="100%", min_width="0"),
                    rx.text(f["jobs"], size="1", color="var(--gray-11)", title=f["jobs"],
                            style={**ELLIPSIS, "font_family": "var(--code-font-family)"}),
                    spacing="0", min_width="0", flex="1", overflow="hidden",
                ),
                rx.icon("external-link", size=12, color=MUTED, flex_shrink="0"),
                align="center", spacing="2", width="100%",
            ),
            href=f["url"], target="_blank", rel="noopener noreferrer",
            style={"display": "block", "padding": "5px 8px", "margin": "0 -8px", "border_radius": "6px", "color": "inherit",
                   "text_decoration": "none", "max_width": "100%", "overflow": "hidden",
                   "& > .rt-Flex": {"min_width": "0", "max_width": "100%"},
                   "&:hover": {"background": "var(--gray-a3)"}, **focus_ring("1px")},
            aria_label="Open failed run " + f["name"] + " on GitHub",
        )

    return card(
        "Recent failures", "Newest first: which job failed",
        rx.cond(ActionsState.recent_failures.length() > 0,
                rx.box(
                    rx.vstack(rx.foreach(ActionsState.failures_shown, row), spacing="0", width="100%"),
                    show_all_button(ActionsState.recent_failures.length(), ActionsState.failures_all, ActionsState.toggle_failures_all),
                ),
                rx.center(rx.hstack(rx.icon("circle-check", size=16, color="var(--green-11)"),
                                    rx.text("No failed runs in this range", size="2", color="var(--green-11)"), spacing="2"),
                          height="90px")),
    )


def stages_card() -> rx.Component:
    # One line per stage: name, a thin bar, rate; "3 of 21 failed" on hover.
    def row(st) -> rx.Component:
        return rx.tooltip(
            rx.hstack(
                rx.text(st["name"], size="1", flex="1", min_width="0", style=ELLIPSIS),
                rx.box(rx.box(width=st["width"], height="100%", background="var(--green-9)", border_radius="99px"),
                       width="70px", height="5px", border_radius="99px", background="var(--red-9)", overflow="hidden",
                       flex_shrink="0", role="img", aria_label=st["name"] + ": " + st["detail"]),
                rx.text(st["rate"], size="1", weight="bold", width="34px", text_align="right", flex_shrink="0",
                        color=rx.match(st["tone"], *TONE_COLORS.items(), "var(--gray-12)")),
                align="center", spacing="2", width="100%", padding_y="4px",
            ),
            content=st["name"] + " · " + st["detail"],
        )

    return card(
        "Stage health", "Pass rate per job, worst first",
        rx.cond(ActionsState.stages.length() > 0,
                rx.box(
                    rx.vstack(rx.foreach(ActionsState.stages_shown, row), spacing="0", width="100%"),
                    show_all_button(ActionsState.stages.length(), ActionsState.stages_all, ActionsState.toggle_stages_all),
                ),
                empty_note("No job results in this range", "90px")),
    )


def section(name: str, title: str, subtitle, child, icon: str, count=None) -> rx.Component:
    """A titled section with a collapse toggle; collapsed state is kept in
    the browser, so the page opens the way the user left it."""
    collapsed = ActionsState.collapsed.contains(name)
    return rx.box(
        rx.el.button(
            rx.hstack(
                rx.icon(rx.cond(collapsed, "chevron-right", "chevron-down"), size=15, color=MUTED),
                rx.icon(icon, size=15, color="var(--gray-11)"),
                rx.text(title, weight="bold", size="2"),
                *([rx.badge(count, variant="soft", color_scheme="gray", radius="full", size="1")] if count is not None else []),
                rx.text(subtitle, size="1", color=MUTED, style=ELLIPSIS),
                align="center", spacing="2", width="100%",
            ),
            on_click=ActionsState.toggle_section(name), type="button",
            style={"all": "unset", "box_sizing": "border-box", "display": "block", "width": "100%", "cursor": "pointer",
                   "padding": "6px 8px", "border_radius": "8px", "&:hover": {"background": "var(--gray-a3)"},
                   **focus_ring("1px")},
            aria_expanded=~collapsed, aria_controls="ga-sec-" + name,
        ),
        rx.box(child, id="ga-sec-" + name, hidden=collapsed, width="100%", margin_top="8px"),
        width="100%",
    )


def body() -> rx.Component:
    # The Accessibility tab's structure: the KPIs, charts, your runs and the
    # workflows in the main column; who did what in the side column.
    return two_columns(main=[main_column()], side=[side_column()])


def side_column() -> rx.Component:
    return rx.vstack(
        section("activity", "Team activity", "who started, re-ran or cancelled what", activity_card(), "users"),
        rx.hstack(rx.icon("info", size=13, color=MUTED, flex_shrink="0", margin_top="2px"),
                  rx.text("Live from GitHub's API. Updates about every minute while this tab is open. "
                          "Runs you start here run on GitHub.",
                          rx.cond(ActionsState.loaded_at != "", " Data as of " + ActionsState.loaded_at + ".", ""),
                          size="1", color=MUTED),
                  spacing="2", align="start"),
        spacing="4", width="100%",
    )


def main_column() -> rx.Component:
    return rx.vstack(
        rx.cond(ActionsState.jobs_pending > 0,
                rx.hstack(rx.spinner(size="1"),
                          rx.text("Reading job details for ", ActionsState.jobs_pending.to_string(),
                                  " runs (first load after a restart). Queue wait, CI minutes, slowest jobs, stage health "
                                  "and failed-job names fill in when done.", size="1", color=MUTED),
                          spacing="2", align="center")),
        rx.hstack(rx.icon("calendar", size=13, color=MUTED), rx.text(ActionsState.window_note, size="1", color=MUTED),
                  rx.text("·", size="1", color=MUTED),
                  rx.icon("git-branch", size=13, color=MUTED), rx.text(ActionsState.branch_note, size="1", color=MUTED),
                  spacing="2", align="center", wrap="wrap"),
        rx.grid(rx.foreach(ActionsState.kpis, kpi_tile), columns=rx.breakpoints(initial="2", md="3", lg="5"), spacing="3", width="100%"),
        section("charts", "Charts & breakdowns", "daily runs, triggers, failures, stages, durations, slow jobs, environments, calendar",
                rx.grid(runs_chart(), trigger_card(), failures_card(), stages_card(), duration_chart(), slow_jobs_card(), failing_card(),
                        env_card(), calendar_card(),
                        columns=rx.breakpoints(initial="1", md="2", lg="3"), spacing="3", width="100%",
                        style={"& > *": {"height": "100%"}}),
                "chart-column"),
        rx.cond(ActionsState.my_runs.length() > 0,
                section("myruns", "Runs you started", "your portal runs, followed live", my_runs_card(), "play",
                        ActionsState.my_runs.length())),
        section("workflows", "Workflows", ActionsState.workflow_count, workflows_card(), "list"),
        spacing="4", width="100%", min_width="0",
        # Refetch keeps the old frame at reduced opacity instead of a skeleton.
        opacity=rx.cond(ActionsState.loading, "0.55", "1"),
        transition="opacity .2s",
        id="ga-panel",
        aria_busy=rx.cond(ActionsState.loading, "true", "false"),
    )


def skeleton() -> rx.Component:
    def block(h: str) -> rx.Component:
        return rx.skeleton(rx.box(height=h, **PANEL), loading=True, width="100%")

    return rx.vstack(
        rx.grid(*[block("108px") for _ in range(5)], columns=rx.breakpoints(initial="2", md="3", lg="5"), spacing="3", width="100%"),
        rx.grid(*[block("280px") for _ in range(3)], columns=rx.breakpoints(initial="1", md="3"), spacing="3", width="100%"),
        block("320px"),
        spacing="4", width="100%",
    )


FIELD_BOX = {"width": "100%", "padding": "12px 14px", "border_radius": "10px", "border": "1px solid var(--gray-a5)",
             "background": "var(--gray-a2)"}


def _field_icon(icon, color="gray") -> rx.Component:
    return rx.center(rx.icon(icon, size=14), flex_shrink="0",
                     style={"width": "28px", "height": "28px", "border_radius": "8px",
                            "background": f"var(--{color}-a3)", "color": f"var(--{color}-11)"})


def _choice_dot(icon, color) -> rx.Component:
    return rx.center(rx.icon(icon, size=12), flex_shrink="0",
                     style={"width": "22px", "height": "22px", "border_radius": "6px",
                            "background": "var(--" + color + "-a3)", "color": "var(--" + color + "-11)"})


def _typed_choices(i) -> rx.Var:
    # A plain RunInput (tests, previews) has a list; the state's is already a Var.
    return rx.Var.create(i.choices).to(list[RunChoice])


def _choice_select(i, field_id, label_id, described_by, off) -> rx.Component:
    """Every choice input (environment, test suite, batch…): a dropdown whose
    options have a coloured icon, the key in bold and the description under
    it; the closed dropdown shows the chosen one the same way."""
    def item(c) -> rx.Component:
        return rx.select.item(
            rx.hstack(
                _choice_dot(c.icon, c.color),
                rx.vstack(rx.text(c.key, size="2", weight="medium", font_family="var(--code-font-family)"),
                          rx.cond(c.detail != "", rx.text(c.detail, size="1", white_space="normal", class_name="ga-choice-detail")),
                          spacing="0", align="start"),
                align="center", spacing="3",
            ),
            value=c.value,
            # The description stays readable on the highlighted (accent) row.
            style={"height": "auto", "padding_top": "6px", "padding_bottom": "6px",
                   "& .ga-choice-detail": {"color": "var(--gray-11)"},
                   "&[data-highlighted] .ga-choice-detail": {"color": "var(--accent-contrast)", "opacity": "0.85"}},
        )

    return rx.select.root(
        rx.select.trigger(
            rx.hstack(
                _choice_dot(i.value_icon, i.value_color),
                rx.text(i.value_key, weight="medium", font_family="var(--code-font-family)", flex_shrink="0"),
                rx.cond(i.value_detail != "", rx.text(i.value_detail, color=MUTED, overflow="hidden",
                                                     text_overflow="ellipsis", white_space="nowrap")),
                align="center", spacing="2", min_width="0",
            ),
            width="100%", id=field_id, aria_labelledby=label_id, aria_describedby=described_by,
            style={"height": "auto", "min_height": "40px", "padding": "6px 10px"},
        ),
        rx.select.content(rx.foreach(_typed_choices(i), item), position="popper", side_offset=4,
                          style={"max_height": "320px", "max_width": "var(--radix-select-trigger-width)"}),
        value=i.value, on_change=lambda v: ActionsState.set_run_value(i.name, v), disabled=off, size="2",
    )


def run_field(i) -> rx.Component:
    """One workflow_dispatch input. Disabled while starting runs is off, so the
    form shows exactly what a run will ask for without pretending to work.

    Choices are a described dropdown,
    switches a toggle row; each has a readable title with the input's own name
    beside it (that's what the gh command and GitHub show)."""
    off = ~ActionsState.can_start
    field_id = "ga-input-" + i.name
    label_id = "ga-label-" + i.name
    description_id = "ga-description-" + i.name
    described_by = rx.cond(i.description != "", description_id, "")
    head = rx.hstack(
        _field_icon(i.icon, rx.cond(i.type == "boolean", rx.cond(i.value == "true", "green", "gray"), "violet")),
        rx.vstack(
            rx.hstack(
                rx.text(i.title, size="2", weight="bold"),
                rx.text(rx.el.label(i.name, html_for=field_id, id=label_id), as_child=True,
                        size="1", color=MUTED, font_family="var(--code-font-family)"),
                rx.cond(i.required, rx.badge("required", color_scheme="red", variant="soft", size="1")),
                spacing="2", align="center", wrap="wrap",
            ),
            rx.cond(i.description != "", rx.text(i.description, id=description_id, size="1", color=MUTED)),
            spacing="0", align="start", min_width="0", flex="1",
        ),
        align="center", spacing="3", width="100%",
    )
    control = rx.match(
        i.type,
        ("boolean", rx.switch(checked=i.value == "true", on_change=lambda v: ActionsState.set_run_value(i.name, v),
                              disabled=off, id=field_id, aria_labelledby=label_id, aria_describedby=described_by,
                              color_scheme="green")),
        ("choice", _choice_select(i, field_id, label_id, described_by, off)),
        rx.input(rx.input.slot(rx.icon(i.icon, size=14)), value=i.value,
                 on_change=lambda v: ActionsState.set_run_value(i.name, v), disabled=off, width="100%",
                 placeholder="Leave empty for the workflow's default", font_family="var(--code-font-family)",
                 id=field_id, aria_describedby=described_by),
    )
    # A switch sits on the title's row; the other controls go under it.
    return rx.flex(head, control, direction=rx.cond(i.type == "boolean", "row", "column"),
                   align=rx.cond(i.type == "boolean", "center", "stretch"), gap="3", style=FIELD_BOX)


def run_dialog() -> rx.Component:
    off = ~ActionsState.can_start
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.hstack(rx.icon("play", size=18), rx.text("Run ", ActionsState.run_name), align="center", spacing="2")),
            rx.dialog.description(rx.code(ActionsState.run_workflow, variant="ghost"), size="1", color=MUTED),
            rx.hstack(
                rx.cond(ActionsState.run_presets.length() > 0,
                        rx.hstack(
                            rx.text("Presets", size="1", weight="bold", color=MUTED),
                            rx.foreach(ActionsState.run_presets, lambda p: rx.hstack(
                                rx.tooltip(rx.button(rx.icon("bookmark", size=12), p["name"], on_click=ActionsState.use_preset(p["name"]),
                                                     size="1", variant="soft", color_scheme="violet"), content=p["summary"]),
                                rx.icon_button(rx.icon("x", size=11), on_click=ActionsState.delete_preset(p["name"]), size="1",
                                               disabled=ActionsState.preset_busy, variant="ghost", color_scheme="gray", aria_label="Delete preset " + p["name"]),
                                spacing="0", align="center")),
                            spacing="2", align="center", wrap="wrap")),
                spacing="2", margin_top="10px", wrap="wrap",
            ),
            rx.cond(~ActionsState.dispatch_enabled, rx.callout(
                "Starting runs from the portal is switched off on this server (GITHUB_ACTIONS_DISPATCH=0). "
                "Use “Run on GitHub” or the command below.",
                icon="lock", size="1", color_scheme="amber", margin_top="12px"),
                rx.cond(~ActionsState.may_trigger, rx.callout(
                    "Starting this workflow needs the Trigger jobs permission on the " + ActionsState.run_team
                    + " team. Ask a portal admin, or use “Run on GitHub”.",
                    icon="lock", size="1", color_scheme="amber", margin_top="12px"))),
            rx.cond(ActionsState.can_start & ~ActionsState.contents, rx.callout(
                "This run will use the workflow's default inputs: the workflow file couldn't be read (Contents: read). "
                "To change them, use “Run on GitHub”.",
                icon="info", size="1", color_scheme="blue", margin_top="12px")),
            rx.vstack(
                rx.vstack(
                    rx.hstack(_field_icon("git-branch", "blue"),
                              rx.vstack(rx.text(rx.el.label("Branch", html_for="ga-run-ref"), as_child=True, size="2", weight="bold"),
                                        rx.text("Type to search recent branches, or enter any branch name.",
                                                id="ga-run-ref-description", size="1", color=MUTED),
                                        spacing="0", align="start"),
                              align="center", spacing="3", width="100%"),
                    rx.input(rx.input.slot(rx.icon("git-branch", size=14)), value=ActionsState.run_ref,
                             on_change=ActionsState.set_run_ref, disabled=off, width="100%",
                             font_family="var(--code-font-family)", list="ga-branches", auto_complete=False,
                             placeholder="main", id="ga-run-ref", aria_describedby="ga-run-ref-description"),
                    rx.el.datalist(rx.foreach(ActionsState.branch_options, lambda b: rx.el.option(value=b)), id="ga-branches"),
                    # Recent branches as one-click chips (the datalist is easy to miss).
                    rx.hstack(rx.foreach(ActionsState.branch_options[:6], lambda b: rx.button(
                        b, on_click=ActionsState.set_run_ref(b), disabled=off, size="1", radius="full",
                        variant=rx.cond(ActionsState.run_ref == b, "solid", "soft"),
                        color_scheme=rx.cond(ActionsState.run_ref == b, "blue", "gray"),
                        font_family="var(--code-font-family)")),
                        spacing="1", wrap="wrap"),
                    spacing="3", style=FIELD_BOX,
                ),
                rx.cond(~ActionsState.contents, rx.fragment(),
                        rx.cond(ActionsState.run_inputs.length() > 0,
                                rx.foreach(ActionsState.run_inputs, run_field),
                                rx.text("This workflow takes no inputs.", size="2", color=MUTED))),
                spacing="3", margin_top="16px", width="100%",
            ),
            rx.hstack(
                rx.input(value=ActionsState.preset_name, on_change=ActionsState.set_preset_name, placeholder="Preset name, e.g. UAT smoke, no Slack",
                         aria_label="Preset name", size="1", width="100%", max_width="260px"),
                rx.button(rx.icon("bookmark-plus", size=13), "Save as preset", on_click=ActionsState.save_preset, size="1",
                          loading=ActionsState.preset_busy, variant="soft", color_scheme="violet",
                          # Explicit disabled overrides Radix's own disable-while-loading, so include it.
                          disabled=(ActionsState.preset_name.strip() == "") | ActionsState.preset_busy),
                spacing="2", align="center", margin_top="14px", wrap="wrap",
            ),
            rx.box(
                rx.text("Same run from a terminal", size="1", weight="bold", color=MUTED, margin_bottom="4px"),
                rx.box(rx.el.pre(ActionsState.run_cli,
                                 style={"margin": "0", "padding": "10px 12px", "border_radius": "8px", "background": "var(--gray-a3)",
                                        "font_family": "var(--code-font-family)", "font_size": "12px", "white_space": "pre-wrap",
                                        "word_break": "break-all", "color": "var(--gray-12)"}),
                       position="relative"),
                margin_top="16px",
            ),
            rx.cond(ActionsState.run_warnings.length() > 0,
                    rx.callout(
                        rx.vstack(
                            rx.foreach(ActionsState.run_warnings, lambda w: rx.text("• " + w, size="2")),
                            rx.hstack(rx.checkbox(checked=ActionsState.run_confirmed, on_change=ActionsState.set_run_confirmed,
                                                  aria_label="I understand, start it anyway"),
                                      rx.text("I understand, start it anyway", size="2", weight="medium"),
                                      spacing="2", align="center", margin_top="4px"),
                            spacing="1",
                        ),
                        icon="triangle_alert", color_scheme="amber", size="1", margin_top="12px")),
            rx.cond(ActionsState.run_error != "",
                    rx.callout(ActionsState.run_error, icon="triangle_alert", color_scheme="red", size="1", margin_top="12px")),
            rx.hstack(
                rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray")),
                link_button("Run on GitHub", rx.icon("external-link", size=13), href=ActionsState.run_gh_url,
                            variant="outline", color_scheme="gray"),
                rx.tooltip(
                    rx.button(rx.icon("play", size=14), "Start run", on_click=ActionsState.start_run(row_key=""),
                              loading=ActionsState.run_busy,
                              disabled=off | ((ActionsState.run_warnings.length() > 0) & ~ActionsState.run_confirmed)),
                    content=rx.cond(off, "You can't start runs from here; see above", "Start this run on GitHub"),
                ),
                justify="end", spacing="2", margin_top="20px", wrap="wrap",
            ),
            max_width="620px",
        ),
        open=ActionsState.run_open,
        on_open_change=ActionsState.set_run_open,
    )


def github_actions_tab() -> rx.Component:
    return wide_page(
        # Hidden trigger for POLL_JS; not focusable, not announced.
        rx.el.button(on_click=ActionsState.poll, id="ga-poll", type="button", tab_index=-1, aria_hidden="true",
                     style={"display": "none"}, on_mount=rx.call_function(POLL_JS)),
        pick_dialog(),
        run_dialog(),
        details_dialog(),
        hero(),
        rx.cond(
            ActionsState.no_access,
            no_access_notice(),
            rx.cond(
            ~ActionsState.connected,
            not_connected(),
            rx.vstack(
                rx.cond(ActionsState.loaded_at != "", filters()),
                rx.cond((ActionsState.loaded_at != "") & ~ActionsState.contents, contents_note()),
                rx.cond(ActionsState.error != "",
                        rx.callout(ActionsState.error + rx.cond(ActionsState.loaded_at != "", " Showing data from " + ActionsState.loaded_at + ".", ""),
                                   icon="triangle_alert", color_scheme="red", width="100%")),
                rx.cond(
                    ActionsState.loaded_at != "",
                    body(),
                    rx.cond(ActionsState.error != "",
                            rx.button(rx.icon("refresh-cw", size=14), "Try again", on_click=ActionsState.refresh,
                                      loading=ActionsState.loading, variant="soft"),
                            skeleton()),
                ),
                spacing="4", width="100%",
            ),
            ),
        ),
    )
