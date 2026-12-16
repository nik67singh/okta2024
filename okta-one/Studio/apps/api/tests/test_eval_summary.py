"""Unit tests for GET /api/eval/summary (eval_routes.eval_summary), BTGAI-2074.

Step 2 of this endpoint used to await one LangSmith /sessions call per dataset
sequentially — the same anti-pattern eval_list_datasets's docstring already
diagnosed as "the dominant latency in landing on the eval tabs," just missed
here. These tests verify the gathered version fetches all datasets concurrently
(not sequentially) and preserves the original per-call try/except semantics —
a failed fetch for one dataset degrades to no sessions from that dataset rather
than failing the whole response.
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import eval_routes


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else []
    resp.raise_for_status = MagicMock()
    return resp


def _mock_client(get_side_effect):
    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.get = AsyncMock(side_effect=get_side_effect)
    return client


def _datasets_page(datasets):
    """One /datasets page response, then an empty page to end pagination."""
    return [_mock_response(json_data=datasets), _mock_response(json_data=[])]


@pytest.mark.asyncio
async def test_fetches_per_dataset_sessions_concurrently_not_sequentially():
    datasets = [{"id": f"ds-{i}", "example_count": 1} for i in range(5)]
    in_flight = 0
    max_in_flight = 0

    async def sessions_response(*args, **kwargs):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return _mock_response(json_data=[])

    calls = iter(_datasets_page(datasets))

    async def get(url, headers=None, params=None):
        if "/datasets" in url:
            return next(calls)
        if "/sessions" in url:
            return await sessions_response()
        raise AssertionError(f"unexpected URL: {url}")

    client = _mock_client(get)

    with patch("eval_routes.LANGCHAIN_API_KEY", "test-key"), \
         patch("eval_routes.LANGSMITH_ENDPOINT", "https://example.test"), \
         patch("eval_routes.httpx.AsyncClient", return_value=client):
        await eval_routes.eval_summary()

    # All 5 datasets' /sessions calls should have been in flight together at some
    # point — a sequential await-per-dataset loop would never exceed 1.
    assert max_in_flight > 1, (
        f"expected concurrent /sessions calls, but only {max_in_flight} was ever "
        "in flight at once — this is the sequential anti-pattern, not the fix"
    )


@pytest.mark.asyncio
async def test_caps_concurrent_sessions_fetches_at_ten():
    """Unbounded fan-out across N datasets can exceed httpx's default connection
    pool and risks LangSmith-side rate limiting at real dataset counts (140+ in
    production) — the fetch loop must stay bounded even as N grows."""
    datasets = [{"id": f"ds-{i}", "example_count": 1} for i in range(25)]
    in_flight = 0
    max_in_flight = 0

    async def sessions_response(*args, **kwargs):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return _mock_response(json_data=[])

    calls = iter(_datasets_page(datasets))

    async def get(url, headers=None, params=None):
        if "/datasets" in url:
            return next(calls)
        if "/sessions" in url:
            return await sessions_response()
        raise AssertionError(f"unexpected URL: {url}")

    client = _mock_client(get)

    with patch("eval_routes.LANGCHAIN_API_KEY", "test-key"), \
         patch("eval_routes.LANGSMITH_ENDPOINT", "https://example.test"), \
         patch("eval_routes.httpx.AsyncClient", return_value=client):
        await eval_routes.eval_summary()

    assert max_in_flight <= 10, (
        f"expected fan-out capped at 10 concurrent /sessions calls, but "
        f"{max_in_flight} were in flight at once across 25 datasets"
    )


@pytest.mark.asyncio
async def test_aggregates_sessions_from_every_dataset():
    datasets = [
        {"id": "ds-1", "example_count": 2},
        {"id": "ds-2", "example_count": 3},
    ]
    sessions_by_dataset = {
        "ds-1": [{"id": "sess-1", "name": "run-1", "start_time": "2026-09-01T00:00:00Z"}],
        "ds-2": [
            {"id": "sess-2", "name": "run-2", "start_time": "2026-09-02T00:00:00Z"},
            {"id": "sess-3", "name": "run-3", "start_time": "2026-09-03T00:00:00Z"},
        ],
    }
    calls = iter(_datasets_page(datasets))

    async def get(url, headers=None, params=None):
        if "/datasets" in url:
            return next(calls)
        if "/sessions" in url:
            return _mock_response(json_data=sessions_by_dataset[params["reference_dataset"]])
        raise AssertionError(f"unexpected URL: {url}")

    async def post(url, headers=None, json=None):
        # "find latest, compute accuracy" call — no runs, accuracy stays None.
        return _mock_response(json_data={"runs": []})

    client = _mock_client(get)
    client.post = AsyncMock(side_effect=post)

    with patch("eval_routes.LANGCHAIN_API_KEY", "test-key"), \
         patch("eval_routes.LANGSMITH_ENDPOINT", "https://example.test"), \
         patch("eval_routes.httpx.AsyncClient", return_value=client):
        result = await eval_routes.eval_summary()

    assert result["datasets_count"] == 2
    assert result["total_questions"] == 5
    assert result["experiments_count"] == 3
    # The most recent session by start_time is sess-3 (run-3).
    assert result["latest_experiment_name"] == "run-3"


@pytest.mark.asyncio
async def test_a_failed_dataset_fetch_contributes_no_sessions_not_a_500():
    datasets = [
        {"id": "ds-ok", "example_count": 1},
        {"id": "ds-fails", "example_count": 1},
    ]
    calls = iter(_datasets_page(datasets))

    async def get(url, headers=None, params=None):
        if "/datasets" in url:
            return next(calls)
        if "/sessions" in url:
            if params["reference_dataset"] == "ds-fails":
                raise RuntimeError("LangSmith is down")
            return _mock_response(
                json_data=[{"id": "sess-ok", "name": "run-ok", "start_time": "2026-09-01T00:00:00Z"}]
            )
        raise AssertionError(f"unexpected URL: {url}")

    async def post(url, headers=None, json=None):
        return _mock_response(json_data={"runs": []})

    client = _mock_client(get)
    client.post = AsyncMock(side_effect=post)

    with patch("eval_routes.LANGCHAIN_API_KEY", "test-key"), \
         patch("eval_routes.LANGSMITH_ENDPOINT", "https://example.test"), \
         patch("eval_routes.httpx.AsyncClient", return_value=client):
        result = await eval_routes.eval_summary()

    # The failing dataset contributes zero sessions; the healthy one still counts.
    assert result["experiments_count"] == 1
    assert result["latest_experiment_name"] == "run-ok"


@pytest.mark.asyncio
async def test_falls_back_to_zeros_when_langsmith_is_not_configured():
    with patch("eval_routes.LANGCHAIN_API_KEY", ""):
        result = await eval_routes.eval_summary()

    assert result == {
        "datasets_count": 0,
        "total_questions": 0,
        "experiments_count": 0,
        "latest_accuracy_pct": None,
        "latest_experiment_name": None,
    }


@pytest.mark.asyncio
async def test_no_datasets_with_examples_returns_zero_counts_without_error():
    datasets = [{"id": "ds-empty", "example_count": 0}]
    calls = iter(_datasets_page(datasets))

    async def get(url, headers=None, params=None):
        if "/datasets" in url:
            return next(calls)
        raise AssertionError("must not fetch sessions for a dataset with no examples")

    client = _mock_client(get)

    with patch("eval_routes.LANGCHAIN_API_KEY", "test-key"), \
         patch("eval_routes.LANGSMITH_ENDPOINT", "https://example.test"), \
         patch("eval_routes.httpx.AsyncClient", return_value=client):
        result = await eval_routes.eval_summary()

    assert result["datasets_count"] == 0
    assert result["experiments_count"] == 0
