import json
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

from async_lru import alru_cache
from psycopg import AsyncConnection
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row, AsyncRowFactory
from psycopg_pool import AsyncConnectionPool

from okta.tdi.external.common.aws.rds import generate_db_token
from okta.tdi.external.common.aws.secrets import get_secret_json
from okta.tdi.external.common.cache.client import cache_get, cache_set
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, check_not_none, check_true, safe_len

log = logger(__name__)


def agent_db_table(name: str):
    return f"{Env.current().db_schema}.{name}"


def embedding_sql_value(emd: list[float]):
    return f"[{','.join([f'{it:.10f}' for it in emd])}]"


@lru_cache(maxsize=1)
def db_connection_info():
    check_not_none(Env.current().postgres_uri, "Missing DB URI")

    conn_dict = conninfo_to_dict(Env.current().postgres_uri)
    db_host = conn_dict["host"]
    db_port = conn_dict["port"]
    db_name = conn_dict["dbname"]
    db_user = conn_dict.get("user")
    db_password = conn_dict.get("password")

    if Env.current().db_secret_arn is not None:
        log.info("Connecting to the database using Secrets ARN")
        secret_json = get_secret_json(Env.current().db_secret_arn)
        db_user = secret_json["username"]
        db_password = secret_json["password"]
    elif db_password is None:
        log.info("Connecting to the database using IAM authentication")
        check_not_none(db_user, "Database username is required for IAM authentication")
        db_password = generate_db_token(host=db_host, port=db_port, db_user=db_user)
    else:
        log.info("Connecting to the database using provided username and password")
        check_not_none(db_user, "Missing database username")
        check_not_none(db_password, "Missing database password")

    return f"host={db_host} port={db_port} dbname={db_name} user={db_user} password={db_password}"


@asynccontextmanager
async def async_db_connection():
    async with await AsyncConnection.connect(db_connection_info()) as conn:
        yield conn


@asynccontextmanager
async def async_db_pool(min_size=4, max_size=4):
    check_true(min_size <= max_size)
    async with AsyncConnectionPool(db_connection_info(), min_size=min_size, max_size=max_size, open=False) as pool:
        yield pool


@alru_cache(maxsize=1)
async def agent_db_pool() -> AsyncConnectionPool:
    """
    If there are N jobs per worker and up to P parallel nodes (design choice), then full range of the pool is [1, P * N].
    Note: don't use this method directly, use the graph_db_connection context manager instead.
    :return: app-scope connection pool used by the agent graph nodes.
    """
    parallel_nodes = 1  # this depends on a graph design which is a code change
    concurrency = int(Env.current().jobs_per_worker)
    pool = AsyncConnectionPool(db_connection_info(), min_size=1, max_size=concurrency * parallel_nodes, open=False)
    await pool.open(wait=True)
    return pool


async def close_agent_db_pool():
    if agent_db_pool.cache_info().currsize > 0:
        log.info("Closing agent DB connection pool")
        pool = await agent_db_pool()
        await pool.close()


@asynccontextmanager
async def agent_db_connection():
    async with (await agent_db_pool()).connection() as conn:
        yield conn


@asynccontextmanager
async def agent_db_cursor(row_factory: AsyncRowFactory = None):
    async with agent_db_connection() as conn:  # pooled connection
        async with conn.transaction():  # suspends autocommit if the flag is set
            async with conn.cursor(row_factory=dict_row if row_factory is None else row_factory) as cur:
                yield cur


async def insert_category(name: str, description: str, cursor=None) -> str:
    if cursor is None:
        async with agent_db_cursor() as cur:
            return await insert_category(name, description, cur)
    await cursor.execute(
        f"insert into {agent_db_table('skill_category')} "
        f"(category_name, category_description, created_by, last_updated_by) "
        f"values (%s, %s, %s, %s) returning category_id",
        (name, description, 'agent', 'agent')
    )
    return str((await cursor.fetchone())["category_id"])


async def update_category_description(category_id: str, description: str, cursor=None):
    if cursor is None:
        async with agent_db_cursor() as cur:
            await update_category_description(category_id, description, cur)
        return
    await cursor.execute(
        f"update {agent_db_table('skill_category')} set category_description = %s where category_id = %s",
        (description, category_id)
    )


async def delete_category_utterances(category_id: str, cursor=None) -> int:
    if cursor is None:
        async with agent_db_cursor() as cur:
            return await delete_category_utterances(category_id, cur)
    await cursor.execute(f"delete from {agent_db_table('skill_utterance')} where category_id = %s", (category_id,))
    return cursor.rowcount


async def insert_utterances(skill_id: str, category_id: str, utterances: list[tuple[str, list[float]]], cursor=None):
    if cursor is None:
        async with agent_db_cursor() as cur:
            await insert_utterances(skill_id, category_id, utterances, cur)
        return
    await cursor.executemany(
        f"insert into {agent_db_table('skill_utterance')} "
        f"(skill_id, category_id, utterance_text, embedding, created_by, last_updated_by) "
        f"values (%s, %s, %s, %s, %s, %s)",
        [(skill_id, category_id, text, embedding, 'agent', 'agent') for text, embedding in utterances]
    )


async def find_similar_skills(utterance_emb: list[float], threshold: float, limit: int = 1):
    # pgvector cosine similarity is 1 - cosine distance
    emb_sql_value = embedding_sql_value(utterance_emb)
    async with agent_db_cursor() as cur:
        await cur.execute(
            f"select u.skill_id, u.category_id, s.skill_type, c.category_name, c.category_description "
            f"from {agent_db_table('skill_utterance')} u, "
            f"{agent_db_table('skill')} s, "
            f"{agent_db_table('skill_category')} c "
            f"where u.skill_id = s.skill_id "
            f"and u.category_id = c.category_id "
            f"and s.is_enabled and not s.is_deleted "
            f"and not c.is_deleted "
            f"and u.embedding is not null "
            f"and 1 - (u.embedding <=> %s::vector) >= %s "
            f"order by u.embedding <=> %s::vector "
            f"limit %s",
            (emb_sql_value, threshold, emb_sql_value, limit)
        )
        return await cur.fetchall()


async def fetch_skills(ids: list[str] | None = None):
    # TODO: READ-ASIDE VALKEY
    async with agent_db_cursor() as cur:
        statement =  f"select skill_id, skill_type, skill_name, skill_description from {agent_db_table('skill')}"
        if ids is None:
            await cur.execute(f"{statement} where is_enabled and not is_deleted")
        else:
            await cur.execute(f"{statement} where is_enabled and not is_deleted and skill_id in any(%s)", (ids,))
        return await cur.fetchall()


async def fetch_question_skill(cache_refresh=False) -> dict[str, Any] | None:
    cache_key = "question_skill"
    if not cache_refresh:
        cached_skill = await get_cached_rowset(cache_key)
        if safe_len(cached_skill) > 0:
            log.info("Fetching question skill from cache")
            return cached_skill[0]
    async with agent_db_cursor() as cur:
        columns = ["skill_id", "skill_type", "skill_name", "skill_description"]
        await cur.execute(f"select {','.join(columns)} from {agent_db_table('skill')} where skill_type = 'question'")
        rowset = await cur.fetchall()
        rowset = [{col: str(row[col]) for col in columns if row[col] is not None} for row in rowset]  # convert from Row to dict for JSON serialization so it is consistent with cached data type
        if safe_len(rowset) == 0:
            return None
        log.info("Caching question skill")
        await cache_rowset(cache_key, rowset)
        return rowset[0]


async def fetch_skill_categories(ids: list[str] | None = None, cache_refresh=False) -> list[dict[str, Any]]:
    # caching only operations which read all categories
    cache_key = "skill_categories"
    is_read_aside = safe_len(ids) == 0
    if is_read_aside and not cache_refresh:
        cached_categories = await get_cached_rowset(cache_key)
        if cached_categories is not None:
            log.info("Fetching skill categories from cache")
            return cached_categories
    async with agent_db_cursor() as cur:
        columns = ["category_id", "category_name", "category_description"]
        statement =  f"select {','.join(columns)} from {agent_db_table('skill_category')}"
        if ids is None:
            await cur.execute(f"{statement} where not is_deleted")
        else:
            await cur.execute(f"{statement} where not is_deleted and category_id in any(%s)", (ids,))
        rowset = await cur.fetchall()
        rowset = [{col: str(row[col]) for col in columns if row[col] is not None} for row in rowset]  # convert from Row to dict for JSON serialization so it is consistent with cached data type
        if is_read_aside:
            log.info("Caching skill categories")
            await cache_rowset(cache_key, rowset)
        return rowset


async def get_cached_rowset(key: str) -> list[dict[str, Any]] | None:
    serialized_rows = await cache_get(key)
    if safe_len(serialized_rows) == 0:
        return None
    return json.loads(serialized_rows)


async def cache_rowset(key: str, rowset: list[dict[str, Any]] | None):
    if rowset is None:
        return
    serialized_rows = json.dumps(rowset)
    await cache_set(key, serialized_rows)

