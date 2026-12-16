import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
import psycopg2.pool

_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = psycopg2.pool.ThreadedConnectionPool(
            minconn=2,
            maxconn=int(os.environ.get("PG_POOL_MAX", "20")),
            dsn=os.environ["PG_CONN"],
        )
    return _pool


def _checkout_live(pool: psycopg2.pool.ThreadedConnectionPool):
    """Get a connection the pool actually believes is live. ThreadedConnectionPool
    never pings on checkout, so a connection RDS or an idle-timeout NAT/security
    group closed while it sat idle in the pool only surfaces once a query runs on
    it (psycopg2.OperationalError/InterfaceError: connection already closed).
    Probe with SELECT 1 before handing it to the caller; discard and retry on a
    dead one instead of letting the caller's real query be the one that fails."""
    last_exc: Exception | None = None
    for _ in range(pool.maxconn):
        conn = pool.getconn()
        if conn.closed:
            pool.putconn(conn, close=True)
            continue
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        except psycopg2.Error as exc:
            last_exc = exc
            pool.putconn(conn, close=True)
            continue
        return conn
    raise last_exc or psycopg2.OperationalError("no live connection available in pool")


@contextmanager
def get_conn():
    """Yield a psycopg2 connection from the shared pool. Commits on success, rolls back on error."""
    pool = _get_pool()
    conn = _checkout_live(pool)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)
