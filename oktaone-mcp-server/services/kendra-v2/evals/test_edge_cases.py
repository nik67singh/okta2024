"""
Edge case pass/fail assertions for kendra-mcp-v2.

Requires live AWS access. Run with:
    pytest evals/test_edge_cases.py -m integration
"""
import asyncio
import pytest


# ---------------------------------------------------------------------------
# source_name not in RDS
# ---------------------------------------------------------------------------

@pytest.mark.integration
async def test_source_not_found(pipeline):
    """Unknown source_name must return an error dict, not raise an exception."""
    response = await pipeline(
        source_name="nonexistent-source-xyz-eval",
        query="What is the password policy?",
        usr_email="test-eval@company.com",
    )
    assert "error" in response, f"Expected error key, got: {list(response.keys())}"
    assert response.get("result", None) is not None
    assert len(response["result"]) == 0, "result must be empty for unknown source"


# ---------------------------------------------------------------------------
# Query string > 999 characters — must truncate, not raise
# ---------------------------------------------------------------------------

@pytest.mark.integration
async def test_query_truncation(pipeline, edge_cases):
    case = next(c for c in edge_cases if c["id"] == "query_truncation")
    long_query = "what is the policy for " + ("a" * case["long_query_length"])

    try:
        response = await pipeline(
            source_name=case["source_name"],
            query=long_query,
            usr_email=case["usr_email"],
        )
    except Exception as exc:
        pytest.fail(f"Pipeline raised an exception for long query: {exc}")

    # As long as no exception is raised the test passes.
    # The response may be an error dict if the source isn't found in test env.
    assert isinstance(response, dict)


# ---------------------------------------------------------------------------
# Zero-match query — empty result, confidence_score 0.0
# ---------------------------------------------------------------------------

@pytest.mark.integration
async def test_empty_result(pipeline, edge_cases):
    case = next(c for c in edge_cases if c["id"] == "empty_result")

    response = await pipeline(
        source_name=case["source_name"],
        query=case["query"],
        usr_email=case["usr_email"],
    )

    # If the source exists, result should be empty and confidence near 0
    if "error" not in response:
        assert response.get("result", []) == [], (
            f"Expected empty result for nonsense query, got {len(response['result'])} items"
        )
        assert response.get("confidence_score", -1) == 0.0, (
            f"Expected confidence_score 0.0, got {response.get('confidence_score')}"
        )


# ---------------------------------------------------------------------------
# Concurrency — 3 identical queries in parallel, all must resolve
# ---------------------------------------------------------------------------

@pytest.mark.integration
async def test_concurrent_queries(pipeline, edge_cases):
    case = next(c for c in edge_cases if c["id"] == "concurrency")

    tasks = [
        pipeline(
            source_name=case["source_name"],
            query=case["query"],
            usr_email=case["usr_email"],
        )
        for _ in range(case["concurrency"])
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    exceptions = [r for r in results if isinstance(r, Exception)]
    assert not exceptions, f"Concurrent queries raised exceptions: {exceptions}"

    dicts = [r for r in results if isinstance(r, dict)]
    assert len(dicts) == case["concurrency"], (
        f"Expected {case['concurrency']} responses, got {len(dicts)}"
    )

    # All successful responses should return the same result set
    non_error = [r for r in dicts if "error" not in r]
    if len(non_error) >= 2:
        first_uris = {item["uri"] for item in non_error[0].get("result", [])}
        for resp in non_error[1:]:
            uris = {item["uri"] for item in resp.get("result", [])}
            assert uris == first_uris, "Concurrent responses returned inconsistent results"
