from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from observability import get_logger, emit_metric
from pydantic import ValidationError

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Domain exceptions
# ---------------------------------------------------------------------------


class AppError(Exception):
    """Base exception for all application-level errors.

    Subclass this to create domain-specific errors that map to HTTP status
    codes without coupling business logic to the HTTP layer.
    """

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"
    default_message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.__class__.default_message
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "NOT_FOUND"
    default_message = "The requested resource was not found."


class BadRequestError(AppError):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "BAD_REQUEST"
    default_message = "The request was invalid."


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"
    default_message = "The resource already exists."


class UnprocessableError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "UNPROCESSABLE"
    default_message = "The request could not be processed."


class ServiceUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "SERVICE_UNAVAILABLE"
    default_message = "The service is temporarily unavailable."


class TokenExchangeError(AppError):
    """Token exchange with an external IdP failed."""

    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "TOKEN_EXCHANGE_FAILED"
    default_message = "Token exchange failed. Please try again or re-login."


class ConnectorError(AppError):
    """An operation on a third-party connector failed."""

    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "CONNECTOR_ERROR"
    default_message = "Connector operation failed. Please try again."


# ---------------------------------------------------------------------------
# Response helpers
# ---------------------------------------------------------------------------


def _error_body(error_code: str, message: str) -> dict[str, object]:
    return {"error": {"code": error_code, "message": message}}


def _error_response(status_code: int, error_code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=_error_body(error_code, message),
    )


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


def add_exception_handlers(app: FastAPI) -> None:
    """Register all global exception handlers onto the FastAPI app."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "application_error",
            error_code=exc.error_code,
            status_code=exc.status_code,
            message=exc.message,
            path=str(request.url.path),
        )
        emit_metric(
            "APIClientError", 1, unit="Count",
            dimensions={"error_code": exc.error_code, "status_code": str(exc.status_code)},
        )
        return _error_response(exc.status_code, exc.error_code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        logger.info(
            "validation_error",
            path=str(request.url.path),
            errors=errors,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed.",
                    "details": errors,
                }
            },
        )

    @app.exception_handler(ValidationError)
    async def pydantic_error_handler(request: Request, _exc: ValidationError) -> JSONResponse:
        logger.warning("pydantic_validation_error", path=str(request.url.path))
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Data validation failed.",
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            path=str(request.url.path),
            error_class=type(exc).__name__,
        )
        emit_metric("APIServerError", 1,
                    unit="Count",
                    dimensions={"route": getattr(request.scope.get("route"), "path", str(request.url.path))}
        )
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
        )
