"""Workflows tab: GitHub Actions workflow runs for the allowed repos.

Shows runs (GitHub App: Metadata + Actions: read) and can start a workflow
(Actions: write, Permission.TRIGGER_JOB, checked server-side in start_workflow).
GitHub access lives in github_app.py; this module only holds the state and the
UI. Styling helpers are shared with the Dashboard tab.
"""

import asyncio
import dataclasses
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import reflex as rx

from tdi_portal import github_actions as gh
from tdi_portal import github_app
from tdi_portal.auth import UserState
from tdi_portal.onboarding_content import ENVS
from tdi_portal.roles import Permission
from tdi_portal.pages.dashboard import MUTED, card, empty_note
from tdi_portal.pages.onboarding import hero_stat
from tdi_portal.ui import GRAD_TEXT, HERO, HERO_BADGE, HERO_BTN, HERO_GHOST

ALL = "all"
APP_REQUEST_URL = "https://oktainc.atlassian.net/browse/OKTA-1295776"
RUNS_PER_REPO = 100
CACHE_TTL_SECONDS = 120

# The only repos the portal will ask GitHub about, whatever the App can see.
REPOS = [r.strip() for r in os.environ.get("TDI_GITHUB_REPOS", "atko-bt/tdi-regression-tests-ai-agents").split(",") if r.strip()]

# Conclusions that count against the success rate. cancelled, skipped, neutral
# and the like say nothing about the code, so they are left out of the rate.
FAILED = ("failure", "timed_out", "startup_failure")

STATUS_COLORS = {"success": "green", "failure": "red", "timed_out": "red", "startup_failure": "red", "cancelled": "gray", "skipped": "gray", "in_progress": "blue", "queued": "amber"}

@dataclasses.dataclass
class RunInput:
    # One workflow_dispatch input, typed so the options list can be rendered with foreach.
    name: str = ""
    type: str = "string"
    description: str = ""
    options: list[str] = dataclasses.field(default_factory=list)
    required: bool = False
    value: str = ""


_cache: dict[str, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()


def _parse(ts: str) -> datetime | None:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def _duration(run: dict) -> tuple[float, str]:
    start, end = _parse(run.get("run_started_at") or ""), _parse(run.get("updated_at") or "")
    if not start or not end or run["status"] != "completed":
        return -1.0, ""
    secs = max(0.0, (end - start).total_seconds())
    return secs, f"{int(secs // 60)}m {int(secs % 60)}s" if secs >= 60 else f"{int(secs)}s"


def _shape(repo: str, run: dict) -> dict[str, Any]:
    secs, text = _duration(run)
    started = _parse(run.get("run_started_at") or run["created_at"])
    return {
        "repo": repo,
        "workflow": run.get("name") or "",
        "title": run.get("display_title") or "",
        "branch": run.get("head_branch") or "",
        "event": run.get("event") or "",
        "actor": (run.get("actor") or {}).get("login", ""),
        # conclusion only exists once finished; until then show the live status.
        "status": (run.get("conclusion") if run["status"] == "completed" else run["status"]) or "unknown",
        "duration_s": secs,
        "duration": text or "—",
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%S"),
        "started": started.strftime("%Y-%m-%d %H:%M UTC"),
        "url": run["html_url"],
    }


def fetch_runs(repo: str, force: bool = False) -> list[dict]:
    """Shaped runs for one allowed repo, newest first, cached per repo so page
    views don't each spend GitHub rate limit."""
    if repo not in REPOS:
        raise ValueError(f"{repo} is not an allowed repo")
    with _cache_lock:
        hit = _cache.get(repo)
        if hit and not force and time.time() - hit[0] < CACHE_TTL_SECONDS:
            return hit[1]
        runs = [_shape(repo, r) for r in github_app.workflow_runs(repo, per_page=RUNS_PER_REPO)]
        _cache[repo] = (time.time(), runs)
        return runs


def fetch_dispatchable(repo: str) -> list[dict]:
    """Active workflows of an allowed repo. Not cached: only read when the Run
    dialog opens, and the server-side check in start_workflow must be current."""
    if repo not in REPOS:
        raise ValueError(f"{repo} is not an allowed repo")
    return [
        {"id": str(w["id"]), "name": w["name"], "path": w["path"]}
        for w in github_app.workflows(repo)
        if w["state"] == "active"
    ]


class WorkflowsState(rx.State):
    _runs: list[dict[str, Any]] = []
    loaded: bool = False
    loading: bool = False
    loaded_at: str = ""
    error: str = ""
    repo_filter: str = ALL
    workflow_filter: str = ALL
    status_filter: str = ALL
    run_open: bool = False
    run_repo: str = REPOS[0] if REPOS else ""
    run_workflow: str = ""  # workflow id, as a string for the select
    run_ref: str = "main"
    run_workflows: list[dict[str, str]] = []
    run_busy: bool = False
    run_error: str = ""
    run_inputs: list[RunInput] = []  # the selected workflow's workflow_dispatch inputs
    run_values: dict[str, str] = {}
    run_inputs_loading: bool = False
    run_workflows_loading: bool = False  # listing the repo's workflows for the dialog
    run_env: str = ""  # fallback env when the inputs can't be read; "" = the workflow's own default
    run_hint: str = ""  # shown when the user may start none of the repo's workflows
    run_note: str = ""  # non-blocking: the run still works, just without the input form

    @rx.var
    def configured(self) -> bool:
        return github_app.is_configured()

    @rx.var
    def repos(self) -> list[str]:
        return [ALL] + REPOS

    @rx.var
    def workflow_names(self) -> list[str]:
        return [ALL] + sorted({r["workflow"] for r in self._runs if self.repo_filter in (ALL, r["repo"])})

    @rx.var
    def statuses(self) -> list[str]:
        return [ALL] + sorted({r["status"] for r in self._runs})

    @rx.var
    def _filtered(self) -> list[dict[str, Any]]:
        return [
            r
            for r in self._runs
            if self.repo_filter in (ALL, r["repo"])
            and self.workflow_filter in (ALL, r["workflow"])
            and self.status_filter in (ALL, r["status"])
        ]

    @rx.var
    def table_runs(self) -> list[dict[str, Any]]:
        return self._filtered

    @rx.var
    def stats(self) -> list[dict[str, str]]:
        rs = self._filtered
        judged = [r for r in rs if r["status"] == "success" or r["status"] in FAILED]
        rate = f"{100 * sum(r['status'] == 'success' for r in judged) / len(judged):.1f}%" if judged else "—"
        durations = [r["duration_s"] for r in rs if r["duration_s"] >= 0]
        avg = sum(durations) / len(durations) if durations else None
        avg_text = "—" if avg is None else (f"{int(avg // 60)}m {int(avg % 60)}s" if avg >= 60 else f"{int(avg)}s")
        return [
            {"label": "Success rate", "value": rate, "note": f"{len(judged)} passed or failed (cancelled/skipped excluded)",
             "icon": "circle-check", "color": "green"},
            {"label": "Runs", "value": str(len(rs)), "note": f"latest {RUNS_PER_REPO} per repo", "icon": "play", "color": "blue"},
            {"label": "Failed", "value": str(sum(r["status"] in FAILED for r in rs)), "note": "failed, timed out or didn't start",
             "icon": "circle-x", "color": "red"},
            {"label": "Avg duration", "value": avg_text, "note": "completed runs", "icon": "clock", "color": "indigo"},
        ]

    @rx.event(background=True)
    async def load_runs(self, force: bool = False):
        # Background task so the GitHub round-trips don't hold this tab's state lock.
        if not github_app.is_configured():
            async with self:
                self.loaded = True
            return
        async with self:
            if self.loading:
                return
            self.loading = True
        loop = asyncio.get_running_loop()
        runs: list[dict] = []
        errors: list[str] = []
        pending = False
        for repo in REPOS:
            try:
                runs += await loop.run_in_executor(None, fetch_runs, repo, force)
            except github_app.AppNotInstalled:
                pending = True
            except Exception as e:  # GitHubError, botocore, network, bad credentials
                errors.append(f"{repo}: {e}")
        runs.sort(key=lambda r: r["started_at"], reverse=True)
        async with self:
            if runs or not errors:
                self._runs = runs
            if pending:
                self.error = (
                    "Workflow runs are not available yet: the request to install the GitHub App on "
                    f"{', '.join(REPOS)} is in progress ({APP_REQUEST_URL})."
                )
            else:
                self.error = "Could not load workflow runs from GitHub. " + "; ".join(errors) if errors else ""
            self.loaded_at = datetime.now(timezone.utc).strftime("%H:%M UTC")
            self.loaded = True
            self.loading = False

    @rx.event
    def refresh(self):
        return WorkflowsState.load_runs(True)

    @rx.event(background=True)
    async def open_run_dialog(self):
        async with self:
            self.run_open, self.run_error, self.run_workflows, self.run_workflow = True, "", [], ""
            self.run_inputs, self.run_values, self.run_hint = [], {}, ""
            self.run_workflows_loading = True
            repo = self.run_repo
        await self._load_dispatchable(repo)

    @rx.event(background=True)
    async def set_run_repo(self, value: str):
        async with self:
            self.run_repo, self.run_error, self.run_workflows, self.run_workflow = value, "", [], ""
            self.run_inputs, self.run_values = [], {}
            self.run_workflows_loading = True
        await self._load_dispatchable(value)

    async def _load_dispatchable(self, repo: str):
        try:
            found = await asyncio.get_running_loop().run_in_executor(None, fetch_dispatchable, repo)
            error = ""
        except Exception as e:
            found, error = [], f"Could not list workflows. {e}"
        async with self:
            if self.run_repo == repo:  # ignore a slow answer for a repo the user already left
                # Only offer workflows this user's teams may start (start_workflow re-checks).
                user = await self.get_state(UserState)
                allowed = [w for w in found if user.can_trigger_team(gh.workflow_team(w["path"]))]
                self.run_workflows, self.run_error = allowed, error
                self.run_workflows_loading = False
                self.run_hint = (
                    "None of this repo's workflows belong to your teams. Ask a portal admin to add you to a team."
                    if found and not allowed
                    else ""
                )

    @rx.event(background=True)
    async def set_run_workflow(self, value: str):
        async with self:
            self.run_workflow, self.run_error, self.run_note, self.run_inputs, self.run_values = value, "", "", [], {}
            self.run_env = ""
            self.run_inputs_loading = True
            repo, ref = self.run_repo, self.run_ref or "main"
            path = next((w["path"] for w in self.run_workflows if w["id"] == value), "")
        note = ""
        try:
            text = await asyncio.get_running_loop().run_in_executor(None, github_app.file_text, repo, path, ref)
            spec, error = gh.parse_dispatch_inputs(text), ""
            if spec is None:
                spec, error = [], "This workflow has no `on: workflow_dispatch`, so it can't be started from here."
        except Exception:
            # Can't read the YAML (e.g. no Contents: read): still runnable, with the workflow's own defaults.
            spec, error, note = [], "", "Known issue: the GitHub App is missing the Contents: Read permission needed to retrieve workflow inputs. Work in progress. You can still trigger it with the default values."
        async with self:
            if self.run_workflow == value:  # the user may have picked another meanwhile
                self.run_note, self.run_inputs, self.run_error, self.run_inputs_loading = note, [RunInput(**{k: i[k] for k in ("name", "type", "description", "options", "required")}, value=gh.choice_default(i)) for i in spec], error, False
                if error:
                    self.run_workflow = ""

    @rx.event
    def set_run_env(self, value: str):
        self.run_env = value if value in ENVS else ""
        self.run_error = ""

    @rx.event
    def set_run_value(self, name: str, value: str | bool):
        if any(i.name == name for i in self.run_inputs):
            text = str(value).lower() if isinstance(value, bool) else str(value)[:500]
            self.run_values = {**self.run_values, name: text}
            self.run_inputs = [dataclasses.replace(i, value=text) if i.name == name else i for i in self.run_inputs]
            self.run_error = ""

    @rx.event
    def set_run_ref(self, value: str):
        self.run_ref = value.strip()[:200]

    @rx.event
    def set_run_open(self, value: bool):
        self.run_open = value

    @rx.event(background=True)
    async def start_workflow(self):
        # Authorisation is enforced here, server-side: hiding the button is only a hint.
        async with self:
            if self.run_busy:
                return
            if not gh.DISPATCH_ENABLED:
                self.run_error = "Starting runs from the portal isn't enabled yet."
                return
            if not (await self.get_state(UserState)).can(Permission.TRIGGER_JOB):
                self.run_error = "You don't have permission to start workflows (Trigger jobs). Ask a portal admin."
                return
            repo, wf_id, ref = self.run_repo, self.run_workflow, self.run_ref or "main"
            chosen = next((w for w in self.run_workflows if w["id"] == wf_id), None)
            if repo not in REPOS or chosen is None:
                self.run_error = "Pick a workflow to run."
                return
            team = gh.workflow_team(chosen["path"])
            if not (await self.get_state(UserState)).can_trigger_team(team):
                self.run_error = f"Only the {team.label} team (or an admin) can start this workflow."
                return
            if self.run_note:
                # Inputs unreadable: send only the env the user picked. Every env-aware workflow calls it "environment".
                inputs = {"environment": self.run_env} if self.run_env else {}
            else:
                try:
                    inputs = gh.validate_dispatch([dataclasses.asdict(i) for i in self.run_inputs], {i.name: i.value for i in self.run_inputs})
                except gh.DispatchError as e:
                    self.run_error = str(e)
                    return
            self.run_busy, self.run_error = True, ""
        try:
            await asyncio.get_running_loop().run_in_executor(None, github_app.dispatch_workflow, repo, int(wf_id), ref, inputs)
            error = ""
        except github_app.GitHubError as e:
            error = (
                "GitHub refused: the workflow needs `on: workflow_dispatch`, and the branch/tag must exist. "
                if e.status == 422
                else "The GitHub App needs Actions: Read & write (and the install owner must accept it). "
                if e.status in (401, 403, 404)
                else ""
            ) + str(e)
        except Exception as e:
            error = f"Could not reach GitHub: {type(e).__name__}"
        async with self:
            self.run_busy = False
            if error:
                self.run_error = error
                return
            self.run_open = False
        # dispatch returns no run id; give GitHub a moment, then reload the list.
        yield rx.toast.success("Workflow started. It will appear in the table shortly.", duration=5000)
        await asyncio.sleep(4)
        yield WorkflowsState.load_runs(True)

    @rx.event
    def set_repo_filter(self, value: str):
        self.repo_filter = value
        self.workflow_filter = ALL

    @rx.event
    def set_workflow_filter(self, value: str):
        self.workflow_filter = value

    @rx.event
    def set_status_filter(self, value: str):
        self.status_filter = value


def _select(options, value, on_change, all_label: str, aria_label: str) -> rx.Component:
    return rx.select.root(
        rx.select.trigger(aria_label=aria_label, max_width="min(320px, 100%)", min_width="0"),
        rx.select.content(rx.foreach(options, lambda o: rx.select.item(rx.cond(o == ALL, all_label, o), value=o))),
        value=value,
        on_change=on_change,
    )


def _row(run: dict) -> rx.Component:
    return rx.table.row(
        rx.table.cell(run["workflow"]),
        rx.table.cell(rx.text(run["title"], size="2"), max_width="360px"),
        rx.table.cell(rx.badge(run["branch"], variant="outline", color_scheme="gray")),
        rx.table.cell(run["event"]),
        rx.table.cell(
            rx.badge(run["status"], color_scheme=rx.match(run["status"], *STATUS_COLORS.items(), "gray"))
        ),
        rx.table.cell(run["duration"]),
        rx.table.cell(run["started"]),
        rx.table.cell(rx.link("Open ↗", href=run["url"], is_external=True)),
    )


def _input_field(i) -> rx.Component:
    """One workflow_dispatch input: choice -> dropdown, boolean -> switch, else text."""
    field_id = "wf-input-" + i.name
    label_id = "wf-label-" + i.name
    description_id = "wf-description-" + i.name
    described_by = rx.cond(i.description != "", description_id, "")
    label = rx.hstack(
        rx.text(rx.el.label(i.name, html_for=field_id, id=label_id), as_child=True,
                size="2", weight="bold", font_family="var(--code-font-family)"),
        rx.cond(i.required, rx.text("required", size="1", color="var(--red-11)")),
        spacing="2",
        align="baseline",
    )
    control = rx.match(
        i.type,
        ("boolean", rx.switch(checked=i.value == "true", on_change=lambda v: WorkflowsState.set_run_value(i.name, v),
                              id=field_id, aria_labelledby=label_id, aria_describedby=described_by)),
        (
            "choice",
            rx.select.root(
                rx.select.trigger(width="100%", id=field_id, aria_labelledby=label_id, aria_describedby=described_by),
                rx.select.content(rx.foreach(i.options, lambda o: rx.select.item(o, value=o))),
                value=i.value,
                on_change=lambda v: WorkflowsState.set_run_value(i.name, v),
            ),
        ),
        rx.input(value=i.value, on_change=lambda v: WorkflowsState.set_run_value(i.name, v), width="100%",
                 id=field_id, aria_describedby=described_by),
    )
    return rx.vstack(
        label, rx.cond(i.description != "", rx.text(i.description, id=description_id, size="1", color=MUTED)), control,
        spacing="1", width="100%"
    )


def _run_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Run a workflow"),
            rx.dialog.description("Starts a workflow_dispatch run on GitHub as the portal's GitHub App.", size="2"),
            rx.vstack(
                rx.cond(
                    WorkflowsState.run_error != "",
                    rx.callout(WorkflowsState.run_error, icon="triangle_alert", color_scheme="red", width="100%"),
                ),
                rx.cond(
                    WorkflowsState.run_note != "",
                    rx.callout(WorkflowsState.run_note, id="wf-run-environment-description", icon="info", color_scheme="amber", width="100%"),
                ),
                rx.text("Repository", id="wf-run-repository-label", size="2", weight="bold"),
                rx.select.root(
                    rx.select.trigger(width="100%", id="wf-run-repository", aria_labelledby="wf-run-repository-label",
                                      aria_describedby=rx.cond(WorkflowsState.run_hint != "", "wf-run-repository-description", "")),
                    rx.select.content(rx.foreach(REPOS, lambda r: rx.select.item(r, value=r))),
                    value=WorkflowsState.run_repo,
                    on_change=WorkflowsState.set_run_repo,
                ),
                rx.cond(
                    WorkflowsState.run_hint != "",
                    rx.callout(WorkflowsState.run_hint, id="wf-run-repository-description", icon="lock", color_scheme="amber", width="100%"),
                ),
                rx.text("Workflow", id="wf-run-workflow-label", size="2", weight="bold"),
                rx.select.root(
                    rx.select.trigger(placeholder=rx.cond(WorkflowsState.run_workflows_loading, "Loading workflows…", "Select a workflow"),
                                      width="100%", id="wf-run-workflow", aria_labelledby="wf-run-workflow-label"),
                    rx.select.content(
                        rx.foreach(WorkflowsState.run_workflows, lambda w: rx.select.item(w["name"], value=w["id"]))
                    ),
                    value=WorkflowsState.run_workflow,
                    on_change=WorkflowsState.set_run_workflow,
                    disabled=WorkflowsState.run_workflows_loading,
                ),
                rx.text(rx.el.label("Branch or tag", html_for="wf-run-ref"), as_child=True, size="2", weight="bold"),
                rx.input(value=WorkflowsState.run_ref, on_change=WorkflowsState.set_run_ref, placeholder="main", id="wf-run-ref"),
                rx.cond(
                    WorkflowsState.run_note != "",
                    rx.vstack(
                        rx.text("Environment", id="wf-run-environment-label", size="2", weight="bold", font_family="var(--code-font-family)"),
                        rx.select.root(
                            rx.select.trigger(placeholder="Workflow default", width="100%", id="wf-run-environment",
                                              aria_labelledby="wf-run-environment-label", aria_describedby="wf-run-environment-description"),
                            rx.select.content(rx.foreach(ENVS, lambda e: rx.select.item(e.upper(), value=e))),
                            value=WorkflowsState.run_env,
                            on_change=WorkflowsState.set_run_env,
                        ),
                        spacing="1",
                        width="100%",
                    ),
                ),
                rx.cond(
                    WorkflowsState.run_inputs_loading,
                    rx.hstack(rx.spinner(size="1"), rx.text("Reading workflow inputs…", size="2", color=MUTED), align="center"),
                    rx.foreach(WorkflowsState.run_inputs, _input_field),
                ),
                rx.hstack(
                    rx.button("Cancel", variant="soft", color_scheme="gray", on_click=WorkflowsState.set_run_open(False)),
                    rx.button(
                        "Run workflow",
                        on_click=WorkflowsState.start_workflow,
                        loading=WorkflowsState.run_busy,
                        disabled=(WorkflowsState.run_workflow == "") | WorkflowsState.run_inputs_loading,
                    ),
                    justify="end",
                    width="100%",
                ),
                spacing="2",
                margin_top="12px",
            ),
            max_width="460px",
        ),
        open=WorkflowsState.run_open,
        on_open_change=WorkflowsState.set_run_open,
    )


def _runs_table() -> rx.Component:
    headers = ["Workflow", "Run", "Branch", "Event", "Status", "Duration", "Started", ""]
    return rx.table.root(
        rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in headers])),
        rx.table.body(rx.foreach(WorkflowsState.table_runs, _row)),
        width="100%",
        class_name="portal-table",
    )


def _load_status() -> rx.Component:
    return rx.cond(
        WorkflowsState.loading,
        rx.hstack(rx.spinner(size="1"), rx.text("Loading…", size="2", color=MUTED), align="center", spacing="2"),
        rx.cond(WorkflowsState.loaded_at != "", rx.text("Updated " + WorkflowsState.loaded_at, size="2", color=MUTED)),
    )


def hero() -> rx.Component:
    """Banner like the other tabs': what this tab is, its two actions, and the
    run stats for the current filters."""
    run_button = rx.tooltip(
        rx.button(
            rx.icon("play", size=15),
            "Run workflow",
            on_click=WorkflowsState.open_run_dialog,
            disabled=~WorkflowsState.configured | ~UserState.can_trigger,
            style=HERO_BTN,
        ),
        content=rx.cond(
            UserState.can_trigger,
            "Start a workflow on GitHub",
            "You need the Trigger jobs permission (or the Admin role). Ask a portal admin.",
        ),
    )
    return rx.box(
        rx.box(
            rx.badge(rx.icon("workflow", size=12), "Workflows · Recent runs", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Recent ", rx.el.span("workflow runs", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("The latest runs across the test repos, filterable by repo, workflow and status. "
                    "Start one from here if your team owns it.", size="3", opacity="0.88", max_width="560px"),
            rx.hstack(
                run_button,
                rx.button(rx.icon("refresh-cw", size=15), "Refresh", on_click=WorkflowsState.refresh,
                          loading=WorkflowsState.loading, variant="outline", style=HERO_GHOST),
                spacing="2", margin_top="20px", wrap="wrap",
            ),
        ),
        # Only after a real fetch: before that the stats would be zeros that look like data.
        rx.cond(WorkflowsState.loaded_at != "",
                rx.grid(rx.foreach(WorkflowsState.stats, hero_stat), columns=rx.breakpoints(initial="1", xs="2"), spacing="3")),
        style=HERO,
    )


def _content() -> rx.Component:
    return card(
        "Workflow runs",
        "GitHub Actions",
        rx.cond(WorkflowsState.table_runs.length() > 0, _runs_table(), empty_note("No workflow runs match these filters.")),
    )


def workflows_tab() -> rx.Component:
    return rx.vstack(
        rx.cond(
            ~WorkflowsState.configured,
            rx.callout(
                "GitHub App is not configured (TDI_GITHUB_APP_SECRET_ARN is unset).",
                icon="info",
                color_scheme="amber",
                width="100%",
            ),
        ),
        rx.cond(WorkflowsState.error != "", rx.callout(WorkflowsState.error, icon="triangle_alert", color_scheme="red", width="100%")),
        hero(),
        rx.hstack(
            _select(WorkflowsState.repos, WorkflowsState.repo_filter, WorkflowsState.set_repo_filter, "All repos", "Repository filter"),
            _select(WorkflowsState.workflow_names, WorkflowsState.workflow_filter, WorkflowsState.set_workflow_filter, "All workflows", "Workflow filter"),
            _select(WorkflowsState.statuses, WorkflowsState.status_filter, WorkflowsState.set_status_filter, "All statuses", "Status filter"),
            _run_dialog(),
            rx.spacer(),
            _load_status(),
            align="center",
            wrap="wrap",
            width="100%",
        ),
        rx.cond(WorkflowsState.loaded, _content(), rx.skeleton(height="320px", width="100%")),
        spacing="4",
        padding_y="2em",
        width="100%",
    )
