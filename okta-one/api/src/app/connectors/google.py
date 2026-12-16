"""Google Workspace Connector — Enables AI agent access to Gmail, Calendar, Drive."""

from __future__ import annotations

import httpx

from app.connectors.base import AppConnector, ConnectorStatus


class GoogleWorkspaceConnector(AppConnector):
    """Connector for Google Workspace (Gmail, Calendar, Drive)."""

    def __init__(self, resource_indicator: str = "") -> None:
        self._resource_indicator = resource_indicator

    @property
    def id(self) -> str:
        return "google"

    @property
    def name(self) -> str:
        return "Google Workspace"

    @property
    def icon(self) -> str:
        return "☁️"

    @property
    def description(self) -> str:
        return "Gmail, Calendar, Drive — email, scheduling, documents"

    @property
    def resource_indicator(self) -> str:
        return self._resource_indicator

    @property
    def scopes(self) -> list[str]:
        return [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/userinfo.profile",
            "https://www.googleapis.com/auth/userinfo.email",
        ]

    @property
    def base_url(self) -> str:
        return "https://www.googleapis.com"

    async def test_token(self, token: str) -> ConnectorStatus:
        """Test the Google token by fetching userinfo."""
        if not token:
            return ConnectorStatus(connected=False, error="No token available")

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code == 200:
                user = resp.json()
                return ConnectorStatus(
                    connected=True,
                    user_info={
                        "name": user.get("name", "Unknown"),
                        "email": user.get("email", ""),
                    },
                )
            return ConnectorStatus(
                connected=False,
                error=f"API returned {resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return ConnectorStatus(connected=False, error=str(exc))

    def get_connect_message(self) -> str:
        return (
            "Connect your Google account to let the AI agent "
            "read emails, check your calendar, and search documents."
        )
