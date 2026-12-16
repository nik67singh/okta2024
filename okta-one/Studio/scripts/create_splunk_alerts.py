#!/usr/bin/env python3
"""Create or update the Studio Splunk alerts (SAL-1..SAL-11) via the Splunk REST API.

The searches and thresholds are defined in the ALERTS table below. Every alert is created with:

  * a cron schedule of "* * * * *" (every minute) over a rolling window,
  * trigger condition "number of results > 0", trigger frequency "Once",
  * throttling enabled,
  * one trigger action: PagerDuty.

The threshold lives in the search itself (a final `| where`), so the
alert fires when the search returns a row. Running the script again updates the
alerts that already exist.

Usage:
    export SPLUNK_URL=https://<host>:8089
    export SPLUNK_TOKEN=<bearer token>   # or --token-file <path>; never pass it as an argument
    python create_splunk_alerts.py --env dev --dry-run
    python create_splunk_alerts.py --env dev --pagerduty-url <integration url> --disabled

PagerDuty: the alert action is `pagerduty`. The integration URL field in the alert UI is
stored as `param.integration_url_override` (confirmed with `--inspect` on an alert made
by hand). `param.integration_url` is a different, app-level key the UI does not show,
so the URL must be sent in `integration_url_override`. To re-check against another Splunk:

    python create_splunk_alerts.py --list-actions
        -> every installed alert action with its param.* keys
           (GET /services/alerts/alert_actions)
    python create_splunk_alerts.py --inspect "<hand-made alert name>"
        -> the action.* keys a PagerDuty alert created in the UI actually saved
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

PLACEHOLDER_PAGERDUTY_URL = "https://events.pagerduty.com/x-ere/<INTEGRATION_KEY>"

# Alert action and the per-alert parameter the UI's integration URL field saves to,
# as seen on an alert created by hand (`--inspect`).
PAGERDUTY_ACTION = "pagerduty"
PAGERDUTY_URL_PARAM = "integration_url_override"

# One integration URL per severity (separate PagerDuty services are usual).
# All default to the placeholder until real links are supplied.
PAGERDUTY_URLS = {
    "P0": PLACEHOLDER_PAGERDUTY_URL,
    "P1": PLACEHOLDER_PAGERDUTY_URL,
    "P2": PLACEHOLDER_PAGERDUTY_URL,
    "P3": PLACEHOLDER_PAGERDUTY_URL,
}

# Splunk alert.severity: 1 debug, 2 info, 3 warn, 4 error, 5 severe, 6 fatal.
SPLUNK_SEVERITY = {"P0": 5, "P1": 4, "P2": 3, "P3": 2}

# Environments where every alert is sent at one severity instead of the one set on the
# alert (which follows the RFD and applies in prod).
ENV_SEVERITY_OVERRIDE = {"dev": "P3", "uat": "P3"}

CRON = "* * * * *"

# $BASE is the scoping filter prepended to every search.
BASE = "index=tdi-ai-okta-one-studio-{env}"

SAL3_RBAC_BUSINESS = '"^(not_owner|not_skill_owner|not_skill_sme|not_parent_skill_owner|policy_role_required|not_super_admin|not_found)$"'

# window: rolling time range ending at the last whole minute.
# envs: restrict the alert to these environments (None = all).
ALERTS = [
    {
        "id": "SAL-1",
        "title": "JWT Validation Failure Spike",
        "severity": "P0",
        "window": "-2m@m",
        "note": "More than 10 failures per minute, in each of the last 2 minutes.",
        "search": (
            '$BASE message="emf:JWTValidationFailure"\n'
            "| bin _time span=1m\n"
            "| stats count by _time\n"
            "| where count > 10\n"
            "| stats count as minutes_over_threshold\n"
            "| where minutes_over_threshold >= 2"
        ),
    },
    {
        "id": "SAL-2",
        "title": "OpenFGA Authorization Backend Failure",
        "severity": "P0",
        "window": "-5m@m",
        "note": "More than 5 FGA errors in 5 minutes.",
        "search": (
            '$BASE level=error (message="fga_*" OR message="rag_fga_check_error")\n'
            "| stats count as total values(message) as messages\n"
            "| where total > 5"
        ),
    },
    {
        "id": "SAL-3",
        "title": "Assume-Role Used in Production",
        "severity": "P0",
        "window": "-5m@m",
        "envs": {"prod"},
        "note": "Any occurrence. The 5 minute window absorbs ingest lag; throttling prevents repeat pages.",
        "search": (
            '$BASE message="audit" action="assume_role_started"\n'
            "| stats count as total values(actor) as actors\n"
            "| where total > 0"
        ),
    },
    {
        "id": "SAL-4",
        "title": "Studio API 5xx Server Errors",
        "severity": "P0",
        "window": "-5m@m",
        "note": "More than 10 5xx responses in 5 minutes.",
        "search": (
            '$BASE message="emf:APIServerError"\n'
            "| spath route\n"
            "| spath status_code\n"
            "| stats count as total values(route) as routes values(status_code) as status_codes\n"
            "| where total > 10"
        ),
    },
    {
        "id": "SAL-5",
        "title": "Okta Directory API Failures",
        "severity": "P1",
        "window": "-10m@m",
        "note": "More than 5 failures in 10 minutes.",
        "search": (
            '$BASE level=error (message="okta_directory_*" OR message="okta_users_search_failed")\n'
            "| stats count as total values(message) as messages\n"
            "| where total > 5"
        ),
    },
    {
        "id": "SAL-6",
        "title": "Eval Job Failures",
        "severity": "P1",
        "window": "-15m@m",
        "note": "More than 3 eval job or BFF chat failures in 15 minutes.",
        "search": (
            '$BASE level=error (message="eval_job_failed" OR message="eval_bff_chat_failed")\n'
            "| stats count as total values(message) as messages\n"
            "| where total > 3"
        ),
    },
    {
        "id": "SAL-7",
        "title": "LangGraph Proxy / Deployment Errors",
        "severity": "P1",
        "window": "-5m@m",
        "note": "More than 5 proxy errors in 5 minutes, or any deployment config error.",
        "search": (
            '$BASE (message="langgraph_proxy_error" OR message="langgraph_upstream_connection_closed"'
            ' OR message="langgraph_deployments_parse_failed" OR message="langgraph_eval_url_missing")\n'
            '| eval kind=if(message IN ("langgraph_proxy_error","langgraph_upstream_connection_closed"),"proxy","config")\n'
            '| stats count(eval(kind="proxy")) as proxy_errors count(eval(kind="config")) as config_errors values(message) as messages\n'
            "| where proxy_errors > 5 OR config_errors > 0"
        ),
    },
    {
        "id": "SAL-8",
        "title": "RBAC Deny Anomaly",
        "severity": "P2",
        "window": "-15m@m",
        "note": "More than 20 unexpected denies in 15 minutes, or any policy_missing / policy_target_missing / unsupported_entity_type.",
        "search": (
            '$BASE message="rbac_decision" decision="deny"\n'
            f"| where NOT match(reason, {SAL3_RBAC_BUSINESS})\n"
            '| stats count as total count(eval(reason IN ("policy_missing","policy_target_missing","unsupported_entity_type"))) as critical values(reason) as reasons\n'
            "| where total > 20 OR critical > 0"
        ),
    },
    {
        "id": "SAL-9",
        "title": "Skill / Expert Agent Operation Failures",
        "severity": "P2",
        "window": "-10m@m",
        "note": "More than 5 skill authoring failures in 10 minutes.",
        "search": (
            '$BASE level=error (message="skill_*_failed" OR message="skills_generation_failed"'
            ' OR message="pdf_extract_failed" OR message="parse_document_failed")\n'
            "| stats count as total values(message) as messages\n"
            "| where total > 5"
        ),
    },
    {
        "id": "SAL-10",
        "title": "RAG / Document Collection Failures",
        "severity": "P2",
        "window": "-15m@m",
        "note": "Any rollback_failed, otherwise more than 5 failures in 15 minutes.",
        "search": (
            '$BASE (message="rollback_failed" OR message="rag_opensearch_chunk_fetch_failed"'
            ' OR message="rag_mcp_parse_error" OR message="slack_notification_failed")\n'
            '| stats count as total count(eval(message="rollback_failed")) as rollbacks values(message) as messages\n'
            "| where rollbacks > 0 OR total > 5"
        ),
    },
    {
        "id": "SAL-11",
        "title": "LangSmith Prompt Pull / Push Failures",
        "severity": "P2",
        "window": "-5m@m",
        "note": "Any occurrence. The 5 minute window absorbs ingest lag; throttling prevents repeat pages.",
        "search": (
            '$BASE (message="langsmith_prompt_pull_failed" OR message="langsmith_push_failed")\n'
            "| stats count as total values(message) as messages\n"
            "| where total > 0"
        ),
    },
]


def effective_severity(alert: dict, env: str) -> str:
    """The severity the alert is sent at in this environment."""
    return ENV_SEVERITY_OVERRIDE.get(env, alert["severity"])


def build_params(alert: dict, args: argparse.Namespace) -> dict[str, str]:
    """Saved-search parameters for one alert."""
    index_env = args.env
    severity = effective_severity(alert, args.env)
    search = (
        alert["search"]
        .replace("$BASE", BASE.format(env=index_env))
    )
    # `search ` prefix is required for a saved search that starts with a generating command.
    search = "search " + search

    pagerduty_url = args.pagerduty_url or PAGERDUTY_URLS[severity]
    return {
        "search": search,
        "description": (
            f"{alert['id']} ({severity}): {alert['note']} "
            "Managed by Studio/scripts/create_splunk_alerts.py"
        ),
        # schedule
        "is_scheduled": "1",
        "cron_schedule": CRON,
        "dispatch.earliest_time": alert["window"],
        "dispatch.latest_time": "@m",
        # trigger: the search returns a row only when the threshold is crossed
        "alert_type": "number of events",
        "alert_comparator": "greater than",
        "alert_threshold": "0",
        "alert.severity": str(SPLUNK_SEVERITY[severity]),
        # trigger frequency "Once": one alert per run, not one per result
        "alert.digest_mode": "1",
        # throttle
        "alert.suppress": "1",
        "alert.suppress.period": args.throttle,
        # trigger actions
        "actions": PAGERDUTY_ACTION,
        f"action.{PAGERDUTY_ACTION}": "1",
        f"action.{PAGERDUTY_ACTION}.param.{PAGERDUTY_URL_PARAM}": pagerduty_url,
        # Sent to PagerDuty as the event's custom details: {"severity": "P0" | "P1" | "P2"}.
        f"action.{PAGERDUTY_ACTION}.param.custom_details": json.dumps({"severity": severity}),
        "disabled": "1" if args.disabled else "0",
    }


def alert_name(alert: dict, env: str) -> str:
    return f"[{env.upper()}] Okta One Studio - {alert['id']}. {alert['title']}"


MAX_RESPONSE_CHARS = 1000


def describe_response(raw: bytes) -> str:
    """The response body as text for an error message, length capped."""
    text = raw.decode("utf-8", errors="replace").strip() or "<empty body>"
    if len(text) > MAX_RESPONSE_CHARS:
        text = text[:MAX_RESPONSE_CHARS] + f"... [{len(text) - MAX_RESPONSE_CHARS} more chars]"
    return text


def _read_token(token_file: str | None) -> str:
    """The bearer token from --token-file or SPLUNK_TOKEN. Never taken from an argument."""
    token = ""
    if token_file:
        try:
            with open(os.path.expanduser(token_file), encoding="utf-8") as handle:
                token = handle.read()
        except OSError as err:
            sys.exit(f"Could not read --token-file: {err.strerror}")
    else:
        token = os.environ.get("SPLUNK_TOKEN", "")
    token = token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        sys.exit("No Splunk token. Set SPLUNK_TOKEN or pass --token-file <path>.")
    return token


class Splunk:
    def __init__(self, url: str, owner: str, app: str, insecure: bool, token_file: str | None = None) -> None:
        self.root = url.rstrip("/")
        self.owner = owner
        self.app = app
        self.base = f"{url.rstrip('/')}/servicesNS/{urllib.parse.quote(owner)}/{urllib.parse.quote(app)}/saved/searches"
        # Always start from a verifying context; --insecure is an explicit opt-out.
        self.ctx = ssl.create_default_context()
        if insecure:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        token = _read_token(token_file)
        # Splunk authentication tokens use the Bearer scheme (Splunk 7.3 and later,
        # with token authentication enabled): `Authorization: Bearer <token>`.
        self.auth = f"Bearer {token}"

    def _request(self, url: str, data: dict[str, str] | None = None) -> tuple[int, dict]:
        body = urllib.parse.urlencode({**(data or {}), "output_mode": "json"}).encode() if data is not None else None
        sep = "&" if "?" in url else "?"
        req = urllib.request.Request(
            url if data is not None else f"{url}{sep}output_mode=json",
            data=body,
            headers={"Authorization": self.auth},
        )
        try:
            with urllib.request.urlopen(req, context=self.ctx, timeout=30) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as err:
            raw = err.read()
            try:
                payload = json.loads(raw or b"{}")
            except ValueError:
                payload = {"raw_response": describe_response(raw)}
            return err.code, payload

    def find(self, name: str) -> dict | None:
        """The existing alert called `name`, wherever it lives (any owner namespace).

        A shared alert lives in the `nobody` namespace, so a URL built from the owner would
        not reach it: posting there saves a new private copy instead of editing the shared
        one. The entry's own `links.edit` path is the only reliable address.
        """
        status, payload = self._request(
            f"{self.root}/servicesNS/-/{urllib.parse.quote(self.app)}/saved/searches/{urllib.parse.quote(name, safe='')}"
        )
        if status == 404:
            return None
        if status != 200:
            raise RuntimeError(f"HTTP {status}: {describe_response(json.dumps(payload).encode())}")
        entries = payload.get("entry", [])
        if len(entries) > 1:
            print(
                f"WARNING  {len(entries)} copies of {name}; updating the shared one. "
                "Delete the private (sharing=user) copies.",
                file=sys.stderr,
            )
        # Prefer a shared copy over a private one.
        return next((e for e in entries if e["acl"]["sharing"] != "user"), entries[0])

    def upsert(self, name: str, params: dict[str, str], sharing: str) -> str:
        existing = self.find(name)
        if existing is None:
            path = f"{urllib.parse.urlsplit(self.base).path}/{urllib.parse.quote(name, safe='')}"
            status, payload = self._request(self.base, {"name": name, **params})
            if status not in (200, 201):
                raise RuntimeError(f"HTTP {status}: {describe_response(json.dumps(payload).encode())}")
            outcome = "created"
            acl = {}
        else:
            path = existing["links"]["edit"]
            status, payload = self._request(f"{self.root}{path}", params)
            if status != 200:
                raise RuntimeError(f"HTTP {status}: {describe_response(json.dumps(payload).encode())}")
            outcome = "updated"
            acl = existing["acl"]
        if acl.get("sharing") != sharing or acl.get("owner") != self.owner:
            self.set_acl(path, sharing)
        return outcome

    def set_acl(self, alert_path: str, sharing: str) -> None:
        """Set the alert's sharing level and owner: POST <alert path>/acl.

        A search created under a named owner is private to that user until this runs.
        """
        status, payload = self._request(f"{self.root}{alert_path}/acl", {"sharing": sharing, "owner": self.owner})
        if status != 200:
            raise RuntimeError(f"ACL update failed, HTTP {status}: {describe_response(json.dumps(payload).encode())}")

    def list_actions(self) -> dict[str, dict]:
        """Installed alert actions and their settings: GET /services/alerts/alert_actions."""
        status, payload = self._request(f"{self.root}/services/alerts/alert_actions?count=0")
        if status != 200:
            raise RuntimeError(f"HTTP {status}: {describe_response(json.dumps(payload).encode())}")
        return {entry["name"]: entry["content"] for entry in payload.get("entry", [])}

    def inspect(self, name: str) -> dict:
        status, payload = self._request(f"{self.base}/{urllib.parse.quote(name, safe='')}")
        if status != 200:
            raise RuntimeError(f"HTTP {status}: {describe_response(json.dumps(payload).encode())}")
        return payload["entry"][0]["content"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False
    )
    parser.add_argument("--env", choices=["dev", "uat", "prod"], required=True)
    parser.add_argument("--splunk-url", default=os.environ.get("SPLUNK_URL"), help="management URL, e.g. https://host:8089")
    parser.add_argument("--token-file", metavar="PATH", help="file holding the Splunk bearer token (alternative to SPLUNK_TOKEN)")
    parser.add_argument("--app", default="search")
    parser.add_argument("--owner", default="svc_tdi_ai_platform_user", help="Splunk user that owns the alerts (default: the service account)")
    parser.add_argument(
        "--sharing",
        choices=["user", "app", "global"],
        default="global",
        help="sharing level applied to each alert through its /acl endpoint (default global)",
    )
    parser.add_argument("--pagerduty-url", help="integration URL for every alert; overrides PAGERDUTY_URLS")
    parser.add_argument(
        "--throttle",
        default="30m",
        help="suppress repeat triggers for this long (default 30m, longer than every search window)",
    )
    parser.add_argument("--only", nargs="+", metavar="SAL-N", help="create only these alert ids")
    parser.add_argument("--disabled", action="store_true", help="create the alerts disabled")
    parser.add_argument("--dry-run", action="store_true", help="print what would be sent; call nothing")
    parser.add_argument("--insecure", action="store_true", help="skip TLS verification")
    parser.add_argument("--inspect", metavar="NAME", help="print the action.* settings of an existing alert and exit")
    parser.add_argument("--list-actions", action="store_true", help="list installed alert actions and their param.* keys, then exit")
    args = parser.parse_args()

    if args.list_actions:
        if not args.splunk_url:
            sys.exit("Set --splunk-url or SPLUNK_URL.")
        actions = Splunk(args.splunk_url, args.owner, args.app, args.insecure, args.token_file).list_actions()
        for action_name in sorted(actions):
            print(f"[{action_name}]")
            for key, value in sorted(actions[action_name].items()):
                if key.startswith("param."):
                    print(f"  {key} = {value}")
        return 0

    if args.inspect:
        if not args.splunk_url:
            sys.exit("Set --splunk-url or SPLUNK_URL.")
        content = Splunk(args.splunk_url, args.owner, args.app, args.insecure, args.token_file).inspect(args.inspect)
        for key in sorted(content):
            if key == "actions" or key.startswith("action."):
                print(f"{key} = {content[key]}")
        return 0

    if args.only:
        unknown = sorted(set(args.only) - {a["id"] for a in ALERTS})
        if unknown:
            sys.exit(f"Unknown alert id(s) for --only: {', '.join(unknown)}")
    selected = [a for a in ALERTS if not args.only or a["id"] in args.only]
    selected = [a for a in selected if a.get("envs") is None or args.env in a["envs"]]
    skipped = [a["id"] for a in ALERTS if a not in selected and (not args.only or a["id"] in args.only)]
    if skipped:
        print(f"Skipped (not applicable to {args.env}): {', '.join(skipped)}")

    if not args.dry_run:
        if not args.splunk_url:
            sys.exit("Set --splunk-url or SPLUNK_URL.")
        urls = {args.pagerduty_url or PAGERDUTY_URLS[effective_severity(a, args.env)] for a in selected}
        if any("<" in u for u in urls):
            sys.exit("A PagerDuty URL is still the placeholder. Pass --pagerduty-url or edit PAGERDUTY_URLS.")
        splunk = Splunk(args.splunk_url, args.owner, args.app, args.insecure, args.token_file)

    failures = 0
    for alert in selected:
        name = alert_name(alert, args.env)
        params = build_params(alert, args)
        if args.dry_run:
            print(f"\n=== {name}")
            for key, value in params.items():
                print(f"  {key} = {value}".replace("\n", "\n      "))
            print(f"  acl: sharing = {args.sharing}, owner = {args.owner}")
            continue
        try:
            print(f"{splunk.upsert(name, params, args.sharing):8} {name}")
        except RuntimeError as err:
            failures += 1
            print(f"FAILED   {name}: {err}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
