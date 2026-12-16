"""Render a SQLAlchemy statement to (SQL text, bound params) for the RBAC fakes.

The RBAC test doubles dispatch on the SQL a call would issue rather than on call order, because
the single most important thing they assert is that some checks happen BEFORE others — see
test_rbac_enforcement.py's module docstring. That design outlives middleware/rbac.py's move off
raw `text()` strings, but the mechanics change: a Core statement carries its bind values inside
itself instead of alongside as a dict, and `str(stmt)` on one renders against SQLAlchemy's
*default* dialect, which spells some Postgres constructs differently (`ILIKE` becomes
`lower(x) LIKE lower(y)`).

So both halves get normalised here, once, instead of in four fakes.
"""
import re

from sqlalchemy.dialects import postgresql

# Compile against Postgres, not the default dialect: these fakes stand in for a Postgres
# connection, and a predicate testing for "ILIKE" should see what the server would.
_DIALECT = postgresql.dialect()

# SQLAlchemy disambiguates bind names per statement — a WHERE on user_id becomes `user_id_1`,
# a second reference `user_id_2`. Fakes and assertions want to read `user_id`.
_SUFFIX = re.compile(r"_\d+$")


def render(stmt, params=None):
    """`(normalised single-line SQL, bound params keyed by column name)`.

    `params` is the dict a caller passed to `execute()` alongside the statement, if any; values
    bound into the statement itself and values passed separately are merged into one mapping, with
    the caller's winning. Works for `text()` clauses too, so a fake using this keeps working
    whichever form the code under test settles on.
    """
    compiled = stmt.compile(dialect=_DIALECT)
    merged = {**(compiled.params or {}), **(params or {})}
    return (
        " ".join(str(compiled).split()),
        {_SUFFIX.sub("", key): value for key, value in merged.items()},
    )
