"""Pipeline metrics for the GitHub Actions tab, computed from github_actions runs.

Pure functions over plain dicts (no Reflex, no network), so the numbers can be
checked in isolation. Each takes the runs already scoped to one project and
time range; the page does the scoping.
"""

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

HOUR = 3600
DAY = 24 * HOUR

# GitHub event -> label. Anything else (push, dynamic) is "Other".
TRIGGERS = {
    "schedule": "Schedule",
    "workflow_dispatch": "Manual",
    "workflow_call": "Orchestrator",
    "pull_request": "Pull request",
}
# Validated categorical palette (blue, orange, aqua, yellow): CVD-safe adjacent pairs.
TRIGGER_COLORS = {"Schedule": "#2a78d6", "Manual": "#eb6834", "Orchestrator": "#1baf7a", "Pull request": "#eda100", "Other": "#8b8d98"}


def judged(runs: list[dict]) -> list[dict]:
    """Runs with a pass/fail outcome. Cancelled and still-running runs say
    nothing about the pipeline's health, so they are left out of rates."""
    return [r for r in runs if r["conclusion"] in ("success", "failure", "timed_out")]


def success_rate(runs: list[dict]) -> float | None:
    j = judged(runs)
    return 100 * sum(r["conclusion"] == "success" for r in j) / len(j) if j else None


def median_or_none(values) -> float | None:
    vals = [v for v in values if v is not None]
    return median(vals) if vals else None


def time_to_fix(runs: list[dict]) -> float | None:
    """Median seconds from a workflow's failing run to its next success. A red
    streak counts once, from its first failure, so five failed hourly canaries
    in a row are one 5-hour outage, not five."""
    by_wf: dict[str, list[dict]] = defaultdict(list)
    for r in judged(runs):
        by_wf[r["workflow"]].append(r)
    gaps = []
    for wf_runs in by_wf.values():
        red_since = None
        for r in sorted(wf_runs, key=lambda r: r["created_at"]):
            if r["conclusion"] != "success":
                if red_since is None:
                    red_since = r["created_at"]
            elif red_since is not None:
                gaps.append(r["created_at"] - red_since)
                red_since = None
    return median(gaps) if gaps else None


def ci_minutes(runs: list[dict]) -> float:
    """Runner time: the sum of job durations, which is what CI capacity is
    spent on. Falls back to run wall time where job data is missing."""
    total = 0.0
    for r in runs:
        if r["jobs"]:
            total += sum(j["duration_s"] for j in r["jobs"])
        elif r["duration_s"]:
            total += r["duration_s"]
    return total / 60


def trigger_mix(runs: list[dict]) -> list[dict]:
    counts: dict[str, int] = defaultdict(int)
    for r in runs:
        counts[TRIGGERS.get(r["event"], "Other")] += 1
    total = sum(counts.values()) or 1
    order = [*TRIGGERS.values(), "Other"]
    return [
        {"name": name, "count": counts[name], "pct": round(100 * counts[name] / total), "color": TRIGGER_COLORS[name]}
        for name in order
        if counts[name]
    ]


def slowest_jobs(runs: list[dict], limit: int = 5) -> list[dict]:
    """Median duration per job name, longest first."""
    by_name: dict[str, list[float]] = defaultdict(list)
    for r in runs:
        for j in r["jobs"]:
            by_name[j["name"]].append(j["duration_s"])
    rows = sorted(((name, median(ds), len(ds)) for name, ds in by_name.items()), key=lambda x: x[1], reverse=True)[:limit]
    longest = rows[0][1] if rows else 0
    return [
        {"name": name, "median_s": med, "runs": n, "pct": round(100 * med / longest) if longest else 0}
        for name, med, n in rows
    ]


def most_failing(runs: list[dict], limit: int = 5) -> list[dict]:
    """Workflows by failed-run count, most first: where to look first."""
    stats: dict[str, dict] = {}
    for r in judged(runs):
        s = stats.setdefault(r["workflow"], {"name": r["name"], "failed": 0, "total": 0})
        s["total"] += 1
        s["failed"] += r["conclusion"] != "success"
    rows = sorted((s for s in stats.values() if s["failed"]), key=lambda s: (s["failed"], s["total"]), reverse=True)[:limit]
    worst = rows[0]["failed"] if rows else 0
    return [{**s, "pct": round(100 * s["failed"] / worst) if worst else 0} for s in rows]


def bucket_keys(days: int, now: datetime | None = None) -> list[str]:
    """Every UTC hour (24h) or UTC day the rolling range touches, oldest first,
    including empty ones. The range is [now - days, now], which starts partway
    through a day (or hour), so that partial first bucket is included too:
    7 days spans 8 calendar days and 24h spans 25 clock hours. Without it the
    chart silently dropped every run in the first partial bucket."""
    now = now or datetime.now(timezone.utc)
    if days == 1:
        return [(now - timedelta(hours=h)).strftime("%Y-%m-%dT%H") for h in range(24, -1, -1)]
    return [(now - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(days, -1, -1)]


def bucket_label(key: str) -> str:
    if "T" in key:
        # Day prefix: with 25 buckets the first and last share an hour.
        return datetime.strptime(key, "%Y-%m-%dT%H").strftime("%a %H:00")
    return datetime.fromisoformat(key).strftime("%b %d")


def daily(runs: list[dict], keys: list[str]) -> list[dict]:
    """Passed / failed counts and median run time per bucket, for the charts."""
    width = len(keys[0]) if keys else 10
    fmt = "%Y-%m-%dT%H" if width == 13 else "%Y-%m-%d"
    buckets: dict[str, list[dict]] = {k: [] for k in keys}
    for r in runs:
        k = datetime.fromtimestamp(r["created_at"], timezone.utc).strftime(fmt)
        if k in buckets:
            buckets[k].append(r)
    rows = []
    for k in keys:
        b = buckets[k]
        j = judged(b)
        med = median_or_none(r["duration_s"] for r in b)
        rows.append({
            "when": bucket_label(k),
            "passed": sum(r["conclusion"] == "success" for r in j),
            "failed": sum(r["conclusion"] != "success" for r in j),
            # Minutes, rounded for the axis; None leaves a gap rather than a fake 0.
            "median_min": round(med / 60, 1) if med is not None else None,
        })
    return rows


def recent_failures(runs: list[dict], limit: int = 8) -> list[dict]:
    """Newest failed runs first, with the jobs that failed, so "what broke?" is
    answered here. Job conclusions come from the jobs read; a run with no job
    data still lists, without job names."""
    failed = [r for r in judged(runs) if r["conclusion"] != "success"]
    return [
        {"run": r, "failed_jobs": [j["name"] for j in r["jobs"] if j.get("conclusion") in ("failure", "timed_out")]}
        for r in sorted(failed, key=lambda r: r["created_at"], reverse=True)[:limit]
    ]


def stage_health(runs: list[dict], limit: int = 8) -> list[dict]:
    """Per job name: how often it ran and failed, worst first. For orchestrators
    this shows which stage (smoke, UI, security, …) is the one that breaks."""
    stats: dict[str, dict] = {}
    for r in judged(runs):
        for j in r["jobs"]:
            c = j.get("conclusion")
            if c not in ("success", "failure", "timed_out"):
                continue
            s = stats.setdefault(j["name"], {"name": j["name"], "runs": 0, "failed": 0})
            s["runs"] += 1
            s["failed"] += c != "success"
    rows = sorted(stats.values(), key=lambda s: (-s["failed"] / s["runs"], -s["failed"], s["name"]))[:limit]
    return [{**s, "rate": 100 * (s["runs"] - s["failed"]) / s["runs"]} for s in rows]


def recent_strip(runs: list[dict], limit: int = 12) -> list[dict]:
    """The workflow's last `limit` runs, oldest first, for the run strip."""
    labels = {"success": "Passed", "failure": "Failed", "timed_out": "Timed out", "cancelled": "Cancelled", "running": "Running"}
    return [
        {"ok": r["conclusion"] == "success", "state": r["conclusion"], "url": r["url"],
         "title": f"{labels.get(r['conclusion'], r['conclusion'])} · "
                  f"{datetime.fromtimestamp(r['created_at'], timezone.utc):%b %d %H:%M} UTC"
                  + (f" · attempt {r['attempt']}" if (r.get("attempt") or 1) > 1 else "")}
        for r in sorted(runs, key=lambda r: r["created_at"], reverse=True)[:limit]
    ][::-1]


# A report counts as a run's if it was uploaded from the run's start to this
# long after it ended (uploading and Slack are the last steps of a job).
REPORT_GRACE_SECONDS = 15 * 60


def reports_for_run(run: dict, reports: list[dict]) -> list[dict]:
    """The Dashboard reports a finished run uploaded, matched by project and
    time (report paths don't carry the GitHub run id). Newest first. Not exact:
    two runs of one project overlapping in time can share reports."""
    from datetime import datetime, timezone
    if not run.get("duration_s"):
        return []
    # This attempt's own start and end (a re-run's reports come after the
    # first attempt's). Older cached runs carry only created_at + duration.
    lo = run.get("started_at") or run["created_at"]
    end = run.get("finished_at") or lo + run["duration_s"]
    hi = end + REPORT_GRACE_SECONDS
    out = []
    for r in reports:
        if r.get("project") != run.get("project"):
            continue
        try:
            at = datetime.fromisoformat(r["uploaded_at"]).replace(tzinfo=timezone.utc).timestamp()
        except (KeyError, ValueError):
            continue
        if lo <= at <= hi:
            out.append(r)
    return sorted(out, key=lambda r: r["uploaded_at"], reverse=True)


# ---- flaky workflows, trends, env comparison, calendar, schedule ----

FLAKY_MIN_RUNS = 6
FLAKY_FLIPS = 3


def flakiness(runs: list[dict]) -> dict:
    """{"flaky": bool, "flips": n, "retried_ok": n}: a workflow that keeps
    switching between pass and fail (FLAKY_FLIPS or more in its judged runs),
    or that only passes on a re-run attempt, is flagged. Oldest-to-newest."""
    ordered = sorted(judged(runs), key=lambda r: r["created_at"])
    flips = sum(1 for a, b in zip(ordered, ordered[1:]) if (a["conclusion"] == "success") != (b["conclusion"] == "success"))
    retried_ok = sum(1 for r in ordered if r["conclusion"] == "success" and (r.get("attempt") or 1) > 1)
    flaky = len(ordered) >= FLAKY_MIN_RUNS and (flips >= FLAKY_FLIPS or retried_ok >= 2)
    return {"flaky": flaky, "flips": flips, "retried_ok": retried_ok}


def duration_trend(runs: list[dict], limit: int = 20) -> list[dict]:
    """The last `limit` finished runs' durations, oldest first, for a sparkline."""
    done = sorted((r for r in runs if r.get("duration_s")), key=lambda r: r["created_at"])[-limit:]
    return [{"t": datetime.fromtimestamp(r["created_at"], timezone.utc).strftime("%b %d"), "minutes": round(r["duration_s"] / 60, 1),
             "ok": r["conclusion"] == "success"} for r in done]


def trend_change(runs: list[dict]) -> float | None:
    """Median duration of the newer half vs the older half, as a ratio
    (1.25 = 25% slower). None with too few finished runs to say."""
    done = sorted((r for r in runs if r.get("duration_s")), key=lambda r: r["created_at"])
    if len(done) < 6:
        return None
    half = len(done) // 2
    old, new = median(r["duration_s"] for r in done[:half]), median(r["duration_s"] for r in done[half:])
    return new / old if old else None


_ENV_RE = re.compile(r"\[(dev|uat|prod)\b|[-–—]\s*(dev|uat|prod)\b|\((dev|uat|prod)\)", re.I)


def job_env(name: str) -> str:
    """'Studio Smoke [uat]' -> 'uat'; 'P0 Smoke - dev' -> 'dev'; else ''."""
    m = _ENV_RE.search(name or "")
    return next((g.lower() for g in (m.groups() if m else ()) if g), "")


def by_environment(runs: list[dict]) -> dict[str, dict]:
    """Pass rate per environment, from job names (a run's own title doesn't
    say; jobs do, e.g. "Studio UI canary [uat]"). Counted per job, so a canary
    that tests dev and uat in one run counts once for each. Skipped jobs and
    jobs with no environment in their name are left out."""
    out: dict[str, list[bool]] = defaultdict(list)
    for r in runs:
        for j in r.get("jobs") or []:
            env = job_env(j.get("name", ""))
            if env and j.get("conclusion") in ("success", "failure", "timed_out"):
                out[env].append(j["conclusion"] == "success")
    return {env: {"rate": 100.0 * sum(oks) / len(oks), "jobs": len(oks)} for env, oks in out.items() if oks}


def nightly_calendar(runs: list[dict], days: int = 30, now: datetime | None = None) -> list[dict]:
    """One cell per UTC day for the last `days` days, oldest first: "pass" if
    every scheduled run that day passed, "fail" if any failed, "none" if no
    scheduled run. For orchestrator-style nightly health."""
    now = now or datetime.now(timezone.utc)
    by_day: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        if r.get("event") == "schedule":
            by_day[datetime.fromtimestamp(r["created_at"], timezone.utc).strftime("%Y-%m-%d")].append(r)
    cells = []
    for i in range(days - 1, -1, -1):
        day = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        rs = judged(by_day.get(day, []))
        state = "none" if not rs else ("fail" if any(r["conclusion"] != "success" for r in rs) else "pass")
        cells.append({"day": day, "label": datetime.strptime(day, "%Y-%m-%d").strftime("%b %d"), "state": state,
                      "runs": len(rs), "failed": sum(r["conclusion"] != "success" for r in rs)})
    return cells


def next_cron_run(cron: str, now: datetime | None = None) -> datetime | None:
    """Next time a simple cron fires (UTC): "M H * * *", "M * * * *",
    "*/N * * * *", "M H * * D" and "M H * * 1-5". None for anything else."""
    parts = cron.split()
    if len(parts) != 5:
        return None
    minute, hour, dom, mon, dow = parts
    if dom != "*" or mon != "*":
        return None
    now = (now or datetime.now(timezone.utc)).replace(second=0, microsecond=0)
    # "*/N" means minutes 0, N, 2N... of every hour; the steps restart at :00,
    # so */45 fires at :00 and :45 (not every 45 minutes).
    if minute.startswith("*/") and minute[2:].isdigit() and int(minute[2:]) > 0:
        step = int(minute[2:])
        minute_ok = lambda m: m % step == 0  # noqa: E731
    elif minute.isdigit():
        minute_ok = lambda m: m == int(minute)  # noqa: E731
    else:
        return None
    if hour != "*" and not hour.isdigit():
        return None
    if dow == "*":
        days_ok = set(range(7))
    elif dow in ("1-5", "MON-FRI"):
        days_ok = {0, 1, 2, 3, 4}            # Python weekday(): Monday = 0
    elif dow.isdigit():
        days_ok = {(int(dow) - 1) % 7}       # cron: Sunday = 0 (or 7)
    else:
        return None
    for i in range(1, 8 * 24 * 60):
        t = now + timedelta(minutes=i)
        if minute_ok(t.minute) and (hour == "*" or t.hour == int(hour)) and t.weekday() in days_ok:
            return t
    return None


def until(ts: float, now: float) -> str:
    """'in 3h 12m' / 'in 45m'."""
    secs = max(0, int(ts - now))
    h, m_ = divmod(secs // 60, 60)
    return f"in {h}h {m_}m" if h else f"in {max(1, m_)}m"


def ago(ts: float, now: float) -> str:
    mins = (now - ts) / 60
    if mins < 60:
        return f"{max(1, round(mins))}m ago"
    if mins < 1440:
        return f"{round(mins / 60)}h ago"
    return f"{round(mins / 1440)}d ago"
