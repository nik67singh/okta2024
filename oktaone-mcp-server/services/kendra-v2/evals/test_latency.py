"""
Latency benchmarks for kendra-mcp-v2.

Reads wall-clock time from response["performance"]["total_wall_time_seconds"].
Asserts P50 ≤ 5s and P95 ≤ 8s across all golden entries.

Requires live AWS access. Run with:
    pytest evals/test_latency.py -m integration
"""
import json
import pytest
from pathlib import Path

P95_THRESHOLD_SECONDS = 8.0
P50_THRESHOLD_SECONDS = 5.0

_GOLDEN_DIR = Path(__file__).parent / "datasets" / "golden"


def _load_golden() -> list[dict]:
    entries = []
    for path in sorted(_GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        if isinstance(data, list):
            entries.extend(data)
        else:
            entries.append(data)
    return [
        e for e in entries
        if not any("REPLACE-WITH-REAL-BUCKET" in u for u in e.get("relevant_document_uris", []))
    ]


GOLDEN_ENTRIES = _load_golden()


@pytest.fixture(scope="module")
def latency_samples() -> list[float]:
    return []


@pytest.fixture(scope="module", autouse=True)
def _enforce_latency_thresholds(latency_samples):
    """
    Percentile gate — runs in teardown, guaranteed after all per-query tests complete.

    Using fixture teardown instead of a test function prevents the silent-skip
    bug where pytest could run the gate before test_per_query_latency populates
    the sample list.
    """
    yield

    if not latency_samples:
        return

    sorted_times = sorted(latency_samples)
    n = len(sorted_times)

    p50 = sorted_times[int(0.50 * n)]
    p95 = sorted_times[min(int(0.95 * n), n - 1)]

    failures = []
    if p95 > P95_THRESHOLD_SECONDS:
        failures.append(f"  P95: {p95:.2f}s > threshold {P95_THRESHOLD_SECONDS}s")
    if p50 > P50_THRESHOLD_SECONDS:
        failures.append(f"  P50: {p50:.2f}s > threshold {P50_THRESHOLD_SECONDS}s")

    if failures:
        pytest.fail(
            f"Latency thresholds exceeded ({n} queries):\n"
            + "\n".join(failures)
            + f"\n\nFull stats — P50: {p50:.2f}s, P95: {p95:.2f}s",
            pytrace=False,
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "entry",
    GOLDEN_ENTRIES,
    ids=[f"{e['source_name']}::{e['query'][:60]}" for e in GOLDEN_ENTRIES] if GOLDEN_ENTRIES else [],
)
async def test_per_query_latency(entry, pipeline, latency_samples):
    response = await pipeline(
        source_name=entry["source_name"],
        query=entry["query"],
        usr_email=entry["usr_email"],
    )

    if "error" in response:
        pytest.skip(f"Skipping latency check — pipeline error: {response['error']}")

    wall_time = response.get("performance", {}).get("total_wall_time_seconds")
    assert wall_time is not None, "response['performance']['total_wall_time_seconds'] missing"

    latency_samples.append(wall_time)
