"""GitHub App authentication and a small read-only API client. Plain stdlib +
boto3 + PyJWT — no Reflex imports.

Flow: the App's private key signs a short-lived JWT (RS256, <=10 min); the JWT
is exchanged for an installation access token (valid 1 hour, scoped to the
repos and permissions the App was installed with). Every API call uses that
token. The token is cached and refreshed shortly before it expires.

Credentials live in one Secrets Manager secret (TDI_GITHUB_APP_SECRET_ARN):
    {"app_id": "123456", "private_key": "-----BEGIN RSA PRIVATE KEY-----\\n...", "installation_id": "7654321"}
"installation_id" is optional: when absent it is looked up from the App itself
(GET /app/installations), which works while the App has a single installation.
Locally, set TDI_GITHUB_APP_SECRET_ARN and AWS_PROFILE; the same code path runs.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

import boto3
import jwt

API = "https://api.github.com"
REGION = os.environ.get("AWS_REGION", "us-west-2")
API_VERSION = "2022-11-28"

# Refresh the installation token this long before GitHub says it expires.
REFRESH_MARGIN_SECONDS = 300

_lock = threading.Lock()
_credentials: dict | None = None
_token = ""
_token_expires_at = 0.0


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status


class AppNotInstalled(GitHubError):
    """The App exists but has no installation (the org hasn't approved/installed it)."""


def is_configured() -> bool:
    return bool(os.environ.get("TDI_GITHUB_APP_SECRET_ARN"))


def _load_credentials() -> dict:
    global _credentials
    if _credentials is None:
        arn = os.environ["TDI_GITHUB_APP_SECRET_ARN"]
        # Client created per call, not at import (same reason as s3_reports._client).
        secret = boto3.client("secretsmanager", region_name=REGION).get_secret_value(SecretId=arn)
        data = json.loads(secret["SecretString"])
        # Secrets pasted through the console often carry literal "\n" instead of newlines.
        data["private_key"] = data["private_key"].replace("\\n", "\n")
        _credentials = data
    return _credentials


def _app_jwt(creds: dict) -> str:
    now = int(time.time())
    # iat is backdated 60 s to tolerate clock drift; exp must be <= 10 min out.
    payload = {"iat": now - 60, "exp": now + 540, "iss": str(creds["app_id"])}
    return jwt.encode(payload, creds["private_key"], algorithm="RS256")


def _request(method: str, path: str, bearer: str, params: dict | None = None, body: dict | None = None) -> dict:
    url = API + path
    if params:
        url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    req = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {bearer}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": "tdi-devprod-portal",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}  # 204 (e.g. workflow dispatch) has no body
    except urllib.error.HTTPError as e:
        raise GitHubError(e.code, e.read().decode("utf-8", "ignore")[:300]) from None


def _installation_id(creds: dict, app_jwt: str) -> str:
    # A placeholder left in the secret (not all digits) counts as absent.
    if str(creds.get("installation_id", "")).isdigit():
        return str(creds["installation_id"])
    found = _request("GET", "/app/installations", app_jwt)
    if not found:
        raise AppNotInstalled(0, "the GitHub App is not installed on any account or repo yet")
    if len(found) != 1:
        logins = [i["account"]["login"] for i in found]
        raise GitHubError(
            0, f"expected exactly one installation of this App, found {len(found)} ({logins}); set installation_id in the secret"
        )
    creds["installation_id"] = str(found[0]["id"])  # cached with the credentials
    return creds["installation_id"]


def installation_token() -> str:
    """A valid installation access token, minted or refreshed as needed."""
    global _token, _token_expires_at
    with _lock:
        if _token and time.time() < _token_expires_at - REFRESH_MARGIN_SECONDS:
            return _token
        creds = _load_credentials()
        app_jwt = _app_jwt(creds)
        data = _request("POST", f"/app/installations/{_installation_id(creds, app_jwt)}/access_tokens", app_jwt)
        _token = data["token"]
        # expires_at is ISO 8601 UTC, e.g. 2026-10-09T18:30:00Z
        _token_expires_at = datetime.fromisoformat(data["expires_at"]).timestamp()
        return _token


def get(path: str, params: dict | None = None) -> dict:
    return _request("GET", path, installation_token(), params)


# --- Read-only helpers (Metadata + Actions: read) -------------------------------

def repo(full_name: str) -> dict:
    """Repo metadata. full_name is "owner/name"."""
    return get(f"/repos/{full_name}")


def workflows(full_name: str) -> list[dict]:
    return get(f"/repos/{full_name}/actions/workflows")["workflows"]


def file_text(full_name: str, path: str, ref: str = "") -> str:
    """A file's text at a ref (default branch when empty). Needs Contents: read."""
    import base64
    data = get(f"/repos/{full_name}/contents/{path}", {"ref": urllib.parse.quote(ref, safe="")} if ref else None)
    return base64.b64decode(data["content"]).decode("utf-8", "replace")


def workflow_runs(full_name: str, per_page: int = 30, branch: str = "", status: str = "") -> list[dict]:
    params = {"per_page": per_page}
    if branch:
        params["branch"] = branch
    if status:
        params["status"] = status
    return get(f"/repos/{full_name}/actions/runs", params)["workflow_runs"]


def run_jobs(full_name: str, run_id: int) -> list[dict]:
    return get(f"/repos/{full_name}/actions/runs/{run_id}/jobs")["jobs"]


# --- Write helpers (Actions: read & write) --------------------------------------

def dispatch_workflow(full_name: str, workflow_id: int, ref: str, inputs: dict | None = None) -> None:
    """Start a workflow_dispatch run. GitHub answers 204 with no run id, so the
    new run only shows up on the next runs refresh. The workflow's YAML must have
    `on: workflow_dispatch`, else GitHub returns 422."""
    body: dict = {"ref": ref}
    if inputs:
        body["inputs"] = inputs
    _request("POST", f"/repos/{full_name}/actions/workflows/{workflow_id}/dispatches", installation_token(), body=body)
