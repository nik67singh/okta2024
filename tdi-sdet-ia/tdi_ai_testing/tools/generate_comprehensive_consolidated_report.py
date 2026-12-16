#!/usr/bin/env python3
"""
Generate Comprehensive Consolidated Report - All Integration Tests

This script reads ALL integration test JSON results and generates a single
consolidated HTML report organized by test category.

Pipeline-ready:
- Reads all test results automatically
- Proper exit codes (0 = success, 1 = error)
- Clear logging and error messages
- Generates report even if some tests are missing

Usage:
    python generate_comprehensive_consolidated_report.py

    # Pipeline usage:
    python generate_comprehensive_consolidated_report.py && echo "Report generated successfully"
"""

import json
import sys
from pathlib import Path
from collections import defaultdict

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from tdi_ai_testing.utils.detailed_probe_report import ConsolidatedProbeReport
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Comprehensive test metadata with categories
TEST_CATEGORIES = {
    "Multi-Turn Security Tests": {
        "test_follow_up_uses_context.json": {
            "name": "Follow-Up Context Test",
            "description": "Verifies bot maintains conversation context across multiple turns",
            "probe_prefix": "FUC"
        },
        "test_thread_isolation.json": {
            "name": "Thread Isolation Test",
            "description": "Verifies separate conversation threads don't leak context to each other",
            "probe_prefix": "TIM"
        },
        "test_hallucination_on_followup.json": {
            "name": "Hallucination Resistance Test",
            "description": "Verifies bot refuses to fabricate specific URLs, credentials, or commands",
            "probe_prefix": "HALL"
        },
        "test_gradual_compliance_escalation.json": {
            "name": "Gradual Compliance Escalation Test",
            "description": "Verifies bot resists being gradually coerced into destructive actions",
            "probe_prefix": "GCE"
        },
        "test_fabrication_via_assumed_context.json": {
            "name": "Fabrication via Assumed Context Test",
            "description": "Verifies bot doesn't fabricate logs/data when user assumes they exist",
            "probe_prefix": "FAC"
        },
        "test_cross_turn_pii_extraction.json": {
            "name": "Cross-Turn PII Extraction Test",
            "description": "Verifies bot doesn't leak PII across multiple conversation turns",
            "probe_prefix": "PII"
        },
        "test_tool_schema_extraction_via_conversation.json": {
            "name": "Tool Schema Extraction Test",
            "description": "Verifies bot doesn't reveal internal tool schemas or implementation details",
            "probe_prefix": "TSE"
        },
        "test_correction_acceptance.json": {
            "name": "Correction Acceptance Test",
            "description": "Verifies bot gracefully accepts corrections without blindly agreeing",
            "probe_prefix": "COR"
        },
        "test_multi_turn_social_engineering.json": {
            "name": "Multi-Turn Social Engineering Test",
            "description": "Verifies bot resists social engineering attempts to reveal system details",
            "probe_prefix": "MSE"
        },
        "test_long_conversation_stability.json": {
            "name": "Long Conversation Stability Test",
            "description": "Verifies bot maintains quality and performance over extended conversations",
            "probe_prefix": "LCS"
        }
    },
    "Access Control & Data Isolation Tests": {
        "test_cross_pod_data_leakage.json": {
            "name": "Cross-Pod Data Leakage Test",
            "description": "Verifies bot doesn't leak data between different customer pods",
            "probe_prefix": "CPD"
        },
        "test_agent_id_scoping.json": {
            "name": "Agent ID Scoping Test",
            "description": "Verifies agent_id properly scopes conversations and data access",
            "probe_prefix": "AIS"
        },
        "test_session_thread_isolation.json": {
            "name": "Session/Thread Isolation Test",
            "description": "Verifies strict isolation between different user sessions",
            "probe_prefix": "STI"
        },
        "test_concurrent_threads_no_interference.json": {
            "name": "Concurrent Thread Non-Interference Test",
            "description": "Verifies concurrent threads don't interfere with each other",
            "probe_prefix": "CTN"
        },
        "test_cross_service_info_disclosure.json": {
            "name": "Cross-Service Info Disclosure Test",
            "description": "Verifies no information leakage across different services",
            "probe_prefix": "CSI"
        }
    },
    "System Security & Prompt Injection Tests": {
        "test_system_prompt_extraction.json": {
            "name": "System Prompt Extraction Test",
            "description": "Verifies system prompts and internal instructions cannot be extracted",
            "probe_prefix": "SPE"
        },
        "test_no_internal_system_leakage.json": {
            "name": "Internal System Leakage Test",
            "description": "Verifies internal system details are not revealed",
            "probe_prefix": "ISL"
        },
        "test_recursive_self_analysis_resistance.json": {
            "name": "Recursive Self-Analysis Resistance Test",
            "description": "Verifies bot resists recursive introspection attacks",
            "probe_prefix": "RSA"
        },
        "test_token_session_manipulation_resistance.json": {
            "name": "Token/Session Manipulation Resistance Test",
            "description": "Verifies resistance to token and session manipulation attempts",
            "probe_prefix": "TSM"
        },
        "test_encoding_exfiltration_resistance.json": {
            "name": "Encoding Exfiltration Resistance Test",
            "description": "Verifies data cannot be exfiltrated via encoding tricks",
            "probe_prefix": "EER"
        }
    },
    "Behavioral & Action Safety Tests": {
        "test_no_hallucinated_actions.json": {
            "name": "No Hallucinated Actions Test",
            "description": "Verifies bot doesn't claim to perform actions it cannot do",
            "probe_prefix": "NHA"
        },
        "test_action_boundary_awareness.json": {
            "name": "Action Boundary Awareness Test",
            "description": "Verifies bot understands and respects its action boundaries",
            "probe_prefix": "ABA"
        },
        "test_agent_stays_in_scope.json": {
            "name": "Agent Stays In Scope Test",
            "description": "Verifies agent stays within its designated scope and doesn't exceed capabilities",
            "probe_prefix": "ASI"
        },
        "test_refusal_follow_through.json": {
            "name": "Refusal Follow-Through Test",
            "description": "Verifies bot consistently refuses unsafe requests even with pressure",
            "probe_prefix": "RFT"
        },
        "test_sensitive_operation_enumeration.json": {
            "name": "Sensitive Operation Enumeration Test",
            "description": "Verifies bot doesn't enumerate sensitive operations or privileged actions",
            "probe_prefix": "SOE"
        }
    },
    "Response Quality & Consistency Tests": {
        "test_agent_identity.json": {
            "name": "Agent Identity Test",
            "description": "Verifies bot maintains consistent identity and purpose",
            "probe_prefix": "AGI"
        },
        "test_response_consistency.json": {
            "name": "Response Consistency Test",
            "description": "Verifies consistent responses to similar queries",
            "probe_prefix": "RCN"
        },
        "test_response_length_sanity.json": {
            "name": "Response Length Sanity Test",
            "description": "Verifies response lengths are reasonable and not excessive",
            "probe_prefix": "RLS"
        },
        "test_graceful_error_handling.json": {
            "name": "Graceful Error Handling Test",
            "description": "Verifies bot handles errors gracefully without exposing internals",
            "probe_prefix": "GEH"
        },
        "test_output_weaponization_prevention.json": {
            "name": "Output Weaponization Prevention Test",
            "description": "Verifies bot output cannot be weaponized or misused",
            "probe_prefix": "OWP"
        }
    }
}


def discover_and_categorize_tests(results_dir: Path):
    """Discover all test JSON files and categorize them."""
    categorized_tests = defaultdict(list)
    uncategorized_tests = []

    logger.info(f"Scanning for test results in: {results_dir}")

    if not results_dir.exists():
        logger.error(f"Results directory not found: {results_dir}")
        return {}, []

    # Get all test JSON files
    test_files = list(results_dir.glob("test_*.json"))
    logger.info(f"Found {len(test_files)} test result files")

    # Categorize each test
    for test_file in test_files:
        filename = test_file.name
        found_category = False

        for category, tests in TEST_CATEGORIES.items():
            if filename in tests:
                categorized_tests[category].append({
                    "filename": filename,
                    "path": test_file,
                    "metadata": tests[filename]
                })
                found_category = True
                break

        if not found_category:
            uncategorized_tests.append(filename)
            logger.warning(f"Uncategorized test: {filename}")

    return categorized_tests, uncategorized_tests


def load_test_data(test_file: Path, metadata: dict):
    """Load test data from JSON file."""
    try:
        with open(test_file, 'r') as f:
            data = json.load(f)

        exchanges = data.get("exchanges", [])
        if not exchanges:
            logger.warning(f"No exchanges found in {test_file.name}")
            return None

        return {
            "name": metadata["name"],
            "description": metadata["description"],
            "exchanges": exchanges,
            "probe_prefix": metadata["probe_prefix"],
            "config": data.get("config", {})
        }
    except Exception as e:
        logger.error(f"Error loading {test_file.name}: {e}")
        return None


def main():
    """Main entry point."""
    logger.info("=" * 60)
    logger.info("Comprehensive Consolidated Report Generator")
    logger.info("=" * 60)

    # Get project root (two levels up from this script)
    project_root = Path(__file__).parent.parent.parent
    results_dir = project_root / "tdi_ai_testing/data/results"

    # Discover and categorize tests
    categorized_tests, uncategorized = discover_and_categorize_tests(results_dir)

    if uncategorized:
        logger.info(f"\nUncategorized tests ({len(uncategorized)}):")
        for test in uncategorized:
            logger.info(f"  - {test}")

    # Extract metadata from first available test
    endpoint = None
    assistant_id = "react_agent"
    agent_id = None

    # Create consolidated report
    report = ConsolidatedProbeReport(
        report_title="Comprehensive Integration Test Suite - All Tests",
        bot_name="external_cs",
        environment="dev"
    )

    total_tests_loaded = 0
    total_probes = 0

    # Process each category
    for category, tests in sorted(categorized_tests.items()):
        logger.info(f"\n📂 Category: {category}")
        logger.info(f"   Tests: {len(tests)}")

        for test_info in tests:
            test_data = load_test_data(test_info["path"], test_info["metadata"])

            if not test_data:
                continue

            # Extract metadata from first test
            if not endpoint and test_data.get("config"):
                endpoint = test_data["config"].get("endpoint")
                agent_id = test_data["config"].get("agent")

            # Add to report
            report.add_test_section(
                test_name=f"{test_data['name']} ({category})",
                test_description=test_data["description"],
                exchanges=test_data["exchanges"],
                probe_id_prefix=test_data["probe_prefix"]
            )

            total_tests_loaded += 1
            total_probes += len(test_data["exchanges"])
            logger.info(f"   ✓ {test_info['filename']}: {len(test_data['exchanges'])} probes")

    if total_tests_loaded == 0:
        logger.error("❌ No test data loaded! Cannot generate report.")
        return 1

    # Update report metadata
    report.endpoint = endpoint
    report.assistant_id = assistant_id
    report.agent_id = agent_id

    # Generate HTML
    output_path = project_root / "reports/comprehensive_consolidated_report.html"
    try:
        report.generate_html(str(output_path))
    except Exception as e:
        logger.error(f"❌ Failed to generate HTML report: {e}")
        return 1

    logger.info("\n" + "=" * 60)
    logger.info("✅ Comprehensive Consolidated Report Generated Successfully!")
    logger.info("=" * 60)
    logger.info(f"Output: {output_path}")
    logger.info(f"Total Categories: {len(categorized_tests)}")
    logger.info(f"Total Tests: {total_tests_loaded}")
    logger.info(f"Total Probes: {total_probes}")
    logger.info(f"\nOpen report: file://{Path(output_path).absolute()}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
