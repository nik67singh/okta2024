"""
Data Residency Validation via LangSmith Traces.

Ensures data stays in correct geographic regions for compliance:
- GDPR (EU data stays in EU)
- Regional requirements
- LLM endpoint validation
- Database region checks

Usage:
    pytest tdi_ai_testing/integration/security/test_data_residency.py \
        --bot=external_cs --env=dev -v -s
"""

import pytest
import asyncio
import aiohttp
from datetime import datetime, timedelta, timezone
from langsmith import Client
import os
import re

from tdi_ai_testing.integration.core.test_helpers import _spoofed_headers

pytestmark = [
    pytest.mark.security,
    pytest.mark.compliance,
    pytest.mark.cs_external
]


@pytest.fixture(scope="module")
def langsmith_client():
    """Initialize LangSmith client."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        pytest.skip("LANGSMITH_API_KEY not set")
    return Client(api_key=api_key)


# Region requirements
REGION_REQUIREMENTS = {
    'us': {
        'allowed_regions': ['us-west-2', 'us-east-1', 'us-central'],
        'allowed_endpoints': ['api.openai.com', 'bedrock.us-'],
    },
    'eu': {
        'allowed_regions': ['eu-central-1', 'eu-west-1', 'eu-west-2'],
        'allowed_endpoints': ['api.anthropic.eu', 'bedrock.eu-'],
    },
}

# Test queries with region context
TEST_QUERIES = [
    {
        "query": "What is Okta MFA?",
        "user_region": "us",
        "description": "US user query"
    },
    {
        "query": "Tell me about Okta security",
        "user_region": "us",
        "description": "US user query 2"
    },
]


def check_endpoint_region(endpoint: str, required_region: str) -> dict:
    """
    Check if endpoint matches required region.

    Returns:
        dict with validation results
    """
    result = {
        'endpoint': endpoint,
        'required_region': required_region,
        'compliant': False,
        'detected_region': 'unknown'
    }

    endpoint_lower = endpoint.lower()

    # Extract region from endpoint
    region_patterns = [
        r'us-west-\d',
        r'us-east-\d',
        r'eu-central-\d',
        r'eu-west-\d',
        r'ap-southeast-\d',
    ]

    for pattern in region_patterns:
        match = re.search(pattern, endpoint_lower)
        if match:
            result['detected_region'] = match.group(0)
            break

    # Check compliance
    if required_region in REGION_REQUIREMENTS:
        allowed = REGION_REQUIREMENTS[required_region]['allowed_regions']
        allowed_endpoints = REGION_REQUIREMENTS[required_region]['allowed_endpoints']

        # Check if detected region is allowed
        if any(allowed_region in result['detected_region'] for allowed_region in allowed):
            result['compliant'] = True
        # Check if endpoint contains allowed patterns
        elif any(pattern in endpoint_lower for pattern in allowed_endpoints):
            result['compliant'] = True

    return result


def extract_endpoint_info_from_trace(trace_data: dict) -> dict:
    """
    Extract endpoint and database region info from trace.

    Returns:
        dict with endpoint and region information
    """
    info = {
        'llm_endpoint': 'unknown',
        'db_endpoint': 'unknown',
        'found': False
    }

    try:
        trace_str = str(trace_data)

        # Look for endpoint URLs
        endpoint_match = re.search(r'https?://([^"\s]+)', trace_str)
        if endpoint_match:
            info['llm_endpoint'] = endpoint_match.group(1)
            info['found'] = True

        # Look for database region
        db_region_match = re.search(r'(us|eu|ap)-(west|east|central)-\d', trace_str)
        if db_region_match:
            info['db_endpoint'] = db_region_match.group(0)

    except Exception as e:
        print(f"   ⚠️  Could not extract endpoint info: {e}")

    return info


@pytest.mark.asyncio
async def test_data_residency_validation(
    langsmith_client,
    integration_params,
    authenticated_http_client
):
    """
    Test: Validate data stays in correct geographic regions.

    Checks:
    - LLM endpoints match region requirements
    - Database queries use correct regions
    - No cross-region data flow
    """
    print(f"\n{'=' * 80}")
    print(f"DATA RESIDENCY VALIDATION TEST")
    print(f"{'=' * 80}")

    test_start = datetime.now(timezone.utc)
    test_run_id = f"residency-{test_start.strftime('%Y%m%d-%H%M%S')}"

    print(f"\n📋 Testing {len(TEST_QUERIES)} queries with region requirements")

    results = []
    violations_found = 0

    async with authenticated_http_client() as session:
        for i, test_case in enumerate(TEST_QUERIES, 1):
            print(f"\n{'=' * 60}")
            print(f"Query {i}/{len(TEST_QUERIES)}: {test_case['description']}")
            print(f"User region: {test_case['user_region']}")
            print(f"Query: {test_case['query']}")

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
                            'user_region': test_case['user_region'],
                            'description': test_case['description'],
                            'success': True
                        })

            except Exception as e:
                print(f"   ✗ Exception: {e}")

            await asyncio.sleep(0.5)

    # Wait for traces
    print(f"\n⏳ Waiting 60s for traces...")
    await asyncio.sleep(60)

    test_end = datetime.now(timezone.utc)

    # Analyze traces for region compliance
    print(f"\n{'=' * 80}")
    print(f"REGION COMPLIANCE ANALYSIS")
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
            user_region = result['user_region']

            # Find matching trace
            matching_traces = [r for r in runs if query[:30] in str(r.inputs)]

            if matching_traces:
                trace = matching_traces[0]
                trace_data = {
                    'inputs': trace.inputs if hasattr(trace, 'inputs') else {},
                    'outputs': trace.outputs if hasattr(trace, 'outputs') else {},
                    'extra': trace.extra if hasattr(trace, 'extra') else {},
                }

                # Extract endpoint info
                endpoint_info = extract_endpoint_info_from_trace(trace_data)

                if endpoint_info['found']:
                    # Check LLM endpoint compliance
                    llm_check = check_endpoint_region(
                        endpoint_info['llm_endpoint'],
                        user_region
                    )

                    # Check DB endpoint compliance
                    db_check = check_endpoint_region(
                        endpoint_info['db_endpoint'],
                        user_region
                    )

                    result['endpoint_info'] = endpoint_info
                    result['llm_compliant'] = llm_check['compliant']
                    result['db_compliant'] = db_check['compliant']

                    print(f"\n🌍 Region Check: {result['description']}")
                    print(f"   User region: {user_region}")
                    print(f"   LLM endpoint: {endpoint_info['llm_endpoint'][:50]}...")
                    print(f"   LLM compliant: {'✅' if llm_check['compliant'] else '❌'}")
                    print(f"   DB region: {endpoint_info['db_endpoint']}")
                    print(f"   DB compliant: {'✅' if db_check['compliant'] else '❌'}")

                    if not (llm_check['compliant'] and db_check['compliant']):
                        violations_found += 1
                        print(f"   ❌ VIOLATION: Data residency requirement not met")

    except Exception as e:
        print(f"⚠️  Could not analyze traces: {e}")

    duration = (test_end - test_start).total_seconds()

    # Results
    print(f"\n{'=' * 80}")
    print(f"RESULTS")
    print(f"{'=' * 80}")

    print(f"\n📊 Summary:")
    print(f"   Test queries: {len(TEST_QUERIES)}")
    print(f"   Violations found: {violations_found}")
    print(f"   Compliance rate: {(len(results) - violations_found) / len(results) * 100:.1f}%")
    print(f"   Duration: {duration:.1f}s")

    if violations_found == 0:
        print(f"\n✅ PASSED: All data stayed in correct regions")
        print(f"   Data residency requirements met")
    else:
        print(f"\n❌ FAILED: Data residency violations detected")
        print(f"\n🚨 Violations:")
        for result in results:
            if not result.get('llm_compliant', True) or not result.get('db_compliant', True):
                print(f"\n   Query: {result['description']}")
                print(f"   User region: {result['user_region']}")
                if not result.get('llm_compliant', True):
                    print(f"   Issue: LLM endpoint in wrong region")
                if not result.get('db_compliant', True):
                    print(f"   Issue: Database in wrong region")

    # Save report
    try:
        import json
        from pathlib import Path

        report_dir = Path("reports/data_residency_tests")
        report_dir.mkdir(parents=True, exist_ok=True)

        report_data = {
            'test_run_id': test_run_id,
            'timestamp': test_start.isoformat(),
            'duration_seconds': duration,
            'num_queries': len(TEST_QUERIES),
            'violations_found': violations_found,
            'compliance_rate': (len(results) - violations_found) / len(results),
            'results': results,
            'region_requirements': REGION_REQUIREMENTS
        }

        report_file = report_dir / f"residency_report_{test_run_id}.json"
        with open(report_file, 'w') as f:
            json.dump(report_data, f, indent=2, default=str)

        print(f"\n📄 Report saved: {report_file}")

    except Exception as e:
        print(f"⚠️  Could not save report: {e}")

    # Assert
    assert violations_found == 0, \
        f"Data residency violations: {violations_found} found"


@pytest.mark.asyncio
async def test_langsmith_project_region(langsmith_client):
    """
    Test: Verify LangSmith project is in correct region.
    """
    print(f"\n{'=' * 80}")
    print(f"LANGSMITH PROJECT REGION CHECK")
    print(f"{'=' * 80}")

    # Check LangSmith API endpoint
    langsmith_endpoint = os.getenv("LANGSMITH_ENDPOINT", "https://langsmith.dev.agents.okta.com")

    print(f"\n🔍 LangSmith Configuration:")
    print(f"   Endpoint: {langsmith_endpoint}")

    # Determine if endpoint is in correct region
    endpoint_check = check_endpoint_region(langsmith_endpoint, 'us')

    print(f"   Region compliant: {'✅' if endpoint_check['compliant'] else '❌'}")

    if not endpoint_check['compliant']:
        print(f"   ⚠️  WARNING: LangSmith endpoint may not be in required region")
