"""
AWS Lambda handler for KB ingestion orchestration.

Entry point for EventBridge scheduled events.
"""

import json
from typing import Dict, Any
from config import logger, validate_environment
from ingestion_service import handle_global_ingestion, handle_single_datasource_ingestion


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for KB ingestion orchestration.

    Event format from EventBridge:
    {
        "event_type": "GLOBAL_INGESTION" | "SINGLE_DATASOURCE_INGESTION"
    }

    Returns:
        {
            "statusCode": 200 | 500,
            "body": JSON string with operation result
        }
    """
    try:
        logger.info(f"Received event: {json.dumps(event)}")

        # Validate environment
        validate_environment()

        # Route based on event type
        event_type = event.get("event_type")

        if event_type == "GLOBAL_INGESTION":
            result = handle_global_ingestion()
        elif event_type == "SINGLE_DATASOURCE_INGESTION":
            result = handle_single_datasource_ingestion()
        else:
            raise ValueError(f"Unknown event_type: {event_type}")

        logger.info(f"Operation complete: {json.dumps(result)}")

        return {
            "statusCode": 200,
            "body": json.dumps(result)
        }

    except Exception as e:
        logger.error(f"Lambda execution failed: {e}", exc_info=True)
        return {
            "statusCode": 500,
            "body": json.dumps({
                "status": "error",
                "error": str(e)
            })
        }
