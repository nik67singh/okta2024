import time

import requests
import structlog
from app.auth.config import ServerConfig
from app.auth.manager import AuthManager

logger = structlog.get_logger(__name__)


class ServiceNowClient:
    def __init__(self, config: ServerConfig, auth: AuthManager) -> None:
        self.config = config
        self._auth = auth

    # ── Low-level HTTP methods ─────────────────────────────────────────────

    def get(self, url: str, params: dict | None = None) -> dict:
        return self._request("GET", url, params=params)

    def post(self, url: str, payload: dict) -> dict:
        return self._request("POST", url, payload=payload)

    def patch(self, url: str, payload: dict) -> dict:
        return self._request("PATCH", url, payload=payload)

    def delete(self, url: str) -> None:
        self._request("DELETE", url)

    # ── Table API convenience methods ──────────────────────────────────────

    def create_record(self, table: str, payload: dict) -> dict:
        return self.post(url=self.config.base_url() + table, payload=payload)

    def update_record(self, table: str, sys_id: str, payload: dict) -> dict:
        return self.patch(url=self.config.base_url() + table + f"/{sys_id}", payload=payload)

    def retrieve_records(self, table: str, params: dict) -> dict:
        return self.get(url=self.config.base_url() + table, params=params)

    def submit_record_producer(self, item_sys_id: str, variables: dict) -> dict:
        url = self.config.catalog_base_url() + f"items/{item_sys_id}/submit_producer"
        return self.post(url=url, payload={"variables": variables})

    # ── Internal ───────────────────────────────────────────────────────────

    def _request(
        self,
        method: str,
        url: str,
        payload: dict | None = None,
        params: dict | None = None,
    ) -> dict:
        allowed = {"get": requests.get, "post": requests.post, "patch": requests.patch, "delete": requests.delete}
        http_method = allowed.get(method.lower())
        if http_method is None:
            raise ValueError(f"Unsupported HTTP method: {method}")

        start = time.perf_counter()
        logger.info("ServiceNow request", method=method, url=url)

        kwargs = {
            "url": url,
            "headers": self._auth.get_headers(),
            "timeout": self.config.request_timeout,
        }
        if payload is not None:
            kwargs["json"] = payload
        if params is not None:
            kwargs["params"] = params

        response = http_method(**kwargs)

        duration_ms = int((time.perf_counter() - start) * 1000)
        logger.info("ServiceNow response", method=method, url=url, status=response.status_code, duration_ms=duration_ms)

        if not (200 <= response.status_code < 300):
            raise Exception(
                f"ServiceNow API error: {response.status_code} — {response.text[:500]}"
            )

        if response.status_code == 204 or not response.content:
            return {}

        return response.json()
