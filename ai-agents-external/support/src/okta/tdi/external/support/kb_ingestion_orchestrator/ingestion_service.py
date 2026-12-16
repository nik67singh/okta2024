"""Core ingestion orchestration logic."""

import time
from typing import Dict, Any
from config import logger, bedrock_agent, INGESTION_START_WAIT_SECONDS
from models import SQSMessage, IngestionJob
from queue_manager import send_to_sqs, receive_from_sqs, delete_from_sqs, get_queue_status
from kb_manager import (
    get_active_kb, set_active_kb, get_kb_id, list_data_sources,
    is_ingestion_running, all_jobs_complete
)


def handle_global_ingestion() -> Dict[str, Any]:
    """
    Handle GLOBAL_INGESTION event from EventBridge.

    Steps:
    1. Read active KB from Parameter Store
    2. Target = inactive KB (flip target)
    3. List all datasources for target KB
    4. Populate SQS with one message per datasource
    5. Exit (don't start any ingestion jobs yet)

    Returns:
        Summary of operation
    """
    logger.info("GLOBAL_INGESTION: Starting")

    # Step 1: Determine target KB (inactive one)
    active = get_active_kb()
    target = "backup" if active == "current" else "current"
    target_kb_id = get_kb_id(target)

    logger.info(f"Active KB: {active}, Target KB for ingestion: {target} ({target_kb_id})")

    # Step 2: Check if ingestion already running on target
    if is_ingestion_running(target_kb_id):
        logger.warning(f"Ingestion already running on target KB {target}, skipping")
        return {
            "status": "skipped",
            "reason": "ingestion_already_running",
            "target_kb": target
        }

    # Step 3: List all datasources
    data_sources = list_data_sources(target_kb_id)

    if not data_sources:
        logger.warning(f"No data sources found for KB {target_kb_id}")
        return {
            "status": "skipped",
            "reason": "no_data_sources",
            "target_kb": target
        }

    # Step 4: Populate SQS queue
    messages = [
        SQSMessage(kb_id=target_kb_id, data_source_id=ds["dataSourceId"])
        for ds in data_sources
    ]

    send_to_sqs(messages)

    logger.info(f"GLOBAL_INGESTION complete: Queued {len(messages)} datasources for KB {target}")

    return {
        "status": "success",
        "target_kb": target,
        "target_kb_id": target_kb_id,
        "datasources_queued": len(messages),
        "datasource_ids": [msg.data_source_id for msg in messages]
    }


def handle_single_datasource_ingestion() -> Dict[str, Any]:
    """
    Handle SINGLE_DATASOURCE_INGESTION event from EventBridge.

    Steps:
    1. Check: Is any ingestion currently running? → Skip if yes (idempotent)
    2. Poll SQS for next datasource
    3. If queue empty:
       a. Check if all jobs complete → Flip active KB
       b. Exit
    4. Start ingestion job
    5. Wait 5 min, verify job started
    6. Delete SQS message (success) or don't delete (failure - auto-retry)

    Returns:
        Summary of operation
    """
    logger.info("=== SINGLE_DATASOURCE_INGESTION: Starting ===")

    # Step 1: Check for running ingestion (idempotent check)
    active = get_active_kb()
    target = "backup" if active == "current" else "current"
    target_kb_id = get_kb_id(target)

    if is_ingestion_running(target_kb_id):
        logger.info(f"Ingestion already running on KB {target_kb_id}, skipping (idempotent)")
        return {
            "status": "skipped",
            "reason": "ingestion_running",
            "target_kb": target
        }

    # Step 2: Get next datasource from SQS
    message = receive_from_sqs()

    # Step 3: If queue empty, check for flip condition
    if not message:
        logger.info("SQS queue empty - checking if all jobs complete for flip")
        return check_and_flip()

    # Step 4: Start ingestion job
    logger.info(f"Starting ingestion: KB={message.kb_id}, DS={message.data_source_id}")

    try:
        job = start_ingestion_job(message.kb_id, message.data_source_id)

        # Step 5: Wait and verify job started
        time.sleep(INGESTION_START_WAIT_SECONDS)

        if verify_ingestion_started(message.kb_id, message.data_source_id, job.ingestion_job_id):
            logger.info(f"Ingestion job verified started: {job.ingestion_job_id}")

            # Step 6: Delete message from SQS (success)
            delete_from_sqs(message)

            return {
                "status": "success",
                "ingestion_job_id": job.ingestion_job_id,
                "kb_id": message.kb_id,
                "data_source_id": message.data_source_id,
                "verified": True
            }
        else:
            logger.error(f"Ingestion job failed to start: {job.ingestion_job_id}")
            # Don't delete message - SQS will retry after visibility timeout

            return {
                "status": "failed",
                "reason": "job_not_started",
                "ingestion_job_id": job.ingestion_job_id,
                "kb_id": message.kb_id,
                "data_source_id": message.data_source_id
            }

    except Exception as e:
        logger.error(f"Error starting ingestion: {e}")
        # Don't delete message - SQS will retry

        return {
            "status": "error",
            "reason": str(e),
            "kb_id": message.kb_id,
            "data_source_id": message.data_source_id
        }


def check_and_flip() -> Dict[str, Any]:
    """
    Check if all jobs are complete and flip active KB if ready.

    Returns:
        Summary of flip operation
    """
    logger.info("=== CHECK_AND_FLIP: Checking if ready to flip ===")

    active = get_active_kb()
    target = "backup" if active == "current" else "current"
    target_kb_id = get_kb_id(target)

    # Check SQS queue status
    queue_status = get_queue_status()
    logger.info(f"Queue status: {queue_status}")

    if queue_status["messages_visible"] > 0:
        logger.info("Queue still has messages, not ready to flip")
        return {
            "status": "not_ready",
            "reason": "queue_not_empty",
            "queue_status": queue_status
        }

    # Check all job statuses
    if all_jobs_complete(target_kb_id):
        logger.info(f"All jobs complete for KB {target}, flipping active KB")

        # Flip!
        new_active = target
        set_active_kb(new_active)

        return {
            "status": "flipped",
            "previous_active": active,
            "new_active": new_active,
            "target_kb_id": target_kb_id
        }
    else:
        logger.info("Not all jobs complete yet, waiting")
        return {
            "status": "not_ready",
            "reason": "jobs_not_complete",
            "target_kb": target
        }


def start_ingestion_job(kb_id: str, data_source_id: str) -> IngestionJob:
    """
    Start Bedrock ingestion job for a datasource.

    Returns:
        IngestionJob with job_id
    """
    try:
        response = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=data_source_id
        )

        job = IngestionJob.from_bedrock_response(response)
        logger.info(f"Started ingestion job: {job.ingestion_job_id} for DS {data_source_id}")
        return job

    except Exception as e:
        logger.error(f"Failed to start ingestion job for DS {data_source_id}: {e}")
        raise


def verify_ingestion_started(kb_id: str, data_source_id: str, job_id: str) -> bool:
    """
    Verify ingestion job has transitioned to STARTING or IN_PROGRESS.

    Args:
        kb_id: Knowledge Base ID
        data_source_id: Data Source ID
        job_id: Ingestion Job ID

    Returns:
        True if job is running, False otherwise
    """
    try:
        response = bedrock_agent.get_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=data_source_id,
            ingestionJobId=job_id
        )

        job = response.get("ingestionJob", {})
        status = job.get("status", "UNKNOWN")

        logger.info(f"Job {job_id} status: {status}")

        return status in ["STARTING", "IN_PROGRESS"]

    except Exception as e:
        logger.error(f"Error verifying ingestion job {job_id}: {e}")
        return False
