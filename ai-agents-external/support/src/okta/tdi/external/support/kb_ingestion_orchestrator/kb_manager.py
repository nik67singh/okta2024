"""Bedrock Knowledge Base management operations."""

from typing import List, Dict, Any, Optional
from config import logger, bedrock_agent, ssm, PARAMETER_STORE_PATH, get_kb_id as get_kb_id_from_ssm


def get_active_kb() -> str:
    """
    Read active KB identifier from Parameter Store.

    Returns:
        "current" or "backup"
    """
    param_name = f"{PARAMETER_STORE_PATH}/active_kb"

    try:
        response = ssm.get_parameter(Name=param_name)
        active = response["Parameter"]["Value"]
        logger.info(f"Active KB from Parameter Store: {active}")
        return active
    except ssm.exceptions.ParameterNotFound:
        logger.warning(f"Parameter {param_name} not found, defaulting to 'current'")
        return "current"
    except Exception as e:
        logger.error(f"Error reading Parameter Store: {e}")
        raise


def set_active_kb(active: str) -> None:
    """
    Update active KB identifier in Parameter Store.

    Args:
        active: "current" or "backup"
    """
    if active not in ["current", "backup"]:
        raise ValueError(f"Invalid active KB value: {active}. Must be 'current' or 'backup'")

    param_name = f"{PARAMETER_STORE_PATH}/active_kb"

    try:
        ssm.put_parameter(
            Name=param_name,
            Value=active,
            Type="String",
            Overwrite=True
        )
        logger.info(f"FLIP COMPLETE: Updated Parameter Store {param_name} = {active}")
    except Exception as e:
        logger.error(f"Failed to update Parameter Store: {e}")
        raise


def get_kb_id(kb_type: str) -> str:
    """
    Get KB ID for given type from Parameter Store.

    Args:
        kb_type: "current" or "backup"

    Returns:
        Knowledge Base ID
    """
    if kb_type == "current":
        return get_kb_id_from_ssm("kb_current_id")
    elif kb_type == "backup":
        return get_kb_id_from_ssm("kb_backup_id")
    else:
        raise ValueError(f"Invalid KB type: {kb_type}")


def list_data_sources(kb_id: str) -> List[Dict[str, str]]:
    """
    List all data sources for a knowledge base.

    Returns:
        List of dicts with 'dataSourceId' and 'name'
    """
    try:
        response = bedrock_agent.list_data_sources(knowledgeBaseId=kb_id)
        data_sources = response.get("dataSourceSummaries", [])

        result = [
            {
                "dataSourceId": ds["dataSourceId"],
                "name": ds.get("name", "Unknown")
            }
            for ds in data_sources
        ]

        logger.info(f"Found {len(result)} data sources for KB {kb_id}")
        return result
    except Exception as e:
        logger.error(f"Failed to list data sources for KB {kb_id}: {e}")
        raise


def is_ingestion_running(kb_id: str) -> bool:
    """
    Check if any ingestion job is currently running for this KB.

    Returns:
        True if any job is in STARTING or IN_PROGRESS state
    """
    try:
        # Get all data sources
        data_sources = list_data_sources(kb_id)

        for ds in data_sources:
            ds_id = ds["dataSourceId"]

            # List ingestion jobs for this datasource
            response = bedrock_agent.list_ingestion_jobs(
                knowledgeBaseId=kb_id,
                dataSourceId=ds_id,
                maxResults=5  # Check recent jobs only
            )

            jobs = response.get("ingestionJobSummaries", [])
            for job in jobs:
                status = job.get("status", "")
                if status in ["STARTING", "IN_PROGRESS"]:
                    logger.info(f"Found running job: KB={kb_id}, DS={ds_id}, Job={job.get('ingestionJobId')}, Status={status}")
                    return True

        logger.info(f"No running ingestion jobs for KB {kb_id}")
        return False
    except Exception as e:
        logger.error(f"Error checking ingestion status for KB {kb_id}: {e}")
        raise


def get_all_ingestion_jobs_status(kb_id: str) -> Dict[str, str]:
    """
    Get status of all ingestion jobs for a KB.

    Returns:
        Dict mapping dataSourceId to status ("COMPLETE", "IN_PROGRESS", "FAILED", etc.)
    """
    statuses = {}

    try:
        data_sources = list_data_sources(kb_id)

        for ds in data_sources:
            ds_id = ds["dataSourceId"]

            # Get most recent ingestion job
            response = bedrock_agent.list_ingestion_jobs(
                knowledgeBaseId=kb_id,
                dataSourceId=ds_id,
                maxResults=1
            )

            jobs = response.get("ingestionJobSummaries", [])
            if jobs:
                statuses[ds_id] = jobs[0].get("status", "UNKNOWN")
            else:
                statuses[ds_id] = "NONE"

        logger.info(f"Job statuses for KB {kb_id}: {statuses}")
        return statuses
    except Exception as e:
        logger.error(f"Error getting job statuses for KB {kb_id}: {e}")
        raise


def all_jobs_complete(kb_id: str) -> bool:
    """
    Check if all ingestion jobs are complete for this KB.

    Returns:
        True if all datasources have COMPLETE status
    """
    statuses = get_all_ingestion_jobs_status(kb_id)

    if not statuses:
        logger.warning(f"No ingestion jobs found for KB {kb_id}")
        return False

    all_complete = all(status == "COMPLETE" for status in statuses.values())

    if all_complete:
        logger.info(f"All {len(statuses)} datasources complete for KB {kb_id}")
    else:
        incomplete = {ds_id: status for ds_id, status in statuses.items() if status != "COMPLETE"}
        logger.info(f"Incomplete datasources for KB {kb_id}: {incomplete}")

    return all_complete
