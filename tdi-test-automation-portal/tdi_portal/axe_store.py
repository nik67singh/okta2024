"""Saved accessibility scans (the Accessibility tab), in the portal database,
and the queue that hands scans to the axe runners.

Tables of their own next to db.py's, on the same engine. The full axe result is
kept with the scan, so the report can be downloaded again later and the next
scan of the same project and environment can be compared with it.

The queue (axe_jobs): the portal adds a job; an axe runner (axe_runner.py, its
own ECS service) claims it, writes its progress back every second, saves the
scan and marks the job done. The portal follows the row. Postgres hands each
job to exactly one runner (FOR UPDATE SKIP LOCKED); a runner that stops
heartbeating has its job failed by the next runner that looks.
"""

import json
import os
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, String, Text, func, select, text, update
from sqlalchemy.orm import Mapped, Session, defer, mapped_column

from tdi_portal.db import Base, engine

HISTORY_LIMIT = 30
SITE_PREFIX = "site:"  # project key of an Admin-saved site: "site:<id>"
MAX_QUEUED = int(os.environ.get("TDI_AXE_MAX_QUEUED", "20"))
STALE_AFTER = timedelta(seconds=int(os.environ.get("TDI_AXE_STALE_AFTER_S", "120")))
ACTIVE = ("queued", "running")
RUNNER_GONE = "The runner stopped (a redeploy or a crash) before the scan finished. Start the scan again."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    # SQLite gives naive datetimes back; they were written as UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class AxeScan(Base):
    __tablename__ = "axe_scans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    project: Mapped[str] = mapped_column(String(64), index=True)  # axe_scan.PROJECTS key, or "custom"
    env: Mapped[str] = mapped_column(String(16))
    standard: Mapped[str] = mapped_column(String(64))  # label, e.g. "WCAG 2.1 AA + best practice"
    options: Mapped[str] = mapped_column(Text, default="{}")  # JSON: pages, viewport, wait...
    summary: Mapped[str] = mapped_column(Text, default="{}")  # JSON: axe_scan.summarize()
    result: Mapped[str] = mapped_column(Text, default="{}")  # JSON: run_scan() output
    duration_s: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class AxeJob(Base):
    __tablename__ = "axe_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    project: Mapped[str] = mapped_column(String(64))
    env: Mapped[str] = mapped_column(String(16))
    standard: Mapped[str] = mapped_column(String(64))  # label, as saved with the scan
    cfg: Mapped[str] = mapped_column(Text, default="{}")  # JSON: what axe_scan.run_scan takes
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)  # queued|running|done|error|cancelled
    runner: Mapped[str] = mapped_column(String(128), default="")
    progress: Mapped[str] = mapped_column(Text, default="{}")  # JSON: {"steps": [...], "log": [...]}
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    error: Mapped[str] = mapped_column(Text, default="")
    scan_id: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


Base.metadata.create_all(engine, tables=[AxeScan.__table__, AxeJob.__table__])


def save_scan(email: str, project: str, env: str, standard: str, options: dict, summary: dict,
              result: dict, duration_s: int, *, job_id: int | None = None, progress: dict | None = None) -> int:
    """Store a scan and return its id. With job_id, the same transaction marks
    that job done, but only if it is still running: a job that was reaped or
    cancelled meanwhile publishes nothing and this returns 0."""
    with Session(engine) as s, s.begin():
        row = AxeScan(email=email.lower(), project=project, env=env, standard=standard, options=json.dumps(options),
                      summary=json.dumps(summary), result=json.dumps(result), duration_s=int(duration_s))
        s.add(row)
        s.flush()
        if job_id is not None:
            values = {"status": "done", "scan_id": row.id, "error": "", "heartbeat_at": _now()}
            if progress is not None:
                values["progress"] = json.dumps(progress)
            claimed = s.execute(update(AxeJob).where(AxeJob.id == job_id, AxeJob.status == "running").values(**values))
            if not claimed.rowcount:
                s.rollback()
                return 0
        return row.id


def _row(r: AxeScan) -> dict:
    return {"id": r.id, "email": r.email, "project": r.project, "env": r.env, "standard": r.standard,
            "options": json.loads(r.options or "{}"), "summary": json.loads(r.summary or "{}"),
            "duration_s": r.duration_s, "started_at": _utc(r.started_at).timestamp()}


def history(projects: list[str] | None, email: str, limit: int = HISTORY_LIMIT, *, project: str | None = None,
            env: str | None = None, by: str | None = None, up_to: int | None = None) -> list[dict]:
    """Newest first, without the full results. projects=None means every
    project (admins); otherwise those projects plus the user's own custom scans.
    project / env / by / up_to (scan id) narrow it further, in the query, so
    the limit applies to the matching scans and not to everyone's."""
    # The full result (every node, screenshots) isn't needed for the list.
    q = select(AxeScan).options(defer(AxeScan.result)).order_by(AxeScan.started_at.desc(), AxeScan.id.desc()).limit(limit)
    if projects is not None:
        # Non-admins: saved sites are Admin-only, even for the person who ran one.
        q = q.where(((AxeScan.project.in_(projects)) | (AxeScan.email == email.lower()))
                    & ~AxeScan.project.startswith(SITE_PREFIX))
    if project is not None:
        q = q.where(AxeScan.project == project)
    if env is not None:
        q = q.where(AxeScan.env == env)
    if by is not None:
        q = q.where(AxeScan.email == by.lower())
    if up_to is not None:
        q = q.where(AxeScan.id <= up_to)
    with Session(engine) as s:
        return [_row(r) for r in s.scalars(q).all()]


def get_scan(scan_id: int) -> dict | None:
    with Session(engine) as s:
        r = s.get(AxeScan, scan_id)
        if r is None:
            return None
        return {**_row(r), "result": json.loads(r.result or "{}")}


def previous_scan(project: str, env: str, before_id: int, email: str) -> dict | None:
    """The scan of the same project and environment just before this one, to
    compare with. Custom-URL scans only compare with the same person's."""
    q = select(AxeScan).where(AxeScan.project == project, AxeScan.env == env, AxeScan.id < before_id)
    if project == "custom":
        q = q.where(AxeScan.email == email.lower())
    with Session(engine) as s:
        r = s.scalars(q.order_by(AxeScan.id.desc()).limit(1)).first()
        if r is None:
            return None
        return {**_row(r), "result": json.loads(r.result or "{}")}


# ---- the queue ----

class QueueFull(Exception):
    pass


def _job(j: AxeJob) -> dict:
    return {"id": j.id, "email": j.email, "project": j.project, "env": j.env, "standard": j.standard,
            "cfg": json.loads(j.cfg or "{}"), "status": j.status, "runner": j.runner,
            "progress": json.loads(j.progress or "{}"), "cancel_requested": j.cancel_requested,
            "error": j.error, "scan_id": j.scan_id}


_enqueue_lock = threading.Lock()


def enqueue(email: str, project: str, env: str, standard: str, cfg: dict, progress: dict) -> int:
    """Queue a scan. One queued or running scan per person, and at most
    MAX_QUEUED waiting overall.

    Both are count-then-insert checks, so admissions are serialised: on
    Postgres by a transaction-scoped advisory lock on the queue (every portal
    task), as db.reserve_run does; on SQLite (local dev) by the process lock."""
    email = email.lower()
    with _enqueue_lock, Session(engine) as s, s.begin():
        if engine.dialect.name == "postgresql":
            s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": "tdi-axe-queue"})
        if s.scalar(select(func.count()).select_from(AxeJob).where(AxeJob.email == email, AxeJob.status.in_(ACTIVE))):
            raise QueueFull("You already have a scan running (maybe in another tab).")
        if s.scalar(select(func.count()).select_from(AxeJob).where(AxeJob.status == "queued")) >= MAX_QUEUED:
            raise QueueFull("Too many scans are waiting right now. Try again in a few minutes.")
        j = AxeJob(email=email, project=project, env=env, standard=standard, cfg=json.dumps(cfg),
                   progress=json.dumps(progress))
        s.add(j)
        s.flush()
        return j.id


def claim(runner: str) -> dict | None:
    """Take the oldest queued job, or None. SKIP LOCKED: two runners asking at
    once never get the same job, and neither waits for the other."""
    with Session(engine) as s, s.begin():
        j = s.scalars(select(AxeJob).where(AxeJob.status == "queued").order_by(AxeJob.id)
                      .limit(1).with_for_update(skip_locked=True)).first()
        if j is None:
            return None
        if j.cancel_requested:
            j.status = "cancelled"
            return None
        j.status, j.runner, j.started_at, j.heartbeat_at = "running", runner[:128], _now(), _now()
        job = _job(j)
        # Pasted session cookies live in the row only until a runner has them:
        # wiped in the same transaction, so they never outlast the claim.
        if job["cfg"].get("cookies"):
            j.cfg = json.dumps({**job["cfg"], "cookies": [{"name": c["name"], "host": c["host"]}
                                                          for c in job["cfg"]["cookies"]]})
        return job


def update_progress(job_id: int, progress: dict) -> bool:
    """Write progress and the heartbeat; returns whether the scan should stop:
    cancel was asked for, or the job is no longer running (reaped as stale)."""
    with Session(engine) as s, s.begin():
        beat = s.execute(update(AxeJob).where(AxeJob.id == job_id, AxeJob.status == "running")
                         .values(progress=json.dumps(progress), heartbeat_at=_now()))
        if not beat.rowcount:
            return True
        return bool(s.scalar(select(AxeJob.cancel_requested).where(AxeJob.id == job_id)))


def finish(job_id: int, status: str, scan_id: int = 0, error: str = "", progress: dict | None = None) -> None:
    values = {"status": status, "scan_id": scan_id, "error": error[:2000], "heartbeat_at": _now()}
    if progress is not None:
        values["progress"] = json.dumps(progress)
    with Session(engine) as s, s.begin():
        s.execute(update(AxeJob).where(AxeJob.id == job_id, AxeJob.status.in_(ACTIVE)).values(**values))


def _without_cookie_values(cfg_json: str) -> str:
    cfg = json.loads(cfg_json or "{}")
    if not cfg.get("cookies"):
        return cfg_json
    return json.dumps({**cfg, "cookies": [{"name": c.get("name", ""), "host": c.get("host", "")} for c in cfg["cookies"]]})


def request_cancel(job_id: int, email: str) -> None:
    """A queued job is cancelled at once; a running one when its runner next
    writes progress (within a second)."""
    with Session(engine) as s, s.begin():
        j = s.scalars(select(AxeJob).where(AxeJob.id == job_id, AxeJob.email == email.lower(),
                                           AxeJob.status == "queued").with_for_update()).first()
        if j is not None:  # never claimed: drop any pasted cookie with it
            j.status, j.cancel_requested, j.cfg = "cancelled", True, _without_cookie_values(j.cfg)
        s.execute(update(AxeJob).where(AxeJob.id == job_id, AxeJob.email == email.lower(), AxeJob.status == "running")
                  .values(cancel_requested=True))


COOKIE_RELEASED = ("The runner restarted just as it picked up this scan. Its session cookie was only kept until "
                   "then, so start the scan again and paste the cookie again.")


def release(job_id: int) -> None:
    """Hand a claimed job back to the queue (the runner is stopping before it
    started the scan). A job with pasted session cookies can't go back: their
    values were wiped from the row when it was claimed, and a requeued copy
    without them would fail on the next runner. It ends with a clear error."""
    with Session(engine) as s, s.begin():
        j = s.scalars(select(AxeJob).where(AxeJob.id == job_id, AxeJob.status == "running").with_for_update()).first()
        if j is None:
            return
        if json.loads(j.cfg or "{}").get("cookies"):
            j.status, j.error, j.heartbeat_at = "error", COOKIE_RELEASED, _now()
            return
        j.status, j.runner, j.started_at, j.heartbeat_at = "queued", "", None, None


def get_job(job_id: int) -> dict | None:
    with Session(engine) as s:
        j = s.get(AxeJob, job_id)
        return _job(j) if j else None


def active_job(email: str) -> dict | None:
    with Session(engine) as s:
        j = s.scalars(select(AxeJob).where(AxeJob.email == email.lower(), AxeJob.status.in_(ACTIVE))
                      .order_by(AxeJob.id.desc()).limit(1)).first()
        return _job(j) if j else None


def queue_position(job_id: int) -> int:
    """How many queued jobs are ahead of this one."""
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(AxeJob).where(AxeJob.status == "queued", AxeJob.id < job_id)) or 0


def reap_stale() -> int:
    """Fail running jobs whose runner stopped heartbeating."""
    with Session(engine) as s, s.begin():
        r = s.execute(update(AxeJob).where(AxeJob.status == "running", AxeJob.heartbeat_at < _now() - STALE_AFTER)
                      .values(status="error", error=RUNNER_GONE))
        return r.rowcount or 0


# ---- team activity: who ran which scan ----

ACTIVITY_LIMIT = 100


def _activity_row(j: AxeJob, scan: dict | None) -> dict:
    """One attempt, for the tab's Team activity. Built from the job, so failed
    and cancelled scans show too. Pasted cookies: names and hosts only (a job
    still queued holds the value; it never leaves this function)."""
    cfg = json.loads(j.cfg or "{}")
    pages = cfg.get("pages", [])
    started = _utc(j.started_at) if j.started_at else None
    ended = _utc(j.heartbeat_at) if j.heartbeat_at else None
    return {
        "id": j.id, "email": j.email, "project": j.project, "env": j.env, "standard": j.standard,
        "status": j.status, "error": j.error, "scan_id": j.scan_id,
        "pages": [p.get("name", "") for p in pages], "urls": [p.get("url", "") for p in pages],
        "sign_in": bool(cfg.get("sign_in")),
        "cookies": [{"name": c.get("name", ""), "host": c.get("host", "")} for c in cfg.get("cookies") or []],
        "viewport": cfg.get("viewport", ""),
        "queued_at": _utc(j.created_at).timestamp(),
        "duration_s": (scan or {}).get("duration_s") or (int((ended - started).total_seconds()) if started and ended else 0),
        "violations": (scan or {}).get("summary", {}).get("violations"),
        "failed_pages": (scan or {}).get("summary", {}).get("failed_pages", 0),
    }


def activity(projects: list[str] | None, email: str, limit: int = ACTIVITY_LIMIT, *, everyone: bool = False) -> list[dict]:
    """Every scan attempt, newest first: finished, failed, cancelled, queued or
    running. Same visibility as history(): projects=None for admins, otherwise
    those projects plus the person's own custom scans. everyone=True (admins'
    audit view) also includes other people's custom-URL scans."""
    q = select(AxeJob).order_by(AxeJob.created_at.desc(), AxeJob.id.desc()).limit(max(1, min(limit, ACTIVITY_LIMIT)))
    if not everyone:
        if projects is None:
            q = q.where((AxeJob.project != "custom") | (AxeJob.email == email.lower()))
        else:
            # Non-admins: never a saved site's jobs, even their own from when they were an Admin.
            q = q.where((AxeJob.project.in_(projects) | (AxeJob.email == email.lower()))
                        & ~AxeJob.project.startswith(SITE_PREFIX))
    with Session(engine) as s:
        jobs = s.scalars(q).all()
        ids = [j.scan_id for j in jobs if j.scan_id]
        scans = {r.id: _row(r) for r in s.scalars(select(AxeScan).options(defer(AxeScan.result))
                                                    .where(AxeScan.id.in_(ids)))} if ids else {}
        return [_activity_row(j, scans.get(j.scan_id)) for j in jobs]


# ---- Admin-saved URL sets ("sites") for the project dropdown ----

MAX_SITES = 50
MAX_SITE_PAGES = 10


class AxeSite(Base):
    """A named set of pages an Admin saved for the Accessibility tab's project
    dropdown: a base URL per environment (dev / uat / prod, any may be empty)
    plus page paths. Scans of it are stored with project = "site:<id>"."""
    __tablename__ = "axe_sites"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    bases: Mapped[str] = mapped_column(Text, default="{}")   # JSON {"dev": "https://…", "uat": …, "prod": …}
    pages: Mapped[str] = mapped_column(Text, default="[]")   # JSON [{"name": "Home", "path": "/"}]
    created_by: Mapped[str] = mapped_column(String(320), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


Base.metadata.create_all(engine, tables=[AxeSite.__table__])


def site_key(site_id: int) -> str:
    return f"{SITE_PREFIX}{site_id}"


def site_id(project: str) -> int | None:
    if not project.startswith(SITE_PREFIX) or not project[len(SITE_PREFIX):].isdigit():
        return None
    return int(project[len(SITE_PREFIX):])


def _site(r: AxeSite) -> dict:
    return {"id": r.id, "key": site_key(r.id), "name": r.name, "bases": json.loads(r.bases or "{}"),
            "pages": json.loads(r.pages or "[]"), "created_by": r.created_by, "updated_at": _utc(r.updated_at).timestamp()}


def list_sites() -> list[dict]:
    with Session(engine) as s:
        return [_site(r) for r in s.scalars(select(AxeSite).order_by(func.lower(AxeSite.name))).all()]


def get_site(site_id_: int) -> dict | None:
    with Session(engine) as s:
        r = s.get(AxeSite, site_id_)
        return _site(r) if r else None


def save_site(name: str, bases: dict, pages: list[dict], by: str, site_id_: int | None = None) -> int:
    """Create or update a site. Inputs are checked by the caller
    (accessibility.check_site); this enforces the name and count limits."""
    with Session(engine) as s, s.begin():
        clash = s.scalars(select(AxeSite).where(func.lower(AxeSite.name) == name.lower())).first()
        if clash is not None and clash.id != site_id_:
            raise ValueError(f"There's already a saved site called {clash.name}.")
        if site_id_ is None:
            if s.scalar(select(func.count()).select_from(AxeSite)) >= MAX_SITES:
                raise ValueError(f"Up to {MAX_SITES} saved sites.")
            row = AxeSite(name=name, bases=json.dumps(bases), pages=json.dumps(pages), created_by=by.lower())
            s.add(row)
            s.flush()
            return row.id
        row = s.get(AxeSite, site_id_)
        if row is None:
            raise ValueError("That saved site no longer exists.")
        row.name, row.bases, row.pages, row.updated_at = name, json.dumps(bases), json.dumps(pages), _now()
        return row.id


def delete_site(site_id_: int) -> None:
    """Remove the site from the dropdown. Its saved scans stay (history and
    links keep working for Admins), labelled with the key."""
    with Session(engine) as s, s.begin():
        row = s.get(AxeSite, site_id_)
        if row is not None:
            s.delete(row)
