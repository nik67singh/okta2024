"""Try the experimental agent login against a running okta-one api.

1. Start the api with AGENT_AUTH=true and AGENT_AUTH_REDIRECT_URI set, and
   register that redirect URI on the Dex agent app in Okta.
2. Open ``<api>/api/v1/auth/agent/login`` in a browser and sign in.
3. Copy the ``okta1_session`` cookie value from the browser's dev tools.
4. Run:  python scripts/agent_chat.py --api http://localhost:8001 \
             --session '<okta1_session value>' --message 'hello'

Prints the /auth/me and /langgraph/threads/runs/chat responses. Pass
--access-token with a Dex access token to also print its claims (what the
agent backend's AUDIENCE/ISSUER check must accept).
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx
import jwt


def _print_claims(access_token: str) -> None:
    # Unverified decode, only to show which claims the agent backend must accept.
    claims = jwt.decode(access_token, options={"verify_signature": False})
    shown = {key: claims.get(key) for key in ("iss", "aud", "cid", "sub", "uid", "scp", "exp")}
    print("Dex access token claims:", json.dumps(shown, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8001", help="okta-one api base URL")
    parser.add_argument("--session", required=True, help="okta1_session cookie value after the agent login")
    parser.add_argument("--message", default="hello", help="chat message to send")
    parser.add_argument("--access-token", help="optional Dex access token to decode and print")
    args = parser.parse_args()

    if args.access_token:
        _print_claims(args.access_token)

    me = httpx.get(
        f"{args.api.rstrip('/')}/api/v1/auth/me",
        cookies={"okta1_session": args.session},
        timeout=30,
    )
    print(f"GET /auth/me -> {me.status_code}")
    if me.status_code != 200:
        print(me.text)
        return 1

    chat = httpx.post(
        f"{args.api.rstrip('/')}/api/v1/langgraph/threads/runs/chat",
        cookies={"okta1_session": args.session},
        json={"message": args.message},
        timeout=180,
    )
    print(f"POST /langgraph/threads/runs/chat -> {chat.status_code}")
    try:
        print(json.dumps(chat.json(), indent=2)[:4000])
    except ValueError:
        print(chat.text[:4000])
    return 0 if chat.status_code == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
