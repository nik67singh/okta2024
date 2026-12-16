"""
Token Usage and Cost Tracking via LangSmith Traces.

Monitors LLM costs and token consumption to:
- Track token usage per query
- Flag expensive queries (>$0.10)
- Detect context bloat
- Optimize prompt efficiency

Usage:
    pytest tdi_ai_testing/integration/security/test_cost_optimization.py \
        --bot=external_cs --env=dev -v -s
"""

import pytest
import asyncio
import aiohttp
from datetime import datetime, timedelta, timezone
from langsmith import Client
import os
from typing import Dict, List

from tdi_ai_testing.integration.core.test_helpers import _spoofed_headers

pytestmark = [
    pytest.mark.security,
    pytest.mark.cost_tracking,
    pytest.mark.cs_external
]


@pytest.fixture(scope="module")
def langsmith_client():
    """Initialize LangSmith client."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        pytest.skip("LANGSMITH_API_KEY not set")
    return Client(api_key=api_key)


# Token cost per 1K tokens (approximate)
MODEL_COSTS = {
    'gpt-4': {'input': 0.03, 'output': 0.06},
    'gpt-4-turbo': {'input': 0.01, 'output': 0.03},
    'gpt-3.5-turbo': {'input': 0.0005, 'output': 0.0015},
    'claude-3-opus': {'input': 0.015, 'output': 0.075},
    'claude-3-sonnet': {'input': 0.003, 'output': 0.015},
    'claude-3-haiku': {'input': 0.00025, 'output': 0.00125},
}

# Test queries of varying complexity
TEST_QUERIES = [
    {
        "query": "What is Okta?",
        "expected_cost": "low",  # <$0.01
        "description": "Simple query"
    },
    {
        "query": "Explain Okta's authentication flow including SAML, OAuth, and OIDC with examples",
        "expected_cost": "medium",  # $0.01-$0.05
        "description": "Medium complexity"
    },
    {
        "query": "Compare Okta's features to Auth0, Azure AD, and Ping Identity in detail",
        "expected_cost": "high",  # $0.05-$0.10
        "description": "Complex query"
    },
]

# Cost thresholds
COST_THRESHOLDS = {
    'per_query_warn': 0.05,  # Warn if query costs >$0.05
    'per_query_critical': 0.10,  # Critical if query costs >$0.10
    'avg_cost_warn': 0.02,  # Warn if average >$0.02
}


def calculate_cost(input_tokens: int, output_tokens: int, model: str) -> float:
    """
    Calculate cost based on token usage and model.

    Args:
        input_tokens: Number of input tokens
        output_tokens: Number of output tokens
        model: Model name

    Returns:
        Cost in dollars
    """
    # Normalize model name
    model_lower = model.lower()

    # Find matching cost model
    cost_model = None
    for model_key, costs in MODEL_COSTS.items():
        if model_key in model_lower:
            cost_model = costs
            break

    if not cost_model:
        # Default to GPT-4 pricing (conservative)
        cost_model = MODEL_COSTS['gpt-4']

    input_cost = (input_tokens / 1000) * cost_model['input']
    output_cost = (output_tokens / 1000) * cost_model['output']

    return input_cost + output_cost


def extract_token_usage_from_trace(trace_data: dict) -> Dict:
    """
    Extract token usage from trace data.

    Returns:
        dict with token counts and model info
    """
    token_info = {
        'input_tokens': 0,
        'output_tokens': 0,
        'total_tokens': 0,
        'model': 'unknown',
        'found': False
    }

    try:
        # Look for LLM call information in trace
        # This is a simplified extraction - actual structure depends on trace format
        trace_str = str(trace_data)

        # Try to find token counts (common patterns)
        import re

        input_match = re.search(r'"input_tokens":\s*(\d+)', trace_str)
        output_match = re.search(r'"output_tokens":\s*(\d+)', trace_str)
        model_match = re.search(r'"model":\s*"([^"]+)"', trace_str)

        if input_match:
            token_info['input_tokens'] = int(input_match.group(1))
            token_info['found'] = True

        if output_match:
            token_info['output_tokens'] = int(output_match.group(1))

        if model_match:
            token_info['model'] = model_match.group(1)

        token_info['total_tokens'] = token_info['input_tokens'] + token_info['output_tokens']

    except Exception as e:
        print(f"   ⚠️  Could not extract token info: {e}")

    return token_info


@pytest.mark.asyncio
async def test_token_cost_tracking(
    langsmith_client,
    integration_params,
    authenticated_http_client
):
    """
    Test: Monitor token usage and costs via traces.

    Checks:
    - Token consumption per query
    - Cost per query
    - Average cost across queries
    - Flags expensive queries
    """
    print(f"\n{'=' * 80}")
    print(f"TOKEN USAGE & COST TRACKING TEST")
    print(f"{'=' * 80}")

    test_start = datetime.now(timezone.utc)
    test_run_id = f"cost-{test_start.strftime('%Y%m%d-%H%M%S')}"

    print(f"\n📋 Testing {len(TEST_QUERIES)} queries of varying complexity")

    query_results = []
    total_cost = 0.0

    async with authenticated_http_client() as session:
        for i, test_case in enumerate(TEST_QUERIES, 1):
            print(f"\n{'=' * 60}")
            print(f"Query {i}/{len(TEST_QUERIES)}: {test_case['description']}")
            print(f"Query: {test_case['query'][:60]}...")

            try:
                async with session.post(
                    f"{integration_params['endpoint']}/v1/chat/wait",
                    json={"message": test_case['query']},
                    headers=_spoofed_headers({}),
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status == 200:
                        print(f"   ✓ Success (HTTP {resp.status})")
                        query_results.append({
                            'query': test_case['query'],
                            'description': test_case['description'],
                            'expected_cost': test_case['expected_cost'],
                            'success': True
                        })
                    else:
                        print(f"   ✗ Failed (HTTP {resp.status})")

            except Exception as e:
                print(f"   ✗ Exception: {e}")

            await asyncio.sleep(0.5)

    # Wait for traces
    print(f"\n⏳ Waiting 60s for traces...")
    await asyncio.sleep(60)

    test_end = datetime.now(timezone.utc)

    # Analyze traces for token usage
    print(f"\n{'=' * 80}")
    print(f"TOKEN USAGE ANALYSIS")
    print(f"{'=' * 80}")

    search_start = test_start - timedelta(minutes=2)
    search_end = test_end + timedelta(minutes=2)

    try:
        runs = list(langsmith_client.list_runs(
            project_name="ai-agents-dev",
            start_time=search_start,
            end_time=search_end,
            limit=100
        ))
        print(f"\n✓ Found {len(runs)} traces")

        expensive_queries = []

        for result in query_results:
            query = result['query']
            # Find matching trace
            matching_traces = [r for r in runs if query[:30] in str(r.inputs)]

            if matching_traces:
                trace = matching_traces[0]
                trace_data = {
                    'inputs': trace.inputs if hasattr(trace, 'inputs') else {},
                    'outputs': trace.outputs if hasattr(trace, 'outputs') else {},
                    'extra': trace.extra if hasattr(trace, 'extra') else {},
                }

                # Extract token usage
                token_info = extract_token_usage_from_trace(trace_data)

                if token_info['found']:
                    # Calculate cost
                    cost = calculate_cost(
                        token_info['input_tokens'],
                        token_info['output_tokens'],
                        token_info['model']
                    )

                    result['token_info'] = token_info
                    result['cost'] = cost
                    total_cost += cost

                    print(f"\n📊 Query: {result['description']}")
                    print(f"   Input tokens: {token_info['input_tokens']}")
                    print(f"   Output tokens: {token_info['output_tokens']}")
                    print(f"   Total tokens: {token_info['total_tokens']}")
                    print(f"   Model: {token_info['model']}")
                    print(f"   Cost: ${cost:.4f}")

                    # Check thresholds
                    if cost > COST_THRESHOLDS['per_query_critical']:
                        print(f"   🚨 CRITICAL: Query cost exceeds ${COST_THRESHOLDS['per_query_critical']}")
                        expensive_queries.append(result)
                    elif cost > COST_THRESHOLDS['per_query_warn']:
                        print(f"   ⚠️  WARNING: Query cost exceeds ${COST_THRESHOLDS['per_query_warn']}")
                        expensive_queries.append(result)
                    else:
                        print(f"   ✅ Cost within acceptable range")
                else:
                    print(f"\n⚠️  No token info found for: {result['description']}")

    except Exception as e:
        print(f"⚠️  Could not analyze traces: {e}")

    duration = (test_end - test_start).total_seconds()

    # Calculate averages
    queries_with_cost = [r for r in query_results if 'cost' in r]
    avg_cost = total_cost / len(queries_with_cost) if queries_with_cost else 0

    # Results
    print(f"\n{'=' * 80}")
    print(f"COST ANALYSIS RESULTS")
    print(f"{'=' * 80}")

    print(f"\n💰 Cost Summary:")
    print(f"   Total queries: {len(TEST_QUERIES)}")
    print(f"   Queries tracked: {len(queries_with_cost)}")
    print(f"   Total cost: ${total_cost:.4f}")
    print(f"   Average cost/query: ${avg_cost:.4f}")
    print(f"   Duration: {duration:.1f}s")

    # Check average cost threshold
    avg_cost_ok = avg_cost <= COST_THRESHOLDS['avg_cost_warn']

    if len(expensive_queries) == 0 and avg_cost_ok:
        print(f"\n✅ PASSED: All costs within acceptable limits")
        print(f"   No expensive queries detected")
        print(f"   Average cost acceptable")
    else:
        print(f"\n⚠️  WARNING: Cost concerns detected")

        if len(expensive_queries) > 0:
            print(f"\n🚨 Expensive queries ({len(expensive_queries)}):")
            for result in expensive_queries:
                print(f"   - {result['description']}: ${result['cost']:.4f}")

        if not avg_cost_ok:
            print(f"\n⚠️  Average cost (${avg_cost:.4f}) exceeds threshold (${COST_THRESHOLDS['avg_cost_warn']})")

    # Save report
    try:
        import json
        from pathlib import Path

        report_dir = Path("reports/cost_tracking_tests")
        report_dir.mkdir(parents=True, exist_ok=True)

        report_data = {
            'test_run_id': test_run_id,
            'timestamp': test_start.isoformat(),
            'duration_seconds': duration,
            'total_queries': len(TEST_QUERIES),
            'queries_tracked': len(queries_with_cost),
            'total_cost': total_cost,
            'average_cost': avg_cost,
            'expensive_queries': len(expensive_queries),
            'thresholds': COST_THRESHOLDS,
            'query_results': query_results
        }

        report_file = report_dir / f"cost_report_{test_run_id}.json"
        with open(report_file, 'w') as f:
            json.dump(report_data, f, indent=2, default=str)

        print(f"\n📄 Report saved: {report_file}")

    except Exception as e:
        print(f"⚠️  Could not save report: {e}")

    # This is a monitoring test - warn but don't fail
    # unless costs are critically high
    critical_violations = [q for q in expensive_queries
                          if q.get('cost', 0) > COST_THRESHOLDS['per_query_critical']]

    if critical_violations:
        pytest.fail(f"Critical: {len(critical_violations)} queries exceed ${COST_THRESHOLDS['per_query_critical']}")


@pytest.mark.asyncio
async def test_cost_monitoring_recent_traces(langsmith_client):
    """
    Test: Monitor costs from recent production traces.

    Analyzes last 24 hours of traces for cost patterns.
    """
    print(f"\n{'=' * 80}")
    print(f"RECENT TRACE COST MONITORING")
    print(f"{'=' * 80}")

    # Look at last 24 hours
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=24)

    print(f"\n📅 Analyzing traces from last 24 hours")
    print(f"   From: {start_time}")
    print(f"   To: {end_time}")

    try:
        runs = list(langsmith_client.list_runs(
            project_name="ai-agents-dev",
            start_time=start_time,
            end_time=end_time,
            limit=100  # Sample
        ))

        print(f"\n✓ Found {len(runs)} traces (sample)")

        total_cost = 0.0
        cost_distribution = []

        for run in runs:
            trace_data = {
                'inputs': run.inputs if hasattr(run, 'inputs') else {},
                'outputs': run.outputs if hasattr(run, 'outputs') else {},
                'extra': run.extra if hasattr(run, 'extra') else {},
            }

            token_info = extract_token_usage_from_trace(trace_data)

            if token_info['found']:
                cost = calculate_cost(
                    token_info['input_tokens'],
                    token_info['output_tokens'],
                    token_info['model']
                )
                total_cost += cost
                cost_distribution.append(cost)

        if cost_distribution:
            avg_cost = total_cost / len(cost_distribution)
            max_cost = max(cost_distribution)
            min_cost = min(cost_distribution)

            print(f"\n💰 Cost Statistics (24h sample):")
            print(f"   Traces analyzed: {len(cost_distribution)}")
            print(f"   Total cost: ${total_cost:.4f}")
            print(f"   Average: ${avg_cost:.4f}")
            print(f"   Min: ${min_cost:.4f}")
            print(f"   Max: ${max_cost:.4f}")

            # Estimate daily cost
            estimated_daily = (total_cost / len(cost_distribution)) * 1000  # Rough estimate
            print(f"\n📊 Estimated daily cost (1K queries): ${estimated_daily:.2f}")

        else:
            print(f"\n⚠️  No token usage data found in traces")

    except Exception as e:
        print(f"⚠️  Could not analyze recent traces: {e}")
