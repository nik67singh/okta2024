"""Slack notifications for the RAG review queue.

Posts a plain-text alert to a configured webhook (Incoming Webhook or
Workflow Builder webhook trigger) when a data source is submitted for
review. Notifications are best-effort: failures are logged but never
propagate back to the request handler.
"""

import re
from typing import Any, Dict

import httpx

import config
from observability import get_logger
from .models import DataSourceConfig

logger = get_logger("main")

_HTTP_TIMEOUT_SECONDS = 5.0


def _classification(row: DataSourceConfig) -> str:
    return row.classification or "—"


def _owner(row: DataSourceConfig) -> str:
    owners = list(row.owners or [])
    return owners[0] if owners else (row.created_by or "—")


_SECRET_KEY_PATTERN = re.compile(
    r"(token|secret|password|passwd|api[_-]?key|access[_-]?key|client[_-]?secret|auth)",
    re.IGNORECASE,
)


def _format_connector_values(row: DataSourceConfig) -> str:
    """Render the data source's scope JSONB as a `key=value` line.

    `scope` holds non-secret per-source-type config (URLs, IDs, scope
    selectors); secrets belong in `connector_configs.secrets_map`. As a
    defense-in-depth guard, redact any value whose key looks secret-y so a
    misuse doesn't paste a credential into the Slack channel history.
    """
    cv: Dict[str, Any] = row.connector_values or row.scope or {}
    if not isinstance(cv, dict):
        cv = {}
    if not cv:
        return "—"
    parts = []
    for k, v in cv.items():
        rendered = "[redacted]" if _SECRET_KEY_PATTERN.search(k) else v
        parts.append(f"{k}={rendered}")
    return ", ".join(parts)


async def notify_submitted_for_review(row: DataSourceConfig, actor_email: str) -> None:
    """Post a review-queue notification to Slack. Best-effort, never raises."""
    webhook = getattr(config, "SLACK_REVIEW_WEBHOOK_URL", "") or ""
    if not webhook:
        logger.debug("slack_notification_skipped_no_webhook", data_source_id=row.id)
        return

    base_url = (getattr(config, "STUDIO_BASE_URL", "") or "").rstrip("/")
    link = f"{base_url}/udp-rag/sources/{row.id}/edit"

    # Flat payload — one key per Workflow Builder variable. The workflow's
    # "Send a message" step assembles the layout. Each value is forced to a
    # plain string since Workflow Builder text variables expect strings.
    pii_handling = row.pii_handling or "—"
    payload = {
        "name": row.name or "—",
        "source_type": row.connector_type or "—",
        "connector_values": _format_connector_values(row),
        "owner": _owner(row),
        "classification": _classification(row),
        "pii_handling": pii_handling,
        "submitted_by": actor_email or "—",
        "link": link,
        "pii": pii_handling,
    }

    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_SECONDS) as client:
            resp = await client.post(webhook, json=payload)
        if resp.status_code >= 300:
            logger.warning(
                "slack_notification_rejected",
                data_source_id=row.id,
                status_code=resp.status_code,
                body=resp.text[:200],
            )
    except Exception as exc:
        logger.warning("slack_notification_failed", data_source_id=row.id, error=str(exc))
