"""User + access-grant storage.

In ECS the database is the RDS Postgres from terraform/rds.tf, configured via
TDI_DB_* variables. Local dev defaults to a SQLite file (or set TDI_DATABASE_URL)
— SQLite on a Fargate task's disk is per-task and lost on every deploy.
"""

import json
import os
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import BigInteger, DateTime, String, Text, UniqueConstraint, create_engine, delete, func, select, text, update
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


def _database_url():
    """TDI_DATABASE_URL wins (local Postgres etc.); else the TDI_DB_* variables
    ECS sets from rds.tf; else a local SQLite file."""
    if os.environ.get("TDI_DATABASE_URL"):
        return os.environ["TDI_DATABASE_URL"]
    if os.environ.get("TDI_DB_HOST"):
        return URL.create(
            "postgresql+psycopg",
            username=os.environ["TDI_DB_USER"],
            password=os.environ["TDI_DB_PASSWORD"],  # may contain URL-special characters
            host=os.environ["TDI_DB_HOST"],
            port=int(os.environ.get("TDI_DB_PORT", "5432")),
            database=os.environ["TDI_DB_NAME"],
            query={"sslmode": "require"},
        )
    return "sqlite:///tdi_portal.db"


engine = create_engine(_database_url(), pool_pre_ping=True)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class PortalUser(Base):
    """Created on first login, or pre-created by an Admin (then the login
    timestamps stay NULL until the person actually signs in)."""

    __tablename__ = "portal_users"

    email: Mapped[str] = mapped_column(String(320), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))  # last role seen from Okta
    first_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Grant(Base):
    """One team or permission given to one user. kind is 'team' or 'permission'."""

    __tablename__ = "user_grants"
    __table_args__ = (UniqueConstraint("email", "kind", "value"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    value: Mapped[str] = mapped_column(String(64))
    granted_by: Mapped[str] = mapped_column(String(320))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TeamRecord(Base):
    """A team an Admin manages on the Access tab: which projects it owns and
    which permissions its members get. projects / permissions are JSON lists."""

    __tablename__ = "teams"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # stable id, set on creation
    label: Mapped[str] = mapped_column(String(100))
    projects: Mapped[str] = mapped_column(Text, default="[]")
    permissions: Mapped[str] = mapped_column(Text, default="[]")
    updated_by: Mapped[str] = mapped_column(String(320), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PermissionRecord(Base):
    """A permission an Admin can hand out. Built-in ones (builtin=True) are the
    actions the code checks and can't be deleted; Admin-created ones are checked
    in code by key, e.g. UserState.can("run_nightly"). The key is fixed at
    creation; the label can be edited."""

    __tablename__ = "permissions"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(100))
    builtin: Mapped[bool] = mapped_column(default=False)
    updated_by: Mapped[str] = mapped_column(String(320), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Triage(Base):
    """What a failing test case needs, set on the Dashboard: one record per test
    case in a project and env, so it carries over to the case's later failures.
    kind is "product_bug", "test_fix" or "flaky". jira_key is the linked ticket
    (e.g. "OKTAONE-123"), empty until the JIRA integration is built."""

    __tablename__ = "failure_triage"
    __table_args__ = (UniqueConstraint("project", "env", "test", "case_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project: Mapped[str] = mapped_column(String(64))
    env: Mapped[str] = mapped_column(String(32))
    test: Mapped[str] = mapped_column(String(64))
    case_name: Mapped[str] = mapped_column(String(512))
    kind: Mapped[str] = mapped_column(String(16))
    jira_key: Mapped[str] = mapped_column(String(32), default="")
    set_by: Mapped[str] = mapped_column(String(320))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TriggeredRun(Base):
    """A workflow run someone started from the portal, so they can follow it
    on the GitHub Actions tab ("Runs you started"). Status is read live from
    GitHub; this only records who started what, with which inputs."""

    __tablename__ = "triggered_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    repo: Mapped[str] = mapped_column(String(200))
    workflow: Mapped[str] = mapped_column(String(200))
    ref: Mapped[str] = mapped_column(String(200))
    inputs: Mapped[str] = mapped_column(Text, default="{}")  # JSON, stored whole
    # GitHub run ids are past 2^31 (e.g. 38686454643), so 64-bit. None if
    # GitHub didn't return one, or while the start is still being dispatched.
    run_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    url: Mapped[str] = mapped_column(String(500), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RunAction(Base):
    """Audit log: every change a person made to a workflow run from the
    portal (start, re-run failed jobs, cancel). GitHub only sees the portal's
    GitHub App, so this is the only record of who did it."""

    __tablename__ = "run_actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    action: Mapped[str] = mapped_column(String(16))  # start | rerun_failed | cancel
    repo: Mapped[str] = mapped_column(String(200))
    workflow: Mapped[str] = mapped_column(String(200))
    ref: Mapped[str] = mapped_column(String(200), default="")
    run_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    ok: Mapped[bool] = mapped_column(default=True)
    detail: Mapped[str] = mapped_column(String(500), default="")  # error message, or inputs
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class PinnedWorkflow(Base):
    """A workflow one user pinned to the top of the GitHub Actions list."""

    __tablename__ = "pinned_workflows"
    __table_args__ = (UniqueConstraint("email", "workflow"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    workflow: Mapped[str] = mapped_column(String(200))
    pinned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RunPreset(Base):
    """A saved branch + inputs for one workflow, for one user."""

    __tablename__ = "run_presets"
    __table_args__ = (UniqueConstraint("email", "workflow", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    workflow: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(60))
    ref: Mapped[str] = mapped_column(String(200))
    inputs: Mapped[str] = mapped_column(Text, default="{}")  # JSON, stored whole
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AiQuestion(Base):
    """One question someone asked the Onboarding tab's AI troubleshooter. Only
    who and when (not the question): it's what the daily limit counts."""

    __tablename__ = "ai_questions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class RunJobs(Base):
    """A finished GitHub Actions run's job summary (queue wait, each job's
    duration and outcome), keyed by run id and attempt. A completed run's
    jobs never change, so each is read from GitHub once and kept here: after a
    restart or deploy the GitHub Actions tab doesn't re-read ~900 runs' jobs
    (a minute of calls and a large share of the hourly API quota)."""

    __tablename__ = "run_jobs"

    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    attempt: Mapped[int] = mapped_column(primary_key=True)
    summary: Mapped[str] = mapped_column(Text)  # JSON: {"queue_s": ..., "jobs": [...]}
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


Base.metadata.create_all(engine)


def _allow_null_login_times() -> None:
    """create_all never alters an existing table, so a database created before
    these columns became nullable still has NOT NULL on them, and pre-creating a
    user would fail. Idempotent. SQLite (local dev only) can't drop a constraint:
    delete tdi_portal.db there instead."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for column in ("first_login_at", "last_login_at"):
            conn.execute(text(f"ALTER TABLE portal_users ALTER COLUMN {column} DROP NOT NULL"))


_allow_null_login_times()


def _widen_run_tables() -> None:
    """Tables created before run ids were 64-bit, and before inputs were
    stored whole, still have INTEGER / VARCHAR(4000) columns; create_all never
    alters them. Idempotent on Postgres. SQLite (local dev) has no fixed-width
    integers or string lengths, so nothing to do there."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table, column, kind in (("triggered_runs", "run_id", "BIGINT"), ("run_actions", "run_id", "BIGINT"),
                                    ("triggered_runs", "inputs", "TEXT"), ("run_presets", "inputs", "TEXT")):
            conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {kind}"))


_widen_run_tables()


def record_login(email: str, role: str) -> None:
    email = email.lower()
    with Session(engine) as s, s.begin():
        user = s.get(PortalUser, email)
        now = _now()
        if user is None:
            s.add(PortalUser(email=email, role=role, first_login_at=now, last_login_at=now))
        else:
            user.role = role
            user.first_login_at = user.first_login_at or now  # pre-created by an Admin
            user.last_login_at = now


def add_user(email: str) -> None:
    """Pre-create a User so an Admin can grant access before their first login.
    Their role is corrected from Okta on login. No-op if they already exist."""
    email = email.strip().lower()
    with Session(engine) as s, s.begin():
        if s.get(PortalUser, email) is None:
            s.add(PortalUser(email=email, role="User"))


def delete_user(email: str) -> None:
    """Remove the user and all their grants. If they still have Okta access they
    reappear on their next login, with default permissions only."""
    email = email.lower()
    with Session(engine) as s, s.begin():
        s.execute(delete(Grant).where(Grant.email == email))
        s.execute(delete(PortalUser).where(PortalUser.email == email))


def get_grants(email: str) -> tuple[list[str], list[str]]:
    """(team keys, permission keys) granted to this user."""
    with Session(engine) as s:
        rows = s.execute(select(Grant.kind, Grant.value).where(Grant.email == email.lower())).all()
    return (
        sorted(v for k, v in rows if k == "team"),
        sorted(v for k, v in rows if k == "permission"),
    )


def set_grants(email: str, teams: list[str], permissions: list[str], granted_by: str) -> None:
    """Replace the user's grants with exactly these."""
    email = email.lower()
    with Session(engine) as s, s.begin():
        s.execute(delete(Grant).where(Grant.email == email))
        s.add_all(
            [Grant(email=email, kind="team", value=t, granted_by=granted_by) for t in sorted(set(teams))]
            + [Grant(email=email, kind="permission", value=p, granted_by=granted_by) for p in sorted(set(permissions))]
        )


# ---- teams and permissions (managed on the Access tab) ----

def seed_config(teams: list[dict], permissions: list[dict]) -> None:
    """First start only: store the built-in teams, and make sure
    every built-in permission exists. Never overwrites what an Admin changed.
    Safe if two tasks start at once."""
    for seed, arg in ((_seed_permissions, permissions), (_seed_teams, teams)):
        try:
            seed(arg)
        except IntegrityError:  # the other task won the race
            pass


def _seed_permissions(permissions: list[dict]) -> None:
    with Session(engine) as s, s.begin():
        have = set(s.scalars(select(PermissionRecord.key)).all())
        s.add_all(
            PermissionRecord(key=p["key"], label=p["label"], builtin=True, updated_by="system")
            for p in permissions if p["key"] not in have
        )


def list_permissions() -> list[dict]:
    with Session(engine) as s:
        rows = s.scalars(select(PermissionRecord).order_by(PermissionRecord.builtin.desc(), PermissionRecord.label)).all()
    return [{"key": r.key, "label": r.label, "builtin": r.builtin} for r in rows]


def save_permission(key: str, label: str, by: str) -> None:
    """Create a permission, or rename an existing one (the key never changes)."""
    with Session(engine) as s, s.begin():
        row = s.get(PermissionRecord, key)
        if row is None:
            row = PermissionRecord(key=key)
            s.add(row)
        row.label, row.updated_by, row.updated_at = label, by, _now()


def delete_permission(key: str) -> bool:
    """Delete an Admin-created permission and take it off every team and user. False for a built-in or unknown key."""
    with Session(engine) as s, s.begin():
        row = s.get(PermissionRecord, key)
        if row is None or row.builtin:
            return False
        s.delete(row)
        s.execute(delete(Grant).where(Grant.kind == "permission", Grant.value == key))
        for team in s.scalars(select(TeamRecord)).all():
            have = json.loads(team.permissions or "[]")
            if key in have:
                team.permissions = json.dumps([p for p in have if p != key])
        return True


def _seed_teams(teams: list[dict]) -> None:
    with Session(engine) as s, s.begin():
        if s.scalars(select(TeamRecord.key).limit(1)).first() is None:
            s.add_all(
                TeamRecord(key=t["key"], label=t["label"], projects=json.dumps(t["projects"]),
                           permissions=json.dumps(t["permissions"]), updated_by="system")
                for t in teams
            )


def _lock_team_ownership(s: Session) -> None:
    """Serialise writes to team project lists across tasks. Ownership lives in
    each team's own row, so a transaction alone can't stop two saves both
    claiming the same unowned project; this lock (Postgres only, released at
    commit) makes the second save see the first one's result. SQLite, used
    locally, already serialises writers."""
    if engine.dialect.name == "postgresql":
        s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": "tdi-team-ownership"})


def list_teams() -> list[dict]:
    with Session(engine) as s:
        rows = s.scalars(select(TeamRecord).order_by(TeamRecord.label)).all()
    return [{"key": r.key, "label": r.label, "projects": json.loads(r.projects or "[]"),
             "permissions": json.loads(r.permissions or "[]")} for r in rows]


def save_team(key: str, label: str, projects: list[str], permissions: list[str], by: str) -> None:
    """Create or update a team. A project belongs to one team, so it is taken
    away from any other team that had it."""
    projects = sorted(set(projects))
    with Session(engine) as s, s.begin():
        _lock_team_ownership(s)
        for other in s.scalars(select(TeamRecord).where(TeamRecord.key != key)).all():
            mine = json.loads(other.projects or "[]")
            kept = [p for p in mine if p not in projects]
            if kept != mine:
                other.projects = json.dumps(kept)
        row = s.get(TeamRecord, key)
        if row is None:
            row = TeamRecord(key=key)
            s.add(row)
        row.label, row.projects, row.permissions = label, json.dumps(projects), json.dumps(sorted(set(permissions)))
        row.updated_by, row.updated_at = by, _now()


def delete_team(key: str) -> None:
    """Remove the team and every user's membership of it. Its projects fall back
    to the default team."""
    with Session(engine) as s, s.begin():
        _lock_team_ownership(s)
        s.execute(delete(Grant).where(Grant.kind == "team", Grant.value == key))
        s.execute(delete(TeamRecord).where(TeamRecord.key == key))


def _utc_stamp(when: datetime) -> str:
    # SQLite (local dev) hands back naive datetimes; they were stored as UTC.
    when = when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)
    return when.strftime("%Y-%m-%dT%H:%M:%S")


def get_triage() -> dict[tuple[str, str, str, str], dict]:
    """Every triage record, keyed by (project, env, test, case name). set_at_utc
    is sortable against a report's uploaded_at."""
    with Session(engine) as s:
        rows = s.scalars(select(Triage)).all()
    return {
        (t.project, t.env, t.test, t.case_name): {
            "kind": t.kind,
            "jira_key": t.jira_key,
            "set_by": t.set_by,
            "set_at": t.set_at.strftime("%Y-%m-%d %H:%M UTC"),
            "set_at_utc": _utc_stamp(t.set_at),
        }
        for t in rows
    }


def clear_stale_triage(project: str, env: str, test: str, case_name: str, set_at_utc: str) -> bool:
    """Remove a triage record that has gone stale, unless it changed since it was
    read (someone re-set it: set_at differs) or has a linked JIRA ticket. True if removed.

    One conditional DELETE, so someone re-setting the case in between (a new
    set_at) or linking a ticket keeps their mark: deleting by id after a
    separate read would remove it."""
    key = (Triage.project == project, Triage.env == env, Triage.test == test, Triage.case_name == case_name)
    with Session(engine) as s, s.begin():
        row = s.scalars(select(Triage).where(*key)).first()
        if row is None or row.jira_key or _utc_stamp(row.set_at) != set_at_utc:
            return False
        deleted = s.execute(
            delete(Triage).where(Triage.id == row.id, Triage.set_at == row.set_at, Triage.jira_key == "")
        )
        return deleted.rowcount == 1


def set_triage(project: str, env: str, test: str, case_name: str, kind: str, set_by: str) -> bool:
    """Set a test case's triage, or clear it with kind "". A linked JIRA key is
    kept when the kind changes. False if a clear found no row or a Jira claim."""
    key = (Triage.project == project, Triage.env == env, Triage.test == test, Triage.case_name == case_name)
    with Session(engine) as s, s.begin():
        if not kind:
            # Check in the DELETE itself: a separate read could miss a new claim.
            deleted = s.execute(delete(Triage).where(*key, Triage.jira_key != JIRA_CLAIM))
            return deleted.rowcount == 1
        row = s.scalars(select(Triage).where(*key)).first()
        if row is None:
            s.add(Triage(project=project, env=env, test=test, case_name=case_name, kind=kind, set_by=set_by))
        else:
            row.kind, row.set_by, row.set_at = kind, set_by, _now()
        return True


# Stored in jira_key while creation is in progress or its outcome is unknown,
# so another Create JIRA attempt is refused before Jira is called. It is not a
# real key, so the Dashboard treats it as "no ticket yet" (see jira_claimed).
JIRA_CLAIM = "…"


def claim_jira(project: str, env: str, test: str, case_name: str) -> bool:
    """Reserve a product-bug case for ticket creation. One conditional UPDATE, so
    of two concurrent callers exactly one gets True, whatever either one's
    dashboard showed when it loaded."""
    with Session(engine) as s, s.begin():
        done = s.execute(
            update(Triage)
            .where(Triage.project == project, Triage.env == env, Triage.test == test,
                   Triage.case_name == case_name, Triage.kind == "product_bug", Triage.jira_key == "")
            .values(jira_key=JIRA_CLAIM)
        )
        return done.rowcount == 1


def link_jira(project: str, env: str, test: str, case_name: str, jira_key: str) -> bool:
    """Replace the claim with the ticket's key. True if it was saved."""
    with Session(engine) as s, s.begin():
        done = s.execute(
            update(Triage)
            .where(Triage.project == project, Triage.env == env, Triage.test == test,
                   Triage.case_name == case_name, Triage.jira_key == JIRA_CLAIM)
            .values(jira_key=jira_key)
        )
        return done.rowcount == 1


def release_jira(project: str, env: str, test: str, case_name: str) -> None:
    """Drop the claim when no ticket was made, so the button works again."""
    with Session(engine) as s, s.begin():
        s.execute(
            update(Triage)
            .where(Triage.project == project, Triage.env == env, Triage.test == test,
                   Triage.case_name == case_name, Triage.jira_key == JIRA_CLAIM)
            .values(jira_key="")
        )


def list_users() -> list[dict]:
    with Session(engine) as s:
        users = s.scalars(select(PortalUser).order_by(PortalUser.email)).all()
        grants = s.execute(select(Grant.email, Grant.kind, Grant.value)).all()
    by_user: dict[str, dict[str, list[str]]] = {}
    for email, kind, value in grants:
        by_user.setdefault(email, {"team": [], "permission": []})[kind].append(value)
    return [
        {
            "email": u.email,
            "role": u.role,
            "last_login": u.last_login_at.strftime("%Y-%m-%d %H:%M") if u.last_login_at else "Never",
            "teams": sorted(by_user.get(u.email, {}).get("team", [])),
            "permissions": sorted(by_user.get(u.email, {}).get("permission", [])),
        }
        for u in users
    ]


# ---- runs started from the portal ----

RECENT_RUNS_LIMIT = 10   # shown first; "Show more" adds RECENT_RUNS_STEP
RECENT_RUNS_STEP = 10
RECENT_RUNS_MAX = 100


def record_triggered_run(email: str, repo: str, workflow: str, ref: str, inputs: dict, run_id: int | None, url: str) -> None:
    import json
    with Session(engine) as s:
        s.add(TriggeredRun(email=email.lower(), repo=repo, workflow=workflow, ref=ref,
                           inputs=json.dumps(inputs), run_id=run_id, url=url))
        s.commit()


# Per person: how many runs the portal lets them start in a rolling hour.
RUNS_PER_HOUR = int(os.environ.get("TDI_RUNS_PER_HOUR", "10"))


# Serialises reservations within this server process (the only guard SQLite
# gets; on Postgres the advisory lock also covers other tasks).
_reserve_lock = threading.Lock()


class RunLimitReached(Exception):
    def __init__(self, count: int):
        super().__init__(f"{count} runs in the last hour")
        self.count = count


def runs_started_since(email: str, since: datetime) -> int:
    with Session(engine) as s:
        return s.execute(select(func.count()).select_from(TriggeredRun)
                         .where(TriggeredRun.email == email.lower(), TriggeredRun.started_at >= since)).scalar_one()


def reserve_run(email: str, repo: str, workflow: str, ref: str, inputs: dict) -> int:
    """Count and claim one of this person's hourly starts in one transaction,
    before dispatching, so two tabs can't both pass the check. The row is the
    reservation: finish_run fills in GitHub's answer, release_run drops it if
    the dispatch failed. Returns the row id; raises RunLimitReached.

    On Postgres a transaction-scoped advisory lock on the email serialises
    concurrent reservations by the same person. On SQLite (local dev) the
    process-wide lock below does the same."""
    import json
    email = email.lower()
    since = _now() - timedelta(hours=1)
    with _reserve_lock, Session(engine) as s, s.begin():
        if engine.dialect.name == "postgresql":
            s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": "tdi-run-limit:" + email})
        count = s.execute(select(func.count()).select_from(TriggeredRun)
                          .where(TriggeredRun.email == email, TriggeredRun.started_at >= since)).scalar_one()
        if count >= RUNS_PER_HOUR:
            raise RunLimitReached(count)
        row = TriggeredRun(email=email, repo=repo, workflow=workflow, ref=ref, inputs=json.dumps(inputs))
        s.add(row)
        s.flush()
        return row.id


def finish_run(row_id: int, run_id: int | None, url: str) -> None:
    with Session(engine) as s, s.begin():
        row = s.get(TriggeredRun, row_id)
        if row is not None:
            row.run_id, row.url = run_id, url


def release_run(row_id: int) -> None:
    """The dispatch failed: give the allowance back."""
    with Session(engine) as s, s.begin():
        s.execute(delete(TriggeredRun).where(TriggeredRun.id == row_id))


def triggered_runs(email: str, limit: int = RECENT_RUNS_LIMIT) -> list[dict]:
    """This user's most recent portal-started runs, newest first (at most
    RECENT_RUNS_MAX however many are asked for)."""
    limit = max(1, min(int(limit), RECENT_RUNS_MAX))
    import json
    with Session(engine) as s:
        rows = s.execute(select(TriggeredRun).where(TriggeredRun.email == email.lower())
                         .order_by(TriggeredRun.started_at.desc(), TriggeredRun.id.desc()).limit(limit)).scalars().all()
        return [{"repo": r.repo, "workflow": r.workflow, "ref": r.ref, "inputs": json.loads(r.inputs or "{}"),
                 "run_id": r.run_id, "url": r.url, "started_at": _utc(r.started_at).timestamp()} for r in rows]


def triggered_run_inputs(repo: str, workflow: str, run_id: int) -> dict | None:
    """The inputs a portal-started run was dispatched with, by its GitHub run
    id (any user's), or None if the portal didn't start it."""
    import json
    with Session(engine) as s:
        row = s.execute(select(TriggeredRun).where(TriggeredRun.repo == repo, TriggeredRun.workflow == workflow,
                                                   TriggeredRun.run_id == int(run_id)).limit(1)).scalars().first()
        return json.loads(row.inputs or "{}") if row else None


def fix_prs(project: str = "", limit: int = 200) -> list[dict]:
    """Fix PRs opened from the portal (portal-fix-pr.yml starts), newest first,
    by anyone: [{"email", "branch", "title", "files", "project", "url",
    "started_at"}]."""
    import json
    with Session(engine) as s:
        rows = s.execute(select(TriggeredRun).where(TriggeredRun.workflow == "portal-fix-pr.yml", TriggeredRun.run_id.is_not(None))
                         .order_by(TriggeredRun.started_at.desc()).limit(limit)).scalars().all()
    out = []
    for r in rows:
        i = json.loads(r.inputs or "{}")
        if project and i.get("project") != project:
            continue
        out.append({"email": r.email, "branch": i.get("branch", ""), "title": i.get("title", ""),
                    "files": [f for f in i.get("files", "").split(", ") if f], "project": i.get("project", ""),
                    "url": r.url, "started_at": _utc(r.started_at).timestamp()})
    return out


def _utc(when: datetime) -> datetime:
    """SQLite (local dev) hands back naive datetimes; they were stored as UTC.
    Without this, .timestamp() reads them as local time (e.g. 5.5 h off in IST)."""
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when


# ---- audit log ----

AUDIT_LIMIT = 200


def record_action(email: str, action: str, repo: str, workflow: str, ref: str = "", run_id: int | None = None,
                  ok: bool = True, detail: str = "") -> None:
    with Session(engine) as s:
        s.add(RunAction(email=email.lower(), action=action, repo=repo, workflow=workflow, ref=ref,
                        run_id=run_id, ok=ok, detail=detail[:500]))
        s.commit()


def recent_actions(limit: int = AUDIT_LIMIT, email: str = "") -> list[dict]:
    """Newest first; everyone's, or one person's when email is given."""
    with Session(engine) as s:
        q = select(RunAction).order_by(RunAction.at.desc(), RunAction.id.desc()).limit(max(1, min(limit, AUDIT_LIMIT)))
        if email:
            q = q.where(RunAction.email == email.lower())
        return [{"email": r.email, "action": r.action, "repo": r.repo, "workflow": r.workflow, "ref": r.ref,
                 "run_id": r.run_id, "ok": r.ok, "detail": r.detail, "at": _utc(r.at).timestamp()}
                for r in s.execute(q).scalars().all()]


# ---- pinned workflows ----

def pinned_workflows(email: str) -> list[str]:
    with Session(engine) as s:
        return [w for (w,) in s.execute(select(PinnedWorkflow.workflow).where(PinnedWorkflow.email == email.lower())
                                        .order_by(PinnedWorkflow.pinned_at)).all()]


def set_pinned(email: str, workflow: str, pinned: bool) -> None:
    email = email.lower()
    with Session(engine) as s:
        s.execute(delete(PinnedWorkflow).where(PinnedWorkflow.email == email, PinnedWorkflow.workflow == workflow))
        if pinned:
            s.add(PinnedWorkflow(email=email, workflow=workflow))
        s.commit()


def started_by(run_ids: list[int]) -> dict[int, str]:
    """Run id -> email of who started it from the portal (GitHub only shows
    the portal's GitHub App)."""
    ids = [i for i in run_ids if i]
    if not ids:
        return {}
    with Session(engine) as s:
        rows = s.execute(select(TriggeredRun.run_id, TriggeredRun.email).where(TriggeredRun.run_id.in_(ids))).all()
    return {rid: email for rid, email in rows}


# ---- run presets ----

PRESETS_PER_WORKFLOW = 10


def presets(email: str, workflow: str) -> list[dict]:
    import json
    with Session(engine) as s:
        rows = s.execute(select(RunPreset).where(RunPreset.email == email.lower(), RunPreset.workflow == workflow)
                         .order_by(RunPreset.name)).scalars().all()
        return [{"name": r.name, "ref": r.ref, "inputs": json.loads(r.inputs or "{}")} for r in rows]


def save_preset(email: str, workflow: str, name: str, ref: str, inputs: dict) -> None:
    """Create or replace a preset by name; at most PRESETS_PER_WORKFLOW each."""
    import json
    email = email.lower()
    with Session(engine) as s:
        s.execute(delete(RunPreset).where(RunPreset.email == email, RunPreset.workflow == workflow, RunPreset.name == name))
        count = s.execute(select(func.count()).select_from(RunPreset)
                          .where(RunPreset.email == email, RunPreset.workflow == workflow)).scalar_one()
        if count >= PRESETS_PER_WORKFLOW:
            raise ValueError(f"You can save up to {PRESETS_PER_WORKFLOW} presets per workflow.")
        s.add(RunPreset(email=email, workflow=workflow, name=name, ref=ref, inputs=json.dumps(inputs)))
        s.commit()


def delete_preset(email: str, workflow: str, name: str) -> None:
    with Session(engine) as s:
        s.execute(delete(RunPreset).where(RunPreset.email == email.lower(), RunPreset.workflow == workflow, RunPreset.name == name))
        s.commit()


# ---- AI troubleshooter: questions per day ----

# Per UTC day, by who's asking: a User not in any team yet, a User in a team,
# an Admin. Anonymous (no verified identity) gets none.
AI_LIMITS = {
    "new": int(os.environ.get("TDI_AI_PER_DAY_NEW", "10")),
    "user": int(os.environ.get("TDI_AI_PER_DAY_USER", "20")),
    "admin": int(os.environ.get("TDI_AI_PER_DAY_ADMIN", "50")),
}
_ai_lock = threading.Lock()


class AiLimitReached(Exception):
    def __init__(self, used: int, limit: int):
        super().__init__(f"{used} of {limit} questions used today")
        self.used, self.limit = used, limit


def _day_start() -> datetime:
    now = _now()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def ai_questions_today(email: str) -> int:
    with Session(engine) as s:
        return s.execute(select(func.count()).select_from(AiQuestion).where(
            AiQuestion.email == email.lower(), AiQuestion.asked_at >= _day_start())).scalar_one()


def reserve_ai_question(email: str, limit: int) -> int:
    """Count and claim one of today's questions in one transaction, before the
    model is called, so two tabs can't both pass the check (as reserve_run).
    Returns the row id; raises AiLimitReached. release_ai_question gives it
    back when the call fails, so a Bedrock error doesn't cost a question."""
    email = email.lower()
    with _ai_lock, Session(engine) as s, s.begin():
        if engine.dialect.name == "postgresql":
            s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": "tdi-ai-limit:" + email})
        used = s.execute(select(func.count()).select_from(AiQuestion).where(
            AiQuestion.email == email, AiQuestion.asked_at >= _day_start())).scalar_one()
        if used >= limit:
            raise AiLimitReached(used, limit)
        row = AiQuestion(email=email)
        s.add(row)
        s.flush()
        return row.id


def release_ai_question(row_id: int) -> None:
    with Session(engine) as s, s.begin():
        s.execute(delete(AiQuestion).where(AiQuestion.id == row_id))


# ---- GitHub Actions: finished runs' job summaries ----

def load_run_jobs(keys: list[tuple[int, int]]) -> dict[tuple[int, int], dict]:
    """Saved job summaries for these (run id, attempt) keys, in a few queries."""
    import json
    out: dict[tuple[int, int], dict] = {}
    ids = sorted({k[0] for k in keys})
    with Session(engine) as s:
        for n in range(0, len(ids), 500):
            for r in s.scalars(select(RunJobs).where(RunJobs.run_id.in_(ids[n:n + 500]))):
                out[(r.run_id, r.attempt)] = json.loads(r.summary)
    return {k: v for k, v in out.items() if k in set(keys)}


def save_run_jobs(summaries: dict[tuple[int, int], dict]) -> None:
    """Keep these summaries; ones already saved are left as they are."""
    import json
    if not summaries:
        return
    with Session(engine) as s, s.begin():
        have = {(r.run_id, r.attempt) for r in s.scalars(select(RunJobs).where(
            RunJobs.run_id.in_({k[0] for k in summaries})))}
        s.add_all([RunJobs(run_id=k[0], attempt=k[1], summary=json.dumps(v))
                   for k, v in summaries.items() if k not in have])


def prune_run_jobs(older_than_days: int = 90) -> None:
    """Drop summaries of runs older than the tab can show."""
    with Session(engine) as s, s.begin():
        s.execute(delete(RunJobs).where(RunJobs.saved_at < _now() - timedelta(days=older_than_days)))
