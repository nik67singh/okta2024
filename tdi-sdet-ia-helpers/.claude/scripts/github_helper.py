#!/usr/bin/env python3
"""github_helper — direct GitHub REST API calls for PR inspection and CI run
triage, run via Bash instead of the GitHub MCP server (disabled Aug 2026).

Why this exists rather than plain `gh`:
    1. It strips the `patch` field from PR file listings. The MCP equivalent
       returned 613,939 characters for one 84-file PR — large enough to
       overflow and be unusable. The same information, patch-free, is ~5 KB.
    2. It runs anywhere `requests` + a token exist. `gh` is not installed in
       this repo's Docker/ECS containers; this script is.
    3. It fixes the field selection so nobody has to remember which `--json`
       keys keep the output small.

If you are at a terminal in a cloned repo, plain `gh` is fine and often
shorter. Use this when you want the narrow output by default, or in a container.

Requires: requests>=2.31 — already in packaging/external_cs/pyproject.toml and
transitively installed in most dev environments. If `import requests` fails:
pip install requests

Auth resolution order (never printed, never written to disk):
    1. --token
    2. GITHUB_TOKEN env var
    3. GH_TOKEN env var
    4. `gh auth token` — reuses the token gh already has in your keyring,
       so there is nothing to set up if you are already logged in
    5. Interactive prompt (hidden input)

Scope note: a token with only `repo` can READ workflow runs and logs but
CANNOT dispatch or re-run them. If you need `run --rerun`-style actions, run
`gh auth refresh -s workflow` first.

Repo defaults to the `origin` remote of the current directory; override with
--repo owner/name.

FOR DIFFS, USE LOCAL GIT — not this script and not the API:
    git fetch origin pull/<N>/head:refs/remotes/pr/<N>
    git diff origin/master refs/remotes/pr/<N> -- path/to/file.py
That is free, offline, and greppable. This script deliberately does not
fetch patch content.

Usage:
    # PR metadata (narrow — ~75 tokens)
    python .claude/scripts/github_helper.py pr 120

    # PR metadata + compact changed-file list (no patches)
    python .claude/scripts/github_helper.py pr 120 --files

    # Recent runs of one workflow
    python .claude/scripts/github_helper.py run --workflow okta-one-ui-tests.yml --limit 8

    # One run: summary + failed jobs + failed steps
    python .claude/scripts/github_helper.py run 77393659239

    # …and the failure-signal lines from each failed job's log
    python .claude/scripts/github_helper.py run 77393659239 --log --log-lines 60

    # Escape hatch for any endpoint; pipe to jq yourself
    python .claude/scripts/github_helper.py api repos/atko-bt/tdi-sdet-ia/labels --paginate

Exit codes: 0 success, 1 API/auth/network error, 2 argparse usage error.
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import re
import subprocess
import sys
from collections import deque
from typing import Any, Dict, List, Optional

try:
    import requests
except ImportError:
    print("ERROR: 'requests' is not installed. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("github_helper")

_API_ROOT = "https://api.github.com"
_TIMEOUT = 30

# Kept from the PR /files response. Everything else — notably `patch`, which is
# the entire reason the MCP call was unusable — is discarded.
_FILE_FIELDS = ("filename", "status", "additions", "deletions", "changes")

_PR_FIELDS = (
    "number", "title", "state", "draft", "mergeable_state", "additions",
    "deletions", "changed_files", "commits", "html_url",
)

# Lines worth keeping out of a job log. `##[error]` is the Actions annotation
# marker; the rest are pytest's failure vocabulary. Deliberately case-sensitive —
# pytest emits uppercase FAILED, and a case-insensitive "error" matches far too
# much routine log noise to be useful.
_LOG_SIGNAL = re.compile(
    r"##\[error\]"
    r"|\bFAILED\b"
    r"|\d+ (?:failed|error)"
    r"|Traceback \(most recent call last\)"
    r"|\bE\s{3,}\w"
)


def _infer_repo() -> Optional[str]:
    """Read owner/name from the current directory's origin remote."""
    try:
        out = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            capture_output=True, text=True, timeout=5,
        )
        m = re.search(r"github\.com[:/]([^/\s]+/[^/\s.]+)", out.stdout.strip())
        return m.group(1) if m else None
    except Exception:
        return None


def _token_from_gh() -> Optional[str]:
    """Borrow the token gh already stores, so there's no second PAT to manage."""
    try:
        out = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


class GitHubClient:
    def __init__(self, repo: Optional[str] = None, token: Optional[str] = None,
                 require_auth: bool = True):
        self.repo = repo or _infer_repo()
        if not self.repo:
            raise SystemExit(
                "Could not determine the repo. Pass --repo owner/name, or run "
                "from inside a clone whose origin points at GitHub."
            )

        token = (
            token
            or os.environ.get("GITHUB_TOKEN")
            or os.environ.get("GH_TOKEN")
            or _token_from_gh()
        )
        if require_auth and not token:
            token = getpass.getpass(
                "GitHub token (hidden — or run `gh auth login`, or set GITHUB_TOKEN): "
            )
            if not token:
                raise SystemExit(
                    "A token is required. Easiest fix: `gh auth login`, then this "
                    "script picks the token up automatically."
                )

        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        if token:
            self._session.headers["Authorization"] = f"Bearer {token}"

    # ── transport ──────────────────────────────────────────────────────────

    def _get(self, path: str, params: Optional[Dict] = None, stream: bool = False):
        url = path if path.startswith("http") else f"{_API_ROOT}/{path.lstrip('/')}"
        try:
            resp = self._session.get(url, params=params, timeout=_TIMEOUT, stream=stream)
        except requests.exceptions.Timeout:
            raise SystemExit(f"Timed out after {_TIMEOUT}s calling {url}")
        except requests.exceptions.ConnectionError as e:
            raise SystemExit(f"Could not reach GitHub: {e}")
        except requests.exceptions.RequestException as e:
            raise SystemExit(f"Request failed: {e}")
        self._check(resp)
        return resp

    def _check(self, resp: requests.Response) -> None:
        if resp.status_code < 400:
            return
        remaining = resp.headers.get("X-RateLimit-Remaining")
        hint = ""
        if resp.status_code == 401:
            hint = ("  → token missing, invalid or expired. Try `gh auth status`, "
                    "or `gh auth login` to refresh.")
        elif resp.status_code == 403 and remaining == "0":
            hint = (f"  → rate limit exhausted; resets at "
                    f"{resp.headers.get('X-RateLimit-Reset', 'unknown')} (epoch).")
        elif resp.status_code == 403:
            hint = ("  → forbidden. Often a missing scope: reading runs needs `repo`, "
                    "dispatching them needs `workflow` (`gh auth refresh -s workflow`).")
        elif resp.status_code == 404:
            hint = "  → not found, or the token cannot see this private resource."
        body = (resp.text or "")[:300]
        raise SystemExit(f"HTTP {resp.status_code} for {resp.url}\n{body}\n{hint}")

    def _paginate(self, path: str, params: Optional[Dict] = None,
                  cap: int = 1000, key: Optional[str] = None) -> List[Dict]:
        """Follow Link rel=next, stopping at `cap` items.

        `key` names the list field for endpoints that wrap results in an
        envelope instead of returning a bare array. The Actions API does this
        — /jobs returns {"total_count": N, "jobs": [...]} — whereas
        /pulls/{n}/files returns the array directly. Without `key` an envelope
        would be treated as a single result item.
        """
        params = dict(params or {})
        params.setdefault("per_page", 100)
        out: List[Dict] = []
        url: Optional[str] = path
        while url and len(out) < cap:
            resp = self._get(url, params=params)
            page = resp.json()
            if isinstance(page, dict):
                if key is None or key not in page:
                    return [page]
                items = page[key]
            else:
                items = page
            if not items:
                break
            out.extend(items)
            url = resp.links.get("next", {}).get("url")
            params = None  # the next URL already carries the query string
        return out[:cap]

    # ── operations ─────────────────────────────────────────────────────────

    def pr(self, number: int) -> Dict[str, Any]:
        d = self._get(f"repos/{self.repo}/pulls/{number}").json()
        out = {k: d.get(k) for k in _PR_FIELDS}
        out["author"] = (d.get("user") or {}).get("login")
        out["head"] = (d.get("head") or {}).get("ref")
        out["base"] = (d.get("base") or {}).get("ref")
        return out

    def pr_files(self, number: int) -> List[Dict[str, Any]]:
        """Changed files WITHOUT patch bodies — the whole point of this script."""
        raw = self._paginate(f"repos/{self.repo}/pulls/{number}/files", cap=3000)
        return [{k: f.get(k) for k in _FILE_FIELDS} for f in raw]

    def runs(self, workflow: Optional[str], limit: int) -> List[Dict[str, Any]]:
        path = (f"repos/{self.repo}/actions/workflows/{workflow}/runs"
                if workflow else f"repos/{self.repo}/actions/runs")
        d = self._get(path, params={"per_page": min(limit, 100)}).json()
        return [
            {
                "id": r.get("id"),
                "status": r.get("status"),
                "conclusion": r.get("conclusion"),
                "branch": r.get("head_branch"),
                "event": r.get("event"),
                "created_at": r.get("created_at"),
                "name": r.get("name"),
            }
            for r in (d.get("workflow_runs") or [])[:limit]
        ]

    def run_detail(self, run_id: int) -> Dict[str, Any]:
        r = self._get(f"repos/{self.repo}/actions/runs/{run_id}").json()
        jobs = self._paginate(f"repos/{self.repo}/actions/runs/{run_id}/jobs", key="jobs")
        failed = []
        for j in jobs:
            if j.get("conclusion") not in ("failure", "cancelled", "timed_out"):
                continue
            failed.append({
                "job_id": j.get("id"),
                "name": j.get("name"),
                "conclusion": j.get("conclusion"),
                "failed_steps": [
                    f"{s.get('number')}. {s.get('name')}"
                    for s in (j.get("steps") or [])
                    if s.get("conclusion") in ("failure", "cancelled", "timed_out")
                ],
            })
        return {
            "run_id": r.get("id"),
            "name": r.get("name"),
            "status": r.get("status"),
            "conclusion": r.get("conclusion"),
            "branch": r.get("head_branch"),
            "event": r.get("event"),
            "created_at": r.get("created_at"),
            "updated_at": r.get("updated_at"),
            "url": r.get("html_url"),
            "jobs_total": len(jobs),
            "jobs_failed": failed,
        }

    def job_log_signal(self, job_id: int, lines: int,
                       pattern: Optional[str] = None) -> List[str]:
        """Stream a job log and return the lines that indicate the failure.

        A blind tail does NOT work here. The /logs endpoint returns the whole
        job, and a failing step usually sits in the middle — for a 49-step
        workflow the last lines are post-job cleanup (git credential teardown,
        Node deprecation notices), which says nothing about why it failed.

        So: keep lines matching a failure signal, and fall back to the tail only
        if nothing matched. Two bounded deques mean memory and output stay flat
        no matter how large the log is (browser suites reach megabytes).
        """
        rx = re.compile(pattern) if pattern else _LOG_SIGNAL
        hits: deque = deque(maxlen=lines)
        tail: deque = deque(maxlen=lines)
        resp = self._get(f"repos/{self.repo}/actions/jobs/{job_id}/logs", stream=True)
        for raw in resp.iter_lines(decode_unicode=True):
            if not raw:
                continue
            tail.append(raw)
            if rx.search(raw):
                hits.append(raw)
        if hits:
            return list(hits)
        return ["(no failure-signal lines matched; showing tail)"] + list(tail)


# ── output ─────────────────────────────────────────────────────────────────

def _emit(obj: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, default=str))
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                print(f"{k}:")
                for item in v:
                    print(f"  - {json.dumps(item, default=str)}")
            else:
                print(f"{k}: {v}")
    elif isinstance(obj, list):
        for item in obj:
            print(item if isinstance(item, str) else json.dumps(item, default=str))
    else:
        print(obj)


def main(argv: Optional[List[str]] = None) -> int:
    # Shared flags live on the SUBPARSERS, not the top level, so they work in the
    # position people actually type them: `… pr 120 --json`, not `… --json pr 120`.
    # (Declaring them in both places would let the subparser's default silently
    # clobber a value given before the subcommand.)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=None, help="owner/name (default: origin remote)")
    common.add_argument("--token", default=None,
                        help="token (prefer GITHUB_TOKEN env or `gh auth login`)")
    common.add_argument("--json", action="store_true", dest="as_json",
                        help="machine-readable output")

    p = argparse.ArgumentParser(
        prog="github_helper",
        description="Narrow GitHub REST calls for PR inspection and CI triage.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("pr", parents=[common],
                        help="PR metadata, optionally the changed-file list")
    pr.add_argument("number", type=int)
    pr.add_argument("--files", action="store_true",
                    help="also list changed files (no patch bodies)")

    run = sub.add_parser("run", parents=[common],
                         help="List runs, or detail one run's failures")
    run.add_argument("run_id", nargs="?", type=int, default=None)
    run.add_argument("--workflow", default=None, help="e.g. okta-one-ui-tests.yml")
    run.add_argument("--limit", type=int, default=10)
    run.add_argument("--log", action="store_true",
                     help="extract failure-signal lines from each failed job's log")
    run.add_argument("--log-lines", type=int, default=40)
    run.add_argument("--grep", default=None,
                     help="override the failure-signal regex (default: pytest + ##[error])")

    api = sub.add_parser("api", parents=[common],
                         help="Raw GET on any endpoint; pipe to jq")
    api.add_argument("path", help="e.g. repos/OWNER/REPO/labels")
    api.add_argument("--paginate", action="store_true")

    args = p.parse_args(argv)
    client = GitHubClient(repo=args.repo, token=args.token)

    if args.cmd == "pr":
        result: Dict[str, Any] = client.pr(args.number)
        if args.files:
            files = client.pr_files(args.number)
            if args.as_json:
                result["files"] = files
            else:
                _emit(result, False)
                print(f"\nchanged files ({len(files)}):")
                for f in sorted(files, key=lambda x: -(x["additions"] + x["deletions"])):
                    print(f"  {f['status']:<9} +{f['additions']:<6} -{f['deletions']:<5} {f['filename']}")
                print("\nFor the actual diff, use local git — see this script's docstring.")
                return 0
        _emit(result, args.as_json)
        return 0

    if args.cmd == "run":
        if args.run_id is None:
            _emit(client.runs(args.workflow, args.limit), args.as_json)
            return 0
        detail = client.run_detail(args.run_id)
        if args.log:
            for job in detail["jobs_failed"]:
                job["log"] = client.job_log_signal(job["job_id"], args.log_lines, args.grep)
        _emit(detail, args.as_json)
        return 0

    if args.cmd == "api":
        path = args.path
        data = client._paginate(path) if args.paginate else client._get(path).json()
        print(json.dumps(data, indent=2, default=str))
        return 0

    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(f"ERROR: {e.code}", file=sys.stderr)
            sys.exit(1)
        raise
    except KeyboardInterrupt:
        sys.exit(130)
