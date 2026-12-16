"""
AWS Bedrock Knowledge Base utilities.

Provides helpers for:
- Text extraction from Bedrock retrieval results
- Source URL parsing
- Error formatting
"""

import json
from typing import Any, Dict, List, Optional, Tuple

try:
    from botocore.exceptions import ClientError
    _HAS_BOTOCORE = True
except ImportError:
    _HAS_BOTOCORE = False


def normalize_text(value: Any) -> str:
    """
    TODO: MOVE TO COMMON UTILS MODULE, CHANGE NAME TO json_stringify OR SIMILAR
    Normalize any value to a string.

    Args:
        value: Any value (str, dict, None, etc.)

    Returns:
        String representation
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def extract_parent_text(result: Dict[str, Any]) -> Optional[str]:
    """
    TODO: THIS IS A COMMON UTILITY WHICH SIMPLY CHECKS AND FINDS 1ST MAPPED KEY IN A DICTIONARY, SHOULD BE MOVED TO COMMON UTILS MODULE
    Extract text content from a Bedrock retrieval result.

    Tries multiple metadata keys commonly used for hierarchical chunking:
    - x-amz-bedrock-kb-parent-chunk-text (AWS standard)
    - bedrock_parent_text
    - parent_chunk_text
    - parentText
    - parent_text

    Falls back to content.text if no parent chunk found.

    Args:
        result: Bedrock retrieval result dict

    Returns:
        Extracted text content, or None if not found
    """
    metadata = result.get("metadata") or {}
    parent_keys = (
        "x-amz-bedrock-kb-parent-chunk-text",
        "bedrock_parent_text",
        "parent_chunk_text",
        "parentText",
        "parent_text",
    )

    for key in parent_keys:
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    # Fallback: extract from content.text
    content = result.get("content") or {}
    text = normalize_text(content.get("text")).strip()
    return text or None


def extract_source_url(
    result: Dict[str, Any],
    preferred_domains: Tuple[str, ...] = ()
) -> Optional[str]:
    """
    TODO: THIS IS A COMMON UTILITY WHICH SIMPLY CHECKS AND FINDS 1ST MAPPED KEY IN A DICTIONARY, SHOULD BE MOVED TO COMMON UTILS MODULE
    Extract best source URL from a Bedrock retrieval result.

    Searches multiple metadata keys and location fields for URLs.
    Prefers URLs containing preferred domains (e.g., okta.com, auth0.com).

    Args:
        result: Bedrock retrieval result dict
        preferred_domains: Tuple of domain strings to prefer (e.g., ("okta.com", "auth0.com"))

    Returns:
        Best matching URL, or None if not found
    """
    metadata = result.get("metadata") or {}
    candidate_keys = (
        "x-amz-bedrock-kb-source-uri",
        "source_uri",
        "sourceUrl",
        "source_url",
        "url",
        "webpage_url",
        "original_url",
    )

    urls: List[str] = []

    # Check metadata keys
    for key in candidate_keys:
        value = metadata.get(key)
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            urls.append(value)

    # Check location.webLocation.url
    location = result.get("location") or {}
    web_location = location.get("webLocation") or {}
    web_url = web_location.get("url")
    if isinstance(web_url, str) and web_url.startswith(("http://", "https://")):
        urls.append(web_url)

    # Check all metadata values for URLs
    for value in metadata.values():
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            if value not in urls:  # Avoid duplicates
                urls.append(value)

    # Prefer URLs from trusted domains
    if preferred_domains:
        for url in urls:
            if any(domain in url for domain in preferred_domains):
                return url

    # Return first URL found, or None
    return urls[0] if urls else None


def format_boto_error(exc: Exception) -> Dict[str, Any]:
    """
    Format boto3/botocore errors into structured dict.

    Args:
        exc: Exception from AWS SDK

    Returns:
        Dict with type, code, message, request_id (if available)
    """
    if _HAS_BOTOCORE and isinstance(exc, ClientError):
        error = exc.response.get("Error", {})
        return {
            "type": type(exc).__name__,
            "code": error.get("Code"),
            "message": error.get("Message") or str(exc),
            "request_id": exc.response.get("ResponseMetadata", {}).get("RequestId"),
        }

    return {"type": type(exc).__name__, "message": str(exc)}
