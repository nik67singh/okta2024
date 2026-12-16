"""Shared structured-log helper for the rag module."""

from typing import Any

from observability import get_logger

logger = get_logger("main")


def audit(action: str, actor: str, **fields: Any) -> None:
    logger.info("rag_audit", action=action, actor=actor, **fields)
