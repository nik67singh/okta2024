"""
Structured error handling for all MCP servers.

Classifies errors into:
- CLIENT_ERROR: Invalid input, auth failures (client's fault)
- SERVER_ERROR: Internal failures (our fault)
- EXTERNAL_ERROR: Dependency failures (Bedrock, Salesforce API down)
"""

from enum import Enum
from typing import Any, Dict, Optional


class ErrorCategory(Enum):
    CLIENT_ERROR = "client_error"
    SERVER_ERROR = "server_error"
    EXTERNAL_ERROR = "external_error"


class MCPToolError:
    """Structured error response for MCP tools."""

    def __init__(
        self,
        category: ErrorCategory,
        error_code: str,
        message: str,
        retryable: bool = False,
        query_id: Optional[str] = None,
    ):
        self.category = category
        self.error_code = error_code
        self.message = message
        self.retryable = retryable
        self.query_id = query_id

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "status": "error",
            "category": self.category.value,
            "error_code": self.error_code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.query_id:
            result["query_id"] = self.query_id
        return result


def classify_aws_error(exc: Exception) -> MCPToolError:
    """Classify AWS/botocore errors into structured MCP errors."""
    try:
        from botocore.exceptions import ClientError
        if isinstance(exc, ClientError):
            error = exc.response.get("Error", {})
            code = error.get("Code", "UnknownError")
            message = error.get("Message") or str(exc)
            retryable = code in ("ThrottlingException", "TooManyRequestsException", "ServiceUnavailableException")
            return MCPToolError(
                category=ErrorCategory.EXTERNAL_ERROR,
                error_code=code,
                message=message,
                retryable=retryable,
            )
    except ImportError:
        pass

    return MCPToolError(
        category=ErrorCategory.EXTERNAL_ERROR,
        error_code="AWS_ERROR",
        message=str(exc),
    )


def classify_salesforce_error(exc: Exception) -> MCPToolError:
    """Classify Salesforce API errors into structured MCP errors."""
    exc_str = str(exc).lower()

    if "invalid_session_id" in exc_str or "session expired" in exc_str:
        return MCPToolError(
            category=ErrorCategory.EXTERNAL_ERROR,
            error_code="SF_AUTH_EXPIRED",
            message="Salesforce session expired. Re-authentication required.",
            retryable=True,
        )

    if "request_limit_exceeded" in exc_str:
        return MCPToolError(
            category=ErrorCategory.EXTERNAL_ERROR,
            error_code="SF_RATE_LIMIT",
            message="Salesforce API rate limit exceeded.",
            retryable=True,
        )

    if "invalid_field" in exc_str or "malformed_query" in exc_str:
        return MCPToolError(
            category=ErrorCategory.CLIENT_ERROR,
            error_code="SF_INVALID_QUERY",
            message=f"Invalid SOQL/SOSL query: {exc}",
        )

    return MCPToolError(
        category=ErrorCategory.EXTERNAL_ERROR,
        error_code="SF_ERROR",
        message=str(exc),
    )
