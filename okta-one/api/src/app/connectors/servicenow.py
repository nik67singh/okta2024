"""ServiceNow Connector — Enables AI agent access to ServiceNow APIs.

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. Ticket content fetched here spans IT incidents, HR cases, and T&E
cases (see ``_TicketSource`` / ``get_tickets``); HR-case and free-text
description fields can carry employee personal information, which answers "yes"
to the personal-information question and makes this content Restricted.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from observability import get_logger

from app.connectors.base import (
    AppConnector,
    ConnectorStatus,
    ConnectorTokenRejectedError,
    ConnectorUpstreamError,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class _TicketSource:
    """One ServiceNow table we pull the caller's tickets from.

    ``owner_fields`` are the fields OR-matched against ``gs.getUserID()`` to mean
    "mine"; ``domain`` is the display label surfaced to the client (IT/HR/T&E).

    The remaining fields describe the employee-facing portal deep link for this
    source (see ``_record_url``), which differs per record type: ``portal_path``
    is the portal route (e.g. ``lighthouse`` or ``people``), ``portal_id`` is the
    portal page (``?id=``), and ``extra_params`` are any additional query params
    that page needs (e.g. ``view=sp``).
    """

    table: str
    domain: str
    owner_fields: tuple[str, ...]
    portal_path: str
    portal_id: str
    extra_params: tuple[tuple[str, str], ...] = ()


# Tables queried for "my tickets" — one Table API request per source, merged.
_TICKET_SOURCES: tuple[_TicketSource, ...] = (
    _TicketSource(
        table="incident",
        domain="IT",
        owner_fields=("caller_id", "opened_by"),
        portal_path="lighthouse",
        portal_id="ticket",
    ),
    _TicketSource(
        table="sn_hr_core_case",
        domain="HR",
        owner_fields=("opened_for", "opened_by"),
        portal_path="people",
        portal_id="hrm_ticket_page",
    ),
    _TicketSource(
        table="sn_customerservice_case",
        domain="T&E",
        owner_fields=("opened_by",),
        portal_path="lighthouse",
        portal_id="ticket",
        extra_params=(("view", "sp"),),
    ),
)

# Fields requested from every table (all share the base ``task`` schema).
_TICKET_FIELDS = "number,short_description,description,state,sys_created_on,sys_id"


def _ticket_title(row: dict) -> str:
    """Resolve the display title for a ticket row.

    Some sources (e.g. ``sn_customerservice_case`` cases opened via a catalog
    record producer) leave ``short_description`` blank because the form's
    fields don't map onto it. Fall back to a truncated ``description`` so the
    "My Tickets" header is never blank, matching the truncation already used
    for synthetic escalation tickets (``load_skill.py``).
    """
    short_desc = (row.get("short_description") or "").strip()
    if short_desc:
        return short_desc
    description = (row.get("description") or "").strip()
    if not description:
        return ""
    return description if len(description) <= 160 else description[:157] + "..."


class ServiceNowConnector(AppConnector):
    """Connector for ServiceNow instance."""

    def __init__(self, instance: str, resource_indicator: str = "") -> None:
        self._instance = instance
        self._resource_indicator = resource_indicator

    @property
    def id(self) -> str:
        return "servicenow"

    @property
    def name(self) -> str:
        return "ServiceNow"

    @property
    def icon(self) -> str:
        return "🔧"

    @property
    def description(self) -> str:
        return "IT Service Management — incidents, requests, knowledge base"

    @property
    def resource_indicator(self) -> str:
        return self._resource_indicator

    @property
    def scopes(self) -> list[str]:
        return ["useraccount"]

    @property
    def base_url(self) -> str:
        return f"https://{self._instance}"

    async def test_token(self, token: str) -> ConnectorStatus:
        """Test the ServiceNow token by fetching the current user."""
        if not token:
            return ConnectorStatus(connected=False, error="No token available")

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.base_url}/api/now/ui/user/current_user",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                    },
                )
            if resp.status_code == 200:
                user = resp.json().get("result", {})
                return ConnectorStatus(
                    connected=True,
                    user_info={
                        "name": user.get("user_display_name", "Unknown"),
                        "username": user.get("user_name", "Unknown"),
                    },
                )
            return ConnectorStatus(
                connected=False,
                error=f"API returned {resp.status_code}",
            )
        except httpx.RequestError as exc:
            return ConnectorStatus(connected=False, error=f"Connection error: {exc}")

    def get_connect_message(self) -> str:
        return (
            "Connect your ServiceNow account to let the AI agent "
            "manage incidents, lookup knowledge articles, and more."
        )

    def _record_url(self, source: _TicketSource, sys_id: str) -> str:
        """Build a deep link that opens a record in the employee-facing portal.

        Uses the per-source portal route/page (see ``_TicketSource``) rather than
        the ServiceNow backend UI (``nav_to.do``); the target page differs by
        record type (IT incident, HR case, T&E case). The query string is
        URL-encoded so reserved characters in the table or ``sys_id`` can't
        produce a malformed link or inject extra parameters.
        """
        params = {"id": source.portal_id, "table": source.table, "sys_id": sys_id}
        params.update(source.extra_params)
        return f"{self.base_url}/{source.portal_path}?{urlencode(params)}"

    @staticmethod
    def _build_query(owner_fields: tuple[str, ...], date_filter: str) -> str:
        """Build the ``sysparm_query`` for one table.

        Each ownership field becomes an OR-group ``field=<me> AND recent``
        (``gs.getUserID()`` resolves the caller's sys_id server-side, so this is
        "my tickets" without an extra lookup). ``^NQ`` separates the groups, so
        the result is ``(f1=me AND recent) OR (f2=me AND recent) ...`` — the date
        filter is repeated in each branch. No status clause: every state is
        included (open/in-progress/closed alike).
        """
        groups = [f"{field}=javascript:gs.getUserID()^{date_filter}" for field in owner_fields]
        return "^NQ".join(groups) + "^ORDERBYDESCsys_created_on"

    async def _fetch_source(
        self,
        client: httpx.AsyncClient,
        token: str,
        source: _TicketSource,
        date_filter: str,
        limit: int,
    ) -> list[dict[str, str]]:
        """Fetch and normalize the caller's tickets from a single table.

        Raises ``ConnectorTokenRejectedError`` on 401/403 (a token problem
        affects every table) and ``ConnectorUpstreamError`` on any other
        upstream/transport/parse failure.
        """
        params = {
            "sysparm_query": self._build_query(source.owner_fields, date_filter),
            "sysparm_display_value": "true",
            "sysparm_fields": _TICKET_FIELDS,
            "sysparm_limit": str(limit),
        }

        try:
            resp = await client.get(
                f"{self.base_url}/api/now/table/{source.table}",
                params=params,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                },
            )
        except httpx.RequestError as exc:
            logger.error("ServiceNow tickets request failed", table=source.table, error=str(exc))
            raise ConnectorUpstreamError(f"Connection error: {exc}") from exc

        if resp.status_code in (401, 403):
            logger.info(
                "ServiceNow rejected token while fetching tickets",
                table=source.table,
                status=resp.status_code,
            )
            raise ConnectorTokenRejectedError(f"ServiceNow rejected the token (HTTP {resp.status_code})")

        if resp.status_code != 200:
            logger.error("ServiceNow tickets API error", table=source.table, status=resp.status_code)
            raise ConnectorUpstreamError(f"ServiceNow API returned {resp.status_code}")

        try:
            rows = resp.json().get("result", [])
        except ValueError as exc:
            logger.error(
                "ServiceNow tickets response was not valid JSON",
                table=source.table,
                error=str(exc),
            )
            raise ConnectorUpstreamError("Invalid JSON response from ServiceNow") from exc

        return [
            {
                "number": row.get("number", ""),
                "short_description": _ticket_title(row),
                "description": row.get("description", ""),
                "status": row.get("state", ""),
                "created_at": row.get("sys_created_on", ""),
                "url": self._record_url(source, row.get("sys_id", "")),
                "domain": source.domain,
            }
            for row in rows
        ]

    async def get_tickets(
        self,
        token: str,
        *,
        days: int = 90,
        limit: int = 100,
    ) -> list[dict[str, str]]:
        """Fetch the caller's tickets across all configured tables.

        Pulls "my tickets" — those where the authenticated user matches one of a
        table's ownership fields (resolved server-side via ``gs.getUserID()``) —
        created within the last ``days`` days, regardless of status. See
        ``_TICKET_SOURCES`` for the tables covered (IT incidents, HR cases, T&E
        cases).

        Each source is queried concurrently and the results merged into one list
        of normalized dicts (``number``, ``short_description``, ``description``,
        ``status``, ``created_at``, ``url``, ``domain``), de-duped by number and
        ordered newest first.

        A single table that fails (e.g. not provisioned in this instance) is
        logged and skipped so it never blocks the others; the call only errors
        when the token is rejected or *every* source fails.

        Raises
        ------
        ConnectorTokenRejectedError
            The token was rejected (HTTP 401/403) — stale or revoked.
        ConnectorUpstreamError
            Every source failed with an upstream/transport error.
        """
        if not token:
            raise ConnectorTokenRejectedError("No ServiceNow token available")

        # Compute the window boundary ourselves (UTC) instead of a server-side
        # glide expression. ServiceNow expects "YYYY-MM-DD HH:MM:SS".
        cutoff = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        date_filter = f"sys_created_on>={cutoff}"

        async with httpx.AsyncClient(timeout=15) as client:
            results = await asyncio.gather(
                *(
                    self._fetch_source(client, token, source, date_filter, limit)
                    for source in _TICKET_SOURCES
                ),
                return_exceptions=True,
            )

        collected: list[dict[str, str]] = []
        rejected: list[tuple[_TicketSource, ConnectorTokenRejectedError]] = []
        failed: list[tuple[_TicketSource, BaseException]] = []
        for source, result in zip(_TICKET_SOURCES, results, strict=True):
            if isinstance(result, ConnectorTokenRejectedError):
                rejected.append((source, result))
            elif isinstance(result, BaseException):
                failed.append((source, result))
            else:
                collected.extend(result)

        if collected:
            # At least one table succeeded, so the token is valid. Any rejection
            # or error on another table is table-level (ACL / not provisioned) —
            # log and skip rather than failing the whole request.
            for source, exc in (*rejected, *failed):
                logger.warning(
                    "ServiceNow ticket source failed — skipping",
                    table=source.table,
                    error=str(exc),
                )
        elif rejected:
            # Nothing came back and a table rejected the token — surface it so the
            # router re-exchanges and retries (preferred over a generic error).
            raise rejected[0][1]
        elif failed:
            # Every source failed with a non-token error — surface it instead of
            # masking real failures as an empty ticket list.
            raise ConnectorUpstreamError(f"All ServiceNow ticket sources failed: {failed[0][1]}")

        # Merge across tables: newest first, de-duped by ticket number. A record
        # matching multiple OR-groups can also repeat within a single table.
        # (created_at is the display value; this instance uses a lexically
        # sortable "YYYY-MM-DD HH:MM:SS" format.)
        tickets: list[dict[str, str]] = []
        seen: set[str] = set()
        for row in sorted(collected, key=lambda r: r["created_at"], reverse=True):
            number = row["number"]
            if number in seen:
                continue
            seen.add(number)
            tickets.append(row)
        return tickets
