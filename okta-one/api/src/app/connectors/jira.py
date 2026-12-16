"""Jira Connector — Enables AI agent access to Atlassian Jira."""

from __future__ import annotations

import httpx

from app.connectors.base import AppConnector, ConnectorStatus


class JiraConnector(AppConnector):
    """Connector for Atlassian Jira Cloud."""

    def __init__(self, site: str = "", resource_indicator: str = "") -> None:
        self._site = site
        self._resource_indicator = resource_indicator

    @property
    def id(self) -> str:
        return "jira"

    @property
    def name(self) -> str:
        return "Jira"

    @property
    def icon(self) -> str:
        return "📋"

    @property
    def description(self) -> str:
        return "Project tracking — issues, boards, sprints"

    @property
    def resource_indicator(self) -> str:
        return self._resource_indicator

    @property
    def scopes(self) -> list[str]:
        return [
            "read:jira-work",
            "read:jira-user",
            "write:jira-work",
        ]

    @property
    def base_url(self) -> str:
        return f"https://{self._site}" if self._site else "https://api.atlassian.com"

    async def test_token(self, token: str) -> ConnectorStatus:
        """Test the Jira token by fetching accessible resources then current user."""
        if not token:
            return ConnectorStatus(connected=False, error="No token available")

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resources_resp = await client.get(
                    "https://api.atlassian.com/oauth/token/accessible-resources",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                    },
                )
                if resources_resp.status_code == 200:
                    resources = resources_resp.json()
                    if resources:
                        cloud_id = resources[0].get("id", "")
                        site_name = resources[0].get("name", "Jira")

                        user_resp = await client.get(
                            f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3/myself",
                            headers={
                                "Authorization": f"Bearer {token}",
                                "Accept": "application/json",
                            },
                        )
                        if user_resp.status_code == 200:
                            user = user_resp.json()
                            return ConnectorStatus(
                                connected=True,
                                user_info={
                                    "name": user.get("displayName", "Unknown"),
                                    "email": user.get("emailAddress", ""),
                                    "site": site_name,
                                    "cloud_id": cloud_id,
                                },
                            )

                    return ConnectorStatus(
                        connected=True,
                        user_info={
                            "name": "Connected",
                            "site": resources[0].get("name", "") if resources else "",
                        },
                    )
                return ConnectorStatus(
                    connected=False,
                    error=f"API returned {resources_resp.status_code}",
                )
        except httpx.HTTPError as exc:
            return ConnectorStatus(connected=False, error=str(exc))

    def get_connect_message(self) -> str:
        return (
            "Connect your Jira account to let the AI agent "
            "search issues, create tickets, and track sprints."
        )
