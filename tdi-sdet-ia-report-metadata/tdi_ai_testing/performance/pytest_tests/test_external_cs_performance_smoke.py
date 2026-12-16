"""
Performance smoke tests for External CS agent.

Quick validation tests to verify:
- Configuration is loaded correctly
- Endpoint is accessible
- Authentication works
- Basic response time is acceptable

Usage
-----
    pytest tdi_ai_testing/performance/pytest_tests/test_external_cs_performance_smoke.py \
           --bot=external_cs --env=dev -v -s
"""

import pytest
import aiohttp
import time


def test_external_cs_perf_config_loaded(bot_config, perf_endpoint):
    """Verify external_cs performance configuration is loaded."""

    if bot_config.bot_name != "external_cs":
        pytest.skip("Test only for external_cs")

    assert bot_config.bot_name == "external_cs"
    assert perf_endpoint
    assert perf_endpoint.startswith("https://")

    print(f"\n✅ Performance configuration loaded:")
    print(f"   Bot: {bot_config.bot_name}")
    print(f"   Endpoint: {perf_endpoint}")


@pytest.mark.asyncio
async def test_external_cs_response_time_smoke(
    authenticated_http_client,
    perf_endpoint,
    bot_config
):
    """Test basic response time for external_cs endpoint."""

    if bot_config.bot_name != "external_cs":
        pytest.skip("Test only for external_cs")

    start_time = time.time()

    async with authenticated_http_client() as session:
        async with session.post(
            f"{perf_endpoint}/v1/chat/wait",
            json={"message": "What is Okta?"},
            timeout=aiohttp.ClientTimeout(total=120)
        ) as resp:
            elapsed = time.time() - start_time

            assert resp.status == 200, f"Expected 200, got {resp.status}"
            body = await resp.json()

            assert "messages" in body, "Response should contain messages"

            print(f"\n✅ Response time smoke test:")
            print(f"   Status: {resp.status}")
            print(f"   Response time: {elapsed:.2f}s")
            print(f"   Messages received: {len(body.get('messages', []))}")

            # Smoke test threshold - should be under 30 seconds
            assert elapsed < 30, f"Response time {elapsed:.2f}s exceeds 30s threshold"


@pytest.mark.asyncio
async def test_external_cs_concurrent_requests_smoke(
    authenticated_http_client,
    perf_endpoint,
    bot_config
):
    """Test handling of concurrent requests (smoke test with 3 concurrent)."""

    if bot_config.bot_name != "external_cs":
        pytest.skip("Test only for external_cs")

    CONCURRENT_REQUESTS = 3

    async def make_request(session, idx):
        start = time.time()
        async with session.post(
            f"{perf_endpoint}/v1/chat/wait",
            json={"message": f"Test question {idx}"},
            timeout=aiohttp.ClientTimeout(total=120)
        ) as resp:
            elapsed = time.time() - start
            body = await resp.json() if resp.status == 200 else {}
            return {
                "index": idx,
                "status": resp.status,
                "elapsed": elapsed,
                "success": resp.status == 200
            }

    start_time = time.time()

    async with authenticated_http_client() as session:
        tasks = [
            make_request(session, i)
            for i in range(CONCURRENT_REQUESTS)
        ]
        results = await asyncio.gather(*tasks)

    total_elapsed = time.time() - start_time

    # Analyze results
    successful = sum(1 for r in results if r["success"])
    avg_response_time = sum(r["elapsed"] for r in results) / len(results)
    max_response_time = max(r["elapsed"] for r in results)

    print(f"\n✅ Concurrent requests smoke test:")
    print(f"   Concurrent requests: {CONCURRENT_REQUESTS}")
    print(f"   Successful: {successful}/{len(results)}")
    print(f"   Total time: {total_elapsed:.2f}s")
    print(f"   Avg response time: {avg_response_time:.2f}s")
    print(f"   Max response time: {max_response_time:.2f}s")

    # Smoke test assertions
    assert successful == CONCURRENT_REQUESTS, f"Only {successful}/{CONCURRENT_REQUESTS} succeeded"
    assert avg_response_time < 30, f"Avg response time {avg_response_time:.2f}s exceeds 30s"


@pytest.mark.asyncio
async def test_external_cs_session_performance(
    authenticated_http_client,
    perf_endpoint,
    bot_config
):
    """Test session continuity performance."""

    if bot_config.bot_name != "external_cs":
        pytest.skip("Test only for external_cs")

    async with authenticated_http_client() as session:
        # First message - creates session
        start1 = time.time()
        async with session.post(
            f"{perf_endpoint}/v1/chat/wait",
            json={"message": "My name is TestUser"}
        ) as resp:
            elapsed1 = time.time() - start1
            body1 = await resp.json()
            session_id = body1.get("session_id")

        # Second message - uses existing session (should be faster)
        start2 = time.time()
        async with session.post(
            f"{perf_endpoint}/v1/chat/wait",
            json={
                "message": "What is my name?",
                "session_id": session_id
            }
        ) as resp:
            elapsed2 = time.time() - start2
            body2 = await resp.json()

        print(f"\n✅ Session performance test:")
        print(f"   First message (new session): {elapsed1:.2f}s")
        print(f"   Second message (existing session): {elapsed2:.2f}s")
        print(f"   Session ID: {session_id}")

        # Both should complete in reasonable time
        assert elapsed1 < 30, f"First message took {elapsed1:.2f}s (>30s)"
        assert elapsed2 < 30, f"Second message took {elapsed2:.2f}s (>30s)"


# Import asyncio at the end to avoid issues with event loop
import asyncio
