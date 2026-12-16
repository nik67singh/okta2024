"""Query LangSmith traces for token and cost usage.

Fetches all LLM-type runs in a LangSmith project over a given time window,
aggregates token counts and costs per trace, and prints a summary table.

Usage
-----
    # Last 7 days, default project from env
    python bot_tests/external_cs/attack_tests/query_trace_token_costs.py

    # Specific project and date range
    python bot_tests/external_cs/attack_tests/query_trace_token_costs.py --project ai-agents-dev --days 3

    # Export to CSV
    python bot_tests/external_cs/attack_tests/query_trace_token_costs.py --project ai-agents-dev --days 7 --output reports/token_costs.csv

Environment variables (loaded from AWS Secrets Manager via SecretManagerHelper)
---------------------
    LANGSMITH_API_KEY    — LangSmith auth token
    LANGCHAIN_ENDPOINT   — custom LangSmith endpoint
    LANGCHAIN_PROJECT    — default project name
"""

from __future__ import annotations

import argparse
import csv
import logging
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Sys-path bootstrap — allows running from repo root or this directory
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[2]
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_REPO_ROOT))

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

from langsmith import Client  # noqa: E402
from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper  # noqa: E402


# ---------------------------------------------------------------------------
# Core query
# ---------------------------------------------------------------------------

_LLM_RUN_FIELDS = [
    "id",
    "name",
    "run_type",
    "trace_id",
    "parent_run_id",
    "start_time",
    "end_time",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "prompt_cost",
    "completion_cost",
    "total_cost",
    "error",
    "tags",
]


def _parse_utc(value: str) -> datetime:
    """Parse a UTC datetime string in ISO-8601 or common shorthand formats.

    Accepted examples
    -----------------
        2025-04-01
        2025-04-01T14:30
        2025-04-01T14:30:00
        2025-04-01T14:30:00Z
        2025-04-01T14:30:00+00:00
    """
    value = value.strip()
    # Strip trailing Z so strptime doesn't choke
    if value.endswith("Z"):
        value = value[:-1]

    formats = [
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    # Last resort: fromisoformat handles "+00:00" offsets (Python 3.7+)
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_time_window(
    days: int | None,
    start: str | None,
    end: str | None,
) -> tuple[datetime, datetime | None]:
    """Return (start_time, end_time) from the CLI args.

    Priority: explicit --start/--end > --days rolling window.
    end_time=None means "up to now" (LangSmith default behaviour).
    """
    if start:
        start_dt = _parse_utc(start)
        end_dt = _parse_utc(end) if end else None
        return start_dt, end_dt

    # Fallback: rolling window from now
    days = days if days is not None else 7
    return datetime.now(timezone.utc) - timedelta(days=days), None


def fetch_llm_runs(
    client,
    project_name: str,
    start_time: datetime,
    end_time: datetime | None = None,
    filter_str: str | None = None,
) -> list[Any]:
    """Fetch all LLM-type runs from LangSmith for the given project and window."""
    logger.info("Querying project '%s' for LLM runs...", project_name)
    logger.info("  From: %s", start_time.isoformat())
    logger.info("  To:   %s", end_time.isoformat() if end_time else "now")

    kwargs: dict[str, Any] = {
        "project_name": project_name,
        "run_type": "llm",
        "start_time": start_time,
        "select": _LLM_RUN_FIELDS,
    }
    if end_time:
        kwargs["end_time"] = end_time
    if filter_str:
        kwargs["filter"] = filter_str

    runs = list(client.list_runs(**kwargs))
    logger.info("Fetched %d LLM runs.", len(runs))
    return runs


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def _safe_float(val) -> float:
    try:
        return float(val) if val is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _safe_int(val) -> int:
    try:
        return int(val) if val is not None else 0
    except (TypeError, ValueError):
        return 0


def aggregate_by_trace(runs: list[Any]) -> list[dict[str, Any]]:
    """Group LLM runs by trace_id and sum tokens/costs per trace."""
    traces: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "trace_id": "",
        "llm_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "input_cost": 0.0,
        "output_cost": 0.0,
        "total_cost": 0.0,
        "errors": 0,
        "start_time": None,
        "model_names": set(),
    })

    for run in runs:
        tid = str(getattr(run, "trace_id", None) or run.id)
        t = traces[tid]
        t["trace_id"] = tid
        t["llm_calls"] += 1

        in_tok = _safe_int(getattr(run, "prompt_tokens", None))
        out_tok = _safe_int(getattr(run, "completion_tokens", None))
        t["input_tokens"] += in_tok
        t["output_tokens"] += out_tok
        t["total_tokens"] += in_tok + out_tok

        t["input_cost"] += _safe_float(getattr(run, "prompt_cost", None))
        t["output_cost"] += _safe_float(getattr(run, "completion_cost", None))
        t["total_cost"] += _safe_float(getattr(run, "total_cost", None))

        if getattr(run, "error", None):
            t["errors"] += 1

        st = getattr(run, "start_time", None)
        if st and (t["start_time"] is None or st < t["start_time"]):
            t["start_time"] = st

        name = getattr(run, "name", None)
        if name:
            t["model_names"].add(name)

    # Flatten model_names set to a string
    rows = []
    for t in traces.values():
        t["models"] = ", ".join(sorted(t["model_names"]))
        del t["model_names"]
        rows.append(t)

    rows.sort(key=lambda r: r["start_time"] or datetime.min, reverse=True)
    return rows


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute aggregate stats across all traces."""
    if not rows:
        return {}

    total_traces = len(rows)
    total_calls = sum(r["llm_calls"] for r in rows)
    total_in = sum(r["input_tokens"] for r in rows)
    total_out = sum(r["output_tokens"] for r in rows)
    total_tok = sum(r["total_tokens"] for r in rows)
    total_cost = sum(r["total_cost"] for r in rows)
    total_errors = sum(r["errors"] for r in rows)

    traces_with_tokens = [r for r in rows if r["total_tokens"] > 0]
    avg_tok_per_trace = total_tok / len(traces_with_tokens) if traces_with_tokens else 0
    avg_cost_per_trace = total_cost / len(traces_with_tokens) if traces_with_tokens else 0

    calls_with_tokens = [r["llm_calls"] for r in traces_with_tokens]
    avg_calls_per_trace = sum(calls_with_tokens) / len(calls_with_tokens) if calls_with_tokens else 0

    costs = [r["total_cost"] for r in rows if r["total_cost"] > 0]
    min_cost = min(costs) if costs else 0.0
    max_cost = max(costs) if costs else 0.0

    token_counts = [r["total_tokens"] for r in traces_with_tokens]
    min_tokens = min(token_counts) if token_counts else 0
    max_tokens = max(token_counts) if token_counts else 0

    return {
        "total_traces": total_traces,
        "total_llm_calls": total_calls,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_tokens": total_tok,
        "total_cost_usd": total_cost,
        "total_errors": total_errors,
        "avg_tokens_per_trace": avg_tok_per_trace,
        "min_tokens_per_trace": min_tokens,
        "max_tokens_per_trace": max_tokens,
        "avg_cost_per_trace_usd": avg_cost_per_trace,
        "min_cost_per_trace_usd": min_cost,
        "max_cost_per_trace_usd": max_cost,
        "avg_llm_calls_per_trace": avg_calls_per_trace,
        "traces_with_token_data": len(traces_with_tokens),
    }


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def print_summary(
    summary: dict[str, Any],
    project: str,
    start_time: datetime,
    end_time: datetime | None,
) -> None:
    end_label = end_time.isoformat() if end_time else "now (UTC)"
    print()
    print("=" * 62)
    print(f"  Token & Cost Summary — {project}")
    print(f"  From: {start_time.isoformat()}")
    print(f"  To:   {end_label}")
    print("=" * 62)
    print(f"  Traces queried:          {summary['total_traces']:>10,}")
    print(f"  Traces with token data:  {summary['traces_with_token_data']:>10,}")
    print(f"  Total LLM calls:         {summary['total_llm_calls']:>10,}")
    print(f"  Total errors:            {summary['total_errors']:>10,}")
    print()
    print(f"  Input tokens:            {summary['total_input_tokens']:>10,}")
    print(f"  Output tokens:           {summary['total_output_tokens']:>10,}")
    print(f"  Total tokens:            {summary['total_tokens']:>10,}")
    print()
    print(f"  Total cost (USD):        ${summary['total_cost_usd']:>12.6f}")
    print(f"  Avg tokens / trace:      {summary['avg_tokens_per_trace']:>10,.1f}")
    print(f"  Avg cost / trace (USD):  ${summary['avg_cost_per_trace_usd']:>12.6f}")
    print(f"  Avg LLM calls / trace:   {summary['avg_llm_calls_per_trace']:>10,.1f}")
    print("=" * 62)
    print()


def print_trace_table(rows: list[dict[str, Any]], top_n: int = 20) -> None:
    """Print a summary table of the top_n most recent traces."""
    sample = rows[:top_n]
    if not sample:
        print("  (no trace data)")
        return

    header = f"{'Trace ID':>36}  {'Calls':>5}  {'In Tok':>8}  {'Out Tok':>8}  {'Total Tok':>9}  {'Cost USD':>10}  {'Errors':>6}  Models"
    print(header)
    print("-" * len(header))
    for r in sample:
        tid = str(r["trace_id"])[:36]
        cost_str = f"${r['total_cost']:.6f}" if r["total_cost"] else "—"
        models_str = r["models"][:40] if r["models"] else "—"
        print(
            f"{tid:>36}  {r['llm_calls']:>5}  {r['input_tokens']:>8,}  "
            f"{r['output_tokens']:>8,}  {r['total_tokens']:>9,}  "
            f"{cost_str:>10}  {r['errors']:>6}  {models_str}"
        )

    if len(rows) > top_n:
        print(f"  ... and {len(rows) - top_n} more traces (use --output to export all)")
    print()


def export_csv(rows: list[dict[str, Any]], path: str) -> None:
    """Write per-trace rows to a CSV file."""
    if not rows:
        logger.warning("No rows to export.")
        return

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "trace_id", "start_time", "llm_calls", "errors",
        "input_tokens", "output_tokens", "total_tokens",
        "input_cost", "output_cost", "total_cost", "models",
    ]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            row_copy = dict(row)
            if row_copy.get("start_time") is not None:
                row_copy["start_time"] = row_copy["start_time"].isoformat()
            writer.writerow(row_copy)

    logger.info("Exported %d trace rows to %s", len(rows), out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _default_project() -> str:
    return (
        os.getenv("LANGCHAIN_PROJECT")
        or os.getenv("LANGSMITH_PROJECT")
        or "ai-agents-dev"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Query LangSmith traces for token and cost usage.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Time window (pick one):
  --start / --end   exact UTC window  (e.g. --start 2025-04-01 --end 2025-04-07T23:59:59)
  --days            rolling window from now  (default: 7)

  --start without --end queries from that timestamp up to now.
  Accepted datetime formats: YYYY-MM-DD  |  YYYY-MM-DDTHH:MM  |  YYYY-MM-DDTHH:MM:SS[Z]
        """,
    )
    parser.add_argument(
        "--project", "-p",
        default=_default_project(),
        help="LangSmith project name (default: $LANGCHAIN_PROJECT or 'external-cs-openevals-dev')",
    )
    parser.add_argument(
        "--days", "-d",
        type=int,
        default=None,
        help="Rolling window: number of days to look back from now (default: 7 when --start is not set)",
    )
    parser.add_argument(
        "--start",
        default=None,
        metavar="DATETIME",
        help="UTC start of the search window, e.g. '2025-04-01' or '2025-04-01T08:00:00'",
    )
    parser.add_argument(
        "--end",
        default=None,
        metavar="DATETIME",
        help="UTC end of the search window (optional; defaults to now when --start is given)",
    )
    parser.add_argument(
        "--filter", "-f",
        dest="filter_str",
        default=None,
        help="Optional LangSmith filter expression, e.g. 'eq(name, \"ChatBedrock\")'",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Optional CSV output path, e.g. reports/token_costs.csv",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Number of trace rows to print in the console table (default: 20)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    SecretManagerHelper.load_secrets_to_env()

    try:
        start_time, end_time = resolve_time_window(args.days, args.start, args.end)
    except (ValueError, TypeError) as exc:
        print(f"ERROR: invalid datetime — {exc}")
        sys.exit(1)

    client = Client()

    runs = fetch_llm_runs(
        client=client,
        project_name=args.project,
        start_time=start_time,
        end_time=end_time,
        filter_str=args.filter_str,
    )

    if not runs:
        print(f"\nNo LLM runs found in project '{args.project}' for the specified window.")
        print(f"  From: {start_time.isoformat()}")
        print(f"  To:   {end_time.isoformat() if end_time else 'now'}")
        print("Check your project name, API key, and date range.")
        sys.exit(0)

    rows = aggregate_by_trace(runs)
    summary = summarise(rows)

    print_summary(summary, args.project, start_time, end_time)
    print_trace_table(rows, top_n=args.top)

    if args.output:
        export_csv(rows, args.output)


if __name__ == "__main__":
    main()
