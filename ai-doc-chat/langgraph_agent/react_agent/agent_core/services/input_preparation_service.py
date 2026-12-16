"""Prepare inputs for agent invocation."""
import logging
from typing import Dict, Any
from .s3_document_handler import S3DocumentHandler

logger = logging.getLogger(__name__)


class InputPreparationService:
    """Prepares inputs for agent invocation from state."""
    
    @staticmethod
    def prepare_inputs(state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract and prepare inputs from agent state.
        Injects S3 documents if available.
        
        Args:
            state: Agent state containing messages and optional files
            
        Returns:
            Dictionary with messages and optional files
        """
        messages = list(state.get("messages", []))
        
        # Extract and inject S3 documents if available
        s3_documents = S3DocumentHandler.extract_documents_from_state(state)
        if s3_documents:
            messages = S3DocumentHandler.inject_documents_into_messages(
                messages, s3_documents
            )
        
        # Prepare inputs
        inputs: Dict[str, Any] = {"messages": messages}
        
        # Add files if present (for virtual filesystem)
        if "files" in state:
            inputs["files"] = state["files"]
            logger.info(f"Added {len(state['files'])} files to inputs")
        
        logger.info(f"Prepared inputs with {len(messages)} messages")
        return inputs