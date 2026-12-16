"""
Get a real signed user access token from Okta via authorization code flow.

Opens your browser, completes login, catches the callback on localhost:9999,
exchanges the code for tokens, and prints the access token ready to paste
into test_okta_token_exchange.py --user-token.

One-time setup: add http://localhost:9999/callback to the linked web app's
redirect URIs in Okta admin → Applications → rag-demo-streamlit → General.

Usage:
  python scripts/get_user_token.py
  python scripts/get_user_token.py --scope "openid profile rag:search"
"""
import argparse
import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import boto3
import httpx

OKTA_ISSUER    = "https://ooo-ai.oktapreview.com/oauth2/ausx1mhu6rIFNZvVf1d7"
CLIENT_ID      = "0oawvz36w3veTi3nb1d7"
REDIRECT_URI   = "http://localhost:9999/callback"
SM_SECRET_NAME = "rag-demo/webapp-client-secret"


def _get_client_secret() -> str:
    profile = os.environ.get("AWS_PROFILE", "050752611625_PowerUser")
    region  = os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
    sm = boto3.session.Session(profile_name=profile, region_name=region).client("secretsmanager")
    return sm.get_secret_value(SecretId=SM_SECRET_NAME)["SecretString"].strip()


def _pkce() -> tuple[str, str]:
    verifier  = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    return verifier, challenge


def _build_authorize_url(challenge: str, state: str, scope: str) -> str:
    params = urllib.parse.urlencode({
        "client_id":             CLIENT_ID,
        "response_type":         "code",
        "scope":                 scope,
        "redirect_uri":          REDIRECT_URI,
        "state":                 state,
        "code_challenge":        challenge,
        "code_challenge_method": "S256",
    })
    return f"{OKTA_ISSUER}/v1/authorize?{params}"


def _exchange_code(code: str, verifier: str, client_secret: str) -> dict:
    resp = httpx.post(
        f"{OKTA_ISSUER}/v1/token",
        data={
            "grant_type":    "authorization_code",
            "code":          code,
            "redirect_uri":  REDIRECT_URI,
            "client_id":     CLIENT_ID,
            "client_secret": client_secret,
            "code_verifier": verifier,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scope", default="openid profile rag:search",
                        help="Scopes to request (default: openid profile rag:search)")
    args = parser.parse_args()

    env_file = Path(__file__).parents[1] / ".env"
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)

    print("Fetching client secret from Secrets Manager...")
    client_secret = _get_client_secret()

    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(16)
    auth_url = _build_authorize_url(challenge, state, args.scope)

    # ── local callback server ─────────────────────────────────────
    result: dict = {}
    server_ready = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            if "code" in params:
                result["code"]  = params["code"][0]
                result["state"] = params.get("state", [""])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h2>Got it! You can close this tab.</h2>")
            elif "error" in params:
                result["error"] = params.get("error_description", params["error"])[0]
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"<h2>Error - check terminal.</h2>")
            threading.Thread(target=self.server.shutdown, daemon=True).start()

        def do_HEAD(self):
            server_ready.set()
            self.send_response(200)
            self.end_headers()

    httpd = http.server.HTTPServer(("localhost", 9999), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    # ── open browser ──────────────────────────────────────────────
    print(f"\nOpening browser for Okta login...")
    print(f"If it doesn't open: {auth_url}\n")
    webbrowser.open(auth_url)

    print("Waiting for callback on http://localhost:9999/callback ...")
    httpd._BaseServer__shutdown_request = False
    # serve_forever already running in thread; wait for it to shut down
    import time
    for _ in range(120):           # 2-minute timeout
        if result:
            break
        time.sleep(0.5)

    if "error" in result:
        sys.exit(f"Okta error: {result['error']}")
    if "code" not in result:
        sys.exit("Timed out waiting for callback. Did the browser open?")
    if result.get("state") != state:
        sys.exit("State mismatch — possible CSRF. Aborting.")

    # ── exchange code ─────────────────────────────────────────────
    print("Exchanging authorization code for tokens...")
    tokens = _exchange_code(result["code"], verifier, client_secret)

    access_token = tokens.get("access_token", "")
    if not access_token:
        print("Token response:", json.dumps(tokens, indent=2))
        sys.exit("No access_token in response.")

    # Decode and show claims (no verification — just for display)
    parts   = access_token.split(".")
    padding = "=" * (4 - len(parts[1]) % 4)
    claims  = json.loads(base64.urlsafe_b64decode(parts[1] + padding))

    print("\n── Access token claims ──────────────────────────────────")
    print(f"  sub  = {claims.get('sub')}")
    print(f"  uid  = {claims.get('uid')}")
    print(f"  scp  = {claims.get('scp')}")
    print(f"  aud  = {claims.get('aud')}")
    print(f"  exp  = {claims.get('exp')}")
    print("─────────────────────────────────────────────────────────")
    print("\nAccess token (paste as --user-token):\n")
    print(access_token)
    print()
    print("── Run OBO flow ─────────────────────────────────────────")
    print(f"python scripts/test_okta_token_exchange.py \\")
    print(f"  --obo \\")
    print(f"  --user-token '{access_token[:30]}...' \\")
    print(f"  --query 'how do I reset my Okta password'")


if __name__ == "__main__":
    main()
