"""Generic JSON-over-HTTP test client — no product paths or field names here.

Retries idempotent GET/HEAD/OPTIONS calls on connection errors and 5xx
responses with bounded backoff. Distinguishes, at the exception-type level,
"service unreachable" (connection/timeout) from "service answered wrongly"
(non-2xx or unparsable JSON body) — the two must never be conflated, or a
flaky network hiccup gets reported as a contract breach.
"""

from __future__ import annotations

from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from tdi_ai_testing.services.target import ServiceTarget

_RETRIABLE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_RETRIABLE_STATUSES = (500, 502, 503, 504)


class ServiceUnreachableError(Exception):
    """The service could not be reached — connection error or timeout."""


class ServiceResponseError(Exception):
    """The service responded, but with a non-2xx status or an unparsable body."""

    def __init__(self, message: str, status_code: Optional[int], body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class RestClient:
    """Thin wrapper around ``requests.Session`` built from a :class:`ServiceTarget`."""

    def __init__(self, target: ServiceTarget):
        self.target = target
        self._session = requests.Session()
        self._session.headers.update(target.headers)

        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=_RETRIABLE_STATUSES,
            allowed_methods=_RETRIABLE_METHODS,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)

    def _url(self, path: str) -> str:
        if not self.target.base_url:
            raise ServiceUnreachableError(
                f"Service target '{self.target.name}' has no base_url configured."
            )
        return self.target.base_url.rstrip("/") + "/" + path.lstrip("/")

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        """Issue an HTTP request, raising :class:`ServiceUnreachableError` on
        connection failure or timeout. Any response actually received —
        including a non-2xx one — is returned as-is for the caller/assertion
        layer to inspect.
        """
        kwargs.setdefault("timeout", self.target.timeout_s)
        kwargs.setdefault("verify", self.target.verify_tls)
        try:
            return self._session.request(method, self._url(path), **kwargs)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            raise ServiceUnreachableError(
                f"Could not reach '{self.target.name}' at {self._url(path)}: {exc}"
            ) from exc

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, json: Optional[dict] = None, **kwargs: Any) -> requests.Response:
        return self.request("POST", path, json=json, **kwargs)

    def get_json(self, path: str, **kwargs: Any) -> dict:
        return self._to_json(self.get(path, **kwargs))

    def post_json(self, path: str, json: Optional[dict] = None, **kwargs: Any) -> dict:
        return self._to_json(self.post(path, json=json, **kwargs))

    @staticmethod
    def _to_json(response: requests.Response) -> dict:
        if not 200 <= response.status_code < 300:
            raise ServiceResponseError(
                f"Service responded with status {response.status_code}",
                status_code=response.status_code,
                body=response.text,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise ServiceResponseError(
                f"Service response body is not valid JSON: {exc}",
                status_code=response.status_code,
                body=response.text,
            ) from exc
