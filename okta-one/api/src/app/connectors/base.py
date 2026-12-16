"""Connector Framework — Base class and registry for external app integrations.

To add a new app connector:
  1. Create a new file in ``connectors/`` (e.g., ``salesforce.py``)
  2. Subclass ``AppConnector``
  3. Register it in ``connectors/__init__.py``
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


class ConnectorUpstreamError(Exception):
    """Raised when a connector's upstream API call fails unexpectedly.

    Covers transport errors and non-success HTTP responses that are not an
    authentication problem.  Routers should surface this as a 502.

    Named to avoid confusion with the unrelated domain exception
    ``app.core.exceptions.ConnectorError`` (an ``AppError`` HTTP mapping); this
    one is a low-level control signal raised by connectors and handled in-router.
    """


class ConnectorTokenRejectedError(ConnectorUpstreamError):
    """Raised when the upstream API rejects the token (HTTP 401/403).

    Signals that the connector token is stale or revoked — the caller should
    re-run the STS exchange (or prompt the user to re-link) and retry.
    """


@dataclass
class ConnectorStatus:
    """Status of a connector for a specific user."""

    connected: bool = False
    token_type: Optional[str] = None
    error: Optional[str] = None
    user_info: Optional[dict] = None


class AppConnector(ABC):
    """Base class for external app connectors.

    Subclass this to add a new app to the framework.  The UI will
    automatically render a card for each registered connector, showing
    connection status and a "Connect" button if not linked.
    """

    @property
    @abstractmethod
    def id(self) -> str:
        """Unique identifier for this connector (e.g., ``'servicenow'``)."""
        ...

    @property
    @abstractmethod
    def name(self) -> str:
        """Display name (e.g., ``'ServiceNow'``)."""
        ...

    @property
    @abstractmethod
    def icon(self) -> str:
        """Emoji icon for the UI (e.g., ``'🔧'``)."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Short description shown in the UI."""
        ...

    @property
    @abstractmethod
    def resource_indicator(self) -> str:
        """Okta Managed Connection resource indicator URI for this connector.

        This is the ``resource`` parameter sent in the STS token exchange request.
        Configure the value in Settings (e.g., ``servicenow_resource_indicator``).
        Return an empty string if not yet configured — the connector will be
        skipped during exchange_all and marked as unconfigured.
        """
        ...

    @property
    def scopes(self) -> list[str]:
        """OAuth scopes to request from the external app."""
        return []

    async def test_token(self, token: str) -> ConnectorStatus:
        """Test if a token works by calling the app's API.

        Override this to provide richer status info (e.g., current user).
        Default just checks if token is non-empty.
        """
        if token:
            return ConnectorStatus(connected=True)
        return ConnectorStatus(connected=False, error="No token available")

    def get_connect_message(self) -> str:
        """Message shown when the user needs to connect this app."""
        return f"Connect your {self.name} account to enable AI agent access."
