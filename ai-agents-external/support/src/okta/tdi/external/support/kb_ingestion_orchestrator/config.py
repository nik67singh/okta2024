"""Configuration and AWS client initialization for KB ingestion orchestrator."""

import os
import logging
from typing import Optional

import boto3

# Logging
logger = logging.getLogger()
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

# Environment variables
PARAMETER_STORE_PATH = os.getenv("PARAMETER_STORE_PATH")
SQS_QUEUE_URL = os.getenv("SQS_QUEUE_URL")
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")

# Constants
INGESTION_START_WAIT_SECONDS = int(os.getenv("INGESTION_START_WAIT_SECONDS", "300"))  # 5 minutes in prod, 1 second in tests
MAX_SQS_RECEIVE_COUNT = 10
SQS_VISIBILITY_TIMEOUT = 600  # 10 minutes

# AWS clients (mock mode if AWS_REGION=local)
MOCK_MODE = AWS_REGION == "local"

if MOCK_MODE:
    logger.warning("Running in MOCK MODE (AWS_REGION=local) - using mock AWS clients")
    from mock_aws import MockBedrockAgentClient, MockSQSClient, MockSSMClient
    bedrock_agent = MockBedrockAgentClient()
    sqs = MockSQSClient()
    ssm = MockSSMClient()
else:
    bedrock_agent = boto3.client("bedrock-agent", region_name=AWS_REGION)
    sqs = boto3.client("sqs", region_name=AWS_REGION)
    ssm = boto3.client("ssm", region_name=AWS_REGION)


def validate_environment() -> None:
    """Validate required environment variables are set."""
    if MOCK_MODE:
        logger.info("Mock mode - skipping environment validation")
        return

    missing = []
    if not PARAMETER_STORE_PATH:
        missing.append("PARAMETER_STORE_PATH")
    if not SQS_QUEUE_URL:
        missing.append("SQS_QUEUE_URL")

    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

    logger.info(f"Environment validated - Parameter path: {PARAMETER_STORE_PATH}, Queue: {SQS_QUEUE_URL}")


def get_kb_id(kb_type: str) -> str:
    """
    Get KB ID from Parameter Store.

    Args:
        kb_type: "kb_current_id" or "kb_backup_id"

    Returns:
        KB ID string
    """
    if MOCK_MODE:
        return "KB-CURRENT" if kb_type == "kb_current_id" else "KB-BACKUP"

    param_name = f"{PARAMETER_STORE_PATH}/{kb_type}"

    try:
        response = ssm.get_parameter(Name=param_name)
        kb_id = response["Parameter"]["Value"]
        logger.info(f"Loaded {kb_type} from Parameter Store: {kb_id}")
        return kb_id
    except ssm.exceptions.ParameterNotFound:
        logger.error(f"Parameter {param_name} not found in Parameter Store")
        raise
    except Exception as e:
        logger.error(f"Error reading parameter {param_name}: {e}")
        raise
