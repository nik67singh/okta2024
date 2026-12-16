"""
AWS client factory for MCP servers.

Provides unified AWS client creation with consistent configuration.
"""

from typing import Any

from okta.tdi.external.common.aws.client import aws_client

# TODO: DUPLICATED, THERE IS COMMON AWS CLIENT MODULE USED ACROSS THE APP


def get_aws_client(service_name: str, region_name: str) -> Any:
    """
    Get AWS client for the specified service.

    This is a thin wrapper around the common aws_client factory
    to provide a consistent interface for MCP servers.

    Args:
        service_name: AWS service name (e.g., "bedrock-agent-runtime", "bedrock-agent", "sts")
        region_name: AWS region (e.g., "us-west-2")

    Returns:
        Boto3 client instance

    Usage:
        client = get_aws_client("bedrock-agent-runtime", "us-west-2")
        response = client.retrieve(knowledgeBaseId=kb_id, ...)
    """
    return aws_client(service_name, region_name=region_name)
