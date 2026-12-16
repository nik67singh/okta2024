import os
import sys
from enum import Enum
from typing import Dict, Any, Tuple, List, Optional, Union
import json
from ..utils.logger_util import LoggerUtil


logger = LoggerUtil.get_logger(__name__)


class GuardrailService:
    def __init__(self, bedrock_client):
        """
        Initialize the LLM manager.
        """
        self.bedrock_client = bedrock_client
        self.logger = logger
        self.query = None

    def _prepare_guardrail_config(self) -> Optional[Dict[str, Any]]:
        """
        Prepare guardrail configuration if environment variables are set.

        Returns:
            Optional[Dict[str, Any]]: Guardrail configuration or None
        """
        guardrail_id = os.environ.get("GUARDRAIL_IDENTIFIER")
        guardrail_version = os.environ.get("GUARDRAIL_VERSION")

        if not guardrail_id or not guardrail_version:
            self.logger.debug("Guardrail configuration not available")
            return None

        return {
            "guardrailIdentifier": guardrail_id,
            "guardrailVersion": guardrail_version,
        }

    def apply_guardrail_policy(self, content: str, content_type: str) -> str:
        """
        Apply Bedrock guardrail to content.

        Args:
            content: The content to apply guardrails to
            content_type: Either "input" or "output"

        Returns:
            str: Content after guardrail application
        """
        try:
            guardrail_id = os.environ.get("GUARDRAIL_IDENTIFIER")
            guardrail_version = os.environ.get("GUARDRAIL_VERSION")

            if not guardrail_id or not guardrail_version:
                self.logger.debug("Guardrail configuration not available, returning original content")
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

            # Apply the guardrail
            self.logger.debug(f"Applying guardrail to {content_type} content")
            response = self.bedrock_client.apply_guardrail(**request)

            # Check if guardrail was triggered
            action = response.get('action', 'NONE')
            if action == "GUARDRAIL_INTERVENED":
                self.logger.warning(
                    f"Guardrail intervention triggered for {content_type} content: {response.get('actionReason', 'No reason provided')}")

                # Log detailed assessments for debugging
                assessments = response.get('assessments', [])
                if assessments and self.logger.isEnabledFor(10):  # DEBUG level
                    self.logger.debug(f"Guardrail assessments: {json.dumps(assessments, default=str, indent=2)}")

            # Extract modified content from outputs
            outputs = response.get('outputs', [])
            if outputs and 'text' in outputs[0]:
                modified_content = outputs[0]['text']
                return modified_content

            return content

        except Exception as e:
            self.logger.error(f"Error applying guardrail to {content_type} content: {str(e)}")
            # Return original content on error to avoid blocking the flow
            return content

    def _handle_guardrail_intervention(self, response: Dict[str, Any]) -> None:
        """
        Log details if guardrail intervened.

        Args:
            response: Response from Bedrock API
        """
        if response.get('stopReason') == "guardrail_intervened":
            trace = response.get('trace', {})
            self.logger.error("Guardrail trace:")
            self.logger.error(json.dumps(trace.get('guardrail', {}), indent=4))
