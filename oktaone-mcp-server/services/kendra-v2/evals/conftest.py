"""
Pytest configuration and shared fixtures for kendra-mcp-v2 eval suite.

All tests in this directory require a running kendra-mcp-v2 server and are
marked @pytest.mark.integration. Run with:
    pytest evals/ -m integration

Set MCP_SERVER_URL to override the default server address:
    MCP_SERVER_URL=http://localhost:8000/kendra/v2/mcp pytest evals/ -m integration
"""
# ---------------------------------------------------------------------------
# CI thresholds — enforced by _enforce_thresholds fixture after all tests run
# ---------------------------------------------------------------------------
THRESHOLDS = {
    "precision_at_k": 0.60,
    "recall_at_k": 0.65,
    "ndcg_at_k": 0.65,
    "mrr": 0.70,
    "chunk_coverage": 0.60,
}
import csv
import json
import os
import datetime
from pathlib import Path

import pytest

DATASETS_DIR = Path(__file__).parent / "datasets"
BASELINES_DIR = Path(__file__).parent / "baselines"

_DEFAULT_SERVER_URL = "http://localhost:8000/kendra/v2/mcp"


# ---------------------------------------------------------------------------
# Marker registration
# ---------------------------------------------------------------------------
def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "integration: marks tests that require live AWS infrastructure (deselect with -m 'not integration')",
    )


# ---------------------------------------------------------------------------
# Module-level session scores list (shared between fixture and sessionfinish hook)
# ---------------------------------------------------------------------------
_session_scores: list[dict] = []


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def golden_entries() -> list[dict]:
    """Load all golden dataset entries from datasets/golden/*.json."""
    entries = []
    golden_dir = DATASETS_DIR / "golden"
    for path in sorted(golden_dir.glob("*.json")):
        data = json.loads(path.read_text())
        if isinstance(data, list):
            entries.extend(data)
        else:
            entries.append(data)
    # Skip placeholder entries that still have REPLACE-WITH-REAL-BUCKET URIs
    return [
        e for e in entries
        if not any("REPLACE-WITH-REAL-BUCKET" in u for u in e.get("relevant_document_uris", []))
    ]


@pytest.fixture(scope="session")
def edge_cases() -> list[dict]:
    return json.loads((DATASETS_DIR / "edge_cases.json").read_text())


@pytest.fixture(scope="session")
def pipeline():
    """Call KendraAdvancedRAGQuery on the running MCP server via HTTP."""
    from fastmcp import Client

    server_url = os.environ.get("MCP_SERVER_URL", _DEFAULT_SERVER_URL)

    async def _call(source_name: str, query: str, usr_email: str) -> dict:
        try:
            async with Client(server_url) as client:
                result = await client.call_tool(
                    "KendraAdvancedRAGQuery",
                    {"source_name": source_name, "query": query, "usr_email": usr_email},
                )
                if result.is_error:
                    return {"error": str(result.content), "result": []}
                return result.data if result.data is not None else {}
        except Exception as exc:
            pytest.skip(f"MCP server not reachable at {server_url}: {exc}")

    return _call


@pytest.fixture(scope="session")
def eval_scores() -> list[dict]:
    """Session-scoped mutable list. Tests append per-entry metric dicts here."""
    return _session_scores


@pytest.fixture(scope="session")
def baselines_dir() -> Path:
    BASELINES_DIR.mkdir(parents=True, exist_ok=True)
    return BASELINES_DIR


@pytest.fixture(scope="session", autouse=True)
def _enforce_thresholds(eval_scores):
    """
    Threshold gate — runs in teardown, guaranteed after all tests complete.

    Using fixture teardown (yield) instead of a test function prevents the
    silent-skip bug where pytest could run the gate before parametrized tests
    populate eval_scores.
    """
    yield

    if not eval_scores:
        return

    aggregated = {
        k: sum(s[k] for s in eval_scores) / len(eval_scores)
        for k in THRESHOLDS
    }

    failures = [
        f"  {metric}: {aggregated[metric]:.3f} < threshold {threshold:.2f}"
        for metric, threshold in THRESHOLDS.items()
        if aggregated[metric] < threshold
    ]

    if failures:
        all_scores = "\n".join(f"  {k}: {v:.3f}" for k, v in aggregated.items())
        pytest.fail(
            f"Aggregate retrieval quality below CI thresholds ({len(eval_scores)} entries):\n"
            + "\n".join(failures)
            + f"\n\nFull aggregate scores:\n{all_scores}",
            pytrace=False,
        )


# ---------------------------------------------------------------------------
# Session finish — persist baseline
# ---------------------------------------------------------------------------
def pytest_sessionfinish(session, exitstatus):
    if not _session_scores:
        return

    _non_metric_keys = {"query", "source_name", "tags", "expected_uris", "received_uris"}
    metrics_keys = [k for k in _session_scores[0] if k not in _non_metric_keys]
    aggregated = {k: sum(s[k] for s in _session_scores) / len(_session_scores) for k in metrics_keys}

    baseline = {
        "date": datetime.date.today().isoformat(),
        "n_entries": len(_session_scores),
        "aggregate": aggregated,
        "per_entry": _session_scores,
    }

    out_path = BASELINES_DIR / f"{datetime.date.today().isoformat()}.json"
    BASELINES_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(baseline, indent=2))

    csv_path = BASELINES_DIR / f"{datetime.date.today().isoformat()}_uri_debug.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["source_name", "query", "expected_uris", "received_uris", "uri_match"])
        for s in _session_scores:
            expected = s.get("expected_uris", [])
            received = s.get("received_uris", [])
            match = any(e in r for e in expected for r in received)
            writer.writerow([
                s["source_name"],
                s["query"],
                " | ".join(expected),
                " | ".join(received),
                match,
            ])
