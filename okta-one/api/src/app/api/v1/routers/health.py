"""Health router — service health checks."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from observability import get_logger


router = APIRouter()
logger = get_logger(__name__)


@router.get(
    "/health",
    summary="Application health",
    description="Returns a 200 OK for uptime monitors and dashboards.",
)
async def health() -> JSONResponse:
    """Health check endpoint for uptime monitoring."""
    return JSONResponse({"status": "ok"})
