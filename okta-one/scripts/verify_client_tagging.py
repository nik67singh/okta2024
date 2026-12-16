#!/usr/bin/env python3
"""Drive the client/traffic tagging request matrix against a running BFF.

Sends requests with different X-Okta-One-Client / X-Okta-One-Traffic headers and
prints the status plus the tags the BFF should log. It cannot read the BFF logs:
grep them (or Splunk/CloudWatch) for the request's `client`, `traffic_type` and
`request_id` fields and compare with the "expect" line.

Slack (`client=slack`) cannot be exercised here: Slack events arrive over Socket
Mode inside the BFF, not over HTTP with headers. Verify it in Splunk instead, e.g.
`index=tdi-ai-okta-one-prod client=slack | stats count by traffic_type`.

Auth (never stored here): --token / OKTA_ONE_TOKEN (Bearer) or
--cookie / OKTA_ONE_SESSION_COOKIE (value of the okta1_session cookie).

    OKTA_ONE_TOKEN=... python scripts/verify_client_tagging.py --base-url http://localhost:8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

THREADS = "/api/v1/langgraph/threads"
EVAL = "/api/v1/langgraph/threads/runs/eval"


def send(base: str, method: str, path: str, headers: dict[str, str], body: dict | None, timeout: float):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("x-request-id"), resp.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("x-request-id"), e.read().decode(errors="replace")
    except Exception as e:  # connection refused, timeout, ...
        return None, None, str(e)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default=os.environ.get("OKTA_ONE_BFF_URL", "http://localhost:8000"))
    p.add_argument("--token", default=os.environ.get("OKTA_ONE_TOKEN"), help="Bearer access token")
    p.add_argument("--cookie", default=os.environ.get("OKTA_ONE_SESSION_COOKIE"), help="okta1_session value")
    p.add_argument("--skip-eval", action="store_true", help="skip case (c); it runs the agent and can be slow")
    p.add_argument("--timeout", type=float, default=30.0)
    a = p.parse_args()
    base = a.base_url.rstrip("/")

    auth: dict[str, str] = {}
    if a.token:
        auth["Authorization"] = f"Bearer {a.token}"
    elif a.cookie:
        auth["Cookie"] = f"okta1_session={a.cookie}"
    else:
        print("warning: no --token/--cookie; authenticated cases will return 401 (still tagged)\n")

    client, traffic = "X-Okta-One-Client", "X-Okta-One-Traffic"
    thread_body = {"title": "client-tagging verification"}
    cases = [
        ("a) no headers", "POST", THREADS, {}, True, thread_body, "client=unknown traffic_type=organic"),
        ("b) studio-web + organic_testers", "POST", THREADS,
         {client: "studio-web", traffic: "organic_testers"}, True, thread_body,
         "client=studio-web traffic_type=organic_testers; thread metadata carries both"),
        ("c) eval endpoint, header says organic", "POST", EVAL, {traffic: "organic"}, True,
         {"message": "ping"}, "traffic_type=eval_runs (forced by endpoint); thread metadata eval_runs"),
        ("d) bogus client", "POST", THREADS, {client: "bogus"}, True, thread_body,
         "client=unknown (raw value never logged: 'bogus' must NOT appear in logs)"),
        ("e) unauthenticated with headers", "GET", THREADS,
         {client: "studio-web", traffic: "organic_testers"}, False, None,
         "401 response; its log line still has client=studio-web traffic_type=organic_testers"),
    ]
    for name, method, path, hdrs, authed, body, expect in cases:
        if a.skip_eval and path == EVAL:
            print(f"[{name}] skipped\n")
            continue
        headers = {**hdrs, **(auth if authed else {})}
        print(f"[{name}]\n  request: {method} {base}{path}  headers={hdrs or '{}'}  authed={authed and bool(auth)}")
        status, rid, text = send(base, method, path, headers, body, a.timeout)
        print(f"  response: status={status} x-request-id={rid}")
        if status is None or status >= 400:
            print(f"  body: {text[:200]}")
        print(f"  expect in BFF logs: {expect}\n")

    print("Now grep the BFF logs for these requests (match on request_id / the timestamps above):")
    print("  fields: client, traffic_type, request_id   e.g.  docker compose logs api | grep traffic_type")
    print("Also confirm the agent lines for the created thread_id carry the same client/traffic_type,")
    print("and that neither field is masked (redacted) in the output.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
