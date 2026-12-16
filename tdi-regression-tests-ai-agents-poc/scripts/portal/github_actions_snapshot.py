#!/usr/bin/env python3
"""Write a GitHub Actions snapshot for the TDI portal's GitHub Actions tab.

The portal can't call GitHub until it has a token of its own. Until then, this
script runs inside this repo's own workflow, where the job's GITHUB_TOKEN can
read this repo's runs, and publishes them to S3 for the portal to read.

Output: one JSON object, {"schema": 2, "generated_at": <unix>, "repo": ...,
"window_days": N, "default_branch": ..., "triggers": {...}, "runs": [...]}. Each run carries only what the portal's
github_actions.py produces, so the portal treats a snapshot and a live fetch
the same way.

Incremental: pass --previous with the last snapshot and completed runs already
in it keep their job data, so after the first run only new runs' jobs are
read (a few calls instead of ~600).

Standard library only: the workflow runs it without installing dependencies.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"
SCHEMA = 2
PAGE_SIZE = 100
# GitHub's list-runs search returns at most 1,000 results per query when
# filtering by `created`; _list_slice splits the window by date to stay under it.
SEARCH_LIMIT = 1000
# Kept low: GitHub's burst ("secondary") limit trips well before the hourly quota.
WORKERS = 8
TIMEOUT_S = 20


class RateLimited(Exception):
    pass


def _get(path: str, token: str, params: dict | None = None) -> dict:
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "tdi-portal-snapshot",
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429) and (e.headers.get("x-ratelimit-remaining") == "0" or e.headers.get("retry-after")):
            raise RateLimited(f"rate limited on {path}") from e
        raise


def _get_text(path: str, token: str) -> str | None:
    """A file's raw text, or None if it can't be read (deleted workflow, etc.)."""
    req = urllib.request.Request(f"{API}{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "tdi-portal-snapshot"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return resp.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError):
        return None


def parse_triggers(text: str) -> dict:
    """Same as the portal's github_actions.parse_triggers (kept in sync)."""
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


def _scalar(raw: str) -> str:
    """A YAML scalar as written on one line: quoted (keep everything inside),
    or plain (drop a trailing ` # comment`)."""
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return raw.split(" #", 1)[0].strip()


def parse_dispatch_inputs(text: str) -> list[dict] | None:
    """Same as the portal's github_actions.parse_dispatch_inputs (kept in sync).
    workflow_dispatch inputs as [{name, type, description, default, options,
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


def _ts(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _run(repo: str, r: dict) -> dict | None:
    workflow = (r.get("path") or "").rsplit("/", 1)[-1]
    created = _ts(r.get("created_at"))
    # Only real workflow files; "dynamic/..." (Copilot, Dependabot) aren't ours.
    if not workflow.endswith((".yml", ".yaml")) or created is None:
        return None
    started = _ts(r.get("run_started_at")) or created
    finished = _ts(r.get("updated_at")) if r.get("status") == "completed" else None
    return {
        "id": r["id"],
        "repo": repo,
        "workflow": workflow,
        "name": r.get("name") or workflow,
        "event": r.get("event") or "",
        "status": r.get("status") or "",
        "conclusion": r.get("conclusion") or "running",
        "attempt": r.get("run_attempt") or 1,
        "branch": r.get("head_branch") or "",
        "actor": (r.get("triggering_actor") or r.get("actor") or {}).get("login", ""),
        "created_at": created,
        "duration_s": max(0.0, finished - started) if finished else None,
        "url": r.get("html_url") or "",
        "queue_s": None,
        "jobs": [],
    }


def _job_summary(repo: str, run_id: int, token: str) -> dict | None:
    data = _get(f"/repos/{repo}/actions/runs/{run_id}/jobs", token, {"per_page": 100})
    jobs, waits = [], []
    for j in data.get("jobs", []):
        created, started, done = _ts(j.get("created_at")), _ts(j.get("started_at")), _ts(j.get("completed_at"))
        if created and started and started >= created:
            waits.append(started - created)
        if started and done and done > started:
            jobs.append({
                "name": j.get("name") or "",
                "duration_s": done - started,
                # success / failure / timed_out / cancelled / skipped: per-stage health.
                "conclusion": j.get("conclusion") or "",
                "url": j.get("html_url") or "",
            })
    return {"queue_s": min(waits) if waits else None, "jobs": jobs}


def _list_slice(pool, repo: str, token: str, lo: datetime, hi: datetime) -> list[list[dict]]:
    """Same as the portal's github_actions._list_slice: every run created in
    [lo, hi]. Over 1,000 results the slice is split in half by date
    (recursively) until each fits; within a slice, page 1 carries total_count
    and the rest are fetched in parallel."""
    created = f"{lo:%Y-%m-%dT%H:%M:%SZ}..{hi:%Y-%m-%dT%H:%M:%SZ}"

    def page(n: int) -> dict:
        return _get(f"/repos/{repo}/actions/runs", token, {"per_page": PAGE_SIZE, "page": n, "created": created})

    first = page(1)
    total = int(first.get("total_count", 0))
    if total > SEARCH_LIMIT and hi - lo > timedelta(hours=1):
        mid = lo + (hi - lo) / 2
        return _list_slice(pool, repo, token, lo, mid) + _list_slice(pool, repo, token, mid + timedelta(seconds=1), hi)
    pages = min(-(-total // PAGE_SIZE), SEARCH_LIMIT // PAGE_SIZE)
    rest = list(pool.map(page, range(2, pages + 1)))
    return [p.get("workflow_runs", []) for p in (first, *rest)]


def build(repo: str, token: str, days: int, previous: dict | None) -> dict:
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        pages = _list_slice(pool, repo, token, since, now + timedelta(minutes=1))
        # Slice edges don't overlap, but dedupe by id anyway.
        runs = list({run["id"]: run for p in pages for r in p if (run := _run(repo, r))}.values())

        # Reuse job data for completed runs the previous snapshot already has.
        # A re-run keeps its id but gets new jobs, so the attempt must match too.
        key = lambda r: (r["id"], r.get("attempt") or 1)  # noqa: E731
        known = {key(r): r for r in (previous or {}).get("runs", [])
                 if r.get("status") == "completed" and r.get("jobs") and "conclusion" in r["jobs"][0]}
        for r in runs:
            if r["status"] == "completed" and key(r) in known:
                r["queue_s"], r["jobs"] = known[key(r)]["queue_s"], known[key(r)]["jobs"]
        todo = [r for r in runs if r["status"] == "completed" and not r["jobs"]]

        limited = False

        def summary(r):
            nonlocal limited
            if limited:
                return r, None
            try:
                return r, _job_summary(repo, r["id"], token)
            except RateLimited:
                limited = True
            except (urllib.error.URLError, TimeoutError, ValueError):
                pass
            return r, None

        for r, s in pool.map(summary, todo):
            if s:
                r["queue_s"], r["jobs"] = s["queue_s"], s["jobs"]
    if limited:
        print(f"warning: rate limited; {sum(1 for r in todo if not r['jobs'])} runs left without job data", file=sys.stderr)

    runs.sort(key=lambda r: r["created_at"], reverse=True)
    default_branch = _get(f"/repos/{repo}", token).get("default_branch") or "main"
    triggers = {}
    for wf in sorted({r["workflow"] for r in runs}):
        text = _get_text(f"/repos/{repo}/contents/.github/workflows/{wf}", token)
        if text is not None:
            triggers[wf] = {**parse_triggers(text), "inputs": parse_dispatch_inputs(text)}
    return {"schema": SCHEMA, "generated_at": time.time(), "repo": repo, "window_days": days,
            "default_branch": default_branch, "triggers": triggers, "runs": runs}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--previous", help="last snapshot JSON, to reuse its job data")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token or not args.repo:
        print("error: GITHUB_TOKEN and --repo (or GITHUB_REPOSITORY) are required", file=sys.stderr)
        return 2
    previous = None
    if args.previous and os.path.exists(args.previous):
        try:
            with open(args.previous) as f:
                previous = json.load(f)
            if previous.get("schema") != SCHEMA:
                previous = None
        except (OSError, ValueError):
            previous = None

    started = time.time()
    try:
        snap = build(args.repo, token, args.days, previous)
    except (urllib.error.URLError, RateLimited, TimeoutError, ValueError) as e:
        # No partial file: the workflow skips the upload and the last good
        # snapshot in S3 stays in place.
        print(f"error: could not build snapshot: {e}", file=sys.stderr)
        return 1
    with open(args.out, "w") as f:
        json.dump(snap, f, separators=(",", ":"))
    with_jobs = sum(1 for r in snap["runs"] if r["jobs"])
    print(f"snapshot: {len(snap['runs'])} runs ({with_jobs} with job data) in {time.time() - started:.1f}s"
          f"{' (incremental)' if previous else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
