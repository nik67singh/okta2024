"""
Guardrail Service for applying AWS Bedrock guardrails to LLM outputs.

This service integrates with AWS Bedrock Guardrails to ensure LLM outputs
comply with content policies and safety requirements.

Uses sync boto3 wrapped in asyncio.to_thread() for non-blocking execution.
This avoids aioboto3 compatibility issues with Bedrock guardrails.
"""
import os
import json
import logging
import asyncio
import boto3
from typing import Optional

logger = logging.getLogger(__name__)


class GuardrailService:
    """Service for applying AWS Bedrock guardrails to LLM content."""

    def __init__(self, region_name: Optional[str] = None):
        """
        Initialize guardrail service with Bedrock client.

        Args:
            region_name: AWS region (defaults to AWS_REGION env var or us-west-2)
        """
        self.region_name = region_name or os.environ.get("AWS_REGION", "us-west-2")
        self.bedrock_client = boto3.client(
            service_name='bedrock-runtime',
            region_name=self.region_name
        )
        logger.info(f"GuardrailService initialized for region: {self.region_name}")

    def _apply_guardrail_sync(self, content: str, content_type: str = "output") -> str:
        """
        Apply Bedrock guardrail to content (sync method).

        This runs in a thread pool via asyncio.to_thread() to avoid blocking.

        Args:
            content: The content to apply guardrails to
            content_type: Either "input" or "output" (default: "output")

        Returns:
            str: Content after guardrail application
        """
        try:
            guardrail_id = os.environ.get("GUARDRAIL_IDENTIFIER")
            guardrail_version = os.environ.get("GUARDRAIL_VERSION")

            if not guardrail_id or not guardrail_version:
                logger.info("Guardrail configuration not available, returning original content")
                return content

            # Prepare request for guardrail application
            source = "INPUT" if content_type == "input" else "OUTPUT"

            # Format the request according to API documentation
            request = {
                "guardrailIdentifier": guardrail_id,
                "guardrailVersion": guardrail_version,
                "source": source,
                "content": [
                    {
                        'text': {
                            'text': content
                        }
                    }
                ]
            }

            # Apply the guardrail (sync call, runs in thread pool)
            logger.debug(f"Applying guardrail to {content_type} content")
            response = self.bedrock_client.apply_guardrail(**request)

            # Check if guardrail was triggered
            action = response.get('action', 'NONE')
            if action == "GUARDRAIL_INTERVENED":
                logger.warning(
                    f"Guardrail intervention triggered for {content_type} content: "
                    f"{response.get('actionReason', 'No reason provided')}"
                )

                # Log detailed assessments for debugging
                assessments = response.get('assessments', [])
                if assessments and logger.isEnabledFor(logging.DEBUG):
                    logger.debug(f"Guardrail assessments: {json.dumps(assessments, default=str, indent=2)}")

            # Extract content from outputs
            outputs = response.get('outputs', [])
            if outputs and 'text' in outputs[0]:
                modified_content = outputs[0]['text']
                return modified_content

            return content

        except Exception as e:
            logger.error(f"Error applying guardrail to {content_type} content: {str(e)}")
            # Return original content on error to avoid blocking the flow
            return content

    async def apply_guardrail_policy(self, content: str, content_type: str = "output") -> str:
        """
        Apply Bedrock guardrail to content asynchronously.

        Wraps the sync boto3 call in asyncio.to_thread() to make it non-blocking.
        This avoids aioboto3 compatibility issues with Bedrock.

        Args:
            content: The content to apply guardrails to
            content_type: Either "input" or "output" (default: "output")

        Returns:
            str: Content after guardrail application
        """
        # Run sync method in thread pool to avoid blocking event loop
        return await asyncio.to_thread(self._apply_guardrail_sync, content, content_type)
