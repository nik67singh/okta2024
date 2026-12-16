"""
Report Publisher

Uploads generated reports to S3 and emits JSON sidecar payloads for
Splunk/Jira ingestion.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from tdi_ai_testing.aws.s3_helper import S3Helper

logger = logging.getLogger(__name__)


# S3 metadata key -> the environment variable GitHub Actions sets in every job.
# Recorded on each upload so the TDI DevProd portal can find the CI run and job
# that produced a report (and read that job's log for its failure analysis).
# Locally none are set, and none are recorded.
_GITHUB_METADATA = {
    "github_repository": "GITHUB_REPOSITORY",
    "github_run_id": "GITHUB_RUN_ID",
    "github_run_attempt": "GITHUB_RUN_ATTEMPT",
    "github_sha": "GITHUB_SHA",
    "github_job": "GITHUB_JOB",
}


def _github_metadata() -> Dict[str, str]:
    return {key: os.environ[var] for key, var in _GITHUB_METADATA.items() if os.environ.get(var)}


def _env_bool(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _to_abs(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else Path.cwd() / p


def _default_bucket() -> str:
    return os.getenv("REPORTS_S3_BUCKET", "tdi-ai-test-report-sample")


def _default_prefix() -> str:
    return os.getenv("REPORTS_S3_PREFIX", "test-reports").strip("/")


def _object_key_for(local_file: Path, category: str = "general") -> str:
    now = datetime.now(timezone.utc)
    date_part = now.strftime("%Y/%m/%d")
    run_part = now.strftime("%H%M%S%f")[:-3]
    return f"{_default_prefix()}/{category}/{date_part}/{run_part}/{local_file.name}"


def _resolve_upload_destination(
    local_file: Path,
    category: str,
    bucket_name: Optional[str] = None,
    prefix: Optional[str] = None,
    object_key: Optional[str] = None,
) -> tuple[str, str]:
    """Resolve target bucket/key with runtime overrides and safe defaults."""
    bucket = (bucket_name or _default_bucket()).strip()
    if not bucket:
        bucket = _default_bucket()

    if object_key:
        key = object_key.strip().lstrip("/")
    elif prefix:
        cleaned = prefix.strip().strip("/")
        key = f"{cleaned}/{local_file.name}" if cleaned else local_file.name
    else:
        key = _object_key_for(local_file, category=category)

    return bucket, key


def generate_access_url_placeholder(bucket_name: str, object_key: str) -> str:
    """
    Placeholder hook for future CloudFront/signed URL support.

    For now this returns a descriptive TODO string that can be surfaced in CI logs
    or Slack payloads, while URL signing is implemented later.
    """
    return (
        "TODO: generate CloudFront/signed access URL for "
        f"s3://{bucket_name}/{object_key}"
    )


def _guess_content_type(local_file: Path) -> Optional[str]:
    content_type, _ = mimetypes.guess_type(str(local_file))
    suffix = local_file.suffix.lower()

    if suffix == ".html":
        return "text/html; charset=utf-8"
    if suffix == ".json":
        return "application/json; charset=utf-8"
    if suffix in {".txt", ".log", ".csv"}:
        return f"{content_type or 'text/plain'}; charset=utf-8"
    return content_type


def _build_upload_extra_args(local_file: Path) -> Dict[str, Any]:
    extra_args: Dict[str, Any] = {}
    content_type = _guess_content_type(local_file)
    if content_type:
        extra_args["ContentType"] = content_type

    if local_file.suffix.lower() in {".html", ".json", ".txt", ".log", ".csv"}:
        extra_args["ContentDisposition"] = f'inline; filename="{local_file.name}"'

    return extra_args


def build_load_metrics_payload(results: Dict[str, Any], source: str = "load-test") -> Dict[str, Any]:
    """Create a Splunk/Jira-friendly metrics payload from TestRunner results."""
    lp = (results or {}).get("results", {}).get("load_performance", {})
    metrics = lp.get("metrics", {})
    session = (results or {}).get("test_session", {})

    return {
        "schema_version": "1.0",
        "source": source,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "session": {
            "start_time": session.get("start_time"),
            "duration_seconds": session.get("duration_seconds"),
            "agent_id": session.get("agent_id"),
            "dimensions_tested": session.get("dimensions_tested", []),
        },
        "load_performance": {
            "mode": lp.get("mode"),
            "total_requests": lp.get("total_requests", 0),
            "successful_requests": metrics.get("successful_requests", 0),
            "failed_requests": metrics.get("failed_requests", 0),
            "success_rate": metrics.get("success_rate", 0),
            "throughput": metrics.get("throughput", 0),
            "latency_seconds": {
                "min": metrics.get("min_latency", 0),
                "max": metrics.get("max_latency", 0),
                "mean": metrics.get("mean_latency", 0),
                "median": metrics.get("median_latency", 0),
                "p95": metrics.get("p95_latency", 0),
                "p99": metrics.get("p99_latency", 0),
                "stdev": metrics.get("stdev_latency", 0),
            },
            "resource_monitoring": lp.get("resource_monitoring", {}),
            "degradation_analysis": lp.get("degradation_analysis", {}),
        },
    }


def write_json_sidecar(report_path: str, payload: Dict[str, Any]) -> str:
    """Write <report>.json sidecar and return its absolute path."""
    report_abs = _to_abs(report_path)
    sidecar = report_abs.with_suffix(".json")
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    with open(sidecar, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    return str(sidecar)


def publish_named_json_report(
    file_name: str,
    payload: Dict[str, Any],
    category: str = "metrics",
    local_dir: str = "tdi_ai_testing/data/results",
    bucket_name: Optional[str] = None,
    prefix: Optional[str] = None,
    object_key: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    """
    Write and upload a JSON-only metrics artifact.

    Example file_name: ``concurrent_3_report.json``.
    """
    out_dir = _to_abs(local_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / file_name
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)

    json_key = upload_file_to_s3(
        str(json_path),
        category=category,
        bucket_name=bucket_name,
        prefix=prefix,
        object_key=object_key,
    )
    return {
        "json_path": str(json_path),
        "json_key": json_key,
    }


def upload_file_to_s3(
    file_path: str,
    category: str = "general",
    bucket_name: Optional[str] = None,
    prefix: Optional[str] = None,
    object_key: Optional[str] = None,
    metadata: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """
    Upload a local file to the configured report bucket.

    Returns the object key on success, otherwise None.
    """
    if not _env_bool("REPORTS_S3_UPLOAD", True):
        logger.info("REPORTS_S3_UPLOAD is disabled; skipping upload for %s", file_path)
        return None

    local_file = _to_abs(file_path)
    if not local_file.exists():
        logger.warning("Report file not found, skipping upload: %s", local_file)
        return None

    bucket, key = _resolve_upload_destination(
        local_file=local_file,
        category=category,
        bucket_name=bucket_name,
        prefix=prefix,
        object_key=object_key,
    )

    try:
        helper = S3Helper()
        merged_metadata = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "source": "tdi-sdet-ia",
            "category": category,
            **_github_metadata(),
        }
        if metadata:
            merged_metadata.update(metadata)
        ok = helper.upload_file(
            bucket_name=bucket,
            object_key=key,
            file_path=str(local_file),
            metadata=merged_metadata,
            extra_args=_build_upload_extra_args(local_file),
        )
    except Exception as exc:
        logger.warning("S3 upload skipped (credentials/profile unavailable): %s", exc)
        return None

    if ok:
        logger.info("Uploaded report to s3://%s/%s", bucket, key)
        return key

    logger.error("Failed to upload report file: %s", local_file)
    return None


def upload_file_to_s3_with_result(
    file_path: str,
    category: str = "general",
    bucket_name: Optional[str] = None,
    prefix: Optional[str] = None,
    object_key: Optional[str] = None,
    metadata: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Upload a file and return structured metadata for workflow integrations.
    """
    local_file = _to_abs(file_path)
    bucket, key = _resolve_upload_destination(
        local_file=local_file,
        category=category,
        bucket_name=bucket_name,
        prefix=prefix,
        object_key=object_key,
    )

    uploaded_key = upload_file_to_s3(
        file_path=str(local_file),
        category=category,
        bucket_name=bucket,
        object_key=key,
        metadata=metadata,
    )
    success = uploaded_key is not None

    return {
        "success": success,
        "local_path": str(local_file),
        "bucket": bucket if success else None,
        "object_key": uploaded_key,
        "s3_uri": f"s3://{bucket}/{uploaded_key}" if success and uploaded_key else None,
        "access_url_placeholder": (
            generate_access_url_placeholder(bucket, uploaded_key)
            if success and uploaded_key
            else None
        ),
    }


def publish_report_with_json(
    report_path: str,
    payload: Dict[str, Any],
    category: str = "general",
    bucket_name: Optional[str] = None,
    prefix: Optional[str] = None,
    object_key: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    """
    Write JSON sidecar and upload only the JSON to S3.
    The HTML report is kept local only.

    Returns uploaded object keys.
    """
    json_path = write_json_sidecar(report_path, payload)
    json_key = upload_file_to_s3(
        json_path,
        category=category,
        bucket_name=bucket_name,
        prefix=prefix,
        object_key=object_key,
    )
    return {
        "report_key": None,
        "json_key": json_key,
        "json_path": json_path,
    }


def build_pytest_metrics_payload(
    html_report_path: str,
    collected: int,
    passed: int,
    failed: int,
    skipped: int,
    exitstatus: int,
) -> Dict[str, Any]:
    """Create a summary payload for pytest HTML report uploads."""
    return {
        "schema_version": "1.0",
        "source": "pytest",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "html_report": str(_to_abs(html_report_path)),
        "summary": {
            "collected": collected,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "exitstatus": exitstatus,
        },
    }
