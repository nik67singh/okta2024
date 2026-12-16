"""
RDS service — fetches Kendra index/datasource config from v_skill_config.

Connects to PostgreSQL via AWS Secrets Manager (preferred) or direct env vars.
Results are TTL-cached in memory (5 min) to avoid per-request DB round-trips.
"""

import json
import logging
import os
import time
from typing import Dict, List, Tuple

import boto3
import psycopg
from psycopg.rows import dict_row

logger = logging.getLogger(__name__)

_CACHE_TTL = 300  # 5 minutes

# In-memory cache: skill_name → (timestamp, {index_id: [datasource_id, ...]})
_cache: Dict[str, Tuple[float, Dict[str, List[str]]]] = {}


def _load_db_credentials() -> dict:
    """
    Load DB credentials from Secrets Manager (preferred) or env vars.

    Secrets Manager secret structure expected:
      { "host": "...", "port": 5432, "dbname": "...", "username": "...", "password": "..." }
    """
    secret_arn = os.environ.get("RDS_SECRET_ARN", "")
    host = os.environ.get("RDS_HOST")
    port = os.environ.get("RDS_PORT")
    dbname = os.environ.get("RDS_DB")
    if secret_arn:
        region = os.environ.get("AWS_REGION", "us-west-2")
        client = boto3.client("secretsmanager", region_name=region)
        resp = client.get_secret_value(SecretId=secret_arn)
        secret = json.loads(resp["SecretString"])
        return {
            "host": host,
            "port": int(port) if port else 5432,
            "dbname": dbname,
            "user": secret["username"],
            "password": secret["password"],
        }

    # Fallback to direct env vars
    return {
        "host": host,
        "port": int(port) if port else 5432,
        "dbname": dbname,
        "user": os.environ.get("RDS_USER"),
        "password": os.environ.get("RDS_PASSWORD"),
    }


async def get_kendra_config(source_name: str) -> Dict[str, List[str]]:
    """
    Return { kendra_index_id: [datasource_id, ...] } for the given source_name.

    Uses in-memory TTL cache. Raises ValueError if source_name is not found.
    """
    now = time.time()

    # Cache hit
    if source_name in _cache:
        ts, cached_map = _cache[source_name]
        if now - ts < _CACHE_TTL:
            logger.debug("RDS cache hit for source_name=%s", source_name)
            return cached_map

    logger.info("RDS lookup for source_name=%s", source_name)

    creds = _load_db_credentials()
    async with await psycopg.AsyncConnection.connect(
        **creds, connect_timeout=5, row_factory=dict_row
    ) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT kendra_config FROM v_skill_config WHERE skill_name = %s LIMIT 1",
                (source_name,),
            )
            row = await cur.fetchone()

    if not row or not row["kendra_config"]:
        raise ValueError(f"source_name '{source_name}' not found in v_skill_config")

    kendra_config = row["kendra_config"]
    index_map_raw: dict = kendra_config.get("kendra_index_datasource_map", {})

    # Convert "ds-1,ds-2" strings to ["ds-1", "ds-2"] lists
    parsed: Dict[str, List[str]] = {}
    for index_id, ds_str in index_map_raw.items():
        if ds_str:
            parsed[index_id] = [ds.strip() for ds in ds_str.split(",") if ds.strip()]
        else:
            parsed[index_id] = []

    _cache[source_name] = (now, parsed)
    logger.info(
        "RDS lookup complete: source_name=%s → %d index(es)",
        source_name,
        len(parsed),
    )
    return parsed
