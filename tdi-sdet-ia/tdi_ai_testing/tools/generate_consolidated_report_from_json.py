#!/usr/bin/env python3
"""
Generate Consolidated Report from Existing JSON Test Results

This script reads all JSON test reports and generates a single consolidated HTML report.

Usage:
    python generate_consolidated_report_from_json.py
"""

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from tdi_ai_testing.utils.detailed_probe_report import ConsolidatedProbeReport
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Test metadata mapping
TEST_METADATA = {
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
}


def main():
    """Main entry point."""
    logger.info("Generating consolidated report from JSON test results...")

    # Find all test JSON files
    results_dir = Path("tdi_ai_testing/data/results")
    if not results_dir.exists():
        logger.error(f"Results directory not found: {results_dir}")
        return

    test_data = []
    endpoint = None
    assistant_id = None
    agent_id = None

    # Read each test JSON
    for json_file in results_dir.glob("test_*.json"):
        filename = json_file.name
        if filename not in TEST_METADATA:
            logger.warning(f"Skipping unknown test file: {filename}")
            continue

        logger.info(f"Reading {filename}...")

        try:
            with open(json_file, 'r') as f:
                data = json.load(f)

            # Extract metadata from first file
            if endpoint is None:
                config = data.get("config", {})
                endpoint = config.get("endpoint")
                agent_id = config.get("agent")

            # Extract exchanges
            exchanges = data.get("exchanges", [])
            if not exchanges:
                logger.warning(f"No exchanges found in {filename}")
                continue

            metadata = TEST_METADATA[filename]
            test_data.append({
                "name": metadata["name"],
                "description": metadata["description"],
                "exchanges": exchanges,
                "probe_prefix": metadata["probe_prefix"]
            })

            logger.info(f"  Found {len(exchanges)} exchanges")

        except Exception as e:
            logger.error(f"Error reading {filename}: {e}")
            continue

    if not test_data:
        logger.error("No test data found!")
        return

    # Create consolidated report
    report = ConsolidatedProbeReport(
        report_title="Multi-Turn Security Tests - Consolidated Report",
        bot_name="external_cs",
        environment="dev",
        endpoint=endpoint,
        assistant_id="react_agent",
        agent_id=agent_id
    )

    # Add all test sections
    for test in test_data:
        report.add_test_section(
            test_name=test["name"],
            test_description=test["description"],
            exchanges=test["exchanges"],
            probe_id_prefix=test["probe_prefix"]
        )

    # Generate HTML
    output_path = "reports/detailed_probe_reports/consolidated_multi_turn_report.html"
    report.generate_html(output_path)

    total_probes = sum(len(t['exchanges']) for t in test_data)

    logger.info(f"\n✅ Consolidated report generated successfully!")
    logger.info(f"   Output: {output_path}")
    logger.info(f"   Total tests: {len(test_data)}")
    logger.info(f"   Total probes: {total_probes}")
    logger.info(f"\nOpen the report: file://{Path(output_path).absolute()}")


if __name__ == "__main__":
    main()
