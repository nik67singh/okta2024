"""
Connectors package — Register all app connectors here.

To add a new connector:
  1. Create a file in this directory (e.g., salesforce.py)
  2. Subclass AppConnector from base.py
  3. Import and register it in build_registry() below
"""

from app.connectors.base import AppConnector, ConnectorStatus
from app.connectors.google import GoogleWorkspaceConnector
from app.connectors.jira import JiraConnector
from app.connectors.registry import ConnectorRegistry
from app.connectors.servicenow import ServiceNowConnector
from app.connectors.workday import WorkdayConnector

__all__ = [
    "AppConnector",
    "ConnectorRegistry",
    "ConnectorStatus",
    "GoogleWorkspaceConnector",
    "JiraConnector",
    "ServiceNowConnector",
    "WorkdayConnector",
    "build_registry",
]


def build_registry(settings: object) -> ConnectorRegistry:
    """Build the connector registry with all available connectors.

    Args:
        settings: App Settings instance (from core/config.py)
    """
    registry = ConnectorRegistry()

    registry.register(
        ServiceNowConnector(
            instance=settings.servicenow_instance,  # type: ignore[attr-defined]
            resource_indicator=settings.servicenow_resource_indicator,  # type: ignore[attr-defined]
        ),
    )

    registry.register(
        GoogleWorkspaceConnector(
            resource_indicator=settings.google_resource_indicator,  # type: ignore[attr-defined]
        ),
    )

    registry.register(
        JiraConnector(
            site=settings.jira_site,  # type: ignore[attr-defined]
            resource_indicator=settings.jira_resource_indicator,  # type: ignore[attr-defined]
        ),
    )

    registry.register(
        WorkdayConnector(
            resource_indicator=settings.workday_resource_indicator,  # type: ignore[attr-defined]
        ),
    )

    return registry
