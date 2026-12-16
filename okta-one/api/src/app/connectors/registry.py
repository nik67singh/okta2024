"""Connector Registry — Auto-discovers and manages all app connectors."""

from __future__ import annotations

from typing import Optional

from app.connectors.base import AppConnector


class ConnectorRegistry:
    """Registry of all available app connectors.

    Usage::

        registry = ConnectorRegistry()
        registry.register(ServiceNowConnector())
        registry.register(GoogleWorkspaceConnector())

        for connector in registry.all():
            print(connector.name)
    """

    def __init__(self) -> None:
        self._connectors: dict[str, AppConnector] = {}

    def register(self, connector: AppConnector) -> None:
        """Register a new connector."""
        if connector.id in self._connectors:
            raise ValueError(f"Connector '{connector.id}' is already registered")
        self._connectors[connector.id] = connector

    def get(self, connector_id: str) -> Optional[AppConnector]:
        """Get a connector by ID."""
        return self._connectors.get(connector_id)

    def all(self) -> list[AppConnector]:
        """Get all registered connectors."""
        return list(self._connectors.values())

    def ids(self) -> list[str]:
        """Get all connector IDs."""
        return list(self._connectors.keys())

    def __len__(self) -> int:
        return len(self._connectors)

    def __iter__(self):  # noqa: ANN204
        return iter(self._connectors.values())
