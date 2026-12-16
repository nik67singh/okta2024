"""Handle S3 document extraction and formatting for Bedrock."""
import base64
import logging
import re
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


class S3DocumentHandler:
    """Extracts and formats S3 documents from Kendra results for Bedrock API."""
    
    SUPPORTED_FORMATS = {
        "xlsx": "xlsx",
        "xls": "xlsx",
        "csv": "csv"
    }
    
    @staticmethod
    def extract_documents_from_state(state: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract S3 document references from Kendra results in state.
        Formats them for Bedrock Converse API.
        
        Args:
            state: Agent state containing kendra_results
            
        Returns:
            List of S3 document references formatted for Bedrock
        """
        kendra_results = state.get("kendra_results", [])
        if not kendra_results:
            logger.info("No Kendra results found in state")
            return []
        
        documents = []
        for doc in kendra_results:
            if not (doc.get("has_s3_document") and doc.get("s3_uri")):
                continue
            file_type = doc.get("file_type", "").lower()
            format_type = S3DocumentHandler.SUPPORTED_FORMATS.get(file_type)
            
            if not format_type:
                logger.warning(
                    f"Unsupported S3 document format: {file_type} for {doc.get('title')}"
                )
                continue
            
            # Decode base64 content
            try:
                content_bytes = base64.b64decode(doc.get("content_base64", ""))
            except Exception as e:
                logger.error(f"Failed to decode base64 content for {doc.get('title')}: {e}")
                continue
            
            documents.append({
                "name": S3DocumentHandler._sanitize_name(doc.get("title", "document")),
                "format": format_type,
                "source": {
                    "bytes": content_bytes
                }
            })
        
        logger.info(f"Extracted {len(documents)} S3 documents for Bedrock ")
        return documents
    
    @staticmethod
    def _sanitize_name(name: str) -> str:
        """
        Sanitize document name for AWS Bedrock requirements.
        Only alphanumeric, whitespace, hyphens, parentheses, square brackets.
        
        Args:
            name: Original document name
            
        Returns:
            Sanitized document name
        """
        # Replace invalid characters with underscore
        sanitized = re.sub(r'[^a-zA-Z0-9\s\-\(\)\[\]]', '_', name)
        
        # Replace multiple consecutive whitespace with single space
        sanitized = re.sub(r'\s+', ' ', sanitized).strip()
        
        return sanitized or "document"
    
    @staticmethod
    def inject_documents_into_messages(
        messages: List[Any],
        documents: List[Dict[str, Any]]
    ) -> List[Any]:
        """
        Inject S3 documents into message content as file blocks.
        
        Args:
            messages: List of conversation messages
            documents: List of S3 document references
            
        Returns:
            Messages with documents injected
        """
        if not documents:
            return messages
        
        from langchain_core.messages import HumanMessage
        
        # Convert documents to file blocks
        file_blocks = [
            {
                "type": "document",
                "document": {
                    "name": doc["name"],
                    "format": doc["format"],
                    "source": doc["source"]
                }
            }
            for doc in documents
        ]
        
        logger.info(f"Injecting {len(file_blocks)} documents into messages")
        
        # Find last user message or create new one
        messages = list(messages)
        
        if messages and isinstance(messages[-1], HumanMessage):
            # Append to existing user message
            last_msg = messages[-1]
            
            if isinstance(last_msg.content, str):
                new_content = [
                    {"type": "text", "text": last_msg.content}
                ] + file_blocks
            elif isinstance(last_msg.content, list):
                new_content = last_msg.content + file_blocks
            else:
                new_content = file_blocks
            
            messages[-1] = HumanMessage(content=new_content)
        else:
            # Create new user message with documents
            messages.append(HumanMessage(content=[
                {"type": "text", "text": "Please analyze the attached documents."}
            ] + file_blocks))
        
        return messages