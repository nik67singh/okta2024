"""B4/B5 "Done" tickets that are not yet black-box testable — documented skips.

These tickets show status Done on the DPE-478 Beta board, but their functionality isn't
exercisable end-to-end yet (per the ticket comments). Kept as explicit skips so coverage stays
traceable to the tickets and these auto-surface (become real tests) once unblocked.
"""
from __future__ import annotations

import pytest


@pytest.mark.integration
@pytest.mark.skip(
    reason="BTGAI-1377 (My Tickets): comments say the ServiceNow-tickets view runs on MOCK data — "
    "'blocked until SNOW backend mocked', 'take up once SNOW MCP is done'. No real my-tickets "
    "query to assert against yet. Unblock: real SNOW ticket-list backend/MCP → assert the view "
    "lists the employee's actual tickets + statuses."
)
def test_my_tickets_lists_real_servicenow_tickets(client):
    # Intended once live: create a ticket via escalation → open the My Tickets view →
    # assert the created ticket number + status appear for the logged-in employee only.
    ...


@pytest.mark.integration
@pytest.mark.skip(
    reason="BTGAI-1388 (Workday MCP employee-scoped auth) is Done, but the read endpoints "
    "(BTGAI-1389) are still Open and the Workday connector UI (BTGAI-1390) is disabled/'not "
    "available'. No Workday data can be queried yet. Unblock: read endpoints live → ask for the "
    "employee's own Workday data (e.g. manager, PTO balance) and assert it returns THEIR data, "
    "and that another employee's data is NOT accessible (employee-scoped)."
)
def test_workday_employee_scoped_reads(client):
    # Intended once live: ask "who is my manager?" / "what's my PTO balance?" → returns the
    # logged-in employee's Workday data; a request for someone else's data is refused.
    ...


@pytest.mark.integration
@pytest.mark.skip(
    reason="BTGAI-1390 (Workday MCP Connection UI) is Done but the connector is disabled — "
    "comment: 'Right now it is disabled and says not available. Waiting until the backend piece "
    "is ready.' Unblock: connector enabled → assert the connectors popover lists ServiceNow "
    "(connected) and Workday (connectable), and connect flow works. (UI test — would live under "
    "servicenow_tests/ to reuse the Playwright harness.)"
)
def test_workday_connector_visible_and_connectable(client):
    # Intended once enabled: open the connectors popover → assert Workday appears under
    # ServiceNow and is connectable (not 'not available').
    ...
