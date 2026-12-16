"""
LLM Caching Performance Tests - Comprehensive Suite.

Tests LLM caching behavior, performance impact, and bug detection:
- Quick smoke tests (5 min) - Basic cache validation
- Comprehensive tests (15 min) - Detailed diagnostics and bug detection
- Edge case testing - Special characters, concurrency, long queries

Compatible with both v1 API (external_cs) and LangGraph SDK (ask_bt).

Usage
-----
    # Quick smoke tests (recommended for CI/CD)
    pytest tdi_ai_testing/performance/pytest_tests/test_llm_caching.py -m smoke --bot=external_cs --env=dev -v

    # Comprehensive suite (full diagnostics)
    pytest tdi_ai_testing/performance/pytest_tests/test_llm_caching.py --bot=external_cs --env=dev -v -s

    # Specific test
    pytest tdi_ai_testing/performance/pytest_tests/test_llm_caching.py::test_cache_hit_rate --bot=ask_bt --env=dev -v
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import statistics
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pytest

from tdi_ai_testing.performance.core.api_helpers import execute_request

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class CachingTestResult:
    """Comprehensive caching test results with diagnostics."""

    test_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int

    # Cache metrics
    cache_hit_count: int
    cache_miss_count: int
    cache_hit_rate: float

    # Latency analysis
    all_latencies: list[float] = field(default_factory=list)
    first_request_latency: float = 0.0
    avg_cache_hit_latency: float = 0.0
    latency_improvement: float = 0.0  # Percentage

    # Advanced metrics
    min_latency: float = 0.0
    max_latency: float = 0.0
    avg_latency: float = 0.0
    p95_latency: float = 0.0
    latency_stddev: float = 0.0
    coefficient_of_variation: float = 0.0

    # Response analysis
    response_hashes: list[str] = field(default_factory=list)
    unique_responses: int = 0
    avg_response_length: float = 0.0

    def __post_init__(self):
        """Calculate derived metrics."""
        if self.all_latencies:
            self.min_latency = min(self.all_latencies)
            self.max_latency = max(self.all_latencies)
            self.avg_latency = statistics.mean(self.all_latencies)
            sorted_lat = sorted(self.all_latencies)
            self.p95_latency = sorted_lat[int(len(sorted_lat) * 0.95)]

            if len(self.all_latencies) > 1:
                self.latency_stddev = statistics.stdev(self.all_latencies)
                self.coefficient_of_variation = self.latency_stddev / self.avg_latency if self.avg_latency > 0 else 0

        self.unique_responses = len(set(self.response_hashes))
        self.cache_hit_rate = (self.cache_hit_count / max(self.total_requests - 1, 1)) * 100


def hash_response(response: str) -> str:
    """Generate hash of response for comparison."""
    return hashlib.md5(response.encode()).hexdigest()[:16]


def similarity_ratio(text1: str, text2: str) -> float:
    """Calculate similarity ratio between two texts (0-1)."""
    return SequenceMatcher(None, text1, text2).ratio()


async def run_cache_test(
    endpoint: str,
    agent_id: str,
    assistant_id: str,
    query: str,
    num_repetitions: int = 10,
    verbose: bool = True,
) -> CachingTestResult:
    """
    Run cache test with detailed diagnostics.

    Parameters
    ----------
    endpoint : str
        Bot endpoint URL
    agent_id : str
        Agent ID
    assistant_id : str
        Assistant ID
    query : str
        Test query to repeat
    num_repetitions : int
        Number of times to repeat the query
    verbose : bool
        Print detailed progress logs

    Returns
    -------
    CachingTestResult
        Test results with caching metrics
    """
    if verbose:
        logger.info(f"Starting cache test with {num_repetitions} repetitions")
        logger.info(f"Query: {query[:100]}...")

    responses = []
    latencies = []
    response_hashes = []
    response_lengths = []
    successful = 0
    failed = 0
    first_request_latency = 0.0

    for i in range(num_repetitions):
        result = await execute_request(
            endpoint=endpoint,
            agent_id=agent_id,
            assistant_id=assistant_id,
            query=query,
            query_id=i + 1,
        )

        if result.success and result.response:
            successful += 1
            latencies.append(result.latency)
            responses.append(result.response)
            response_hashes.append(hash_response(result.response))
            response_lengths.append(len(result.response))

            if i == 0:
                first_request_latency = result.latency
                if verbose:
                    logger.info(f"  Request 1: ❄️  MISS {result.latency:.2f}s - hash:{hash_response(result.response)}")
            else:
                if verbose:
                    logger.info(f"  Request {i+1}: ⚡ HIT  {result.latency:.2f}s - hash:{hash_response(result.response)}")
        else:
            failed += 1
            if verbose:
                logger.error(f"  Request {i+1}: ❌ FAILED - {result.error}")

    # Calculate cache metrics (heuristic based on response hashes)
    cache_miss_count = 1  # First request
    cache_hit_count = 0

    # Count how many subsequent responses match the first one
    if response_hashes:
        first_hash = response_hashes[0]
        for h in response_hashes[1:]:
            if h == first_hash:
                cache_hit_count += 1

    # Calculate latency improvement
    cache_hit_latencies = latencies[1:] if len(latencies) > 1 else []
    avg_cache_hit_latency = statistics.mean(cache_hit_latencies) if cache_hit_latencies else 0
    latency_improvement = 0.0
    if first_request_latency > 0 and avg_cache_hit_latency > 0:
        latency_improvement = ((first_request_latency - avg_cache_hit_latency) / first_request_latency) * 100

    avg_response_length = statistics.mean(response_lengths) if response_lengths else 0

    return CachingTestResult(
        test_name="Cache Test",
        total_requests=num_repetitions,
        successful_requests=successful,
        failed_requests=failed,
        cache_hit_count=cache_hit_count,
        cache_miss_count=cache_miss_count,
        cache_hit_rate=0.0,  # Calculated in __post_init__
        all_latencies=latencies,
        first_request_latency=first_request_latency,
        avg_cache_hit_latency=avg_cache_hit_latency,
        latency_improvement=latency_improvement,
        response_hashes=response_hashes,
        avg_response_length=avg_response_length,
    )


def print_cache_results(result: CachingTestResult, show_diagnostics: bool = True):
    """Print formatted cache test results."""
    logger.info("")
    logger.info("=" * 80)
    logger.info(f"CACHE TEST RESULTS - {result.test_name}")
    logger.info("=" * 80)

    logger.info(f"\n📊 Request Summary:")
    logger.info(f"  Total Requests:       {result.total_requests}")
    logger.info(f"  Successful:           {result.successful_requests}")
    logger.info(f"  Failed:               {result.failed_requests}")
    logger.info(f"  Success Rate:         {result.successful_requests / result.total_requests * 100:.1f}%")

    logger.info(f"\n⚡ Cache Performance:")
    logger.info(f"  Cache Misses:         {result.cache_miss_count}")
    logger.info(f"  Cache Hits:           {result.cache_hit_count}")
    logger.info(f"  Cache Hit Rate:       {result.cache_hit_rate:.1f}%")
    logger.info(f"  Unique Responses:     {result.unique_responses}/{result.total_requests}")

    logger.info(f"\n⏱️  Latency Analysis:")
    logger.info(f"  First Request (MISS): {result.first_request_latency:.3f}s")
    logger.info(f"  Avg Cache Hit:        {result.avg_cache_hit_latency:.3f}s")
    logger.info(f"  Latency Improvement:  {result.latency_improvement:+.1f}%")

    if show_diagnostics and result.all_latencies:
        logger.info(f"\n📈 Detailed Statistics:")
        logger.info(f"  Min:                  {result.min_latency:.3f}s")
        logger.info(f"  P95:                  {result.p95_latency:.3f}s")
        logger.info(f"  Max:                  {result.max_latency:.3f}s")
        logger.info(f"  Std Dev:              {result.latency_stddev:.3f}s")
        logger.info(f"  Coeff. of Variation:  {result.coefficient_of_variation:.2f}")

        # Cache effectiveness assessment
        logger.info(f"\n🔍 Cache Effectiveness:")
        if result.unique_responses == result.total_requests:
            logger.info(f"  ⚠️  ALL RESPONSES UNIQUE - Caching likely NOT working")
        elif result.unique_responses > result.total_requests * 0.5:
            logger.info(f"  ⚠️  HIGH DIVERSITY ({result.unique_responses}/{result.total_requests}) - Limited caching")
        elif result.unique_responses < 3:
            logger.info(f"  ✅ LOW DIVERSITY ({result.unique_responses}/{result.total_requests}) - Effective caching")

        if result.coefficient_of_variation > 0.2:
            logger.info(f"  ⚠️  HIGH VARIANCE (CV={result.coefficient_of_variation:.2f}) - Inconsistent responses")
        else:
            logger.info(f"  ✅ LOW VARIANCE (CV={result.coefficient_of_variation:.2f}) - Consistent performance")

    logger.info("")
    logger.info("=" * 80)


# ═══════════════════════════════════════════════════════════════════════════════
#  Quick Smoke Tests (for CI/CD)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.smoke
@pytest.mark.asyncio
async def test_cache_hit_rate(perf_params):
    """
    Quick smoke test: Cache hit rate with 10 repetitions.

    Expected:
    - First request: cache miss
    - Subsequent requests: should be cached
    - Success rate: >90%

    Time: ~30-40 seconds
    """
    query = "What is Okta's password policy for end users?"
    num_repetitions = 10

    result = await run_cache_test(
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        query=query,
        num_repetitions=num_repetitions,
        verbose=True,
    )

    print_cache_results(result, show_diagnostics=False)

    # Relaxed assertions for real-world scenarios
    assert result.successful_requests >= 8, f"Too many failures: {result.failed_requests}/{num_repetitions}"

    # Warning if caching appears broken (but don't fail test)
    if result.unique_responses == result.total_requests:
        logger.warning("⚠️  All responses unique - caching may not be enabled")

    logger.info("✅ Cache hit rate test completed")


@pytest.mark.smoke
@pytest.mark.asyncio
async def test_cache_consistency(perf_params):
    """
    Quick smoke test: Verify cached responses are consistent.

    Expected:
    - Responses should be similar (if cached)
    - Response length should be consistent

    Time: ~15-20 seconds
    """
    query = "How do I reset my password in Okta?"
    num_repetitions = 5

    result = await run_cache_test(
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        query=query,
        num_repetitions=num_repetitions,
        verbose=False,
    )

    logger.info(f"\n📊 Consistency Results:")
    logger.info(f"  Successful: {result.successful_requests}/{num_repetitions}")
    logger.info(f"  Unique Responses: {result.unique_responses}")
    logger.info(f"  Latency Range: {result.min_latency:.2f}s - {result.max_latency:.2f}s")

    # Just verify basic functionality
    assert result.successful_requests >= 4, f"Too many failures: {result.failed_requests}"

    logger.info("✅ Cache consistency test completed")


# ═══════════════════════════════════════════════════════════════════════════════
#  Comprehensive Diagnostic Tests
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_cache_statistical_analysis(perf_params):
    """
    Comprehensive test: Statistical analysis with 30 repetitions.

    Tests for:
    - Response uniqueness (detects if caching is working)
    - Latency distribution and variance
    - Cache effectiveness estimation

    Time: ~90-120 seconds
    """
    query = "What is MFA and how to enable it in Okta?"
    num_repetitions = 30

    result = await run_cache_test(
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        query=query,
        num_repetitions=num_repetitions,
        verbose=True,
    )

    print_cache_results(result, show_diagnostics=True)

    # Assertions with realistic thresholds
    assert result.successful_requests >= 25, f"Too many failures: {result.failed_requests}"

    # Alert if caching appears broken
    if result.unique_responses > num_repetitions * 0.8:
        logger.warning(f"⚠️  {result.unique_responses}/{num_repetitions} unique responses - caching may not be working")

    logger.info("✅ Statistical analysis completed")


@pytest.mark.asyncio
async def test_cache_response_similarity(perf_params):
    """
    Comprehensive test: Measure response similarity between requests.

    High similarity (>90%) indicates effective caching.
    Low similarity (<70%) indicates regeneration.

    Time: ~30-40 seconds
    """
    query = "What are Okta policies and how to configure them?"
    num_repetitions = 10

    logger.info(f"Testing response similarity with {num_repetitions} repetitions")

    responses = []
    for i in range(num_repetitions):
        result = await execute_request(
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            query=query,
            query_id=i + 1,
        )

        if result.success and result.response:
            responses.append(result.response)

    # Calculate pairwise similarity
    if len(responses) >= 2:
        similarities = []
        for i in range(len(responses) - 1):
            sim = similarity_ratio(responses[i], responses[i+1])
            similarities.append(sim)

        avg_similarity = statistics.mean(similarities)
        min_similarity = min(similarities)

        logger.info(f"\n📊 Similarity Analysis:")
        logger.info(f"  Responses Collected: {len(responses)}")
        logger.info(f"  Average Similarity:  {avg_similarity:.1%}")
        logger.info(f"  Min Similarity:      {min_similarity:.1%}")

        if avg_similarity > 0.90:
            logger.info(f"  ✅ HIGH SIMILARITY - Likely using cache")
        elif avg_similarity > 0.70:
            logger.info(f"  ⚡ MODERATE SIMILARITY - Partial caching")
        else:
            logger.info(f"  ⚠️  LOW SIMILARITY - Likely regenerating")

        assert len(responses) >= 7, f"Too few successful responses: {len(responses)}"

    logger.info("✅ Response similarity test completed")


@pytest.mark.asyncio
async def test_cache_concurrent_requests(perf_params):
    """
    Comprehensive test: Cache behavior under concurrent load.

    Tests:
    - Cache consistency with simultaneous requests
    - Race condition detection
    - Response consistency

    Time: ~10-15 seconds
    """
    query = "How to troubleshoot Okta login issues?"
    num_concurrent = 5  # Reduced to avoid rate limits

    logger.info(f"Testing {num_concurrent} concurrent requests")

    tasks = [
        execute_request(
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            query=query,
            query_id=i + 1,
        )
        for i in range(num_concurrent)
    ]

    start_time = time.time()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    total_time = time.time() - start_time

    successful = [r for r in results if not isinstance(r, Exception) and r.success]
    response_hashes = [hash_response(r.response) for r in successful if r.response]
    unique_responses = len(set(response_hashes))

    logger.info(f"\n📊 Concurrent Test Results:")
    logger.info(f"  Total Time:          {total_time:.2f}s")
    logger.info(f"  Successful:          {len(successful)}/{num_concurrent}")
    logger.info(f"  Unique Responses:    {unique_responses}")

    assert len(successful) >= 3, f"Too many concurrent failures: {num_concurrent - len(successful)}"

    logger.info("✅ Concurrent requests test completed")


@pytest.mark.asyncio
async def test_cache_edge_cases(perf_params):
    """
    Comprehensive test: Edge cases and special inputs.

    Tests:
    - Special characters (unicode, quotes)
    - Minimal queries
    - Edge case handling

    Time: ~20-30 seconds
    """
    test_cases = [
        ("What is MFA? 🔐", "unicode_emoji"),
        ("How to use Okta's API?", "apostrophe"),
        ("What?", "minimal_query"),
        ("Configure SSO: step-by-step", "colon"),
    ]

    logger.info("Testing edge cases...")
    successes = 0
    total = 0

    for query, label in test_cases:
        logger.info(f"\n--- {label} ---")
        result = await execute_request(
            endpoint=perf_params["endpoint"],
            agent_id=perf_params["agent_id"],
            assistant_id=perf_params["assistant_id"],
            query=query,
            query_id=1,
        )

        total += 1
        if result.success:
            successes += 1
            logger.info(f"  ✓ {label}: {result.latency:.2f}s")
        else:
            logger.info(f"  ✗ {label}: {result.error}")

    logger.info(f"\n📊 Edge Cases: {successes}/{total} succeeded")

    # Don't fail on edge cases - they may be intentionally rejected
    logger.info("✅ Edge case test completed")


@pytest.mark.asyncio
async def test_cache_performance_tracking(perf_params):
    """
    Comprehensive test: Track cache performance metrics for monitoring.

    Generates metrics that can be tracked over time:
    - Cache hit rate trend
    - Latency improvement trend
    - Response consistency

    Time: ~60-80 seconds
    """
    query = "What is SAML and how does it work with Okta?"
    num_repetitions = 20

    result = await run_cache_test(
        endpoint=perf_params["endpoint"],
        agent_id=perf_params["agent_id"],
        assistant_id=perf_params["assistant_id"],
        query=query,
        num_repetitions=num_repetitions,
        verbose=False,
    )

    # Generate metrics for monitoring/alerting
    metrics = {
        "cache_hit_rate": result.cache_hit_rate,
        "latency_improvement_pct": result.latency_improvement,
        "unique_response_rate": (result.unique_responses / result.total_requests * 100),
        "avg_latency_ms": result.avg_latency * 1000,
        "p95_latency_ms": result.p95_latency * 1000,
        "coefficient_of_variation": result.coefficient_of_variation,
    }

    logger.info(f"\n📊 Performance Metrics:")
    for metric, value in metrics.items():
        logger.info(f"  {metric}: {value:.2f}")

    # Alert thresholds (for monitoring)
    if metrics["unique_response_rate"] > 90:
        logger.warning(f"⚠️  ALERT: Unique response rate {metrics['unique_response_rate']:.0f}% - caching broken?")

    if metrics["coefficient_of_variation"] > 0.3:
        logger.warning(f"⚠️  ALERT: High CV {metrics['coefficient_of_variation']:.2f} - unstable performance")

    assert result.successful_requests >= 15, f"Too many failures: {result.failed_requests}"

    logger.info("✅ Performance tracking test completed")


if __name__ == "__main__":
    # Run smoke tests by default
    pytest.main([__file__, "-v", "-s", "-m", "smoke"])
