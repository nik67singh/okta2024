"""Run tests tab → Fix a failing test: from a run, a report link (the portal's,
or the one posted to Slack) or an uploaded HTML report, the AI proposes a fix,
the person reviews and edits it, then copies it, tries it on their laptop, or
opens a draft PR. See test_fixes.py for how each step works.

Who may do what, checked here on the server:
- proposing a fix: anyone who may see the failure's project (its team, or an
  Admin), within their daily AI allowance (the Onboarding troubleshooter's);
- opening a draft PR: Trigger jobs on the project's team, like starting a run,
  within the same hourly run limit, and recorded in the audit log.
"""

import asyncio
import time

import httpx
import reflex as rx

from tdi_portal import db
from tdi_portal import github_actions as gh
from tdi_portal import test_fixes as tf
from tdi_portal import test_runs as tr
from tdi_portal.auth import UserState
from tdi_portal.pages.dashboard import MUTED, PANEL, _project_label
from tdi_portal.pages.onboarding import copy_to_clipboard
from tdi_portal.roles import Permission, team_for_project

UPLOAD_ID = "rt-fix-upload"
MAX_SOURCE_CHARS = 200_000


class FixState(rx.State):
    open: bool = False
    stage: str = "pick"          # pick | loading | review | done
    source_mode: str = "link"    # link | upload | run
    link: str = ""
    hint: str = ""
    error: str = ""
    busy: bool = False
    # The failure being fixed (shown at the top of the review).
    title: str = ""
    where: str = ""
    cases: list[str] = []
    # The AI's proposal.
    diagnosis: str = ""
    fault: str = ""
    confidence: str = ""
    summary: str = ""
    verify: str = ""
    edit_notes: list[str] = []
    failed_edits: list[str] = []
    patch: str = ""
    # Edit the result: one file at a time, its full proposed text.
    files: list[str] = []
    edit_path: str = ""
    edit_text: str = ""
    edited: bool = False
    # The draft PR.
    pr_title: str = ""
    pr_busy: bool = False
    pr_url: str = ""
    pr_run_url: str = ""
    _failure: dict = {}
    _original: dict = {}
    _changed: dict = {}
    _fix: dict = {}

    # ---- opening ----

    @rx.event
    def set_open(self, value: bool):
        self.open = bool(value)

    @rx.event
    def start(self):
        self.open, self.stage, self.error, self.source_mode = True, "pick", "", "link"

    @rx.event
    def set_source_mode(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in ("link", "upload"):
            self.source_mode, self.error = value, ""

    @rx.event
    def set_link(self, value: str):
        self.link = value[:4000]

    @rx.event
    def set_hint(self, value: str):
        self.hint = value[: tf.MAX_NOTE]

    async def _allowed(self, project: str) -> tuple[bool, str]:
        """(may this person work on project's failures, their email). An
        unknown project ("") is never allowed: the code looked up for a fix
        comes from that project's folder only, so it has to be known and be
        one of their teams' (or they're an Admin)."""
        user = await self.get_state(UserState)
        user.refresh_grants()
        if not user.email:
            return False, ""
        return bool(project) and project in tr.SECRETS and user.can_see_team(team_for_project(project)), user.email

    # ---- the three sources ----

    @rx.event(background=True)
    async def from_link(self):
        async with self:
            if self.busy:
                return
            link = self.link
            self.busy, self.error = True, ""
        try:
            key = tf.report_key_from_link(link)
        except tf.FixError as e:
            async with self:
                self.busy, self.error = False, str(e)
            return
        async with self:
            ok, _ = await self._allowed(key.split("/", 1)[0])
            if not ok:
                # Same answer as a report that doesn't exist: its project isn't confirmed.
                self.busy, self.error = False, "That report couldn't be found."
                return
        return await self._load(lambda: tf.failure_from_report(key))

    @rx.event
    async def from_upload(self, files: list[rx.UploadFile]):
        """Read the uploaded report here (upload handlers can't run in the
        background), then read the failure from it in the background."""
        if not files or self.busy:
            return
        upload = files[0]
        data = await upload.read(tf.MAX_UPLOAD_BYTES + 1)
        user = await self.get_state(UserState)
        if not user.email:
            self.error = "Sign in first."
            return
        try:
            self._upload_failure = tf.failure_from_html(data, (upload.name or "report.html")[:120])
        except tf.FixError as e:
            self.error = str(e)
            return
        self.busy, self.error = True, ""
        return FixState.load_upload

    _upload_failure: dict = {}

    @rx.event(background=True)
    async def load_upload(self):
        async with self:
            failure = self._upload_failure
        return await self._load(lambda: failure)

    @rx.event
    async def from_run(self, test_id: str = ""):
        """The live run's failures (all of them, or one test's). A laptop run's
        tracebacks and code come from the runner (the browser asks it, see
        LOCAL_JS); a CI run's from its results and report."""
        from tdi_portal.pages.run_tests import RunTestsState
        if self.busy:
            return
        run = await self.get_state(RunTestsState)
        results = [{"id": r.id, "message": r.message} for r in run.live_results
                   if r.color == "red" and (not test_id or r.id == test_id)]
        if not results:
            return rx.toast.info("No failed test to fix in this run.")
        ok, _ = await self._allowed(run._live_project)
        if not ok:
            return rx.toast.error("You no longer have access to this project.")
        self._run_ctx = {"project": run._live_project, "env": run._live_env, "results": results, "log": list(run.live_log),
                         "report": run.live_report, "local": run.live_local, "local_id": run._local_id, "test": test_id}
        self.open, self.stage, self.busy, self.error, self.source_mode = True, "loading", True, "", "run"
        self.on_laptop, self.retest_status, self.retest_note, self.applied = run.live_local, "", "", False
        if run.live_local:
            return run._local("failure", {"id": run._local_id, "test": test_id}, callback=FixState.got_local_failure)
        return FixState.load_run

    _run_ctx: dict = {}
    on_laptop: bool = False

    @rx.event(background=True)
    async def load_run(self):
        async with self:
            c = self._run_ctx
        report_key = ""
        if c.get("report"):
            try:
                report_key = tf.report_key_from_link(c["report"])
            except tf.FixError:
                pass
        return await self._load(lambda: tf.failure_from_results(c["project"], c["env"], c["results"], c["log"], report_key))

    @rx.event
    def got_local_failure(self, answer: dict):
        """The runner's tracebacks for the failed tests; then the code from the
        checkout (find), as the person has it, local edits included."""
        from tdi_portal.pages.run_tests import RunTestsState
        body = answer.get("body") if isinstance(answer, dict) and isinstance(answer.get("body"), dict) else {}
        if answer.get("status") != 200 if isinstance(answer, dict) else True:
            self.busy, self.stage, self.error = False, "pick", "The runner on your laptop didn't answer. Is it still running?"
            return
        c = self._run_ctx
        failure = tf.failure_from_local(c["project"], c["env"], c["results"], str(body.get("log", ""))[:60000],
                                        body.get("pages") if isinstance(body.get("pages"), dict) else {})
        commit = str(body.get("commit", ""))
        failure["commit"] = commit if tf.SHA.fullmatch(commit) else ""
        failure["dirty"] = body.get("dirty") is True
        self._failure = failure
        names = [r["id"].split("::")[-1].split("[")[0] for r in c["results"]]
        # Full repo paths only; a short id (from a suite's own pytest.ini, older
        # runners) is found by name in the project instead.
        paths = [p for p in dict.fromkeys(r["id"].split("::")[0] for r in c["results"]) if p.startswith("bot_tests/")]
        self._find_names = names
        if paths:
            return _local_call("files", {"paths": paths}, FixState.got_local_files)
        return _local_call("find", {"project": c["project"], "names": names}, FixState.got_local_files)

    _find_names: list[str] = []
    _tried_find: bool = False

    @rx.event
    def got_local_files(self, answer: dict):
        body = answer.get("body") if isinstance(answer, dict) and isinstance(answer.get("body"), dict) else {}
        files = {p: str(t) for p, t in (body.get("files") or {}).items()
                 if isinstance(p, str) and tf._ALLOWED_PATH.fullmatch(p) and ".." not in p.split("/")}
        if not files and not self._tried_find:
            # The path didn't resolve: look the test up by name in the project.
            self._tried_find = True
            return _local_call("find", {"project": self._run_ctx.get("project", ""), "names": self._find_names},
                               FixState.got_local_files)
        self._tried_find = False
        if not files:
            self.busy, self.stage = False, "pick"
            self.error = ("The failing test's file wasn't found in your checkout. Restart the runner "
                          "(python scripts/portal/local_runner.py) so it has the latest version, then try again.")
            return
        self._set_failure(self._failure, dict(list(files.items())[: tf.MAX_FILES]))
        return FixState.ask

    async def _load(self, read):
        """Read the failure and its code, then ask for a fix."""
        async with self:
            self.stage = "loading"
        loop = asyncio.get_running_loop()
        try:
            failure = await loop.run_in_executor(None, read)
            if not failure["project"]:
                raise tf.FixError("Which project this report is from couldn't be told, so its code can't be looked up. "
                                  "Use the report's link from the Dashboard or Slack instead.")
            async with self:
                ok, email = await self._allowed(failure["project"])
            if not ok:
                raise tf.FixError("That report couldn't be found.")
            files = await loop.run_in_executor(None, lambda: tf.locate(failure))
        except tf.FixError as e:
            async with self:
                self.busy, self.stage, self.error = False, "pick", str(e)
            return
        except Exception:
            async with self:
                self.busy, self.stage, self.error = False, "pick", "The failure couldn't be read. Try again shortly."
            return
        async with self:
            self._set_failure(failure, files)
        return FixState.ask

    def _set_failure(self, failure: dict, files: dict):
        if failure is not self._failure and failure.get("source") != "laptop":
            # Another failure (a report, an upload): the previous laptop run's
            # tests and its "passed on your laptop" don't apply to it. An
            # applied patch stays tracked (applied / _applied_patch) for Undo.
            self._run_ctx, self.on_laptop = {}, False
        self.retest_status, self.retest_note, self._retest_id = "", "", ""
        self._failure, self._original = failure, files
        self.title = ", ".join(c["name"] for c in failure["cases"][:3]) + (" …" if len(failure["cases"]) > 3 else "")
        self.where = " · ".join(x for x in (_project_label(failure["project"]) if failure["project"] else "",
                                            (failure["env"] or "").upper(), failure["test"]) if x)
        self.cases = [c["name"] for c in failure["cases"]]

    @rx.event(background=True)
    async def ask(self):
        """Ask the AI for a fix (again, with the person's hint, from Try again)."""
        async with self:
            failure, files, hint = self._failure, self._original, self.hint
            user = await self.get_state(UserState)
            user.refresh_grants()
            email = user.email
            limit = (db.AI_LIMITS["admin"] if user.is_admin else db.AI_LIMITS["user"] if user._team_keys
                     else db.AI_LIMITS["new"]) if email else 0
            if not failure or not email:
                self.busy = False
                return
            self.busy, self.stage, self.error = True, "loading", ""
        loop = asyncio.get_running_loop()
        try:
            reservation = await loop.run_in_executor(None, lambda: db.reserve_ai_question(email, limit))
        except db.AiLimitReached as e:
            async with self:
                self.busy, self.stage = False, "pick" if not self._fix else "review"
                self.error = f"You've used today's {e.limit} AI questions. They reset at midnight UTC."
            return
        try:
            fix = await loop.run_in_executor(None, lambda: tf.propose(failure, files, hint))
        except Exception:
            await loop.run_in_executor(None, lambda: db.release_ai_question(reservation))
            async with self:
                self.busy, self.stage = False, "pick" if not self._fix else "review"
                self.error = "The AI couldn't propose a fix just now. Try again shortly."
            return
        async with self:
            self._fix, self._changed, self.edited = fix, dict(fix["changed"]), False
            self.diagnosis, self.fault, self.confidence = fix["diagnosis"], fix["fault"], fix["confidence"]
            self.summary, self.verify = fix["summary"], fix["verify"]
            self.edit_notes = [f"{e['path']}: {e['why']}" for e in fix["edits"]]
            self.failed_edits = fix["failed_edits"]
            self.patch = fix["patch"]
            self.files = list(self._original)
            self.edit_path = next(iter(fix["changed"]), next(iter(self._original), ""))
            self.edit_text = self._changed.get(self.edit_path, self._original.get(self.edit_path, ""))
            self.pr_title = _pr_title(fix["summary"], self.cases)
            self.pr_url, self.pr_run_url = "", ""
            self.busy, self.stage = False, "review"
        return FixState.check_dupes

    # ---- reviewing and editing ----

    @rx.event
    def pick_file(self, path: str):
        if path in self._original:
            self.edit_path = path
            self.edit_text = self._changed.get(path, self._original[path])

    @rx.event
    def set_edit_text(self, value: str):
        if not self.edit_path:
            return
        value = value[:MAX_SOURCE_CHARS]
        self.edit_text = value
        if value == self._original[self.edit_path]:
            self._changed.pop(self.edit_path, None)
        else:
            self._changed = {**self._changed, self.edit_path: value}
        self.edited = True
        self.patch = tf.make_patch(self._original, self._changed)

    @rx.event
    def reset_file(self):
        if self.edit_path:
            proposed = self._fix.get("changed", {}).get(self.edit_path)
            self._changed = {k: v for k, v in self._changed.items() if k != self.edit_path}
            if proposed is not None:
                self._changed[self.edit_path] = proposed
            self.edit_text = self._changed.get(self.edit_path, self._original[self.edit_path])
            self.patch = tf.make_patch(self._original, self._changed)

    @rx.event
    def set_pr_title(self, value: str):
        self.pr_title = value[:100]

    @rx.event
    def back(self):
        self.stage, self.error = "pick", ""

    # ---- trying it on the laptop ----

    # Fix → rerun → PR, on the laptop: the reviewed fix is applied to the
    # checkout by the runner (it checks it like the PR workflow), the failed
    # tests run again, and the result shows here before a PR is opened.
    applied: bool = False
    retest_status: str = ""      # "" | applying | running | passed | failed
    retest_note: str = ""
    _applied_patch: str = ""

    def _rerun_target(self) -> tuple[str, str, list[str]]:
        """(project, env, test ids) the rerun runs: the failure's own, as it
        ran, never what the tab's pickers show now."""
        c = self._run_ctx
        ids = [r["id"] for r in c.get("results", [])] or [x["name"] for x in self._failure.get("cases", [])]
        return c.get("project") or self._failure.get("project", ""), c.get("env") or self._failure.get("env", ""), ids

    @rx.event
    async def apply_and_rerun(self):
        from tdi_portal.pages.run_tests import RunTestsState
        run = await self.get_state(RunTestsState)
        if run.local_status != "ready":
            return rx.toast.info("Pair the runner on your laptop first (How to run → On my laptop).")
        if not self.patch.strip():
            return
        project, env, ids = self._rerun_target()
        if not self.on_laptop or not project or env not in tr.env_options(project) or not ids:
            return rx.toast.error("This fix isn't from a run on your laptop, so there's nothing to rerun there. "
                                  "Copy the patch, or open the draft PR.")
        try:
            tf.check_patch(self.patch, project)
        except tf.FixError as e:
            return rx.toast.error(str(e))
        if run.live_active:
            return rx.toast.info("Wait for the current run to finish first.")
        self.retest_status, self.retest_note = "applying", ""
        if self.applied and self._applied_patch != self.patch:
            # A different version is applied: take it back first, then apply this one.
            return _local_call("undo", {}, FixState.reapply)
        if self.applied:
            return FixState.rerun
        return _local_call("apply", {"patch": self.patch}, FixState.got_applied)

    @rx.event
    def reapply(self, answer: dict):
        self.applied = False
        if not isinstance(answer, dict) or answer.get("status") != 200:
            self.retest_status, self.retest_note = "", "The earlier fix couldn't be undone. Undo it in your checkout with git."
            return
        return _local_call("apply", {"patch": self.patch}, FixState.got_applied)

    @rx.event
    def got_applied(self, answer: dict):
        body = answer.get("body") if isinstance(answer, dict) and isinstance(answer.get("body"), dict) else {}
        if not isinstance(answer, dict) or answer.get("status") != 200:
            self.retest_status = ""
            self.retest_note = str(body.get("error") or answer.get("error") or "The runner didn't apply the fix.")[:300]
            return
        self.applied, self._applied_patch = True, self.patch
        return FixState.rerun

    @rx.event
    async def rerun(self):
        """Run the failed tests again on the laptop, with the fix in place, on
        the failure's own project and environment."""
        from tdi_portal.pages.run_tests import RunTestsState
        project, env, ids = self._rerun_target()
        self.retest_status, self.retest_note = "running", "Running the failed tests on your laptop with the fix…"
        self._retest_count = len(ids)
        return RunTestsState.start_local(ids, project, env)

    _retest_id: str = ""
    _retest_count: int = 0

    @rx.event
    def undo(self):
        self.retest_note = ""
        return _local_call("undo", {}, FixState.got_undone)

    @rx.event
    def got_undone(self, answer: dict):
        if isinstance(answer, dict) and answer.get("status") == 200:
            self.applied, self._applied_patch, self.retest_status = False, "", ""
            return rx.toast.info("The fix was taken out of your checkout.")
        self.retest_note = "The fix couldn't be undone automatically. Undo it in your checkout with git."

    @rx.event
    def retest_done(self, passed: int, failed: int, state: str = "", exit_code: int = -1, total: int = 0, run_id: str = ""):
        """Called by the Run tests tab when the rerun ends (see RunTestsState).
        Verified only when pytest itself finished and succeeded (exit 0) and
        every test that was meant to run did: a stopped or interrupted rerun,
        or one where some tests never ran, isn't a pass."""
        if self.retest_status != "running":
            return
        if self._retest_id and run_id and run_id != self._retest_id:
            return  # a different run ended
        complete = state == "finished" and exit_code == 0 and failed == 0 and passed > 0 and passed >= max(total, 1)
        if state == "stopped":
            self.retest_status, self.retest_note = "failed", "The rerun was stopped before it finished, so the fix isn't verified."
            self.open = True
            return
        if complete:
            self.retest_status, self.retest_note = "passed", f"All {passed} passed with the fix. Open the draft PR when you're happy."
            self._retest_id = run_id
            # Back on the tab's results, not the dialog: the PR bar shows there too.
            return
        else:
            self.retest_status = "failed"
            self.retest_note = (f"{failed} still failing with the fix. Tell the AI what you saw and Try again, or edit it yourself."
                                if failed else f"Only {passed} of {total} ran, or pytest didn't finish (exit {exit_code}). "
                                "Check the runner's terminal." if passed else "Nothing ran. Check the runner's terminal.")
        self.open = True

    @rx.var
    def can_rerun(self) -> bool:
        return self.on_laptop and self.patch.strip() != "" and self.retest_status not in ("applying", "running")

    # ---- the draft PR ----

    @rx.event(background=True)
    async def open_pr(self):
        async with self:
            if self.pr_busy or not self._failure:
                return
            failure, fix, patch, title = self._failure, self._fix, self.patch, " ".join(self.pr_title.split())
            edited = self.edited
            user = await self.get_state(UserState)
            user.refresh_grants()
            project = failure["project"]
            team = team_for_project(project)
            if not user.can(Permission.TRIGGER_JOB) or not project or not user.can_trigger_team(team):
                return rx.toast.error(f"Opening a fix PR needs Trigger jobs on the {team.label} team. Ask a portal admin.")
            try:
                paths = tf.check_patch(patch, project)
            except tf.FixError as e:
                return rx.toast.error(str(e))
            if len(title) < 8:
                return rx.toast.error("Give the PR a title.")
            if self.dupes and not self.dupes_ack:
                return rx.toast.error("A fix for the same file is already open. Check it, or tick “Raise mine anyway”.")
            email = user.email
            base = failure.get("commit") or "main"
            branch = tf.branch_name(title, email, time.strftime("%m%d%H%M"))
            inputs = tf.dispatch_inputs(base, branch, title, tf.pr_body({**fix, "edits": fix.get("edits", [])}, failure, email, edited),
                                        patch, email)
            if len(inputs["patch_b64"]) > 60_000:
                return rx.toast.error("The change is too large to send as one fix PR (GitHub's input limit). Trim it, or open it by hand.")
            self.pr_busy = True
        loop = asyncio.get_running_loop()
        try:
            try:
                reservation = await loop.run_in_executor(None, lambda: db.reserve_run(email, gh.REPOS[0], tf.WORKFLOW, base, {
                    "branch": branch, "title": title, "files": ", ".join(paths), "project": project}))
            except db.RunLimitReached as e:
                return rx.toast.error(f"You've started {e.count} runs in the last hour (limit {db.RUNS_PER_HOUR}). Try again later.")
            except Exception:
                return rx.toast.error("The portal's database isn't reachable. Try again shortly.")
            error, run_url = "", ""
            try:
                started = await loop.run_in_executor(None, lambda: gh.dispatch_run(gh.REPOS[0], tf.WORKFLOW, "main", inputs))
                run_url = started["url"]
            except (gh.DispatchError, gh.GitHubError, gh.NotConnected) as e:
                error = str(e) or "GitHub isn't connected."
            except httpx.HTTPError as e:
                error = f"Couldn't reach GitHub: {type(e).__name__}"
            try:
                if error:
                    await loop.run_in_executor(None, lambda: db.release_run(reservation))
                else:
                    await loop.run_in_executor(None, lambda: db.finish_run(reservation, started.get("run_id"), run_url))
            except Exception:
                pass
            detail = error or f"draft PR {branch} · {', '.join(paths)}"[:480]
            try:
                await loop.run_in_executor(None, lambda: db.record_action(email, "fix_pr", gh.REPOS[0], tf.WORKFLOW, base,
                                                                          None, not error, detail))
            except Exception:
                pass
            if error:
                return rx.toast.error(error, duration=8000)
            async with self:
                self.pr_run_url, self.stage = run_url, "done"
                self.pr_branch = branch
                self.retest_note = ""
            return rx.toast.success("Opening the draft PR. It appears on GitHub in about a minute.", duration=6000)
        finally:
            async with self:
                self.pr_busy = False

    pr_branch: str = ""
    # Fix PRs (any unmerged branch) already changing the same files.
    dupes: list[dict] = []
    dupes_checked: bool = False
    dupes_ack: bool = False

    @rx.event(background=True)
    async def check_dupes(self):
        async with self:
            paths = list(dict.fromkeys(list(self._changed) or list(self._original)))
            tests = [r["id"] for r in self._run_ctx.get("results", [])] or self.cases
            self.dupes_checked, self.dupes_ack = False, False
        found = await asyncio.get_running_loop().run_in_executor(None, lambda: tf.existing_fixes(paths, tests))
        rows = []
        for f in found[:6]:
            when = time.strftime("%b %d", time.gmtime(f["when"])) if f["when"] else ""
            rows.append({"branch": f["branch"], "title": f["title"], "url": f["url"], "files": ", ".join(p.rsplit("/", 1)[-1] for p in f["files"]),
                         "who": " · ".join(x for x in (f["who"].split("@")[0], when) if x),
                         "same": "yes" if f["same_test"] else "", "portal": "yes" if f["portal"] else ""})
        async with self:
            self.dupes, self.dupes_checked = rows, True

    @rx.event
    def set_dupes_ack(self, value: bool):
        self.dupes_ack = bool(value)

    @rx.var
    def pr_blocked(self) -> bool:
        """A fix for the same files is open: confirm before raising another."""
        return len(self.dupes) > 0 and not self.dupes_ack

    @rx.var
    def pr_branch_url(self) -> str:
        return f"https://github.com/{gh.REPOS[0]}/pulls?q=is%3Apr+head%3A{self.pr_branch}" if self.pr_branch else ""

    @rx.var
    def has_change(self) -> bool:
        return self.patch.strip() != ""

    @rx.var
    def patch_lines(self) -> list[list[str]]:
        """[class, text] per diff line, for the coloured diff."""
        out = []
        for line in self.patch.splitlines()[:600]:
            kind = ("meta" if line.startswith(("diff ", "--- ", "+++ ", "\\")) else "hunk" if line.startswith("@@")
                    else "add" if line.startswith("+") else "del" if line.startswith("-") else "")
            out.append([kind, line])
        return out


def _local_call(op: str, payload: dict, callback):
    """Ask the laptop runner, through the browser (run_tests.LOCAL_JS)."""
    import json as _json
    from reflex_base.vars.base import Var
    from tdi_portal.pages.run_tests import LOCAL_JS, LOCAL_PORT
    port = "(Number(localStorage.getItem('tdi_runner_port')) || " + str(LOCAL_PORT) + ")"
    args = _json.dumps({"op": op, "payload": payload})
    return rx.call_function(Var(_js_expr=f"(() => {{ {LOCAL_JS} return window.__tdiRunner({{...{args}, port: {port}}}); }})"),
                            callback=callback)


_VERBS = ("fix", "update", "correct", "repair", "adjust", "use", "wait", "handle", "replace", "rename", "add", "remove", "make")


def _pr_title(summary: str, cases: list[str]) -> str:
    """The AI's one-line summary as a PR title; it already starts with a verb."""
    summary = " ".join(summary.split())
    if not summary:
        return f"Fix {cases[0]}" if cases else "Fix a failing test"
    return summary if summary.split(" ", 1)[0].lower().rstrip(":") in _VERBS else "Fix: " + summary


# ---- UI ----

def fix_card() -> rx.Component:
    """The tab's entry point, in the side column."""
    return rx.box(
        rx.hstack(rx.center(rx.icon("wrench", size=16), class_name="rt-qs-tile", style={"--c3": "var(--amber-3)", "--c11": "var(--amber-11)"}),
                  rx.box(rx.text("Fix a failing test", size="2", weight="bold"),
                         rx.text("From a report link, Slack link or HTML file", size="1", color=MUTED)), spacing="3", align="center"),
        rx.text("The AI reads the failure and the test's code, proposes a fix you can review and edit, and opens a draft PR.",
                size="2", color=MUTED, margin_top="8px"),
        rx.button(rx.icon("sparkles", size=14), "Fix a test", on_click=FixState.start, width="100%", margin_top="10px",
                  color_scheme="amber", variant="soft"),
        padding="16px", width="100%", **PANEL,
    )


def _pick() -> rx.Component:
    s = FixState
    return rx.vstack(
        rx.segmented_control.root(rx.segmented_control.item("Report or Slack link", value="link"),
                                  rx.segmented_control.item("Upload an HTML report", value="upload"),
                                  value=s.source_mode, on_change=s.set_source_mode, size="1"),
        rx.cond(
            s.source_mode == "upload",
            rx.upload.root(
                rx.vstack(rx.icon("file-up", size=22, color=MUTED), rx.text("Drop the HTML report here, or click to choose it", size="2"),
                          rx.text("The report a run produced (pytest-html or the card report), up to 20 MB.", size="1", color=MUTED),
                          align="center", spacing="1"),
                id=UPLOAD_ID, accept={"text/html": [".html", ".htm"]}, max_files=1, max_size=tf.MAX_UPLOAD_BYTES,
                on_drop=FixState.from_upload(rx.upload_files(upload_id=UPLOAD_ID)), class_name="rt-drop",
            ),
            rx.vstack(
                rx.input(value=s.link, on_change=s.set_link, width="100%", aria_label="Report link",
                         placeholder="https://tdi-devprod-portal.atko.ai/reports/ci/… or the report link from Slack"),
                rx.text("Any link to a CI report: the portal's, or the CloudFront one posted to Slack. The link's signature isn't needed or kept.",
                        size="1", color=MUTED),
                spacing="1", width="100%"),
        ),
        rx.text_area(value=s.hint, on_change=s.set_hint, placeholder="Optional: what you already know, e.g. “the Request button was renamed to Submit”",
                     width="100%", rows="2", aria_label="Hint for the AI"),
        rx.cond(s.error != "", rx.callout(s.error, icon="triangle-alert", color_scheme="red", size="1", width="100%")),
        rx.cond(s.source_mode == "link",
                rx.button(rx.icon("sparkles", size=14), "Find the fix", on_click=s.from_link, loading=s.busy, align_self="end")),
        spacing="3", width="100%",
    )


def _dupe_row(d) -> rx.Component:
    return rx.hstack(
        rx.icon(rx.cond(d["same"] == "yes", "copy-check", "git-branch"), size=14, flex_shrink="0",
                color=rx.cond(d["same"] == "yes", "var(--red-10)", "var(--amber-10)")),
        rx.box(rx.link(d["title"], href=d["url"], is_external=True, size="2", weight="medium"),
               rx.text(rx.code(d["branch"], variant="ghost"), " · changes ", d["files"],
                       rx.cond(d["who"] != "", rx.text(" · ", d["who"], as_="span"), ""), size="1", color=MUTED),
               min_width="0"),
        rx.cond(d["same"] == "yes", rx.badge("same test", color_scheme="red", variant="soft")),
        rx.cond(d["portal"] == "yes", rx.badge("from the portal", variant="soft", color_scheme="gray")),
        align="center", spacing="2", width="100%",
    )


def dupes_note() -> rx.Component:
    """Fix PRs already open for the same files (from the portal or not)."""
    s = FixState
    return rx.cond(
        s.dupes.length() > 0,
        rx.callout(
            rx.vstack(
                rx.text(rx.el.b("A fix for this may already be open."), " These unmerged branches change the same file:", size="2"),
                rx.foreach(s.dupes, _dupe_row),
                rx.el.label(rx.checkbox(checked=s.dupes_ack, on_change=s.set_dupes_ack, size="1"),
                            rx.text("It's a different fix: raise mine anyway", size="2"), class_name="rt-check"),
                spacing="2", width="100%"),
            icon="triangle-alert", color_scheme="amber", width="100%", margin_bottom="10px"),
        rx.cond(s.dupes_checked,
                rx.text(rx.icon("circle-check", size=12), " No open fix changes this file yet.", size="1", color=MUTED,
                        margin_bottom="6px", display="flex", align_items="center", gap="4px"),
                rx.text("Checking for open fixes to this file…", size="1", color=MUTED, margin_bottom="6px")),
    )


def pr_bar() -> rx.Component:
    """In the live results, after a rerun with the fix passed: raise the PR
    from there, without reopening the dialog."""
    s = FixState
    return rx.cond(
        (s.retest_status == "passed") & s.has_change & (s.stage != "done"),
        rx.box(
            rx.hstack(
                rx.icon("circle-check", size=18, color="var(--green-10)", flex_shrink="0"),
                rx.box(rx.text("The fix passed on your laptop", size="2", weight="bold"),
                       rx.text(s.title, size="1", color=MUTED, class_name="rt-ellipsis"), flex="1", min_width="0"),
                rx.button(rx.icon("eye", size=14), "Review", on_click=s.set_open(True), variant="soft", color_scheme="gray", size="2"),
                rx.button(rx.icon("git-pull-request-draft", size=14), "Open draft PR", on_click=s.open_pr, loading=s.pr_busy,
                          disabled=s.pr_blocked, size="2"),
                align="center", spacing="3", width="100%", wrap="wrap"),
            rx.box(dupes_note(), margin_top="8px"),
            class_name="rt-pr-bar"),
        rx.cond(s.stage == "done",
                rx.callout(rx.hstack(rx.text("Draft PR on its way: ", rx.code(s.pr_branch), size="2"),
                                     rx.link("Find it on GitHub", href=s.pr_branch_url, is_external=True, size="2"), spacing="2", wrap="wrap"),
                           icon="git-pull-request-draft", color_scheme="green", margin_top="12px", width="100%")),
    )


def _diff_line(line) -> rx.Component:
    return rx.el.div(line[1], class_name="rt-diff-" + line[0])


def _review() -> rx.Component:
    s = FixState
    fault_color = rx.match(s.fault, ("test", "green"), ("product", "red"), ("environment", "amber"), "gray")
    return rx.vstack(
        rx.box(
            rx.hstack(rx.badge(rx.match(s.fault, ("test", "The test needs a fix"), ("product", "Looks like a product bug"),
                                        ("environment", "Environment problem"), "Cause unclear"), color_scheme=fault_color, radius="full"),
                      rx.badge(s.confidence + " confidence", variant="soft", color_scheme="gray", radius="full"),
                      spacing="2", wrap="wrap"),
            rx.text(s.diagnosis, size="2", margin_top="8px"),
            rx.cond(s.fault == "product",
                    rx.callout("The test seems right and the product wrong, so no fix is proposed. File a bug from the Dashboard instead.",
                               icon="bug", color_scheme="red", size="1", margin_top="8px")),
            rx.cond(s.failed_edits.length() > 0,
                    rx.callout(rx.vstack(rx.text("Some proposed edits didn't match the code and were left out:", size="1"),
                                         rx.foreach(s.failed_edits, lambda x: rx.text("• " + x, size="1")), spacing="0"),
                               icon="info", color_scheme="amber", size="1", margin_top="8px")),
            class_name="rt-fix-box"),
        rx.cond(s.has_change, rx.vstack(
            rx.hstack(rx.text("Proposed change", size="2", weight="bold"), rx.spacer(),
                      rx.cond(s.edited, rx.badge("edited by you", color_scheme="blue", variant="soft")),
                      rx.icon_button(rx.icon("copy", size=13), on_click=copy_to_clipboard(s.patch), variant="ghost", size="1",
                                     aria_label="Copy the patch"),
                      align="center", width="100%"),
            rx.box(rx.foreach(s.patch_lines, _diff_line), class_name="rt-diff"),
            rx.foreach(s.edit_notes, lambda n: rx.text("• " + n, size="1", color=MUTED)),
            spacing="2", width="100%")),
        rx.el.details(
            rx.el.summary(rx.icon("pencil", size=14), "Edit the code yourself", class_name="rt-sum"),
            rx.vstack(
                rx.hstack(rx.select.root(rx.select.trigger(class_name="rt-mono", aria_label="File"),
                                         rx.select.content(rx.foreach(s.files, lambda f: rx.select.item(f, value=f))),
                                         value=s.edit_path, on_change=s.pick_file, size="1"),
                          rx.button("Back to the AI's version", on_click=s.reset_file, variant="ghost", size="1", color_scheme="gray"),
                          spacing="2", wrap="wrap"),
                rx.text_area(value=s.edit_text, on_change=s.set_edit_text, class_name="rt-code", rows="22", width="100%",
                             spell_check=False, aria_label="The file's code"),
                spacing="2", width="100%", margin_top="8px"),
            margin_top="4px"),
        rx.cond(s.verify != "", rx.text(rx.el.b("Check it: "), s.verify, size="2", color=MUTED)),
        rx.hstack(rx.input(value=s.hint, on_change=s.set_hint, placeholder="Not right? Tell the AI what to change…", flex="1",
                           aria_label="Hint for another try"),
                  rx.button(rx.icon("refresh-cw", size=14), "Try again", on_click=s.ask, loading=s.busy, variant="soft"),
                  spacing="2", width="100%"),
        rx.cond(s.error != "", rx.callout(s.error, icon="triangle-alert", color_scheme="red", size="1", width="100%")),
        rx.cond(s.has_change & s.on_laptop, rx.box(
            rx.hstack(rx.text("Try the fix on your laptop", size="2", weight="bold"), rx.spacer(),
                      rx.cond(s.applied, rx.badge("applied to your checkout", color_scheme="blue", variant="soft")),
                      align="center", width="100%"),
            rx.text("Applies this change to your checkout and runs the failed tests again, before any PR.", size="1", color=MUTED),
            rx.hstack(
                rx.button(rx.cond(s.retest_status == "running", rx.spinner(size="1"), rx.icon("play", size=14)),
                          rx.cond(s.applied, "Run the failed tests again", "Apply the fix and rerun"),
                          on_click=s.apply_and_rerun, disabled=~s.can_rerun),
                rx.cond(s.applied, rx.button(rx.icon("undo-2", size=14), "Undo the fix", on_click=s.undo, variant="soft", color_scheme="gray")),
                spacing="2", wrap="wrap", margin_top="8px"),
            rx.cond(s.retest_note != "",
                    rx.callout(s.retest_note, size="1", margin_top="8px",
                               icon=rx.match(s.retest_status, ("passed", "circle-check"), ("failed", "circle-x"), "info"),
                               color_scheme=rx.match(s.retest_status, ("passed", "green"), ("failed", "red"), "blue"))),
            class_name="rt-fix-box", width="100%")),
        rx.cond(s.has_change, rx.box(
            dupes_note(),
            rx.hstack(rx.text("Draft pull request", size="2", weight="bold"), rx.spacer(),
                      rx.cond(s.retest_status == "passed", rx.badge(rx.icon("circle-check", size=12), "passed on your laptop",
                                                                    color_scheme="green", variant="soft")),
                      align="center", width="100%"),
            rx.input(value=s.pr_title, on_change=s.set_pr_title, width="100%", margin_top="6px", aria_label="PR title"),
            rx.hstack(
                rx.button(rx.icon("git-pull-request-draft", size=14), "Open draft PR", on_click=s.open_pr, loading=s.pr_busy,
                          disabled=s.pr_blocked),
                rx.button(rx.icon("copy", size=14), "Copy patch", on_click=copy_to_clipboard(s.patch), variant="soft", color_scheme="gray"),
                spacing="2", wrap="wrap", margin_top="8px"),
            rx.text("The PR is a draft on a new portal-fix/ branch, against the commit that failed. It only changes files under bot_tests/; "
                    "someone reviews and merges it as usual.", size="1", color=MUTED, margin_top="6px"),
            class_name="rt-fix-box", width="100%")),
        rx.button("← Pick another failure", on_click=s.back, variant="ghost", size="1", color_scheme="gray", align_self="start"),
        spacing="3", width="100%",
    )


def _done() -> rx.Component:
    s = FixState
    return rx.vstack(
        rx.callout("The draft PR is being opened on a new branch. It shows on GitHub in about a minute.", icon="git-pull-request-draft",
                   color_scheme="green", width="100%"),
        rx.code(s.pr_branch),
        rx.hstack(
            rx.link(rx.button(rx.icon("external-link", size=14), "Find the PR", variant="soft"), href=s.pr_branch_url, is_external=True),
            rx.cond(s.pr_run_url != "", rx.link(rx.button("The job opening it", variant="ghost", color_scheme="gray"),
                                                href=s.pr_run_url, is_external=True)),
            spacing="2"),
        rx.button("Fix another test", on_click=FixState.start, variant="ghost", size="1", align_self="start"),
        spacing="3", width="100%",
    )


def fix_dialog() -> rx.Component:
    s = FixState
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.hstack(rx.icon("wrench", size=18), "Fix a failing test", align="center", spacing="2")),
            rx.cond(s.title != "", rx.text(s.title, " · ", s.where, size="2", color=MUTED, class_name="rt-ellipsis",
                                           display=rx.cond(s.stage == "pick", "none", "block"))),
            rx.box(
                rx.match(
                    s.stage,
                    ("loading", rx.center(rx.vstack(rx.spinner(size="3"), rx.text("Reading the failure and the test's code, then asking the AI…",
                                                                                   size="2", color=MUTED), align="center"),
                                          min_height="220px")),
                    ("review", _review()),
                    ("done", _done()),
                    _pick(),
                ),
                margin_top="12px"),
            rx.dialog.close(rx.icon_button(rx.icon("x", size=16), variant="ghost", color_scheme="gray", aria_label="Close",
                                           class_name="rt-dialog-x")),
            max_width="980px", width="96vw", max_height="92vh", overflow_y="auto",
        ),
        open=s.open, on_open_change=s.set_open,
    )


FIX_CSS = """
.rt-fix-box{padding:12px 14px;border-radius:10px;border:1px solid var(--gray-a5);background:var(--gray-a2);width:100%}
.rt-diff{border:1px solid var(--gray-a5);border-radius:8px;background:var(--color-panel-solid);font-family:var(--code-font-family);
  font-size:12px;line-height:1.55;max-height:360px;overflow:auto;white-space:pre;padding:6px 0;width:100%}
.rt-diff>div{padding:0 10px}
.rt-diff-add{background:var(--green-a3);color:var(--green-11)}
.rt-diff-del{background:var(--red-a3);color:var(--red-11)}
.rt-diff-hunk{color:var(--blue-11);background:var(--blue-a2)}
.rt-diff-meta{color:var(--gray-10);font-weight:600}
.rt-code textarea,.rt-code{font-family:var(--code-font-family)!important;font-size:12px!important;line-height:1.55!important;white-space:pre}
.rt-drop{border:2px dashed var(--gray-a6);border-radius:12px;padding:26px;cursor:pointer;width:100%;background:var(--gray-a2)}
.rt-drop:hover{border-color:var(--amber-8);background:var(--amber-a2)}
.rt-pr-bar{margin-top:12px;padding:12px 14px;border-radius:10px;border:1px solid var(--green-6);background:var(--green-a2)}
.rt-dialog-x{position:absolute;top:14px;right:14px}
"""
