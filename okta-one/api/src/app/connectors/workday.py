"""Workday Connector — Enables AI agent access to Workday HR APIs."""

from __future__ import annotations

from app.connectors.base import AppConnector


class WorkdayConnector(AppConnector):
    """Connector for a Workday tenant."""

    def __init__(
        self,
        resource_indicator: str = "",
    ) -> None:
        self._resource_indicator = resource_indicator

    @property
    def id(self) -> str:
        return "workday"

    @property
    def name(self) -> str:
        return "Workday"

    @property
    def icon(self) -> str:
        return "👔"

    @property
    def description(self) -> str:
        return "HR & people data — worker info, org chart, reporting structure"

    @property
    def resource_indicator(self) -> str:
        return self._resource_indicator

    def get_connect_message(self) -> str:
        return (
            "Connect your Workday account to let the AI agent "
            "look up worker info, org structure, and reporting relationships."
        )
