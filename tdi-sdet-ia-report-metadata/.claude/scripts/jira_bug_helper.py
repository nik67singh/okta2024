#!/usr/bin/env python3
"""jira_bug_helper — direct Jira Cloud REST API calls for dedup search + bug
filing, run via Bash instead of going through the Atlassian MCP server for
this specific, frequently-repeated operation.

Requires: requests>=2.31 — not a core repo dependency (it's already present
in packaging/external_cs/pyproject.toml and transitively installed in most
dev environments, but if `import requests` fails: pip install requests).

Auth: per-user, not a shared team secret — each person uses their own Jira
API token (https://id.atlassian.com/manage-profile/security/api-tokens), so
bugs get filed as the actual person running the script. Resolution order:
    1. --email / JIRA_API_TOKEN env var, if set
    2. JIRA_EMAIL / JIRA_API_TOKEN env vars, if set (export these in your own
       shell profile to avoid being prompted every run)
    3. Interactive prompt — paste your token when asked (hidden input, never
       echoed or written to shell history)
JIRA_BASE_URL defaults to https://oktainc.atlassian.net; override with --base-url.

Endpoint note: this uses POST /rest/api/3/search/jql, NOT the older
/rest/api/3/search — that endpoint was fully removed by Atlassian (~Sept
2025). The /jql endpoint paginates via nextPageToken + isLast, not startAt,
and does not return a total count.

Usage:
    # Dedup search — find existing bugs under an epic matching keywords
    python .claude/scripts/jira_bug_helper.py search --epic BTGAI-1766 --keywords "login" "MFA"

    # Get full info on a single known ticket
    python .claude/scripts/jira_bug_helper.py get BTGAI-2433

    # Preview a create payload without sending anything (no network call reachable)
    python .claude/scripts/jira_bug_helper.py create --project BTGAI \\
        --summary "Login prompt shows wrong phrasing" --parent BTGAI-1766 \\
        --description "Steps:\\n1. ...\\n\\nExpected: ...\\nActual: ..." --dry-run

    # Actually file it, under a parent epic
    python .claude/scripts/jira_bug_helper.py create --project BTGAI \\
        --summary "Login prompt shows wrong phrasing" --parent BTGAI-1766 \\
        --description-file /tmp/bug_description.txt

Exit codes: 0 success, 1 API/auth/network/validation error, 2 argparse usage error.
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

try:
    import requests
except ImportError:
    print("ERROR: 'requests' is not installed. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "https://oktainc.atlassian.net"
_DEFAULT_TIMEOUT = 15
_API_BASE = "/rest/api/3"
_MAX_SUMMARY_LEN = 255


class JiraApiError(Exception):
    def __init__(self, status_code: int, url: str, body: object):
        self.status_code = status_code
        self.url = url
        self.body = body
        super().__init__(str(self))

    def __str__(self) -> str:
        lines = [f"Jira API error {self.status_code} on {self.url}"]
        if self.status_code == 401:
            lines.append("  Likely bad or expired credentials — API tokens now expire "
                          "(1-365 days). Check JIRA_EMAIL / JIRA_API_TOKEN.")
        elif self.status_code == 403:
            lines.append("  Usually NOT a plain permissions issue — often a login-level "
                          "block (CAPTCHA lockout, IP allowlisting, API access disabled).")
        elif self.status_code == 400:
            lines.append("  Field/ADF validation or create-permission error — see details below.")
        if isinstance(self.body, dict):
            if self.body.get("errorMessages"):
                lines.append(f"  errorMessages: {self.body['errorMessages']}")
            if self.body.get("errors"):
                lines.append(f"  errors: {self.body['errors']}")
        elif self.body:
            lines.append(f"  body: {str(self.body)[:500]}")
        return "\n".join(lines)


@dataclass
class JiraIssueSummary:
    key: str
    summary: str
    status: str
    description: str
    url: str
    issue_type: str = ""
    parent_key: str = ""
    parent_summary: str = ""


@dataclass
class SearchResult:
    query: str
    issues: list
    truncated: bool  # True if a safety page cap was hit before isLast, not genuine completeness


def adf_to_text(adf: Optional[dict]) -> str:
    """Flatten Atlassian Document Format to plain text. Drops non-text nodes
    (tables, mentions, inline cards) rather than approximating them — if a
    description round-trips through here and back, expect to lose those."""
    if not adf or not isinstance(adf, dict):
        return ""
    paragraphs = []
    for node in adf.get("content", []) or []:
        texts = [c.get("text", "") for c in (node.get("content") or []) if c.get("type") == "text"]
        if texts:
            paragraphs.append("".join(texts))
    return "\n\n".join(paragraphs)


def text_to_adf(text: str) -> dict:
    """Inverse of adf_to_text — one paragraph node per blank-line-separated block."""
    blocks = [b.strip() for b in text.split("\n\n") if b.strip()] or [""]
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": block}]}
            for block in blocks
        ],
    }


def build_dedup_jql(epic: Optional[str] = None, epic_field: str = "parent",
                     keywords: Optional[list] = None, raw_jql: Optional[str] = None) -> str:
    if raw_jql:
        return raw_jql
    clauses = []
    if epic:
        field = "parent" if epic_field == "parent" else '"Epic Link"'
        clauses.append(f"{field} = {epic}")
    if keywords:
        escaped = [kw.replace('"', '\\"') for kw in keywords]
        kw_clause = " OR ".join(f'summary ~ "{kw}"' for kw in escaped)
        clauses.append(f"({kw_clause})")
    if not clauses:
        raise ValueError("build_dedup_jql needs at least one of epic, keywords, or raw_jql")
    return " AND ".join(clauses)


class JiraClient:
    def __init__(self, base_url: Optional[str] = None, email: Optional[str] = None,
                 api_token: Optional[str] = None, require_auth: bool = True):
        """Per-user credential resolution — no shared team secret. Order:
        explicit arg (--email / --base-url) -> env var -> interactive prompt.

        require_auth=False skips the interactive prompt entirely (used for
        --dry-run, so previewing a payload never forces someone to paste a
        real token just to see what would be sent)."""
        base_url = base_url or os.environ.get("JIRA_BASE_URL") or _DEFAULT_BASE_URL
        email = email or os.environ.get("JIRA_EMAIL")
        api_token = api_token or os.environ.get("JIRA_API_TOKEN")

        if require_auth:
            if not email:
                email = input("Jira email: ").strip()
            if not api_token:
                api_token = getpass.getpass(
                    "Jira API token (hidden — get one at "
                    "https://id.atlassian.com/manage-profile/security/api-tokens): "
                ).strip()
            if not email or not api_token:
                raise RuntimeError(
                    "Jira email and API token are required. Export JIRA_EMAIL / "
                    "JIRA_API_TOKEN in your shell to skip the prompt next time, "
                    "or pass --email and enter the token when asked."
                )

        self.base_url = base_url.rstrip("/")
        self.email = email or "(not provided — dry-run preview only)"
        self._session = requests.Session()
        if api_token:
            self._session.auth = (email, api_token)
        self._session.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

    def _request(self, method: str, path: str, json_body: Optional[dict] = None,
                  params: Optional[dict] = None) -> dict:
        url = f"{self.base_url}{_API_BASE}{path}"
        try:
            resp = self._session.request(method, url, json=json_body, params=params,
                                          timeout=_DEFAULT_TIMEOUT)
        except requests.exceptions.Timeout:
            raise JiraApiError(0, url, f"Request timed out after {_DEFAULT_TIMEOUT}s")
        except requests.exceptions.ConnectionError as e:
            raise JiraApiError(0, url, f"Connection failed: {e}")
        except requests.exceptions.RequestException as e:
            raise JiraApiError(0, url, f"Request failed: {e}")

        if resp.status_code >= 400:
            body: object
            try:
                body = resp.json()
            except json.JSONDecodeError:
                body = resp.text[:500]
            login_reason = resp.headers.get("X-Seraph-LoginReason")
            if login_reason:
                body = {"errorMessages": [f"X-Seraph-LoginReason: {login_reason}"], **(body if isinstance(body, dict) else {})}
            raise JiraApiError(resp.status_code, url, body)

        if not resp.content:
            return {}
        try:
            return resp.json()
        except json.JSONDecodeError:
            raise JiraApiError(resp.status_code, url, resp.text[:500])

    def search_issues(self, jql: str, fields=("summary", "status", "description"),
                       max_results: int = 50, max_pages: int = 5) -> SearchResult:
        issues: list = []
        next_token: Optional[str] = None
        truncated = False
        for page in range(max_pages):
            body = {"jql": jql, "fields": list(fields), "maxResults": max_results}
            if next_token:
                body["nextPageToken"] = next_token
            data = self._request("POST", "/search/jql", json_body=body)
            for raw in data.get("issues", []):
                f = raw.get("fields", {})
                status = f.get("status", {})
                issues.append(JiraIssueSummary(
                    key=raw.get("key", ""),
                    summary=f.get("summary", ""),
                    status=status.get("name", "") if isinstance(status, dict) else str(status),
                    description=adf_to_text(f.get("description")),
                    url=f"{self.base_url}/browse/{raw.get('key', '')}",
                ))
            if data.get("isLast", True):
                break
            next_token = data.get("nextPageToken")
            if not next_token:
                break
            if page == max_pages - 1:
                truncated = True
        return SearchResult(query=jql, issues=issues, truncated=truncated)

    def get_issue(self, key: str) -> JiraIssueSummary:
        """Fetch a single issue by key — GET /rest/api/3/issue/{key}.
        Unlike bulk search, this endpoint was NOT removed/migrated by Atlassian."""
        data = self._request(
            "GET", f"/issue/{key}",
            params={"fields": "summary,status,description,parent,issuetype,project"},
        )
        f = data.get("fields", {})
        status = f.get("status", {})
        parent = f.get("parent") or {}
        parent_fields = parent.get("fields", {}) if isinstance(parent, dict) else {}
        issuetype = f.get("issuetype", {})
        real_key = data.get("key", key)
        return JiraIssueSummary(
            key=real_key,
            summary=f.get("summary", ""),
            status=status.get("name", "") if isinstance(status, dict) else str(status),
            description=adf_to_text(f.get("description")),
            url=f"{self.base_url}/browse/{real_key}",
            issue_type=issuetype.get("name", "") if isinstance(issuetype, dict) else "",
            parent_key=parent.get("key", "") if isinstance(parent, dict) else "",
            parent_summary=parent_fields.get("summary", ""),
        )

    def create_issue(self, project_key: str, summary: str, description_text: str,
                      issue_type: str = "Bug", parent_key: Optional[str] = None) -> dict:
        if len(summary) > _MAX_SUMMARY_LEN:
            raise ValueError(f"Summary is {len(summary)} chars, Jira's limit is {_MAX_SUMMARY_LEN}")
        payload = {
            "fields": {
                "project": {"key": project_key},
                "issuetype": {"name": issue_type},
                "summary": summary,
                "description": text_to_adf(description_text),
            }
        }
        if parent_key:
            payload["fields"]["parent"] = {"key": parent_key}
        result = self._request("POST", "/issue", json_body=payload)
        result["browse_url"] = f"{self.base_url}/browse/{result.get('key', '')}"
        return result

    def build_create_payload(self, project_key: str, summary: str, description_text: str,
                              issue_type: str = "Bug", parent_key: Optional[str] = None) -> dict:
        """Same payload create_issue() would send, exposed for --dry-run."""
        if len(summary) > _MAX_SUMMARY_LEN:
            raise ValueError(f"Summary is {len(summary)} chars, Jira's limit is {_MAX_SUMMARY_LEN}")
        payload = {
            "fields": {
                "project": {"key": project_key},
                "issuetype": {"name": issue_type},
                "summary": summary,
                "description": text_to_adf(description_text),
            }
        }
        if parent_key:
            payload["fields"]["parent"] = {"key": parent_key}
        return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jira_bug_helper.py",
        description="Direct Jira REST API calls for dedup search + bug filing.",
    )
    parser.add_argument("--base-url", default=None,
                         help=f"Override JIRA_BASE_URL (default: {_DEFAULT_BASE_URL})")
    parser.add_argument("--email", default=None,
                         help="Your Jira account email — falls back to JIRA_EMAIL env var, "
                              "then an interactive prompt")
    parser.add_argument("--json", action="store_true", help="Machine-readable output only")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="Search for existing issues (dedup check)")
    s.add_argument("--epic", default=None, help="Epic key to scope the search to, e.g. BTGAI-1766")
    s.add_argument("--epic-field", choices=["parent", "epic_link"], default="parent",
                    help="Which field links issues to the epic (default: parent)")
    s.add_argument("--keywords", nargs="+", default=None, help="Keywords to OR against summary")
    s.add_argument("--jql", default=None, help="Raw JQL — overrides --epic/--keywords entirely")
    s.add_argument("--max-results", type=int, default=50)

    g = sub.add_parser("get", help="Fetch a single issue by key")
    g.add_argument("issue_key", help="e.g. BTGAI-2433")

    c = sub.add_parser("create", help="File a new bug (optionally under a parent/epic)")
    c.add_argument("--project", required=True, help="Project key, e.g. BTGAI")
    c.add_argument("--summary", required=True)
    c.add_argument("--parent", default=None,
                   help="Parent/epic key to file this under, e.g. BTGAI-1766 "
                        "(sets the 'parent' field — verify on first use, this "
                        "hasn't been live-tested for create the way search has)")
    desc_group = c.add_mutually_exclusive_group(required=True)
    desc_group.add_argument("--description", default=None)
    desc_group.add_argument("--description-file", default=None)
    desc_group.add_argument("--no-description", action="store_true",
                             help="Explicitly file with no description (must be intentional)")
    c.add_argument("--issue-type", default="Bug")
    c.add_argument("--dry-run", action="store_true",
                    help="Print the request payload and exit — no network call is made")

    return parser


def _print_issue(issue: JiraIssueSummary, as_json: bool) -> None:
    if as_json:
        print(json.dumps(asdict(issue), indent=2))
        return
    print(f"{issue.key} [{issue.status}] ({issue.issue_type}) {issue.summary}")
    if issue.parent_key:
        print(f"  Parent: {issue.parent_key} — {issue.parent_summary}")
    print(f"  {issue.url}")
    if issue.description:
        print(f"\n{issue.description}")


def _print_search_result(result: SearchResult, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "query": result.query,
            "count": len(result.issues),
            "truncated": result.truncated,
            "issues": [asdict(i) for i in result.issues],
        }, indent=2))
        return
    print(f"Query: {result.query}")
    print(f"Found {len(result.issues)} issue(s)"
          + (" (truncated — safety page cap hit, more may exist)" if result.truncated else ""))
    for i in result.issues:
        print(f"  {i.key} [{i.status}] {i.summary}")
        print(f"    {i.url}")


def main() -> int:
    args = build_parser().parse_args()

    try:
        if args.command == "search":
            jql = build_dedup_jql(epic=args.epic, epic_field=args.epic_field,
                                   keywords=args.keywords, raw_jql=args.jql)
            client = JiraClient(base_url=args.base_url, email=args.email)
            logger.info("Searching: %s", jql)
            result = client.search_issues(jql, max_results=args.max_results)
            _print_search_result(result, args.json)
            return 0

        elif args.command == "get":
            client = JiraClient(base_url=args.base_url, email=args.email)
            issue = client.get_issue(args.issue_key)
            _print_issue(issue, args.json)
            return 0

        elif args.command == "create":
            description_text = (
                "" if args.no_description else
                Path(args.description_file).read_text(encoding="utf-8") if args.description_file else
                args.description
            )

            if args.dry_run:
                client = JiraClient(base_url=args.base_url, email=args.email, require_auth=False)
                payload = client.build_create_payload(args.project, args.summary,
                                                        description_text, args.issue_type, args.parent)
                print(f"[DRY RUN] Would authenticate as: {client.email}")
                print(f"[DRY RUN] POST {client.base_url}{_API_BASE}/issue")
                print(json.dumps(payload, indent=2))
                return 0

            client = JiraClient(base_url=args.base_url, email=args.email)
            logger.info("Creating %s issue in %s: %s", args.issue_type, args.project, args.summary)
            result = client.create_issue(args.project, args.summary, description_text,
                                          args.issue_type, args.parent)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(f"Created {result.get('key')}: {result.get('browse_url')}")
            return 0

    except (JiraApiError, RuntimeError, ValueError) as e:
        logger.error(str(e))
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
