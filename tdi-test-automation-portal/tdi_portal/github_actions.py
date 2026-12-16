"""Read GitHub Actions runs for the test repos, and start runs. Plain httpx —
no Reflex imports.

The GitHub Actions tab shows how the CI pipelines behave (reliability, speed,
queue time), which the Dashboard can't: it only sees the reports a run uploads.

Auth: the portal's GitHub App (tdi-devprod-portal-gh-app), the same one the
Workflows tab uses. github_app.installation_token() mints a 1-hour installation
token from the App's key in Secrets Manager (TDI_GITHUB_APP_SECRET_ARN) and
refreshes it; every call here uses it. The App is installed on
atko-bt/tdi-regression-tests-ai-agents only, with:

- Actions: write  — read runs and jobs, and start runs (workflow_dispatch)
- Metadata: read  — the repo's default branch
- Contents: read  — the workflow files (each workflow's triggers, schedule and
  dispatch inputs) and, for the Run tests tab, the test code (read_file,
  list_tests_tree). Checked at run time, not assumed: without it, triggers
  come from the events the runs show and runs start with each workflow's
  default inputs (see _fetch_triggers).
- Contents: write / Pull requests — NOT granted: the App never pushes. A fix
  PR from the Run tests tab is opened by the test repo's portal-fix-pr.yml,
  with that job's own token.

For local development without the App secret, GITHUB_TOKEN or `gh auth token`
is used instead (your own permissions apply).

With neither, get_runs raises NotConnected and the tab says so; nothing else in
the portal depends on this module.

Keeping it current (poll): while the tab is open, the page calls poll() about
once a minute. It reads only the newest page of runs (one call), sends the
ETag of the last answer, and merges what changed into the shared cache. When
nothing changed GitHub answers 304 Not Modified, which doesn't count against
the rate limit. A full re-read of the window happens at most every
FULL_REFRESH_SECONDS, or on Refresh.

Cost: a full read is one list call per 100 runs in the window (~11 for 60 days
today), plus one jobs call per completed run, cached for the life of the
process since a finished run's jobs never change. A poll is one call, free
when nothing changed. Everything is shared by every user, so the cost doesn't
grow with the number of people on the tab. The App's installation token allows
15,000 requests an hour.
"""

import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
from botocore.exceptions import BotoCoreError, ClientError

from tdi_portal import github_app
from tdi_portal.roles import team_for_project

API = "https://api.github.com"
REPOS = ["atko-bt/tdi-regression-tests-ai-agents"]

# The longest range the tab offers. Twice that is fetched so every range can be
# compared with the period just before it; switching range never refetches.
MAX_RANGE_DAYS = 30
WINDOW_DAYS = 2 * MAX_RANGE_DAYS
RUNS_TTL_SECONDS = 300
# The page polls about this often while the tab is open; polls closer together
# than this (several users, several tabs) reuse the last answer.
POLL_SECONDS = 60
# A poll only sees the newest page; a full read also catches runs that changed
# further back (e.g. a re-run of an old run). Hourly is plenty for that.
FULL_REFRESH_SECONDS = 3600
# 50, not GitHub's max of 100: each run is ~14 KB of JSON, so a 100-run page
# is ~1.4 MB and takes ~3 s; two 50-run pages fetched in parallel take ~1.3 s
# each. The newest-page poll still sees every run that changes between polls.
PAGE_SIZE = 50
# GitHub's list-runs search returns at most 1,000 results per query when
# filtering by `created`; _list_pages splits the window by date to stay under it.
SEARCH_LIMIT = 1000
# Pages GitHub returns within one created-range query (SEARCH_LIMIT / page size).
MAX_SLICE_PAGES = SEARCH_LIMIT // PAGE_SIZE
# Parallel reads. GitHub also has a short-term "secondary" limit on bursts;
# 32 at once tripped it on a cold fetch. 8 stays clear while a cold fetch of
# ~600 runs' jobs still finishes in under a minute (only new runs after that).
WORKERS = 8
TIMEOUT = httpx.Timeout(15.0, connect=5.0)

# Workflow file -> project. Explicit rather than derived from the file name, so
# a renamed or oddly named workflow is never mis-filed. Workflows not listed
# (PR lint, Copilot, Dependabot) aren't test pipelines and are left out.
WORKFLOW_PROJECTS = {
    "okta-one-regression.yml": "okta_one",
    "okta-one-smoke.yml": "okta_one",
    "okta-one-ui-suites-1-9.yml": "okta_one",
    "okta-one-ui-tests.yml": "okta_one",
    "okta-one-integration-tests.yml": "okta_one",
    "okta-one-security-tests.yml": "okta_one",
    "okta-one-workday-tests.yml": "okta_one",
    "okta-one-studio-regression.yml": "okta_one_studio",
    "okta-one-studio-smoke.yml": "okta_one_studio",
    "okta-one-studio-canary.yml": "okta_one_studio",
    "udp-regression.yml": "okta_one_udp",
    "udp-smoke.yml": "okta_one_udp",
    "external-cs-regression.yml": "external_cs",
    "external-cs-eval-tests.yml": "external_cs",
    "external-cs-beacon-ui-cases.yml": "external_cs",
    "external-cs-jailbreak-smoke.yml": "external_cs",
    "external-cs-security-tests.yml": "external_cs",
    "external-cs-attack-tests.yml": "external_cs",
    "external-cs-prod-chat-smoke.yml": "external_cs",
    "build-and-publish-image.yml": "infra",
}

# Started only from the Run tests tab, for any project (the project is one of
# its inputs), so it isn't one project's pipeline and stays out of
# WORKFLOW_PROJECTS: GitOps doesn't list it. Its starts are authorised by the
# project in the inputs (pages/run_tests.py).
PORTAL_RUN_WORKFLOW = "run-selected-tests.yml"
# Opens a draft PR with a fix prepared on the tab (pages/test_fix.py).
PORTAL_FIX_WORKFLOW = "portal-fix-pr.yml"


def workflow_team(workflow: str):
    """The team that owns a workflow, from its file name or ".github/workflows/x.yml".
    The one lookup every dispatch entry point uses to authorise a run."""
    return team_for_project(WORKFLOW_PROJECTS.get(workflow.rsplit("/", 1)[-1]))


# Orchestrators run their children via workflow_call, so their own duration
# spans the children's; flag them so the list can say so.
ORCHESTRATORS = {
    "okta-one-regression.yml",
    "okta-one-studio-regression.yml",
    "udp-regression.yml",
    "external-cs-regression.yml",
}


class NotConnected(Exception):
    """Neither the GitHub App nor a local token is configured."""


class GitHubError(Exception):
    """GitHub answered, but not with data (bad token, no access, rate limit)."""


class RateLimited(GitHubError):
    """The token's hourly quota is used up; every further call fails until reset."""


_runs: list[dict] = []
_runs_loaded_at = 0.0
# When the cache last got a full read of the window, and the last poll.
_full_loaded_at = 0.0
_polled_at = 0.0
# repo -> ETag of the newest-page answer, for conditional requests.
_etags: dict[str, str] = {}
# {"source": "app"|"token", "as_of": unix ts, "triggers", "default_branch", "contents": bool}
_runs_meta: dict = {}
# Held for the whole fetch so a second caller reuses the result instead of
# starting a duplicate fetch.
_fetch_lock = threading.Lock()
# run id -> job summary. A completed run's jobs never change.
# Keyed by (run id, attempt): a re-run keeps its run id and bumps run_attempt,
# so caching by id alone would keep showing attempt 1's jobs.
_jobs_cache: dict[tuple[int, int], dict] = {}
# Local fallback, resolved once per process: `gh auth token` spawns a subprocess.
_token: str | None = None
_token_lock = threading.Lock()


def _local_token() -> str:
    global _token
    with _token_lock:
        if _token is None:
            _token = os.environ.get("GITHUB_TOKEN", "").strip()
            if not _token and shutil.which("gh"):
                try:
                    out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=5, check=False)
                    _token = out.stdout.strip() if out.returncode == 0 else ""
                except (OSError, subprocess.SubprocessError):
                    _token = ""
        return _token


def source() -> str:
    """"app" (the GitHub App), "token" (local GITHUB_TOKEN / gh) or ""."""
    if github_app.is_configured():
        return "app"
    return "token" if _local_token() else ""


def is_configured() -> bool:
    return bool(source())


def _bearer() -> str:
    kind = source()
    if kind == "app":
        try:
            return github_app.installation_token()
        except github_app.AppNotInstalled as e:
            raise GitHubError("The portal's GitHub App isn't installed on the test repo yet.") from e
        except github_app.GitHubError as e:
            raise GitHubError(f"The portal's GitHub App couldn't sign in ({e.status}).") from e
        except (BotoCoreError, ClientError, KeyError, ValueError) as e:
            raise GitHubError(f"Couldn't read the GitHub App's credentials: {type(e).__name__}.") from e
        except OSError as e:
            # github_app uses urllib: a network failure is URLError/TimeoutError
            # (both OSError), not httpx.HTTPError. Unconverted, it escapes the
            # page handlers and leaves loading/run_busy stuck on.
            raise GitHubError(f"Couldn't reach GitHub to sign in the portal's GitHub App: {type(e).__name__}.") from e
    if kind == "token":
        return _local_token()
    raise NotConnected("The portal's GitHub App isn't configured (TDI_GITHUB_APP_SECRET_ARN is unset).")


def workflow_url(repo: str, workflow: str) -> str:
    return f"https://github.com/{repo}/actions/workflows/{workflow}"


# Local development only: if the App lacks Contents: read, read workflow files
# (triggers, schedules, dispatch inputs) with GITHUB_TOKEN / your gh login. On
# ECS there is no such login, so this does nothing there. Set
# GITHUB_ACTIONS_LOCAL_FILES=0 to see exactly what the App alone can do.
LOCAL_FILES_FALLBACK = os.environ.get("GITHUB_ACTIONS_LOCAL_FILES", "").strip() != "0"


def _client() -> httpx.Client:
    return _token_client(_bearer())


def _token_client(token: str) -> httpx.Client:
    return httpx.Client(
        base_url=API,
        timeout=TIMEOUT,
        limits=httpx.Limits(max_connections=WORKERS, max_keepalive_connections=WORKERS),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "tdi-test-automation-portal",
        },
    )


def _check(resp: httpx.Response) -> dict:
    if resp.status_code == 200:
        return resp.json()
    if resp.status_code == 401:
        raise GitHubError("GitHub rejected the portal's credentials (401).")
    if resp.status_code in (403, 429):
        if resp.headers.get("x-ratelimit-remaining") == "0":
            reset = int(resp.headers.get("x-ratelimit-reset", "0") or 0)
            mins = max(1, round((reset - time.time()) / 60)) if reset else None
            raise RateLimited("GitHub rate limit reached" + (f"; it resets in about {mins} min." if mins else "."))
        # Secondary (burst) limit: quota left, but GitHub asks us to back off.
        if resp.status_code == 429 or "retry-after" in resp.headers or "secondary rate limit" in resp.text.lower():
            wait = resp.headers.get("retry-after", "")
            raise RateLimited("GitHub asked the portal to slow down" + (f"; retry in {wait}s." if wait.isdigit() else "."))
        raise GitHubError(f"The portal can't read Actions on this repo ({resp.status_code}). The GitHub App needs Actions access.")
    if resp.status_code == 404:
        raise GitHubError("Repo not found, or the GitHub App isn't installed on it (404).")
    raise GitHubError(f"GitHub returned {resp.status_code}.")


def get_runs(force: bool = False) -> tuple[list[dict], dict]:
    """Return (runs, meta) for every tracked workflow in the last WINDOW_DAYS,
    newest first. meta is {"source": "app"|"token", "as_of": unix ts,
    "triggers", "default_branch", "contents": bool}. Served from the shared
    cache unless it is older than RUNS_TTL_SECONDS or force is set. Raises
    NotConnected, GitHubError, or httpx.HTTPError on a network failure."""
    started = time.time()
    # Something is cached but old: answer with it now and refresh in the
    # background, so a visitor never waits for the ~25 s full read (unless
    # they pressed Refresh). The page's poll picks up the new runs.
    # Any cached read that isn't forced returns before the lock: a background
    # refresh or fill_jobs can hold it for a minute (reading job details).
    if _runs_loaded_at and not force:
        if time.time() - _runs_loaded_at >= RUNS_TTL_SECONDS:
            refresh_in_background()
        return _runs, _runs_meta
    with _fetch_lock:
        # Someone else finished a fetch while we waited for the lock: reuse it.
        fresh = time.time() - _runs_loaded_at < RUNS_TTL_SECONDS
        if _runs_loaded_at and (fresh and not force or _runs_loaded_at >= started):
            return _runs, _runs_meta
        kind = source()
        # Cold start: show runs first, fill job data after (fill_jobs).
        runs, extra = _fetch_runs(with_jobs=bool(_jobs_cache))
        meta = {"source": kind, "as_of": time.time(), **extra}
        _set_cache(runs, meta, full=True)
        return runs, meta


_refreshing = threading.Event()
_refreshing_lock = threading.Lock()


def refresh_in_background() -> None:
    """Re-read the runs on a thread (one at a time); errors are kept for the
    next foreground fetch to report. Used for stale-while-revalidate and to
    warm the cache at server start."""
    # Check and set together, so concurrent callers start one worker only.
    with _refreshing_lock:
        if _refreshing.is_set():
            return
        _refreshing.set()

    def work():
        try:
            get_runs(force=True)
            fill_jobs()
        except Exception:  # not connected, rate limited, network: the next visit shows it
            pass
        finally:
            _refreshing.clear()
    threading.Thread(target=work, name="gh-runs-refresh", daemon=True).start()


def warm() -> None:
    """At server start: read the runs and their jobs before anyone opens the
    tab, so the first visitor gets cached data instead of a ~25 s read and a
    minute of "Reading job details"."""
    if is_configured():
        refresh_in_background()


def _set_cache(runs: list[dict], meta: dict, full: bool = False) -> None:
    global _runs, _runs_loaded_at, _runs_meta, _full_loaded_at
    _runs, _runs_loaded_at, _runs_meta = runs, time.time(), meta
    if full:
        _full_loaded_at = _runs_loaded_at
        _etags.clear()  # the next poll re-reads the newest page in full


def poll() -> tuple[bool, dict]:
    """Bring the shared cache up to date cheaply; returns (changed, meta).

    Nothing loaded yet, or the last full read older than FULL_REFRESH_SECONDS:
    a full read (get_runs). Otherwise one call for the newest page of each repo,
    conditional on its ETag: 304 means nothing changed and costs no rate limit.
    A 200 replaces those runs in the cache by id, so a run that went from
    queued to running to done is updated in place, and adds new ones. Polls
    within POLL_SECONDS of the last one (other users, other tabs) reuse it.
    Every successful poll counts as fresh for get_runs, so a quiet stretch
    doesn't trigger a full read when someone else opens the tab; meta["as_of"]
    still moves only when the content changed. Raises like get_runs."""
    global _polled_at, _runs_loaded_at
    if not _runs_loaded_at or time.time() - _full_loaded_at > FULL_REFRESH_SECONDS:
        before = _runs_loaded_at
        runs, meta = get_runs(force=bool(_runs_loaded_at))
        return _runs_loaded_at != before, meta
    with _fetch_lock:
        if time.time() - _polled_at < POLL_SECONDS:
            return False, _runs_meta
        _polled_at = time.time()
        fresh: list[dict] = []
        with _client() as gh:
            for repo in REPOS:
                headers = {"If-None-Match": _etags[repo]} if repo in _etags else {}
                resp = gh.get(f"/repos/{repo}/actions/runs", params={"per_page": PAGE_SIZE}, headers=headers)
                if resp.status_code == 304:
                    continue
                data = _check(resp)
                if etag := resp.headers.get("etag"):
                    _etags[repo] = etag
                fresh += [run for r in data.get("workflow_runs", []) if (run := _run(repo, r)) is not None]
            changed = _merge(fresh)
            if changed:
                # Job data for the runs that just finished; one call each.
                with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                    _attach_jobs(gh, pool, _runs)
        _runs_loaded_at = time.time()  # checked just now, changed or not
        if changed:
            _runs_meta["as_of"] = _runs_loaded_at
        return changed, _runs_meta


def _merge(fresh: list[dict]) -> bool:
    """Put fresh runs into the cache, replacing older copies by id. True if
    anything new or different arrived. Keeps the cache to the window."""
    global _runs
    if not fresh:
        return False
    by_id = {r["id"]: r for r in _runs}
    changed = False
    for r in fresh:
        old = by_id.get(r["id"])
        if old is None or _status_key(old) != _status_key(r):
            if old is not None and old.get("attempt") == r.get("attempt"):
                # Same attempt: keep job data already read for it.
                r["queue_s"], r["jobs"] = old.get("queue_s"), old.get("jobs") or []
            by_id[r["id"]] = r
            changed = True
    if changed:
        cutoff = time.time() - WINDOW_DAYS * 86400
        _runs = sorted((r for r in by_id.values() if r["created_at"] >= cutoff), key=lambda r: r["created_at"], reverse=True)
    return changed


def remember_run(run: dict) -> None:
    """Put one run read directly (run_status) into the shared cache, so a
    re-run's new attempt shows everywhere, not only under "Runs you started"."""
    with _fetch_lock:
        _merge([run])


def _status_key(r: dict) -> tuple:
    return r.get("status"), r.get("conclusion"), r.get("attempt"), r.get("duration_s")


def parse_triggers(text: str) -> dict:
    """{"events": [...], "crons": [...]} from a workflow file's `on:` block.

    Handles `on: push`, `on: [push, pull_request]` and the mapping form. A small
    scanner rather than a YAML dependency: only the top-level `on:` keys and
    any `cron:` strings under it are needed."""
    m = re.search(r"""^(?:on|"on"|'on'):[ \t]*(.*)$""", text, re.M)
    if not m:
        return {"events": [], "crons": []}
    inline = m.group(1).split("#", 1)[0].strip()
    if inline:
        return {"events": [e.strip(" '\"") for e in inline.strip("[]").split(",") if e.strip()], "crons": []}
    block = []
    for line in text[m.end():].split("\n")[1:]:
        if line.strip() and not line.startswith((" ", "\t")):
            break
        block.append(line)
    body = "\n".join(block)
    indent = min((len(l) - len(l.lstrip()) for l in block if l.strip() and not l.lstrip().startswith("#")), default=2)
    return {
        "events": re.findall(rf"^ {{{indent}}}([A-Za-z_]+):", body, re.M),
        "crons": re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", body),
    }


# ---- starting runs (workflow_dispatch) ----
#
# On whenever the GitHub App is configured: its installation has Actions: write.
# GITHUB_ACTIONS_DISPATCH=0 switches it off. Who may start runs is enforced by
# the page's start_run handler with UserState.can(TRIGGER_JOB), server-side,
# not by the button. Choosing inputs needs the workflow file (Contents: read);
# without it a run starts with the workflow's own defaults.

DISPATCH_ENABLED = os.environ.get("GITHUB_ACTIONS_DISPATCH", "").strip() != "0"
# GitHub accepts at most 25 inputs per dispatch.
MAX_DISPATCH_INPUTS = 25


class DispatchError(Exception):
    """A run couldn't be started; the message says why, for the user."""


def choice_default(i: dict) -> str:
    """The option a choice input starts on. Some workflows set a default that is
    only the key of an option ("pii_masking" for "pii_masking - PII masking
    validation …") and match it by prefix in the job (`case "$SUITE" in
    pii_masking*)`). Resolve it to that option so the form shows it and the
    value sent is one GitHub lists."""
    default = i.get("default") or ""
    if i.get("type") != "choice" or not i.get("options") or default in i["options"]:
        return default
    return next((o for o in i["options"] if o.split(" ", 1)[0] == default), default)


def validate_dispatch(spec: list[dict], values: dict[str, str]) -> dict[str, str]:
    """The inputs to send: only names the workflow declares, every required one
    present, choices within their options, booleans as "true"/"false". Raises
    DispatchError naming the first bad input."""
    known = {i["name"]: i for i in spec}
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise DispatchError(f"Unknown input {unknown[0]!r}.")
    out = {}
    for name, i in known.items():
        value = str(values.get(name, choice_default(i)) or "").strip()
        if i["type"] == "boolean":
            if value.lower() not in ("true", "false", ""):
                raise DispatchError(f"{name} must be true or false.")
            value = value.lower() or "false"
        elif i["type"] == "choice" and value and i["options"] and value not in i["options"]:
            raise DispatchError(f"{name} must be one of the workflow's options.")
        if i["required"] and not value:
            raise DispatchError(f"{name} is required.")
        if value:
            out[name] = value
    if len(out) > MAX_DISPATCH_INPUTS:
        raise DispatchError(f"GitHub accepts at most {MAX_DISPATCH_INPUTS} inputs.")
    return out


def dispatch(repo: str, workflow: str, ref: str, inputs: dict[str, str]) -> str:
    """Start a workflow run; returns the run's URL. See dispatch_run."""
    return dispatch_run(repo, workflow, ref, inputs)["url"]


def dispatch_run(repo: str, workflow: str, ref: str, inputs: dict[str, str]) -> dict:
    """Start a workflow run. Returns {"url", "run_id"}: with
    return_run_details GitHub answers 200 with the new run's id, so the portal
    can follow that exact run; run_id is None if it answers 204 instead. The
    caller validates inputs first."""
    if not DISPATCH_ENABLED:
        raise DispatchError("Starting runs from the portal is switched off (GITHUB_ACTIONS_DISPATCH=0).")
    if not is_configured():
        raise DispatchError("The portal's GitHub App isn't configured, so it can't start runs.")
    if workflow not in WORKFLOW_PROJECTS and workflow not in (PORTAL_RUN_WORKFLOW, PORTAL_FIX_WORKFLOW) or repo not in REPOS:
        raise DispatchError("That workflow isn't one the portal tracks.")
    if not re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", ref):
        raise DispatchError("That branch name isn't valid.")
    with _client() as gh:
        resp = gh.post(f"/repos/{repo}/actions/workflows/{workflow}/dispatches",
                       json={"ref": ref, "inputs": inputs, "return_run_details": True})
    if resp.status_code in (200, 204):
        body = resp.json() if resp.status_code == 200 and resp.content else {}
        run_id = body.get("workflow_run_id")
        return {"url": body.get("html_url") or f"{workflow_url(repo, workflow)}?query=branch%3A{ref}",
                "run_id": int(run_id) if isinstance(run_id, int) or str(run_id).isdigit() else None}
    if resp.status_code == 403:
        raise DispatchError("The portal's GitHub App can't start runs here. It needs Actions: write on this repo.")
    if resp.status_code == 422:
        msg = (resp.json() or {}).get("message", "") if resp.content else ""
        raise DispatchError(f"GitHub rejected the run: {msg or 'check the branch and inputs.'}")
    if resp.status_code == 404:
        # The App is installed (it's how this request got here), so a 404 means
        # the workflow file isn't on the repo's default branch: GitHub only
        # dispatches workflows that exist there.
        raise DispatchError(f"{workflow} isn't on the test repo's default branch yet, so GitHub can't start it. "
                            "It starts working once it's merged.")
    _check(resp)  # 401 / rate limit: the same messages as reads
    raise DispatchError(f"GitHub returned {resp.status_code}.")


def run_status(repo: str, run_id: int) -> dict | None:
    """One run's live status, shaped like the cache's runs (status,
    conclusion, duration_s, url, attempt), or None if GitHub can't find it.
    Used for runs started from the portal, so their state is current even
    between polls, and even before the run reaches the newest page."""
    if repo not in REPOS:
        return None
    with _client() as gh:
        resp = gh.get(f"/repos/{repo}/actions/runs/{run_id}")
    if resp.status_code == 404:
        return None
    return _run(repo, _check(resp), portal_run=True)


def run_progress(repo: str, run_id: int) -> dict:
    """{"current": job (and step) running now, "failed": [failed job names]}
    for one run, from its jobs. One call. Empty values if it can't be read."""
    if repo not in REPOS:
        return {"current": "", "failed": []}
    with _client() as gh:
        resp = gh.get(f"/repos/{repo}/actions/runs/{run_id}/jobs", params={"per_page": 100})
    if resp.status_code != 200:
        return {"current": "", "failed": []}
    jobs = resp.json().get("jobs", [])
    current = ""
    for j in jobs:
        if j.get("status") == "in_progress":
            step = next((s.get("name") for s in j.get("steps") or [] if s.get("status") == "in_progress"), "")
            current = j.get("name", "") + (f" › {step}" if step else "")
            break
    failed = [j.get("name", "") for j in jobs if j.get("conclusion") in ("failure", "timed_out")]
    return {"current": current, "failed": failed}


def run_jobs(repo: str, run_id: int, attempt: int) -> list[dict]:
    """One attempt's jobs (id, name, status, conclusion, started_at,
    completed_at), for the AI failure analysis to find the job that uploaded a
    report. One call; a run has well under 100 jobs. Raises GitHubError."""
    if repo not in REPOS:
        raise GitHubError("That run isn't in a repo the portal tracks.")
    with _client() as gh:
        resp = gh.get(f"/repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs", params={"per_page": 100})
    return _check(resp).get("jobs", [])


def job_log(repo: str, job_id: int, max_bytes: int) -> str:
    """The last max_bytes of one job's log, as text, downloaded as the Logs
    viewer's are (_download: GitHub's signed redirect, fetched without the
    portal's token and trusting the Okta CA bundle). Raises GitHubError. A
    failed download is reported by its status or error type only: httpx's own
    message carries the signed URL, which opens the whole log while it's valid."""
    if repo not in REPOS:
        raise GitHubError("That run isn't in a repo the portal tracks.")
    try:
        with _client() as gh:
            data = _download(gh, f"/repos/{repo}/actions/jobs/{job_id}/logs")
    except httpx.HTTPStatusError as e:
        raise GitHubError(f"Downloading the job's log failed ({e.response.status_code}).") from None
    except httpx.HTTPError as e:
        raise GitHubError(f"Downloading the job's log failed ({type(e).__name__}).") from None
    # Only the end is kept: pytest prints its failures last.
    return data[-max_bytes:].decode("utf-8", "ignore")


def cancel_run(repo: str, run_id: int) -> None:
    """Ask GitHub to cancel a queued or running run (Actions: write). The
    caller checks the user may (their own run, Trigger jobs on its team)."""
    if not DISPATCH_ENABLED:
        raise DispatchError("Changing runs from the portal is switched off (GITHUB_ACTIONS_DISPATCH=0).")
    if repo not in REPOS:
        raise DispatchError("That run isn't in a repo the portal tracks.")
    with _client() as gh:
        resp = gh.post(f"/repos/{repo}/actions/runs/{run_id}/cancel")
    if resp.status_code in (202, 204):
        return
    if resp.status_code == 409:
        raise DispatchError("This run has already finished, so it can't be cancelled.")
    if resp.status_code == 403:
        raise DispatchError("The portal's GitHub App can't cancel runs here. It needs Actions: write on this repo.")
    _check(resp)
    raise DispatchError(f"GitHub returned {resp.status_code}.")


def rerun_failed(repo: str, run_id: int) -> None:
    """Re-run only the failed jobs of a finished run (Actions: write). GitHub
    keeps the same run id and bumps run_attempt. The caller checks the user
    may (Trigger jobs on the workflow's team)."""
    if not DISPATCH_ENABLED:
        raise DispatchError("Changing runs from the portal is switched off (GITHUB_ACTIONS_DISPATCH=0).")
    if repo not in REPOS:
        raise DispatchError("That run isn't in a repo the portal tracks.")
    with _client() as gh:
        resp = gh.post(f"/repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs")
    if resp.status_code in (201, 202, 204):
        return
    if resp.status_code == 403:
        msg = _message_of(resp)
        if "rerun" in msg.lower() or "not" in msg.lower():
            raise DispatchError(f"GitHub won't re-run this run: {msg}")
        raise DispatchError("The portal's GitHub App can't re-run here. It needs Actions: write on this repo.")
    if resp.status_code == 409:
        raise DispatchError("This run is still in progress or has no failed jobs to re-run.")
    _check(resp)
    raise DispatchError(f"GitHub returned {resp.status_code}.")


def _message_of(resp: httpx.Response) -> str:
    try:
        return (resp.json() or {}).get("message", "") if resp.content else ""
    except ValueError:
        return ""


# GitHub serves logs and artifacts from a redirect to Azure blob storage. On
# the Okta network that hop is TLS-inspected, so it needs the Okta CA bundle on
# top of the public roots (the Docker image installs it system-wide; locally
# it's okta-ca-bundle.crt at the repo root, from scripts/generate-okta-ca-bundle.sh).
_CA_BUNDLE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "okta-ca-bundle.crt")
LOG_TAIL_LINES = 40
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
# Expanded size limits for JUnit files inside an artifact zip: the download cap
# only bounds the compressed bytes, and XML compresses very well.
MAX_JUNIT_BYTES = 10 * 1024 * 1024
MAX_JUNIT_TOTAL_BYTES = 40 * 1024 * 1024


def _download_ctx():
    """The configured trust store first (SSL_CERT_FILE / REQUESTS_CA_BUNDLE:
    the Docker image points them at the system bundle with the Okta roots),
    else certifi's public roots; plus the repo's okta-ca-bundle.crt if present."""
    import ssl
    cafile = next((f for f in (os.environ.get("SSL_CERT_FILE"), os.environ.get("REQUESTS_CA_BUNDLE"))
                   if f and os.path.isfile(f)), None)
    if cafile is None:
        try:
            import certifi
            cafile = certifi.where()
        except ImportError:
            pass
    ctx = ssl.create_default_context(cafile=cafile)
    if os.path.exists(_CA_BUNDLE):
        ctx.load_verify_locations(_CA_BUNDLE)
    return ctx


def _download(gh: httpx.Client, path: str) -> bytes:
    """Follow GitHub's redirect for a log or artifact and return the bytes
    (capped at MAX_DOWNLOAD_BYTES). The redirect target is a short-lived
    signed URL, fetched without GitHub's Authorization header."""
    resp = gh.get(path)
    if resp.status_code != 302 or "location" not in resp.headers:
        _check(resp)
        raise GitHubError(f"GitHub didn't offer a download ({resp.status_code}).")
    with httpx.stream("GET", resp.headers["location"], verify=_download_ctx(), timeout=TIMEOUT) as r:
        if r.is_error:
            # Not raise_for_status(): its message carries the signed URL, which
            # opens the download while it's valid, and callers show the message.
            raise GitHubError(f"The download from GitHub failed ({r.status_code}).")
        chunks, size = [], 0
        for chunk in r.iter_bytes():
            size += len(chunk)
            if size > MAX_DOWNLOAD_BYTES:
                raise GitHubError("That download is too large to show here.")
            chunks.append(chunk)
    return b"".join(chunks)


_TS = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def job_log_tail(repo: str, job_id: int, lines: int = LOG_TAIL_LINES) -> list[str]:
    """The last `lines` lines of one job's log, timestamps and colour codes
    stripped. Works for a running job too (what it has written so far)."""
    if repo not in REPOS:
        return []
    with _client() as gh:
        text = _download(gh, f"/repos/{repo}/actions/jobs/{job_id}/logs").decode("utf-8", "replace")
    out = []
    for line in text.splitlines():
        line = _ANSI.sub("", _TS.sub("", line)).rstrip()
        if line and not line.startswith(("##[group]", "##[endgroup]")):
            out.append(line)
    return out[-lines:]


def run_jobs_brief(repo: str, run_id: int) -> list[dict]:
    """[{id, name, status, conclusion}] for one run's jobs. One call."""
    if repo not in REPOS:
        return []
    with _client() as gh:
        data = _check(gh.get(f"/repos/{repo}/actions/runs/{run_id}/jobs", params={"per_page": 100}))
    return [{"id": j["id"], "name": j.get("name", ""), "status": j.get("status", ""), "conclusion": j.get("conclusion") or ""}
            for j in data.get("jobs", [])]


def failure_summary(repo: str, run_id: int, limit: int = 8) -> dict:
    """Why a run failed, from the JUnit XML its jobs upload as artifacts:
    {"tests": n, "failures": [{"test", "message"}], "source": artifact name}.
    Empty failures if no artifact has a JUnit report."""
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    if repo not in REPOS:
        return {"tests": 0, "failures": [], "source": ""}
    with _client() as gh:
        arts = _check(gh.get(f"/repos/{repo}/actions/runs/{run_id}/artifacts", params={"per_page": 50})).get("artifacts", [])
        total, failures, sources, expanded = 0, [], [], 0
        for a in arts:
            if a.get("expired") or a.get("size_in_bytes", 0) > MAX_DOWNLOAD_BYTES:
                continue
            try:
                z = zipfile.ZipFile(io.BytesIO(_download(gh, f"/repos/{repo}/actions/artifacts/{a['id']}/zip")))
            except (GitHubError, httpx.HTTPError, zipfile.BadZipFile):
                continue
            for info in z.infolist():
                name = info.filename
                if not (name.endswith(".xml") and "junit" in name.lower()):
                    continue
                # Trust neither the header nor the stream: skip a file that says
                # it's too big, and stop reading one that turns out bigger.
                if info.file_size > MAX_JUNIT_BYTES or expanded + info.file_size > MAX_JUNIT_TOTAL_BYTES:
                    continue
                try:
                    with z.open(info) as f:
                        data = f.read(MAX_JUNIT_BYTES + 1)
                except (zipfile.BadZipFile, OSError, RuntimeError):
                    continue
                if len(data) > MAX_JUNIT_BYTES:
                    continue
                expanded += len(data)
                try:
                    root = ET.fromstring(data)
                except ET.ParseError:
                    continue
                sources.append(a["name"])
                for case in root.iter("testcase"):
                    total += 1
                    bad = case.find("failure") if case.find("failure") is not None else case.find("error")
                    if bad is not None:
                        msg = (bad.get("message") or bad.text or "").strip().splitlines()
                        failures.append({"test": case.get("name", "?"), "where": case.get("classname", ""),
                                         "message": (msg[0] if msg else "")[:300]})
    return {"tests": total, "failures": failures[:limit], "more": max(0, len(failures) - limit),
            "source": ", ".join(sorted(set(sources)))}


def _scalar(raw: str) -> str:
    """A YAML scalar as written on one line: quoted (keep everything inside),
    or plain (drop a trailing ` # comment`)."""
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return raw.split(" #", 1)[0].strip()


def parse_dispatch_inputs(text: str) -> list[dict] | None:
    """workflow_dispatch inputs as [{name, type, description, default, options,
    required}], [] for a dispatch with no inputs, None if the workflow can't be
    dispatched. Covers the block-style subset the test repo's workflows use; it
    is checked against a real YAML parse of every workflow in that repo."""
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"^\s+workflow_dispatch:\s*(#.*)?$", l)), None)
    if start is None:
        # Inline forms: `on: workflow_dispatch` / `on: [push, workflow_dispatch]`.
        return [] if "workflow_dispatch" in parse_triggers(text)["events"] else None
    base = len(lines[start]) - len(lines[start].lstrip())

    def block(begin: int, indent: int) -> list[tuple[int, str]]:
        out = []
        for l in lines[begin:]:
            if not l.strip() or l.lstrip().startswith("#"):
                continue
            ind = len(l) - len(l.lstrip())
            if ind <= indent:
                break
            out.append((ind, l.strip()))
        return out

    body = block(start + 1, base)
    at = next((n for n, (_, t) in enumerate(body) if t.split(":")[0] == "inputs"), None)
    if at is None:
        return []
    inputs_indent = body[at][0]
    rest = [(i, t) for i, t in body[at + 1:]]
    rest = rest[:next((n for n, (i, _) in enumerate(rest) if i <= inputs_indent), len(rest))]
    if not rest:
        return []
    name_indent = rest[0][0]
    out, cur, in_options = [], None, False
    for ind, t in rest:
        if ind == name_indent and t.endswith(":"):
            cur = {"name": t[:-1].strip(" '\""), "type": "string", "description": "", "default": "",
                   "options": [], "required": False}
            out.append(cur)
            in_options = False
        elif cur is not None and t.startswith("- ") and in_options:
            cur["options"].append(_scalar(t[2:]))
        elif cur is not None and ":" in t:
            key, _, val = t.partition(":")
            key, val = key.strip(), _scalar(val)
            in_options = key == "options"
            if key == "required":
                cur["required"] = val.lower() == "true"
            elif key in ("type", "description", "default"):
                cur[key] = val
    return out


# Workflow files and the default branch change rarely, so they're re-read at
# most hourly instead of on every 5-minute refresh (saves ~250 calls an hour).
REPO_META_TTL_SECONDS = 3600
# repo -> (read at, default branch, triggers, contents readable, workflow files in the repo)
_repo_meta: dict[str, tuple[float, str, dict, bool, list[str]]] = {}


def _repo_info(gh: httpx.Client, pool: ThreadPoolExecutor, repo: str) -> tuple[str, dict, bool, list[str]]:
    cached = _repo_meta.get(repo)
    if cached and time.time() - cached[0] < REPO_META_TTL_SECONDS:
        return cached[1], cached[2], cached[3], cached[4]
    branch = _check(gh.get(f"/repos/{repo}")).get("default_branch") or "main"
    triggers, readable = _fetch_triggers(gh, pool, repo)
    if not readable and source() == "app" and LOCAL_FILES_FALLBACK and (token := _local_token()):
        # The App can't read workflow files (no Contents: read). Locally,
        # read them with the developer's own gh login so the run form shows
        # every input, as GitHub's own Run workflow does. Reads only; runs are
        # still started by the App.
        with _token_client(token) as local:
            triggers, readable = _fetch_triggers(local, pool, repo)
    present = _active_workflows(gh, repo)
    _repo_meta[repo] = (time.time(), branch, triggers, readable, present)
    return branch, triggers, readable, present


# ---- repo files (Contents: read), for the Run tests tab ----

MAX_FILE_BYTES = 1_000_000
_REF = re.compile(r"[A-Za-z0-9._/-]{1,200}")
_PATH = re.compile(r"[A-Za-z0-9_./-]{1,300}")
_file_cache: dict[tuple, str | None] = {}
_tree_cache: dict[tuple, tuple[float, dict]] = {}
TREE_TTL_SECONDS = 300


def read_file(repo: str, path: str, ref: str) -> str | None:
    """A file's text at a commit or branch, or None if it isn't there (or
    can't be read). Files at a full commit sha never change, so those are
    cached for the life of the process."""
    if repo not in REPOS or not _PATH.fullmatch(path) or ".." in path.split("/") or not _REF.fullmatch(ref):
        return None
    key = (repo, path, ref)
    if key in _file_cache:
        return _file_cache[key]
    with _client() as gh:
        resp = gh.get(f"/repos/{repo}/contents/{path}", params={"ref": ref},
                      headers={"Accept": "application/vnd.github.raw+json"})
    if resp.status_code in (403, 404, 422):
        text = None
    else:
        _check_raw(resp)
        text = resp.content[:MAX_FILE_BYTES].decode("utf-8", "replace")
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        if len(_file_cache) > 2000:
            _file_cache.clear()
        _file_cache[key] = text
    return text


def repo_tree(repo: str, ref: str) -> dict:
    """{"sha": commit, "files": [paths]} of every file at a ref (a branch,
    tag or commit). The ref is resolved to its commit first (the trees
    endpoint answers with the tree's own sha, which the Contents API doesn't
    take as a ref), then that commit's tree is read. Two calls; cached
    TREE_TTL_SECONDS per ref."""
    if repo not in REPOS or not _REF.fullmatch(ref):
        return {"sha": "", "files": []}
    hit = _tree_cache.get((repo, ref))
    if hit and time.time() - hit[0] < TREE_TTL_SECONDS:
        return hit[1]
    with _client() as gh:
        commit = _check(gh.get(f"/repos/{repo}/commits/{ref}"))
        sha = commit.get("sha", "")
        tree_sha = (commit.get("commit") or {}).get("tree", {}).get("sha", "")
        data = _check(gh.get(f"/repos/{repo}/git/trees/{tree_sha or sha}", params={"recursive": "1"}))
    out = {"sha": sha, "files": [t["path"] for t in data.get("tree", []) if t.get("type") == "blob"],
           "truncated": bool(data.get("truncated"))}
    _tree_cache[(repo, ref)] = (time.time(), out)
    return out


def branches_touching(repo: str, paths: list[str]) -> list[dict]:
    """Unmerged branches that change any of these files:
    [{"branch", "files" (those of paths it changes), "portal": bool, "url"}].

    Any branch, not only portal-fix/ ones: a fix may be a person's own branch
    and PR. The App can't read pull requests (no Pull requests permission), so
    branches stand for PRs: a merged branch has nothing ahead of main and drops
    out, and so does one deleted after merging. One call to list branches, one
    compare per branch (at most MAX_FIX_BRANCHES, newest first by name order of
    the API), each cached briefly."""
    if repo not in REPOS or not paths:
        return []
    wanted = set(paths)
    with _client() as gh:
        branches = []
        url, params = f"/repos/{repo}/branches", {"per_page": 100}
        for _ in range(3):
            resp = gh.get(url, params=params)
            branches += [b["name"] for b in _check_list(resp)]
            nxt = resp.links.get("next", {}).get("url") if resp.status_code == 200 else None
            if not nxt:
                break
            url, params = nxt, None
        names = [b for b in branches if b not in ("main", "master")][:MAX_FIX_BRANCHES]
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            changed_by = dict(zip(names, pool.map(lambda b: _branch_files(gh, repo, b), names)))
        out = []
        for branch in names:
            hit = sorted(wanted & set(changed_by[branch]))
            if hit:
                out.append({"branch": branch, "files": hit, "portal": branch.startswith("portal-fix/"),
                            "url": f"https://github.com/{repo}/pulls?q=is%3Apr+head%3A{branch}"})
    return out


_compare_cache: dict[tuple, tuple[float, list[str]]] = {}
COMPARE_TTL_SECONDS = 120


def _branch_files(gh: httpx.Client, repo: str, branch: str) -> list[str]:
    """Files a branch changes compared with main ([] once merged)."""
    hit = _compare_cache.get((repo, branch))
    if hit and time.time() - hit[0] < COMPARE_TTL_SECONDS:
        return hit[1]
    resp = gh.get(f"/repos/{repo}/compare/main...{branch}")
    files = [f.get("filename", "") for f in resp.json().get("files", [])] if resp.status_code == 200 and resp.json().get("ahead_by") else []
    _compare_cache[(repo, branch)] = (time.time(), files)
    return files


MAX_FIX_BRANCHES = 40


def _check_list(resp: httpx.Response) -> list:
    if resp.status_code == 404:
        return []
    data = _check(resp)
    return data if isinstance(data, list) else []


def _check_raw(resp: httpx.Response) -> None:
    """_check for a raw (non-JSON) answer: raises on errors, else returns."""
    if resp.status_code == 200:
        return
    _check(resp)


def _active_workflows(gh: httpx.Client, repo: str) -> list[str]:
    """Tracked workflow files that exist and are enabled in the repo. Needs only
    Actions: read, so it works without Contents: read, and lists workflows that
    have never run (which the run history can't show). One call."""
    data = _check(gh.get(f"/repos/{repo}/actions/workflows", params={"per_page": 100}))
    files = {(w.get("path") or "").rsplit("/", 1)[-1] for w in data.get("workflows", []) if w.get("state") == "active"}
    return [wf for wf in WORKFLOW_PROJECTS if wf in files]


def _fetch_triggers(gh: httpx.Client, pool: ThreadPoolExecutor, repo: str) -> tuple[dict[str, dict], bool]:
    """(triggers, readable): each tracked workflow's real triggers, from its
    file on the default branch, and whether the files can be read at all.

    Needs Contents: read. The first file is tried alone: a 403 there means no
    access, and the other ~20 calls are skipped. Otherwise one call per workflow; a file that can't be read (e.g.
    deleted) is just absent."""
    def one(wf: str) -> tuple[str, dict | None, int]:
        try:
            resp = gh.get(f"/repos/{repo}/contents/.github/workflows/{wf}", headers={"Accept": "application/vnd.github.raw+json"})
        except httpx.HTTPError:
            return wf, None, 0
        if resp.status_code != 200:
            return wf, None, resp.status_code
        return wf, {**parse_triggers(resp.text), "inputs": parse_dispatch_inputs(resp.text)}, 200

    files = list(WORKFLOW_PROJECTS)
    first = one(files[0])
    if first[2] in (401, 403):
        return {}, False
    results = [first, *pool.map(one, files[1:])]
    triggers = {wf: t for wf, t, _ in results if t is not None}
    # Every file 404 on a repo that has these workflows also means no access
    # (GitHub hides private contents behind 404 when a permission is missing).
    return triggers, bool(triggers)


def _fetch_runs(with_jobs: bool = True) -> tuple[list[dict], dict]:
    """(runs, extra): extra carries each workflow's real triggers, each repo's
    default branch, whether the workflow files could be read ("contents") and
    which tracked workflows exist in the repo ("workflows"), which the page
    needs to label and filter runs, list every workflow and build the run form.
    with_jobs=False skips job reads that aren't cached yet (cached ones are
    still attached), so a cold start can show runs in seconds; see
    fill_jobs()."""
    since = (datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    with _client() as gh, ThreadPoolExecutor(max_workers=WORKERS) as pool:
        runs, triggers, default_branch, contents, present = [], {}, {}, True, []
        for repo in REPOS:
            default_branch[repo], repo_triggers, readable, repo_present = _repo_info(gh, pool, repo)
            triggers.update(repo_triggers)
            contents = contents and readable
            present += repo_present
            for batch in _list_pages(gh, pool, repo, since):
                runs += [run for r in batch if (run := _run(repo, r)) is not None]
        _attach_jobs(gh, pool, runs, read_missing=with_jobs)
    runs.sort(key=lambda r: r["created_at"], reverse=True)
    return runs, {"triggers": triggers, "default_branch": default_branch, "contents": contents, "workflows": present}


def _job_key(run: dict) -> tuple[int, int]:
    return run["id"], run.get("attempt") or 1


def jobs_pending(projects: set[str] | None = None) -> int:
    """Completed runs in the cache still without job data; only those of
    `projects` when given (what one user may see)."""
    return sum(1 for r in _runs if r["status"] == "completed" and _job_key(r) not in _jobs_cache
               and (projects is None or r["project"] in projects))


def fill_jobs() -> int:
    """Read missing job data for the cached runs, newest first, and attach it in
    place. Returns how many runs are still missing it (rate limit)."""
    if not _runs:
        return 0
    with _fetch_lock, _client() as gh, ThreadPoolExecutor(max_workers=WORKERS) as pool:
        _attach_jobs(gh, pool, _runs)
    return jobs_pending()


def _list_pages(gh: httpx.Client, pool: ThreadPoolExecutor, repo: str, since: str) -> list[list[dict]]:
    """Every run since `since`. GitHub returns at most 1,000 results per query
    once `created` is used, so a window over that is split in half by date
    (recursively) until each slice fits; within a slice, page 1 carries
    total_count and the rest are fetched in parallel."""
    start = datetime.fromisoformat(since).replace(tzinfo=timezone.utc)
    return _list_slice(gh, pool, repo, start, datetime.now(timezone.utc) + timedelta(minutes=1))


def _list_slice(gh, pool, repo: str, lo: datetime, hi: datetime) -> list[list[dict]]:
    created = f"{lo:%Y-%m-%dT%H:%M:%SZ}..{hi:%Y-%m-%dT%H:%M:%SZ}"

    def page(n: int) -> dict:
        return _check(gh.get(f"/repos/{repo}/actions/runs",
                             params={"per_page": PAGE_SIZE, "page": n, "created": created}))

    first = page(1)
    total = int(first.get("total_count", 0))
    if total > SEARCH_LIMIT and hi - lo > timedelta(hours=1):
        mid = lo + (hi - lo) / 2
        return _list_slice(gh, pool, repo, lo, mid) + _list_slice(gh, pool, repo, mid + timedelta(seconds=1), hi)
    pages = min(-(-total // PAGE_SIZE), MAX_SLICE_PAGES)
    rest = list(pool.map(page, range(2, pages + 1)))
    return [p.get("workflow_runs", []) for p in (first, *rest)]


def _run(repo: str, r: dict, portal_run: bool = False) -> dict | None:
    """One run, shaped for the tab; None for a workflow the portal doesn't
    track. portal_run also accepts PORTAL_RUN_WORKFLOW, with no project (only
    run_status asks for it: the shared cache keeps to tracked workflows)."""
    workflow = (r.get("path") or "").rsplit("/", 1)[-1]
    project = WORKFLOW_PROJECTS.get(workflow)
    if project is None and portal_run and workflow == PORTAL_RUN_WORKFLOW:
        project = ""
    created = _ts(r.get("created_at"))
    if project is None or created is None:
        return None
    started = _ts(r.get("run_started_at")) or created
    finished = _ts(r.get("updated_at")) if r.get("status") == "completed" else None
    return {
        "id": r["id"],
        "repo": repo,
        "workflow": workflow,
        "name": r.get("name") or workflow,
        "project": project,
        "event": r.get("event") or "",
        "status": r.get("status") or "",
        # null until the run finishes; "running" keeps it out of pass/fail.
        "conclusion": r.get("conclusion") or "running",
        "attempt": r.get("run_attempt") or 1,
        "branch": r.get("head_branch") or "",
        "actor": (r.get("triggering_actor") or r.get("actor") or {}).get("login", ""),
        "created_at": created,
        # This attempt's own start and end: run_started_at moves on a re-run,
        # and a long queue separates created_at from the start.
        "started_at": started,
        "finished_at": finished,
        "duration_s": max(0.0, finished - started) if finished else None,
        "url": r.get("html_url") or workflow_url(repo, workflow),
        # Filled by _attach_jobs; None = no job data (in progress, or the read failed).
        "queue_s": None,
        "jobs": [],
    }


def _ts(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _load_saved_jobs(runs: list[dict]) -> None:
    """Fill the in-process cache from the portal database for completed runs
    it doesn't have yet (after a restart or deploy), so they aren't re-read
    from GitHub. A database problem only means reading them from GitHub."""
    missing = [_job_key(r) for r in runs if r["status"] == "completed" and _job_key(r) not in _jobs_cache]
    if not missing:
        return
    try:
        from tdi_portal import db
        _jobs_cache.update(db.load_run_jobs(missing))
    except Exception:
        pass


# Summaries whose database write failed: they're already in _jobs_cache, so
# _attach_jobs won't read (or pass) them again; they're retried from here.
_unsaved: dict[tuple[int, int], dict] = {}


def _save_jobs(read: dict[tuple[int, int], dict]) -> None:
    batch = {**_unsaved, **read}
    if not batch:
        return
    try:
        from tdi_portal import db
        db.save_run_jobs(batch)
    except Exception:
        _unsaved.update(read)  # kept in memory; retried on the next save
    else:
        _unsaved.clear()


def _attach_jobs(gh: httpx.Client, pool: ThreadPoolExecutor, runs: list[dict], read_missing: bool = True) -> None:
    """Attach job summaries; read the missing ones first when read_missing. A
    cold start reads one per run (~600 calls for 60 days, ~50 s), newest
    first; after that only new runs are read."""
    _load_saved_jobs(runs)
    todo = [r for r in runs if r["status"] == "completed" and _job_key(r) not in _jobs_cache] if read_missing else []
    todo.sort(key=lambda r: r["created_at"], reverse=True)
    # Once one read hits the rate limit, every other would too: skip the rest
    # rather than spending the remaining calls on 403s. Runs left without job
    # data are retried on the next fetch, since they aren't cached.
    limited = threading.Event()
    # httpx.Client is thread-safe; the workers share one connection pool.
    read: dict[tuple[int, int], dict] = {}
    for run_id, summary in pool.map(lambda r: (_job_key(r), _job_summary(gh, r, limited)), todo):
        if summary is not None:
            _jobs_cache[run_id] = summary  # run_id is the (id, attempt) key
            read[run_id] = summary
    _save_jobs(read)
    for r in runs:
        if summary := _jobs_cache.get(_job_key(r)):
            r["queue_s"], r["jobs"] = summary["queue_s"], summary["jobs"]


def _job_summary(gh: httpx.Client, run: dict, limited: threading.Event) -> dict | None:
    """Queue wait (first job: created -> started) and per-job durations, or
    None if the jobs couldn't be read. One failed call never fails the fetch."""
    if limited.is_set():
        return None
    try:
        data = _check(gh.get(f"/repos/{run['repo']}/actions/runs/{run['id']}/jobs", params={"per_page": 100}))
    except RateLimited:
        limited.set()
        return None
    except (httpx.HTTPError, GitHubError):
        return None
    jobs, waits = [], []
    for j in data.get("jobs", []):
        created, started, done = _ts(j.get("created_at")), _ts(j.get("started_at")), _ts(j.get("completed_at"))
        if created and started and started >= created:
            waits.append(started - created)
        # Skipped jobs have started == completed and add nothing.
        if started and done and done > started:
            jobs.append({
                "name": j.get("name") or "",
                "duration_s": done - started,
                # success / failure / timed_out / cancelled / skipped: per-stage health.
                "conclusion": j.get("conclusion") or "",
                "url": j.get("html_url") or "",
            })
    return {"queue_s": min(waits) if waits else None, "jobs": jobs}
