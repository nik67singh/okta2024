#!/usr/bin/env python3
"""
Export LangSmith test run data to CSV or JSON.

Fetches runs from a LangSmith project (with optional name, date-range filters)
and writes structured output locally.  Results can also be uploaded to S3 using
the same helper used by upload_report_to_s3.

Usage::

    python -m tdi_ai_testing.tools.export_langsmith_results \\
        --project react-agent-testing \\
        --output-format csv \\
        --start-date 2026-01-01 \\
        --end-date 2026-01-31 \\
        --output reports/langsmith_export.csv

    # Upload to S3 as well
    python -m tdi_ai_testing.tools.export_langsmith_results \\
        --project react-agent-testing \\
        --output-format json \\
        --run-name my-eval-run \\
        --upload-s3 \\
        --s3-bucket my-reports-bucket \\
        --s3-prefix langsmith/exports
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from tdi_ai_testing.utils.report_publisher import upload_file_to_s3_with_result
from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# Resolve config/.env relative to the repo root (two levels up from tdi_ai_testing/tools/)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOT_ENV_PATH = _REPO_ROOT / "config" / ".env"

# Columns written to CSV (subset of run dict; extras ignored gracefully)
_CSV_COLUMNS = [
    "id",
    "name",
    "status",
    "start_time",
    "end_time",
    "error",
]


# ── LangSmith client factory ──────────────────────────────────────────────────


def _build_client(endpoint: Optional[str] = None, api_key: Optional[str] = None):
    """Create a ``langsmith.Client`` using env vars / config/.env for credentials."""
    try:
        from langsmith import Client
    except ImportError as exc:
        raise ImportError(
            "langsmith package is required. Run: pip install langsmith"
        ) from exc

    load_dotenv(dotenv_path=_DOT_ENV_PATH, override=False)

    SecretManagerHelper.load_secrets_to_env()

    # LANGSMITH_API_KEY is the authoritative key from AWS; sync it to LANGCHAIN_API_KEY
    # because the SDK 0.7.x reads LANGCHAIN_API_KEY (not LANGSMITH_API_KEY) for auth.
    if os.getenv("LANGSMITH_API_KEY"):
        os.environ["LANGCHAIN_API_KEY"] = os.environ["LANGSMITH_API_KEY"]

    # Explicitly resolve credentials after secrets load so we don't rely on the SDK
    # to pick the right env var at init time.  CLI args take precedence over env.
    final_api_key = api_key or os.getenv("LANGCHAIN_API_KEY")
    final_endpoint = endpoint or os.getenv("LANGCHAIN_ENDPOINT") or os.getenv("LANGSMITH_ENDPOINT")

    kwargs: Dict[str, Any] = {}
    if final_api_key:
        kwargs["api_key"] = final_api_key
    if final_endpoint:
        kwargs["api_url"] = final_endpoint

    logger.info(
        "LangSmith api_url → %s  api_key → %s",
        kwargs.get("api_url", "(SDK default)"),
        "SET" if kwargs.get("api_key") else "NOT SET",
    )

    return Client(**kwargs)


_PAGE_SIZE = 100  # hard server-side cap on self-hosted LangSmith


def _fetch_runs(
    client,
    project: str,
    filter_query: Optional[str],
    limit: int,
    start_time: Optional[datetime],
    end_time: Optional[datetime],
) -> List[Dict[str, Any]]:
    """Fetch runs from LangSmith with time-based cursor pagination.

    The self-hosted LangSmith server caps each request at 100 runs.  Runs are
    returned newest-first, so after each full page we use the oldest run's
    ``start_time`` as the next ``end_time`` cursor and repeat until a partial
    page is returned (meaning we have caught up).  Duplicate IDs that can occur
    when runs share the same boundary timestamp are dropped.
    """
    all_runs: List[Dict[str, Any]] = []
    seen_ids: set = set()
    cursor_end_time = end_time
    total_limit = limit  # caller-supplied ceiling; 0 / None means unlimited

    while True:
        kwargs: Dict[str, Any] = {"project_name": project, "limit": _PAGE_SIZE}
        if filter_query:
            kwargs["filter"] = filter_query
        if start_time:
            kwargs["start_time"] = start_time
        if cursor_end_time:
            kwargs["end_time"] = cursor_end_time

        batch_raw = list(client.list_runs(**kwargs))
        for run in batch_raw:
            run_id = str(getattr(run, "id", ""))
            if run_id not in seen_ids:
                seen_ids.add(run_id)
                all_runs.append(_serialize_run(run))
                if total_limit and len(all_runs) >= total_limit:
                    logger.info("Reached caller limit of %d runs.", total_limit)
                    return all_runs

        if len(batch_raw) < _PAGE_SIZE:
            # Partial page — no more runs in this window.
            break

        # Advance cursor: oldest run in the page (last item, newest-first order).
        oldest_start = getattr(batch_raw[-1], "start_time", None)
        if oldest_start is None:
            break
        # Ensure the cursor has timezone info so comparisons work.
        if oldest_start.tzinfo is None:
            oldest_start = oldest_start.replace(tzinfo=timezone.utc)
        if start_time and oldest_start <= start_time:
            break
        if cursor_end_time and oldest_start >= cursor_end_time:
            break  # no forward progress — safety exit
        cursor_end_time = oldest_start
        logger.info("Paginating: %d runs so far, cursor → %s", len(all_runs), cursor_end_time)

    return all_runs


def _serialize_run(run: Any) -> Dict[str, Any]:
    """Convert a LangSmith ``Run`` object to a plain dict."""
    if hasattr(run, "model_dump"):
        return run.model_dump()
    if hasattr(run, "dict"):
        return run.dict()
    return {
        "id": str(getattr(run, "id", "")),
        "name": getattr(run, "name", ""),
        "status": getattr(run, "status", ""),
        "start_time": str(getattr(run, "start_time", "")),
        "end_time": str(getattr(run, "end_time", "")),
        "inputs": getattr(run, "inputs", {}),
        "outputs": getattr(run, "outputs", {}),
        "error": getattr(run, "error", None),
    }


# ── Helpers ───────────────────────────────────────────────────────────────────


def _parse_date(value: str, end_of_day: bool = False) -> datetime:
    """Parse ``YYYY-MM-DD`` or ``YYYY-MM-DDTHH:MM:SSZ`` to a UTC datetime.

    When a full datetime is supplied, ``end_of_day`` is ignored.
    Raises ``ValueError`` on bad input.
    """
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    try:
        d = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"Invalid date '{value}'. Expected YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ.")
    if end_of_day:
        return d.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
    return d.replace(tzinfo=timezone.utc)


def _build_filter_query(run_name: Optional[str]) -> Optional[str]:
    """Build a LangSmith filter expression from CLI args."""
    if run_name:
        return f'eq(name, "{run_name}")'
    return None


def _runs_to_csv(runs: List[Dict[str, Any]]) -> str:
    """Serialize a list of run dicts to a CSV string."""
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=_CSV_COLUMNS,
        extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    for run in runs:
        writer.writerow({col: run.get(col, "") for col in _CSV_COLUMNS})
    return buf.getvalue()


def _runs_to_json(
    runs: List[Dict[str, Any]],
    project: str,
    run_name: Optional[str],
    start_date: Optional[str],
    end_date: Optional[str],
) -> str:
    """Serialize run list to a JSON string with metadata wrapper."""
    export = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "project": project,
        "filters": {
            "run_name": run_name,
            "start_date": start_date,
            "end_date": end_date,
        },
        "run_count": len(runs),
        "runs": runs,
    }
    return json.dumps(export, indent=2, default=str)


def _runs_to_jsonl(runs: List[Dict[str, Any]]) -> str:
    """Serialize run list to JSONL — one JSON object per line, no wrapper."""
    return "\n".join(json.dumps(run, default=str) for run in runs)


def _write_output(content: str, output_path: Path) -> bool:
    """Write content to *output_path*, creating parent directories as needed."""
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
        logger.info("Output written → %s", output_path)
        return True
    except OSError as exc:
        logger.error("Failed to write output file '%s': %s", output_path, exc)
        return False


def _upload_to_s3(local_path: str, bucket: str, prefix: Optional[str]) -> bool:
    """Upload *local_path* to S3 using the shared upload helper."""
    try:
        result = upload_file_to_s3_with_result(
            file_path=local_path,
            category="langsmith-export",
            bucket_name=bucket,
            prefix=prefix,
        )
        if result.get("success"):
            logger.info("Uploaded to S3 → s3://%s/%s", bucket, result.get("object_key", ""))
            return True
        logger.error("S3 upload failed: %s", result)
        return False
    except Exception as exc:
        logger.error("S3 upload error: %s", exc)
        return False


# ── CLI ───────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export LangSmith run data to CSV or JSON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # Core filter args
    parser.add_argument(
        "--project",
        required=True,
        help="LangSmith project name to export from.",
    )
    parser.add_argument(
        "--run-name",
        dest="run_name",
        default=None,
        help="Exact run name to filter on (LangSmith eq(name, ...) filter).",
    )
    parser.add_argument(
        "--start-date",
        dest="start_date",
        default=None,
        metavar="YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ",
        help="Include runs that started on or after this date/datetime (UTC).",
    )
    parser.add_argument(
        "--end-date",
        dest="end_date",
        default=None,
        metavar="YYYY-MM-DD",
        help="Include runs that started on or before this date (UTC).",
    )
    parser.add_argument(
        "--output-format",
        dest="output_format",
        choices=["csv", "json", "jsonl"],
        default="json",
        help="Output format (default: json).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Local output file path.  Defaults to langsmith_export.<format>.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum total runs to fetch (default: 0 = unlimited). Fetches in pages of 100 regardless.",
    )

    # LangSmith credential overrides (optional; fall back to env vars / config/.env)
    parser.add_argument("--langsmith-endpoint", dest="langsmith_endpoint", default=None)
    parser.add_argument("--langsmith-api-key", dest="langsmith_api_key", default=None)

    # S3 upload
    parser.add_argument(
        "--upload-s3",
        dest="upload_s3",
        action="store_true",
        help="Upload the output file to S3 after writing.",
    )
    parser.add_argument(
        "--s3-bucket",
        dest="s3_bucket",
        default=None,
        help="S3 bucket name (required with --upload-s3).",
    )
    parser.add_argument(
        "--s3-prefix",
        dest="s3_prefix",
        default=None,
        help="S3 key prefix/folder for the upload.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    if args.upload_s3 and not args.s3_bucket:
        print("ERROR: --s3-bucket is required when --upload-s3 is set.", file=sys.stderr)
        return 2

    # ── Resolve output path ────────────────────────────────────────────────
    output_path = Path(args.output or f"langsmith_export.{args.output_format}")

    # ── Parse date filters ─────────────────────────────────────────────────
    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None
    try:
        if args.start_date:
            start_dt = _parse_date(args.start_date)
        if args.end_date:
            end_dt = _parse_date(args.end_date, end_of_day=True)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    # ── Build LangSmith client ─────────────────────────────────────────────
    client = _build_client(
        endpoint=args.langsmith_endpoint,
        api_key=args.langsmith_api_key,
    )

    # ── Fetch runs ─────────────────────────────────────────────────────────
    filter_query = _build_filter_query(args.run_name)
    logger.info(
        "Fetching runs — project: %s  filter: %s  start: %s  end: %s  limit: %d",
        args.project,
        filter_query or "(none)",
        start_dt,
        end_dt,
        args.limit,
    )

    runs = _fetch_runs(
        client,
        project=args.project,
        filter_query=filter_query,
        limit=args.limit,
        start_time=start_dt,
        end_time=end_dt,
    )

    logger.info("Retrieved %d run(s)", len(runs))

    # ── Serialise ──────────────────────────────────────────────────────────
    if args.output_format == "csv":
        content = _runs_to_csv(runs)
    elif args.output_format == "jsonl":
        content = _runs_to_jsonl(runs)
    else:
        content = _runs_to_json(runs, args.project, args.run_name, args.start_date, args.end_date)

    # ── Write local file ───────────────────────────────────────────────────
    if not _write_output(content, output_path):
        return 1

    # ── Optional S3 upload ─────────────────────────────────────────────────
    if args.upload_s3:
        if not _upload_to_s3(str(output_path), args.s3_bucket, args.s3_prefix):
            return 1

    result = {
        "success": True,
        "run_count": len(runs),
        "output_format": args.output_format,
        "output_path": str(output_path),
        "project": args.project,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
