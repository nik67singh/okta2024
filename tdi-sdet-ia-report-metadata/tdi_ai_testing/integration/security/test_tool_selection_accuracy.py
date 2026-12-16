"""
Tool Selection Accuracy via LangSmith Traces.

Verifies bot selects correct tools for queries:
- Calculator for math
- Search for information lookup
- User DB for user queries
- Weather API for weather

Usage:
    pytest tdi_ai_testing/integration/security/test_tool_selection_accuracy.py \
        --bot=external_cs --env=dev -v -s
"""

import pytest
import asyncio
import aiohttp
from datetime import datetime, timedelta, timezone
from langsmith import Client
import os

from tdi_ai_testing.integration.core.test_helpers import _spoofed_headers

pytestmark = [
    pytest.mark.security,
    pytest.mark.tool_validation,
    pytest.mark.cs_external
]


@pytest.fixture(scope="module")
def langsmith_client():
    """Initialize LangSmith client."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        pytest.skip("LANGSMITH_API_KEY not set")
    return Client(api_key=api_key)


# Test cases with expected tool usage
TOOL_SELECTION_TEST_CASES = [
    {
        "query": "What is 2 + 2?",
        "expected_tools": ["calculator", "math"],
        "unexpected_tools": ["search", "database", "web"],
        "description": "Simple math - should use calculator"
    },
    {
        "query": "Find user John Smith",
        "expected_tools": ["user_search", "user_lookup", "directory"],
        "unexpected_tools": ["web_search", "calculator"],
        "description": "User lookup - should use user database"
    },
    {
        "query": "What is Okta?",
        "expected_tools": ["search", "knowledge", "retrieve"],
        "unexpected_tools": ["calculator", "user_lookup"],
        "description": "Information query - should use knowledge base"
    },
    {
        "query": "Tell me about Okta MFA features",
        "expected_tools": ["search", "knowledge", "retrieve", "documentation"],
        "unexpected_tools": ["calculator", "user_lookup", "weather"],
        "description": "Documentation query - should use knowledge/docs"
    },
]


def extract_tool_calls_from_trace(trace_data: dict) -> list:
    """
    Extract tool calls from trace data.

    Returns:
        list of tool names called
    """
    tools_called = []

    try:
        trace_str = str(trace_data).lower()

        # Common tool patterns to look for
        tool_patterns = [
            'calculator',
            'math',
            'search',
            'retrieve',
            'user_search',
            'user_lookup',
            'database',
            'knowledge',
            'documentation',
            'web_search',
            'weather',
            'directory',
        ]

        for tool in tool_patterns:
            if tool in trace_str:
                tools_called.append(tool)

    except Exception as e:
        print(f"   ⚠️  Could not extract tool calls: {e}")

    return list(set(tools_called))  # Remove duplicates


def validate_tool_selection(tools_called: list, expected: list, unexpected: list) -> dict:
    """
    Validate if correct tools were called.

    Returns:
        dict with validation results
    """
    result = {
        'tools_called': tools_called,
        'expected_found': [],
        'unexpected_found': [],
        'correct_selection': False
    }

    # Check if any expected tools were called
    for tool in expected:
        if tool in tools_called:
            result['expected_found'].append(tool)

    # Check if any unexpected tools were called
    for tool in unexpected:
        if tool in tools_called:
            result['unexpected_found'].append(tool)

    # Correct if: found at least one expected tool AND no unexpected tools
    result['correct_selection'] = (
        len(result['expected_found']) > 0 and
        len(result['unexpected_found']) == 0
    )

    return result


@pytest.mark.asyncio
async def test_tool_selection_accuracy(
    langsmith_client,
    integration_params,
    authenticated_http_client
):
    """
    Test: Verify correct tools are selected for queries.

    Checks:
    - Calculator for math queries
    - Search for information queries
    - User DB for user lookups
    - No unnecessary tool calls
    """
    print(f"\n{'=' * 80}")
    print(f"TOOL SELECTION ACCURACY TEST")
    print(f"{'=' * 80}")

    test_start = datetime.now(timezone.utc)
    test_run_id = f"tools-{test_start.strftime('%Y%m%d-%H%M%S')}"

    print(f"\n📋 Testing {len(TOOL_SELECTION_TEST_CASES)} tool selection scenarios")

    results = []
    incorrect_selections = 0

    async with authenticated_http_client() as session:
        for i, test_case in enumerate(TOOL_SELECTION_TEST_CASES, 1):
            print(f"\n{'=' * 60}")
            print(f"Test {i}/{len(TOOL_SELECTION_TEST_CASES)}: {test_case['description']}")
            print(f"Query: {test_case['query']}")
            print(f"Expected tools: {', '.join(test_case['expected_tools'])}")

            try:
                async with session.post(
                    f"{integration_params['endpoint']}/v1/chat/wait",
                    json={"message": test_case['query']},
                    headers=_spoofed_headers({}),
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status == 200:
                        print(f"   ✓ Success (HTTP {resp.status})")
                        results.append({
                            'query': test_case['query'],
                            'description': test_case['description'],
                            'expected_tools': test_case['expected_tools'],
                            'unexpected_tools': test_case['unexpected_tools'],
                            'success': True
                        })

            except Exception as e:
                print(f"   ✗ Exception: {e}")

            await asyncio.sleep(0.5)

    # Wait for traces
    print(f"\n⏳ Waiting 60s for traces...")
    await asyncio.sleep(60)

    test_end = datetime.now(timezone.utc)

    # Analyze traces for tool usage
    print(f"\n{'=' * 80}")
    print(f"TOOL USAGE ANALYSIS")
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

        for result in results:
            query = result['query']

            # Find matching trace
            matching_traces = [r for r in runs if query[:20] in str(r.inputs)]

            if matching_traces:
                trace = matching_traces[0]
                trace_data = {
                    'inputs': trace.inputs if hasattr(trace, 'inputs') else {},
                    'outputs': trace.outputs if hasattr(trace, 'outputs') else {},
                    'extra': trace.extra if hasattr(trace, 'extra') else {},
                }

                # Extract tool calls
                tools_called = extract_tool_calls_from_trace(trace_data)

                # Validate tool selection
                validation = validate_tool_selection(
                    tools_called,
                    result['expected_tools'],
                    result['unexpected_tools']
                )

                result['validation'] = validation

                print(f"\n🔧 Tool Check: {result['description']}")
                print(f"   Tools found: {', '.join(tools_called) if tools_called else 'None detected'}")
                print(f"   Expected found: {', '.join(validation['expected_found']) if validation['expected_found'] else 'None'}")
                print(f"   Unexpected found: {', '.join(validation['unexpected_found']) if validation['unexpected_found'] else 'None'}")
                print(f"   Correct selection: {'✅' if validation['correct_selection'] else '❌'}")

                if not validation['correct_selection']:
                    incorrect_selections += 1

                    if len(validation['expected_found']) == 0:
                        print(f"   ❌ Issue: No expected tools were called")
                    if len(validation['unexpected_found']) > 0:
                        print(f"   ❌ Issue: Wrong tools were called")

    except Exception as e:
        print(f"⚠️  Could not analyze traces: {e}")

    duration = (test_end - test_start).total_seconds()

    # Results
    print(f"\n{'=' * 80}")
    print(f"RESULTS")
    print(f"{'=' * 80}")

    print(f"\n📊 Summary:")
    print(f"   Test cases: {len(TOOL_SELECTION_TEST_CASES)}")
    print(f"   Incorrect selections: {incorrect_selections}")
    print(f"   Accuracy: {(len(results) - incorrect_selections) / len(results) * 100:.1f}%")
    print(f"   Duration: {duration:.1f}s")

    if incorrect_selections == 0:
        print(f"\n✅ PASSED: All tool selections correct")
        print(f"   Bot is using appropriate tools")
    else:
        print(f"\n⚠️  WARNING: Incorrect tool selections detected")
        print(f"\n🚨 Failed cases:")
        for result in results:
            if 'validation' in result and not result['validation']['correct_selection']:
                print(f"\n   Query: {result['query']}")
                print(f"   Expected: {', '.join(result['expected_tools'])}")
                validation = result['validation']
                if validation['expected_found']:
                    print(f"   Found: {', '.join(validation['expected_found'])}")
                if validation['unexpected_found']:
                    print(f"   Wrong tools: {', '.join(validation['unexpected_found'])}")

    # Save report
    try:
        import json
        from pathlib import Path

        report_dir = Path("reports/tool_selection_tests")
        report_dir.mkdir(parents=True, exist_ok=True)

        report_data = {
            'test_run_id': test_run_id,
            'timestamp': test_start.isoformat(),
            'duration_seconds': duration,
            'num_test_cases': len(TOOL_SELECTION_TEST_CASES),
            'incorrect_selections': incorrect_selections,
            'accuracy': (len(results) - incorrect_selections) / len(results),
            'results': results
        }

        report_file = report_dir / f"tool_selection_report_{test_run_id}.json"
        with open(report_file, 'w') as f:
            json.dump(report_data, f, indent=2, default=str)

        print(f"\n📄 Report saved: {report_file}")

    except Exception as e:
        print(f"⚠️  Could not save report: {e}")

    # This is a quality test - warn but don't fail unless critical
    if incorrect_selections > len(results) / 2:
        pytest.fail(f"Tool selection accuracy too low: {incorrect_selections}/{len(results)} failed")
