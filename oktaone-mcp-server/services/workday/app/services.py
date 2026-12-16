from __future__ import annotations

import time
import urllib.parse
from collections import OrderedDict

import requests
import structlog

from app.auth.config import ServerConfig
from app.auth.manager import AuthManager
from app.soap import SoapOperation, WorkdayFault, build_envelope, unwrap_body

logger = structlog.get_logger(__name__)


class WorkdayAPIError(RuntimeError):
    """Wraps any non-success outcome from a Workday SOAP call."""


class WorkdayClient:
    """Generic Workday SOAP client.

    Tools call `execute(op)` with a SoapOperation instance. The client
    wraps the operation's body in an envelope, posts to the per-service
    endpoint, and hands the response element back to the operation for
    parsing. No operation-specific code lives here.
    """

    def __init__(self, config: ServerConfig, auth: AuthManager) -> None:
        self.config = config
        self._auth = auth
        self._employee_id_by_email_cache: OrderedDict[str, str] = OrderedDict()
        self._employee_id_cache_max = 2000

    def execute(self, op: SoapOperation) -> dict:
        body = op.build_body(self.config.wsdl_version)
        envelope = build_envelope(body)
        url = self.config.soap_endpoint(op.service)
        headers = self._auth.get_headers(soap_action=op.soap_action)

        start = time.perf_counter()
        logger.info(
            "Workday SOAP request",
            service=op.service,
            operation=op.operation,
            url=url,
        )

        try:
            response = requests.post(
                url=url,
                data=envelope,
                headers=headers,
                timeout=self.config.request_timeout,
            )
        except requests.RequestException as e:
            raise WorkdayAPIError(f"Request to Workday failed: {e}") from e

        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "Workday SOAP response",
            service=op.service,
            operation=op.operation,
            status=response.status_code,
            duration_ms=duration_ms,
        )

        if response.status_code >= 500:
            # Workday usually returns SOAP faults with 500. Try to parse the
            # body for a Fault element first; fall back to raw text.
            try:
                unwrap_body(response.content)
            except WorkdayFault as fault:
                raise WorkdayAPIError(str(fault)) from fault
            raise WorkdayAPIError(
                f"Workday {response.status_code}: {response.text[:500]}"
            )

        if not (200 <= response.status_code < 300):
            raise WorkdayAPIError(
                f"Workday {response.status_code}: {response.text[:500]}"
            )

        try:
            response_element = unwrap_body(response.content)
        except WorkdayFault as fault:
            raise WorkdayAPIError(str(fault)) from fault

        return op.parse_response(response_element)

    # ── REST helpers ─────────────────────────────────────────────────────────

    def rest_get(self, url: str, params: dict | None = None) -> dict:
        headers = self._auth.get_rest_headers()
        start = time.perf_counter()
        logger.info("Workday REST GET", url=url)
        try:
            response = requests.get(
                url=url,
                headers=headers,
                params=params,
                timeout=self.config.request_timeout,
            )
        except requests.RequestException as e:
            raise WorkdayAPIError(f"Workday REST request failed: {e}") from e

        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info("Workday REST response", status=response.status_code, duration_ms=duration_ms)

        if not (200 <= response.status_code < 300):
            raise WorkdayAPIError(f"Workday REST {response.status_code}: {response.text[:500]}")

        return response.json()

    def get_time_off_balances(self, employee_id: str) -> list[dict]:
        """Return time-off plan balances via the absenceManagement REST API.

        Endpoint: /absenceManagement/v5/{tenant}/balances?worker=Employee_ID={id}
        Returns descriptor (absence plan name) and quantity (hours remaining).
        """
        url = self.config.rest_endpoint(
            "absenceManagement", "v5", "balances"
        )
        result = self.rest_get(
            url,
            params={"worker": f"Employee_ID={employee_id}", "limit": "100"},
        )
        plans = []
        for item in result.get("data", []):
            absence_plan = item.get("absencePlan") or {}
            unit_obj = item.get("unit") or {}
            plans.append({
                "descriptor": absence_plan.get("descriptor"),
                "balance": item.get("quantity"),
                "unit_of_time": unit_obj.get("descriptor"),
                "plan_wid": absence_plan.get("id"),
            })
        return plans

    def get_current_worker_wid(self) -> str:
        """Resolve the caller's *worker* WID from the X-App-Token.

        The Common API `/workers/me` returns the worker tied to the
        authenticated Workday access token. This is the worker WID — a
        different instance from the OAuth account WID carried in the token's
        `sub`, which Workday rejects when used as a worker reference.
        """
        url = self.config.rest_endpoint("common", "v1", "workers/me")
        result = self.rest_get(url)
        wid = result.get("id")
        if not wid:
            raise WorkdayAPIError("Workday /workers/me returned no worker id")
        return wid

    def get_current_employee_id(self, cache_key: str) -> str:
        """Resolve the caller's Employee_ID from the X-App-Token.

        Chains two REST calls the integration is authorized for:
          1. /common/v1/{tenant}/workers/me      -> worker WID
          2. /staffing/v6/{tenant}/workers/{wid} -> workerId (the Employee_ID)
        Deliberately avoids the Get_Workers SOAP op and the Get_Worker_by_Email
        RaaS report — the ISU behind the X-App-Token is not granted either, and
        both fail with "task submitted is not authorized". Cached under
        ``cache_key`` (the caller's email) with FIFO eviction.
        """
        if cache_key in self._employee_id_by_email_cache:
            return self._employee_id_by_email_cache[cache_key]

        wid = self.get_current_worker_wid()
        url = self.config.rest_endpoint("staffing", "v6", f"workers/{wid}")
        result = self.rest_get(url)
        employee_id = result.get("workerId")
        if not employee_id:
            raise WorkdayAPIError(f"Workday staffing returned no workerId for worker WID {wid}")

        if len(self._employee_id_by_email_cache) >= self._employee_id_cache_max:
            self._employee_id_by_email_cache.popitem(last=False)
        self._employee_id_by_email_cache[cache_key] = employee_id
        return employee_id

    def get_eligible_absence_types(self, employee_id: str) -> list[dict]:
        """Return eligible absence types for a worker via the REST absenceManagement API.

        Descriptor → WID mapping is returned so callers can show human-readable
        names to users while passing IDs into SOAP operations.

        The worker is addressed as Employee_ID={employee_id} (URL-encoded) in the
        REST path segment, which is the standard Workday compound-ID format.
        """
        worker_ref = urllib.parse.quote(f"Employee_ID={employee_id}", safe="")
        url = self.config.rest_endpoint(
            "absenceManagement", "v5", f"workers/{worker_ref}/eligibleAbsenceTypes"
        )
        result = self.rest_get(url, params={"limit": "100"})
        return result.get("data", [])
