#!/usr/bin/env python3
"""Ask Okta to mint a ServiceNow token for the current user (end-to-end check).

This reproduces api/src/app/services/sts_token_exchange.py as a self-contained
script so we can verify the Okta -> ServiceNow STS exchange independently of the
deployed API:

  1. OIDC Authorization Code + PKCE login (browser) -> capture the *id_token*
     (the evals auth helper keeps only the access_token, which STS cannot use).
  2. Build an RFC 7523 client assertion signed with OKTA_PRIVATE_JWK.
  3. POST /oauth2/v1/token (grant_type=token-exchange) with the ServiceNow
     resource indicator -> does Okta return a ServiceNow access_token?
  4. If yes, call the ServiceNow instance with that token to prove it is live.

Config is read from api/.env.local. No secrets or full tokens are printed.

Run:
    cd backend/agent && source .venv/bin/activate
    python evals/sts_servicenow_check.py
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets
import time
import urllib.parse
import uuid
import webbrowser
from pathlib import Path

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

# ── OAuth STS URNs (copied verbatim from the api service) ─────────────────────
_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:token-exchange"
_REQUESTED_TOKEN_TYPE = "urn:okta:params:oauth:token-type:oauth-sts"
_SUBJECT_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:id_token"
_CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
_ASSERTION_TTL_SECONDS = 300

_REDIRECT_PORT = 8080
_REDIRECT_URI = f"http://localhost:{_REDIRECT_PORT}/authorization-code/callback"
_SCOPES = "openid profile email offline_access"

_ENV_LOCAL = Path(__file__).resolve().parents[3] / "api" / ".env.local"


# ── Config loading ────────────────────────────────────────────────────────────
def _load_env_local() -> dict[str, str]:
    """Parse the KEY=VALUE pairs we need out of api/.env.local."""
    if not _ENV_LOCAL.exists():
        raise SystemExit(f"[cfg] Cannot find {_ENV_LOCAL}")
    wanted = {
        "OKTA_DOMAIN",
        "OKTA_CLIENT_ID",
        "OKTA_CLIENT_SECRET",
        "OKTA_PRINCIPAL_ID",
        "OKTA_PRIVATE_JWK",
        "SERVICENOW_RESOURCE_INDICATOR",
        "SERVICENOW_INSTANCE",
    }
    out: dict[str, str] = {}
    for raw in _ENV_LOCAL.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        if key in wanted:
            out[key] = val.strip()
    missing = wanted - out.keys()
    if missing:
        raise SystemExit(f"[cfg] Missing keys in .env.local: {sorted(missing)}")
    return out


def _b64url_json(segment: str) -> dict:
    """Decode one base64url JWT segment into a dict (claims/header preview)."""
    padded = segment + "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


# ── Step 1: OIDC login capturing the id_token ─────────────────────────────────
def _login_get_id_token(cfg: dict[str, str]) -> str:
    issuer = cfg["OKTA_DOMAIN"].rstrip("/")
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)

    auth_url = f"{issuer}/oauth2/v1/authorize?" + urllib.parse.urlencode(
        {
            "client_id": cfg["OKTA_CLIENT_ID"],
            "response_type": "code",
            "scope": _SCOPES,
            "redirect_uri": _REDIRECT_URI,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    token_url = f"{issuer}/oauth2/v1/token"
    captured: list[str | None] = [None]

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in qs and qs.get("state", [None])[0] == state:
                captured[0] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h1>Login OK</h1><p>You can close this tab.</p>")
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Login failed")

        def log_message(self, *_a):  # noqa: N802
            pass

    srv = http.server.HTTPServer(("127.0.0.1", _REDIRECT_PORT), _Handler)
    srv.timeout = 180
    print(f"[auth] Opening browser for Okta login...\n[auth] If it doesn't open: {auth_url}\n")
    webbrowser.open(auth_url)
    srv.handle_request()
    srv.server_close()
    if not captured[0]:
        raise SystemExit("[auth] No authorization code received (timed out?)")

    data = {
        "grant_type": "authorization_code",
        "code": captured[0],
        "redirect_uri": _REDIRECT_URI,
        "client_id": cfg["OKTA_CLIENT_ID"],
        "code_verifier": verifier,
        "client_secret": cfg["OKTA_CLIENT_SECRET"],
    }
    resp = httpx.post(token_url, data=data, timeout=15.0)
    if resp.status_code != 200:
        raise SystemExit(f"[auth] Token exchange failed ({resp.status_code}): {resp.text}")
    body = resp.json()
    id_token = body.get("id_token")
    if not id_token:
        raise SystemExit("[auth] No id_token in response (is 'openid' scope granted?)")
    claims = _b64url_json(id_token.split(".")[1])
    print(f"[auth] id_token acquired for sub={claims.get('sub')} email={claims.get('email')}")
    return id_token


# ── Step 2: client assertion (mirror of build_client_assertion) ───────────────
def _build_client_assertion(cfg: dict[str, str]) -> str:
    now = int(time.time())
    token_endpoint = f"{cfg['OKTA_DOMAIN'].rstrip('/')}/oauth2/v1/token"
    jwk = json.loads(cfg["OKTA_PRIVATE_JWK"])
    private_key = RSAAlgorithm.from_jwk(json.dumps(jwk, sort_keys=True))
    payload = {
        "iss": cfg["OKTA_PRINCIPAL_ID"],
        "sub": cfg["OKTA_PRINCIPAL_ID"],
        "aud": token_endpoint,
        "iat": now,
        "exp": now + _ASSERTION_TTL_SECONDS,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(
        payload, private_key, algorithm="RS256", headers={"kid": jwk.get("kid"), "alg": "RS256"}
    )


# ── Step 3: STS token-exchange (mirror of exchange) ───────────────────────────
def _sts_exchange(cfg: dict[str, str], id_token: str) -> dict:
    token_endpoint = f"{cfg['OKTA_DOMAIN'].rstrip('/')}/oauth2/v1/token"
    request_data = {
        "grant_type": _GRANT_TYPE,
        "requested_token_type": _REQUESTED_TOKEN_TYPE,
        "subject_token": id_token,
        "subject_token_type": _SUBJECT_TOKEN_TYPE,
        "client_assertion_type": _CLIENT_ASSERTION_TYPE,
        "client_assertion": _build_client_assertion(cfg),
        "resource": cfg["SERVICENOW_RESOURCE_INDICATOR"],
    }
    resp = httpx.post(
        token_endpoint,
        data=request_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20.0,
    )
    try:
        body = resp.json()
    except Exception:
        body = {"_raw": resp.text}
    return {"status": resp.status_code, "body": body}


# ── Step 4: prove the ServiceNow token works (mirror of test_token) ───────────
def _test_servicenow_token(cfg: dict[str, str], token: str) -> None:
    base = f"https://{cfg['SERVICENOW_INSTANCE']}"
    resp = httpx.get(
        f"{base}/api/now/ui/user/current_user",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        timeout=15.0,
    )
    print(f"[snow] GET current_user -> HTTP {resp.status_code}")
    if resp.status_code == 200:
        user = resp.json().get("result", {})
        print(
            f"[snow] ✅ ServiceNow accepted the token. "
            f"user={user.get('user_display_name')} ({user.get('user_name')})"
        )
    else:
        print(f"[snow] ❌ ServiceNow rejected the token: {resp.text[:300]}")


def main() -> None:
    cfg = _load_env_local()
    print(f"[cfg] Okta org : {cfg['OKTA_DOMAIN']}")
    print(f"[cfg] SNOW res : {cfg['SERVICENOW_RESOURCE_INDICATOR']}")
    print(f"[cfg] SNOW inst: {cfg['SERVICENOW_INSTANCE']}\n")

    id_token = _login_get_id_token(cfg)
    print("\n[sts] Asking Okta to mint a ServiceNow token via token-exchange...")
    result = _sts_exchange(cfg, id_token)
    status, body = result["status"], result["body"]

    if status == 200 and body.get("access_token"):
        tok = body["access_token"]
        print(f"[sts] ✅ Okta returned a ServiceNow token (len={len(tok)}, type={body.get('token_type')})")
        print("\n[snow] Verifying the token against the ServiceNow instance...")
        _test_servicenow_token(cfg, tok)
    elif body.get("error") == "interaction_required":
        print("[sts] ⚠️  Okta says CONSENT REQUIRED before a token can be issued.")
        print(f"[sts]     Visit: {body.get('interaction_uri')}")
    else:
        print(f"[sts] ❌ STS exchange failed (HTTP {status}).")
        print(f"[sts]     error={body.get('error')} desc={body.get('error_description')}")
        print(f"[sts]     raw={json.dumps(body)[:400]}")


if __name__ == "__main__":
    main()
