"""
Test script: HR Agent → Okta STS → RAG MCP

Two flows supported:

  Flow A — Machine-to-machine (client_credentials, no user):
    Step 1  Build client_assertion JWT with HR Agent private key
    Step 2  POST client_credentials to Okta custom AS → access token (sub = agent)
    Step 4  Call RAG MCP with Bearer token

  Flow B — On-Behalf-Of / OBO (compound identity, user + agent):
    Step 1  Build client_assertion JWT
    Step 2b POST to linked web app token endpoint with user credentials → user access token
    Step 3  RFC 8693 token exchange: user token as subject_token + agent client_assertion
              → compound token: sub=user, act.sub=agent, aud=https://mcp.rag.demo
    Step 4  Call RAG MCP with compound Bearer token

    The MCP server extracts: user_id from sub, agent_id from act.sub

Prerequisites:
  pip install PyJWT cryptography httpx boto3

Environment (or .env):
  AWS_DEFAULT_REGION     us-west-2 (default)
  MCP_TARGET_URL         http://localhost:8080/mcp (default)

Usage:
  # Flow A (machine-to-machine)
  python scripts/test_okta_token_exchange.py --query "how do I reset my password"

  # Flow B (OBO — needs a real user token)
  python scripts/test_okta_token_exchange.py --obo --user-token <access_token> --query "VPN setup"

  # Dry run (print JWT only)
  python scripts/test_okta_token_exchange.py --dry-run
"""
import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import boto3
import httpx

# ── Okta configuration ────────────────────────────────────────────────────────
OKTA_ISSUER   = "https://ooo-ai.oktapreview.com/oauth2/ausx1mhu6rIFNZvVf1d7"
TOKEN_ENDPOINT = f"{OKTA_ISSUER}/v1/token"
HR_AGENT_CLIENT_ID = "0oawvzj9elxKFyJpe1d7"
HR_AGENT_KID       = "c2fc63dd-21b7-4342-b8fd-e6faa7bc89df"
MCP_AUDIENCE       = "https://mcp.rag.demo"
SM_SECRET_NAME     = "rag-demo/hr-agent-private-key"

# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_private_key() -> str:
    """Fetch HR Agent RSA private key PEM from Secrets Manager."""
    region = os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
    profile = os.environ.get("AWS_PROFILE", "050752611625_PowerUser")
    session = boto3.session.Session(profile_name=profile, region_name=region)
    sm = session.client("secretsmanager")
    resp = sm.get_secret_value(SecretId=SM_SECRET_NAME)
    return resp["SecretString"].strip()


def build_client_assertion(private_key_pem: str) -> str:
    """Build a signed JWT for use as client_assertion in the token request."""
    try:
        import jwt as pyjwt
    except ImportError:
        sys.exit("Missing dependency: pip install 'PyJWT[cryptography]'")

    now = int(time.time())
    payload = {
        "iss": HR_AGENT_CLIENT_ID,
        "sub": HR_AGENT_CLIENT_ID,
        "aud": TOKEN_ENDPOINT,
        "iat": now,
        "exp": now + 300,       # 5-minute window
        "jti": str(uuid.uuid4()),
    }
    headers = {"kid": HR_AGENT_KID}
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    from cryptography.hazmat.backends import default_backend
    private_key = load_pem_private_key(
        private_key_pem.encode(), password=None, backend=default_backend()
    )
    token = pyjwt.encode(payload, private_key, algorithm="RS256", headers=headers)
    return token


def step2_client_credentials(assertion: str, scope: str) -> dict:
    """Exchange client_assertion for an Okta access token (client_credentials)."""
    data = {
        "grant_type":             "client_credentials",
        "client_assertion_type":  "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
        "client_assertion":       assertion,
        "scope":                  scope,
    }
    resp = httpx.post(TOKEN_ENDPOINT, data=data, timeout=15)
    resp.raise_for_status()
    return resp.json()


def step3_obo_exchange(user_token: str, assertion: str, scope: str) -> dict:
    """
    RFC 8693 On-Behalf-Of token exchange (Flow B).

    The user's access token is the subject; the HR Agent authenticates as the
    actor via client_assertion. Okta issues a compound token:
      sub     = user Okta UUID       (who the user is)
      act.sub = HR Agent client_id   (which agent is acting)
      aud     = https://mcp.rag.demo
      scp     = requested scopes

    The MCP server reads sub → user_id and act.sub → agent_id.
    """
    data = {
        "grant_type":             "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token":          user_token,
        "subject_token_type":     "urn:ietf:params:oauth:token-type:access_token",
        "requested_token_type":   "urn:ietf:params:oauth:token-type:access_token",
        "audience":               MCP_AUDIENCE,
        "scope":                  scope,
        # Agent authenticates as the actor
        "client_assertion_type":  "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
        "client_assertion":       assertion,
        "client_id":              HR_AGENT_CLIENT_ID,
    }
    resp = httpx.post(TOKEN_ENDPOINT, data=data, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _decode_claims(token: str) -> dict:
    """Decode JWT claims without verification (for display only)."""
    import base64
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    padded = parts[1] + "=" * (4 - len(parts[1]) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(padded))
    except Exception:
        return {}


def step4_call_mcp(access_token: str, query: str, mcp_url: str) -> dict:
    """Call search_knowledge_base via MCP streamable-http protocol."""
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type":  "application/json",
        "Accept":        "application/json, text/event-stream",
    }
    body = {
        "jsonrpc": "2.0",
        "id":      1,
        "method":  "tools/call",
        "params": {
            "name":      "search_knowledge_base",
            "arguments": {"query": query, "k": 3},
        },
    }
    resp = httpx.post(mcp_url, json=body, headers=headers, timeout=30)
    resp.raise_for_status()
    # Streamable-http may return SSE; handle simple JSON response too
    ct = resp.headers.get("content-type", "")
    if "text/event-stream" in ct:
        result = {}
        for line in resp.text.splitlines():
            if line.startswith("data: "):
                try:
                    result = json.loads(line[6:])
                except json.JSONDecodeError:
                    pass
        return result
    return resp.json()


def _print_claims(token: str, label: str) -> None:
    claims = _decode_claims(token)
    sub  = claims.get("sub", "?")
    act  = claims.get("act", {})
    scp  = claims.get("scp") or claims.get("scope", "")
    aud  = claims.get("aud", "")
    print(f"         {label}")
    print(f"           sub  = {sub}  ← user identity")
    if act:
        print(f"           act  = {act}  ← agent identity (OBO)")
    print(f"           scp  = {scp}")
    print(f"           aud  = {aud}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--query",      default="how do I reset my Okta password",
                        help="Query to send to search_knowledge_base")
    parser.add_argument("--scope",      default="rag:search",
                        help="OAuth scope to request (default: rag:search)")
    parser.add_argument("--obo",        action="store_true",
                        help="Flow B: OBO token exchange (requires --user-token)")
    parser.add_argument("--user-token", default="",
                        help="User's Okta access token to use as subject_token in OBO flow")
    parser.add_argument("--dry-run",    action="store_true",
                        help="Print the client_assertion JWT without making network calls")
    parser.add_argument("--mcp-url",    default=os.environ.get("MCP_TARGET_URL",
                                                                 "http://localhost:8080/mcp"),
                        help="MCP server URL (default: http://localhost:8080/mcp)")
    args = parser.parse_args()

    if args.obo and not args.user_token:
        sys.exit("--obo requires --user-token <access_token>  (get one from the linked web app)")

    # Load .env if present
    env_file = Path(__file__).parents[1] / ".env"
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)

    print("─" * 60)
    print("Step 1 — Fetching HR Agent private key from Secrets Manager")
    private_key_pem = _get_private_key()
    print("         ✓ Key loaded")

    print("Step 1b — Building client_assertion JWT")
    assertion = build_client_assertion(private_key_pem)
    print(f"         ✓ JWT header.payload = {assertion[:80]}…")

    if args.dry_run:
        print("\n[dry-run] Full JWT:")
        print(assertion)
        return

    if args.obo:
        print(f"\nStep 2b — User token provided (Flow B / OBO)")
        _print_claims(args.user_token, "User token claims:")

        print(f"\nStep 3 — RFC 8693 OBO token exchange → audience={MCP_AUDIENCE}")
        obo_resp = step3_obo_exchange(args.user_token, assertion, args.scope)
        access_token = obo_resp.get("access_token", "")
        if not access_token:
            print(f"         ✗ Exchange failed: {obo_resp}")
            sys.exit(1)
        print(f"         ✓ Compound token issued:")
        _print_claims(access_token, "Compound token claims:")
    else:
        print(f"\nStep 2 — Requesting Okta access token via client_credentials (scope={args.scope})")
        token_resp = step2_client_credentials(assertion, args.scope)
        access_token = token_resp.get("access_token", "")
        print(f"         ✓ token_type={token_resp.get('token_type')}  "
              f"expires_in={token_resp.get('expires_in')}s  "
              f"scope={token_resp.get('scope')}")
        _print_claims(access_token, "Token claims (Flow A — agent only, no user):")

    print(f"\nStep 4 — Calling MCP search_knowledge_base at {args.mcp_url}")
    print(f"         query: {args.query!r}")
    try:
        mcp_resp = step4_call_mcp(access_token, args.query, args.mcp_url)
        print("\n─" * 30)
        print(json.dumps(mcp_resp, indent=2))
    except httpx.HTTPStatusError as exc:
        print(f"\n         ✗ HTTP {exc.response.status_code}: {exc.response.text[:300]}")
        sys.exit(1)

    print("\n─" * 60)
    print("✓ Done")


if __name__ == "__main__":
    main()
