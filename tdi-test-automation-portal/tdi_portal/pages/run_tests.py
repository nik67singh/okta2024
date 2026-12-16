"""Run tests tab (Testing Tools): pick tests already in the test repo, run them
on an environment, and follow the results test by test.

1. Project and environment: the projects of the user's teams, the
   environments the project has a test user for (shown by its secret's name,
   never its values), and the branch.
2. Which tests: browse the repo's tree (folders, files, tests), pick by label
   (pytest markers, to include or leave out), or describe it and let the AI
   tick the matching tests.
3. How to run: parallel workers, rerun the failures once, video, report,
   Slack, AI analysis; or copy the same run as a terminal command.

The list of tests and a run's progress come from the test repo through S3
(test_runs.py). A run is run-selected-tests.yml, started through the portal's
GitHub App like a GitOps run, with the same rules, checked here on the server:
Trigger jobs on the project's team (UserState.can_trigger_team), the per-person
hourly limit (db.reserve_run) and the audit log (db.record_action). The
selection is checked again by the workflow before anything runs.
"""

import asyncio
import dataclasses
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
import reflex as rx
from reflex_base.vars.base import Var

from tdi_portal import db
from tdi_portal import github_actions as gh
from tdi_portal import github_metrics as m
from tdi_portal import s3_reports
from tdi_portal import test_runs as tr
from tdi_portal.auth import UserState
from tdi_portal.pages.dashboard import MUTED, PANEL, _project_label
from tdi_portal.pages.onboarding import copy_to_clipboard, hero_stat
from tdi_portal.roles import Permission, team_for_project
from tdi_portal.s3_reports import format_duration
from tdi_portal.ui import GRAD_TEXT, HERO, HERO_BADGE, focus_ring, scale_vars, two_columns, wide_page

PROJECT_STYLE = {
    "okta_one": ("blue", "layers"),
    "okta_one_studio": ("violet", "sparkles"),
    "okta_one_udp": ("teal", "database"),
    "external_cs": ("pink", "activity"),
}
ENV_LABELS = {"dev": "DEV", "uat": "UAT", "prod": "PROD"}
OUTCOME = {"passed": ("Passed", "green"), "failed": ("Failed", "red"), "error": ("Error", "red"),
           "skipped": ("Skipped", "gray")}
RUN_STATUS = {"success": ("Passed", "green"), "failure": ("Failed", "red"), "cancelled": ("Stopped", "gray"),
              "timed_out": ("Timed out", "red")}
FOLLOW_SECONDS = 5
REPORT_CHECKS = 6
RECENT_LIMIT = 8
FAILURE_WINDOW_HOURS = 24
LOG_LINES = 60
LOCAL_PORT = 8765
# How a laptop run is recorded in triggered_runs (it has no GitHub workflow),
# so it counts against the same hourly allowance as CI runs.
LOCAL_RUN_MARK = "laptop:local_runner"
RUNNER_COMMAND = "python scripts/portal/local_runner.py"
DEFAULT_PORTAL = "https://tdi-devprod-portal.atko.ai"
SLOW_MO = ("0", "250", "750")
# The browser's side of the laptop runner: window.__tdiRunner({op, port,
# payload}) → {status, body} or {error}. Calls only http://127.0.0.1:<port>,
# with the pairing token from this browser's localStorage, so the token never
# leaves the laptop. op is one of info, pair, unpair, start, status, stop.
LOCAL_JS = """
if (!window.__tdiRunner) window.__tdiRunner = async ({op, port, payload}) => {
  const KEY = 'tdi_runner_token', base = 'http://127.0.0.1:' + port;
  if (op === 'unpair') { localStorage.removeItem(KEY); return {status: 0}; }
  if (op === 'pair') {
    const field = document.getElementById('rt-pair-code');
    const code = (field ? field.value : '').replace(/[^0-9a-fA-F]/g, '').toLowerCase();
    if (field) field.value = '';
    if (!/^[0-9a-f]{16}$/.test(code)) return {status: 0, error: 'bad code', badcode: true, origin: location.origin};
    localStorage.setItem(KEY, code);
  }
  const token = localStorage.getItem(KEY);
  const call = async (method, path, body) => {
    try {
      const r = await fetch(base + path, {method, mode: 'cors', credentials: 'omit', cache: 'no-store',
        headers: {...(token ? {Authorization: 'Bearer ' + token} : {}), ...(body ? {'Content-Type': 'application/json'} : {})},
        body: body ? JSON.stringify(body) : undefined, targetAddressSpace: 'loopback'});
      let data = {}; try { data = await r.json(); } catch (e) {}
      return {status: r.status, body: data, origin: location.origin};
    } catch (e) {
      return {status: 0, error: 'No runner answered on 127.0.0.1:' + port + '.', origin: location.origin};
    }
  };
  if (op === 'info' || op === 'pair') {
    const hello = await call('GET', '/v1/hello');
    if (hello.status !== 200) return hello;
    const aws = {aws_ok: hello.body?.aws_ok, aws_error: hello.body?.aws_error};
    if (!token) return {status: 0, unpaired: true, ...aws, origin: location.origin};
    const info = await call('GET', '/v1/info');
    if (info.status !== 200) return {...info, ...aws};
    if (info.status === 401 && op === 'pair') localStorage.removeItem(KEY);
    return info;
  }
  if (op === 'start') return call('POST', '/v1/runs', payload);
  if (op === 'files') return call('POST', '/v1/files', payload);
  if (op === 'find') return call('POST', '/v1/find', payload);
  if (op === 'apply') return call('POST', '/v1/apply', payload);
  if (op === 'undo') return call('POST', '/v1/undo', {});
  if (op === 'failure') {
    if (!/^[a-f0-9]{12}$/.test(payload.id || '')) return {status: 0, error: 'bad run id'};
    return call('GET', '/v1/runs/' + payload.id + '/failure?test=' + encodeURIComponent(payload.test || ''));
  }
  if (!/^[a-f0-9]{12}$/.test(payload.id || '')) return {status: 0, error: 'bad run id'};
  if (op === 'status') return call('GET', '/v1/runs/' + payload.id);
  if (op === 'stop') return call('POST', '/v1/runs/' + payload.id + '/stop');
  return {status: 0, error: 'unknown op'};
};
""".replace("\n", " ")


@dataclasses.dataclass
class TreeRow:
    key: str = ""
    kind: str = ""        # folder | file | test
    label: str = ""
    depth: int = 0
    state: str = "none"   # all | some | none: how much under it is picked
    count: int = 0        # tests under it
    picked: int = 0
    open: bool = False
    doc: str = ""
    labels: str = ""      # "smoke · p0"
    params: int = 1
    skip: bool = False
    changes: bool = False
    failed: bool = False


@dataclasses.dataclass
class ProjectCard:
    id: str = ""
    label: str = ""
    color: str = "gray"
    icon: str = "layers"
    tests: int = 0
    envs: str = ""


@dataclasses.dataclass
class TagChip:
    name: str = ""
    count: int = 0
    state: str = ""       # "" | inc | exc
    desc: str = ""


@dataclasses.dataclass
class ResultRow:
    id: str = ""
    name: str = ""
    where: str = ""
    status: str = ""
    color: str = "gray"
    duration: str = ""
    message: str = ""
    retried: bool = False
    trace: str = ""       # /trace-viewer/?trace=… for a failed UI test of a CI run, when one was kept
    video: str = ""       # /reports/runs/<id>/videos/<name>.webm


@dataclasses.dataclass
class RecentRun:
    run_id: int = 0
    title: str = ""
    sub: str = ""
    status: str = ""
    color: str = "gray"
    started: str = ""
    url: str = ""


@dataclasses.dataclass
class SavedSelection:
    name: str = ""
    summary: str = ""


def _name(test_id: str) -> str:
    return test_id.split("::", 1)[1].replace("::", ".") if "::" in test_id else test_id


def _where(test_id: str) -> str:
    return test_id.split("::", 1)[0].removeprefix("bot_tests/")


def _base_id(test_id: str) -> str:
    """A node id without its parameters, for a rerun of a case whose
    parameters the workflow wouldn't accept (quotes, spaces …)."""
    return test_id.split("[", 1)[0]


def _audit(email: str, action: str, ref: str, run_id: int | None, ok: bool, detail: str) -> None:
    try:
        db.record_action(email, action, gh.REPOS[0], tr.WORKFLOW, ref, run_id, ok, detail)
    except Exception:
        pass


class RunTestsState(rx.State):
    # ---- the index ----
    loaded: bool = False
    loading: bool = False
    error: str = ""
    index_note: str = ""
    allowed_projects: list[str] = []
    signed_in: bool = False
    _tests: list[dict] = []
    _markers: dict[str, str] = {}
    _tree: dict = {}

    # ---- step 1 ----
    project: str = ""
    env: str = "dev"
    branch: str = "main"
    branches: list[str] = ["main"]
    may_run: bool = False

    # ---- step 2 ----
    mode: str = "tree"
    search: str = ""
    expanded: list[str] = []
    selected: list[str] = []
    include: list[str] = []
    exclude: list[str] = []
    ask_text: str = ""
    ask_busy: bool = False
    ask_note: str = ""
    _failed_ids: list[str] = []

    # ---- step 3 ----
    where: str = "ci"
    visible: bool = False
    workers: str = "0"
    rerun: bool = False
    report: bool = True
    slack: bool = False
    ai: bool = True
    video: bool = True
    live_view: bool = True

    # ---- derived, kept current by _refresh ----
    rows: list[TreeRow] = []
    projects: list[ProjectCard] = []
    tags: list[TagChip] = []
    run_count: int = 0
    run_paths: list[str] = []
    expr: str = ""
    command: str = ""
    secret: str = ""
    env_options: list[str] = []
    selection_error: str = ""

    # ---- running ----
    run_busy: bool = False
    live_run_id: int = 0
    live_title: str = ""
    live_sub: str = ""
    live_url: str = ""
    live_status: str = ""
    live_color: str = "blue"
    live_detail: str = ""
    live_active: bool = False
    live_total: int = 0
    live_done: int = 0
    live_passed: int = 0
    live_failed: int = 0
    live_skipped: int = 0
    live_results: list[ResultRow] = []
    live_log: list[str] = []
    live_report: str = ""
    live_dashboard: str = ""
    live_failed_ids: list[str] = []
    stop_busy: bool = False
    # Live view: the run's newest browser screenshot (/reports/runs/<id>/live.jpg),
    # reloaded while it's fresh; and the trace/video of each failed UI test.
    live_view_on: bool = False
    live_view_test: str = ""
    live_view_url: str = ""
    live_view_tick: int = 0
    _artifacts: dict = {}
    _live_project: str = ""
    _live_env: str = ""
    _live_ref: str = ""
    _live_finished_at: float = 0.0
    _report_checks: int = 0
    _follow_busy: bool = False

    # ---- debugging on my laptop (scripts/portal/local_runner.py in the test repo) ----
    # The browser talks to the runner on 127.0.0.1 directly; this server never
    # can (it's in AWS). The pairing token stays in the browser (localStorage,
    # read by LOCAL_JS), so it never reaches the server. The server checks and
    # records each laptop run here, then hands the browser the checked request.
    local_port: str = rx.LocalStorage(str(LOCAL_PORT), name="tdi_runner_port", sync=True)
    local_status: str = "unknown"   # unknown | checking | absent | unpaired | ready | blocked
    local_note: str = ""
    local_branch: str = ""
    local_commit: str = ""
    local_dirty: bool = False
    local_confirm: list[str] = []
    # The runner's AWS session (step 2), as it checked it: "" until known.
    aws_state: str = ""        # "" | ok | bad
    aws_who: str = ""
    aws_error: str = ""
    inspector: bool = False
    slow_mo: str = "0"
    stop_first: bool = False
    show_output: bool = False
    live_local: bool = False
    _local_request: dict = {}

    # ---- side column ----
    recent: list[RecentRun] = []
    saved: list[SavedSelection] = []
    _saved: list[dict] = []
    _recent_rows: list[dict] = []
    save_name: str = ""
    save_busy: bool = False
    runs_this_week: int = 0
    failure_title: str = ""
    failure_sub: str = ""
    _failure: dict = {}
    failed_count: int = 0

    # ---- loading ----

    @rx.event(background=True)
    async def load(self):
        async with self:
            if self.loading:
                return
            self.loading = True
            user = await self.get_state(UserState)
            user.refresh_grants()
            self.signed_in = bool(user.email)
            allowed = [p for p in tr.SECRETS if user.can_see_team(team_for_project(p))]
            self.allowed_projects = allowed
            branch = self.branch
        loop = asyncio.get_running_loop()
        try:
            index = await loop.run_in_executor(None, lambda: tr.get_index("" if branch == "main" else branch))
            error = ""
        except tr.IndexUnavailable as e:
            index, error = None, str(e)
        async with self:
            self.loading = False
            self.error = error
            if index is not None:
                self._apply_index(index, branch)
            await self._update_may_run()
            self.loaded = True
            self.branches = self._known_branches()
        if allowed and index is not None:
            return [RunTestsState.load_side, RunTestsState.load_failures]

    def _apply_index(self, index: dict, branch: str):
        self._tests = [t for t in index["tests"] if t["project"] in self.allowed_projects]
        self._markers = index["markers"]
        when = datetime.fromtimestamp(index["generated_at"], timezone.utc).strftime("%b %d %H:%M UTC") if index["generated_at"] else ""
        commit = index["commit"][:7]
        self.index_note = {
            "local": "Tests read from your local checkout of the test repo.",
            "default": (f"No test list for {branch} yet, so showing main's tests. " if branch != "main" else "")
                       + f"Test list from {commit or 'main'}" + (f", {when}." if when else "."),
            "branch": f"Test list from {branch} ({commit})" + (f", {when}." if when else "."),
            "github": f"Test list read from GitHub ({branch} @ {commit}).",
        }.get(index["source"], "")
        projects = [p for p in self.allowed_projects if any(t["project"] == p for t in self._tests)]
        if self.project not in projects:
            self.project = projects[0] if projects else ""
        self._set_project(self.project, keep=True)

    def _known_branches(self) -> list[str]:
        """main, then the branches recent runs of the test repo used."""
        seen = ["main"]
        for r in gh._runs[:400]:
            b = r.get("branch") or ""
            if b and b not in seen and tr._BRANCH.fullmatch(b):
                seen.append(b)
            if len(seen) >= 15:
                break
        if self.branch not in seen:
            seen.append(self.branch)
        return seen

    @rx.event(background=True)
    async def load_side(self):
        """Recent runs (and this week's count) and saved selections."""
        async with self:
            email = (await self.get_state(UserState)).email
            allowed = set(self.allowed_projects)
        if not email:
            return
        loop = asyncio.get_running_loop()
        try:
            rows = await loop.run_in_executor(None, lambda: db.triggered_runs(email, db.RECENT_RUNS_MAX))
            presets = await loop.run_in_executor(None, lambda: db.presets(email, tr.WORKFLOW))
        except Exception:
            return
        rows = [r for r in rows if r["workflow"] == tr.WORKFLOW and r["inputs"].get("project") in allowed]
        week = time.time() - 7 * 86400
        now = time.time()
        recent = []
        for r in rows[:RECENT_LIMIT]:
            status, color = "Started", "gray"
            if r["run_id"] and now - r["started_at"] < 3 * 86400:
                try:
                    run = await loop.run_in_executor(None, lambda r=r: gh.run_status(r["repo"], r["run_id"]))
                except (gh.GitHubError, gh.NotConnected, httpx.HTTPError):
                    run = None
                if run:
                    status, color = (("Running", "blue") if run["status"] != "completed"
                                     else RUN_STATUS.get(run["conclusion"], (run["conclusion"].title(), "gray")))
            inputs = r["inputs"]
            n = len(inputs.get("tests", "").split())
            recent.append(RecentRun(
                run_id=int(r["run_id"] or 0),
                title=f"{_project_label(inputs.get('project', ''))} · {inputs.get('environment', '').upper()}",
                sub=f"{n} path{'s' if n != 1 else ''}" + (f" · -m {inputs['markers']}" if inputs.get("markers") else ""),
                status=status, color=color, started=m.ago(r["started_at"], now), url=r["url"]))
        async with self:
            self.recent = recent
            self._recent_rows = rows[:RECENT_LIMIT]
            self.runs_this_week = sum(1 for r in rows if r["started_at"] >= week)
            self._saved = [p for p in presets if p["inputs"].get("project") in allowed]
            self.saved = [SavedSelection(name=p["name"], summary=self._summarize(p)) for p in self._saved]

    @staticmethod
    def _summarize(p: dict) -> str:
        i = p["inputs"]
        n = len(i.get("tests", "").split())
        return (f"{_project_label(i.get('project', ''))} · {i.get('environment', '').upper()} · "
                f"{n} path{'s' if n != 1 else ''}" + (f" · -m {i['markers']}" if i.get("markers") else ""))

    @rx.event(background=True)
    async def load_failures(self):
        """The newest failing report per project and env in the last day, for
        the "Rerun the failures" quick start and the failed badges."""
        async with self:
            allowed = set(self.allowed_projects)
            tests = list(self._tests)
        since = (datetime.now(timezone.utc) - timedelta(hours=FAILURE_WINDOW_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
        try:
            reports, _ = await asyncio.get_running_loop().run_in_executor(None, lambda: s3_reports.get_reports(since))
        except Exception:
            return
        failures = tr.recent_failures(reports, tests, allowed, since)
        async with self:
            self._failed_ids = [i for f in failures for i in f["ids"]]
            self.failed_count = len(set(self._failed_ids))
            if failures:
                f = failures[0]
                self._failure = f
                n = len(f["ids"])
                self.failure_title = "Rerun the latest failures"
                self.failure_sub = f"{n} test{'s' if n != 1 else ''} · {_project_label(f['project'])} · {f['env'].upper()}"
            else:
                self._failure = {}
                self.failure_title = "No failures in the last day"
                self.failure_sub = "Nothing to rerun"
            self._refresh()

    # ---- step 1 ----

    def _set_project(self, project: str, keep: bool = False):
        self.project = project
        self._tree = tr.build_tree(self._tests, project) if project else {}
        if not keep:
            self.selected, self.include, self.exclude, self.search, self.ask_note = [], [], [], "", ""
            self.expanded = []
        root = f"bot_tests/{project}/"
        if not self.expanded and root in self._tree:
            self.expanded = [root]
        options = tr.env_options(project)
        if self.env not in options:
            self.env = options[0] if options else ""
        self._refresh()

    @rx.event
    async def pick_project(self, project: str):
        if project not in self.allowed_projects or project == self.project:
            return
        self._set_project(project)
        await self._update_may_run()

    async def _update_may_run(self):
        user = await self.get_state(UserState)
        self.may_run = bool(self.project) and user.can_trigger_team(team_for_project(self.project))

    @rx.event
    def set_env(self, env: str | list[str]):
        env = env[0] if isinstance(env, list) else env
        if env in tr.env_options(self.project):
            self.env = env
            self._refresh()

    @rx.event
    def set_branch(self, branch: str):
        if tr._BRANCH.fullmatch(branch or "") and branch != self.branch:
            self.branch = branch
            self.loaded = False
            return RunTestsState.load

    # ---- step 2 ----

    @rx.event
    def set_mode(self, mode: str | list[str]):
        mode = mode[0] if isinstance(mode, list) else mode
        if mode in ("tree", "tag", "ask"):
            self.mode = mode

    @rx.event
    def set_search(self, value: str):
        self.search = value[:100]
        self._refresh()

    @rx.event
    def toggle_open(self, key: str):
        if key in self._tree:
            self.expanded = [k for k in self.expanded if k != key] if key in self.expanded else [*self.expanded, key]
            self._refresh()

    @rx.event
    def expand_all(self):
        self.expanded = [k for k, n in self._tree.items() if n.kind != "test"]
        self._refresh()

    @rx.event
    def collapse_all(self):
        root = f"bot_tests/{self.project}/"
        self.expanded = [root] if root in self._tree else []
        self._refresh()

    @rx.event
    def toggle(self, key: str):
        node = self._tree.get(key)
        if node is None:
            return
        picked = set(self.selected)
        if all(t in picked for t in node.tests):
            picked -= set(node.tests)
        else:
            picked |= set(node.tests)
        self.selected = [t["id"] for t in self._tests if t["id"] in picked]
        self._refresh()

    @rx.event
    def clear(self):
        self.selected, self.include, self.exclude, self.ask_note = [], [], [], ""
        self._refresh()

    @rx.event
    def cycle_tag(self, name: str):
        """Once to include, twice to leave out, three times to drop."""
        if name not in self._markers:
            return
        if name in self.include:
            self.include = [x for x in self.include if x != name]
            self.exclude = [*self.exclude, name]
        elif name in self.exclude:
            self.exclude = [x for x in self.exclude if x != name]
        else:
            self.include = [*self.include, name]
        self._refresh()

    @rx.event
    def set_ask_text(self, value: str):
        self.ask_text = value[:tr.MAX_ASK]

    @rx.event(background=True)
    async def ask(self):
        """The AI ticks the tests matching a description. Counts against the
        same daily AI allowance as the Onboarding troubleshooter."""
        async with self:
            if self.ask_busy:
                return
            question = self.ask_text.strip()
            if len(question) < 3:
                return rx.toast.error("Say what you want to test.")
            user = await self.get_state(UserState)
            user.refresh_grants()
            email = user.email
            limit = (db.AI_LIMITS["admin"] if user.is_admin else db.AI_LIMITS["user"] if user._team_keys
                     else db.AI_LIMITS["new"]) if email else 0
            tests = [t for t in self._tests if t["project"] == self.project]
            if not email or not tests:
                return
            self.ask_busy, self.ask_note = True, ""
        loop = asyncio.get_running_loop()
        reservation = None
        try:
            try:
                reservation = await loop.run_in_executor(None, lambda: db.reserve_ai_question(email, limit))
            except db.AiLimitReached as e:
                return rx.toast.error(f"You've used today's {e.limit} AI questions. They reset at midnight UTC.")
            try:
                answer = await loop.run_in_executor(None, lambda: tr.pick_tests(question, tests))
            except Exception:
                await loop.run_in_executor(None, lambda: db.release_ai_question(reservation))
                return rx.toast.error("The AI couldn't pick tests just now. Try again, or browse the tree.")
            async with self:
                if not answer["ids"]:
                    self.ask_note = answer["note"] or "No tests match that."
                    return
                self.selected = [t["id"] for t in self._tests if t["id"] in set(answer["ids"])]
                # Open the folders and files of what was picked, so it can be checked.
                opened = set(self.expanded)
                for i in self.selected:
                    node = self._tree.get(i)
                    while node is not None and node.parent:
                        opened.add(node.parent)
                        node = self._tree.get(node.parent)
                self.expanded = [k for k in self._tree if k in opened]
                self.ask_note = answer["note"]
                self.mode = "tree"
                self._refresh()
                n = len(self.selected)
            return rx.toast.success(f"Picked {n} test{'s' if n != 1 else ''}. Check them in the tree, then run.")
        finally:
            async with self:
                self.ask_busy = False

    # ---- quick starts ----

    @rx.event
    async def quick_failures(self):
        f = self._failure
        if not f or f["project"] not in self.allowed_projects:
            return rx.toast.info("No failures to rerun in the last day.")
        if f["project"] != self.project:
            self._set_project(f["project"])
        self.env = f["env"] if f["env"] in tr.env_options(f["project"]) else self.env
        self.selected = [t["id"] for t in self._tests if t["id"] in set(f["ids"])]
        self.include, self.exclude, self.mode = [], [], "tree"
        self.expand_to_selected()
        self._refresh()
        await self._update_may_run()
        return rx.scroll_to("rt-step-2")

    @rx.event
    def quick_smoke(self):
        label = next((x for x in ("smoke", "p0") if any(x in t["markers"] for t in self._tests if t["project"] == self.project)), "")
        if not label:
            return rx.toast.info("This project has no tests labelled smoke yet.")
        self.selected, self.include, self.exclude, self.mode = [], [label], [], "tag"
        self._refresh()
        return rx.scroll_to("rt-step-2")

    def expand_to_selected(self):
        opened = set(self.expanded)
        for i in self.selected:
            node = self._tree.get(i)
            while node is not None and node.parent:
                opened.add(node.parent)
                node = self._tree.get(node.parent)
        self.expanded = [k for k in self._tree if k in opened]

    # ---- step 3 ----

    @rx.event
    def set_where(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in ("ci", "laptop"):
            self.where = value
            if value == "laptop":
                return RunTestsState.check_local

    @rx.event
    def set_visible(self, value: str | list[str]):
        self.visible = (value[0] if isinstance(value, list) else value) == "visible"
        self._refresh()

    @rx.event
    def set_workers(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in tr.WORKER_CHOICES:
            self.workers = value
            self._refresh()

    @rx.event
    def set_retry(self, value: str | list[str]):
        self.rerun = (value[0] if isinstance(value, list) else value) == "rerun"

    @rx.event
    def set_option(self, name: str, value: bool):
        if name in ("report", "slack", "ai", "video", "live_view"):
            setattr(self, name, bool(value))

    # ---- what's shown ----

    def _picked_ids(self) -> list[str]:
        """The tests the run would run, after the labels (and PROD's rule)."""
        expr = tr.effective_expr(tr.marker_expr(self.include, self.exclude), self.env)
        pool = set(self.selected)
        tests = [t for t in self._tests if t["project"] == self.project and (t["id"] in pool or not pool)]
        if not pool and not (self.include or self.exclude):
            return []
        return [t["id"] for t in tests if tr.matches(expr, t["markers"])]

    def _refresh(self):
        tree, root = self._tree, f"bot_tests/{self.project}/"
        picked = set(self.selected)
        failed = set(self._failed_ids)
        by_id = {t["id"]: t for t in self._tests}
        rows = []
        needle = self.search.strip().lower()
        if root in tree:
            if needle:
                hits = {k for k, n in tree.items() if n.kind == "test"
                        and (needle in k.lower() or needle in by_id[k]["doc"].lower()
                             or any(needle == x for x in by_id[k]["markers"]))}
                show = set(hits)
                for k in hits:
                    node = tree[k]
                    while node.parent:
                        show.add(node.parent)
                        node = tree[node.parent]
            open_ = set(self.expanded)

            def walk(key: str):
                for c in tree[key].children:
                    n = tree[c]
                    if needle and c not in show:
                        continue
                    count = len(n.tests)
                    have = sum(1 for t in n.tests if t in picked)
                    t = by_id.get(c, {})
                    rows.append(TreeRow(
                        key=c, kind=n.kind, label=n.label, depth=n.depth, count=count, picked=have,
                        state="all" if have and have == count else "some" if have else "none",
                        open=bool(needle) or c in open_, doc=t.get("doc", ""),
                        labels=" · ".join(t.get("markers", [])[:4]), params=t.get("params", 1), skip=t.get("skip", False),
                        changes=tr.CHANGES_DATA in t.get("markers", []),
                        failed=any(i in failed for i in n.tests)))
                    if n.kind != "test" and (needle or c in open_):
                        walk(c)

            walk(root)
        self.rows = rows
        mine = [t for t in self._tests if t["project"] == self.project]
        counts: dict[str, int] = {}
        for t in mine:
            for x in t["markers"]:
                counts[x] = counts.get(x, 0) + 1
        self.tags = [TagChip(name=x, count=counts[x], desc=self._markers.get(x, ""),
                             state="inc" if x in self.include else "exc" if x in self.exclude else "")
                     for x in sorted(counts, key=lambda x: (-counts[x], x)) if x in self._markers]
        self.projects = [
            ProjectCard(id=p, label=_project_label(p), color=PROJECT_STYLE.get(p, ("gray", ""))[0],
                        icon=PROJECT_STYLE.get(p, ("", "layers"))[1],
                        tests=sum(1 for t in self._tests if t["project"] == p),
                        envs=" · ".join(ENV_LABELS[e] for e in tr.env_options(p)))
            for p in self.allowed_projects if any(t["project"] == p for t in self._tests)
        ]
        self.env_options = tr.env_options(self.project)
        self.secret = tr.SECRETS.get(self.project, {}).get(self.env, "")
        self.expr = tr.marker_expr(self.include, self.exclude)
        ids = self._picked_ids()
        self.run_count = len(ids)
        if picked:
            self.run_paths = tr.paths_for(picked, tree, root) if root in tree else []
        elif self.expr and root in tree:
            # Labels only: the project's folder runs them all, except files
            # pytest collects only by path (smoke_*.py), which paths_for keeps
            # explicit. Every test is passed here, the -m expression does the
            # picking, so this collapses to the folder plus those files.
            self.run_paths = tr.paths_for(set(tree[root].tests), tree, root)
        else:
            self.run_paths = []
        try:
            tr.check_selection(self.project, self.env, self.run_paths, self.expr, set(self._markers))
            self.selection_error = "" if self.run_count else ("No test matches these labels." if self.run_paths else "")
        except tr.SelectionError as e:
            self.selection_error = str(e) if self.run_paths else ""
        self.command = tr.command(self.project, self.env, self.run_paths, self.expr, self.workers, self.visible) if self.project else ""

    @rx.var
    def total_tests(self) -> int:
        return sum(p.tests for p in self.projects)

    @rx.var
    def summary(self) -> str:
        if not self.run_count:
            return "Pick some tests"
        n = self.run_count
        return f"{n} test{'s' if n != 1 else ''} · {_project_label(self.project)} · {ENV_LABELS.get(self.env, '')}"

    @rx.var
    def summary_sub(self) -> str:
        if not self.run_count:
            return ""
        paths = len(self.run_paths)
        return (f"branch {self.branch} · {paths} path{'s' if paths != 1 else ''}"
                + (f" · -m \"{self.expr}\"" if self.expr else "")
                + (" · rerun failures once" if self.rerun else "")
                + (f" · {self.workers} in parallel" if self.workers != "0" else ""))

    @rx.var
    def safety(self) -> str:
        if self.env == "prod":
            return ("PROD runs read-only checks only: tests labelled changes_data are left out "
                    "(the run adds -m \"not changes_data\"), and the workflow checks it again.")
        if self.env == "uat":
            return "UAT is shared with other teams. Tests that change data clean up after themselves; check the report for any that didn't."
        return "DEV is safe to experiment on. Runs use the project's stored test user; you never see its password."

    @rx.var
    def can_start(self) -> bool:
        return (self.run_count > 0 and self.selection_error == "" and self.may_run
                and not self.run_busy and not self.live_active)

    @rx.var
    def report_pending(self) -> bool:
        """A CI run that has ended but whose Dashboard report isn't found yet:
        keep looking (REPORT_CHECKS times), as the report uploads at the end."""
        return (not self.live_local and self.live_run_id > 0 and not self.live_active and self.live_report == ""
                and self._report_checks < REPORT_CHECKS and self.report_follow)

    report_follow: bool = False

    @rx.var
    def can_start_local(self) -> bool:
        return (self.run_count > 0 and self.selection_error == "" and self.may_run and self.local_status == "ready"
                and not self.run_busy and not self.live_active)

    @rx.var
    def live_percent(self) -> int:
        if not self.live_total:
            return 0 if self.live_active else 100
        return min(100, round(100 * self.live_done / self.live_total))

    # ---- running ----

    @rx.event(background=True)
    async def start_run(self, ids: list[str] | None = None):
        """Start run-selected-tests.yml with the selection (or `ids`, for
        "Rerun the failed ones"). Authorised here, against current grants."""
        async with self:
            if self.run_busy or self.live_active:
                return
            user = await self.get_state(UserState)
            # Current grants, not the ones read at page load.
            user.refresh_grants()
            project, env, ref = self.project, self.env, self.branch or "main"
            if not user.can(Permission.TRIGGER_JOB):
                return rx.toast.error("You don't have permission to start runs (Trigger jobs). Ask a portal admin.")
            team = team_for_project(project)
            if project not in self.allowed_projects or not user.can_see_team(team) or not user.can_trigger_team(team):
                return rx.toast.error(f"Only the {team.label} team (or an admin) can run these tests.")
            if ids:
                root = f"bot_tests/{project}/"
                wanted = [i if tr._NODE.fullmatch(i) else _base_id(i) for i in ids]
                paths, expr = list(dict.fromkeys(wanted)), ""
                count = len(paths)
                if root not in self._tree:
                    return
            else:
                paths, expr, count = list(self.run_paths), self.expr, self.run_count
            if not count:
                return rx.toast.error("Pick at least one test.")
            try:
                expr = tr.check_selection(project, env, paths, expr, set(self._markers))
            except tr.SelectionError as e:
                return rx.toast.error(str(e))
            email = user.email
            inputs = tr.dispatch_inputs(project, env, paths, expr, workers=self.workers, rerun=self.rerun,
                                        video=self.video, live=self.live_view, report=self.report, ai=self.ai,
                                        slack=self.slack, requested_by=email)
            self.run_busy = True
        loop = asyncio.get_running_loop()
        try:
            try:
                reservation = await loop.run_in_executor(None, lambda: db.reserve_run(email, gh.REPOS[0], tr.WORKFLOW, ref, inputs))
            except db.RunLimitReached as e:
                return rx.toast.error(f"You've started {e.count} runs in the last hour (limit {db.RUNS_PER_HOUR}). Try again later.")
            except Exception:
                return rx.toast.error("The portal's database isn't reachable, so the run wasn't started. Try again shortly.")
            run_id, url, error = None, "", ""
            try:
                started = await loop.run_in_executor(None, lambda: gh.dispatch_run(gh.REPOS[0], tr.WORKFLOW, ref, inputs))
                run_id, url = started["run_id"], started["url"]
            except (gh.DispatchError, gh.GitHubError, gh.NotConnected) as e:
                error = str(e) or "GitHub isn't connected."
            except httpx.HTTPError as e:
                error = f"Couldn't reach GitHub: {type(e).__name__}"
            try:
                if error:
                    await loop.run_in_executor(None, lambda: db.release_run(reservation))
                else:
                    await loop.run_in_executor(None, lambda: db.finish_run(reservation, run_id, url))
            except Exception:
                pass
            detail = error or f"{project} · {env} · {len(paths)} path(s)" + (f" · -m {expr}" if expr else "")
            await loop.run_in_executor(None, lambda: _audit(email, "start", ref, run_id, not error, detail))
            if error:
                return rx.toast.error(error, duration=8000)
            async with self:
                self._open_live(run_id or 0, url, project, env, ref, count)
            return [rx.toast.success("Run started. Following it below.", duration=4000),
                    rx.scroll_to("rt-live"), RunTestsState.load_side]
        finally:
            async with self:
                self.run_busy = False

    def _open_live(self, run_id: int, url: str, project: str, env: str, ref: str, total: int):
        self.live_run_id, self.live_url = run_id, url
        self._live_project, self._live_env, self._live_ref = project, env, ref
        self.live_title = f"{_project_label(project)} on {ENV_LABELS.get(env, env.upper())}"
        self.live_sub = f"branch {ref}" + (f" · run #{run_id}" if run_id else "")
        self.live_status, self.live_color, self.live_detail = "Queued", "blue", "Waiting for a runner…"
        self.live_active = True
        self.live_total, self.live_done, self.live_passed, self.live_failed, self.live_skipped = total, 0, 0, 0, 0
        self.live_results, self.live_log, self.live_failed_ids = [], [], []
        self.live_report, self.live_report_path, self.live_local = "", "", False
        self.live_view_on, self.live_view_test, self.live_view_url, self._artifacts = False, "", "", {}
        self._live_run, self.report_follow = {}, False
        self.live_dashboard = f"/dashboard?project={project}&env={env}"
        self._live_finished_at, self._report_checks = 0.0, 0

    @rx.event
    def open_recent(self, run_id: int):
        """Follow one of the recent runs in the live card."""
        row = next((r for r in self._recent_rows if r["run_id"] == run_id), None) if run_id else None
        if row is None or self.live_active and self.live_run_id != run_id:
            return
        inputs = row["inputs"]
        if inputs.get("project") not in self.allowed_projects:
            return rx.toast.error("You no longer have access to this project.")
        self._open_live(run_id, row["url"], inputs["project"], inputs.get("environment", ""), row["ref"], 0)
        return [RunTestsState.follow, rx.scroll_to("rt-live")]

    @rx.event(background=True)
    async def follow(self):
        """One look at the live run: GitHub's status and the plugin's results."""
        async with self:
            if self._follow_busy or not self.live_run_id:
                return
            if not self.live_active and (self.live_report or self._report_checks >= REPORT_CHECKS):
                return
            user = await self.get_state(UserState)
            user.refresh_grants()
            if not user.can_see_team(team_for_project(self._live_project)):
                self.live_active = False
                self.live_detail = "You no longer have access to this project."
                return
            run_id, project, env, active = self.live_run_id, self._live_project, self._live_env, self.live_active
            self._follow_busy = True
        loop = asyncio.get_running_loop()
        try:
            run, progress, step, live = None, None, "", None
            if not active:
                async with self:
                    run = dict(self._live_run) or None  # the finished run, as last read
            if active:
                try:
                    run = await loop.run_in_executor(None, lambda: gh.run_status(gh.REPOS[0], run_id))
                except (gh.GitHubError, gh.NotConnected, httpx.HTTPError):
                    run = None
                progress = await loop.run_in_executor(None, lambda: tr.read_progress(run_id))
                live = await loop.run_in_executor(None, lambda: tr.live_meta(run_id))
                if run and run["status"] != "completed" and (progress is None or progress["state"] == "collecting"):
                    try:
                        step = (await loop.run_in_executor(None, lambda: gh.run_progress(gh.REPOS[0], run_id)))["current"]
                    except (gh.GitHubError, httpx.HTTPError):
                        step = ""
            # Traces and videos are written as tests fail; the list is re-read
            # while the run goes on and once after it ends.
            artifacts = await loop.run_in_executor(None, lambda: tr.read_artifacts(run_id))
            report = ""
            async with self:
                finished_at = self._live_finished_at
                checks = self._report_checks
            if not active or (run and run["status"] == "completed"):
                report = await self._find_report(loop, run, project, env, finished_at, checks)
            async with self:
                if self.live_run_id != run_id:
                    return
                if artifacts:
                    self._artifacts = artifacts
                if progress is not None:
                    self._apply_progress(progress)
                elif artifacts:
                    self._link_artifacts()
                self.live_view_on = live is not None
                if live is not None:
                    self.live_view_test = _name(live.get("test", ""))
                    self.live_view_url = live.get("url", "")[:300]
                    self.live_view_tick += 1
                if run is not None:
                    if run["status"] != "completed":
                        queued = run["status"] in ("queued", "requested", "waiting", "pending")
                        self.live_status, self.live_color = ("Queued" if queued else "Running"), "blue"
                        if step and (progress is None or progress["state"] == "collecting"):
                            self.live_detail = "Now: " + step
                        elif progress is not None and progress["current"]:
                            self.live_detail = "Running " + ", ".join(_name(c) for c in progress["current"][:2])
                        elif queued:
                            self.live_detail = "Waiting for a runner…"
                    else:
                        self.live_status, self.live_color = RUN_STATUS.get(run["conclusion"], (run["conclusion"].title(), "gray"))
                        if run["conclusion"] == "failure" and not self.live_failed and self.live_done == 0:
                            self.live_detail = "The run failed before any test finished. Open it on GitHub for the log."
                        else:
                            self.live_detail = f"Finished in {format_duration(run['duration_s'])}" if run.get("duration_s") else "Finished"
                        self.live_active = False
                        self.live_view_on = False
                        self._live_run, self.report_follow = dict(run), True
                        self._live_finished_at = run.get("finished_at") or time.time()
                        self.live_url = run.get("url") or self.live_url
                if not self.live_active and not report:
                    self._report_checks += 1
                if report:
                    self.live_report = report
                if report or self._report_checks >= REPORT_CHECKS:
                    self.report_follow = False
        finally:
            async with self:
                self._follow_busy = False

    def _mark_stopped(self):
        """A test cut off by Stop shows its browser closing as an error: it
        didn't fail, so it's shown as Stopped and isn't offered for a fix."""
        cut = ("TargetClosedError", "has been closed", "KeyboardInterrupt")
        self.live_results = [dataclasses.replace(r, status="Stopped", color="gray", message="Stopped before it finished.")
                             if r.color == "red" and (any(c in r.message for c in cut) or not r.message) else r
                             for r in self.live_results]
        self.live_failed = sum(1 for r in self.live_results if r.color == "red")
        self.live_failed_ids = [r.id for r in self.live_results if r.color == "red"]

    def _link_artifacts(self):
        """Trace and video links on the failed rows, from the run's artifacts.json."""
        if not self._artifacts or self.live_local:
            return
        base = f"/reports/runs/{self.live_run_id}/"
        rows = []
        for r in self.live_results:
            files = self._artifacts.get(r.id, {})
            trace = files.get("trace", "").rsplit("/", 1)[-1]
            video = files.get("video", "").rsplit("/", 1)[-1]
            rows.append(dataclasses.replace(
                r, trace="/trace-viewer/?trace=" + quote(f"{base}trace-file/{trace}", safe="") if trace else "",
                video=f"{base}videos/{video}" if video else ""))
        self.live_results = rows

    async def _find_report(self, loop, run, project: str, env: str, finished_at: float, checks: int) -> str:
        """The run's report on the Dashboard, matched by project, env, the
        portal_run folder and time."""
        if checks >= REPORT_CHECKS:
            return ""
        try:
            reports, _ = await loop.run_in_executor(None, lambda: s3_reports.get_reports("~", force=checks > 0))
        except Exception:
            return ""
        if run is None:
            return ""
        matched = [r for r in m.reports_for_run({**run, "project": project}, reports)
                   if r.get("env") == env and r.get("test") == "portal_run"]
        return matched[0]["link"] if matched else ""

    def _apply_progress(self, p: dict):
        results = p["results"]
        final = {r["id"]: r for r in results}
        rows, log = [], []
        for r in results:
            status, color = OUTCOME.get(r["outcome"], (r["outcome"].title(), "gray"))
            rows.append(ResultRow(id=r["id"], name=_name(r["id"]), where=_where(r["id"]), status=status, color=color,
                                  duration=format_duration(r["duration_s"]), message=r["message"], retried=r["attempt"] > 1))
            log.append(f"{r['outcome'].upper():8} {r['id']}" + (f"  ({format_duration(r['duration_s'])})" if r["duration_s"] else "")
                       + (f"\n         {r['message']}" if r["message"] and r["outcome"] in ("failed", "error") else ""))
        for c in p["current"]:
            log.append(f"RUNNING  {c}")
        # Failed first, then by name, so problems are at the top.
        rows.sort(key=lambda r: (r.color != "red", r.color != "gray", r.name))
        self.live_results = rows
        self._link_artifacts()
        self.live_log = log[-LOG_LINES:]
        self.live_total = max(p["total"], len(final)) or self.live_total
        self.live_done = len(final)
        self.live_passed = sum(1 for r in final.values() if r["outcome"] == "passed")
        self.live_failed = sum(1 for r in final.values() if r["outcome"] in ("failed", "error"))
        self.live_skipped = sum(1 for r in final.values() if r["outcome"] == "skipped")
        self.live_failed_ids = [i for i, r in final.items() if r["outcome"] in ("failed", "error")]

    @rx.event(background=True)
    async def stop(self):
        async with self:
            if self.stop_busy or not self.live_run_id:
                return
            if not self.live_active:
                return rx.toast.info("This run has already finished.")
            user = await self.get_state(UserState)
            user.refresh_grants()
            if not user.can_trigger_team(team_for_project(self._live_project)):
                return rx.toast.error("You no longer have permission to change runs of this project.")
            run_id, ref, email = self.live_run_id, self._live_ref, user.email
            self.stop_busy = True
        loop = asyncio.get_running_loop()
        try:
            try:
                await loop.run_in_executor(None, lambda: gh.cancel_run(gh.REPOS[0], run_id))
            except (gh.DispatchError, gh.GitHubError, httpx.HTTPError) as e:
                msg = str(e) if not isinstance(e, httpx.HTTPError) else f"Couldn't reach GitHub: {type(e).__name__}"
                await loop.run_in_executor(None, lambda: _audit(email, "cancel", ref, run_id, False, msg))
                return rx.toast.error(msg)
            await loop.run_in_executor(None, lambda: _audit(email, "cancel", ref, run_id, True, ""))
            async with self:
                self.live_detail = "Stopping… (GitHub takes a few seconds to cancel a run)"
            return [rx.toast.info("Stopping the run.", duration=3000), RunTestsState.follow]
        finally:
            async with self:
                self.stop_busy = False

    @rx.event
    def rerun_failed(self):
        if not self.live_failed_ids or self.live_active:
            return
        if self.live_local:
            self.where = "laptop"
        if self._live_project != self.project:
            self._set_project(self._live_project)
        if self._live_env in tr.env_options(self.project):
            self.env = self._live_env
        if not self.live_local and self._live_ref and tr._BRANCH.fullmatch(self._live_ref):
            # The same source as the run being rerun, whatever the picker shows now.
            self.branch = self._live_ref
        self.selected = [t["id"] for t in self._tests if t["id"] in set(self.live_failed_ids)
                         or t["id"] in {_base_id(i) for i in self.live_failed_ids}]
        self.include, self.exclude = [], []
        self._refresh()
        if self.live_local:
            return RunTestsState.start_local(list(self.live_failed_ids), self._live_project, self._live_env)
        return RunTestsState.start_run(list(self.live_failed_ids))

    # ---- debugging on my laptop ----

    def _local(self, op: str, payload: dict | None = None, callback=None):
        """Ask the browser to call the laptop runner (LOCAL_JS); its answer
        comes back to `callback` as {"ok", "status", "body"}."""
        args = json.dumps({"op": op, "port": self._port(), "payload": payload or {}})
        return rx.call_function(Var(_js_expr=f"(() => {{ {LOCAL_JS} return window.__tdiRunner({args}); }})"), callback=callback)

    def _port(self) -> int:
        try:
            port = int(self.local_port)
        except ValueError:
            return LOCAL_PORT
        return port if 1024 <= port <= 65535 else LOCAL_PORT

    @rx.event
    def check_local(self):
        self.local_status, self.local_note = "checking", ""
        return self._local("info", callback=RunTestsState.got_info)

    def _apply_aws(self, answer: dict, body: dict):
        """Step 2's state: the paired runner reports who is signed in (/v1/info);
        before pairing it only says yes or no (/v1/hello)."""
        aws = body.get("aws") if isinstance(body.get("aws"), dict) else None
        if aws is not None:
            ok, who, error = aws.get("ok") is True, str(aws.get("who", "")), str(aws.get("error", ""))
            role = str(aws.get("role", ""))
            who = f"{who} ({role})" if who and role else who
        elif isinstance(answer, dict) and "aws_ok" in answer and answer.get("aws_ok") is not None:
            ok, who, error = answer.get("aws_ok") is True, "", str(answer.get("aws_error") or "")
        else:
            return
        self.aws_state, self.aws_who, self.aws_error = ("ok" if ok else "bad"), who[:200], error[:300]

    @rx.var
    def runner_command(self) -> str:
        port = f" --port {self._port()}" if self._port() != LOCAL_PORT else ""
        # The live portal is the runner's default; any other one has to be allowed.
        allow = f" --allow-origin {self.portal_origin}" if self.portal_origin and self.portal_origin != DEFAULT_PORTAL else ""
        return RUNNER_COMMAND + port + allow

    portal_origin: str = ""

    @rx.event
    def got_info(self, answer: dict):
        origin = str(answer.get("origin", "")) if isinstance(answer, dict) else ""
        if re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?", origin):
            self.portal_origin = origin
        status = answer.get("status") if isinstance(answer, dict) else None
        body = answer.get("body") if isinstance(answer, dict) and isinstance(answer.get("body"), dict) else {}
        self._apply_aws(answer, body)
        if status == 200:
            self.local_status = "ready"
            self.local_branch = str(body.get("branch", ""))[:100]
            self.local_commit = str(body.get("commit", ""))[:12]
            self.local_dirty = body.get("dirty") is True
            self.local_confirm = [e for e in body.get("confirm_envs", []) if e in tr.ENVS] if isinstance(body.get("confirm_envs"), list) else []
            self.local_note = ""
        elif answer.get("badcode"):
            self.local_status = "unpaired"
            return rx.toast.error("The pairing code is the 16 letters and digits the runner printed, e.g. c994-1bf0-4048-aa3f.")
        elif status in (401, 404) or answer.get("unpaired"):
            self.local_status = "unpaired"
            if status == 401:
                return rx.toast.error("That pairing code didn't match. Check the runner's terminal (a restart makes a new code).")
        elif status == 403:
            self.local_status = "blocked"
            self.local_note = ("The runner doesn't allow this portal. Start it with "
                               "--allow-origin " + str(answer.get("origin", "<this portal's address>"))[:200] + ".")
        else:
            self.local_status = "absent"
            self.local_note = str(answer.get("error", ""))[:200] if isinstance(answer, dict) else ""

    @rx.event
    def set_local_port(self, value: str):
        self.local_port = re.sub(r"[^0-9]", "", value)[:5]

    @rx.event
    def pair(self):
        """The code is read from the field in the browser and kept there
        (LOCAL_JS): it never reaches this server."""
        # Status stays as it is until the answer: "checking" would unmount the
        # field before the browser reads the code from it.
        args = json.dumps({"op": "pair", "port": self._port(), "payload": {}})
        return rx.call_function(Var(_js_expr=f"(() => {{ {LOCAL_JS} return window.__tdiRunner({args}); }})"),
                                callback=RunTestsState.got_info)

    @rx.event
    def unpair(self):
        self.local_status = "unpaired"
        return self._local("unpair")

    @rx.event
    def set_inspector(self, value: bool):
        self.inspector = bool(value)
        if self.inspector:
            self.workers = "0"
        self._refresh()

    @rx.event
    def set_slow_mo(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in SLOW_MO:
            self.slow_mo = value

    @rx.event
    def set_debug_option(self, name: str, value: bool):
        if name in ("stop_first", "show_output"):
            setattr(self, name, bool(value))

    def _full_id(self, test_id: str) -> str:
        """A node id from the repo root. Results from older runners, for suites
        with their own pytest.ini, are relative to that suite's folder."""
        if test_id.startswith("bot_tests/"):
            return test_id
        path, _, rest = test_id.partition("::")
        hits = [t["file"] for t in self._tests if t["project"] == self._live_project and t["file"].endswith("/" + path)]
        return f"{hits[0]}::{rest}" if len(hits) == 1 and rest else test_id

    @rx.event
    async def start_local(self, ids: list[str] | None = None, project: str = "", env: str = ""):
        """Check a laptop run like a CI one (same permission, same selection
        rules), record it, then have the browser send it to the runner. The
        runner checks it again before it runs anything. A rerun from the Fix
        dialog passes the failure's own project and environment, so it never
        follows what the pickers show now."""
        if self.live_active or self.run_busy:
            return
        if self.local_status != "ready":
            return rx.toast.error("Pair the runner on your laptop first.")
        if self.aws_state == "bad":
            return [rx.toast.error(self.aws_error or "The runner isn't signed in to AWS.", duration=9000), RunTestsState.check_local]
        user = await self.get_state(UserState)
        user.refresh_grants()
        project, env = (project or self.project), (env or self.env)
        if env not in tr.env_options(project):
            return rx.toast.error(f"There's no {env.upper()} test user for this project, so it can't run there.")
        team = team_for_project(project)
        if not user.can(Permission.TRIGGER_JOB):
            return rx.toast.error("You don't have permission to start runs (Trigger jobs). Ask a portal admin.")
        if project not in self.allowed_projects or not user.can_see_team(team) or not user.can_trigger_team(team):
            return rx.toast.error(f"Only the {team.label} team (or an admin) can run these tests.")
        if ids:
            ids = [self._full_id(i) for i in ids]
            paths, expr, count = list(dict.fromkeys(i if tr._NODE.fullmatch(i) else _base_id(i) for i in ids)), "", len(ids)
        else:
            paths, expr, count = list(self.run_paths), self.expr, self.run_count
        if not count:
            return rx.toast.error("Pick at least one test.")
        try:
            expr = tr.check_selection(project, env, paths, expr, set(self._markers))
        except tr.SelectionError as e:
            return rx.toast.error(str(e))
        request = {
            "project": project, "environment": env, "tests": " ".join(paths), "markers": expr,
            "workers": "0" if self.inspector else self.workers, "headed": self.visible or self.inspector,
            "inspector": self.inspector, "slow_mo": int(self.slow_mo), "stop_first": self.stop_first,
            "show_output": self.show_output, "requested_by": user.email,
        }
        detail = (f"laptop · {project} · {env} · {len(paths)} path(s)" + (f" · -m {expr}" if expr else "")
                  + f" · {self.local_branch}@{self.local_commit}" + (" (uncommitted)" if self.local_dirty else ""))
        email, ref = user.email, self.local_branch or "local"
        loop = asyncio.get_running_loop()
        # The same hourly allowance as CI runs: reserved now, kept when the
        # runner accepts the run, given back when it doesn't (local_started).
        try:
            reservation = await loop.run_in_executor(None, lambda: db.reserve_run(
                email, gh.REPOS[0], LOCAL_RUN_MARK, ref, {"project": project, "environment": env, "tests": " ".join(paths)}))
        except db.RunLimitReached as e:
            return rx.toast.error(f"You've started {e.count} runs in the last hour (limit {db.RUNS_PER_HOUR}). Try again later.")
        except Exception:
            return rx.toast.error("The portal's database isn't reachable, so the run wasn't started. Try again shortly.")
        await loop.run_in_executor(None, lambda: _audit(email, "start_local", ref, None, True, detail))
        self.run_busy = True
        self._local_request = {"project": project, "env": env, "count": count, "reservation": reservation}
        return self._local("start", request, callback=RunTestsState.local_started)

    @rx.event
    async def local_started(self, answer: dict):
        self.run_busy = False
        req = self._local_request
        status = answer.get("status") if isinstance(answer, dict) else None
        body = answer.get("body") if isinstance(answer, dict) and isinstance(answer.get("body"), dict) else {}
        reservation = req.get("reservation")
        if status != 201 or not re.fullmatch(r"[a-f0-9]{12}", str(body.get("id", ""))):
            if reservation:
                try:
                    await asyncio.get_running_loop().run_in_executor(None, lambda: db.release_run(reservation))
                except Exception:
                    pass
            if status == 401:
                self.local_status = "unpaired"
            error = str(body.get("error") or answer.get("error") or "The runner didn't accept the run.")[:300]
            return rx.toast.error(error, duration=8000)
        self._open_live(0, "", req["project"], req["env"], self.local_branch or "local", req["count"])
        self.live_local, self._local_id = True, body["id"]
        from tdi_portal.pages.test_fix import FixState
        fix = await self.get_state(FixState)
        if fix.retest_status == "running" and not fix._retest_id:
            fix._retest_id = body["id"]  # so only this run's end counts as the fix's rerun
        self.live_title = f"{_project_label(req['project'])} on {ENV_LABELS.get(req['env'], '')} · your laptop"
        self.live_sub = f"{self.local_branch}@{self.local_commit}" + (" (uncommitted changes)" if self.local_dirty else "")
        waiting = body.get("state") == "waiting_approval"
        self.live_status = "Waiting" if waiting else "Running"
        self.live_detail = "Confirm it in the runner's terminal (y)." if waiting else "Starting pytest…"
        return [rx.toast.success("Sent to your laptop.", duration=3000), rx.scroll_to("rt-live")]

    _local_id: str = ""
    _missed_polls: int = 0
    _live_run: dict = {}

    @rx.event
    def follow_local(self):
        if not self.live_local or not self.live_active or not self._local_id:
            return
        return self._local("status", {"id": self._local_id}, callback=RunTestsState.got_local_status)

    @rx.event
    def got_local_status(self, answer: dict):
        if not self.live_local or not isinstance(answer, dict):
            return
        body = answer.get("body") if isinstance(answer.get("body"), dict) else {}
        if answer.get("status") in (404, 401) or answer.get("status") == 200 and body.get("id") != self._local_id:
            # The runner was restarted (it forgets its runs, and stops them).
            self.live_active, self.stop_busy = False, False
            self.live_status, self.live_color = "Stopped", "gray"
            self.live_detail = "The runner on your laptop was restarted, so this run stopped with it."
            return
        if answer.get("status") != 200:
            self._missed_polls += 1
            self.live_detail = "Can't reach the runner on your laptop. Is it still running?"
            if self._missed_polls >= 6:   # ~30 s of no answer: stop following
                self.live_active, self.stop_busy = False, False
                self.live_status, self.live_color = "Lost", "gray"
                self.live_detail = "Lost the runner on your laptop. Restart it, then check its terminal for this run."
            return
        self._missed_polls = 0
        progress = tr.clean_progress(body.get("progress"))
        if progress is not None:
            self._apply_progress(progress)
            if str(body.get("state", "")) in ("stopping", "stopped"):
                self._mark_stopped()
        log = body.get("log") if isinstance(body.get("log"), list) else []
        self.live_log = [str(x)[:500] for x in log[-LOG_LINES:]] or self.live_log
        state = str(body.get("state", ""))
        if state == "waiting_approval":
            self.live_status, self.live_detail = "Waiting", "Confirm it in the runner's terminal (y)."
        elif state in ("running", "stopping"):
            self.live_status, self.live_color = "Running", "blue"
            self.live_detail = "Stopping…" if state == "stopping" else (
                "Running " + ", ".join(_name(c) for c in progress["current"][:2]) if progress and progress["current"] else "Running")
        else:
            code = body.get("exit_code")
            self.live_active, self.stop_busy = False, False
            if state == "rejected":
                self.live_status, self.live_color, self.live_detail = "Declined", "gray", "Declined in the runner's terminal."
            elif state == "stopped":
                self.live_status, self.live_color, self.live_detail = "Stopped", "gray", "Stopped."
                self._mark_stopped()
            elif code == 0:
                self.live_status, self.live_color, self.live_detail = "Passed", "green", "Finished"
            elif code == 5:
                self.live_status, self.live_color, self.live_detail = "No tests", "amber", "No test matched the selection."
            else:
                self.live_status, self.live_color = "Failed", "red"
                self.live_detail = str(body.get("message") or ("Some tests failed." if code == 1 else f"pytest stopped (exit {code})."))[:300]
            report = str(body.get("report", ""))[:500]
            self.live_report_path = report
            # A rerun started from the Fix dialog reports back to it.
            from tdi_portal.pages.test_fix import FixState
            return FixState.retest_done(self.live_passed, self.live_failed, state, code if isinstance(code, int) else -1,
                                        self.live_total, self._local_id)

    live_report_path: str = ""

    @rx.event
    def stop_local(self):
        if not self.live_local or not self._local_id:
            return
        if not self.live_active:
            return rx.toast.info("This run has already finished.")
        self.stop_busy, self.live_detail = True, "Stopping…"
        return self._local("stop", {"id": self._local_id}, callback=RunTestsState.local_stopped)

    @rx.event
    def local_stopped(self, answer: dict):
        """The runner's answer to Stop. It stops pytest and the browser it
        opened (SIGINT, then SIGTERM after 5 s); the next poll shows Stopped."""
        status = answer.get("status") if isinstance(answer, dict) else None
        if status == 202:
            # Poll at once rather than waiting for the timer.
            return RunTestsState.follow_local
        self.stop_busy = False
        if status == 404:
            # The runner restarted: it no longer knows this run, and the run
            # stopped with it. Nothing is left running.
            self.live_active, self.live_status, self.live_color = False, "Stopped", "gray"
            self.live_detail = "The runner on your laptop was restarted, so this run had already stopped."
            return
        if status == 401:
            self.local_status = "unpaired"
            return rx.toast.error("The runner doesn't recognise this page any more (it was restarted). Pair it again, then press "
                                  "Stop, or press Ctrl+C in the runner's terminal.", duration=9000)
        return rx.toast.error("The runner on your laptop didn't answer. Press Ctrl+C in its terminal to stop the run.", duration=9000)

    # ---- saved selections ----

    @rx.event
    def set_save_name(self, value: str):
        self.save_name = value[:60]

    @rx.event(background=True)
    async def save_selection(self):
        async with self:
            if self.save_busy:
                return
            name = " ".join(self.save_name.split())
            if not name:
                return rx.toast.error("Give the selection a name.")
            if not self.run_paths:
                return rx.toast.error("Pick some tests first.")
            email = (await self.get_state(UserState)).email
            ref = self.branch
            inputs = {"project": self.project, "environment": self.env, "tests": " ".join(self.run_paths),
                      "markers": self.expr}
            self.save_busy = True
        try:
            await asyncio.get_running_loop().run_in_executor(None, lambda: db.save_preset(email, tr.WORKFLOW, name, ref, inputs))
        except ValueError as e:
            return rx.toast.error(str(e))
        except Exception:
            return rx.toast.error("Couldn't save the selection.")
        finally:
            async with self:
                self.save_busy = False
        async with self:
            self.save_name = ""
        return [rx.toast.success(f"Saved “{name}”.", duration=2500), RunTestsState.load_side]

    @rx.event
    async def use_saved(self, name: str):
        p = next((p for p in self._saved if p["name"] == name), None)
        if p is None:
            return
        i = p["inputs"]
        if i.get("project") not in self.allowed_projects:
            return rx.toast.error("You no longer have access to this project.")
        if i["project"] != self.project:
            self._set_project(i["project"])
        if i.get("environment") in tr.env_options(self.project):
            self.env = i["environment"]
        paths = i.get("tests", "").split()
        root = f"bot_tests/{self.project}/"
        picked = [] if paths == [root] else [
            t["id"] for t in self._tests if t["project"] == self.project
            and any(t["id"] == q or t["file"] == q or (q.endswith("/") and t["file"].startswith(q)) for q in paths)]
        self.selected = picked
        expr = i.get("markers", "")
        words = [w for w in expr.replace("(", " ").replace(")", " ").split()]
        self.include = [w for n, w in enumerate(words) if w not in ("and", "or", "not") and (n == 0 or words[n - 1] != "not")]
        self.exclude = [w for n, w in enumerate(words) if n and words[n - 1] == "not"]
        self.mode = "tree" if picked else "tag"
        self.expand_to_selected()
        self._refresh()
        await self._update_may_run()
        return rx.toast.info(f"Loaded “{name}”.", duration=2000)

    @rx.event(background=True)
    async def delete_saved(self, name: str):
        async with self:
            email = (await self.get_state(UserState)).email
        try:
            await asyncio.get_running_loop().run_in_executor(None, lambda: db.delete_preset(email, tr.WORKFLOW, name))
        except Exception:
            return rx.toast.error("Couldn't delete the selection.")
        return RunTestsState.load_side

    @rx.event
    async def on_load(self):
        """The page's on_load: who may run, then the index."""
        await self._update_may_run()
        return RunTestsState.load


# ---- UI ----

# Polls while a run is live and the page is visible: the hidden button exists
# only while there's something to follow, so the timer does nothing otherwise.
FOLLOW_JS = Var(_js_expr=(
    "(() => { if (window.__rtFollow) return; window.__rtFollow = true;"
    " setInterval(() => { const b = document.getElementById('rt-follow');"
    "  if (b && document.visibilityState === 'visible') b.click(); },"
    f" {FOLLOW_SECONDS * 1000}); }})"
))


# Between the page's polls (FOLLOW_SECONDS), refresh the live frame every
# LIVE_IMG_SECONDS: only while the image is on the page and the tab visible,
# and only after the previous frame has loaded, so frames never pile up.
LIVE_IMG_SECONDS = 2
LIVE_IMG_JS = Var(_js_expr=(
    "(() => { if (window.__rtLiveImg) return; window.__rtLiveImg = setInterval(() => {"
    " const img = document.getElementById('rt-live-img');"
    " if (!img) { clearInterval(window.__rtLiveImg); window.__rtLiveImg = null; return; }"
    " if (document.visibilityState !== 'visible' || !img.complete) return;"
    " const u = new URL(img.src, location.href); u.searchParams.set('f', Date.now()); img.src = u.toString(); },"
    f" {LIVE_IMG_SECONDS * 1000}); }})"
))


def num(n: str) -> rx.Component:
    return rx.center(n, class_name="rt-num")


def step_head(n: str, title: str, *right) -> rx.Component:
    return rx.hstack(num(n), rx.heading(title, size="4", weight="bold"), rx.spacer(), *right,
                     align="center", spacing="3", width="100%", margin_bottom="12px")


def card(*children, **props) -> rx.Component:
    props["class_name"] = ("rt-glass " + props.get("class_name", "")).strip()
    return rx.box(*children, **{"padding": "18px", "width": "100%", "min_width": "0", **PANEL, **props})


def caption(text: str) -> rx.Component:
    return rx.text(text, class_name="rt-label")


def seg(options, value, on_change, label: str, **props) -> rx.Component:
    return rx.segmented_control.root(
        *[rx.segmented_control.item(text, value=v) for v, text in options],
        value=value, on_change=on_change, size="1", aria_label=label, **props)


# What the tab does, in the order someone uses it: each one a chip in the hero.
HERO_FLOW = [
    ("play", "Run", "Any suite, folder, file or test, in CI or on your laptop"),
    ("monitor-play", "Watch", "Results test by test, the live browser, traces and video"),
    ("bug-play", "Debug", "A real browser on your laptop: slow motion, Inspector, breakpoints"),
    ("wand-sparkles", "Fix with AI", "From a run, a report, a Slack link or an HTML file"),
    ("rotate-ccw", "Rerun", "Apply the fix on your laptop and run the failed tests again"),
    ("git-pull-request-draft", "Draft PR", "Open it once the fix passes; open fixes are flagged"),
]


def _flow_chip(icon: str, title: str, desc: str, last: bool) -> rx.Component:
    return rx.fragment(
        rx.tooltip(
            rx.hstack(rx.center(rx.icon(icon, size=14), class_name="rt-flow-icon"), rx.text(title, size="2", weight="medium"),
                      spacing="2", align="center", class_name="rt-flow-chip"),
            content=desc),
        *([] if last else [rx.icon("chevron-right", size=14, class_name="rt-flow-arrow", aria_hidden="true")]),
    )


def hero() -> rx.Component:
    stats = [
        {"icon": "list-checks", "color": "blue", "value": RunTestsState.total_tests.to_string(), "label": "tests in your projects"},
        {"icon": "circle-check", "color": "green", "value": RunTestsState.runs_this_week.to_string(), "label": "runs you started this week"},
        {"icon": "folder-tree", "color": "violet", "value": RunTestsState.projects.length().to_string(), "label": "projects you can run"},
        {"icon": "triangle-alert", "color": "amber", "value": RunTestsState.failed_count.to_string(),
         "label": "failed in the last day"},
    ]
    return rx.box(
        rx.box(
            rx.badge(rx.icon("flask-conical", size=12), "Testing Tools · Run, debug & fix", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Run it. Debug it. ", rx.el.span("Fix it.", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Run any of the repo's tests in CI or in a real browser on your laptop, and follow each result live. "
                    "When one fails, the AI reads the failure and the code and proposes a fix; rerun it with the fix, "
                    "then open a draft PR. From a run here, a report, a Slack link or an HTML file.",
                    size="3", opacity="0.9", max_width="600px"),
            rx.flex(*[_flow_chip(i, t, d, n == len(HERO_FLOW) - 1) for n, (i, t, d) in enumerate(HERO_FLOW)],
                    wrap="wrap", align="center", gap="6px", margin_top="18px", aria_label="What this tab does"),
        ),
        rx.grid(*[hero_stat(s) for s in stats], columns=rx.breakpoints(initial="1", xs="2"), spacing="3", class_name="rt-hero-stats"),
        rx.box(class_name="rt-hero-grid", aria_hidden="true"),
        style=HERO, class_name="rt-hero",
    )


def quick_start(icon: str, color: str, title, sub, on_click, disabled=False) -> rx.Component:
    return rx.el.button(
        rx.center(rx.icon(icon, size=17), class_name="rt-qs-tile"),
        rx.box(rx.text(title, size="2", weight="bold"), rx.text(sub, size="1", color=MUTED), flex="1", min_width="0",
               text_align="left"),
        rx.icon("arrow-right", size=15, color=MUTED),
        on_click=on_click, disabled=disabled, type="button", class_name="rt-qs", style=scale_vars(color),
    )


def quick_starts() -> rx.Component:
    return rx.grid(
        quick_start("triangle-alert", "red", RunTestsState.failure_title,
                    rx.cond(RunTestsState.failure_sub != "", RunTestsState.failure_sub, "Checking the last day's reports…"),
                    RunTestsState.quick_failures, disabled=RunTestsState.failed_count == 0),
        quick_start("zap", "blue", "Smoke test a deploy", "Every smoke test of the project you pick", RunTestsState.quick_smoke),
        quick_start("bookmark", "violet", "My saved selections",
                    rx.cond(RunTestsState.saved.length() > 0, RunTestsState.saved.length().to_string() + " saved",
                            "Save a selection to run it again in one click"),
                    rx.scroll_to("rt-saved")),
        columns=rx.breakpoints(initial="1", md="3"), spacing="3", width="100%",
    )


def project_card(p: ProjectCard) -> rx.Component:
    on = RunTestsState.project == p.id
    return rx.el.button(
        rx.center(rx.icon(p.icon, size=15), class_name="rt-proj-tile"),
        rx.text(p.label, size="2", weight="bold"),
        rx.text(p.tests.to_string() + rx.cond(p.tests == 1, " test · ", " tests · ").to(str) + p.envs, size="1", color=MUTED),
        on_click=RunTestsState.pick_project(p.id), type="button", aria_pressed=rx.cond(on, "true", "false"),
        class_name=rx.cond(on, "rt-proj on", "rt-proj"), style=scale_vars(p.color),
    )


def step_project() -> rx.Component:
    return card(
        step_head("1", "Project and environment"),
        rx.grid(rx.foreach(RunTestsState.projects, project_card), columns=rx.breakpoints(initial="2", md="4"), spacing="3"),
        rx.hstack(
            caption("Run on"),
            rx.segmented_control.root(
                rx.foreach(RunTestsState.env_options, lambda e: rx.segmented_control.item(e.upper(), value=e)),
                value=RunTestsState.env, on_change=RunTestsState.set_env, size="1", aria_label="Environment"),
            rx.cond(RunTestsState.secret != "",
                    rx.tooltip(rx.badge(rx.icon("key-round", size=11), "as ", rx.code(RunTestsState.secret, variant="ghost"),
                                        variant="soft", color_scheme="gray"),
                               content="The project's test user, read from Secrets Manager when the run starts. Only its name is shown here.")),
            rx.spacer(),
            caption("Branch"),
            rx.select.root(
                rx.select.trigger(aria_label="Branch", class_name="rt-mono"),
                rx.select.content(rx.foreach(RunTestsState.branches, lambda b: rx.select.item(b, value=b))),
                value=RunTestsState.branch, on_change=RunTestsState.set_branch, size="1"),
            class_name="rt-runline", wrap="wrap", align="center", spacing="3",
        ),
        rx.cond(RunTestsState.index_note != "", rx.text(RunTestsState.index_note, size="1", color=MUTED, margin_top="8px")),
    )


def check_mark(state) -> rx.Component:
    """A drawn box: ticked, part-ticked (a dash) or empty. The row's button
    carries role=checkbox and aria-checked, so this is decoration."""
    return rx.center(
        rx.match(state, ("all", rx.icon("check", size=11, stroke_width=3)), ("some", rx.icon("minus", size=11, stroke_width=3)),
                 rx.fragment()),
        class_name=rx.match(state, ("all", "rt-box on"), ("some", "rt-box on"), "rt-box"), aria_hidden="true")


def tree_row(r: TreeRow) -> rx.Component:
    is_test = r.kind == "test"
    return rx.hstack(
        rx.box(width=(r.depth * 18).to_string() + "px", flex_shrink="0"),
        rx.cond(is_test, rx.box(width="20px", flex_shrink="0"),
                rx.icon_button(rx.icon(rx.cond(r.open, "chevron-down", "chevron-right"), size=14),
                               on_click=RunTestsState.toggle_open(r.key), variant="ghost", size="1", color_scheme="gray",
                               aria_label=rx.cond(r.open, "Collapse ", "Expand ").to(str) + r.label,
                               aria_expanded=rx.cond(r.open, "true", "false"))),
        rx.el.button(
            check_mark(r.state),
            rx.icon(rx.match(r.kind, ("folder", rx.cond(r.open, "folder-open", "folder")), ("file", "file-code"), "flask-conical"),
                    size=14, color=rx.match(r.kind, ("folder", "var(--amber-10)"), ("file", "var(--blue-10)"), "var(--gray-10)"),
                    flex_shrink="0"),
            rx.text(r.label, size="2", class_name=rx.cond(is_test, "rt-mono rt-ellipsis", "rt-ellipsis"),
                    weight=rx.cond(is_test, "regular", "medium")),
            rx.cond(~is_test, rx.text(rx.cond(r.picked > 0, r.picked.to_string() + " / ", "").to(str) + r.count.to_string(),
                                      size="1", color=MUTED, flex_shrink="0")),
            rx.cond(is_test & (r.params > 1), rx.badge(r.params.to_string() + " cases", size="1", variant="soft", color_scheme="gray")),
            rx.cond(is_test & (r.labels != ""), rx.badge(r.labels, size="1", variant="soft", color_scheme="indigo", class_name="rt-hide-sm")),
            rx.cond(r.changes, rx.tooltip(rx.badge("changes data", size="1", variant="soft", color_scheme="amber"),
                                          content="Skipped on PROD.")),
            rx.cond(r.skip, rx.badge("skipped in code", size="1", variant="soft", color_scheme="gray")),
            rx.cond(r.failed, rx.badge("failed recently", size="1", variant="soft", color_scheme="red")),
            on_click=RunTestsState.toggle(r.key), type="button", class_name="rt-pick",
            title=rx.cond(r.doc != "", r.doc, r.key), role="checkbox",
            aria_checked=rx.match(r.state, ("all", "true"), ("some", "mixed"), "false"),
        ),
        class_name="rt-row", spacing="1", align="center", width="100%",
    )


def pane_tree() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.input(rx.input.slot(rx.icon("search", size=14)), placeholder="Search tests… e.g. leave, login, suite_6",
                     value=RunTestsState.search, on_change=RunTestsState.set_search, flex="1", aria_label="Search tests"),
            rx.button("Expand all", on_click=RunTestsState.expand_all, variant="soft", size="2", color_scheme="gray"),
            rx.button("Collapse", on_click=RunTestsState.collapse_all, variant="soft", size="2", color_scheme="gray"),
            rx.button("Clear", on_click=RunTestsState.clear, variant="soft", size="2", color_scheme="gray"),
            spacing="2", width="100%", margin_bottom="8px", wrap="wrap",
        ),
        rx.cond(RunTestsState.ask_note != "",
                rx.callout(RunTestsState.ask_note, icon="sparkles", color_scheme="violet", size="1", margin_bottom="8px")),
        rx.box(
            rx.cond(RunTestsState.rows.length() > 0, rx.foreach(RunTestsState.rows, tree_row),
                    rx.center(rx.text(rx.cond(RunTestsState.search != "", "No test matches that search.", "No tests in this project yet."),
                                      size="2", color=MUTED), height="120px")),
            class_name="rt-tree", role="group", aria_label="Tests in the repo",
        ),
    )


def tag_chip(t: TagChip) -> rx.Component:
    return rx.tooltip(
        rx.el.button(
            rx.match(t.state, ("inc", rx.icon("plus", size=12)), ("exc", rx.icon("minus", size=12)), rx.fragment()),
            t.name, rx.text(t.count.to_string(), as_="span", class_name="rt-chip-n"),
            on_click=RunTestsState.cycle_tag(t.name), type="button",
            class_name=rx.match(t.state, ("inc", "rt-chip inc"), ("exc", "rt-chip exc"), "rt-chip"),
            aria_label=t.name + rx.match(t.state, ("inc", ", included"), ("exc", ", left out"), "").to(str),
        ),
        content=rx.cond(t.desc != "", t.desc, t.name),
    )


def pane_tag() -> rx.Component:
    return rx.box(
        rx.text("Labels are the repo's pytest markers. Click once to include, twice to leave out, again to drop. "
                "With tests ticked in the tree, labels narrow those; with none, they pick from the whole project.",
                size="2", color=MUTED, margin_bottom="10px"),
        rx.flex(rx.foreach(RunTestsState.tags, tag_chip), wrap="wrap", gap="6px"),
        rx.box(rx.code("-m \"" + RunTestsState.expr + "\"", variant="ghost"), class_name="rt-cmd", margin_top="12px"),
    )


def pane_ask() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.input(placeholder="e.g. everything about leave and PTO, but not the slow UI suites",
                     value=RunTestsState.ask_text, on_change=RunTestsState.set_ask_text, flex="1",
                     aria_label="Describe the tests to run",
                     on_key_down=lambda k: rx.cond(k == "Enter", RunTestsState.ask, rx.noop())),
            rx.button(rx.cond(RunTestsState.ask_busy, rx.spinner(size="1"), rx.icon("sparkles", size=14)), "Find tests",
                      on_click=RunTestsState.ask, disabled=RunTestsState.ask_busy, color_scheme="violet"),
            spacing="2", width="100%",
        ),
        rx.text("The AI ticks the matching tests in the tree, so you can check them before running. "
                "It uses one of today's AI questions.", size="1", color=MUTED, margin_top="6px"),
    )


def step_tests() -> rx.Component:
    return card(
        step_head("2", "Which tests?",
                  rx.badge(RunTestsState.run_count.to_string() + " selected", color_scheme="blue", radius="full", size="2")),
        seg([("tree", "Browse the repo"), ("tag", "By label"), ("ask", "Describe it")], RunTestsState.mode,
            RunTestsState.set_mode, "How to pick tests", margin_bottom="12px"),
        rx.match(RunTestsState.mode, ("tag", pane_tag()), ("ask", pane_ask()), pane_tree()),
        id="rt-step-2", style={"scroll_margin_top": "calc(var(--portal-header-height,52px) + 16px)"},
    )


def option(text: str, name: str, value) -> rx.Component:
    return rx.el.label(rx.checkbox(checked=value, on_change=lambda v: RunTestsState.set_option(name, v), size="1"),
                       rx.text(text, size="2"), class_name="rt-check")


def step_how() -> rx.Component:
    return card(
        step_head("3", "How to run"),
        rx.grid(
            rx.box(caption("Where"),
                   seg([("ci", "In CI (GitHub runner)"), ("laptop", "On my laptop")], RunTestsState.where, RunTestsState.set_where, "Where"),
                   rx.text(rx.cond(RunTestsState.where == "ci",
                                   "Runs on the shared runners; the report goes to the Dashboard as usual.",
                                   "Runs in your checkout of the test repo, through the runner on your laptop, to debug."),
                           size="1", color=MUTED, margin_top="4px")),
            rx.box(caption("Browser (UI tests)"),
                   seg([("headless", "Headless"), ("visible", "Visible")], rx.cond(RunTestsState.visible, "visible", "headless"),
                       RunTestsState.set_visible, "Browser"),
                   rx.cond(RunTestsState.visible & (RunTestsState.where == "ci"),
                           rx.text("CI runners have no screen: pick On my laptop to watch the browser.", size="1", color=MUTED, margin_top="4px"))),
            rx.box(caption("Parallel"), seg([("0", "Off"), ("4", "4"), ("8", "8")], RunTestsState.workers, RunTestsState.set_workers, "Parallel workers")),
            rx.cond(RunTestsState.where == "ci",
                    rx.box(caption("On failure"),
                           seg([("report", "Report it"), ("rerun", "Rerun once")], rx.cond(RunTestsState.rerun, "rerun", "report"),
                               RunTestsState.set_retry, "On failure")),
                    rx.box(caption("Slow motion"),
                           seg([("0", "Off"), ("250", "Slow"), ("750", "Slower")], RunTestsState.slow_mo, RunTestsState.set_slow_mo,
                               "Slow motion"))),
            columns=rx.breakpoints(initial="1", sm="2"), spacing="4",
        ),
        rx.cond(RunTestsState.where == "laptop", laptop_panel()),
        rx.cond(RunTestsState.where == "ci",
                rx.flex(option("Report to the Dashboard", "report", RunTestsState.report),
                        option("Slack message", "slack", RunTestsState.slack),
                        option("AI failure analysis", "ai", RunTestsState.ai),
                        option("Trace + video of failed tests", "video", RunTestsState.video),
                        option("Live view of the browser", "live_view", RunTestsState.live_view),
                        wrap="wrap", gap="16px", margin_top="14px")),
        rx.el.details(
            rx.el.summary(rx.icon("terminal", size=14), "Same run from a terminal", class_name="rt-sum"),
            rx.hstack(rx.box(RunTestsState.command, class_name="rt-cmd", flex="1"),
                      rx.icon_button(rx.icon("copy", size=14), on_click=copy_to_clipboard(RunTestsState.command), variant="ghost",
                                     size="1", aria_label="Copy the command"), align="start", spacing="2", margin_top="8px"),
            open=RunTestsState.where == "laptop", margin_top="14px",
        ),
    )


SETUP_ONCE = (
    "cd tdi-regression-tests-ai-agents\n"
    "python3.13 -m venv .venv && source .venv/bin/activate\n"
    "ocm auth artifactory && eval \"$(ocm handler init)\"\n"
    "pip install -r requirements.txt && playwright install chromium"
)
SIGN_IN = "aws sso login --profile okta-bt-ia-devprod-cicd\nexport AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2"


def _cmd(text, label: str) -> rx.Component:
    return rx.hstack(
        rx.box(text, class_name="rt-cmd rt-cmd-glow", flex="1"),
        rx.icon_button(rx.icon("copy", size=14), variant="ghost", size="1", aria_label="Copy: " + label,
                       on_click=copy_to_clipboard(text)),
        spacing="2", align="start", width="100%")


def _setup_step(n: str, title, state, *body) -> rx.Component:
    """One step of the laptop setup. state: done | now (what to do next) |
    ready (do it if you haven't) | todo (not yet possible), a Var."""
    return rx.box(
        rx.box(rx.match(state, ("done", rx.icon("check", size=13, stroke_width=3)), rx.text(n, as_="span")),
               class_name="rt-step-dot", data_state=state),
        rx.box(rx.text(title, size="2", weight="bold", class_name="rt-step-title"),
               rx.box(*body, class_name="rt-step-body"), min_width="0", flex="1"),
        class_name="rt-step", data_state=state,
    )


def laptop_steps() -> rx.Component:
    """Run tests in a real browser on your laptop: the four steps, ticked off
    as the page sees each one happen (runner found, paired)."""
    s = RunTestsState
    found = (s.local_status == "unpaired") | (s.local_status == "ready")
    paired = s.local_status == "ready"
    return rx.box(
        rx.hstack(
            rx.center(rx.icon("monitor-play", size=18), class_name="rt-orb"),
            rx.box(rx.text("Run tests in a real browser on your laptop", size="3", weight="bold"),
                   rx.text("Watch the browser, step through it, fix a failure and rerun it, all from here.", size="1", color=MUTED)),
            rx.spacer(),
            rx.button(rx.icon("refresh-cw", size=13), "Check again", on_click=s.check_local, variant="ghost", size="1",
                      color_scheme="gray", loading=s.local_status == "checking"),
            align="center", spacing="3", width="100%", margin_bottom="14px"),
        _setup_step("1", "Set up the test repo (once)", rx.cond(found, "done", "ready"),
                    rx.text("Clone ", rx.code("atko-bt/tdi-regression-tests-ai-agents"), " and install it. Skip this if you already "
                            "run its tests locally.", size="1", color=MUTED),
                    _cmd(SETUP_ONCE, "set-up commands")),
        _setup_step("2", rx.cond(s.aws_who != "", rx.text("Signed in to AWS · ", rx.el.span(s.aws_who, class_name="rt-who"), as_="span"),
                                 "Sign in to AWS"), rx.match(s.aws_state, ("ok", "done"), ("bad", "now"), rx.cond(found, "done", "ready")),
                    rx.text("The tests read their test user from Secrets Manager with your own session.", size="1", color=MUTED),
                    rx.cond(s.aws_state == "bad",
                            rx.callout(rx.vstack(rx.text(s.aws_error, size="2"),
                                                 rx.text("After signing in, press Check again: the runner checks your session again.", size="1"), spacing="1"),
                                       icon="key-round", color_scheme="red", size="1")),
                    _cmd(SIGN_IN, "sign-in commands"),
                    rx.cond(s.aws_state == "ok", rx.text(rx.icon("circle-check", size=12), " Signed in", size="1",
                                                         color="var(--green-11)", class_name="rt-scan"))),
        _setup_step("3", "Start the runner", rx.cond(found, "done", "now"),
                    rx.text("In the repo's folder, with its venv active. Keep the terminal open: it shows the run, and asks before "
                            "UAT or PROD runs.", size="1", color=MUTED),
                    _cmd(s.runner_command, "start command"),
                    rx.cond(s.local_status == "blocked", rx.callout(s.local_note, icon="shield-x", color_scheme="red", size="1")),
                    rx.cond(s.local_status == "absent",
                            rx.text(rx.icon("radar", size=12), " Waiting for it on 127.0.0.1:", s.local_port, "…",
                                    size="1", color=MUTED, class_name="rt-scan"))),
        _setup_step("4", "Pair it with this page", rx.cond(paired, "done", rx.cond(found, "now", "todo")),
                    rx.text("The runner prints a pairing code. It stays in this browser and never reaches the portal's server.",
                            size="1", color=MUTED),
                    rx.hstack(rx.el.input(id="rt-pair-code", placeholder="xxxx-xxxx-xxxx-xxxx", aria_label="Pairing code",
                                          auto_complete="off", spell_check=False, class_name="rt-mono rt-code-input"),
                              rx.button(rx.icon("link", size=13), "Pair", on_click=s.pair, disabled=~found),
                              spacing="2", wrap="wrap")),
        _setup_step("5", "Pick tests and press Debug on my laptop", rx.cond(paired, "now", "todo"),
                    rx.text("Choose Visible below to watch the browser. If a test fails, press Fix with AI, then Apply the fix "
                            "and rerun; when it passes, open the draft PR from the results.", size="1", color=MUTED)),
        class_name="rt-setup",
    )


def laptop_panel() -> rx.Component:
    """The setup steps until the runner is paired; then the paired status and debug options."""
    s = RunTestsState
    paired_bar = rx.hstack(
        rx.box(class_name="rt-live-dot rt-dot-green"),
        rx.text("Paired with your laptop · ", rx.code(s.local_branch + " @ " + s.local_commit, variant="ghost"), size="2"),
        rx.cond(s.local_dirty, rx.badge("uncommitted changes", color_scheme="amber", variant="soft")),
        rx.match(s.aws_state,
                 ("ok", rx.tooltip(rx.badge(rx.icon("key-round", size=11), "AWS", color_scheme="green", variant="soft"),
                                   content="Signed in as " + s.aws_who)),
                 ("bad", rx.badge(rx.icon("key-round", size=11), "AWS signed out", color_scheme="red", variant="soft")),
                 rx.fragment()),
        rx.spacer(),
        rx.button("Check again", on_click=s.check_local, variant="ghost", size="1", color_scheme="gray"),
        rx.button("Unpair", on_click=s.unpair, variant="ghost", size="1", color_scheme="gray"),
        align="center", spacing="2", width="100%", wrap="wrap")
    options = rx.vstack(
        rx.flex(
            rx.el.label(rx.checkbox(checked=s.inspector, on_change=s.set_inspector, size="1"),
                        rx.text("Step through with the Playwright Inspector", size="2"), class_name="rt-check"),
            rx.el.label(rx.checkbox(checked=s.stop_first, on_change=lambda v: s.set_debug_option("stop_first", v), size="1"),
                        rx.text("Stop at the first failure", size="2"), class_name="rt-check"),
            rx.el.label(rx.checkbox(checked=s.show_output, on_change=lambda v: s.set_debug_option("show_output", v), size="1"),
                        rx.text("Show print() output", size="2"), class_name="rt-check"),
            wrap="wrap", gap="16px"),
        rx.cond(s.inspector, rx.text("The Inspector opens with the browser and pauses before each action: step, pick locators and "
                                     "resume from its toolbar. Tests run one at a time.", size="1", color=MUTED)),
        rx.cond(s.local_confirm.contains(s.env),
                rx.text("Runs on " + s.env.upper() + " wait for you to type y in the runner's terminal.", size="1", color=MUTED)),
        spacing="2", align="start", width="100%",
    )
    aws_warning = rx.cond(s.aws_state == "bad", rx.callout(
        rx.hstack(rx.text(s.aws_error, size="2"), rx.spacer(),
                  rx.button("Check again", on_click=s.check_local, size="1", variant="soft", color_scheme="red"), align="center", width="100%"),
        icon="key-round", color_scheme="red", size="1", width="100%"))
    return rx.box(
        rx.cond(s.local_status == "ready", rx.vstack(paired_bar, aws_warning, options, spacing="3", width="100%", class_name="rt-laptop"),
                laptop_steps()),
        on_mount=s.check_local, width="100%", margin_top="14px")


def safety() -> rx.Component:
    return rx.callout(RunTestsState.safety, icon=rx.cond(RunTestsState.env == "prod", "shield-alert", "shield-check"),
                      color_scheme=rx.match(RunTestsState.env, ("prod", "red"), ("uat", "amber"), "green"), width="100%")


def footer() -> rx.Component:
    return card(
        rx.hstack(
            rx.box(rx.text(RunTestsState.summary, size="2", weight="bold"),
                   rx.cond(RunTestsState.selection_error != "",
                           rx.text(RunTestsState.selection_error, size="1", color="var(--red-11)"),
                           rx.text(RunTestsState.summary_sub, size="1", color=MUTED)),
                   flex="1", min_width="0"),
            rx.popover.root(
                rx.popover.trigger(rx.button(rx.icon("bookmark", size=14), "Save selection", variant="soft", color_scheme="gray",
                                             disabled=RunTestsState.run_paths.length() == 0)),
                rx.popover.content(
                    rx.vstack(rx.text("Name this selection", size="2", weight="bold"),
                              rx.input(value=RunTestsState.save_name, on_change=RunTestsState.set_save_name,
                                       placeholder="e.g. Leave + routing on UAT", aria_label="Selection name"),
                              rx.button("Save", on_click=RunTestsState.save_selection, loading=RunTestsState.save_busy, width="100%"),
                              spacing="2"),
                    width="280px"),
            ),
            rx.cond(RunTestsState.where == "laptop",
                    rx.tooltip(
                        rx.button(rx.cond(RunTestsState.run_busy, rx.spinner(size="1"), rx.icon("bug-play", size=14)), "Debug on my laptop",
                                  on_click=RunTestsState.start_local(None, "", ""), disabled=~RunTestsState.can_start_local, size="3"),
                        content=rx.cond(~RunTestsState.may_run,
                                        "Running needs Trigger jobs on this project's team. Ask a portal admin.",
                                        rx.cond(RunTestsState.local_status != "ready", "Start and pair the runner on your laptop first (step 3).",
                                                "Runs on your laptop, in your checkout of the test repo."))),
                    rx.fragment()),
            rx.cond(RunTestsState.where == "ci",
                    rx.tooltip(
                        rx.button(rx.cond(RunTestsState.run_busy, rx.spinner(size="1"), rx.icon("play", size=14)), "Run",
                                  on_click=RunTestsState.start_run(None), disabled=~RunTestsState.can_start, size="3"),
                        content=rx.cond(~RunTestsState.may_run,
                                        "Running needs Trigger jobs on this project's team. Ask a portal admin.",
                                        rx.cond(RunTestsState.live_active, "One run at a time: wait for the current one, or stop it.",
                                                "Start the run on GitHub Actions."))),
                    rx.button(rx.icon("copy", size=14), "Copy command", on_click=copy_to_clipboard(RunTestsState.command),
                              disabled=RunTestsState.run_paths.length() == 0, size="3", variant="soft")),
            align="center", spacing="3", width="100%", wrap="wrap",
        ),
        position="sticky", bottom="12px", z_index="5",
    )


def count_chip(label: str, value, color: str) -> rx.Component:
    return rx.hstack(rx.box(class_name="rt-dot", style=scale_vars(color)), rx.text(value.to_string(), weight="bold", size="2"),
                     rx.text(label, size="2", color=MUTED), spacing="1", align="center")


def _pr_bar():
    from tdi_portal.pages.test_fix import pr_bar
    return pr_bar()


def _fix_from_run(test_id):
    from tdi_portal.pages.test_fix import FixState
    return FixState.from_run(test_id)


def result_row(r: ResultRow) -> rx.Component:
    return rx.hstack(
        rx.badge(r.status, color_scheme=r.color, variant="soft", size="1", min_width="58px", justify="center"),
        rx.box(rx.text(r.name, size="2", class_name="rt-mono rt-ellipsis"),
               rx.text(r.where, rx.cond(r.retried, " · rerun", ""), size="1", color=MUTED, class_name="rt-ellipsis"),
               rx.cond(r.message != "", rx.text(r.message, size="1", color="var(--red-11)", class_name="rt-ellipsis")),
               flex="1", min_width="0"),
        rx.cond(r.trace != "",
                rx.tooltip(rx.link(rx.button(rx.icon("footprints", size=13), "Trace", size="1", variant="soft", color_scheme="violet"),
                                   href=r.trace, is_external=True),
                           content="Step through the test: each action, the page before and after, network and console.")),
        rx.cond(r.video != "",
                rx.link(rx.button(rx.icon("video", size=13), "Video", size="1", variant="soft", color_scheme="gray"),
                        href=r.video, is_external=True)),
        rx.cond(r.color == "red",
                rx.tooltip(rx.icon_button(rx.icon("wrench", size=13), size="1", variant="soft", color_scheme="amber",
                                          on_click=_fix_from_run(r.id), aria_label="Fix " + r.name),
                           content="Ask the AI for a fix, review it, and open a draft PR.")),
        rx.text(r.duration, size="1", color=MUTED, flex_shrink="0"),
        class_name="rt-result", align="start", spacing="2", width="100%",
    )


def live_card() -> rx.Component:
    s = RunTestsState
    return rx.cond(
        (s.live_run_id > 0) | s.live_local,
        card(
            rx.cond(s.live_active | s.report_pending, rx.el.button(on_click=rx.cond(s.live_local, s.follow_local, s.follow), id="rt-follow", type="button", tab_index=-1,
                                                aria_hidden="true", style={"display": "none"})),
            rx.hstack(
                rx.center(rx.cond(s.live_active, rx.spinner(size="2"), rx.icon(rx.cond(s.live_color == "green", "circle-check", "circle-x"), size=18)),
                          class_name="rt-qs-tile", style=scale_vars(s.live_color)),
                rx.box(rx.hstack(rx.heading(s.live_title, size="4"), rx.badge(s.live_status, color_scheme=s.live_color, radius="full"),
                                 align="center", spacing="2"),
                       rx.text(s.live_sub, " · ", s.live_detail, size="1", color=MUTED), flex="1", min_width="0"),
                rx.cond(s.live_active, rx.button("Stop", on_click=rx.cond(s.live_local, s.stop_local, s.stop), loading=s.stop_busy,
                                                 variant="soft", color_scheme="red", size="1")),
                rx.cond(s.live_url != "", rx.link(rx.button(rx.icon("external-link", size=13), "GitHub", variant="soft", color_scheme="gray", size="1"),
                                                  href=s.live_url, is_external=True)),
                align="center", spacing="3", width="100%", wrap="wrap",
            ),
            rx.progress(value=s.live_percent, max=100, size="2", margin_y="12px",
                        color_scheme=rx.cond(s.live_failed > 0, "red", "indigo"), aria_label="Run progress"),
            rx.hstack(count_chip("passed", s.live_passed, "green"), count_chip("failed", s.live_failed, "red"),
                      count_chip("skipped", s.live_skipped, "gray"),
                      rx.spacer(), rx.text(s.live_done.to_string(), rx.cond(s.live_total > 0, " of " + s.live_total.to_string(), ""),
                                           " done", size="1", color=MUTED),
                      spacing="4", align="center", width="100%", wrap="wrap"),
            rx.cond(s.live_view_on, live_view()),
            rx.grid(
                rx.box(rx.cond(s.live_results.length() > 0, rx.foreach(s.live_results, result_row),
                               rx.center(rx.text("Results appear here as each test finishes.", size="2", color=MUTED), height="120px")),
                       class_name="rt-results"),
                rx.box(rx.cond(s.live_log.length() > 0, rx.foreach(s.live_log, lambda line: rx.el.div(line)),
                               rx.el.div("Waiting for pytest to start…", class_name="dim")),
                       class_name="rt-term", aria_label="Run log"),
                columns=rx.breakpoints(initial="1", lg="2"), spacing="3", margin_top="12px",
            ),
            _pr_bar(),
            rx.cond(~s.live_active,
                    rx.hstack(
                        rx.cond(s.live_failed_ids.length() > 0,
                                rx.button(rx.icon("rotate-ccw", size=14), "Rerun the failed ones", on_click=s.rerun_failed,
                                          disabled=~s.may_run | s.run_busy, size="2")),
                        rx.cond(s.live_local,
                                rx.cond(s.live_report_path != "",
                                        rx.hstack(rx.text("Report on your laptop:", size="1", color=MUTED),
                                                  rx.code(s.live_report_path, size="1"),
                                                  rx.icon_button(rx.icon("copy", size=12), on_click=copy_to_clipboard(s.live_report_path),
                                                                 variant="ghost", size="1", aria_label="Copy the report's path"),
                                                  spacing="1", align="center")),
                                rx.cond(s.live_report != "",
                                        rx.link(rx.button(rx.icon("file-text", size=14), "Open the report", variant="soft", size="2"),
                                                href=s.live_report, is_external=True),
                                        rx.text("The report shows on the Dashboard a minute after the run ends.", size="1", color=MUTED))),
                        rx.cond(s.live_failed_ids.length() > 0,
                                rx.button(rx.icon("wrench", size=14), "Fix with AI", on_click=_fix_from_run(""), size="2",
                                          variant="soft", color_scheme="amber")),
                        rx.cond((s.live_failed_ids.length() > 0) & ~s.live_local,
                                rx.link(rx.button(rx.icon("sparkles", size=14), "Ask AI why it failed", variant="soft", color_scheme="violet", size="2"),
                                        href=s.live_dashboard)),
                        rx.spacer(),
                        rx.text(rx.cond(s.live_local, "Laptop runs stay on your laptop: nothing goes to the Dashboard or Slack.",
                                        "Also listed under “Runs you started” in GitOps."), size="1", color=MUTED),
                        spacing="2", align="center", width="100%", wrap="wrap", margin_top="12px")),
            id="rt-live", on_mount=rx.call_function(FOLLOW_JS),
            style={"scroll_margin_top": "calc(var(--portal-header-height,52px) + 16px)"},
        ),
    )


def live_view() -> rx.Component:
    """The CI browser, a screenshot about every 2 s. The image URL changes
    with each poll (live_view_tick), so the browser fetches the new frame."""
    s = RunTestsState
    return rx.box(
        rx.hstack(
            rx.box(class_name="rt-live-dot"),
            rx.text("Live view", size="2", weight="bold"),
            rx.text(s.live_view_test, size="1", color=MUTED, class_name="rt-mono rt-ellipsis"),
            rx.spacer(),
            rx.text(s.live_view_url, size="1", color=MUTED, class_name="rt-ellipsis rt-hide-sm", max_width="40%"),
            align="center", spacing="2", width="100%", margin_bottom="8px",
        ),
        rx.image(src="/reports/runs/" + s.live_run_id.to_string() + "/live.jpg?t=" + s.live_view_tick.to_string(),
                 alt="The test's browser right now", class_name="rt-live-img", id="rt-live-img",
                 on_mount=rx.call_function(LIVE_IMG_JS)),
        rx.text("A screenshot of the CI browser every few seconds. Failed tests keep a full trace and video below.",
                size="1", color=MUTED, margin_top="6px"),
        class_name="rt-live-view", margin_top="12px",
    )


def recent_row(r: RecentRun) -> rx.Component:
    return rx.el.button(
        rx.box(class_name="rt-dot", style=scale_vars(r.color)),
        rx.box(rx.text(r.title, size="2", weight="medium"), rx.text(r.sub, size="1", color=MUTED, class_name="rt-ellipsis"),
               flex="1", min_width="0", text_align="left"),
        rx.box(rx.text(r.status, size="1", color="var(--" + r.color + "-11)", text_align="right"),
               rx.text(r.started, size="1", color=MUTED, text_align="right")),
        on_click=RunTestsState.open_recent(r.run_id), disabled=r.run_id == 0, type="button", class_name="rt-side-row",
    )


def saved_row(p: SavedSelection) -> rx.Component:
    return rx.hstack(
        rx.el.button(rx.icon("bookmark", size=14, color="var(--violet-10)"),
                     rx.box(rx.text(p.name, size="2", weight="medium"), rx.text(p.summary, size="1", color=MUTED, class_name="rt-ellipsis"),
                            min_width="0", text_align="left"),
                     on_click=RunTestsState.use_saved(p.name), type="button", class_name="rt-side-row", flex="1"),
        rx.icon_button(rx.icon("trash-2", size=13), on_click=RunTestsState.delete_saved(p.name), variant="ghost", color_scheme="gray",
                       size="1", aria_label="Delete " + p.name),
        align="center", spacing="1", width="100%",
    )


def side() -> list:
    from tdi_portal.pages.test_fix import fix_card
    return [
        fix_card(),
        card(rx.text("Recent runs", size="2", weight="bold"),
             rx.cond(RunTestsState.recent.length() > 0, rx.vstack(rx.foreach(RunTestsState.recent, recent_row), spacing="0", margin_top="6px"),
                     rx.text("Runs you start here are listed here.", size="2", color=MUTED, margin_top="6px")),
             padding="16px"),
        card(rx.text("Who can run what", size="2", weight="bold"),
             rx.el.ul(
                 rx.el.li("Only your teams' projects are listed."),
                 rx.el.li("Running needs the ", rx.el.b("Trigger jobs"), " permission on the project's team (an admin grants it)."),
                 rx.el.li("Each project runs as its stored test user; the portal shows the secret's name, never its values."),
                 rx.el.li("PROD runs read-only checks only: anything labelled changes_data is skipped."),
                 rx.el.li("Up to ", str(db.RUNS_PER_HOUR), " runs an hour per person, counted with GitOps."),
                 class_name="rt-plain"),
             padding="16px"),
        card(rx.text("Saved selections", size="2", weight="bold"),
             rx.cond(RunTestsState.saved.length() > 0, rx.vstack(rx.foreach(RunTestsState.saved, saved_row), spacing="0", margin_top="6px"),
                     rx.text("Pick tests, then Save selection to run them again in one click.", size="2", color=MUTED, margin_top="6px")),
             padding="16px", id="rt-saved"),
    ]


def not_ready() -> rx.Component:
    return rx.cond(
        RunTestsState.error != "",
        rx.callout(rx.vstack(rx.text("The list of tests isn't available.", weight="bold"), rx.text(RunTestsState.error, size="2"),
                             spacing="1"), icon="triangle-alert", color_scheme="amber", width="100%"),
        rx.cond(RunTestsState.signed_in & (RunTestsState.allowed_projects.length() == 0),
                rx.callout("You see the projects of the teams you're a member of, and you aren't on any team yet. "
                           "Ask a portal admin to add you to your team on the Admin tab.", icon="lock", color_scheme="amber", width="100%"),
                rx.skeleton(rx.box(height="420px", **PANEL), loading=True, width="100%")),
    )


def run_tests_tab() -> rx.Component:
    ready = RunTestsState.loaded & (RunTestsState.projects.length() > 0)
    from tdi_portal.pages.test_fix import FIX_CSS, fix_dialog
    return wide_page(
        rx.el.style(RT_CSS + FIX_CSS),
        fix_dialog(),
        hero(),
        rx.cond(
            UserState.signed_in,
            rx.cond(
                ready,
                rx.vstack(
                    quick_starts(),
                    two_columns(main=[step_project(), step_tests(), step_how(), safety(), footer(), live_card()], side=side()),
                    spacing="4", width="100%",
                ),
                not_ready(),
            ),
            rx.cond(UserState.user_checked, rx.callout("Sign in to the portal to run tests.", icon="lock", color_scheme="gray"),
                    rx.skeleton(rx.box(height="420px", **PANEL), loading=True, width="100%")),
        ),
    )


RT_CSS = """
/* ---- the futuristic skin (this tab only; theme tokens, so light + dark) ---- */
.rt-hero{isolation:isolate}
.rt-hero-grid{position:absolute;inset:0;z-index:-1;pointer-events:none;opacity:.35;
  background-image:linear-gradient(rgba(255,255,255,.14) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.14) 1px,transparent 1px);
  background-size:28px 28px;mask-image:radial-gradient(ellipse at 80% 20%,#000 0%,transparent 70%)}
.rt-hero::after{content:"";position:absolute;width:420px;height:420px;right:-120px;top:-180px;border-radius:50%;z-index:-1;
  background:radial-gradient(circle,rgba(255,255,255,.35),transparent 65%);filter:blur(10px)}
.rt-hero-stats>*{backdrop-filter:blur(6px)}
.rt-flow-chip{padding:5px 10px 5px 5px;border-radius:99px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.24);
  backdrop-filter:blur(6px);cursor:default;transition:background .15s,transform .15s}
.rt-flow-chip:hover{background:rgba(255,255,255,.22);transform:translateY(-1px)}
.rt-flow-icon{width:24px;height:24px;border-radius:50%;background:#fff;color:var(--violet-10);flex:none}
.rt-flow-arrow{opacity:.6}
@media(max-width:640px){.rt-flow-arrow{display:none}}
.rt-glass{position:relative;background:linear-gradient(180deg,color-mix(in srgb,var(--color-panel-solid) 92%,var(--accent-3)),var(--color-panel-solid))!important;
  border:1px solid color-mix(in srgb,var(--accent-6) 45%,var(--gray-a5))!important;
  box-shadow:0 1px 0 0 color-mix(in srgb,var(--accent-8) 18%,transparent) inset,0 18px 40px -28px color-mix(in srgb,var(--accent-9) 55%,transparent)!important;
  transition:border-color .2s,box-shadow .2s}
.rt-glass:hover{border-color:color-mix(in srgb,var(--accent-8) 55%,var(--gray-a5))!important}
.rt-num{background:linear-gradient(135deg,var(--blue-9),var(--violet-9))!important;box-shadow:0 0 0 3px var(--accent-a3),0 0 14px var(--accent-a6)}
.rt-qs{background:linear-gradient(135deg,color-mix(in srgb,var(--c3) 55%,var(--color-panel-solid)),var(--color-panel-solid))}
.rt-qs:hover:not(:disabled){box-shadow:0 10px 30px -18px var(--c9)}
.rt-proj.on{box-shadow:0 0 0 3px color-mix(in srgb,var(--c9) 18%,transparent),0 12px 30px -16px var(--c9)!important}
.rt-term{background:radial-gradient(ellipse at top,#121a2b,#06080d 70%)!important;border:1px solid #1d2a44;position:relative;
  box-shadow:inset 0 0 40px rgba(60,120,255,.08)}
.rt-term::before{content:"";position:sticky;top:0;display:block;height:2px;margin:-12px -14px 10px;
  background:linear-gradient(90deg,transparent,#3dd6ff,#8b5cf6,transparent);animation:rt-sweep 3s linear infinite;background-size:200% 100%}
@keyframes rt-sweep{to{background-position:-200% 0}}
.rt-results{background:color-mix(in srgb,var(--color-panel-solid) 94%,var(--accent-2))}
.rt-result{transition:background .15s}
.rt-result:hover{background:var(--accent-a2)}
.rt-live-dot.rt-dot-green{background:var(--green-9);box-shadow:0 0 0 3px var(--green-a4);animation:rt-pulse-g 1.6s infinite}
@keyframes rt-pulse-g{50%{box-shadow:0 0 0 6px var(--green-a2)}}
.rt-dot{box-shadow:0 0 8px var(--c9)}
/* setup steps */
.rt-setup{padding:16px;border-radius:14px;border:1px solid color-mix(in srgb,var(--accent-7) 40%,var(--gray-a5));
  background:linear-gradient(160deg,var(--accent-a2),transparent 45%),var(--color-panel-solid)}
.rt-orb{width:38px;height:38px;border-radius:12px;flex:none;color:#fff;background:linear-gradient(135deg,var(--blue-9),var(--violet-9),var(--pink-9));
  box-shadow:0 8px 24px -10px var(--violet-9)}
.rt-step{display:flex;gap:12px;position:relative;padding:0 0 16px}
.rt-step:last-child{padding-bottom:0}
.rt-step:not(:last-child)::before{content:"";position:absolute;left:13px;top:30px;bottom:2px;width:2px;border-radius:2px;background:var(--gray-a5)}
.rt-step[data-state=done]:not(:last-child)::before{background:linear-gradient(var(--green-9),var(--green-a6))}
.rt-step-dot{width:28px;height:28px;border-radius:50%;flex:none;display:grid;place-items:center;font-size:12px;font-weight:700;
  border:2px solid var(--gray-a7);color:var(--gray-11);background:var(--color-panel-solid);z-index:1}
.rt-step-dot[data-state=done]{background:var(--green-9);border-color:var(--green-9);color:#fff;box-shadow:0 0 12px var(--green-a7)}
.rt-step-dot[data-state=now]{border-color:var(--accent-9);color:var(--accent-11);background:var(--accent-3);box-shadow:0 0 0 4px var(--accent-a3),0 0 18px var(--accent-a7);
  animation:rt-now 2s ease-in-out infinite}
@keyframes rt-now{50%{box-shadow:0 0 0 7px var(--accent-a2),0 0 24px var(--accent-a8)}}
.rt-step-dot[data-state=ready]{border-color:var(--accent-7);color:var(--accent-11)}
.rt-step[data-state=todo] .rt-step-title{color:var(--gray-10)}
.rt-step[data-state=todo] .rt-step-body{opacity:.6}
.rt-step[data-state=done] .rt-step-body{display:none}
.rt-step-title{margin:4px 0 6px}
.rt-step-body{display:flex;flex-direction:column;gap:8px}
.rt-cmd-glow{border:1px solid color-mix(in srgb,var(--accent-7) 40%,transparent);background:linear-gradient(180deg,var(--gray-a3),var(--gray-a2))!important}
.rt-who{font-weight:500;color:var(--green-11)}
.rt-scan{display:inline-flex;align-items:center;gap:6px}
.rt-scan svg{animation:rt-spin 2.4s linear infinite}
@keyframes rt-spin{to{transform:rotate(360deg)}}
.rt-pr-bar{background:linear-gradient(120deg,var(--green-a3),transparent 60%),var(--color-panel-solid)!important;box-shadow:0 12px 30px -20px var(--green-9)}
@media(prefers-reduced-motion:reduce){.rt-term::before,.rt-step-dot[data-state=now],.rt-live-dot.rt-dot-green,.rt-scan svg{animation:none}}

.rt-num{width:24px;height:24px;border-radius:50%;background:var(--accent-9);color:#fff;font-size:12px;font-weight:700;flex:none}
.rt-label{display:block;font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--gray-10);margin-bottom:6px}
.rt-runline .rt-label{margin:0}
.rt-runline{margin-top:16px;padding-top:14px;border-top:1px solid var(--gray-a4)}
.rt-mono{font-family:var(--code-font-family)}
.rt-ellipsis{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.rt-qs{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;
  border:1px solid var(--gray-a5);background:var(--color-panel-solid);transition:border-color .15s,transform .15s}
.rt-qs:hover:not(:disabled){border-color:var(--c6);transform:translateY(-1px)}
.rt-qs:disabled{cursor:default;opacity:.6}
.rt-qs:focus-visible,.rt-proj:focus-visible,.rt-pick:focus-visible,.rt-chip:focus-visible,.rt-side-row:focus-visible{outline:2px solid var(--accent-11);outline-offset:2px}
.rt-qs-tile{width:36px;height:36px;border-radius:10px;background:var(--c3);color:var(--c11);flex:none}
.rt-proj{all:unset;box-sizing:border-box;cursor:pointer;display:flex;flex-direction:column;gap:4px;padding:12px;border-radius:11px;
  border:1px solid var(--gray-a5);background:var(--gray-a2)}
.rt-proj:hover{border-color:var(--c6)}
.rt-proj.on{border-color:var(--c9);background:linear-gradient(180deg,var(--c3),var(--gray-a2));box-shadow:0 0 0 3px color-mix(in srgb,var(--c9) 16%,transparent)}
.rt-proj-tile{width:28px;height:28px;border-radius:8px;background:var(--c3);color:var(--c11);margin-bottom:4px}
.rt-proj.on .rt-proj-tile{background:var(--c9);color:var(--cc)}
.rt-tree{border:1px solid var(--gray-a5);border-radius:10px;max-height:460px;overflow:auto;padding:4px}
.rt-row{padding:1px 4px;border-radius:6px}
.rt-row:hover{background:var(--gray-a2)}
.rt-pick{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:7px;flex:1;min-width:0;padding:5px 4px}
.rt-box{width:15px;height:15px;border-radius:4px;border:1.5px solid var(--gray-8);flex:none;color:#fff}
.rt-box.on{background:var(--accent-9);border-color:var(--accent-9)}
.rt-chip{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:99px;font-size:12.5px;
  border:1px solid var(--gray-a6);color:var(--gray-11);background:var(--color-panel-solid)}
.rt-chip.inc{border-color:var(--green-8);background:var(--green-3);color:var(--green-11)}
.rt-chip.exc{border-color:var(--red-8);background:var(--red-3);color:var(--red-11);text-decoration:line-through}
.rt-chip-n{font-size:11px;opacity:.7}
.rt-cmd{padding:10px 12px;border-radius:8px;background:var(--gray-a3);font-family:var(--code-font-family);font-size:12px;
  white-space:pre-wrap;word-break:break-all;color:var(--gray-12)}
.rt-sum{display:flex;align-items:center;gap:6px;cursor:pointer;font-size:13px;color:var(--gray-11)}
.rt-check{display:inline-flex;align-items:center;gap:8px;cursor:pointer}
.rt-dot{width:9px;height:9px;border-radius:50%;background:var(--c9);flex:none}
.rt-results{border:1px solid var(--gray-a5);border-radius:10px;max-height:300px;overflow:auto}
.rt-result{padding:8px 10px;border-bottom:1px solid var(--gray-a4)}
.rt-result:last-child{border-bottom:0}
.rt-term{background:#0b0c0e;color:#d6d8dc;border-radius:10px;padding:12px 14px;font-family:var(--code-font-family);font-size:11.5px;
  line-height:1.7;max-height:300px;overflow:auto;white-space:pre-wrap;word-break:break-all}
.rt-term .dim{color:#8b8f98}
.rt-side-row{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;gap:10px;width:100%;padding:8px 6px;border-radius:8px}
.rt-side-row:hover:not(:disabled){background:var(--gray-a3)}
.rt-side-row:disabled{cursor:default}
.rt-code-input{width:220px;height:32px;padding:0 10px;border-radius:6px;border:1px solid var(--gray-a7);background:var(--color-surface);color:var(--gray-12)}
.rt-code-input:focus{outline:2px solid var(--accent-8);outline-offset:-1px}
.rt-live-view{padding:12px;border-radius:10px;border:1px solid var(--gray-a5);background:var(--gray-a2)}
.rt-live-img{display:block;width:100%;max-height:480px;object-fit:contain;border-radius:8px;background:#000;border:1px solid var(--gray-a5)}
.rt-live-dot{width:9px;height:9px;border-radius:50%;background:var(--red-9);box-shadow:0 0 0 3px var(--red-a4);animation:rt-pulse 1.4s infinite;flex:none}
@keyframes rt-pulse{50%{box-shadow:0 0 0 6px var(--red-a2)}}
@media(prefers-reduced-motion:reduce){.rt-live-dot{animation:none}}
.rt-laptop{padding:14px;border-radius:10px;border:1px solid var(--gray-a5);background:var(--gray-a2)}
.rt-plain{margin:8px 0 0;padding-left:18px;display:grid;gap:6px;font-size:13px;color:var(--gray-11)}
@media(max-width:640px){.rt-hide-sm{display:none!important}}
"""
