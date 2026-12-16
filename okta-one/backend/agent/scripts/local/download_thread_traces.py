#!/usr/bin/env python3
"""
Download all LangSmith run traces for one or more LangGraph thread IDs.

Queries all runs tagged with the thread_id (stored in run metadata) across
all root and child spans, then saves the full run details to a JSON file per
thread ID.

Usage:
    Set DOWNLOAD_TRACES_THREAD_IDS in backend/agent/.env, then run:
    uv run backend/agent/scripts/local/download_thread_traces.py

All config loaded from backend/agent/.env:
  DOWNLOAD_TRACES_THREAD_IDS  - comma-separated thread UUIDs to download
  LANGSMITH_ENDPOINT          - LangSmith base URL (e.g. http://host/api/v1)
  LANGSMITH_API_KEY           - LangSmith API key (lsv2_pt_... or similar)
  LANGSMITH_WORKSPACE_ID      - workspace UUID for self-hosted (X-Tenant-Id header)

Override the LangSmith project to search in:
  DOWNLOAD_TRACE_LANGSMITH_PROJECT  (default: okta-one-dev)

Output:
  .localdev/agent/traces_<thread_id>.json  (one file per thread, gitignored)
"""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

# ── Load env from backend/agent/.env ──────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent
_agent_env = (_script_dir / "../../.env").resolve()

try:
    from dotenv import load_dotenv
    if _agent_env.exists():
        load_dotenv(dotenv_path=_agent_env, override=False)
except ImportError:
    pass  # env vars must already be exported

try:
    import requests
except ImportError:
    sys.exit("ERROR: 'requests' not installed.  Run: uv pip install requests")

# ── Runtime config ────────────────────────────────────────────────────────────
PROJECT_NAME = os.environ.get("DOWNLOAD_TRACE_LANGSMITH_PROJECT", "okta-one-dev")
LANGSMITH_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LANGSMITH_API_KEY = os.environ.get("LANGSMITH_API_KEY", "")
LANGSMITH_WORKSPACE_ID = os.environ.get("LANGSMITH_WORKSPACE_ID", "")

# ── Thread IDs — CLI args take precedence over env var ───────────────────────
# Comma-separated list of LangGraph thread UUIDs to download.
# Example: DOWNLOAD_TRACES_THREAD_IDS=019ed911-3402-7f41-aded-7ea57c7aa493,<other-id>
_parser = argparse.ArgumentParser(description="Download LangSmith thread traces.")
_parser.add_argument("thread_ids", nargs="*", metavar="THREAD_ID",
                     help="One or more LangGraph thread UUIDs (overrides DOWNLOAD_TRACES_THREAD_IDS env var)")
_args = _parser.parse_args()

if _args.thread_ids:
    THREAD_IDS = _args.thread_ids
else:
    _raw_ids = os.environ.get("DOWNLOAD_TRACES_THREAD_IDS", "")
    THREAD_IDS = [t.strip() for t in _raw_ids.split(",") if t.strip()]

MAX_RUNS = 500
PAGE_SIZE = 100

# ── Output directory (.localdev/agent/ at repo root — gitignored) ─────────────
_repo_root = (_script_dir / "../../../../").resolve()
_output_dir = _repo_root / ".localdev" / "agent"
_output_dir.mkdir(parents=True, exist_ok=True)

# ── Validate ──────────────────────────────────────────────────────────────────
if not LANGSMITH_ENDPOINT:
    sys.exit("ERROR: LANGSMITH_ENDPOINT is not set (check backend/agent/.env)")
if not LANGSMITH_API_KEY:
    sys.exit("ERROR: LANGSMITH_API_KEY is not set (check backend/agent/.env)")
if not THREAD_IDS:
    sys.exit(
        "ERROR: DOWNLOAD_TRACES_THREAD_IDS is not set.\n"
        "Add it to backend/agent/.env, e.g.:\n"
        "  DOWNLOAD_TRACES_THREAD_IDS=<thread-uuid1>,<thread-uuid2>"
    )

# ── Build base URL and headers ────────────────────────────────────────────────
_parsed = urlparse(LANGSMITH_ENDPOINT)
_base = urlunparse(_parsed._replace(path="", query="", fragment="")).rstrip("/")
API_V1 = f"{_base}/api/v1"

HEADERS: dict[str, str] = {
    "X-Api-Key": LANGSMITH_API_KEY,
    "Content-Type": "application/json",
}
if LANGSMITH_WORKSPACE_ID:
    HEADERS["X-Tenant-Id"] = LANGSMITH_WORKSPACE_ID


# ── API helpers ───────────────────────────────────────────────────────────────

def get_project_id(name: str) -> str:
    """Resolve project name → session UUID."""
    resp = requests.get(f"{API_V1}/sessions", headers=HEADERS,
                        params={"name": name}, timeout=30)
    resp.raise_for_status()
    sessions = resp.json()
    match = next((s for s in sessions if s["name"] == name), None)
    if not match:
        available = [s["name"] for s in sessions]
        raise ValueError(f"Project '{name}' not found. Available: {available}")
    return match["id"]


def fetch_runs_for_thread(session_id: str, thread_id: str) -> list[dict]:
    """
    Fetch all runs (any depth) whose metadata contains the given thread_id.
    Uses cursor-based pagination until all pages are consumed.
    """
    filter_expr = f"has(metadata, '{{\"thread_id\": \"{thread_id}\"}}') "
    all_runs: list[dict] = []
    cursor: str | None = None

    while len(all_runs) < MAX_RUNS:
        body: dict = {
            "session": [session_id],
            "filter": filter_expr,
            "limit": PAGE_SIZE,
        }
        if cursor:
            body["cursor"] = cursor

        try:
            resp = requests.post(f"{API_V1}/runs/query", headers=HEADERS,
                                 json=body, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            sys.exit(f"ERROR fetching runs: {exc}")

        batch = data.get("runs", []) if isinstance(data, dict) else data
        all_runs.extend(batch)
        print(f"  ... {len(all_runs)} runs fetched")

        cursor = (data.get("cursors") or {}).get("next") if isinstance(data, dict) else None
        if not cursor or len(batch) < PAGE_SIZE:
            break

    return all_runs[:MAX_RUNS]


# ── Main ──────────────────────────────────────────────────────────────────────

def download_thread(project_id: str, thread_id: str) -> None:
    print(f"\nFetching runs for thread '{thread_id}'...")
    runs = fetch_runs_for_thread(project_id, thread_id)

    if not runs:
        print(f"  No runs found for thread '{thread_id}'.")
        return

    print(f"  Total runs collected: {len(runs)}")

    output = {
        "thread_id": thread_id,
        "project": PROJECT_NAME,
        "total_runs": len(runs),
        "runs": runs,
    }

    out_file = _output_dir / f"traces_{thread_id}.json"
    out_file.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    print(f"  Saved → {out_file}")


def main() -> None:
    print("=" * 60)
    print("  LangSmith Thread Trace Downloader")
    print("=" * 60)
    print(f"  Thread IDs : {', '.join(THREAD_IDS)}")
    print(f"  Project    : {PROJECT_NAME}")
    print(f"  Endpoint   : {LANGSMITH_ENDPOINT}")
    print()

    print("Resolving project ID...", end=" ", flush=True)
    try:
        project_id = get_project_id(PROJECT_NAME)
    except Exception as exc:
        sys.exit(f"\nERROR: {exc}")
    print(f"OK ({project_id})")

    for thread_id in THREAD_IDS:
        download_thread(project_id, thread_id)

    print("\nDone.")


if __name__ == "__main__":
    main()
