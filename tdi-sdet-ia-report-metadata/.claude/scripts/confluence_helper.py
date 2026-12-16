#!/usr/bin/env python3
"""confluence_helper — direct Confluence Cloud REST calls for reading and
publishing pages, run via Bash instead of the Atlassian MCP server.

Companion to jira_bug_helper.py, same auth model and same CLI conventions.
Covers the gap that helper left: it is Jira-only, and Confluence was the more
expensive half (46,290 tokens across 14 MCP getConfluencePage calls in three
sessions, the largest single call being 11,010 because it fetched `html`).

Requires: requests>=2.31 — not a core repo dependency. If `import requests`
fails: pip install requests

Auth: per-user, not a shared team secret — pages are attributed to the person
running the script. Resolution order:
    1. --email / --token
    2. JIRA_EMAIL / JIRA_API_TOKEN env vars (export these in your own shell
       profile to avoid being prompted every run)
    3. Interactive prompt — paste your token when asked. Hidden input, never
       echoed, never written to shell history or to disk.
Get a token at https://id.atlassian.com/manage-profile/security/api-tokens
JIRA_BASE_URL defaults to https://oktainc.atlassian.net; override --base-url.

API version note: this uses v2 (/wiki/api/v2) for get/create/update because it
is the current surface, and v1 (/wiki/rest/api) for CQL search and content
restrictions, which v2 does not expose. Both accept the same Basic auth.

Markdown input: `create` and `update` take a markdown file and convert it to
Confluence storage format (XHTML). Supported constructs — headings, paragraphs,
bold/italic/inline-code, links, fenced code blocks, blockquotes, bullet lists,
pipe tables, horizontal rules. Anything else passes through as a paragraph.
Run --dry-run first and read the converted XHTML before publishing.

Privacy note: Confluence has no "private" flag on create. --private creates the
page, then restricts read+update to you via the v1 restriction endpoint. Org and
Confluence admins retain platform-level access regardless.

Usage:
    # Who am I / does the token work
    python .claude/scripts/confluence_helper.py whoami

    # Find the space you want to publish into
    python .claude/scripts/confluence_helper.py spaces --query engineering

    # Convert only — see the XHTML, send nothing
    python .claude/scripts/confluence_helper.py create --space 416710656 \\
        --title "My page" --file /tmp/draft.md --private --dry-run

    # Publish, restricted to you
    python .claude/scripts/confluence_helper.py create --space 416710656 \\
        --title "My page" --file /tmp/draft.md --private

    # Read a page back as plain text
    python .claude/scripts/confluence_helper.py get 996180630 --text

    # Update an existing page (version bump is handled for you)
    python .claude/scripts/confluence_helper.py update 996180630 --file /tmp/draft.md

Exit codes: 0 success, 1 API/auth/network/validation error, 2 argparse usage error.
"""
from __future__ import annotations

import argparse
import getpass
import html
import json
import logging
import os
import re
import sys
from typing import Any, Dict, List, Optional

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
logger = logging.getLogger("confluence_helper")

_DEFAULT_BASE_URL = "https://oktainc.atlassian.net"
_TIMEOUT = 45


# ── markdown → Confluence storage format ───────────────────────────────────

_FENCE = re.compile(r"^```(\w+)?\s*$")
_TABLE_SEP = re.compile(r"^\|[\s:|-]+\|$")


def _autolink(t: str) -> str:
    """Turn bare URLs into anchors, skipping any already inside an <a> element.

    Without this, a Links section written as plain URLs renders as dead text in
    Confluence. Splitting on existing anchors first means markdown-style links
    are never double-wrapped.
    """
    parts = re.split(r"(<a\s[^>]*>.*?</a>)", t, flags=re.S)
    for idx in range(0, len(parts), 2):  # even indices are outside anchors
        parts[idx] = re.sub(
            r"(?<![\w\"=/])(https?://[^\s<>\"']+?)(?=[.,;:)\]]?(?:\s|$|<))",
            r'<a href="\1">\1</a>', parts[idx])
    return "".join(parts)


def _inline(text: str) -> str:
    """Escape, then apply inline markup. Order matters: escaping first means
    generated tags are never double-escaped, and autolinking runs last so it
    can skip anchors the markdown-link rule already produced."""
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', t)
    return _autolink(t)


def _code_macro(lang: Optional[str], body: str) -> str:
    lang_param = f'<ac:parameter ac:name="language">{html.escape(lang or "text")}</ac:parameter>'
    # CDATA must not contain the terminator; split it if a body ever does.
    safe = body.replace("]]>", "]]]]><![CDATA[>")
    return (
        '<ac:structured-macro ac:name="code" ac:schema-version="1">'
        f"{lang_param}"
        f"<ac:plain-text-body><![CDATA[{safe}]]></ac:plain-text-body>"
        "</ac:structured-macro>"
    )


def _table(rows: List[str]) -> str:
    """Convert a markdown pipe table. First row becomes <th> if a separator row
    follows it."""
    def cells(line: str) -> List[str]:
        return [c.strip() for c in line.strip().strip("|").split("|")]

    has_header = len(rows) > 1 and bool(_TABLE_SEP.match(rows[1].strip()))
    body_rows = rows[2:] if has_header else rows
    out = ["<table><tbody>"]
    if has_header:
        out.append("<tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cells(rows[0])) + "</tr>")
    for r in body_rows:
        if _TABLE_SEP.match(r.strip()):
            continue
        out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells(r)) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def markdown_to_storage(md: str) -> str:
    """Convert the markdown subset this repo's drafts use into storage XHTML."""
    lines = md.split("\n")
    out: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # fenced code
        m = _FENCE.match(stripped)
        if m:
            lang = m.group(1)
            i += 1
            buf: List[str] = []
            while i < len(lines) and not _FENCE.match(lines[i].strip()):
                buf.append(lines[i])
                i += 1
            i += 1  # closing fence
            out.append(_code_macro(lang, "\n".join(buf)))
            continue

        # blank
        if not stripped:
            i += 1
            continue

        # horizontal rule
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr/>")
            i += 1
            continue

        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
            i += 1
            continue

        # table
        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_table(rows))
            continue

        # blockquote (consecutive)
        if stripped.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            inner = "<br/>".join(_inline(b) for b in buf if b)
            out.append(f"<blockquote><p>{inner}</p></blockquote>")
            continue

        # bullet list (consecutive; nesting flattened)
        if re.match(r"^[-*+]\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*+]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*+]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            continue

        # ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ol>")
            continue

        # paragraph (join until blank / block start)
        buf = []
        while i < len(lines):
            s = lines[i].strip()
            if (not s or s.startswith(("|", ">", "#"))
                    or _FENCE.match(s) or re.match(r"^[-*+]\s+|^\d+\.\s+", s)
                    or re.match(r"^(-{3,}|\*{3,}|_{3,})$", s)):
                break
            buf.append(s)
            i += 1
        if buf:
            out.append(f"<p>{_inline(' '.join(buf))}</p>")
    return "".join(out)


# ── client ─────────────────────────────────────────────────────────────────

class ConfluenceClient:
    def __init__(self, base_url: Optional[str] = None, email: Optional[str] = None,
                 api_token: Optional[str] = None, require_auth: bool = True):
        self.base_url = (base_url or os.environ.get("JIRA_BASE_URL")
                         or _DEFAULT_BASE_URL).rstrip("/")
        email = email or os.environ.get("JIRA_EMAIL")
        api_token = api_token or os.environ.get("JIRA_API_TOKEN")

        if require_auth:
            if not email:
                email = input("Atlassian account email: ").strip()
            if not api_token:
                api_token = getpass.getpass(
                    "Atlassian API token (hidden — get one at "
                    "https://id.atlassian.com/manage-profile/security/api-tokens): "
                )
            if not email or not api_token:
                raise SystemExit(
                    "Email and API token are required. Export JIRA_EMAIL / "
                    "JIRA_API_TOKEN in your shell profile to skip this prompt."
                )

        self.email = email
        self._session = requests.Session()
        if api_token:
            self._session.auth = (email, api_token)
        self._session.headers.update({"Accept": "application/json"})

    # transport

    def _req(self, method: str, path: str, **kw) -> requests.Response:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        try:
            resp = self._session.request(method, url, timeout=_TIMEOUT, **kw)
        except requests.exceptions.Timeout:
            raise SystemExit(f"Timed out after {_TIMEOUT}s calling {url}")
        except requests.exceptions.ConnectionError as e:
            raise SystemExit(f"Could not reach Confluence: {e}")
        except requests.exceptions.RequestException as e:
            raise SystemExit(f"Request failed: {e}")
        if resp.status_code >= 400:
            hint = ""
            if resp.status_code == 401:
                hint = ("  → bad or expired credentials. Atlassian API tokens now "
                        "expire; regenerate at id.atlassian.com.")
            elif resp.status_code == 403:
                hint = "  → authenticated but not permitted (space permissions?)."
            elif resp.status_code == 404:
                hint = "  → not found, or your account cannot see it."
            raise SystemExit(f"HTTP {resp.status_code} {method} {url}\n"
                             f"{(resp.text or '')[:400]}\n{hint}")
        return resp

    # operations

    def whoami(self) -> Dict[str, Any]:
        d = self._req("GET", "/rest/api/3/myself").json()
        return {"accountId": d.get("accountId"), "displayName": d.get("displayName"),
                "email": d.get("emailAddress")}

    def spaces(self, query: Optional[str], limit: int) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {"limit": min(limit, 250)}
        d = self._req("GET", "/wiki/api/v2/spaces", params=params).json()
        rows = [{"id": s.get("id"), "key": s.get("key"), "name": s.get("name"),
                 "type": s.get("type")} for s in d.get("results", [])]
        if query:
            q = query.lower()
            rows = [r for r in rows
                    if q in (r["name"] or "").lower() or q in (r["key"] or "").lower()]
        return rows

    def resolve_space_id(self, space: str) -> str:
        """Accept a numeric id or a space key."""
        if space.isdigit():
            return space
        d = self._req("GET", "/wiki/api/v2/spaces", params={"keys": space}).json()
        results = d.get("results") or []
        if not results:
            raise SystemExit(f"No space found with key {space!r}. Try `spaces` to list them.")
        return str(results[0]["id"])

    def get_page(self, page_id: str, want_body: bool = True) -> Dict[str, Any]:
        params = {"body-format": "storage"} if want_body else {}
        d = self._req("GET", f"/wiki/api/v2/pages/{page_id}", params=params).json()
        out = {
            "id": d.get("id"), "title": d.get("title"),
            "spaceId": d.get("spaceId"), "status": d.get("status"),
            "version": (d.get("version") or {}).get("number"),
            "url": f"{self.base_url}/wiki/spaces/~/pages/{d.get('id')}",
        }
        if want_body:
            out["storage"] = ((d.get("body") or {}).get("storage") or {}).get("value", "")
        return out

    def create_page(self, space_id: str, title: str, storage: str,
                    parent_id: Optional[str] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "spaceId": space_id, "status": "current", "title": title,
            "body": {"representation": "storage", "value": storage},
        }
        if parent_id:
            payload["parentId"] = parent_id
        d = self._req("POST", "/wiki/api/v2/pages",
                      headers={"Content-Type": "application/json"},
                      data=json.dumps(payload)).json()
        return {"id": d.get("id"), "title": d.get("title"),
                "version": (d.get("version") or {}).get("number"),
                "url": f"{self.base_url}/wiki/spaces/~/pages/{d.get('id')}"}

    def update_page(self, page_id: str, storage: str,
                    title: Optional[str] = None) -> Dict[str, Any]:
        cur = self.get_page(page_id, want_body=False)
        payload = {
            "id": page_id, "status": "current",
            "title": title or cur["title"],
            "body": {"representation": "storage", "value": storage},
            "version": {"number": int(cur["version"]) + 1,
                        "message": "Updated via confluence_helper.py"},
        }
        d = self._req("PUT", f"/wiki/api/v2/pages/{page_id}",
                      headers={"Content-Type": "application/json"},
                      data=json.dumps(payload)).json()
        return {"id": d.get("id"), "title": d.get("title"),
                "version": (d.get("version") or {}).get("number"),
                "url": f"{self.base_url}/wiki/spaces/~/pages/{d.get('id')}"}

    def restrict_to_me(self, page_id: str, account_id: str) -> None:
        """Limit read+update to one account. v1 endpoint — v2 has no equivalent."""
        body = [
            {"operation": op,
             "restrictions": {"user": [{"type": "known", "accountId": account_id}]}}
            for op in ("read", "update")
        ]
        self._req("PUT", f"/wiki/rest/api/content/{page_id}/restriction",
                  headers={"Content-Type": "application/json"}, data=json.dumps(body))

    def search(self, cql: str, limit: int) -> List[Dict[str, Any]]:
        d = self._req("GET", "/wiki/rest/api/content/search",
                      params={"cql": cql, "limit": limit}).json()
        return [{"id": r.get("id"), "type": r.get("type"), "title": r.get("title")}
                for r in d.get("results", [])]


def _strip_tags(storage: str, cap: int) -> str:
    t = re.sub(r"<ac:parameter[^>]*>.*?</ac:parameter>", "", storage, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()[:cap]


def main(argv: Optional[List[str]] = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--base-url", default=None)
    common.add_argument("--email", default=None)
    common.add_argument("--token", default=None,
                        help="prefer JIRA_API_TOKEN env or the hidden prompt")
    common.add_argument("--json", action="store_true", dest="as_json")

    p = argparse.ArgumentParser(
        prog="confluence_helper",
        description="Confluence Cloud REST: read, search and publish pages.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("whoami", parents=[common], help="verify the token works")

    sp = sub.add_parser("spaces", parents=[common], help="list spaces")
    sp.add_argument("--query", default=None, help="filter on name or key")
    sp.add_argument("--limit", type=int, default=100)

    g = sub.add_parser("get", parents=[common], help="fetch a page")
    g.add_argument("page_id")
    g.add_argument("--text", action="store_true", help="strip tags to plain text")
    g.add_argument("--chars", type=int, default=4000)

    c = sub.add_parser("create", parents=[common], help="create a page from markdown")
    c.add_argument("--space", required=True, help="numeric space id or space key")
    c.add_argument("--title", required=True)
    c.add_argument("--file", required=True, help="markdown file")
    c.add_argument("--parent", default=None, help="parent page id")
    c.add_argument("--private", action="store_true",
                   help="restrict read+update to you after creating")
    c.add_argument("--dry-run", action="store_true",
                   help="print the converted XHTML and exit; sends nothing")

    u = sub.add_parser("update", parents=[common], help="update a page from markdown")
    u.add_argument("page_id")
    u.add_argument("--file", required=True)
    u.add_argument("--title", default=None)
    u.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("search", parents=[common], help="CQL search")
    s.add_argument("--cql", required=True)
    s.add_argument("--limit", type=int, default=25)

    args = p.parse_args(argv)

    # --dry-run needs no credentials at all.
    dry = getattr(args, "dry_run", False)
    if dry:
        storage = markdown_to_storage(open(args.file, encoding="utf-8").read())
        print(f"[DRY RUN] {len(storage)} chars of storage format; nothing sent.\n")
        print(storage)
        return 0

    client = ConfluenceClient(base_url=args.base_url, email=args.email,
                              api_token=args.token)

    def emit(obj: Any) -> None:
        if args.as_json:
            print(json.dumps(obj, indent=2, default=str))
        elif isinstance(obj, list):
            for r in obj:
                print("\t".join(str(v) for v in r.values()))
        elif isinstance(obj, dict):
            for k, v in obj.items():
                print(f"{k}: {v}")
        else:
            print(obj)

    if args.cmd == "whoami":
        emit(client.whoami())
    elif args.cmd == "spaces":
        emit(client.spaces(args.query, args.limit))
    elif args.cmd == "get":
        page = client.get_page(args.page_id)
        if args.text:
            page["text"] = _strip_tags(page.pop("storage", ""), args.chars)
        emit(page)
    elif args.cmd == "create":
        storage = markdown_to_storage(open(args.file, encoding="utf-8").read())
        space_id = client.resolve_space_id(args.space)
        page = client.create_page(space_id, args.title, storage, args.parent)
        if args.private:
            me = client.whoami()
            client.restrict_to_me(page["id"], me["accountId"])
            page["restricted_to"] = me["displayName"]
        emit(page)
    elif args.cmd == "update":
        storage = markdown_to_storage(open(args.file, encoding="utf-8").read())
        emit(client.update_page(args.page_id, storage, args.title))
    elif args.cmd == "search":
        emit(client.search(args.cql, args.limit))
    else:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(f"ERROR: {e.code}", file=sys.stderr)
            sys.exit(1)
        raise
    except KeyboardInterrupt:
        sys.exit(130)
