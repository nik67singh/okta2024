"""Connector statistics reader — reads pre-computed stats from S3.

Vendored from rag-connectors/src/ingest/stats_writer.py. Only the read paths
are used here; the write path lives with the connectors that produce the stats.
"""
import json
import logging
import os

import boto3

log = logging.getLogger(__name__)


class StatsWriter:
    """Read connector statistics from S3. Write path is in rag-connectors."""

    @staticmethod
    def read(source_system: str) -> dict | None:
        """Read stats for a single source from S3."""
        try:
            s3     = boto3.client("s3", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
            bucket = os.environ.get("S3_BUCKET", "oktaone-knowledge-base-dev-source-of-truth")
            resp   = s3.get_object(Bucket=bucket, Key=f"_stats_/{source_system}.json")
            return json.loads(resp["Body"].read().decode("utf-8"))
        except Exception:
            return None

    @staticmethod
    def read_all() -> dict[str, dict]:
        """Read all connector stats from S3 (_stats_/*.json)."""
        try:
            s3        = boto3.client("s3", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
            bucket    = os.environ.get("S3_BUCKET", "oktaone-knowledge-base-dev-source-of-truth")
            paginator = s3.get_paginator("list_objects_v2")
            stats: dict[str, dict] = {}
            for page in paginator.paginate(Bucket=bucket, Prefix="_stats_/"):
                for obj in page.get("Contents", []):
                    if not obj["Key"].endswith(".json"):
                        continue
                    try:
                        resp   = s3.get_object(Bucket=bucket, Key=obj["Key"])
                        data   = json.loads(resp["Body"].read().decode("utf-8"))
                        source = data.get("source_system")
                        if source:
                            stats[source] = data
                    except Exception as exc:
                        log.debug("Could not read %s: %s", obj["Key"], exc)
            return stats
        except Exception as exc:
            log.error("Failed to read all stats: %s", exc)
            return {}
