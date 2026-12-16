"""Tolerate model columns that a database has not been migrated to yet.

The API image and the database migration deploy as separate steps, so for a while a newly
released image can run against a database that lacks columns the ORM model already maps. A
plain ``select(Model)`` then selects the missing column and every query touching that table
fails with a 500, which takes unrelated screens down with it (the skills list joins
``agent_tools``, for example).

``install`` registers one ``do_orm_execute`` hook per model. While any of the named columns
is missing from the live table, the hook defers them on every SELECT that involves the model,
so the query succeeds and the missing values simply read as unloaded. The check is cached
and re-run on an interval, so the API picks the columns up on its own once the migration has
been applied, with no restart.

Writes are the caller's job: use ``columns_available`` to skip setting the optional fields,
and ``loaded_value`` to read them without triggering a lazy load.
"""
import time
from typing import Any, Dict, Iterable, Optional, Tuple

from sqlalchemy import event, inspect as sa_inspect, text
from sqlalchemy.orm import Session, defer

from observability import get_logger

logger = get_logger(__name__)

# While the columns are missing, look again this often so a completed migration is noticed.
RECHECK_SECONDS = 60.0

# per model: (columns present?, monotonic time of the last check)
_state: Dict[str, Tuple[bool, float]] = {}


def columns_present(connection: Any, table: str, columns: Iterable[str], key: str) -> bool:
    """True if every column exists on ``table``. Cached; fails open if the check errors.

    A positive answer is kept for the life of the process (columns are not dropped under a
    running API). A negative answer is re-checked every ``RECHECK_SECONDS``.
    """
    cached = _state.get(key)
    now = time.monotonic()
    if cached is not None:
        present, checked_at = cached
        if present or now - checked_at < RECHECK_SECONDS:
            return present

    wanted = list(columns)
    placeholders = ", ".join(f":c{i}" for i in range(len(wanted)))
    params = {f"c{i}": name for i, name in enumerate(wanted)}
    params["table"] = table
    try:
        found = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = :table "
                    f"AND column_name IN ({placeholders})"
                ),
                params,
            )
        }
    except Exception:
        # Never turn a failed probe into an outage: assume the schema is current, which is
        # the behaviour before this hook existed.
        logger.warning("optional_columns_probe_failed", table=table, exc_info=True)
        return True

    present = found.issuperset(wanted)
    if cached is None or cached[0] != present:
        if present:
            logger.info("optional_columns_available", table=table, columns=wanted)
        else:
            logger.warning(
                "optional_columns_missing",
                table=table,
                missing=sorted(set(wanted) - found),
                detail="database is behind the deployed code; run the db migrations",
            )
    _state[key] = (present, now)
    return present


def _loads_entity(statement: Any, model: Any) -> bool:
    try:
        descriptions = statement.column_descriptions
    except Exception:
        return True
    return any(d.get("expr") is model for d in descriptions)


def install(model: Any, *column_attrs: Any) -> None:
    """Defer ``column_attrs`` of ``model`` on every SELECT while the database lacks them.

    ``column_attrs`` are the mapped attributes (e.g. ``Tool.tool_description``).
    """
    mapper = model.__mapper__
    table = model.__table__.name
    names = [attr.key for attr in column_attrs]
    key = model.__name__

    @event.listens_for(Session, "do_orm_execute")
    def _defer_missing_columns(state: Any) -> None:
        if not state.is_select or mapper not in state.all_mappers:
            return
        # Loader options apply only to a query that loads the model itself. A query of plain
        # columns (select(Model.a, Model.b)) never names the missing ones, and SQLAlchemy rejects
        # defer() on it with ArgumentError.
        if not _loads_entity(state.statement, model):
            return
        if columns_present(state.session.connection(), table, names, key):
            return
        state.statement = state.statement.options(*(defer(attr) for attr in column_attrs))


async def columns_available(db: Any, model: Any, *column_attrs: Any) -> bool:
    """Async check for writers: may these columns be set on ``model`` right now?"""
    table = model.__table__.name
    names = [attr.key for attr in column_attrs]
    return await db.run_sync(
        lambda session: columns_present(session.connection(), table, names, model.__name__)
    )


def loaded_value(instance: Any, attr: str) -> Optional[Any]:
    """Read ``attr`` only if it was loaded; ``None`` for a deferred column.

    Touching a deferred attribute on an async session would try to lazy-load and raise, so
    callers building a response from a possibly-deferred column go through here.
    """
    state = sa_inspect(instance, raiseerr=False)
    if state is not None and attr in state.unloaded:
        return None
    return getattr(instance, attr, None)
