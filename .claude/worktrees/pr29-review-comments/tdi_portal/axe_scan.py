"""Accessibility scans with axe-core: run them, summarise them, render reports.

No Reflex imports. pages/accessibility.py starts a scan with run_scan(), on a
worker thread with its own event loop so Chromium never blocks the server,
and reads its progress from a ScanProgress the thread writes to.

The engine is the same as the CI suite's (axe-playwright-python, see
tdi-regression-tests-ai-agents bot_tests/okta_one/ui_tests/pages/axe_helper.py),
and report_html() keeps the CI report's layout: a "Pages scanned" index, then
per page the violations table, the Failed details and the collapsed
passed/incomplete checks.

Sign-in uses the project's test user from Secrets Manager (the same secrets CI
reads). The password goes only to the login form or the Okta authn API; it is
never stored, logged or sent to the browser.
"""

from __future__ import annotations

import asyncio
import base64
import csv
import io
import ipaddress
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from html import escape
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

import httpx

# ---- what can be scanned ----

ENVS = ("dev", "uat", "prod")

# Each preset page: name, path under the project's base URL, whether it is
# scanned signed out, and an optional action run before the scan.
PROJECTS = {
    "okta_one": {
        "label": "Okta One",
        "base": {"dev": "https://one.dev.atko.ai", "uat": "https://one.uat.atko.ai", "prod": "https://one.atko.ai"},
        "secret": "Okta_One_{ENV}_Credentials",
        "login": "okta_one",
        "pages": [
            ("Login Page", "/login", True, ""),
            ("Landing Page", "/", False, ""),
            ("Chat With Messages", "/", False, "chat"),
        ],
    },
    "okta_one_studio": {
        "label": "Okta One Studio",
        "base": {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai",
                 "prod": "https://studio.one.atko.ai"},
        "secret": "Okta_One_Studio_{ENV}_Credentials",
        "login": "studio",
        "pages": [("Studio Home", "/", False, "")],
    },
}
CUSTOM = "custom"
# Anything that needs credentials (the project's test user, or a pasted session
# cookie) runs only in the sandbox environments. Prod is public pages only: no
# personal or admin session, and no test user, is ever used against it. (Okta
# One prod also signs in with a passkey, which can't be automated.)
SIGN_IN_ENVS = ("dev", "uat")
NO_SIGN_IN = {(p, "prod") for p in PROJECTS}
# Known production hosts: a pasted cookie for one of these is refused whatever
# environment is picked, since a custom URL's environment is only a label.
PROD_HOSTS = {urlparse(v["base"]["prod"]).hostname for v in PROJECTS.values()}
TEST_ACCOUNT_WARNING = ("Do not use personal or administrative accounts. Use only a dedicated, low-privilege "
                        "test account created for automated scanning.")

ACTIONS = {"chat": 'Sends "What is Okta?" and waits for the answer'}
CHAT_PROMPT = "What is Okta?"

STANDARDS = {
    "wcag2a": ("WCAG 2.0 A", ["wcag2a"]),
    "wcag2aa": ("WCAG 2.0 AA", ["wcag2a", "wcag2aa"]),
    "wcag21aa": ("WCAG 2.1 AA", ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]),
    "wcag22aa": ("WCAG 2.2 AA", ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]),
    "all": ("All axe rules", []),
}
DEFAULT_STANDARD = "wcag21aa"
VIEWPORTS = {"desktop": ("Desktop", 1440, 900), "tablet": ("Tablet", 768, 1024), "mobile": ("Mobile", 390, 844)}
WAITS = {"idle2": "Network idle + 2 s", "idle": "Network idle", "5s": "5 seconds"}
IMPACTS = ("critical", "serious", "moderate", "minor")

MAX_PAGES = 10
PAGE_TIMEOUT_MS = 45_000
# Any https site may be scanned: the people who can start a scan (the Run
# accessibility scans permission) are trusted to point it at the right thing,
# including internal sites. What's always refused, whatever the host: plain
# http, and loopback, link-local (cloud metadata, ECS credentials) and other
# reserved addresses, by name or after DNS (_private_ip). Set
# TDI_AXE_ALLOWED_HOSTS (comma-separated domains, subdomains included) to limit
# scans to those hosts again.
ALLOWED_HOSTS = [h.strip().lower().lstrip(".") for h in
                 os.environ.get("TDI_AXE_ALLOWED_HOSTS", "").split(",") if h.strip()]
# The test-user secrets live where CI reads them (us-west-2), not necessarily in
# the portal's own region. Without TDI_AXE_SECRETS_REGION: AWS_REGION, else the
# profile's region, else us-west-2.
SECRETS_REGION = os.environ.get("TDI_AXE_SECRETS_REGION", "")


class ScanError(Exception):
    """A problem worth showing the user as is (bad URL, sign-in failed...)."""


class Cancelled(Exception):
    pass


def check_site(name: str, bases: dict, pages: list[dict]) -> tuple[str, dict, list[dict]]:
    """Validate an Admin's saved site: a name, at least one environment's base
    URL (https, scannable, no path or query), and 1..10 pages with a name and a
    path under that base. Prod gets public pages only, like every project.
    Returns the cleaned values; raises ScanError."""
    name = (name or "").strip()[:80]
    if not name:
        raise ScanError("Give the site a name.")
    clean = {}
    for env in ENVS:
        url = str(bases.get(env, "") or "").strip().rstrip("/")
        if not url:
            continue
        check_url(url + "/")
        parsed = urlparse(url)
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ScanError(f"The {env} base URL should be just https://host (pages hold the paths).")
        clean[env] = f"https://{parsed.netloc}"
    if not clean:
        raise ScanError("Add a base URL for at least one environment.")
    out, seen = [], set()
    for p in pages[:11]:
        pname, path = str(p.get("name", "")).strip()[:60], str(p.get("path", "")).strip() or "/"
        if not pname and path == "/":
            continue
        if not path.startswith("/") or "//" in path or "\\" in path:
            raise ScanError(f"Page path {path!r} must start with / (e.g. /settings).")
        pname = pname or path
        if pname.lower() in seen:
            raise ScanError(f"Two pages are called {pname}.")
        seen.add(pname.lower())
        out.append({"name": pname, "path": path[:500]})
    if not out:
        raise ScanError("Add at least one page.")
    if len(out) > MAX_PAGES:
        raise ScanError(f"A site can have up to {MAX_PAGES} pages.")
    return name, clean, out


def site_pages(site: dict, env: str) -> list[dict]:
    """A saved site's pages for one environment, all scanned signed out."""
    base = site["bases"].get(env, "")
    return [{"name": p["name"], "url": base + p["path"], "public": True, "action": ""} for p in site["pages"]] if base else []


def base_url(project: str, env: str) -> str:
    return PROJECTS[project]["base"][env] if project in PROJECTS and env in ENVS else ""


def preset_pages(project: str, env: str) -> list[dict]:
    base = base_url(project, env)
    if not base:
        return []
    return [{"name": n, "url": base + path, "public": public, "action": action}
            for n, path, public, action in PROJECTS[project]["pages"]]


def host_allowed(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or _private_host(host):
        return False
    return not ALLOWED_HOSTS or _on(host, ALLOWED_HOSTS)


def check_url(url: str) -> str:
    """The URL, trimmed, or ScanError saying why the portal won't open it."""
    url = (url or "").strip()
    if not url.startswith("https://"):
        raise ScanError("Use a full https:// URL.")
    if len(url) > 2000:
        raise ScanError("That URL is too long.")
    if not host_allowed(url):
        if ALLOWED_HOSTS:
            raise ScanError("The portal only scans " + ", ".join("*." + h for h in ALLOWED_HOSTS) + ".")
        raise ScanError("That address is local to the portal (localhost, metadata or a reserved range), so it can't be scanned.")
    return url


# Hosts the scanned pages may load from but never be scanned as: Okta's CDN
# serves the sign-in widget's scripts and styles (measured on a real Okta One
# sign-in). Subresources only; a page can't navigate there.
SUBRESOURCE_HOSTS = [h.strip().lower().lstrip(".") for h in
                     os.environ.get("TDI_AXE_SUBRESOURCE_HOSTS", "oktacdn.com").split(",") if h.strip()]


def _on(host: str, domains: list[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


# Addresses a scan must never reach, whatever name points at them: the cloud
# metadata service and ECS credential endpoints (link-local), loopback (the
# portal itself), and unspecified, multicast and reserved ranges. Not RFC 1918
# private space: the bots we scan are on the Okta VPN, and e.g. one.uat.atko.ai
# resolves to 172.27.x.x. Narrow it further with TDI_AXE_BLOCKED_NETWORKS
# (comma-separated CIDRs), e.g. the portal's own VPC range.
_BLOCKED_NETWORKS = [ipaddress.ip_network(n.strip(), strict=False) for n in os.environ.get(
    "TDI_AXE_BLOCKED_NETWORKS", "").split(",") if n.strip()]


def _private_ip(ip: "ipaddress._BaseAddress") -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        return True
    if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10"):
        return True  # carrier-grade NAT; the ECS task metadata v4 endpoint lives near here on some setups
    return any(ip in n for n in _BLOCKED_NETWORKS)


def _private_host(host: str) -> bool:
    """A literal internal name or blocked address (no DNS lookup)."""
    if host in ("localhost",) or host.endswith(".localhost") or host.endswith(".internal"):
        return True
    try:
        return _private_ip(ipaddress.ip_address(host.strip("[]")))
    except ValueError:
        return False


def _resolves_private(host: str) -> bool:
    """Does this name resolve to any address a scan must not reach
    (_private_ip)? Fails closed: a name that doesn't resolve is refused."""
    import socket
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return True
    return any(_private_ip(ipaddress.ip_address(info[4][0].split("%", 1)[0])) for info in infos)


def request_allowed(url: str, navigation: bool) -> bool:
    """The scan's outbound policy, applied to every browser request and every
    redirect hop (and to the Studio sign-in client): https only, never to a
    literal internal address. With TDI_AXE_ALLOWED_HOSTS set, also only to
    those hosts (navigations) or those plus the CDN hosts (subresources)."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme in ("data", "blob"):  # in-page content, no network request
        return not navigation
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or _private_host(host):
        return False
    if not ALLOWED_HOSTS:
        return True
    return _on(host, ALLOWED_HOSTS) or (not navigation and _on(host, SUBRESOURCE_HOSTS))


def axe_options(standard: str, best_practice: bool) -> dict:
    tags = list(STANDARDS.get(standard, STANDARDS[DEFAULT_STANDARD])[1])
    # passes come back with one node each, which keeps stored results small.
    opts: dict = {"resultTypes": ["violations", "incomplete"]}
    if tags:
        opts["runOnly"] = {"type": "tag", "values": tags + (["best-practice"] if best_practice else [])}
    return opts


def standard_label(standard: str, best_practice: bool) -> str:
    label = STANDARDS.get(standard, STANDARDS[DEFAULT_STANDARD])[0]
    return label + (" + best practice" if best_practice and standard != "all" else "")


# ---- WCAG tags ----

_WCAG_LEVEL_RE = re.compile(r"^wcag(\d)(\d?)(a{1,3})$")
_WCAG_SC_RE = re.compile(r"^wcag(\d)(\d)(\d{1,2})$")


def wcag_label(tag: str) -> str | None:
    """'wcag2a' -> 'WCAG 2 Level A', 'wcag21aa' -> 'WCAG 2.1 Level AA',
    'wcag412' -> 'WCAG 4.1.2', 'wcag1410' -> 'WCAG 1.4.10'; None otherwise."""
    m = _WCAG_LEVEL_RE.match(tag)
    if m:
        major, minor, level = m.groups()
        return f"WCAG {major}{'.' + minor if minor else ''} Level {level.upper()}"
    m = _WCAG_SC_RE.match(tag)
    if m:
        return "WCAG " + ".".join(m.groups())
    return None


def wcag_summary(tags: list[str]) -> str:
    labels = [l for l in (wcag_label(t) for t in tags or []) if l]
    return ", ".join(labels) if labels else "—"


def wcag_criteria(tags: list[str]) -> list[str]:
    """Only the success criteria ('WCAG 4.1.2'), not the levels."""
    return [l for t in tags or [] if _WCAG_SC_RE.match(t) and (l := wcag_label(t))]


# ---- credentials and sign-in ----

def credentials(project: str, env: str) -> tuple[str, str]:
    """(email, password) of the project's test user, from Secrets Manager.
    TDI_AXE_SECRET_<PROJECT>_<ENV> overrides the secret name."""
    name = os.environ.get(f"TDI_AXE_SECRET_{project.upper()}_{env.upper()}") or \
        PROJECTS[project]["secret"].format(ENV=env.upper())
    try:
        import boto3

        session = boto3.session.Session()
        region = SECRETS_REGION or session.region_name or "us-west-2"
        raw = session.client("secretsmanager", region_name=region).get_secret_value(SecretId=name)["SecretString"]
        data = json.loads(raw)
    except Exception as e:  # no credentials, no access, missing secret, not JSON
        raise ScanError(f"Couldn't read the test user from Secrets Manager ({name}): {_secret_problem(e)}") from e
    email, password = data.get("TEST_USER_EMAIL", ""), data.get("TEST_USER_PASSWORD", "")
    if not email or not password:
        raise ScanError(f"The secret {name} has no TEST_USER_EMAIL / TEST_USER_PASSWORD.")
    return email, password


def _secret_problem(e: Exception) -> str:
    """What went wrong reading a test-user secret, and what fixes it."""
    kind = type(e).__name__
    if kind in ("NoCredentialsError", "TokenRetrievalError", "SSOTokenLoadError", "UnauthorizedSSOTokenError"):
        return f"{kind}. Start the portal with AWS_PROFILE set to a profile that can read it (aws sso login first)."
    code = getattr(e, "response", {}).get("Error", {}).get("Code", "") if hasattr(e, "response") else ""
    if code == "AccessDeniedException":
        return ("access denied. The axe runner's AWS role isn't allowed to read it: on ECS it reads secrets "
                "matching the Terraform variable axe_test_user_secret_patterns (default *_Credentials).")
    if code == "ResourceNotFoundException":
        return "no such secret in this account and region."
    if isinstance(e, ValueError):
        return "the secret isn't JSON."
    return f"{code or kind}."


async def _first(page, selectors: list[str], timeout_ms: int):
    """The first of these selectors to become visible, or None."""
    deadline = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < deadline:
        for sel in selectors:
            loc = page.locator(sel).first
            try:
                if await loc.is_visible():
                    return loc
            except Exception:
                pass
        await asyncio.sleep(0.4)
    return None


async def sign_in_okta_one(context, base: str, email: str, password: str) -> None:
    """The CI suite's LoginPage flow: Continue with Okta, identifier, password,
    back on the chat page. Leaves the session cookies on the context."""
    page = await _new_tab(context)
    try:
        await page.goto(base + "/", wait_until="load", timeout=60_000)
        btn = await _first(page, ['role=button[name="Continue with Okta"]', "button:has-text('Continue with Okta')"], 30_000)
        if btn is None:
            raise ScanError("Sign-in failed: no \"Continue with Okta\" button on the login page.")
        await btn.click()
        ident = await _first(page, ["input[name='identifier']"], 30_000)
        if ident is None:
            raise ScanError("Sign-in failed: the Okta sign-in page didn't load.")
        await ident.fill(email)
        await ident.press("Enter")
        pw = await _first(page, ["input[type='password']", "input[name='credentials.passcode']"], 30_000)
        if pw is None:
            raise ScanError("Sign-in failed: Okta didn't ask for a password.")
        try:
            await pw.fill(password)
        except Exception:
            # Playwright's error carries a call log that can include the value
            # passed to fill(): drop it and its chain, so the password never
            # reaches a log or the page.
            raise ScanError("Sign-in failed: couldn't type into the password field.") from None
        submit = await _first(page, ["input[type='submit'][value='Verify']", "input[type='submit'][value='Sign in']",
                                     "button:has-text('Verify')", "button:has-text('Sign in')"], 10_000)
        if submit is None:
            raise ScanError("Sign-in failed: no Verify button on the password step.")
        await submit.click()
        if await _first(page, ["textarea[placeholder*='Ask']"], 60_000) is None:
            raise ScanError("Sign-in failed: Okta One didn't open after the password step.")
    finally:
        await page.close()


def studio_session_cookie(base: str, email: str, password: str) -> str:
    """Browserless NextAuth + Okta login (the CI suite's okta_one_studio/auth.py),
    returning the __Secure-authjs.session-token value."""
    host = urlparse(base).hostname or ""
    # The Studio host itself gets the same check as every later hop, before
    # the first request goes out.
    if not request_allowed(base + "/", navigation=True) or _resolves_private(host):
        raise ScanError(f"Studio sign-in failed: {host} isn't a host the portal opens.")
    try:
        with httpx.Client(timeout=30, follow_redirects=False) as c:
            csrf = c.get(f"{base}/api/auth/csrf").json().get("csrfToken", "")
            if not csrf:
                raise ScanError("Studio sign-in failed: no CSRF token.")
            r = c.post(f"{base}/api/auth/signin/okta", data={"csrfToken": csrf, "callbackUrl": base, "json": "true"})
            authorize = r.headers.get("location", "")
            if not authorize:
                try:
                    authorize = r.json().get("url", "")
                except ValueError:
                    authorize = ""
            if not authorize:
                raise ScanError(f"Studio sign-in failed: no Okta authorize URL (HTTP {r.status_code}).")
            parsed = urlparse(authorize)
            # Checked like every redirect hop below, before the credentials are sent.
            if not request_allowed(authorize, navigation=True) or _resolves_private(parsed.hostname or ""):
                raise ScanError(f"Studio sign-in failed: Okta is at {parsed.hostname}, which the portal doesn't open.")
            authn = c.post(f"{parsed.scheme}://{parsed.netloc}/api/v1/authn",
                           json={"username": email, "password": password}, headers={"Accept": "application/json"})
            data = authn.json() if authn.status_code == 200 else {}
            if data.get("status") != "SUCCESS" or not data.get("sessionToken"):
                raise ScanError(f"Studio sign-in failed: Okta answered {data.get('status') or authn.status_code}.")
            params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            params["sessionToken"] = data["sessionToken"]
            url = urlunparse(parsed._replace(query=urlencode(params)))
            for _ in range(10):  # follow by hand so every hop's cookies are kept
                if not request_allowed(url, navigation=True) or _resolves_private(urlparse(url).hostname or ""):
                    raise ScanError(f"Studio sign-in failed: a redirect went to {urlparse(url).hostname}, "
                                    "which the portal doesn't open.")
                r = c.get(url)
                if r.status_code not in (301, 302, 303, 307, 308):
                    break
                url = str(r.url.join(r.headers["location"]))
            cookie = c.cookies.get("__Secure-authjs.session-token")
    except httpx.HTTPError as e:
        raise ScanError(f"Studio sign-in failed: couldn't reach {type(e).__name__}.") from e
    if not cookie:
        raise ScanError("Studio sign-in failed: no session cookie was set.")
    return cookie


# ---- progress ----

@dataclass
class ScanProgress:
    """Written by the scan thread, read by the page. Lists are only appended to."""
    steps: list[dict] = field(default_factory=list)  # {"label", "state": pending|active|done|error, "note"}
    log: list[str] = field(default_factory=list)
    cancel: threading.Event = field(default_factory=threading.Event)
    started: float = field(default_factory=time.monotonic)
    done: bool = False

    def say(self, line: str) -> None:
        self.log.append(f"{time.monotonic() - self.started:5.1f}s  {line}")

    def step(self, i: int, state: str, note: str = "") -> None:
        self.steps[i] = {**self.steps[i], "state": state, "note": note or self.steps[i].get("note", "")}

    def check(self) -> None:
        if self.cancel.is_set():
            raise Cancelled()


# A session cookie someone pastes for custom pages behind a login (e.g. the
# portal itself). Sent only to that one host over https, never saved with the
# scan, the report or the job once the scan ends.
COOKIE_NAME_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,128}$")
MAX_COOKIE_VALUE = 8192
MAX_COOKIES = 5


def check_cookies(cookies: list[dict], allowed_hosts: set[str], env: str = "uat") -> list[dict]:
    """Validate pasted cookies: a token-safe name, a value with no control
    characters or ';', and a host that one of the scan's custom pages is on.
    Never in prod, and never for a known production host. Returns them
    normalised ({"name", "value", "host"}); raises ScanError."""
    out = []
    if cookies and env not in SIGN_IN_ENVS:
        raise ScanError("Session cookies are for dev and uat only. In prod, scan public pages only.")
    if len(cookies) > MAX_COOKIES:
        raise ScanError(f"Up to {MAX_COOKIES} cookies per scan.")
    for c in cookies:
        name, value, host = str(c.get("name", "")).strip(), str(c.get("value", "")).strip(), str(c.get("host", "")).strip().lower()
        if not COOKIE_NAME_RE.match(name):
            raise ScanError("A cookie name may only have letters, digits and !#$%&'*+.^_`|~-.")
        if not value or len(value) > MAX_COOKIE_VALUE or any(ch in value for ch in ";\r\n\0") \
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ScanError(f"The value of cookie {name} is empty, too long, or has ';' or control characters.")
        if host not in allowed_hosts:
            raise ScanError(f"Cookie {name} is for {host or 'no host'}; add a page on that host first.")
        # "one.atko.ai." is the same host as "one.atko.ai" (DNS root dot).
        if host.rstrip(".") in PROD_HOSTS:
            raise ScanError(f"{host} is a production site: scan its public pages only, without a session cookie.")
        out.append({"name": name, "value": value, "host": host})
    return out


def plan_steps(pages: list[dict], sign_in: bool) -> list[dict]:
    steps = [{"label": "Start the browser", "state": "pending", "note": ""}]
    if sign_in and any(not p["public"] for p in pages):
        steps.append({"label": "Sign in as the test user", "state": "pending", "note": ""})
    steps += [{"label": "Scan " + p["name"], "state": "pending", "note": ""} for p in pages]
    steps.append({"label": "Build the report", "state": "pending", "note": ""})
    return steps


# ---- the scan ----

def run_scan(cfg: dict, progress: ScanProgress) -> dict:
    """Run a scan to completion on the calling thread (it gets its own event
    loop). cfg: project, env, pages, sign_in, standard, best_practice,
    viewport, wait, screenshots. Returns the result stored with the scan."""
    return asyncio.run(_scan(cfg, progress))


async def _settle(page, wait: str) -> None:
    if wait == "5s":
        await page.wait_for_timeout(5000)
        return
    try:
        await page.wait_for_load_state("networkidle", timeout=15_000)
    except Exception:
        pass  # long-polling pages never go idle; scan what's there
    if wait == "idle2":
        await page.wait_for_timeout(2000)


async def _hop_allowed(url: str, navigation: bool) -> bool:
    if not request_allowed(url, navigation):
        return False
    if urlparse(url).scheme != "https":  # data:/blob: never touch the network
        return True
    return not await asyncio.to_thread(_resolves_private, (urlparse(url).hostname or "").lower())


async def guard_websockets(context) -> None:
    """Apply the same outbound policy to WebSocket handshakes, which CDP Fetch
    doesn't pause. Register before any page exists. A socket to a host the
    policy refuses is closed without connecting; an allowed one is passed
    through to the server."""
    async def handle(ws) -> None:
        url = ws.url.replace("wss://", "https://", 1) if ws.url.startswith("wss://") else ws.url
        try:
            allowed = await _hop_allowed(url, False)
        except Exception:
            allowed = False
        if allowed:
            ws.connect_to_server()
        else:
            await ws.close(code=1008, reason="blocked")

    await context.route_web_socket(re.compile(".*"), handle)


async def guard_page(context, page) -> None:
    """Check every request a tab makes, every redirect hop included, before it
    leaves the browser.

    Playwright's page.route() only sees the first URL of a redirect chain, so a
    page on an allowed host could 302 the browser anywhere. Chromium's own
    interception (CDP Fetch, request stage) pauses each hop, redirects included,
    so the policy is applied there: request_allowed, and no name that resolves
    to a blocked address. A refused hop fails with BlockedByClient and is never
    sent.

    Not covered: Chromium resolves the name again when it connects, so a name
    that re-resolves between the two lookups (DNS rebinding) isn't caught. On
    ECS the task's security group egress is the network-level backstop."""
    cdp = await context.new_cdp_session(page)
    await cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": "Request"}]})

    async def paused(ev):
        rid, url = ev["requestId"], ev["request"]["url"]
        navigation = ev.get("resourceType") == "Document"
        try:
            if await _hop_allowed(url, navigation):
                await cdp.send("Fetch.continueRequest", {"requestId": rid})
            else:
                await cdp.send("Fetch.failRequest", {"requestId": rid, "errorReason": "BlockedByClient"})
        except Exception:
            pass  # the tab closed meanwhile

    cdp.on("Fetch.requestPaused", lambda ev: asyncio.ensure_future(paused(ev)))


# No popups: window.open() or a target=_blank link would open a tab that
# guard_page never attached to, so its requests would go unchecked.
BROWSER_ARGS = ["--block-new-web-contents"]

# Dedicated and shared workers are separate CDP targets with their own network
# stack, so a blob-backed Worker could fetch a host guard_page never sees. The
# page-level Fetch session can't be attached to them from Playwright, so they
# are removed in every frame before any page script runs (add_init_script runs
# in child frames too). Pages that need a worker lose it during the scan.
NO_WORKERS_JS = """
for (const name of ["Worker", "SharedWorker"]) {
  try { Object.defineProperty(globalThis, name, {value: undefined, configurable: false, writable: false}); }
  catch (e) { try { globalThis[name] = undefined; } catch (_) {} }
}
"""


async def _new_tab(context):
    page = await context.new_page()
    await guard_page(context, page)
    return page


async def _scan(cfg: dict, progress: ScanProgress) -> dict:
    from axe_playwright_python.async_playwright import Axe
    from playwright.async_api import async_playwright

    pages = cfg["pages"]
    project, env = cfg["project"], cfg["env"]
    need_sign_in = cfg["sign_in"] and any(not p["public"] for p in pages)
    _, width, height = VIEWPORTS.get(cfg["viewport"], VIEWPORTS["desktop"])
    options = axe_options(cfg["standard"], cfg["best_practice"])
    axe = Axe()
    i = 0
    result = {"pages": [], "axe_version": "", "browser": ""}

    progress.step(i, "active")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=BROWSER_ARGS)
        try:
            result["browser"] = f"Chromium {browser.version.split('.')[0]} · {width}×{height}"
            # Service workers fetch outside the tab, where guard_page can't see;
            # block them so every request goes through it.
            opts = {"viewport": {"width": width, "height": height}, "service_workers": "block"}
            signed_in = await browser.new_context(**opts)
            signed_out = await browser.new_context(**opts)
            # Pasted session cookies go on a third context, used only for the
            # custom pages on those hosts. host-only (no leading dot), https only.
            cookies = cfg.get("cookies") or []
            with_cookies = await browser.new_context(**opts) if cookies else None
            if with_cookies is not None:
                await with_cookies.add_cookies([{"name": c["name"], "value": c["value"], "url": f"https://{c['host']}/",
                                                 "secure": True, "httpOnly": True, "sameSite": "Lax"} for c in cookies])
            cookie_hosts = {c["host"] for c in cookies}
            for ctx in (signed_in, signed_out, with_cookies):
                if ctx is None:
                    continue
                await ctx.add_init_script(NO_WORKERS_JS)
                await guard_websockets(ctx)
            progress.step(i, "done", result["browser"])
            progress.say("browser started: " + result["browser"])
            i += 1
            progress.check()

            if need_sign_in:
                progress.step(i, "active")
                if (project, env) in NO_SIGN_IN or project not in PROJECTS:
                    raise ScanError("Signed-in scans aren't available here; scan public pages only.")
                email, password = await asyncio.to_thread(credentials, project, env)
                base = base_url(project, env)
                progress.say(f"signing in as {email}")
                if PROJECTS[project]["login"] == "okta_one":
                    await sign_in_okta_one(signed_in, base, email, password)
                else:
                    cookie = await asyncio.to_thread(studio_session_cookie, base, email, password)
                    await signed_in.add_cookies([{"name": "__Secure-authjs.session-token", "value": cookie,
                                                  "domain": urlparse(base).hostname, "path": "/",
                                                  "secure": True, "httpOnly": True, "sameSite": "Lax"}])
                del password
                progress.step(i, "done", email)
                progress.say("signed in")
                i += 1
                progress.check()

            for pg in pages:
                progress.step(i, "active")
                ctx = signed_out if pg["public"] or not cfg["sign_in"] else signed_in
                if with_cookies is not None and pg.get("cookie") and (urlparse(pg["url"]).hostname or "").lower() in cookie_hosts:
                    ctx = with_cookies
                tab = await _new_tab(ctx)
                entry = {"name": pg["name"], "url": pg["url"], "final_url": "", "public": pg["public"],
                         "violations": [], "incomplete": [], "passes": [], "inapplicable": 0,
                         "screenshot": "", "error": ""}
                try:
                    try:
                        response = await tab.goto(pg["url"], wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
                    except Exception as e:
                        if "ERR_BLOCKED_BY_CLIENT" in str(e):
                            raise ScanError("the page (or a redirect) goes to a host the portal doesn't open") from e
                        raise
                    # goto() doesn't raise on 4xx/5xx: an error page isn't the
                    # page asked for, and its findings would skew the comparison.
                    if response is not None and response.status >= 400:
                        raise ScanError(f"the page answered HTTP {response.status}")
                    if not host_allowed(tab.url):
                        raise ScanError(f"the page redirected to {urlparse(tab.url).hostname}, which isn't allowed")
                    _check_cookie_landing(pg, tab.url)
                    await _settle(tab, cfg["wait"])
                    if pg.get("action") == "chat":
                        box = await _first(tab, ["textarea[placeholder*='Ask']"], 20_000)
                        if box is None:
                            raise ScanError("no chat box to send the message")
                        await box.fill(CHAT_PROMPT)
                        await box.press("Enter")
                        progress.say(f"{pg['name']}: sent \"{CHAT_PROMPT}\", waiting for the answer")
                        await tab.wait_for_timeout(12_000)
                    # Again after the wait (and any action): a single-page app
                    # can send the browser to its login with JavaScript after
                    # DOMContentLoaded, which the check above can't see.
                    _check_cookie_landing(pg, tab.url)
                    progress.check()
                    res = (await _cancellable(axe.run(tab, options=options), AXE_TIMEOUT_S, progress,
                                              "axe didn't finish on this page in time")).response
                    entry["final_url"] = tab.url
                    entry["violations"] = res.get("violations", [])
                    entry["incomplete"] = res.get("incomplete", [])
                    entry["passes"] = [{"id": r.get("id", ""), "description": r.get("description", ""),
                                        "help": r.get("help", "")} for r in res.get("passes", [])]
                    entry["inapplicable"] = len(res.get("inapplicable", []))
                    result["axe_version"] = (res.get("testEngine") or {}).get("version", "")
                    if cfg.get("screenshots"):
                        # Optional: a failed capture keeps the findings.
                        try:
                            shot = await _cancellable(tab.screenshot(type="jpeg", quality=55), SCREENSHOT_TIMEOUT_S,
                                                      progress, "the screenshot took too long")
                            entry["screenshot"] = base64.b64encode(shot).decode()
                        except Cancelled:
                            raise
                        except Exception as e:
                            progress.say(f"{pg['name']}: no screenshot ({_short_error(e)})")
                    n = len(entry["violations"])
                    note = f"{n} violation{'s' if n != 1 else ''} · {len(entry['passes'])} passed"
                    progress.step(i, "done", note)
                    progress.say(f"{pg['name']}: {note}")
                except Cancelled:
                    raise
                except Exception as e:
                    msg = str(e) if isinstance(e, ScanError) else _short_error(e)
                    entry["error"] = msg
                    progress.step(i, "error", msg)
                    progress.say(f"{pg['name']}: couldn't scan: {msg}")
                finally:
                    await tab.close()
                result["pages"].append(entry)
                i += 1
                progress.check()
        finally:
            await browser.close()

    progress.step(i, "active")
    if all(pg["error"] for pg in result["pages"]):
        progress.step(i, "error", "no page could be scanned")
        raise ScanError("No page could be scanned: " + result["pages"][0]["error"])
    progress.step(i, "done")
    progress.say("report ready")
    return result


def _check_cookie_landing(pg: dict, url: str) -> None:
    """A page scanned with a pasted session cookie that lands on another host
    was sent to a login: the cookie is missing, expired or wrong. Scanning the
    login page instead would report the wrong page."""
    if not pg.get("cookie"):
        return
    now, wanted = (urlparse(url).hostname or "").lower(), (urlparse(pg["url"]).hostname or "").lower()
    if now != wanted:
        raise ScanError(f"redirected to sign-in at {now}: the session cookie is missing, expired or not valid "
                        "for this site. Copy a fresh one and try again.")


AXE_TIMEOUT_S = 90
SCREENSHOT_TIMEOUT_S = 20


async def _cancellable(aw, timeout_s: float, progress: "ScanProgress", what: str):
    """Await `aw` with a deadline, giving up early if the scan is cancelled.
    The tab is closed by the caller either way, which ends the page work."""
    task = asyncio.ensure_future(aw)
    deadline = time.monotonic() + timeout_s
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=0.5)
            if done:
                return task.result()
            progress.check()
            if time.monotonic() > deadline:
                raise ScanError(what)
    finally:
        if not task.done():
            task.cancel()


def _short_error(e: Exception) -> str:
    text = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    if "Timeout" in type(e).__name__ or "Timeout" in text:
        return "the page didn't load in time"
    if "ERR_NAME_NOT_RESOLVED" in text:
        return "the host name doesn't resolve (are you on the VPN?)"
    if "ERR_CERT_" in text:
        return "the site's TLS certificate isn't valid for this host"
    if "ERR_" in text:
        return re.search(r"net::ERR_[A-Z_]+", text).group(0) if re.search(r"net::ERR_[A-Z_]+", text) else text[:160]
    return text[:160]


# ---- summaries ----

def node_key(page: str, rule: str, node: dict) -> tuple[str, str, str]:
    """(page, rule, element). A tuple, so a page name with "|" in it can't
    be split in the wrong place."""
    return page, rule, ", ".join(map(str, node.get("target", [])))


def finding_keys(result: dict) -> set[tuple[str, str, str]]:
    return {node_key(pg["name"], v.get("id", ""), n)
            for pg in result.get("pages", []) for v in pg.get("violations", []) for n in v.get("nodes", [])}


def summarize(result: dict) -> dict:
    """The numbers shown with a scan (and stored with it for the history)."""
    pages = result.get("pages", [])
    impact = {k: 0 for k in IMPACTS}
    rules, wcag = set(), 0
    violations = elements = passed = review = 0
    for pg in pages:
        for v in pg.get("violations", []):
            violations += 1
            rules.add(v.get("id", ""))
            n = len(v.get("nodes", []))
            elements += n
            impact[v.get("impact") or "minor"] = impact.get(v.get("impact") or "minor", 0) + n
            wcag += 1 if wcag_criteria(v.get("tags", [])) else 0
        passed += len(pg.get("passes", []))
        review += len(pg.get("incomplete", []))
    return {"violations": violations, "rules": len(rules), "elements": elements, "impact": impact,
            "passed": passed, "review": review, "wcag": wcag, "pages": len(pages),
            "failed_pages": sum(1 for pg in pages if pg.get("error"))}


def comparable_pages(result: dict, previous: dict) -> set[str]:
    """Pages scanned successfully in both runs, at the same URL: a page that
    wasn't scanned (or failed to load) in either can't show anything as fixed
    or new, and two custom pages that share a name but not a URL are different
    pages."""
    ok = lambda r: {(pg["name"], pg.get("url", "")) for pg in r.get("pages", []) if not pg.get("error")}  # noqa: E731
    return {name for name, _ in ok(result) & ok(previous)}


def compare(result: dict, previous: dict | None, scope_now: str = "", scope_before: str = "") -> dict | None:
    """Fixed / new / still open failing elements against an earlier scan, over
    the pages both scans covered. None when there's nothing fair to compare:
    no earlier scan, different rules (standard / best practice), or no page
    in common."""
    if previous is None or scope_now != scope_before:
        return None
    pages = comparable_pages(result, previous)
    if not pages:
        return None
    keep = lambda keys: {k for k in keys if k[0] in pages}  # noqa: E731
    now, before = keep(finding_keys(result)), keep(finding_keys(previous))
    return {"fixed": len(before - now), "new": len(now - before), "open": len(now & before),
            "pages": len(pages)}


def new_finding_keys(result: dict, previous: dict) -> set[tuple[str, str, str]]:
    """Elements failing now that didn't before, on the pages both scans covered
    (the same scope as compare, so the "new" badges match its count)."""
    pages = comparable_pages(result, previous)
    return {k for k in finding_keys(result) - finding_keys(previous) if k[0] in pages}


def by_rule(result: dict, new_keys: set[tuple[str, str, str]] | None = None) -> list[dict]:
    """One entry per failing rule across all pages, worst impact first."""
    rules: dict[str, dict] = {}
    for pg in result.get("pages", []):
        for v in pg.get("violations", []):
            r = rules.setdefault(v.get("id", ""), {
                "id": v.get("id", ""), "impact": v.get("impact") or "minor", "description": v.get("description", ""),
                "help": v.get("help", ""), "help_url": v.get("helpUrl", ""), "wcag": wcag_summary(v.get("tags", [])),
                "pages": {}, "nodes": [], "fixes": set()})
            r["pages"][pg["name"]] = r["pages"].get(pg["name"], 0) + len(v.get("nodes", []))
            for n in v.get("nodes", []):
                fixes = [c.get("message", "") for c in n.get("any", []) + n.get("all", []) + n.get("none", []) if c.get("message")]
                r["fixes"].update(fixes)
                r["nodes"].append({"page": pg["name"], "target": ", ".join(map(str, n.get("target", []))),
                                   "html": n.get("html", ""), "summary": n.get("failureSummary", ""),
                                   "new": bool(new_keys) and node_key(pg["name"], r["id"], n) in new_keys})
    out = []
    for r in rules.values():
        r["fixes"] = sorted(r["fixes"]) or [r["help"]]
        r["count"] = len(r["nodes"])
        out.append(r)
    order = {k: i for i, k in enumerate(IMPACTS)}
    return sorted(out, key=lambda r: (order.get(r["impact"], 9), -r["count"], r["id"]))


# ---- downloads ----

def report_name(project_label: str, env: str, when: str, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", project_label.lower()).strip("-") or "scan"
    return f"{slug}_{env}_accessibility_{when}.{ext}"


# Spreadsheets run a cell that starts with one of these as a formula (OWASP's
# CSV injection list). Page names are user-entered and HTML comes from the
# scanned page, so every text cell is neutralised with a leading quote.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def report_csv(result: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Page", "Page URL", "Rule", "Impact", "Description", "WCAG", "Selector", "HTML", "How to fix", "Learn more"])
    for pg in result.get("pages", []):
        for v in pg.get("violations", []):
            for n in v.get("nodes", []):
                w.writerow([_cell(x) for x in (
                    pg["name"], pg.get("final_url") or pg["url"], v.get("id", ""), v.get("impact") or "minor",
                    v.get("help", ""), wcag_summary(v.get("tags", [])), ", ".join(map(str, n.get("target", []))),
                    n.get("html", ""), n.get("failureSummary", ""), v.get("helpUrl", ""))])
    return buf.getvalue()


def report_json(result: dict, meta: dict) -> str:
    pages = [{k: v for k, v in pg.items() if k != "screenshot"} for pg in result.get("pages", [])]
    return json.dumps({**meta, "axe_version": result.get("axe_version", ""), "browser": result.get("browser", ""),
                       "pages": pages}, indent=2)


def _anchor(name: str) -> str:
    return "page_" + name.encode("utf-8").hex()


def _badge(count: int) -> str:
    cls = "badge-fail" if count else "badge-pass"
    return f'<span class="badge {cls}">{count} violation{"s" if count != 1 else ""}</span>'


def _violation_row(i: int, v: dict) -> str:
    impact = escape(v.get("impact") or "minor")
    return (f"<tr><td>{i}</td><td>{escape(v.get('description', ''))}</td><td>{escape(v.get('id', ''))}</td>"
            f"<td>{escape(wcag_summary(v.get('tags', [])))}</td><td class=\"impact-{impact}\">{impact}</td>"
            f"<td>{len(v.get('nodes', []))}</td></tr>")


def _violation_detail(i: int, v: dict) -> str:
    fixes, blocks = set(), []
    for n, node in enumerate(v.get("nodes", []), start=1):
        for item in node.get("all", []) + node.get("any", []) + node.get("none", []):
            if item.get("message"):
                fixes.add(item["message"])
        blocks.append(f"""
          <div class="node-block">
            <p><strong>Element location ({n})</strong></p>
            <pre class="selector">{escape(", ".join(map(str, node.get("target", []))))}</pre>
            <p><strong>Element source</strong></p>
            <pre class="snippet">{escape(node.get("html", ""))}</pre>
          </div>""")
    fix_list = "".join(f"<li>{escape(f)}</li>" for f in sorted(fixes)) or f"<li>{escape(v.get('help', ''))}</li>"
    return f"""
    <div class="violation-detail">
      <h3>{i}. {escape(v.get('description', ''))}</h3>
      <p class="rule-id">{escape(v.get('id', ''))}
        <a href="{escape(v.get('helpUrl', '#'))}" target="_blank" rel="noopener" class="learn-more">Learn more</a></p>
      <p class="help-text">{escape(v.get('help', ''))}</p>
      <div class="detail-columns">
        <div class="left-col">{''.join(blocks)}</div>
        <div class="right-col"><p><strong>To solve this violation, you need to...</strong></p><ul>{fix_list}</ul></div>
      </div>
    </div>"""


def _page_section(pg: dict) -> str:
    vs, passes, incomplete = pg.get("violations", []), pg.get("passes", []), pg.get("incomplete", [])
    url = pg.get("final_url") or pg.get("url", "")
    if pg.get("error"):
        found = f'<p class="page-error">This page couldn\'t be scanned: {escape(pg["error"])}</p>'
    else:
        found = f"<p>axe-core found {_badge(len(vs))}</p>"
    table = "" if not vs else f"""
      <table class="violations-table">
        <thead><tr><th>#</th><th>Description</th><th>Axe rule ID</th><th>WCAG</th><th>Impact</th><th>Count</th></tr></thead>
        <tbody>{''.join(_violation_row(i, v) for i, v in enumerate(vs, start=1))}</tbody>
      </table>
      <h2 class="failed-heading">Failed</h2>
      {''.join(_violation_detail(i, v) for i, v in enumerate(vs, start=1))}"""
    shot = (f'<details class="collapsible"><summary>Screenshot of the page as scanned</summary>'
            f'<img class="shot" alt="Screenshot of {escape(pg["name"])}" src="data:image/jpeg;base64,{pg["screenshot"]}"></details>'
            if pg.get("screenshot") else "")

    def checks(items: list[dict]) -> str:
        return "".join(f"<li>{escape(c.get('id', ''))} — {escape(c.get('description', ''))}</li>" for c in items)

    return f"""
    <section class="page-section" id="{_anchor(pg['name'])}">
      <h1>Axe-core&reg; Accessibility Results — {escape(pg['name'])}</h1>
      <p class="page-url">Page URL: <a href="{escape(url)}" target="_blank" rel="noopener">{escape(url)}</a></p>
      {found}
      {table}
      <details class="collapsible"><summary>axe returned {len(passes)} passed axe checks. Expand details on click</summary>
        <ul>{checks(passes)}</ul></details>
      <details class="collapsible"><summary>axe returned {len(incomplete)} incomplete checks. Expand details on click</summary>
        <ul>{checks(incomplete)}</ul></details>
      {shot}
    </section>"""


_STYLE = """
body { font-family: -apple-system, Arial, sans-serif; max-width: 1100px; margin: 40px auto; padding: 0 20px; color: #1a1a2e; }
h1 { font-size: 1.8em; }
.meta { color: #555; font-size: .9em; }
.page-url { color: #555; overflow-wrap: anywhere; }
.page-error { color: #b91c1c; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 4px; font-weight: bold; color: #fff; }
.badge-fail { background: #b45309; }
.badge-pass { background: #15803d; }
table.violations-table { width: 100%; border-collapse: collapse; margin: 16px 0; }
table.violations-table th, table.violations-table td { border: 1px solid #ddd; padding: 8px; text-align: left; font-size: 0.9em; }
table.violations-table th { background: #f3f4f6; }
.impact-critical { color: #b91c1c; font-weight: bold; }
.impact-serious { color: #c2410c; font-weight: bold; }
.impact-moderate { color: #92400e; }
.impact-minor { color: #4b5563; }
.failed-heading { border-bottom: 2px solid #1a1a2e; padding-bottom: 4px; }
.violation-detail { border: 1px solid #ddd; border-radius: 6px; padding: 16px; margin: 12px 0; }
.rule-id { color: #6b21a8; font-family: monospace; }
.learn-more { float: right; }
.detail-columns { display: flex; gap: 24px; }
.left-col, .right-col { flex: 1; min-width: 0; }
pre.selector, pre.snippet { background: #f3f4f6; padding: 8px; border-radius: 4px; overflow-x: auto; white-space: pre-wrap; }
.collapsible { margin: 10px 0; background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 4px; padding: 8px 12px; }
.shot { max-width: 100%; border: 1px solid #e5e7eb; margin-top: 8px; }
.page-section { margin-bottom: 48px; border-bottom: 4px solid #e5e7eb; padding-bottom: 24px; }
.report-index { margin-bottom: 40px; padding-bottom: 24px; border-bottom: 4px solid #1a1a2e; }
.index-list { list-style: none; padding: 0; }
.index-list li { padding: 8px 0; border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between; }
.index-list a { font-weight: bold; color: #1a1a2e; text-decoration: none; }
.index-list a:hover { text-decoration: underline; }
@media (max-width: 700px) { .detail-columns { flex-direction: column; } }
"""


def report_html(result: dict, meta: dict) -> str:
    """meta: title, env, when, by, standard."""
    pages = result.get("pages", [])
    title = f"{meta.get('title', 'Accessibility')} — Accessibility Report"
    rows = "".join(
        f'<li><a href="#{_anchor(pg["name"])}">Axe-core&reg; Accessibility Results — {escape(pg["name"])}</a>'
        f'{_badge(len(pg.get("violations", []))) if not pg.get("error") else "<span class=page-error>not scanned</span>"}</li>'
        for pg in pages)
    info = " · ".join(escape(x) for x in [meta.get("env", ""), meta.get("when", ""), meta.get("standard", ""),
                                            f"axe-core {result.get('axe_version', '')}", result.get("browser", ""),
                                            f"by {meta['by']}" if meta.get("by") else ""] if x)
    body = f"""
    <section class="report-index">
      <h1>{escape(title)}</h1>
      <p class="meta">{info}</p>
      <p>Pages scanned:</p>
      <ul class="index-list">{rows}</ul>
    </section>""" + "".join(_page_section(pg) for pg in pages) if pages else "<p>No accessibility scan results found.</p>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <style>{_STYLE}</style>
</head>
<body>
<main>{body}</main>
</body>
</html>"""
