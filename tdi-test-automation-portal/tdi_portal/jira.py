"""Jira Cloud client for the Dashboard's Create JIRA button. Plain stdlib +
boto3, no Reflex imports (same shape as github_app.py).

Credentials live in one Secrets Manager secret (TDI_JIRA_SECRET_ARN), a service
account's email and API token:
    {"Jira_Username": "svc-...@okta.com", "Jira_APIToken": "...", "Note": "..."}
Tickets are filed in TDI_JIRA_PROJECT_KEY. Locally, set both variables and
AWS_PROFILE; the same code path runs.
"""

import base64
import json
import os
import re
import threading
import urllib.error
import urllib.request

import boto3

SITE = "https://oktainc.atlassian.net"
REGION = os.environ.get("AWS_REGION", "us-west-2")

_lock = threading.Lock()
_credentials: dict | None = None


class JiraError(Exception):
    def __init__(self, status: int | None, message: str, *, not_created: bool = False):
        super().__init__(f"Jira API {status}: {message}" if status is not None else message)
        self.status = status
        # Only explicit pre-submit failures/rejections may release a reservation.
        self.not_created = not_created


def is_configured() -> bool:
    return bool(os.environ.get("TDI_JIRA_SECRET_ARN") and os.environ.get("TDI_JIRA_PROJECT_KEY"))


def _load_credentials() -> dict:
    global _credentials
    with _lock:
        if _credentials is None:
            # Client created per call, not at import (same reason as github_app).
            secret = boto3.client("secretsmanager", region_name=REGION).get_secret_value(
                SecretId=os.environ["TDI_JIRA_SECRET_ARN"])
            _credentials = json.loads(secret["SecretString"])
        return _credentials


def _request(method: str, path: str, body: dict | None = None) -> dict:
    try:
        creds = _load_credentials()
        basic = base64.b64encode(f"{creds['Jira_Username']}:{creds['Jira_APIToken']}".encode()).decode()
        req = urllib.request.Request(
            SITE + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Basic {basic}",
                "Accept": "application/json",
                **({"Content-Type": "application/json"} if body is not None else {}),
            },
        )
    except Exception as e:  # noqa: BLE001 - no Jira request has been sent yet
        raise JiraError(None, f"Jira request wasn't sent: {e}", not_created=True) from None
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        # A timeout/server error may follow a committed POST. Only documented
        # validation/authentication rejections establish that nothing was created.
        not_created = e.code in {400, 401, 403, 422}
        try:
            # The body can echo request fields; never include the Authorization header.
            message = e.read().decode("utf-8", "ignore")[:300]
        except Exception:  # noqa: BLE001 - keep the status even if its body cannot be read
            message = "Error response couldn't be read."
        raise JiraError(e.code, message, not_created=not_created) from None


def _adf(text: str) -> dict:
    """Plain text as an Atlassian Document Format body (one paragraph per line)."""
    paragraphs = [{"type": "paragraph", "content": [{"type": "text", "text": line}]}
                  for line in text.split("\n") if line.strip()]
    return {"type": "doc", "version": 1, "content": paragraphs or [{"type": "paragraph", "content": []}]}


def create_bug(summary: str, description: str, labels: list[str] | None = None) -> str:
    """File a Bug in the configured project and return its key (e.g. "DPE-123")."""
    try:
        fields = {
            "project": {"key": os.environ["TDI_JIRA_PROJECT_KEY"]},
            "issuetype": {"name": "Bug"},
            # Jira rejects summaries over 255 characters and any newline in one.
            "summary": " ".join(summary.split())[:255],
            "description": _adf(description),
        }
        if labels:
            fields["labels"] = labels
    except Exception as e:  # noqa: BLE001 - preparation failed before submission
        raise JiraError(None, f"Jira request wasn't sent: {e}", not_created=True) from None
    result = _request("POST", "/rest/api/3/issue", {"fields": fields})
    key = result.get("key") if isinstance(result, dict) else None
    if not isinstance(key, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*-[0-9]+", key):
        raise JiraError(None, "Jira returned no valid issue key; the ticket may have been created.")
    return key
