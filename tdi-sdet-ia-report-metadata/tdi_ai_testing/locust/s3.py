"""
S3-backed testdata store for Locust load tests — queries and configuration.

Both live under s3://{bucket}/testdata/, as siblings:
    testdata/load_queries.json  — [{"query": "..."}]
    testdata/load_profile.yml   — the load profile config, as YAML

    fetch_queries / save_queries / load_queries  — queries (JSON)
    fetch_config  / save_config  / load_config   — config (YAML)

fetch_* raises FileNotFoundError if the key is absent (and re-raises any other
S3/credential error). load_* wraps fetch_* with local-fallback + first-use seeding:
read from S3, seeding from local_data if the key doesn't exist yet; force_sync=True
always overwrites S3 with local_data; falls back to local_data on any S3 error.

TDI_LOCUST_LOCAL_CONFIG_ONLY=1 disables all shared config/query S3 access,
including probes, seeding and force-sync. Per-run report uploads are separate
from this store and remain enabled.
"""
import json
import logging
import os

import boto3
import yaml
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)

S3_QUERIES_KEY = "testdata/load_queries.json"
S3_CONFIG_KEY = "testdata/load_profile.yml"


def local_config_only() -> bool:
    """Opt-in local config/query isolation; never disables per-run reporting."""
    return os.environ.get("TDI_LOCUST_LOCAL_CONFIG_ONLY") == "1"


def _client(region: str = None):
    region = region or os.environ.get("AWS_REGION", "us-west-2")
    profile = os.environ.get("AWS_PROFILE")
    session = boto3.Session(profile_name=profile, region_name=region) if profile else boto3.Session(region_name=region)
    return session.client("s3")


def _fetch(bucket: str, key: str, loads, region: str = None):
    """Fetch data; raise FileNotFoundError if absent or local-only mode is enabled."""
    if local_config_only():
        raise FileNotFoundError("Shared S3 config/query reads disabled by TDI_LOCUST_LOCAL_CONFIG_ONLY=1")
    try:
        obj = _client(region).get_object(Bucket=bucket, Key=key)
        return loads(obj["Body"].read())
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise FileNotFoundError(f"s3://{bucket}/{key}") from e
        raise


def _save(bucket: str, key: str, data, dumps, content_type: str, region: str = None) -> None:
    """Serialize and write shared data unless local-only mode is enabled."""
    if local_config_only():
        return
    _client(region).put_object(Bucket=bucket, Key=key, Body=dumps(data), ContentType=content_type)


def _load(bucket: str, key: str, local_data, loads, dumps, content_type: str, label: str, force_sync: bool = False):
    if local_config_only() or not bucket:
        return local_data
    if force_sync:
        _save(bucket, key, local_data, dumps, content_type)
        logger.info("Synced %s to S3 (force_sync)", label)
        return local_data
    try:
        data = _fetch(bucket, key, loads)
        logger.info("Loaded %s from S3", label)
        return data
    except FileNotFoundError:
        logger.warning("S3 %s not found, uploading from local", label)
        try:
            _save(bucket, key, local_data, dumps, content_type)
        except Exception as exc:
            logger.warning("S3 %s seed failed: %s", label, exc)
        return local_data
    except Exception as exc:
        logger.warning("S3 %s fetch failed, using local: %s", label, exc)
        return local_data


def fetch_queries(bucket: str, region: str = None) -> list:
    """Fetch queries from s3://{bucket}/{S3_QUERIES_KEY}. Raises FileNotFoundError if absent."""
    return _fetch(bucket, S3_QUERIES_KEY, json.loads, region)


def save_queries(bucket: str, queries: list, region: str = None) -> None:
    """Write queries to s3://{bucket}/{S3_QUERIES_KEY}."""
    _save(bucket, S3_QUERIES_KEY, queries, lambda q: json.dumps(q, indent=2), "application/json", region)
    if not local_config_only():
        logger.info("Queries saved to S3: %d entries", len(queries))


def load_queries(bucket: str, local_queries: list, force_sync: bool = False) -> list:
    """Load queries from S3, seeding from/falling back to local_queries."""
    return _load(
        bucket, S3_QUERIES_KEY, local_queries, json.loads,
        lambda q: json.dumps(q, indent=2), "application/json", "queries", force_sync,
    )


def fetch_config(bucket: str, region: str = None) -> dict:
    """Fetch config from s3://{bucket}/{S3_CONFIG_KEY}. Raises FileNotFoundError if absent."""
    return _fetch(bucket, S3_CONFIG_KEY, yaml.safe_load, region)


def save_config(bucket: str, config: dict, region: str = None) -> None:
    """Write config to s3://{bucket}/{S3_CONFIG_KEY}."""
    _save(bucket, S3_CONFIG_KEY, config, lambda c: yaml.safe_dump(c, sort_keys=False), "application/yaml", region)
    if not local_config_only():
        logger.info("Config saved to S3")


def load_config(bucket: str, local_config: dict, force_sync: bool = False) -> dict:
    """Load config from S3, seeding from/falling back to local_config."""
    return _load(
        bucket, S3_CONFIG_KEY, local_config, yaml.safe_load,
        lambda c: yaml.safe_dump(c, sort_keys=False), "application/yaml", "config", force_sync,
    )
