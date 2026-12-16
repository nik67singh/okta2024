"""The S3 side of the eval pipeline (BTGAI-3366): small JSON objects under one prefix.

Layout, per run (the user id, not an email, is in the key so no personal data lands in key names or
logs; the full user details are in ``manifest.json`` and in object metadata)::

    {prefix}/{dataset_id}/{user_id}/{eval_id}/manifest.json
    {prefix}/{dataset_id}/{user_id}/{eval_id}/examples.json
    {prefix}/{dataset_id}/{user_id}/{eval_id}/a/{index:06d}.json    agent answer (a checkpoint)
    {prefix}/{dataset_id}/{user_id}/{eval_id}/r/{index:06d}.json    judged result
    {prefix}/{dataset_id}/{user_id}/{eval_id}/results.json.gz       every result, compacted

boto3 is synchronous, so every call runs in a worker thread. The role has no delete permission, so
nothing here deletes; expiry is a bucket lifecycle rule, owned by the platform team.
"""
import asyncio
import gzip
import json
import re
import threading
from typing import Any, Dict, List, Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import config
from observability import get_logger

logger = get_logger(__name__)

_client: Any = None
_client_lock = threading.Lock()

# S3 answers a conditional write that lost the race with 412, or 409 when two writes overlapped.
_ALREADY_THERE = {"PreconditionFailed", "ConditionalRequestConflict"}
_MISSING = {"NoSuchKey", "404", "NotFound"}
# A path segment taken from outside (dataset or user id) must not be able to climb or split the key.
_UNSAFE = re.compile(r"[^A-Za-z0-9._@=+-]")


def _s3():
    """One process-wide client: boto3 clients are thread-safe, and a session per call is slow."""
    global _client
    with _client_lock:
        if _client is None:
            if config.EVAL_AWS_ENDPOINT_URL:
                # A local emulator takes any credentials; do not depend on an SSO login for it.
                session = boto3.session.Session(
                    aws_access_key_id="local", aws_secret_access_key="local"
                )
            else:
                session = boto3.session.Session(profile_name=config.AWS_PROFILE)
            _client = session.client(
                "s3",
                region_name=config.AWS_REGION,
                endpoint_url=config.EVAL_AWS_ENDPOINT_URL,
                config=Config(
                    max_pool_connections=max(50, config.EVAL_BEDROCK_POOL_CONNECTIONS),
                    retries={"max_attempts": 3, "mode": "standard"},
                    connect_timeout=5,
                    read_timeout=30,
                ),
            )
        return _client


def is_configured() -> bool:
    return bool(config.EVAL_BUCKET)


def _segment(value: str) -> str:
    cleaned = _UNSAFE.sub("_", value or "").strip(".") or "unknown"
    return cleaned[:128]


def run_prefix(dataset_id: str, user_id: str, eval_id: str) -> str:
    return "/".join(
        [config.EVAL_S3_PREFIX, _segment(dataset_id), _segment(user_id), _segment(eval_id)]
    ) + "/"


def answer_key(prefix: str, index: int) -> str:
    return f"{prefix}a/{index:06d}.json"


def result_key(prefix: str, index: int) -> str:
    return f"{prefix}r/{index:06d}.json"


def results_archive_key(prefix: str) -> str:
    return f"{prefix}results.json.gz"


def _metadata(metadata: Optional[Dict[str, str]]) -> Dict[str, str]:
    # S3 user metadata is ASCII only and small; anything else is dropped rather than failing a write.
    clean: Dict[str, str] = {}
    for name, value in (metadata or {}).items():
        text = str(value or "")
        if text.isascii() and len(text) <= 256:
            clean[_segment(name).lower()] = text
    return clean


def _put(key: str, body: bytes, *, content_type: str, if_absent: bool, metadata) -> bool:
    arguments: Dict[str, Any] = {
        "Bucket": config.EVAL_BUCKET,
        "Key": key,
        "Body": body,
        "ContentType": content_type,
        "Metadata": _metadata(metadata),
    }
    if if_absent:
        arguments["IfNoneMatch"] = "*"
    try:
        _s3().put_object(**arguments)
    except ClientError as error:
        if if_absent and error.response.get("Error", {}).get("Code") in _ALREADY_THERE:
            return False
        raise
    return True


async def put_json(key: str, value: Any, metadata: Optional[Dict[str, str]] = None) -> None:
    body = json.dumps(value, default=str).encode("utf-8")
    await asyncio.to_thread(
        _put, key, body, content_type="application/json", if_absent=False, metadata=metadata
    )


async def put_json_if_absent(
    key: str, value: Any, metadata: Optional[Dict[str, str]] = None
) -> bool:
    """Write once. False when the key already exists, so a redelivered message cannot overwrite (or
    double count) what an earlier delivery stored."""
    body = json.dumps(value, default=str).encode("utf-8")
    return await asyncio.to_thread(
        _put, key, body, content_type="application/json", if_absent=True, metadata=metadata
    )


async def put_gzip_json(key: str, value: Any, metadata: Optional[Dict[str, str]] = None) -> None:
    body = gzip.compress(json.dumps(value, default=str).encode("utf-8"))
    await asyncio.to_thread(
        _put, key, body, content_type="application/gzip", if_absent=False, metadata=metadata
    )


def _get(key: str) -> Optional[bytes]:
    try:
        return _s3().get_object(Bucket=config.EVAL_BUCKET, Key=key)["Body"].read()
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in _MISSING:
            return None
        raise


async def get_json(key: str) -> Optional[Any]:
    """The stored value, or None when the object does not exist. Other errors propagate: a read
    that fails must not look like 'nothing there'."""
    body = await asyncio.to_thread(_get, key)
    return None if body is None else json.loads(body)


async def get_gzip_json(key: str) -> Optional[Any]:
    body = await asyncio.to_thread(_get, key)
    return None if body is None else json.loads(gzip.decompress(body))


def _list(prefix: str) -> List[str]:
    keys: List[str] = []
    paginator = _s3().get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=config.EVAL_BUCKET, Prefix=prefix):
        keys.extend(item["Key"] for item in page.get("Contents", []))
    return keys


async def list_keys(prefix: str) -> List[str]:
    return await asyncio.to_thread(_list, prefix)
