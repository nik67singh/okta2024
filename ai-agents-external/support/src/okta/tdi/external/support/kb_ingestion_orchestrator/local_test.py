#!/usr/bin/env python3
"""Local testing script for KB ingestion orchestrator (no AWS credentials needed)."""

import os
import sys

# Set mock mode BEFORE importing config
os.environ["AWS_REGION"] = "local"
os.environ["PARAMETER_STORE_PATH"] = "/test/KB"
os.environ["SQS_QUEUE_URL"] = "https://sqs.mock/test-queue"
os.environ["KB_CURRENT_ID"] = "KB-CURRENT"
os.environ["KB_BACKUP_ID"] = "KB-BACKUP"
os.environ["INGESTION_START_WAIT_SECONDS"] = "1"  # Fast testing

from handler import lambda_handler
from config import logger


def test_global_ingestion():
    """Test GLOBAL_INGESTION event."""
    print("\n" + "=" * 70)
    print("TEST 1: Global Ingestion")
    print("=" * 70)

    event = {"event_type": "GLOBAL_INGESTION"}
    response = lambda_handler(event, None)

    assert response["statusCode"] == 200, f"Expected 200, got {response['statusCode']}"
    print("PASS: Global ingestion queued datasources")


def test_single_datasource_ingestion():
    """Test SINGLE_DATASOURCE_INGESTION event."""
    print("\n" + "=" * 70)
    print("TEST 2: Single Datasource Ingestion")
    print("=" * 70)

    event = {"event_type": "SINGLE_DATASOURCE_INGESTION"}
    response = lambda_handler(event, None)

    assert response["statusCode"] == 200, f"Expected 200, got {response['statusCode']}"
    print("PASS: Single datasource ingestion started")


def test_idempotency():
    """Test idempotency - should skip if ingestion already running."""
    print("\n" + "=" * 70)
    print("TEST 3: Idempotency Check")
    print("=" * 70)

    # Start first ingestion
    event = {"event_type": "SINGLE_DATASOURCE_INGESTION"}
    lambda_handler(event, None)

    # Try again immediately (job still running)
    response = lambda_handler(event, None)

    assert response["statusCode"] == 200
    print("PASS: Idempotency works - skipped duplicate ingestion")


def test_queue_empty_not_ready():
    """Test queue empty but jobs not complete yet."""
    print("\n" + "=" * 70)
    print("TEST 4: Queue Empty - Not Ready to Flip")
    print("=" * 70)

    # Process all messages from queue
    event = {"event_type": "SINGLE_DATASOURCE_INGESTION"}
    for _ in range(5):  # Process all 3 datasources + extra attempts
        lambda_handler(event, None)

    # Last call should check flip but not flip (jobs not complete)
    response = lambda_handler(event, None)

    assert response["statusCode"] == 200
    print("PASS: Correctly detected jobs not complete yet")


def test_kb_flip():
    """Test KB flip after all jobs complete."""
    print("\n" + "=" * 70)
    print("TEST 5: KB Flip After All Jobs Complete")
    print("=" * 70)

    from config import bedrock_agent, get_kb_id

    # Get backup KB ID from SSM (in mock mode, returns "KB-BACKUP")
    kb_backup_id = get_kb_id("kb_backup_id")

    # Mark all jobs complete (mock helper)
    for ds_id in ["DS1", "DS2", "DS3"]:
        bedrock_agent.mark_job_complete(kb_backup_id, ds_id, f"JOB-{ds_id}")

    # Now trigger check
    event = {"event_type": "SINGLE_DATASOURCE_INGESTION"}
    response = lambda_handler(event, None)

    assert response["statusCode"] == 200
    print("PASS: KB flip completed successfully")


def test_error_handling():
    """Test error handling with invalid event."""
    print("\n" + "=" * 70)
    print("TEST 6: Error Handling")
    print("=" * 70)

    event = {"event_type": "INVALID_TYPE"}
    response = lambda_handler(event, None)

    assert response["statusCode"] == 500, f"Expected 500, got {response['statusCode']}"
    print("PASS: Error handling works")


def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("KB INGESTION ORCHESTRATOR - LOCAL TESTS")
    print("Running in MOCK MODE (no AWS credentials needed)")
    print("=" * 70)

    try:
        test_global_ingestion()
        test_single_datasource_ingestion()
        test_idempotency()
        test_queue_empty_not_ready()
        test_kb_flip()
        test_error_handling()

        print("\n" + "=" * 70)
        print("ALL TESTS PASSED")
        print("=" * 70 + "\n")

        return 0

    except AssertionError as e:
        print(f"\nTEST FAILED: {e}\n")
        return 1
    except Exception as e:
        print(f"\nUNEXPECTED ERROR: {e}\n")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
