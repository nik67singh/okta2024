"""Tests for the GitHub Actions data module on the GitHub App.

GitHub is replaced by an httpx.MockTransport and the App by a stub, so no
network, AWS or App secret is needed.
"""

from datetime import datetime, timedelta, timezone

import time
import httpx
import pytest

from tdi_portal import github_actions as gh
from tdi_portal import github_app

REPO = gh.REPOS[0]
WORKFLOW = "okta-one-smoke.yml"
WORKFLOW_FILE = """name: Okta One - Smoke
on:
  workflow_dispatch:
    inputs:
      test_env:
        type: choice
        default: uat
        options:
          - dev
          - uat
  workflow_call:
"""


def _iso(minutes_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(run_id: int, workflow: str = WORKFLOW, event: str = "workflow_dispatch") -> dict:
    # Dated relative to now so they stay inside the fetch window; a higher id
    # is a newer run, so the cache's newest-first order is meaningful.
    return {"id": run_id, "path": f".github/workflows/{workflow}", "name": "Okta One - Smoke", "event": event,
            "status": "completed", "conclusion": "success", "run_attempt": 1, "head_branch": "main",
            "actor": {"login": "someone"}, "created_at": _iso(100 - run_id), "run_started_at": _iso(100 - run_id),
            "updated_at": _iso(96 - run_id), "html_url": f"https://github.com/{REPO}/actions/runs/{run_id}"}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    # Module-level caches would leak between tests.
    monkeypatch.setattr(gh, "_runs", [])
    monkeypatch.setattr(gh, "_runs_loaded_at", 0.0)
    monkeypatch.setattr(gh, "_runs_meta", {})
    monkeypatch.setattr(gh, "_jobs_cache", {})
    monkeypatch.setattr(gh, "_repo_meta", {})
    monkeypatch.setattr(gh, "_token", None)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    # No local gh login unless a test sets GITHUB_TOKEN: results mustn't depend
    # on whether the machine running the tests is logged in to gh.
    monkeypatch.setattr(gh.shutil, "which", lambda _: None)
    monkeypatch.setenv("TDI_GITHUB_APP_SECRET_ARN", "arn:aws:secretsmanager:us-west-2:0:secret:test")
    monkeypatch.setattr(github_app, "installation_token", lambda: "app-token")


def github(monkeypatch, contents_status: int = 200, dispatch_status: int = 204, seen: list | None = None):
    """Route _client() to a fake GitHub. seen collects (method, path, auth, json)."""
    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append((req.method, req.url.path, req.headers.get("authorization"), req.content))
        path = req.url.path
        if path == f"/repos/{REPO}":
            return httpx.Response(200, json={"default_branch": "main"})
        if path.startswith(f"/repos/{REPO}/contents/.github/workflows/"):
            if contents_status != 200:
                return httpx.Response(contents_status, json={"message": "Resource not accessible by integration"})
            name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, text=WORKFLOW_FILE) if name == WORKFLOW else httpx.Response(404)
        if path == f"/repos/{REPO}/actions/workflows":
            return httpx.Response(200, json={"workflows": [
                {"path": f".github/workflows/{WORKFLOW}", "state": "active"},
                {"path": ".github/workflows/external-cs-prod-chat-smoke.yml", "state": "active"},
                {"path": ".github/workflows/udp-smoke.yml", "state": "disabled_manually"},
                {"path": ".github/workflows/not-tracked.yml", "state": "active"},
            ]})
        if path == f"/repos/{REPO}/actions/runs":
            if req.url.params.get("page") not in (None, "1"):
                return httpx.Response(200, json={"total_count": 2, "workflow_runs": []})
            return httpx.Response(200, json={"total_count": 2, "workflow_runs": [run(2), run(1, event="schedule")]})
        if path.endswith("/jobs"):
            return httpx.Response(200, json={"jobs": []})
        if path.endswith("/dispatches"):
            return httpx.Response(dispatch_status, json={"html_url": f"https://github.com/{REPO}/actions/runs/99"}
                                  if dispatch_status == 200 else {"message": "nope"})
        return httpx.Response(404)

    real = httpx.Client

    def client(**kwargs):
        return real(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(gh.httpx, "Client", client)


# ---- source ----


def test_app_is_the_source_when_configured():
    assert gh.source() == "app"
    assert gh._bearer() == "app-token"


def test_local_token_when_no_app(monkeypatch):
    monkeypatch.delenv("TDI_GITHUB_APP_SECRET_ARN")
    monkeypatch.setenv("GITHUB_TOKEN", "local")
    assert gh.source() == "token" and gh._bearer() == "local"


def test_not_connected_without_app_or_token(monkeypatch):
    monkeypatch.delenv("TDI_GITHUB_APP_SECRET_ARN")
    monkeypatch.setattr(gh.shutil, "which", lambda _: None)
    assert gh.source() == "" and not gh.is_configured()
    with pytest.raises(gh.NotConnected):
        gh._bearer()


def test_app_not_installed_is_a_clear_error(monkeypatch):
    def fail():
        raise github_app.AppNotInstalled(0, "none")
    monkeypatch.setattr(github_app, "installation_token", fail)
    with pytest.raises(gh.GitHubError, match="isn't installed"):
        gh._bearer()


# ---- reading runs ----


def test_runs_are_read_with_the_app_token(monkeypatch):
    seen = []
    github(monkeypatch, seen=seen)
    runs, meta = gh.get_runs(force=True)
    assert meta["source"] == "app" and meta["contents"] is True
    assert [r["id"] for r in runs] == [2, 1]
    assert {auth for _, _, auth, _ in seen} == {"Bearer app-token"}
    assert meta["triggers"][WORKFLOW]["events"] == ["workflow_dispatch", "workflow_call"]


def test_without_contents_read_files_are_skipped_after_one_try(monkeypatch):
    seen = []
    github(monkeypatch, contents_status=403, seen=seen)
    runs, meta = gh.get_runs(force=True)
    assert meta["contents"] is False and meta["triggers"] == {}
    assert len(runs) == 2  # runs still load
    assert sum("/contents/" in path for _, path, _, _ in seen) == 1


def test_never_run_workflows_are_listed_without_contents_read(monkeypatch):
    # Only the Actions API is needed: active, tracked files, in WORKFLOW_PROJECTS order.
    github(monkeypatch, contents_status=403)
    _, meta = gh.get_runs(force=True)
    assert meta["workflows"] == [WORKFLOW, "external-cs-prod-chat-smoke.yml"]


def test_contents_hidden_as_404_also_counts_as_unreadable(monkeypatch):
    github(monkeypatch, contents_status=404)
    _, meta = gh.get_runs(force=True)
    assert meta["contents"] is False


# ---- starting runs ----


def test_dispatch_is_on_by_default():
    assert gh.DISPATCH_ENABLED


def test_dispatch_sends_inputs_with_the_app_token(monkeypatch):
    seen = []
    github(monkeypatch, dispatch_status=200, seen=seen)
    url = gh.dispatch(REPO, WORKFLOW, "main", {"test_env": "dev"})
    assert url.endswith("/actions/runs/99")
    method, path, auth, body = seen[-1]
    assert (method, path, auth) == ("POST", f"/repos/{REPO}/actions/workflows/{WORKFLOW}/dispatches", "Bearer app-token")
    assert b'"inputs":{"test_env":"dev"}' in body.replace(b" ", b"")


def test_dispatch_with_no_inputs_uses_defaults(monkeypatch):
    # The form sends nothing when the file can't be read; GitHub fills defaults.
    seen = []
    github(monkeypatch, seen=seen)
    gh.dispatch(REPO, WORKFLOW, "main", {})
    assert b'"inputs":{}' in seen[-1][3].replace(b" ", b"")


def test_dispatch_refuses_untracked_workflows_and_bad_refs(monkeypatch):
    github(monkeypatch)
    with pytest.raises(gh.DispatchError, match="isn't one the portal tracks"):
        gh.dispatch(REPO, "something-else.yml", "main", {})
    with pytest.raises(gh.DispatchError, match="branch name"):
        gh.dispatch(REPO, WORKFLOW, "main; rm -rf /", {})


def test_dispatch_403_names_the_missing_permission(monkeypatch):
    github(monkeypatch, dispatch_status=403)
    with pytest.raises(gh.DispatchError, match="Actions: write"):
        gh.dispatch(REPO, WORKFLOW, "main", {})


def test_dispatch_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(gh, "DISPATCH_ENABLED", False)
    with pytest.raises(gh.DispatchError, match="switched off"):
        gh.dispatch(REPO, WORKFLOW, "main", {})


# ---- the page's server-side permission check ----


class _Stand(dict):
    """Just enough of ActionsState for start_run: attributes, `async with
    self` and get_state. Reflex state can't have its methods patched."""
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.mark.parametrize("permission, on_team, allowed", [
    (True, True, True),     # Trigger jobs + owning team
    (True, False, False),   # Trigger jobs, but another team's workflow
    (False, True, False),   # no Trigger jobs
])
def test_start_run_checks_trigger_permission_and_team(monkeypatch, permission, on_team, allowed):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    calls, recorded = [], []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a) or {"url": "https://github.com/x/actions/runs/1", "run_id": 1})
    from tdi_portal import db
    monkeypatch.setattr(db, "reserve_run", lambda *a: recorded.append(("reserve", *a)) or 7)
    monkeypatch.setattr(db, "finish_run", lambda *a: recorded.append(("finish", *a)))
    monkeypatch.setattr(db, "release_run", lambda *a: recorded.append(("release", *a)))
    assert gh.workflow_team(WORKFLOW).key == "okta_one"  # okta-one-smoke.yml belongs to Okta One

    class User:
        email = "me@okta.com"

        def refresh_grants(self):
            pass

        def can(self, p):
            return permission

        def can_trigger_team(self, team):
            return permission and on_team and team.key == "okta_one"

    async def get_state(cls):
        return User()

    state = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={},
                   run_error="", run_open=True)
    state["get_state"] = get_state
    state["_run_spec"] = lambda: []
    asyncio.run(ActionsState.event_handlers["start_run"].fn(state))
    assert bool(calls) is allowed
    if allowed:
        assert calls[0] == (REPO, WORKFLOW, "main", {})  # no inputs without Contents: read
        assert state.run_open is False
        assert recorded == [("reserve", "me@okta.com", REPO, WORKFLOW, "main", {}),
                            ("finish", 7, 1, "https://github.com/x/actions/runs/1")]
    elif permission:
        assert "Okta One team" in state.run_error
    else:
        assert "permission" in state.run_error


# ---- polling ----


@pytest.fixture
def poll_state(monkeypatch):
    for name, value in (("_full_loaded_at", 0.0), ("_polled_at", 0.0), ("_etags", {})):
        monkeypatch.setattr(gh, name, value)


def poll_github(monkeypatch, answers: list, seen: list):
    """Newest-page answers in order: a list of runs (200 + ETag) or 304."""
    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.url.path, req.headers.get("if-none-match")))
        if req.url.path.endswith("/jobs"):
            return httpx.Response(200, json={"jobs": []})
        answer = answers.pop(0)
        if answer == 304:
            return httpx.Response(304)
        return httpx.Response(200, json={"workflow_runs": answer}, headers={"etag": f'W/"{len(seen)}"'})

    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def loaded(monkeypatch, runs: list[dict]):
    # A cache as a full read leaves it, a moment ago.
    monkeypatch.setattr(gh, "_runs", [gh._run(REPO, r) for r in runs])
    monkeypatch.setattr(gh, "_runs_loaded_at", gh.time.time())
    monkeypatch.setattr(gh, "_full_loaded_at", gh.time.time())
    monkeypatch.setattr(gh, "_runs_meta", {"source": "app", "as_of": 0.0})


def test_poll_merges_new_and_changed_runs(monkeypatch, poll_state):
    queued = {**run(5), "status": "in_progress", "conclusion": None}
    loaded(monkeypatch, [queued, run(4)])
    seen = []
    poll_github(monkeypatch, [[run(6), run(5), run(4)]], seen)
    changed, meta = gh.poll()
    assert changed and meta["as_of"] > 0
    assert [r["id"] for r in gh._runs] == [6, 5, 4]
    assert next(r for r in gh._runs if r["id"] == 5)["conclusion"] == "success"  # updated in place
    assert seen[0] == (f"/repos/{REPO}/actions/runs", None)  # first poll: no ETag yet


def test_poll_sends_etag_and_304_changes_nothing(monkeypatch, poll_state):
    loaded(monkeypatch, [run(4)])
    seen = []
    poll_github(monkeypatch, [[run(4)], 304], seen)
    gh.poll()
    monkeypatch.setattr(gh, "_polled_at", 0.0)  # next minute
    before = list(gh._runs)
    changed, _ = gh.poll()
    assert not changed and gh._runs == before
    assert seen[-1][1] == 'W/"1"'  # conditional request with the last ETag


def test_unchanged_page_is_not_a_change(monkeypatch, poll_state):
    loaded(monkeypatch, [run(4)])
    poll_github(monkeypatch, [[run(4)]], [])
    assert gh.poll()[0] is False


def test_polls_within_a_minute_share_one_call(monkeypatch, poll_state):
    loaded(monkeypatch, [run(4)])
    seen = []
    poll_github(monkeypatch, [[run(4)]], seen)
    gh.poll()
    gh.poll()
    gh.poll()
    assert len([p for p, _ in seen if p.endswith("/actions/runs")]) == 1


def test_stale_cache_gets_a_full_read(monkeypatch, poll_state):
    loaded(monkeypatch, [run(4)])
    monkeypatch.setattr(gh, "_full_loaded_at", gh.time.time() - gh.FULL_REFRESH_SECONDS - 1)
    calls = []
    monkeypatch.setattr(gh, "get_runs", lambda force=False: calls.append(force) or (gh._runs, gh._runs_meta))
    gh.poll()
    assert calls == [True]


def test_merge_keeps_job_data_for_the_same_attempt():
    gh._runs = [{**gh._run(REPO, {**run(5), "status": "in_progress", "conclusion": None}), "jobs": [{"name": "a"}], "queue_s": 3.0}]
    gh._merge([gh._run(REPO, run(5))])
    assert gh._runs[0]["jobs"] == [{"name": "a"}] and gh._runs[0]["conclusion"] == "success"


# ---- Copilot review on PR 22 ----


@pytest.mark.parametrize("exc", [__import__("urllib.error").error.URLError("no route"), TimeoutError("slow")])
def test_app_sign_in_network_failure_becomes_github_error(monkeypatch, exc):
    # urllib raises URLError/TimeoutError (both OSError), not httpx.HTTPError;
    # the page handlers only catch GitHubError/httpx, so it must be converted.
    def fail():
        raise exc
    monkeypatch.setattr(github_app, "installation_token", fail)
    with pytest.raises(gh.GitHubError, match="Couldn't reach GitHub"):
        gh._bearer()


def test_quiet_poll_keeps_cache_fresh_but_not_as_of(monkeypatch, poll_state):
    loaded(monkeypatch, [run(4)])
    monkeypatch.setattr(gh, "_runs_loaded_at", gh.time.time() - gh.RUNS_TTL_SECONDS - 5)  # would expire
    gh._runs_meta["as_of"] = 123.0
    poll_github(monkeypatch, [304], [])
    changed, meta = gh.poll()
    assert not changed and meta["as_of"] == 123.0
    assert gh.time.time() - gh._runs_loaded_at < 2  # fresh again: no full read for the next viewer


class _Session(dict):
    """Enough of ActionsState for the poll handler (Reflex state can't be patched)."""
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _run_poll(monkeypatch, session, changed, meta, runs, allowed=None):
    import asyncio
    from tdi_portal.pages.github_actions import PROJECT_IDS, ActionsState
    monkeypatch.setattr(gh, "poll", lambda: (changed, meta))
    monkeypatch.setattr(gh, "_runs", runs)

    async def _allowed():
        return list(PROJECT_IDS if allowed is None else allowed)
    session["_allowed"] = _allowed
    session["_visible"] = lambda r: ActionsState._visible(session, r)
    session["_rescope"] = lambda a: ActionsState._rescope(session, a)
    session["_apply"] = lambda r, m: ActionsState._apply(session, r, m)
    asyncio.run(ActionsState.event_handlers["poll"].fn(session))


def _session(**kw):
    base = dict(loaded=True, loading=False, connected=True, error="", _as_of=100.0, _runs=[], source="app",
                project="okta_one", allowed_projects=[],
                _triggers={}, _default_branch={}, contents=False, _present=["old.yml"], loaded_at="")
    return _Session({**base, **kw})


def test_viewer_syncs_when_another_viewer_already_updated_the_cache(monkeypatch):
    s = _session()
    newer = [gh._run(REPO, run(9))]
    _run_poll(monkeypatch, s, False, {"as_of": 200.0, "source": "app", "workflows": [WORKFLOW]}, newer)
    assert [r["id"] for r in s._runs] == [9] and s._as_of == 200.0


def test_viewer_up_to_date_is_left_alone(monkeypatch):
    from tdi_portal.pages.github_actions import PROJECT_IDS
    mine = gh._run(REPO, run(5))
    s = _session(_as_of=200.0, _runs=[mine], allowed_projects=list(PROJECT_IDS))
    _run_poll(monkeypatch, s, False, {"as_of": 200.0}, [gh._run(REPO, run(9))])
    assert s._runs == [mine]  # same access, nothing newer: untouched


def test_poll_applies_metadata_from_a_full_read(monkeypatch):
    # Contents: read granted since the tab opened; the hourly full read sees it.
    s = _session()
    meta = {"as_of": 300.0, "source": "app", "contents": True, "workflows": [],
            "triggers": {WORKFLOW: {"events": ["workflow_dispatch"], "crons": [], "inputs": []}},
            "default_branch": {REPO: "main"}}
    _run_poll(monkeypatch, s, True, meta, [])
    assert s.contents is True and WORKFLOW in s._triggers and s._default_branch == {REPO: "main"}
    assert s._present == []  # an empty list clears the old one


# ---- local fallback for workflow files ----


def _two_tokens(monkeypatch, local_token="local-token"):
    """App token can't read contents (403); the local token can."""
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        auth = req.headers.get("authorization")
        seen.append((req.url.path, auth))
        path = req.url.path
        if path == f"/repos/{REPO}":
            return httpx.Response(200, json={"default_branch": "main"})
        if "/contents/.github/workflows/" in path:
            if auth != f"Bearer {local_token}":
                return httpx.Response(403, json={"message": "Resource not accessible by integration"})
            return httpx.Response(200, text=WORKFLOW_FILE) if path.endswith(WORKFLOW) else httpx.Response(404)
        if path == f"/repos/{REPO}/actions/workflows":
            return httpx.Response(200, json={"workflows": [{"path": f".github/workflows/{WORKFLOW}", "state": "active"}]})
        if path == f"/repos/{REPO}/actions/runs":
            return httpx.Response(200, json={"total_count": 0, "workflow_runs": []})
        return httpx.Response(404)

    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return seen


def test_local_login_reads_workflow_files_when_the_app_cannot(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "local-token")
    seen = _two_tokens(monkeypatch)
    _, meta = gh.get_runs(force=True)
    assert meta["source"] == "app" and meta["contents"] is True
    assert [i["name"] for i in meta["triggers"][WORKFLOW]["inputs"]] == ["test_env"]
    # Runs and repo info still go through the App; only files use the local login.
    assert {a for p, a in seen if "/contents/" not in p} == {"Bearer app-token"}


def test_no_local_fallback_without_a_local_login(monkeypatch):
    monkeypatch.setattr(gh.shutil, "which", lambda _: None)
    _two_tokens(monkeypatch)
    _, meta = gh.get_runs(force=True)
    assert meta["contents"] is False and meta["triggers"] == {}


def test_local_fallback_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "local-token")
    monkeypatch.setattr(gh, "LOCAL_FILES_FALLBACK", False)
    _two_tokens(monkeypatch)
    _, meta = gh.get_runs(force=True)
    assert meta["contents"] is False


# ---- project access ----


def test_can_see_team_rules():
    from tdi_portal.auth import UserState
    from tdi_portal.roles import Role, all_teams, team_by_key
    Team = type("T", (), {"EXTERNAL_CS": team_by_key("external_cs"), "OKTA_ONE": team_by_key("okta_one")})

    def user(email, role, teams):
        u = UserState(_reflex_internal_init=True)
        u._email, u._role, u._team_keys = email, role.value, teams
        return u
    admin = user("a@okta.com", Role.ADMIN, [])
    member = user("m@okta.com", Role.USER, ["external_cs"])
    anonymous = user("", Role.USER, ["external_cs"])
    assert all(admin.can_see_team(t) for t in all_teams())
    assert member.can_see_team(Team.EXTERNAL_CS) and not member.can_see_team(Team.OKTA_ONE)
    assert not any(anonymous.can_see_team(t) for t in all_teams())


def test_poll_keeps_only_allowed_projects(monkeypatch):
    s = _session()
    runs = [{**gh._run(REPO, run(9)), "project": "okta_one"},
            {**gh._run(REPO, run(8, workflow="external-cs-eval-tests.yml")), "project": "external_cs"}]
    _run_poll(monkeypatch, s, True, {"as_of": 200.0, "source": "app"}, runs, allowed=["external_cs"])
    assert [r["project"] for r in s._runs] == ["external_cs"]
    assert s.project == "external_cs"  # moved off a project the user can't see


def test_poll_with_no_team_access_shows_nothing(monkeypatch):
    s = _session(_runs=["stale"])
    _run_poll(monkeypatch, s, True, {"as_of": 200.0}, [gh._run(REPO, run(9))], allowed=[])
    assert s._runs == [] and s.allowed_projects == []


def test_every_project_maps_to_a_team():
    from tdi_portal.pages.github_actions import PROJECT_IDS
    from tdi_portal.roles import team_for_project
    assert {p: team_for_project(p).key for p in PROJECT_IDS} == {
        "okta_one": "okta_one", "okta_one_studio": "okta_one_studio", "okta_one_udp": "udp",
        "external_cs": "external_cs", "infra": "devprod"}


# ---- Copilot review on 90e2637 ----


def _runs_for(*projects):
    out = []
    for i, proj in enumerate(projects):
        wf = next(w for w, p in gh.WORKFLOW_PROJECTS.items() if p == proj)
        out.append({**gh._run(REPO, run(30 + i, workflow=wf)), "project": proj})
    return out


def test_losing_a_team_rescopes_even_if_github_has_nothing_new(monkeypatch):
    # The session had Okta One + External CS; Okta One was removed. A quiet
    # poll (nothing changed upstream) must still drop Okta One right away.
    runs = _runs_for("okta_one", "external_cs")
    s = _session(_runs=list(runs), project="okta_one", allowed_projects=["okta_one", "external_cs"], _as_of=500.0,
                 loaded_at="10:00 UTC")
    _run_poll(monkeypatch, s, False, {"as_of": 500.0}, runs, allowed=["external_cs"])
    assert [r["project"] for r in s._runs] == ["external_cs"]
    assert s.project == "external_cs" and s.allowed_projects == ["external_cs"]


def test_losing_a_team_rescopes_even_if_the_poll_fails(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    runs = _runs_for("okta_one", "external_cs")
    monkeypatch.setattr(gh, "_runs", runs)  # the shared cache, as a real session has
    s = _session(_runs=list(runs), project="okta_one", allowed_projects=["okta_one", "external_cs"],
                 loaded_at="10:00 UTC")

    def boom():
        raise gh.GitHubError("GitHub is down")
    monkeypatch.setattr(gh, "poll", boom)

    async def _allowed():
        return ["external_cs"]
    s["_allowed"] = _allowed
    s["_visible"] = lambda r: ActionsState._visible(s, r)
    s["_rescope"] = lambda a: ActionsState._rescope(s, a)
    asyncio.run(ActionsState.event_handlers["poll"].fn(s))
    assert [r["project"] for r in s._runs] == ["external_cs"] and s.project == "external_cs"
    assert "down" in s.error


def test_refresh_grants_reads_the_database(monkeypatch):
    from tdi_portal import db
    from tdi_portal.auth import UserState
    from tdi_portal.roles import Role, team_by_key
    Team = type("T", (), {"EXTERNAL_CS": team_by_key("external_cs"), "OKTA_ONE": team_by_key("okta_one")})
    u = UserState(_reflex_internal_init=True)
    u._email, u._role, u._team_keys, u._permission_keys = "x@okta.com", Role.USER.value, ["okta_one"], ["trigger_job"]
    monkeypatch.setattr(db, "get_grants", lambda email: (["external_cs"], []))  # an admin changed it
    u.refresh_grants()
    assert u.can_see_team(Team.EXTERNAL_CS) and not u.can_see_team(Team.OKTA_ONE)
    assert not u.can_trigger_team(Team.EXTERNAL_CS)  # Trigger jobs was revoked too


def test_refresh_grants_for_anonymous_clears_everything(monkeypatch):
    from tdi_portal import db
    from tdi_portal.auth import UserState
    u = UserState(_reflex_internal_init=True)
    u._email, u._team_keys, u._permission_keys = "", ["okta_one"], ["trigger_job"]
    monkeypatch.setattr(db, "get_grants", lambda email: pytest.fail("no DB read without a verified email"))
    u.refresh_grants()
    assert u._team_keys == [] and u._permission_keys == []


def test_start_run_uses_current_grants(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    calls, refreshed = [], []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a) or {"url": "u", "run_id": None})

    class User:
        revoked = False

        def refresh_grants(self):
            refreshed.append(1)
            User.revoked = True  # the DB says Trigger jobs was removed

        def can(self, p):
            return not User.revoked

        def can_trigger_team(self, team):
            return not User.revoked

    async def get_state(cls):
        return User()
    state = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={},
                   run_error="", run_open=True)
    state["get_state"] = get_state
    state["_run_spec"] = lambda: []
    asyncio.run(ActionsState.event_handlers["start_run"].fn(state))
    assert refreshed and not calls and "permission" in state.run_error


@pytest.mark.parametrize("with_runs, present, expected", [
    ({"okta-one-smoke.yml"}, ["okta-one-smoke.yml", "okta-one-workday-tests.yml"], 2),  # 1 with history + 1 never run
    (set(), ["okta-one-smoke.yml"], 1),                                                 # nothing has ever run
])
def test_workflow_count_includes_never_run_workflows(with_runs, present, expected):
    from tdi_portal.pages.github_actions import ActionsState
    s = _session(project="okta_one", _runs=[{**gh._run(REPO, run(40 + i, workflow=wf)), "project": "okta_one"}
                                           for i, wf in enumerate(sorted(with_runs))],
                 _present=present, _triggers={}, branch_scope="all", project_label="Okta One")
    s["_on_scope"] = lambda r: True
    s["workflows"] = ["x"] * expected  # what the unfiltered list shows
    total = int(ActionsState.workflow_count.fget(s).split(" of ")[1].split(" ")[0])
    assert total == expected


# ---- Copilot review on 34ffd83 ----


def test_regained_team_gets_its_history_back_from_the_shared_cache(monkeypatch):
    # The session lost Okta One earlier (its runs were pruned). Okta One is
    # granted back while GitHub has nothing new: its history must come back.
    shared = _runs_for("okta_one", "external_cs")
    s = _session(_runs=[r for r in shared if r["project"] == "external_cs"], project="external_cs",
                 allowed_projects=["external_cs"], _as_of=500.0, loaded_at="10:00 UTC")
    _run_poll(monkeypatch, s, False, {"as_of": 500.0}, shared, allowed=["okta_one", "external_cs"])
    assert sorted(r["project"] for r in s._runs) == ["external_cs", "okta_one"]


def test_refresh_rescopes_before_fetching_even_if_the_fetch_fails(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    shared = _runs_for("okta_one", "external_cs")
    monkeypatch.setattr(gh, "_runs", shared)

    def fail(force=False):
        raise gh.GitHubError("GitHub is down")
    monkeypatch.setattr(gh, "get_runs", fail)
    s = _session(_runs=list(shared), project="okta_one", allowed_projects=["okta_one", "external_cs"],
                 loaded_at="10:00 UTC")

    async def _allowed():
        return ["external_cs"]  # Okta One was revoked
    s["_allowed"] = _allowed
    s["_visible"] = lambda r: ActionsState._visible(s, r)
    s["_rescope"] = lambda a: ActionsState._rescope(s, a)
    asyncio.run(ActionsState.event_handlers["load"].fn(s, True))
    assert [r["project"] for r in s._runs] == ["external_cs"] and s.project == "external_cs"
    assert "down" in s.error


# ---- canonical Actions route entries ----


@pytest.fixture
def actions_page():
    from tdi_portal.pages.github_actions import ActionsState
    return ActionsState(_reflex_internal_init=True)


def _enter_actions(state, monkeypatch, url, allowed):
    import asyncio
    from reflex.istate.data import ReflexURL, RouterData
    from tdi_portal.pages.github_actions import ActionsState

    async def current_access(self):
        return allowed

    monkeypatch.setattr(type(state), "router", RouterData(url=ReflexURL(url)))
    monkeypatch.setattr(type(state), "_allowed", current_access)
    return asyncio.run(ActionsState.event_handlers["load_if_needed"].fn(state))


def test_actions_cold_route_applies_authorized_query_before_lazy_fetch(actions_page, monkeypatch):
    from tdi_portal.pages.github_actions import ActionsState
    monkeypatch.setattr(gh, "get_runs", lambda **kw: pytest.fail("entry must schedule, not synchronously fetch"))
    event = _enter_actions(actions_page, monkeypatch,
                           "/gitops?project=external_cs&days=30&branch=all", ["okta_one", "external_cs"])
    assert (actions_page.project, actions_page.days, actions_page.branch_scope) == ("external_cs", "30", "all")
    assert event.handler is ActionsState.event_handlers["load"]
    assert not actions_page.loaded and not actions_page.loading


def test_actions_cached_route_applies_repeated_queries_with_unchanged_grants(actions_page, monkeypatch):
    actions_page.loaded = True
    actions_page.allowed_projects = ["okta_one", "external_cs"]
    monkeypatch.setattr(gh, "get_runs", lambda **kw: pytest.fail("cached entry must not refetch"))
    first = "/gitops?project=external_cs&days=30&branch=all"
    second = "/gitops?project=okta_one&days=1&branch=default"
    for url, expected in [(first, ("external_cs", "30", "all")),
                          (second, ("okta_one", "1", "default")),
                          (first, ("external_cs", "30", "all"))]:
        event = _enter_actions(actions_page, monkeypatch, url, ["okta_one", "external_cs"])
        assert (actions_page.project, actions_page.days, actions_page.branch_scope) == expected
        assert "ga-workflows" in str(event.args)  # scroll hook, not a load event


def test_actions_route_preserves_local_filters_when_no_query(actions_page, monkeypatch):
    actions_page.loaded = True
    actions_page.project, actions_page.days, actions_page.branch_scope = "external_cs", "30", "all"
    actions_page.search, actions_page.trigger, actions_page.collapsed_csv = "smoke", "manual", "charts,workflows"
    _enter_actions(actions_page, monkeypatch, "/gitops", ["okta_one", "external_cs"])
    assert (actions_page.project, actions_page.days, actions_page.branch_scope) == ("external_cs", "30", "all")
    assert (actions_page.search, actions_page.trigger, actions_page.collapsed_csv) == ("smoke", "manual", "charts,workflows")


@pytest.mark.parametrize("query", ["project=external_cs&days=900&branch=unsafe", "project=../admin&days=-1&branch=main",
                                    "project=&days=&branch="])
def test_actions_route_rejects_forbidden_or_invalid_filters(actions_page, monkeypatch, query):
    actions_page.loaded = True
    actions_page.days, actions_page.branch_scope = "7", "default"
    _enter_actions(actions_page, monkeypatch, "/gitops?" + query, ["okta_one"])
    assert (actions_page.project, actions_page.days, actions_page.branch_scope) == ("okta_one", "7", "default")
    # A rejected project is not kept as a pending selection for a later entry.
    _enter_actions(actions_page, monkeypatch, "/gitops", ["okta_one", "external_cs"])
    assert actions_page.project == "okta_one"


def test_actions_route_rejects_non_string_filter_values(actions_page, monkeypatch):
    from types import SimpleNamespace
    actions_page.allowed_projects = ["okta_one"]
    router = SimpleNamespace(url=SimpleNamespace(query_parameters={"project": ["external_cs"], "days": ["30"],
                                                                    "branch": ["all"]}, fragment=""))
    monkeypatch.setattr(type(actions_page), "router", router)
    actions_page._apply_link()
    assert (actions_page.project, actions_page.days, actions_page.branch_scope) == ("okta_one", "7", "default")


def test_actions_cached_entry_revokes_runs_before_applying_query(actions_page, monkeypatch):
    shared = _runs_for("okta_one", "external_cs")
    monkeypatch.setattr(gh, "_runs", shared)
    actions_page.loaded, actions_page.loaded_at = True, "10:00 UTC"
    actions_page.allowed_projects, actions_page._runs = ["okta_one", "external_cs"], list(shared)
    _enter_actions(actions_page, monkeypatch, "/gitops?project=okta_one&days=30", ["external_cs"])
    assert actions_page.allowed_projects == ["external_cs"] and actions_page.project == "external_cs"
    assert [r["project"] for r in actions_page._runs] == ["external_cs"]
    assert actions_page.days == "30"
    _enter_actions(actions_page, monkeypatch, "/gitops?project=external_cs", [])
    assert actions_page._runs == [] and actions_page.allowed_projects == []


def test_actions_entry_refreshes_grants_even_when_already_loaded(actions_page, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from reflex.istate.data import ReflexURL, RouterData
    from tdi_portal.pages.github_actions import ActionsState
    refreshed = []
    user = SimpleNamespace(refresh_grants=lambda: refreshed.append(True), can_see_team=lambda team: team.key == "external_cs")

    async def get_user(self, cls):
        return user

    actions_page.loaded = True
    monkeypatch.setattr(type(actions_page), "router", RouterData(url=ReflexURL("/gitops?project=external_cs")))
    monkeypatch.setattr(type(actions_page), "get_state", get_user)
    for _ in range(2):
        asyncio.run(ActionsState.event_handlers["load_if_needed"].fn(actions_page))
    assert refreshed == [True, True]
    assert actions_page.allowed_projects == ["external_cs"] and actions_page.project == "external_cs"


def test_actions_entry_does_not_duplicate_pending_load(actions_page, monkeypatch):
    actions_page.loading = True
    event = _enter_actions(actions_page, monkeypatch, "/gitops?days=30", ["okta_one"])
    assert "ga-workflows" in str(event.args) and actions_page.days == "30"


def test_actions_workflow_fragment_expands_only_requested_section(actions_page, monkeypatch):
    actions_page.loaded, actions_page.collapsed_csv = True, "charts,activity,workflows"
    _enter_actions(actions_page, monkeypatch, "/gitops#ga-workflows", ["okta_one"])
    assert actions_page.collapsed == ["charts", "activity"]
    from tdi_portal.pages.github_actions import workflows_card
    card = workflows_card()
    assert "on_mount" in card.event_triggers
    assert "ga-workflows" in str(card.event_triggers["on_mount"])
    assert "scrollMarginTop" in card.style


def test_actions_share_link_uses_canonical_route_without_current_path(actions_page):
    from tdi_portal.pages.github_actions import ActionsState, copy_link
    actions_page.project, actions_page.days, actions_page.branch_scope = "external_cs", "30", "all"
    assert actions_page.share_link == "/gitops?project=external_cs&days=30&branch=all"
    script = str(copy_link(ActionsState.share_link).args)
    assert "window.location.origin" in script and "window.location.pathname" not in script


# ---- route-chain cancellation and revisit recovery ----


def _loading_session(session_type=_Session, **values):
    from tdi_portal.pages.github_actions import ActionsState
    state = session_type(_session(**{"allowed_projects": ["okta_one"], "jobs_pending": 0, "_filling_jobs": False, **values}))

    async def allowed():
        return state.allowed_projects

    state["_allowed"] = allowed
    state["_visible"] = lambda runs: ActionsState._visible(state, runs)
    state["_rescope"] = lambda projects: ActionsState._rescope(state, projects)
    state["_apply"] = lambda runs, meta: ActionsState._apply(state, runs, meta)
    state["_apply_link"] = lambda: None  # query application has separate route tests above
    return state


@pytest.mark.parametrize("was_loaded", [False, True], ids=["cold-load", "cached-refresh"])
def test_cancelled_actions_load_releases_spinner_without_claiming_success(monkeypatch, was_loaded):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    state = _loading_session(loaded=was_loaded, connected=False, error="previous error", _runs=["previous data"])

    async def scenario():
        loop = asyncio.get_running_loop()
        entered, pending = asyncio.Event(), loop.create_future()

        def executor(*args):
            entered.set()
            return pending

        monkeypatch.setattr(loop, "run_in_executor", executor)
        task = asyncio.create_task(ActionsState.event_handlers["load"].fn(state, was_loaded))
        await asyncio.wait_for(entered.wait(), timeout=1)
        assert state.loading
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not state.loading and state.loaded is was_loaded
        assert state.connected is False and state.error == "previous error"
        assert state._runs == ["previous data"] and state._as_of == 100.0

        entry = await ActionsState.event_handlers["load_if_needed"].fn(state)
        if not was_loaded:
            assert entry.handler is ActionsState.event_handlers["load"]
        else:
            assert "ga-workflows" in str(entry.args)  # cached data remains usable

        # A later load is not blocked by the cancelled task's spinner.
        complete = loop.create_future()
        complete.set_result(([], {"as_of": 200.0}))
        monkeypatch.setattr(loop, "run_in_executor", lambda *args: complete)
        await ActionsState.event_handlers["load"].fn(state, was_loaded)
        assert state.loaded and not state.loading and state.connected
        assert state.error == "" and state._as_of == 200.0

    asyncio.run(scenario())


@pytest.mark.parametrize("checkpoint", ["initial-exit", "result-entry"])
def test_cancelled_load_also_cleans_up_between_state_contexts(monkeypatch, checkpoint):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState

    async def scenario():
        entered, blocked = asyncio.Event(), asyncio.Event()
        counts = {"enter": 0, "exit": 0}

        class PausingSession(_Session):
            async def __aenter__(self):
                counts["enter"] += 1
                if checkpoint == "result-entry" and counts["enter"] == 2:
                    entered.set()
                    await blocked.wait()
                return self

            async def __aexit__(self, *exc):
                counts["exit"] += 1
                if checkpoint == "initial-exit" and counts["exit"] == 1:
                    entered.set()
                    await blocked.wait()
                return False

        state = _loading_session(PausingSession, loaded=False)
        loop = asyncio.get_running_loop()
        complete = loop.create_future()
        complete.set_result(([], {"as_of": 200.0}))
        monkeypatch.setattr(loop, "run_in_executor", lambda *args: complete)
        task = asyncio.create_task(ActionsState.event_handlers["load"].fn(state))
        await asyncio.wait_for(entered.wait(), timeout=1)
        assert state.loading
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not state.loading and not state.loaded and state._as_of == 100.0

    asyncio.run(scenario())


def test_skipped_duplicate_load_does_not_clear_the_active_load_flag(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    state = _loading_session(loaded=False, loading=True)
    monkeypatch.setattr(gh, "get_runs", lambda **kw: pytest.fail("must not start another load"))
    assert asyncio.run(ActionsState.event_handlers["load"].fn(state)) is None
    assert state.loading and not state.loaded


def test_cancelled_job_enrichment_retries_on_revisit_without_duplicate_active_work(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    state = _loading_session(loaded=True, jobs_pending=2, _runs=["previous data"])

    async def scenario():
        loop = asyncio.get_running_loop()
        entered, pending = asyncio.Event(), loop.create_future()
        scheduled = []

        def executor(executor, function):
            scheduled.append(function)
            entered.set()
            return pending

        monkeypatch.setattr(loop, "run_in_executor", executor)
        entry = await ActionsState.event_handlers["load_if_needed"].fn(state)
        assert entry[0] is ActionsState.event_handlers["fill_jobs"]
        task = asyncio.create_task(ActionsState.event_handlers["fill_jobs"].fn(state))
        await asyncio.wait_for(entered.wait(), timeout=1)
        assert state._filling_jobs
        entry = await ActionsState.event_handlers["load_if_needed"].fn(state)
        assert "ga-workflows" in str(entry.args)  # active work is not rescheduled
        assert await ActionsState.event_handlers["fill_jobs"].fn(state) is None
        assert state._filling_jobs and scheduled == [gh.fill_jobs]

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not state._filling_jobs and state.jobs_pending == 2
        assert state._runs == ["previous data"] and state.loaded
        entry = await ActionsState.event_handlers["load_if_needed"].fn(state)
        assert entry[0] is ActionsState.event_handlers["fill_jobs"]

        completed = loop.create_future()
        completed.set_result(0)
        monkeypatch.setattr(loop, "run_in_executor", lambda *args: completed)
        shared = _runs_for("okta_one")
        monkeypatch.setattr(gh, "_runs", shared)
        monkeypatch.setattr(gh, "jobs_pending", lambda projects: 0)
        await ActionsState.event_handlers["fill_jobs"].fn(state)
        assert not state._filling_jobs and state.jobs_pending == 0 and state._runs == shared
        entry = await ActionsState.event_handlers["load_if_needed"].fn(state)
        assert "ga-workflows" in str(entry.args)  # finished enrichment is not retried

    asyncio.run(scenario())


@pytest.mark.parametrize("handler", ["load", "fill_jobs"])
def test_unexpected_loading_errors_propagate_after_releasing_owned_flag(monkeypatch, handler):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    state = _loading_session(loaded=False, jobs_pending=2, error="previous error")

    async def scenario():
        loop = asyncio.get_running_loop()
        failed = loop.create_future()
        failed.set_exception(RuntimeError("unexpected reader failure"))
        monkeypatch.setattr(loop, "run_in_executor", lambda *args: failed)
        with pytest.raises(RuntimeError, match="unexpected reader failure"):
            await ActionsState.event_handlers[handler].fn(state)
        assert not state.loading and not state._filling_jobs and not state.loaded
        assert state.error == "previous error" and state.jobs_pending == 2

    asyncio.run(scenario())


# ---- runs you started ----


def test_dispatch_returns_the_new_run_id(monkeypatch):
    seen = []
    github(monkeypatch, dispatch_status=200, seen=seen)
    out = gh.dispatch_run(REPO, WORKFLOW, "main", {})
    assert out["url"].endswith("/actions/runs/99")
    # The fake GitHub returns no workflow_run_id unless we add it; check both.
    assert out["run_id"] is None


def test_dispatch_run_id_from_github(monkeypatch):
    def handler(req):
        return httpx.Response(200, json={"workflow_run_id": 12345, "html_url": f"https://github.com/{REPO}/actions/runs/12345"})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert gh.dispatch_run(REPO, WORKFLOW, "main", {}) == {"url": f"https://github.com/{REPO}/actions/runs/12345", "run_id": 12345}


def test_triggered_runs_are_stored_per_user(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from tdi_portal import db
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    db.record_triggered_run("A@okta.com", REPO, WORKFLOW, "main", {"environment": "dev"}, 1, "u1")
    db.record_triggered_run("a@okta.com", REPO, "okta-one-regression.yml", "main", {}, 2, "u2")
    db.record_triggered_run("b@okta.com", REPO, WORKFLOW, "main", {}, 3, "u3")
    mine = db.triggered_runs("a@okta.com")
    assert [r["run_id"] for r in mine] == [2, 1]  # newest first, only mine, email case-insensitive
    assert mine[1]["inputs"] == {"environment": "dev"}
    # Stored as UTC; SQLite drops the timezone, which must not shift the time.
    assert abs(mine[0]["started_at"] - gh.time.time()) < 60


@pytest.mark.parametrize("run, status, active", [
    (None, "Queued", True),
    ({"status": "queued", "conclusion": "running", "name": "N", "url": "u", "duration_s": None}, "Queued", True),
    ({"status": "in_progress", "conclusion": "running", "name": "N", "url": "u", "duration_s": None}, "Running", True),
    ({"status": "completed", "conclusion": "success", "name": "N", "url": "u", "duration_s": 95.0}, "Passed", False),
    ({"status": "completed", "conclusion": "failure", "name": "N", "url": "u", "duration_s": 30.0}, "Failed", False),
])
def test_my_run_status(run, status, active):
    from tdi_portal.pages.github_actions import _my_run
    row = {"workflow": WORKFLOW, "ref": "main", "inputs": {"environment": "dev"}, "run_id": 5, "url": "row-url",
           "started_at": gh.time.time() - 120}
    r = _my_run(row, run, gh.time.time())
    assert (r.status, r.active) == (status, active)
    assert r.inputs == "environment=dev" and r.started == "2m ago"
    assert r.url == ("row-url" if run is None else "u")


def test_run_status_reads_one_run(monkeypatch):
    def handler(req):
        assert req.url.path == f"/repos/{REPO}/actions/runs/77"
        return httpx.Response(200, json={**run(77), "status": "in_progress", "conclusion": None})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    out = gh.run_status(REPO, 77)
    assert out["id"] == 77 and out["status"] == "in_progress"
    assert gh.run_status("someone/else", 77) is None  # only tracked repos


# ---- Runs you started: richer view ----


def test_my_run_shows_current_job_and_elapsed_while_running():
    from tdi_portal.pages.github_actions import _my_run
    row = {"workflow": WORKFLOW, "ref": "main", "inputs": {}, "run_id": 9, "url": "u", "started_at": gh.time.time() - 125}
    running = {"status": "in_progress", "conclusion": "running", "name": "Smoke", "url": "u", "duration_s": None, "attempt": 1}
    r = _my_run(row, running, gh.time.time(), {"current": "smoke › Run tests", "failed": []})
    assert r.detail == "Now: smoke › Run tests" and r.duration.endswith("so far") and r.active
    assert r.project == "Okta One" and r.key == "run-9" and r.started_full.endswith("UTC")


def test_my_run_lists_failed_jobs():
    from tdi_portal.pages.github_actions import _my_run
    row = {"workflow": WORKFLOW, "ref": "main", "inputs": {}, "run_id": 9, "url": "u", "started_at": gh.time.time() - 60}
    done = {"status": "completed", "conclusion": "failure", "name": "Smoke", "url": "u", "duration_s": 40.0, "attempt": 2}
    r = _my_run(row, done, gh.time.time(), {"current": "", "failed": ["a", "b", "c", "d"]})
    assert r.detail == "Failed: a, b, c +1" and r.color == "red" and r.attempt == 2 and not r.active


def test_run_progress_reads_the_running_job_and_step(monkeypatch):
    def handler(req):
        return httpx.Response(200, json={"jobs": [
            {"name": "setup", "status": "completed", "conclusion": "success", "steps": []},
            {"name": "smoke", "status": "in_progress", "conclusion": None,
             "steps": [{"name": "Install", "status": "completed"}, {"name": "Run tests", "status": "in_progress"}]},
            {"name": "ui", "status": "completed", "conclusion": "failure", "steps": []},
        ]})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert gh.run_progress(REPO, 1) == {"current": "smoke › Run tests", "failed": ["ui"]}


@pytest.mark.parametrize("status, outcome", [(202, None), (409, "already finished"), (403, "Actions: write")])
def test_cancel_run(monkeypatch, status, outcome):
    seen = []

    def handler(req):
        seen.append((req.method, req.url.path))
        return httpx.Response(status, json={"message": "x"})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    if outcome is None:
        gh.cancel_run(REPO, 7)
        assert seen == [("POST", f"/repos/{REPO}/actions/runs/7/cancel")]
    else:
        with pytest.raises(gh.DispatchError, match=outcome):
            gh.cancel_run(REPO, 7)


def test_cancel_refused_without_permission(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState, MyRun
    called = []
    monkeypatch.setattr(gh, "cancel_run", lambda *a: called.append(a))

    class User:
        def refresh_grants(self):
            pass

        def can_trigger_team(self, team):
            return False

    async def get_state(cls):
        return User()
    st = _Stand(my_runs=[MyRun(key="run-5", run_id=5, workflow=WORKFLOW, active=True)])
    st["get_state"] = get_state
    out = asyncio.run(ActionsState.event_handlers["cancel_my_run"].fn(st, "run-5"))
    assert not called and out is not None  # a toast, not a cancel


def test_triggered_runs_limit_is_capped(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from tdi_portal import db
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    for i in range(5):
        db.record_triggered_run("a@okta.com", REPO, WORKFLOW, "main", {}, i, f"u{i}")
    assert len(db.triggered_runs("a@okta.com", 3)) == 3
    assert len(db.triggered_runs("a@okta.com", 10_000)) == 5  # capped at RECENT_RUNS_MAX, here only 5 exist
    assert len(db.triggered_runs("a@okta.com", 0)) == 1       # at least one


def test_my_runs_filters():
    from tdi_portal.pages.github_actions import ActionsState, MyRun
    runs = [MyRun(key="1", active=True, color="blue"), MyRun(key="2", color="red"), MyRun(key="3", color="green")]
    shown, counts = (ActionsState.computed_vars[n].fget for n in ("my_runs_shown", "my_runs_counts"))
    st = _Stand(my_runs=runs, my_runs_filter="active")
    assert [r.key for r in shown(st)] == ["1"]
    st["my_runs_filter"] = "failed"
    assert [r.key for r in shown(st)] == ["2"]
    assert counts(st) == {"all": 3, "active": 1, "failed": 1}


# ---- batch 1: re-run failed, safeguards, audit log, reports ----


@pytest.mark.parametrize("status, outcome", [(201, None), (409, "still in progress"), (403, "won't re-run")])
def test_rerun_failed(monkeypatch, status, outcome):
    seen = []

    def handler(req):
        seen.append((req.method, req.url.path))
        return httpx.Response(status, json={"message": "Cannot rerun this run" if status == 403 else "x"})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    if outcome is None:
        gh.rerun_failed(REPO, 7)
        assert seen == [("POST", f"/repos/{REPO}/actions/runs/7/rerun-failed-jobs")]
    else:
        with pytest.raises(gh.DispatchError, match=outcome):
            gh.rerun_failed(REPO, 7)


def _form(**kw):
    from tdi_portal.pages.github_actions import ActionsState
    st = _Stand({**dict(run_workflow=WORKFLOW, run_values={}, contents=True, run_in_progress=0, run_warnings=[],
                        run_confirmed=True), **kw})
    st["_run_spec"] = lambda: [{"name": "environment", "type": "choice", "default": "dev", "options": ["dev", "uat"], "required": True}]
    st["_update_run_warnings"] = lambda: ActionsState._update_run_warnings(st)
    ActionsState._update_run_warnings(st)
    return st


def test_warnings_for_runs_in_progress_orchestrators_and_uat():
    assert _form().run_warnings == []                                        # dev, nothing running
    assert "already in progress" in _form(run_in_progress=2).run_warnings[0]
    assert any("UAT" in w for w in _form(run_values={"environment": "uat"}).run_warnings)
    st = _form()
    st["run_workflow"] = "okta-one-regression.yml"
    from tdi_portal.pages.github_actions import ActionsState
    ActionsState._update_run_warnings(st)
    assert any("orchestrator" in w for w in st.run_warnings)
    assert st.run_confirmed is False  # a change of warnings needs a fresh confirmation


def test_start_run_needs_confirmation_when_warned(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    calls = []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a) or {"url": "u", "run_id": 1})

    class User:
        email = "me@okta.com"

        def refresh_grants(self):
            pass

        def can(self, p):
            return True

        def can_trigger_team(self, team):
            return True

    async def get_state(cls):
        return User()
    st = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={}, run_error="",
                run_open=True, run_warnings=["It runs against UAT."], run_confirmed=False)
    st["get_state"] = get_state
    st["_run_spec"] = lambda: []
    asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert not calls and "confirm" in st.run_error


def test_hourly_limit_blocks_extra_runs(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    calls = []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a) or {"url": "u", "run_id": 1})
    def full(*a):
        raise db.RunLimitReached(db.RUNS_PER_HOUR)
    monkeypatch.setattr(db, "reserve_run", full)

    class User:
        email = "me@okta.com"

        def refresh_grants(self):
            pass

        def can(self, p):
            return True

        def can_trigger_team(self, team):
            return True

    async def get_state(cls):
        return User()
    st = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={}, run_error="",
                run_open=True, run_warnings=[], run_confirmed=False)
    st["get_state"] = get_state
    st["_run_spec"] = lambda: []
    asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert not calls and "last hour" in st.run_error and st.run_busy is False


def test_audit_log_records_and_filters(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from tdi_portal import db
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    db.record_action("A@okta.com", "start", REPO, WORKFLOW, "main", 1, True, "environment=dev")
    db.record_action("b@okta.com", "cancel", REPO, WORKFLOW, "main", 1, False, "already finished")
    everyone = db.recent_actions()
    assert [a["action"] for a in everyone] == ["cancel", "start"]
    assert [a["email"] for a in db.recent_actions(email="a@okta.com")] == ["a@okta.com"]
    assert everyone[0]["ok"] is False and abs(everyone[0]["at"] - gh.time.time()) < 60


def test_reports_are_matched_to_a_run_by_project_and_time():
    t0 = 1_800_000_000.0
    run_ = {"project": "external_cs", "created_at": t0, "duration_s": 600.0}
    iso = lambda ts: gh.datetime.fromtimestamp(ts, gh.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731
    reports = [
        {"project": "external_cs", "uploaded_at": iso(t0 + 300), "k": "during"},
        {"project": "external_cs", "uploaded_at": iso(t0 + 600 + 120), "k": "just after"},
        {"project": "external_cs", "uploaded_at": iso(t0 - 60), "k": "before"},
        {"project": "external_cs", "uploaded_at": iso(t0 + 600 + 3600), "k": "much later"},
        {"project": "okta_one", "uploaded_at": iso(t0 + 300), "k": "other project"},
    ]
    from tdi_portal import github_metrics as m
    assert [r["k"] for r in m.reports_for_run(run_, reports)] == ["just after", "during"]
    assert m.reports_for_run({**run_, "duration_s": None}, reports) == []  # still running: nothing yet


# ---- batch 2 ----

from datetime import datetime as _dt, timezone as _tz  # noqa: E402


def _judged_runs(conclusions, attempts=None):
    base = 1_800_000_000.0
    return [{"conclusion": c, "created_at": base + i * 3600, "attempt": (attempts or [1] * len(conclusions))[i],
             "duration_s": 60.0 + i, "status": "completed"} for i, c in enumerate(conclusions)]


def test_flaky_by_flips_and_by_retries():
    from tdi_portal import github_metrics as m
    assert m.flakiness(_judged_runs(["success", "failure"] * 4))["flaky"]                  # 7 flips
    assert not m.flakiness(_judged_runs(["success"] * 8))["flaky"]                         # steady
    assert not m.flakiness(_judged_runs(["success", "failure", "success"]))["flaky"]        # too few runs
    retried = m.flakiness(_judged_runs(["success"] * 6, attempts=[1, 2, 1, 2, 1, 1]))
    assert retried["flaky"] and retried["retried_ok"] == 2


def test_trend_change_and_duration_trend():
    from tdi_portal import github_metrics as m
    runs = _judged_runs(["success"] * 8)
    for i, r in enumerate(runs):
        r["duration_s"] = 100.0 if i < 4 else 150.0
    assert round(m.trend_change(runs), 2) == 1.5
    assert m.trend_change(runs[:4]) is None
    assert len(m.duration_trend(runs, 5)) == 5


@pytest.mark.parametrize("name, env", [
    ("Studio UI canary [dev]", "dev"), ("smoke-tests / P0 Smoke - uat", "uat"),
    ("Okta One Security — Jailbreak Probes [uat]", "uat"), ("Beacon UI cases — uat [guest]", "uat"),
    ("Regression Summary", ""), ("External CS Prod Public Chat Smoke", ""),
])
def test_job_env(name, env):
    from tdi_portal import github_metrics as m
    assert m.job_env(name) == env


def test_by_environment_counts_jobs():
    from tdi_portal import github_metrics as m
    runs = [{"jobs": [{"name": "canary [dev]", "conclusion": "success"}, {"name": "canary [uat]", "conclusion": "failure"}]},
            {"jobs": [{"name": "canary [dev]", "conclusion": "success"}, {"name": "canary [uat]", "conclusion": "skipped"}]}]
    out = m.by_environment(runs)
    assert out["dev"] == {"rate": 100.0, "jobs": 2} and out["uat"] == {"rate": 0.0, "jobs": 1}


def test_nightly_calendar():
    from tdi_portal import github_metrics as m
    now = _dt(2026, 10, 16, 12, tzinfo=_tz.utc)
    day = lambda d, h=2: _dt(2026, 10, d, h, tzinfo=_tz.utc).timestamp()  # noqa: E731
    runs = [{"event": "schedule", "created_at": day(15), "conclusion": "success", "status": "completed"},
            {"event": "schedule", "created_at": day(14), "conclusion": "failure", "status": "completed"},
            {"event": "workflow_dispatch", "created_at": day(13), "conclusion": "failure", "status": "completed"}]
    cells = {c["day"]: c["state"] for c in m.nightly_calendar(runs, 5, now)}
    assert cells == {"2026-10-12": "none", "2026-10-13": "none", "2026-10-14": "fail", "2026-10-15": "pass", "2026-10-16": "none"}


@pytest.mark.parametrize("cron, now, expected", [
    ("0 2 * * *", _dt(2026, 10, 16, 1, 30, tzinfo=_tz.utc), _dt(2026, 10, 16, 2, 0, tzinfo=_tz.utc)),
    ("0 2 * * *", _dt(2026, 10, 16, 2, 30, tzinfo=_tz.utc), _dt(2026, 10, 17, 2, 0, tzinfo=_tz.utc)),
    ("23 * * * *", _dt(2026, 10, 16, 10, 50, tzinfo=_tz.utc), _dt(2026, 10, 16, 11, 23, tzinfo=_tz.utc)),
    ("*/15 * * * *", _dt(2026, 10, 16, 10, 7, tzinfo=_tz.utc), _dt(2026, 10, 16, 10, 15, tzinfo=_tz.utc)),
    ("0 6 * * 1-5", _dt(2026, 10, 17, 9, tzinfo=_tz.utc), _dt(2026, 10, 19, 6, 0, tzinfo=_tz.utc)),  # Sat -> Mon
    ("0 6 1 * *", _dt(2026, 10, 16, tzinfo=_tz.utc), None),                                       # day-of-month: not handled
])
def test_next_cron_run(cron, now, expected):
    from tdi_portal import github_metrics as m
    assert m.next_cron_run(cron, now) == expected


def test_pins_presets_and_started_by(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from tdi_portal import db
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    db.set_pinned("A@okta.com", WORKFLOW, True)
    db.set_pinned("a@okta.com", WORKFLOW, True)  # idempotent
    assert db.pinned_workflows("a@okta.com") == [WORKFLOW]
    db.set_pinned("a@okta.com", WORKFLOW, False)
    assert db.pinned_workflows("a@okta.com") == []
    db.save_preset("a@okta.com", WORKFLOW, "UAT quiet", "main", {"environment": "uat", "notify_slack": "false"})
    db.save_preset("a@okta.com", WORKFLOW, "UAT quiet", "dev-branch", {"environment": "uat"})  # replaces by name
    assert db.presets("a@okta.com", WORKFLOW) == [{"name": "UAT quiet", "ref": "dev-branch", "inputs": {"environment": "uat"}}]
    for i in range(db.PRESETS_PER_WORKFLOW - 1):
        db.save_preset("a@okta.com", WORKFLOW, f"p{i}", "main", {})
    with pytest.raises(ValueError, match="up to"):
        db.save_preset("a@okta.com", WORKFLOW, "one too many", "main", {})
    db.record_triggered_run("b@okta.com", REPO, WORKFLOW, "main", {}, 555, "u")
    assert db.started_by([555, 999]) == {555: "b@okta.com"}


def test_actor_prefers_the_person_over_the_bot():
    from tdi_portal.pages.github_actions import _actor
    run_ = {"id": 5, "actor": "tdi-devprod-portal-gh-app[bot]"}
    assert _actor(run_, {5: "me@okta.com"}) == "me@okta.com"
    assert _actor(run_, {}) == "tdi-devprod-portal-gh-app[bot]"


def test_job_log_tail_strips_timestamps_and_colour(monkeypatch):
    log = ("2026-10-16T14:13:26.0234416Z ##[group]Run tests\n"
           "2026-10-16T14:13:27.1Z \x1b[32mPASSED\x1b[0m test_a\n"
           "2026-10-16T14:13:28.2Z FAILED test_b\n")
    monkeypatch.setattr(gh, "_download", lambda client, path: log.encode())
    assert gh.job_log_tail(REPO, 1) == ["PASSED test_a", "FAILED test_b"]


def test_failure_summary_reads_junit_from_artifacts(monkeypatch):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("junit_smoke.xml", '<testsuite><testcase name="test_ok" classname="a"/>'
                   '<testcase name="test_bad" classname="a"><failure message="AssertionError: 53 vs 1">trace</failure></testcase>'
                   '</testsuite>')
    monkeypatch.setattr(gh, "_download", lambda client, path: buf.getvalue())

    def handler(req):
        return httpx.Response(200, json={"artifacts": [{"id": 1, "name": "smoke-uat", "size_in_bytes": 10, "expired": False}]})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    out = gh.failure_summary(REPO, 9)
    assert out["tests"] == 2 and out["failures"] == [{"test": "test_bad", "where": "a", "message": "AssertionError: 53 vs 1"}]
    assert out["source"] == "smoke-uat"


# ---- review fixes ----

def _db(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from tdi_portal import db
    engine = create_engine(f"sqlite:///{tmp_path}/t.db")
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    return db


def test_run_ids_past_32_bits_and_long_inputs_round_trip(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch)
    from sqlalchemy import BigInteger
    assert isinstance(db.TriggeredRun.__table__.c.run_id.type, BigInteger)
    assert isinstance(db.RunAction.__table__.c.run_id.type, BigInteger)
    big = 38686454643
    inputs = {f"input_{i}": "x" * 500 for i in range(8)}  # > 4,000 characters as JSON
    db.record_triggered_run("a@okta.com", REPO, WORKFLOW, "main", inputs, big, "u")
    db.record_action("a@okta.com", "start", REPO, WORKFLOW, "main", big)
    db.save_preset("a@okta.com", WORKFLOW, "long", "main", inputs)
    assert db.triggered_runs("a@okta.com")[0]["inputs"] == inputs
    assert db.triggered_runs("a@okta.com")[0]["run_id"] == big
    assert db.recent_actions()[0]["run_id"] == big
    assert db.presets("a@okta.com", WORKFLOW)[0]["inputs"] == inputs


def test_reserve_run_counts_reservations_and_releases(tmp_path, monkeypatch):
    db = _db(tmp_path, monkeypatch)
    monkeypatch.setattr(db, "RUNS_PER_HOUR", 2)
    first = db.reserve_run("a@okta.com", REPO, WORKFLOW, "main", {})
    db.reserve_run("A@okta.com", REPO, WORKFLOW, "main", {})
    with pytest.raises(db.RunLimitReached):
        db.reserve_run("a@okta.com", REPO, WORKFLOW, "main", {})
    db.release_run(first)  # a failed dispatch gives the start back
    second = db.reserve_run("a@okta.com", REPO, WORKFLOW, "main", {})
    db.finish_run(second, 99, "u99")
    assert [r["run_id"] for r in db.triggered_runs("a@okta.com")][:1] == [99]
    assert db.reserve_run("b@okta.com", REPO, WORKFLOW, "main", {})  # someone else's allowance


def test_reserve_run_is_atomic_across_threads(tmp_path, monkeypatch):
    import threading
    db = _db(tmp_path, monkeypatch)
    monkeypatch.setattr(db, "RUNS_PER_HOUR", 3)
    ok, refused = [], []

    def go():
        try:
            ok.append(db.reserve_run("a@okta.com", REPO, WORKFLOW, "main", {}))
        except db.RunLimitReached:
            refused.append(1)
    threads = [threading.Thread(target=go) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ok) == 3 and len(refused) == 5


def test_start_run_reports_a_started_run_that_couldnt_be_recorded(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: {"url": "https://github.com/x/actions/runs/5", "run_id": 5})
    monkeypatch.setattr(db, "reserve_run", lambda *a: 1)

    def broken(*a):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "finish_run", broken)

    class User:
        email = "me@okta.com"

        def refresh_grants(self):
            pass

        def can(self, p):
            return True

        def can_trigger_team(self, team):
            return True

    async def get_state(cls):
        return User()
    st = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={}, run_error="",
                run_open=True, run_warnings=[], run_confirmed=False)
    st["get_state"] = get_state
    st["_run_spec"] = lambda: []
    out = asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert st.run_busy is False and st.run_error == "" and st.run_open is False
    assert "couldn't record it" in str(out[0]) and "runs/5" in str(out[1])


def test_start_run_refuses_without_the_database(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    calls = []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a))

    def down(*a):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "reserve_run", down)

    class User:
        email = "me@okta.com"

        def refresh_grants(self):
            pass

        def can(self, p):
            return True

        def can_trigger_team(self, team):
            return True

    async def get_state(cls):
        return User()
    st = _Stand(run_busy=False, run_workflow=WORKFLOW, run_ref="main", contents=False, run_values={}, run_error="",
                run_open=True, run_warnings=[], run_confirmed=False)
    st["get_state"] = get_state
    st["_run_spec"] = lambda: []
    asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert not calls and "database" in st.run_error and st.run_busy is False


def test_failure_summary_skips_junit_that_expands_too_far(monkeypatch):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("junit_huge.xml", "<testsuite>" + " " * (gh.MAX_JUNIT_BYTES + 10) + "</testsuite>")
        z.writestr("junit_ok.xml", '<testsuite><testcase name="t" classname="a"/></testsuite>')
    assert len(buf.getvalue()) < 100_000  # tiny on the wire
    monkeypatch.setattr(gh, "_download", lambda client, path: buf.getvalue())

    def handler(req):
        return httpx.Response(200, json={"artifacts": [{"id": 1, "name": "a", "size_in_bytes": 10, "expired": False}]})
    real = httpx.Client
    monkeypatch.setattr(gh.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert gh.failure_summary(REPO, 9)["tests"] == 1


def test_a_failed_download_does_not_show_its_signed_url(monkeypatch):
    # The Logs viewer shows this message; the signed URL would open the whole log.
    signed = "https://productionresultssa0.blob.core.windows.net/actions-results/x/logs?sig=SECRET"
    monkeypatch.setattr(gh.httpx, "stream", lambda method, url, verify=None, **kw: httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(403))).stream(method, url, **kw))
    api = httpx.Client(base_url=gh.API, transport=httpx.MockTransport(
        lambda r: httpx.Response(302, headers={"location": signed})))
    with pytest.raises(gh.GitHubError) as raised:
        gh._download(api, f"/repos/{REPO}/actions/jobs/1/logs")
    assert str(raised.value) == "The download from GitHub failed (403)."
    assert "sig=" not in str(raised.value)


def test_download_ctx_honours_ssl_cert_file(tmp_path, monkeypatch):
    import ssl
    seen = []
    real = ssl.create_default_context
    monkeypatch.setattr(ssl, "create_default_context", lambda cafile=None, **kw: seen.append(cafile) or real())
    bundle = tmp_path / "ca.pem"
    bundle.write_text("")
    monkeypatch.setenv("SSL_CERT_FILE", str(bundle))
    gh._download_ctx()
    monkeypatch.delenv("SSL_CERT_FILE")
    monkeypatch.delenv("REQUESTS_CA_BUNDLE", raising=False)
    gh._download_ctx()
    import certifi
    assert seen == [str(bundle), certifi.where()]


def test_reports_match_the_attempts_own_start_and_end():
    from tdi_portal import github_metrics as m
    t0 = 1_800_000_000.0
    iso = lambda ts: gh.datetime.fromtimestamp(ts, gh.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731
    # Queued 20 min, ran 1 min: the report lands after created_at + duration + grace.
    run_ = {"project": "okta_one", "created_at": t0, "started_at": t0 + 1200, "finished_at": t0 + 1260, "duration_s": 60.0}
    reports = [{"project": "okta_one", "uploaded_at": iso(t0 + 1290), "k": "this attempt"},
               {"project": "okta_one", "uploaded_at": iso(t0 + 100), "k": "before it started"}]
    assert [r["k"] for r in m.reports_for_run(run_, reports)] == ["this attempt"]


@pytest.mark.parametrize("cron, now, expected", [
    ("*/45 * * * *", _dt(2026, 10, 16, 10, 50, tzinfo=_tz.utc), _dt(2026, 10, 16, 11, 0, tzinfo=_tz.utc)),
    ("*/45 * * * *", _dt(2026, 10, 16, 11, 0, tzinfo=_tz.utc), _dt(2026, 10, 16, 11, 45, tzinfo=_tz.utc)),
    ("*/15 2 * * *", _dt(2026, 10, 16, 2, 50, tzinfo=_tz.utc), _dt(2026, 10, 17, 2, 0, tzinfo=_tz.utc)),
])
def test_next_cron_run_steps_restart_each_hour(cron, now, expected):
    from tdi_portal import github_metrics as m
    assert m.next_cron_run(cron, now) == expected


def test_cron_label_for_steps_that_dont_divide_an_hour():
    from tdi_portal.pages.github_actions import _cron_label
    assert _cron_label("*/15 * * * *") == "Every 15 min"
    assert _cron_label("*/45 * * * *") == "Hourly at :00, :45"


def _user(teams=("okta_one",)):
    class User:
        email = "me@okta.com"
        is_admin = False

        def refresh_grants(self):
            pass

        def can(self, p):
            return True

        def can_see_team(self, team):
            return team.key in teams

        def can_trigger_team(self, team):
            return team.key in teams
    return User()


def test_job_log_rechecks_access_after_it_was_removed(monkeypatch):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState, MyRun
    fetched = []
    monkeypatch.setattr(gh, "job_log_tail", lambda *a: fetched.append(a) or ["log"])
    user = _user(teams=())  # team removed after the drawer opened

    async def get_state(cls):
        return user
    st = _Stand(detail_jobs=[{"id": "11", "name": "j", "state": "failure"}], detail_key="run-5", detail_job="",
                my_runs=[MyRun(key="run-5", run_id=5, workflow=WORKFLOW)], detail_log=["old"], detail_failures=[])
    st["get_state"] = get_state
    st["_allowed"] = lambda: ActionsState._allowed(st)
    asyncio.run(ActionsState.event_handlers["show_job_log"].fn(st, "11"))
    assert not fetched and st.detail_log == [] and "no longer have access" in st.detail_error


def test_rerun_follows_the_new_attempt_not_the_cached_old_one(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    old = {**gh._run(REPO, run(5)), "conclusion": "failure", "attempt": 1}
    monkeypatch.setattr(gh, "_runs", [old])
    monkeypatch.setattr(db, "triggered_runs", lambda email, limit: [
        {"repo": REPO, "workflow": WORKFLOW, "ref": "main", "inputs": {}, "run_id": 5, "url": "u", "started_at": old["created_at"]}])
    answers = [old, {**old, "attempt": 2, "status": "in_progress", "conclusion": "running", "duration_s": None}]
    from tdi_portal import s3_reports
    monkeypatch.setattr(s3_reports, "get_reports", lambda since="", force=False: ([], 0.0))  # no real S3
    monkeypatch.setattr(gh, "run_status", lambda repo, rid: answers.pop(0))
    monkeypatch.setattr(gh, "run_progress", lambda repo, rid: {"current": "tests", "failed": []})
    remembered = []
    monkeypatch.setattr(gh, "remember_run", remembered.append)
    user = _user()

    async def get_state(cls):
        if cls.__name__ == "ReportsState":
            return _Stand(_reports=[])
        return user
    st = _Stand(my_runs_busy=False, allowed_projects=["okta_one"], my_runs_limit=10, _my_last_status={"run-5": "Queued"},
                _awaiting_attempt={5: 2}, _report_checks={}, _reports_checked_at=0.0)
    st["get_state"] = get_state
    st["_reports_for"] = lambda rows, loop: ActionsState._reports_for(st, rows, loop)
    toasts = asyncio.run(ActionsState.event_handlers["refresh_my_runs"].fn(st))
    # GitHub still answers attempt 1: shown as queued, no false "finished" toast.
    assert st.my_runs[0].status == "Queued" and st.my_runs[0].attempt == 2 and not toasts
    assert st._awaiting_attempt == {5: 2} and not remembered
    asyncio.run(ActionsState.event_handlers["refresh_my_runs"].fn(st))
    assert st.my_runs[0].status == "Running" and st._awaiting_attempt == {}
    assert remembered and remembered[0]["attempt"] == 2


def test_finished_run_rereads_reports_a_bounded_number_of_times(monkeypatch):
    import asyncio
    from tdi_portal import s3_reports
    from tdi_portal.pages.github_actions import ActionsState, REPORT_CHECKS
    now = gh.time.time()
    done = {"id": 5, "project": "okta_one", "status": "completed", "created_at": now - 300, "started_at": now - 300,
            "finished_at": now - 60, "duration_s": 240.0}
    reads = []  # only the forced re-reads: the plain listing call is cheap and cached by s3_reports
    monkeypatch.setattr(s3_reports, "get_reports",
                        lambda since="", force=False: (reads.append(force) if force else None) or ([], now))

    async def get_state(cls):
        return _Stand(_reports=[])
    st = _Stand(_report_checks={}, _reports_checked_at=0.0)
    st["get_state"] = get_state
    loop = asyncio.new_event_loop()
    try:
        for _ in range(REPORT_CHECKS + 3):
            st._reports_checked_at = 0.0  # pretend the spacing has passed
            loop.run_until_complete(ActionsState._reports_for(st, [(None, done, None)], loop))
    finally:
        loop.close()
    assert reads == [True] * REPORT_CHECKS and st._report_checks == {5: REPORT_CHECKS}


# ---- row actions: one at a time, and visible failures ----

class _RowUser:
    email = "me@okta.com"

    def refresh_grants(self):
        pass

    def can(self, p):
        return True

    def can_trigger_team(self, team):
        return True


def _row_state(**fields):
    from tdi_portal.pages.github_actions import MyRun

    async def get_state(cls):
        return _RowUser()
    st = _Stand(my_runs=[MyRun(key="run-5", run_id=5, workflow=WORKFLOW, active=True, name="Smoke"),
                         MyRun(key="run-6", run_id=6, workflow=WORKFLOW, active=False, color="red", name="Smoke")],
                **{"row_busy": "", "_my_last_status": {}, "_awaiting_attempt": {}, "_report_checks": {}, **fields})
    st["get_state"] = get_state
    return st


@pytest.mark.parametrize("handler, key, api", [("cancel_my_run", "run-5", "cancel_run"),
                                                ("rerun_failed_jobs", "run-6", "rerun_failed")])
def test_row_action_ignores_a_second_click_while_busy(monkeypatch, handler, key, api):
    import asyncio
    from tdi_portal.pages.github_actions import ActionsState
    called = []
    monkeypatch.setattr(gh, api, lambda *a: called.append(a))
    st = _row_state(row_busy=key)
    assert asyncio.run(ActionsState.event_handlers[handler].fn(st, key)) is None
    assert not called and st.row_busy == key  # the first click still owns the row


@pytest.mark.parametrize("handler, key, api", [("cancel_my_run", "run-5", "cancel_run"),
                                                ("rerun_failed_jobs", "run-6", "rerun_failed")])
@pytest.mark.parametrize("fails", [False, True])
def test_row_action_clears_busy_after_success_or_failure(monkeypatch, handler, key, api, fails):
    import asyncio
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState
    monkeypatch.setattr(page, "_audit", lambda *a, **k: None)

    def call(*a):
        if fails:
            raise gh.GitHubError("GitHub said no")
    monkeypatch.setattr(gh, api, call)
    st = _row_state()
    asyncio.run(ActionsState.event_handlers[handler].fn(st, key))
    assert st.row_busy == ""


@pytest.mark.parametrize("handler, key, api", [("cancel_my_run", "run-5", "cancel_run"),
                                                ("rerun_failed_jobs", "run-6", "rerun_failed")])
def test_row_action_stays_busy_through_the_success_audit(monkeypatch, handler, key, api):
    import asyncio
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState
    called, busy_at_audit, second = [], [], []
    monkeypatch.setattr(gh, api, lambda *a: called.append(a))
    st = _row_state()
    fn = ActionsState.event_handlers[handler].fn

    def slow_audit(*a, **k):  # a second click lands while the audit is still writing
        busy_at_audit.append(st.row_busy)
        if len(busy_at_audit) == 1:
            second.append(asyncio.run(fn(st, key)))
    monkeypatch.setattr(page, "_audit", slow_audit)
    out = asyncio.run(fn(st, key))
    assert busy_at_audit == [key] and second == [None] and len(called) == 1
    assert out and st.row_busy == ""


@pytest.mark.parametrize("handler, key, api", [("cancel_my_run", "run-5", "cancel_run"),
                                                ("rerun_failed_jobs", "run-6", "rerun_failed")])
def test_row_action_clears_busy_when_the_success_audit_raises(monkeypatch, handler, key, api):
    import asyncio
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState
    monkeypatch.setattr(gh, api, lambda *a: None)

    def broken(*a, **k):
        raise RuntimeError("audit down")
    monkeypatch.setattr(page, "_audit", broken)
    st = _row_state()
    with pytest.raises(RuntimeError):
        asyncio.run(ActionsState.event_handlers[handler].fn(st, key))
    assert st.row_busy == ""


def test_run_again_does_nothing_while_a_start_is_in_progress(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    read = []
    monkeypatch.setattr(db, "triggered_runs", lambda *a: read.append(a) or [])
    st = _row_state(run_busy=True)
    assert asyncio.run(ActionsState.event_handlers["run_again"].fn(st, "run-6")) is None
    assert not read and st.row_busy == ""


def test_run_again_failure_is_toasted_when_the_form_is_closed(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    calls = []
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a))

    def down(*a):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "reserve_run", down)
    monkeypatch.setattr(db, "triggered_runs", lambda *a: [
        {"run_id": 6, "workflow": WORKFLOW, "ref": "main", "inputs": {}}])
    st = _again_state()
    st.contents = False

    async def scenario():
        event = await ActionsState.event_handlers["run_again"].fn(st, "run-6")
        return await _follow_start(st, event)

    out = asyncio.run(scenario())
    assert not calls and st.run_error == "" and st.run_busy is False
    assert "database" in str(out) and st.row_busy == ""  # a toast, not an error hidden in the closed form


def _again_state():
    from tdi_portal.pages.github_actions import ActionsState

    spec = [{"name": "environment", "type": "choice", "required": True, "default": "dev", "options": ["dev", "uat"]}]
    st = _row_state(run_busy=False, run_open=False, run_workflow=WORKFLOW, run_ref="main", run_values={},
                    run_error="", run_warnings=[], run_confirmed=False, contents=True, _run_again_request={},
                    _triggers={WORKFLOW: {"inputs": spec}, "okta-one-regression.yml": {"inputs": []}})
    st["_run_spec"] = lambda workflow="": ActionsState._run_spec(st, workflow)
    return st


async def _follow_start(st, event):
    """Execute the returned event, including its row key in the handoff."""
    args = [value._decode() for _, value in event.args]
    return await event.handler.fn(st, *args)


@pytest.mark.parametrize("dialog_during", ["read", "dispatch"])
@pytest.mark.parametrize("failure", ["", "grants", "reserve", "dispatch", "unexpected"])
def test_run_again_owns_cleanup_when_another_dialog_opens(monkeypatch, dialog_during, failure):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState

    st = _again_state()
    calls = []
    monkeypatch.setattr(page, "_audit", lambda *a: None)
    monkeypatch.setattr(db, "finish_run", lambda *a: None)
    monkeypatch.setattr(db, "release_run", lambda *a: None)

    def open_dialog():
        # open_run changes these fields while the row's executor call is pending.
        st.run_open, st.run_workflow, st.run_ref = True, "okta-one-regression.yml", "draft-branch"
        st.run_values, st.run_error = {"draft": "keep"}, "draft error"

    def read(*args):
        if dialog_during == "read":
            open_dialog()
        return [{"run_id": 6, "workflow": WORKFLOW, "ref": "saved-branch", "inputs": {"environment": "uat"}}]

    def reserve(*args):
        if failure == "reserve":
            raise RuntimeError("db down")
        return 7

    def dispatch(*args):
        if dialog_during == "dispatch":
            open_dialog()
        calls.append(args)
        if failure == "dispatch":
            raise gh.GitHubError("GitHub said no")
        if failure == "unexpected":
            raise RuntimeError("unexpected dispatch failure")
        return {"url": "https://github.com/x/actions/runs/7", "run_id": 7}

    monkeypatch.setattr(db, "triggered_runs", read)
    monkeypatch.setattr(db, "reserve_run", reserve)
    monkeypatch.setattr(gh, "dispatch_run", dispatch)

    async def scenario():
        event = await ActionsState.event_handlers["run_again"].fn(st, "run-6")
        if failure == "grants":
            def down(self):
                raise RuntimeError("grants down")
            monkeypatch.setattr(_RowUser, "refresh_grants", down)
        if failure == "unexpected":
            with pytest.raises(RuntimeError):
                await _follow_start(st, event)
            return None
        return await _follow_start(st, event)

    out = asyncio.run(scenario())
    assert st.row_busy == "" and st.run_busy is False
    assert st._run_again_request == {}
    if failure not in ("grants", "reserve"):
        assert calls == [(REPO, WORKFLOW, "saved-branch", {"environment": "uat"})]
    else:
        assert not calls
    if dialog_during == "read" or failure not in ("grants", "reserve"):
        assert st.run_open is True
        assert (st.run_workflow, st.run_ref, st.run_values, st.run_error) == (
            "okta-one-regression.yml", "draft-branch", {"draft": "keep"}, "draft error")
    if failure == "grants":
        assert "access couldn't be checked" in str(out)
    elif failure == "reserve":
        assert "database" in str(out)
    elif failure == "dispatch":
        assert "GitHub said no" in str(out)


def test_dialog_start_cannot_take_a_reserved_row(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState

    st = _again_state()
    st.row_busy, st.run_open = "run-6", True
    calls = []
    monkeypatch.setattr(db, "reserve_run", lambda *a: calls.append(a) or 7)
    monkeypatch.setattr(db, "finish_run", lambda *a: None)
    monkeypatch.setattr(page, "_audit", lambda *a: None)
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: {"url": "", "run_id": 7})
    asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert not calls and st.row_busy == "run-6" and st.run_busy is False


def test_run_again_continuation_is_consumed_once(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState

    st = _again_state()
    calls = []
    monkeypatch.setattr(db, "triggered_runs", lambda *a: [
        {"run_id": 6, "workflow": WORKFLOW, "ref": "main", "inputs": {"environment": "dev"}}])
    monkeypatch.setattr(db, "reserve_run", lambda *a: 7)
    monkeypatch.setattr(db, "finish_run", lambda *a: None)
    monkeypatch.setattr(page, "_audit", lambda *a: None)
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: calls.append(a) or {"url": "", "run_id": 7})

    async def scenario():
        event = await ActionsState.event_handlers["run_again"].fn(st, "run-6")
        await _follow_start(st, event)
        await _follow_start(st, event)

    asyncio.run(scenario())
    assert len(calls) == 1 and st.row_busy == "" and st.run_busy is False


@pytest.mark.parametrize("change", [
    "schema", "defaults", "warning_removed", "warning_added", "confirmation_revoked",
    "confirmation_granted", "contents_removed", "contents_added",
])
def test_dialog_start_validates_the_request_captured_before_relocking(monkeypatch, change):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages import github_actions as page
    from tdi_portal.pages.github_actions import ActionsState

    class ChangedDialog(_Stand):
        async def __aenter__(self):
            self.lock_entries += 1
            if self.lock_entries == 2:
                # Another open_run event runs after capture, before validation.
                self.run_workflow, self.run_ref = "okta-one-regression.yml", "new-branch"
                self.run_values = {"environment": "dev"}
                if change == "warning_removed":
                    self.run_warnings = []
                elif change == "warning_added":
                    self.run_warnings = ["The new dialog needs confirmation."]
                elif change == "confirmation_revoked":
                    self.run_confirmed = False
                elif change == "confirmation_granted":
                    self.run_confirmed = True
                elif change == "contents_removed":
                    self.contents = False
                elif change == "contents_added":
                    self.contents = True
            return self

    st = ChangedDialog(_again_state())
    st.lock_entries, st.run_open, st.run_ref = 0, True, "original-branch"
    st.run_values = {} if change == "defaults" else {"environment": "uat"}
    st.contents = change != "contents_added"
    st.run_warnings = ["Confirm the original run."] if change in (
        "warning_removed", "confirmation_revoked", "confirmation_granted") else []
    st.run_confirmed = change == "confirmation_revoked"
    original_spec = [{"name": "environment", "type": "choice", "required": True,
                      "default": "uat", "options": ["dev", "uat"]}]
    replacement_spec = [{**original_spec[0], "name": "test_env" if change == "schema" else "environment",
                         "default": "dev" if change == "defaults" else "uat"}]
    st._triggers = {WORKFLOW: {"inputs": original_spec}, "okta-one-regression.yml": {"inputs": replacement_spec}}
    st["_run_spec"] = lambda workflow="": ActionsState._run_spec(st, workflow)
    reserved, dispatched = [], []
    monkeypatch.setattr(db, "reserve_run", lambda *a: reserved.append(a) or 7)
    monkeypatch.setattr(db, "finish_run", lambda *a: None)
    monkeypatch.setattr(page, "_audit", lambda *a: None)
    monkeypatch.setattr(gh, "dispatch_run", lambda *a: dispatched.append(a) or {"url": "", "run_id": 7})

    asyncio.run(ActionsState.event_handlers["start_run"].fn(st))
    assert st.lock_entries >= 2 and st.run_busy is False and st.row_busy == ""
    if change in ("warning_removed", "confirmation_granted"):
        assert not reserved and not dispatched
        assert "Tick the box to confirm" in st.run_error
    else:
        inputs = {} if change == "contents_added" else {"environment": "uat"}
        assert reserved == [("me@okta.com", REPO, WORKFLOW, "original-branch", inputs)]
        assert dispatched == [(REPO, WORKFLOW, "original-branch", inputs)]


def test_preset_save_ignores_a_second_click_while_busy(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState
    saved = []
    monkeypatch.setattr(db, "save_preset", lambda *a: saved.append(a))
    st = _row_state(preset_busy=True, preset_name="UAT", run_workflow=WORKFLOW, run_ref="main", contents=False,
                    run_values={})
    assert asyncio.run(ActionsState.event_handlers["save_preset"].fn(st)) is None and not saved


def test_activity_load_error_is_shown_not_swallowed(monkeypatch):
    import asyncio
    from tdi_portal import db
    from tdi_portal.pages.github_actions import ActionsState

    def down(*a):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "recent_actions", down)

    class Admin(_RowUser):
        is_admin = True

    async def get_state(cls):
        return Admin()
    st = _Stand(activity_scope="team", allowed_projects=[], activity=[], activity_loading=False,
                activity_loaded=False, activity_error="")
    st["get_state"] = get_state
    asyncio.run(ActionsState.event_handlers["refresh_activity"].fn(st))
    assert st.activity_loading is False and st.activity_loaded is False
    assert "couldn't be loaded" in st.activity_error


# ---- PR #36 review: sticky filter bar offset, and report links on a direct visit ----

def test_workflow_fragment_scroll_clears_the_sticky_filter_bar():
    from tdi_portal.pages.github_actions import filters, workflows_card, _scroll_to_workflows
    script = str(_scroll_to_workflows().args)
    # The bar is measured and cleared only while it is actually pinned (not on the compact layout).
    assert '.ga-filters' in script and "position === \\'sticky\\'" in script and "offsetHeight" in script
    assert "scrollMarginTop" in script  # keeps the card's own margin under the header too
    assert str(_scroll_to_workflows().args) in str(workflows_card().event_triggers["on_mount"])
    bar = filters().render()
    assert "ga-filters" in str(bar)  # the selector names the real bar (a panel now: not pinned, so not offset)


def test_a_direct_visit_still_finds_reports_for_older_runs(monkeypatch):
    """/actions no longer loads the Dashboard's report list, so the lookup reads the
    listing itself: a run finished hours ago still gets its Report link."""
    import asyncio
    from tdi_portal import s3_reports
    from tdi_portal import github_metrics as m
    from tdi_portal.pages.github_actions import ActionsState
    now = gh.time.time()
    finished = now - 6 * 3600  # far outside the 15-minute grace window that used to trigger the S3 read
    done = {"id": 7, "project": "okta_one", "status": "completed", "created_at": finished - 300,
            "started_at": finished - 300, "finished_at": finished, "duration_s": 300.0}
    uploaded = datetime.fromtimestamp(finished - 30, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    listing = [{"project": "okta_one", "uploaded_at": uploaded, "link": "/reports/ci/okta_one/uat/api/r/x.html"},
               {"project": "external_cs", "uploaded_at": uploaded, "link": "/reports/ci/external_cs/uat/api/r/y.html"}]
    asked = []
    monkeypatch.setattr(s3_reports, "get_reports",
                        lambda since="", force=False: asked.append((since, force)) or (listing, now))

    async def get_state(cls):
        raise AssertionError("the Dashboard's state is never read")
    st = _Stand(_report_checks={}, _reports_checked_at=0.0)
    st["get_state"] = get_state
    loop = asyncio.new_event_loop()
    try:
        reports = loop.run_until_complete(ActionsState._reports_for(st, [(None, done, None)], loop))
    finally:
        loop.close()
    assert [r["link"] for r in m.reports_for_run(done, reports)] == ["/reports/ci/okta_one/uat/api/r/x.html"]
    from tdi_portal.pages.github_actions import LISTING_ONLY
    assert asked == [(LISTING_ONLY, False)]  # one cheap listing read, not a forced re-read
    assert st._report_checks == {}  # nothing recent and unreported, so no forced re-read


# ---- load time: stale-while-revalidate, saved job summaries, warm start ----

def test_stale_cache_is_served_at_once_and_refreshed_in_the_background(monkeypatch):
    from tdi_portal import github_actions as gh
    started = []
    monkeypatch.setattr(gh, "_runs", [{"id": 1}])
    monkeypatch.setattr(gh, "_runs_meta", {"as_of": 1})
    monkeypatch.setattr(gh, "_runs_loaded_at", time.time() - gh.RUNS_TTL_SECONDS - 5)
    monkeypatch.setattr(gh, "refresh_in_background", lambda: started.append(1))
    monkeypatch.setattr(gh, "_fetch_runs", lambda **kw: pytest.fail("a visitor must not wait for a full read"))
    runs, meta = gh.get_runs()
    assert runs == [{"id": 1}] and started == [1]


def test_refresh_still_reads_now(monkeypatch):
    from tdi_portal import github_actions as gh
    monkeypatch.setattr(gh, "_runs", [{"id": 1}])
    monkeypatch.setattr(gh, "_runs_loaded_at", time.time() - gh.RUNS_TTL_SECONDS - 5)
    monkeypatch.setattr(gh, "source", lambda: "token")
    monkeypatch.setattr(gh, "_fetch_runs", lambda **kw: ([{"id": 2, "created_at": 1}], {}))
    runs, _ = gh.get_runs(force=True)
    assert runs == [{"id": 2, "created_at": 1}]


def test_only_one_background_refresh_at_a_time(monkeypatch):
    import threading
    from tdi_portal import github_actions as gh
    gate, calls = threading.Event(), []
    monkeypatch.setattr(gh, "get_runs", lambda force=False: (calls.append(1), gate.wait(2)))
    monkeypatch.setattr(gh, "fill_jobs", lambda: 0)
    gh._refreshing.clear()
    gh.refresh_in_background()
    gh.refresh_in_background()
    gate.set()
    for _ in range(50):
        if not gh._refreshing.is_set():
            break
        time.sleep(0.02)
    assert calls == [1]


def test_job_summaries_are_saved_and_reused_after_a_restart(monkeypatch):
    """A finished run's jobs are read from GitHub once; after a restart they
    come from the database instead of another call."""
    from tdi_portal import db
    from tdi_portal import github_actions as gh
    from sqlalchemy import delete
    from sqlalchemy.orm import Session
    with Session(db.engine) as s, s.begin():
        s.execute(delete(db.RunJobs))
    monkeypatch.setattr(gh, "_jobs_cache", {})
    reads = []

    def summary(client, run, limited):
        reads.append(run["id"])
        return {"queue_s": 3, "jobs": [{"name": "smoke", "duration_s": 60, "conclusion": "success", "url": ""}]}
    monkeypatch.setattr(gh, "_job_summary", summary)
    runs = [{"id": 101, "attempt": 1, "status": "completed", "created_at": 2},
            {"id": 102, "attempt": 2, "status": "completed", "created_at": 1},
            {"id": 103, "attempt": 1, "status": "in_progress", "created_at": 3}]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        gh._attach_jobs(None, pool, [dict(r) for r in runs])
    assert sorted(reads) == [101, 102]
    # "Restart": the in-process cache is empty again.
    monkeypatch.setattr(gh, "_jobs_cache", {})
    reads.clear()
    again = [dict(r) for r in runs]
    with ThreadPoolExecutor(2) as pool:
        gh._attach_jobs(None, pool, again)
    assert reads == [] and again[0]["queue_s"] == 3 and again[1]["jobs"][0]["name"] == "smoke"
    assert "jobs" not in again[2]                    # a running run isn't saved or attached
    assert db.load_run_jobs([(102, 1)]) == {}        # keyed by attempt too


def test_a_database_problem_only_means_reading_from_github(monkeypatch):
    from tdi_portal import db
    from tdi_portal import github_actions as gh

    def broken(*a, **kw):
        raise RuntimeError("database is down")
    monkeypatch.setattr(db, "load_run_jobs", broken)
    monkeypatch.setattr(db, "save_run_jobs", broken)
    monkeypatch.setattr(gh, "_jobs_cache", {})
    monkeypatch.setattr(gh, "_job_summary", lambda c, r, l: {"queue_s": 1, "jobs": []})
    from concurrent.futures import ThreadPoolExecutor
    runs = [{"id": 7, "attempt": 1, "status": "completed", "created_at": 1}]
    with ThreadPoolExecutor(1) as pool:
        gh._attach_jobs(None, pool, runs)
    assert runs[0]["queue_s"] == 1


def test_server_start_warms_the_cache_only_when_connected(monkeypatch):
    from tdi_portal import github_actions as gh
    started = []
    monkeypatch.setattr(gh, "refresh_in_background", lambda: started.append(1))
    monkeypatch.setattr(gh, "is_configured", lambda: False)
    gh.warm()
    assert started == []
    monkeypatch.setattr(gh, "is_configured", lambda: True)
    gh.warm()
    assert started == [1]


def test_pages_are_half_size_and_the_slice_limit_follows():
    from tdi_portal import github_actions as gh
    assert gh.PAGE_SIZE == 50 and gh.MAX_SLICE_PAGES == gh.SEARCH_LIMIT // gh.PAGE_SIZE == 20


# ---- environment filter (from job names) ----

def _env_state():
    from tdi_portal.pages.github_actions import ActionsState
    st = ActionsState(_reflex_internal_init=True)
    now = gh.time.time()
    job = lambda name, ok=True: {"name": name, "duration_s": 60.0, "conclusion": "success" if ok else "failure", "url": ""}
    base = {"repo": REPO, "project": "okta_one_studio", "event": "schedule", "status": "completed", "attempt": 1,
            "branch": "main", "actor": "", "started_at": now - 600, "finished_at": now - 60, "duration_s": 540.0,
            "url": "", "queue_s": 5.0, "workflow": "okta-one-studio-smoke.yml", "name": "Studio Smoke"}
    st._runs = [
        {**base, "id": 1, "created_at": now - 3600, "conclusion": "failure",
         "jobs": [job("Studio Smoke [dev]"), job("Studio Smoke [uat]", False), job("Summary")]},
        {**base, "id": 2, "created_at": now - 7200, "conclusion": "success", "jobs": [job("P0 Smoke - dev")]},
        {**base, "id": 3, "created_at": now - 9000, "conclusion": "success", "jobs": [job("Build")]},
    ]
    st.allowed_projects, st.project = ["okta_one_studio"], "okta_one_studio"
    return st


def test_env_filter_keeps_runs_with_that_env_and_only_its_jobs():
    st = _env_state()
    assert {r["id"] for r in st._scoped(7)} == {1, 2, 3}
    st.env = "uat"
    runs = st._scoped(7)
    assert [r["id"] for r in runs] == [1]
    assert [j["name"] for j in runs[0]["jobs"]] == ["Studio Smoke [uat]", "Summary"]
    assert runs[0]["conclusion"] == "failure"  # its uat job failed
    st.env = "dev"
    assert {r["id"]: r["conclusion"] for r in st._scoped(7)} == {1: "success", 2: "success"}  # dev passed in run 1
    assert st._runs[0]["jobs"][1]["name"] == "Studio Smoke [uat]"  # the shared runs are not changed


def test_env_counts_links_and_bad_values():
    from tdi_portal.pages.github_actions import ActionsState
    st = _env_state()
    assert ActionsState.computed_vars["env_counts"].fget(st) == {"all": "3", "dev": "2", "uat": "1", "prod": "0"}
    ActionsState.event_handlers["set_env"].fn(st, "uat")
    assert st.env == "uat"
    ActionsState.event_handlers["set_env"].fn(st, "staging")
    assert st.env == "uat"
    assert "env=uat" in ActionsState.computed_vars["share_link"].fget(st)
    st.env = "all"
    assert "env=" not in ActionsState.computed_vars["share_link"].fget(st)


# ---- PR #37 review ----

def test_a_fresh_cache_is_served_without_waiting_on_a_busy_lock(monkeypatch):
    """fill_jobs can hold _fetch_lock for a minute; a cached read mustn't wait."""
    from tdi_portal import github_actions as gh
    monkeypatch.setattr(gh, "_runs", [{"id": 1}])
    monkeypatch.setattr(gh, "_runs_meta", {"as_of": 1})
    monkeypatch.setattr(gh, "_runs_loaded_at", time.time())
    monkeypatch.setattr(gh, "refresh_in_background", lambda: pytest.fail("fresh: no refresh"))
    assert gh._fetch_lock.acquire(timeout=1)
    try:
        assert gh.get_runs() == ([{"id": 1}], {"as_of": 1})
    finally:
        gh._fetch_lock.release()


def test_concurrent_callers_start_one_background_refresh(monkeypatch):
    import threading
    from tdi_portal import github_actions as gh
    gate, calls = threading.Event(), []
    monkeypatch.setattr(gh, "get_runs", lambda force=False: (calls.append(1), gate.wait(2)))
    monkeypatch.setattr(gh, "fill_jobs", lambda: 0)
    gh._refreshing.clear()
    start = threading.Barrier(8)

    def go():
        start.wait()
        gh.refresh_in_background()
    threads = [threading.Thread(target=go) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    gate.set()
    for _ in range(50):
        if not gh._refreshing.is_set():
            break
        time.sleep(0.02)
    assert calls == [1]


def test_a_failed_save_is_retried_on_the_next_one(monkeypatch):
    from tdi_portal import db
    from tdi_portal import github_actions as gh
    saved, down = [], [True]

    def save(batch):
        if down[0]:
            raise RuntimeError("database is down")
        saved.append(dict(batch))
    monkeypatch.setattr(db, "save_run_jobs", save)
    monkeypatch.setattr(gh, "_unsaved", {})
    gh._save_jobs({(1, 1): {"queue_s": 1, "jobs": []}})
    assert saved == [] and (1, 1) in gh._unsaved
    down[0] = False
    gh._save_jobs({(2, 1): {"queue_s": 2, "jobs": []}})
    assert set(saved[0]) == {(1, 1), (2, 1)} and gh._unsaved == {}
    gh._save_jobs({})  # nothing pending, nothing new: no write
    assert len(saved) == 1


def test_env_conclusion_does_not_depend_on_job_order():
    st = _env_state()
    jobs = [{"name": "A [uat]", "duration_s": 1.0, "conclusion": "cancelled", "url": ""},
            {"name": "B [uat]", "duration_s": 1.0, "conclusion": "failure", "url": ""}]
    st.env = "uat"
    for order in (jobs, jobs[::-1]):
        st._runs = [{**st._runs[0], "jobs": list(order)}]
        assert st._scoped(7)[0]["conclusion"] == "failure"


def test_a_view_link_without_env_means_all_environments(actions_page, monkeypatch):
    actions_page.env = "uat"
    _enter_actions(actions_page, monkeypatch, "/gitops?project=external_cs&days=7&branch=default", ["external_cs"])
    assert actions_page.env == "all"
    actions_page.env = "uat"
    _enter_actions(actions_page, monkeypatch, "/gitops", ["external_cs"])
    assert actions_page.env == "uat"  # a bare visit keeps the session's choice
    _enter_actions(actions_page, monkeypatch, "/gitops?env=dev", ["external_cs"])
    assert actions_page.env == "dev"
