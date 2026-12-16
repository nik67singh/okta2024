"""Tests for the Accessibility tab: URL checks, summaries, reports and the store.

Built from made-up axe results, so no browser, network or AWS is needed.
"""

import csv
import io
import json

import pytest

from tdi_portal import axe_scan as ax
from tdi_portal import axe_store


def node(target, html="<div></div>", message="Fix it"):
    return {"target": [target], "html": html, "failureSummary": "Fix any of the following:\n  " + message,
            "any": [{"message": message}], "all": [], "none": []}


def violation(rule="nested-interactive", impact="serious", tags=("wcag2a", "wcag412"), nodes=None):
    return {"id": rule, "impact": impact, "tags": list(tags), "description": f"{rule} description",
            "help": f"{rule} help", "helpUrl": f"https://dequeuniversity.com/rules/axe/4.11/{rule}",
            "nodes": nodes if nodes is not None else [node("#a"), node("#b")]}


def page(name="Landing Page", violations=None, error="", passes=2, incomplete=0):
    return {"name": name, "url": "https://one.uat.atko.ai/", "final_url": "https://one.uat.atko.ai/", "public": False,
            "violations": violations or [], "incomplete": [{"id": "color-contrast", "description": "contrast"}] * incomplete,
            "passes": [{"id": f"rule-{i}", "description": f"passes {i}"} for i in range(passes)],
            "inapplicable": 0, "screenshot": "", "error": error}


def result(*pages):
    return {"pages": list(pages), "axe_version": "4.11.0", "browser": "Chromium 148 · 1440×900"}


# ---- URLs ----

@pytest.mark.parametrize("url", ["https://one.uat.atko.ai/", "https://studio.one.atko.ai/agents", "https://help.okta.com/x",
                                 "https://wiki.corp.example.net/page", "https://10.20.30.40/app"])  # internal sites too
def test_allowed_urls(url):
    assert ax.check_url(url) == url


@pytest.mark.parametrize("url", [
    "http://one.uat.atko.ai/",            # not https
    "https://169.254.169.254/latest/",    # instance metadata
    "https://169.254.170.2/v2/credentials",  # ECS task credentials
    "https://localhost/",
    "https://127.0.0.1/",
    "https://[::1]/",
    "https://x.internal/",
    "file:///etc/passwd",
    "one.uat.atko.ai",
])
def test_refused_urls(url):
    with pytest.raises(ax.ScanError):
        ax.check_url(url)


@pytest.fixture
def allowlist(monkeypatch):
    """TDI_AXE_ALLOWED_HOSTS set: back to the old, narrow policy."""
    monkeypatch.setattr(ax, "ALLOWED_HOSTS", ["atko.ai", "okta.com", "oktapreview.com", "okta-emea.com"])


@pytest.mark.parametrize("url", ["https://atko.ai.evil.com/",   # suffix trick
                                 "https://evilatko.ai/",         # no dot before the allowed host
                                 "https://wiki.corp.example.net/"])
def test_an_allowlist_still_limits_hosts(allowlist, url):
    with pytest.raises(ax.ScanError, match="only scans"):
        ax.check_url(url)
    assert ax.check_url("https://one.uat.atko.ai/") == "https://one.uat.atko.ai/"


def test_private_hosts_are_blocked_in_the_browser():
    for host in ("169.254.169.254", "169.254.170.2", "localhost", "127.0.0.1", "[::1]", "0.0.0.0", "x.internal"):
        assert ax._private_host(host), host
    # VPN-internal addresses stay reachable: the bots live there (one.uat.atko.ai is 172.27.x.x).
    assert not ax._private_host("172.27.150.172") and not ax._private_host("10.0.0.1")
    assert not ax._private_host("one.uat.atko.ai")


def test_preset_pages_follow_the_environment():
    pages = ax.preset_pages("okta_one", "dev")
    assert [p["url"] for p in pages] == ["https://one.dev.atko.ai/login", "https://one.dev.atko.ai/", "https://one.dev.atko.ai/"]
    assert pages[0]["public"] and pages[2]["action"] == "chat"
    assert ax.preset_pages("custom", "uat") == []


# ---- axe options and WCAG labels ----

def test_axe_options():
    opts = ax.axe_options("wcag21aa", True)
    assert opts["runOnly"]["values"] == ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]
    assert "runOnly" not in ax.axe_options("all", True)
    assert ax.standard_label("wcag21aa", True) == "WCAG 2.1 AA + best practice"
    assert ax.standard_label("all", True) == "All axe rules"


@pytest.mark.parametrize("tag,label", [
    ("wcag2a", "WCAG 2 Level A"), ("wcag21aa", "WCAG 2.1 Level AA"), ("wcag2aaa", "WCAG 2 Level AAA"),
    ("wcag412", "WCAG 4.1.2"), ("wcag1410", "WCAG 1.4.10"), ("best-practice", None), ("cat.forms", None),
])
def test_wcag_label(tag, label):
    assert ax.wcag_label(tag) == label


def test_wcag_criteria_only_counts_success_criteria():
    assert ax.wcag_criteria(["wcag2a", "wcag412", "best-practice"]) == ["WCAG 4.1.2"]
    assert ax.wcag_summary([]) == "—"


# ---- summaries ----

def test_summarize_counts_rules_elements_and_impact():
    r = result(page("Landing Page", [violation(), violation("region", "moderate", ("best-practice",), [node("textarea")])],
                    incomplete=1),
               page("Login Page", [violation()]),
               page("Broken", error="the page didn't load in time", passes=0))
    s = ax.summarize(r)
    assert s["violations"] == 3 and s["rules"] == 2 and s["elements"] == 5
    assert s["impact"] == {"critical": 0, "serious": 4, "moderate": 1, "minor": 0}
    assert s["passed"] == 4 and s["review"] == 1 and s["wcag"] == 2
    assert s["pages"] == 3 and s["failed_pages"] == 1


def test_by_rule_merges_pages_worst_first():
    r = result(page("Landing Page", [violation("region", "moderate", (), [node("x")]), violation()]),
               page("Chat", [violation(nodes=[node("#c")])]))
    rules = ax.by_rule(r)
    assert [x["id"] for x in rules] == ["nested-interactive", "region"]
    top = rules[0]
    assert top["count"] == 3 and top["pages"] == {"Landing Page": 2, "Chat": 1}
    assert top["fixes"] == ["Fix it"] and top["wcag"] == "WCAG 2 Level A, WCAG 4.1.2"


def test_compare_fixed_new_open():
    before = result(page("Landing Page", [violation(nodes=[node("#a"), node("#b")])]))
    now = result(page("Landing Page", [violation(nodes=[node("#b"), node("#c")])]))
    assert ax.compare(now, before) == {"fixed": 1, "new": 1, "open": 1, "pages": 1}
    assert ax.compare(now, None) is None
    new = ax.new_finding_keys(now, before)
    assert [n["new"] for n in ax.by_rule(now, new)[0]["nodes"]] == [False, True]


def test_compare_ignores_pages_not_scanned_in_both():
    """Copilot #5: Landing timed out this time, so its old findings aren't 'fixed'."""
    before = result(page("Login", [violation(nodes=[node("#l")])]), page("Landing", [violation(nodes=[node("#x"), node("#y")])]))
    now = result(page("Login", [violation(nodes=[node("#l")])]), page("Landing", error="the page didn't load in time"))
    assert ax.compare(now, before) == {"fixed": 0, "new": 0, "open": 1, "pages": 1}
    # A page that only one scan has doesn't count either.
    only_now = result(page("Login", [violation(nodes=[node("#l")])]), page("Settings", [violation(nodes=[node("#s")])]))
    assert ax.compare(only_now, before)["new"] == 0
    assert ax.new_finding_keys(only_now, before) == set()


def test_compare_needs_the_same_rules_and_a_page_in_common():
    before = result(page("Login", [violation()]))
    now = result(page("Login", [violation()]))
    assert ax.compare(now, before, "WCAG 2.1 AA", "WCAG 2.1 AA + best practice") is None
    assert ax.compare(now, result(page("Other", [violation()]))) is None
    assert ax.compare(now, result(page("Login", error="timeout"))) is None


# ---- reports ----

def test_html_report_keeps_the_ci_layout_and_escapes():
    r = result(page("Landing Page", [violation(nodes=[node("#a", html='<script>alert("x")</script>')])]),
               page("Login Page"))
    html = ax.report_html(r, {"title": "Okta One", "env": "uat", "when": "Oct 19", "by": "a@okta.com", "standard": "WCAG 2.1 AA"})
    assert "Okta One — Accessibility Report" in html and "Pages scanned:" in html
    assert "Axe-core&reg; Accessibility Results — Landing Page" in html
    assert "<th>Axe rule ID</th>" in html and '<h2 class="failed-heading">Failed</h2>' in html
    assert "1 violation<" in html and "0 violations" in html
    assert "axe returned 2 passed axe checks" in html
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_html_report_marks_pages_that_failed():
    html = ax.report_html(result(page("Broken", error="the page didn't load in time")), {"title": "X"})
    assert "couldn't be scanned: the page didn&#x27;t load in time" in html


def test_csv_has_one_row_per_failing_element():
    r = result(page("Landing Page", [violation()]))
    rows = list(csv.reader(io.StringIO(ax.report_csv(r))))
    assert rows[0][:4] == ["Page", "Page URL", "Rule", "Impact"]
    assert len(rows) == 3 and rows[1][6] == "#a"


def test_json_leaves_out_screenshots():
    p = page("Landing Page")
    p["screenshot"] = "abc"
    data = json.loads(ax.report_json(result(p), {"title": "Okta One"}))
    assert "screenshot" not in data["pages"][0] and data["axe_version"] == "4.11.0"


def test_report_name():
    assert ax.report_name("Okta One", "uat", "2026-10-19_1042", "html") == "okta-one_uat_accessibility_2026-10-19_1042.html"


def test_progress_steps():
    pages = [{"name": "Login", "public": True}, {"name": "Landing", "public": False}]
    assert [s["label"] for s in ax.plan_steps(pages, True)] == [
        "Start the browser", "Sign in as the test user", "Scan Login", "Scan Landing", "Build the report"]
    assert len(ax.plan_steps(pages, False)) == 4
    pr = ax.ScanProgress(steps=ax.plan_steps(pages, False))
    pr.cancel.set()
    with pytest.raises(ax.Cancelled):
        pr.check()


# ---- the store ----

def test_store_history_access_and_previous():
    r = result(page("Landing Page", [violation()]))
    s = ax.summarize(r)
    a = axe_store.save_scan("A@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, s, r, 30)
    b = axe_store.save_scan("b@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, s, r, 31)
    c = axe_store.save_scan("c@okta.com", "custom", "uat", "WCAG 2.1 AA", {}, s, r, 5)

    assert axe_store.get_scan(a)["email"] == "a@okta.com"
    assert axe_store.get_scan(b)["result"] == r
    assert axe_store.previous_scan("okta_one", "uat", b, "b@okta.com")["id"] == a
    # Custom scans only compare with the same person's.
    assert axe_store.previous_scan("custom", "uat", c + 1, "a@okta.com") is None

    ids = lambda rows: {x["id"] for x in rows}  # noqa: E731
    assert {a, b, c} <= ids(axe_store.history(None, "x@okta.com"))
    # A Studio-only user sees neither Okta One scans nor someone else's custom scan...
    assert not {a, b, c} & ids(axe_store.history(["okta_one_studio"], "x@okta.com"))
    # ...but always sees their own.
    assert c in ids(axe_store.history(["okta_one_studio"], "c@okta.com"))


# ---- who can see what ----

class FakeUser:
    def __init__(self, email="u@okta.com", admin=False, teams=(), can_scan=True):
        self._email, self.is_admin, self._teams, self._can_scan = email, admin, set(teams), can_scan

    def can_see_team(self, team):
        return bool(self._email) and (self.is_admin or team.key in self._teams)

    def can(self, permission):
        from tdi_portal.roles import Permission
        if not self._email:
            return False
        return self.is_admin or (permission is Permission.RUN_AXE_SCAN and self._can_scan)


def test_visible_projects_follow_teams():
    from tdi_portal.pages.accessibility import AxeState

    assert AxeState._visible_projects(FakeUser(admin=True)) is None
    assert AxeState._visible_projects(FakeUser(teams=["okta_one"])) == ["okta_one"]
    assert AxeState._visible_projects(FakeUser()) == []


def test_may_open_scan():
    from tdi_portal.pages.accessibility import AxeState

    okta_one = {"email": "other@okta.com", "project": "okta_one"}
    custom = {"email": "other@okta.com", "project": "custom"}
    assert AxeState._may_open(FakeUser(teams=["okta_one"]), okta_one)
    assert not AxeState._may_open(FakeUser(teams=["okta_one_studio"]), okta_one)
    assert not AxeState._may_open(FakeUser(teams=["okta_one"]), custom)  # someone else's custom URLs
    assert AxeState._may_open(FakeUser("other@okta.com"), custom)
    assert AxeState._may_open(FakeUser(admin=True), custom)
    assert not AxeState._may_open(FakeUser(email=""), okta_one)


@pytest.mark.parametrize("code, says", [
    ("AccessDeniedException", "axe_test_user_secret_patterns"),
    ("ResourceNotFoundException", "no such secret"),
    ("ThrottlingException", "ThrottlingException"),
])
def test_secret_errors_say_what_to_fix(monkeypatch, code, says):
    import boto3
    from botocore.exceptions import ClientError

    class Client:
        def get_secret_value(self, SecretId):
            raise ClientError({"Error": {"Code": code, "Message": "x"}}, "GetSecretValue")

    class Session:
        region_name = "us-west-2"

        def client(self, *a, **kw):
            return Client()

    monkeypatch.setattr(boto3.session, "Session", Session)
    with pytest.raises(ax.ScanError, match=says) as e:
        ax.credentials("okta_one", "uat")
    assert "Okta_One_UAT_Credentials" in str(e.value)


def test_secret_without_user_fields(monkeypatch):
    import boto3

    class Client:
        def get_secret_value(self, SecretId):
            return {"SecretString": '{"OTHER": "x"}'}

    class Session:
        region_name = "us-west-2"

        def client(self, *a, **kw):
            return Client()

    monkeypatch.setattr(boto3.session, "Session", Session)
    with pytest.raises(ax.ScanError, match="no TEST_USER_EMAIL"):
        ax.credentials("okta_one_studio", "dev")


# ---- start_scan decides sign-in on the server ----

class _Stand(dict):
    """Enough of AxeState for start_scan: attributes and `async with self`."""

    # AxeState's own helpers, bound to this stand-in, unless a test sets its own.
    _HELPERS = ("_load_project_options", "_prune_cookies", "_custom_hosts", "_fill_cookie_rows", "_refresh_form_access",
                "_select_route_scan", "_clear_scan")

    def __getattr__(self, k):
        if k in self._HELPERS and k not in self:
            from tdi_portal.pages.accessibility import AxeState
            return lambda *a: getattr(AxeState, k)(self, *a)
        if k in ("_cookies", "cookie_rows") and k not in self:  # real state starts with []
            self[k] = []
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _axe_router(params=None, path="/accessibility"):
    from types import SimpleNamespace
    from urllib.parse import urlencode
    from reflex.istate.data import ReflexURL
    return SimpleNamespace(url=ReflexURL(f"https://portal.example{path}?{urlencode(params or {})}"))


def _routing_state(user, params=None):
    from tdi_portal.pages.accessibility import AxeState, HISTORY_PAGE
    st = _Stand(loaded=False, running=False, scan_id=0, job_id=0, project="okta_one", env="uat", pages=[],
                history=[], _history=[], history_filter="all", history_limit=HISTORY_PAGE, compare=False,
                scan_notice="", requested_report_link="", router=_axe_router(params))
    for name in ("_load_pages", "_load_history", "_fill_history", "_fill_hero", "_show", "_fill_trend", "_filter_rules",
                 "_begin", "_sync"):
        st[name] = (lambda n: lambda *a: getattr(AxeState, n)(st, *a))(name)
    st["_may_open"] = AxeState._may_open
    st["_visible_projects"] = AxeState._visible_projects
    st["_checks"] = AxeState._checks

    async def get_user():
        return user
    st["_user"] = get_user
    return st


def _visit_axe(st):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState

    async def visit():
        return [event async for event in AxeState.event_handlers["load_if_needed"].fn(st)]
    return asyncio.run(visit())


def _forged(user, project="okta_one", env="uat"):
    """The form as a browser could send it: sign-in on, every page ticked."""
    from tdi_portal.pages.accessibility import PageRow
    pages = [PageRow(name=p["name"], url=p["url"], public=p["public"], action=p["action"], on=True)
             for p in ax.preset_pages(project, env)]
    st = _Stand(running=False, pages=pages, project=project, env=env, sign_in=True, standard="wcag21aa",
                best_practice=True, viewport="desktop", wait="idle2", screenshots=False, compare=False, form_error="",
                _cookies=[], cookie_ack=False, router=_axe_router())
    from tdi_portal.pages.accessibility import AxeState
    st["_custom_hosts"] = lambda: AxeState._custom_hosts(st)

    async def get_user():
        return user
    st["_user"] = get_user
    return st


@pytest.mark.parametrize("teams, admin", [((), False), (("okta_one_studio",), False)])
def test_start_scan_refuses_sign_in_without_the_team(monkeypatch, teams, admin):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    started = []
    monkeypatch.setattr(ax, "run_scan", lambda cfg, pr: started.append(cfg))
    monkeypatch.setattr(ax, "credentials", lambda *a: started.append("secret read") or ("u", "p"))
    user = FakeUser(teams=teams, admin=admin)
    st = _forged(user)
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert not started and "need sign-in" in st.form_error and not st.running



# ---- outbound policy (Copilot #1, #2) ----

@pytest.mark.parametrize("url, nav, ok", [
    ("https://one.uat.atko.ai/", True, True),
    ("https://ooo-ai.oktapreview.com/oauth2/v1/authorize", True, True),
    ("https://op3static2.oktacdn.com/widget.js", False, True),   # CDN subresource
    ("https://intranet.example.net/", True, True),                 # any https site by default
    ("http://one.uat.atko.ai/", True, False),                      # plain http
    ("http://one.uat.atko.ai/x.js", False, False),
    ("https://169.254.169.254/latest/meta-data", False, False),    # metadata, literal
    ("https://[::ffff:169.254.169.254]/", False, False),           # IPv4-mapped IPv6
    ("https://127.0.0.1/", False, False),
    ("https://0.0.0.0/", False, False),
    ("data:image/png;base64,AAAA", False, True),                   # in-page, no request
    ("data:text/html,hi", True, False),
    ("file:///etc/passwd", True, False),
])
def test_request_allowed(url, nav, ok):
    assert ax.request_allowed(url, nav) is ok


@pytest.mark.parametrize("url, nav, ok", [
    ("https://op3static2.oktacdn.com/widget.js", False, True),   # CDN subresource
    ("https://op3static2.oktacdn.com/", True, False),             # ...but not a page
    ("https://evil.example.com/beacon", False, False),             # unapproved host
    ("https://evil.example.com/", True, False),
    ("https://one.uat.atko.ai/", True, True),
])
def test_request_allowed_with_an_allowlist(allowlist, url, nav, ok):
    assert ax.request_allowed(url, nav) is ok


def test_names_that_resolve_internally_are_refused(monkeypatch):
    import socket

    def fake(host, *a, **kw):
        table = {"loop.atko.ai": "127.0.0.1", "rebind.atko.ai": "169.254.169.254", "one.uat.atko.ai": "172.27.150.172",
                 "public.okta.com": "104.18.1.1", "v6.okta.com": "fe80::1", "ecs.atko.ai": "169.254.170.2"}
        if host not in table:
            raise socket.gaierror("no such host")
        fam = socket.AF_INET6 if ":" in table[host] else socket.AF_INET
        return [(fam, socket.SOCK_STREAM, 6, "", (table[host], 443))]
    monkeypatch.setattr(socket, "getaddrinfo", fake)
    for blocked in ("loop.atko.ai", "rebind.atko.ai", "v6.okta.com", "ecs.atko.ai", "unknown.atko.ai"):
        assert ax._resolves_private(blocked), blocked  # unknown: unresolvable, so closed
    assert not ax._resolves_private("public.okta.com")
    # The bots are on the Okta VPN (172.27.x.x): that must stay reachable.
    assert not ax._resolves_private("one.uat.atko.ai")


def test_extra_blocked_networks(monkeypatch):
    import ipaddress
    monkeypatch.setattr(ax, "_BLOCKED_NETWORKS", [ipaddress.ip_network("10.20.0.0/16")])
    assert ax._private_host("10.20.1.1") and not ax._private_host("10.21.1.1")



# ---- CSV formula injection (Copilot #3) ----

def test_csv_neutralises_formulas():
    r = result(page("=HYPERLINK(\"http://x\")", [violation(nodes=[node("+cmd", html="@SUM(A1)")])]))
    rows = list(csv.reader(io.StringIO(ax.report_csv(r))))
    assert rows[1][0] == "'=HYPERLINK(\"http://x\")"
    assert rows[1][6] == "'+cmd" and rows[1][7] == "'@SUM(A1)"
    assert ax._cell("-1") == "'-1" and ax._cell("Login Page") == "Login Page" and ax._cell(None) == ""


# ---- comparison baseline access (Copilot #4) ----

def test_show_drops_a_baseline_the_viewer_cant_open(monkeypatch):
    """A no-team user's own public scan must not be compared with a teammate's
    signed-in scan they can't open."""
    from tdi_portal.pages.accessibility import AxeState
    mine = {"id": 2, "email": "u@okta.com", "project": "okta_one", "env": "uat", "standard": "WCAG 2.1 AA",
            "options": {}, "summary": ax.summarize(result(page("Login"))), "duration_s": 5, "started_at": 1_800_000_000,
            "result": result(page("Login"))}
    secret_baseline = {**mine, "id": 1, "email": "teammate@okta.com", "result": result(page("Login", [violation()]))}
    monkeypatch.setattr("tdi_portal.axe_store.previous_scan", lambda *a: secret_baseline)
    st = _Stand(compare=True, _history=[], history=[], view="rule", impact_filter="all", query="")
    st["_may_open"] = AxeState._may_open
    st["_checks"] = AxeState._checks
    st["_visible_projects"] = AxeState._visible_projects
    for name in ("_fill_trend", "_filter_rules"):
        st[name] = (lambda n: (lambda *a: getattr(AxeState, n)(st, *a)))(name)
    AxeState._show(st, mine, FakeUser())            # no team: can't open the teammate's scan
    assert st.has_compare is False and st.diff == {} and st.diff_since == ""
    AxeState._show(st, mine, FakeUser(teams=["okta_one"]))
    assert st.has_compare is True


# ---- the queue and the axe runner ----

def _cfg(pages=None):
    pages = pages or [{"name": "Login Page", "url": "https://one.uat.atko.ai/login", "public": True, "action": ""}]
    return {"project": ax.CUSTOM, "env": "uat", "pages": pages, "sign_in": False, "standard": "wcag21aa",
            "best_practice": True, "viewport": "desktop", "wait": "idle", "screenshots": False}


def _clear_queue():
    from sqlalchemy import delete
    from sqlalchemy.orm import Session
    with Session(axe_store.engine) as s, s.begin():
        s.execute(delete(axe_store.AxeJob))


def test_queue_one_scan_per_person_and_a_cap(monkeypatch):
    _clear_queue()
    a = axe_store.enqueue("Q1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    with pytest.raises(axe_store.QueueFull, match="already have a scan"):
        axe_store.enqueue("q1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    monkeypatch.setattr(axe_store, "MAX_QUEUED", 2)
    axe_store.enqueue("q2@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    with pytest.raises(axe_store.QueueFull, match="Too many"):
        axe_store.enqueue("q3@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    assert axe_store.active_job("q1@okta.com")["id"] == a
    _clear_queue()


def test_claim_is_oldest_first_and_once():
    _clear_queue()
    a = axe_store.enqueue("c1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    b = axe_store.enqueue("c2@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    assert axe_store.queue_position(b) == 1 and axe_store.queue_position(a) == 0
    first, second = axe_store.claim("r1"), axe_store.claim("r2")
    assert (first["id"], first["runner"], second["id"]) == (a, "r1", b)
    assert axe_store.claim("r3") is None
    assert axe_store.get_job(a)["status"] == "running"
    _clear_queue()


def test_cancel_queued_and_running():
    _clear_queue()
    a = axe_store.enqueue("x1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_store.request_cancel(a, "someone-else@okta.com")  # only the owner
    assert axe_store.get_job(a)["status"] == "queued"
    axe_store.request_cancel(a, "x1@okta.com")
    assert axe_store.get_job(a)["status"] == "cancelled" and axe_store.claim("r") is None
    b = axe_store.enqueue("x1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_store.claim("r")
    assert axe_store.update_progress(b, {}) is False
    axe_store.request_cancel(b, "x1@okta.com")
    assert axe_store.update_progress(b, {}) is True and axe_store.get_job(b)["status"] == "running"
    _clear_queue()


def test_lost_claim_stops_the_scan_and_publishes_nothing():
    _clear_queue()
    a = axe_store.enqueue("lost@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_store.claim("r")
    axe_store.finish(a, "error", error=axe_store.RUNNER_GONE)  # reaped while the scan was still going
    assert axe_store.update_progress(a, {}) is True
    s, r = ax.summarize(result(page("Login Page"))), result(page("Login Page"))
    assert axe_store.save_scan("lost@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", {}, s, r, 1, job_id=a) == 0
    job = axe_store.get_job(a)
    assert job["status"] == "error" and not job["scan_id"]
    assert not axe_store.history(None, "lost@okta.com", by="lost@okta.com")
    _clear_queue()


def test_a_runner_that_stops_heartbeating_is_reaped(monkeypatch):
    from datetime import timedelta
    _clear_queue()
    a = axe_store.enqueue("s1@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_store.claim("r")
    assert axe_store.reap_stale() == 0
    monkeypatch.setattr(axe_store, "STALE_AFTER", timedelta(seconds=-1))
    assert axe_store.reap_stale() == 1
    job = axe_store.get_job(a)
    assert job["status"] == "error" and "runner stopped" in job["error"]
    assert axe_store.active_job("s1@okta.com") is None  # free to start again
    _clear_queue()


def test_runner_runs_a_job_and_saves_the_scan(monkeypatch):
    from tdi_portal import axe_runner
    _clear_queue()

    def fake_scan(cfg, progress):
        progress.step(0, "done", "Chromium")
        progress.say("scanning")
        return result(page("Login Page", [violation()]))
    monkeypatch.setattr(ax, "run_scan", fake_scan)
    a = axe_store.enqueue("run@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_runner.run_job(axe_store.claim("r"))
    job = axe_store.get_job(a)
    assert job["status"] == "done" and job["scan_id"]
    scan = axe_store.get_scan(job["scan_id"])
    assert scan["email"] == "run@okta.com" and scan["summary"]["violations"] == 1
    assert scan["options"]["pages"][0]["name"] == "Login Page"
    assert job["progress"]["steps"][0]["state"] == "done" and "scanning" in job["progress"]["log"][-1]
    _clear_queue()


@pytest.mark.parametrize("raise_, status, says", [
    (ax.ScanError("Sign-in failed: no button"), "error", "Sign-in failed"),
    (ax.Cancelled(), "cancelled", ""),
    (RuntimeError("chromium crashed"), "error", "The scan failed: RuntimeError"),
])
def test_runner_records_failures(monkeypatch, raise_, status, says):
    from tdi_portal import axe_runner
    _clear_queue()

    def fake_scan(cfg, progress):
        raise raise_
    monkeypatch.setattr(ax, "run_scan", fake_scan)
    a = axe_store.enqueue("fail@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_runner.run_job(axe_store.claim("r"))
    job = axe_store.get_job(a)
    assert job["status"] == status and says in job["error"]
    _clear_queue()


def test_runner_cancels_a_running_scan(monkeypatch):
    import threading
    from tdi_portal import axe_runner
    _clear_queue()
    monkeypatch.setattr(axe_runner, "PROGRESS_S", 0.05)

    def slow_scan(cfg, progress):
        for _ in range(200):
            progress.check()
            threading.Event().wait(0.02)
        return result(page("Login Page"))
    monkeypatch.setattr(ax, "run_scan", slow_scan)
    a = axe_store.enqueue("stop@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    job = axe_store.claim("r")
    threading.Timer(0.2, lambda: axe_store.request_cancel(a, "stop@okta.com")).start()
    axe_runner.run_job(job)
    assert axe_store.get_job(a)["status"] == "cancelled"
    _clear_queue()


def test_runner_reports_a_failed_save(monkeypatch):
    from tdi_portal import axe_runner
    _clear_queue()
    monkeypatch.setattr(ax, "run_scan", lambda cfg, pr: result(page("Login Page")))

    def boom(*a, **kw):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(axe_store, "save_scan", boom)
    a = axe_store.enqueue("save@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_runner.run_job(axe_store.claim("r"))
    job = axe_store.get_job(a)
    assert job["status"] == "error" and "couldn't be saved" in job["error"]
    _clear_queue()


def test_run_forever_drains_the_queue(monkeypatch):
    import threading
    from tdi_portal import axe_runner
    _clear_queue()
    monkeypatch.setattr(ax, "run_scan", lambda cfg, pr: result(page("Login Page")))
    ids = [axe_store.enqueue(f"d{i}@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {}) for i in range(3)]
    stop = threading.Event()
    t = threading.Thread(target=axe_runner.run_forever, args=(stop, "test-runner"))
    t.start()
    for _ in range(100):
        if all(axe_store.get_job(i)["status"] == "done" for i in ids):
            break
        threading.Event().wait(0.05)
    stop.set()
    t.join(5)
    assert [axe_store.get_job(i)["status"] for i in ids] == ["done"] * 3
    assert {axe_store.get_job(i)["runner"] for i in ids} == {"test-runner"}
    _clear_queue()


def test_embedded_runner_default(monkeypatch):
    from tdi_portal import axe_runner
    monkeypatch.delenv("TDI_AXE_EMBEDDED_RUNNER", raising=False)
    monkeypatch.delenv("TDI_DB_HOST", raising=False)
    assert axe_runner.embedded_enabled()            # local: no shared database
    monkeypatch.setenv("TDI_DB_HOST", "db.internal")
    assert not axe_runner.embedded_enabled()        # ECS: the runners do it
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "1")
    assert axe_runner.embedded_enabled()


@pytest.mark.skipif(not __import__("os").environ.get("TDI_TEST_PG_URL"), reason="set TDI_TEST_PG_URL to a scratch Postgres")
def test_claim_skip_locked_on_postgres():
    """Many runners claiming at once on real Postgres: each job goes to exactly one."""
    import os
    import threading
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine(os.environ["TDI_TEST_PG_URL"])
    axe_store.Base.metadata.create_all(eng, tables=[axe_store.AxeJob.__table__])
    real = axe_store.engine
    axe_store.engine = eng
    try:
        with Session(eng) as s, s.begin():
            s.query(axe_store.AxeJob).delete()
        ids = [axe_store.enqueue(f"pg{i}@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {}) for i in range(20)]
        got, lock = [], threading.Lock()

        def worker(n):
            while (job := axe_store.claim(f"r{n}")) is not None:
                with lock:
                    got.append(job["id"])
        ts = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert sorted(got) == sorted(ids)  # every job once, none twice
    finally:
        axe_store.engine = real


def test_start_scan_queues_instead_of_scanning(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    monkeypatch.setattr(ax, "run_scan", lambda *a: pytest.fail("the portal must not scan"))
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    st = _forged(FakeUser(teams=["okta_one"]), project=ax.CUSTOM, env="uat")
    st.pages = [PageRow(name="Login Page", url="https://one.uat.atko.ai/login", public=True, on=True, preset=False)]
    st["_begin"] = lambda *a: AxeState._begin(st, *a)
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    job = axe_store.get_job(st.job_id)
    assert st.running is True and job["status"] == "queued" and job["email"] == "u@okta.com"
    assert job["cfg"]["pages"][0]["url"] == "https://one.uat.atko.ai/login"
    # A second start (another tab) is refused by the queue.
    st2 = _forged(FakeUser(teams=["okta_one"]), project=ax.CUSTOM, env="uat")
    st2.pages = st.pages
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st2))
    assert "already have a scan" in st2.form_error and not st2.running
    _clear_queue()


@pytest.mark.parametrize("path", ["/accessibility", "/accessibility/"])
def test_new_scan_from_saved_scan_url_shows_the_new_result(monkeypatch, linked_scans, path):
    import asyncio
    from urllib.parse import parse_qsl, urlsplit
    from tdi_portal.pages.accessibility import AxeState
    _clear_queue()
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    old, completed, _ = linked_scans
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(old)})
    st.router = _axe_router({"scan": str(old)}, path)
    _visit_axe(st)
    st.update(standard="wcag21aa", best_practice=True, viewport="desktop", wait="idle2", screenshots=False,
              _cookies=[], cookie_ack=False)
    start_events = asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    redirects = [event for event in start_events
                 if getattr(event, "handler", None) and event.handler.fn.__qualname__ == "_redirect"]
    # Apply any accepted-start navigation just as the client does before follow_job.
    for event in redirects:
        args = {str(key): json.loads(str(value)) for key, value in event.args}
        url = urlsplit(args["path"])
        st.router = _axe_router(dict(parse_qsl(url.query)), url.path)
    axe_store.finish(st.job_id, "done", scan_id=completed)
    end_events = asyncio.run(AxeState.event_handlers["follow_job"].fn(st))
    assert st.scan_id == completed and not st.running
    assert len(redirects) == 1 and args["path"] == "/accessibility#axe-run"
    assert start_events[0] is redirects[0]  # change the URL before starting follow_job
    assert not any("redirect" in str(event) for event in end_events)
    _clear_queue()


@pytest.mark.parametrize("reason", ["permission", "queue_full", "navigated_away", "different_scan"])
def test_start_scan_does_not_redirect_when_rejected_or_navigation_changed(monkeypatch, linked_scans, reason):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    _clear_queue()
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    user = FakeUser(teams=["okta_one"])
    st = _routing_state(user, {"scan": str(linked_scans[0])})
    _visit_axe(st)
    st.update(standard="wcag21aa", best_practice=True, viewport="desktop", wait="idle2", screenshots=False,
              _cookies=[], cookie_ack=False)
    if reason == "permission":
        user._can_scan = False
    elif reason == "queue_full":
        def reject(*args):
            raise axe_store.QueueFull("already have a scan")
        monkeypatch.setattr(axe_store, "enqueue", reject)
    else:
        async def get_user():
            st.router = _axe_router(path="/dashboard") if reason == "navigated_away" else \
                _axe_router({"scan": str(linked_scans[1])})
            return user
        st["_user"] = get_user
    events = asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert not any("redirect" in str(event) for event in events or [])
    if reason in ("permission", "queue_full"):
        assert not st.running and events is None
        assert st.router.url.query_parameters["scan"] == str(linked_scans[0])
    else:
        assert st.running
        if reason == "navigated_away":
            assert st.router.url.path == "/dashboard"
        else:
            assert st.router.url.query_parameters["scan"] == str(linked_scans[1])
    _clear_queue()


def test_follow_job_shows_the_finished_scan(monkeypatch):
    import asyncio
    from tdi_portal import axe_runner
    from tdi_portal.pages.accessibility import AxeState
    _clear_queue()
    monkeypatch.setattr(ax, "run_scan", lambda cfg, pr: result(page("Login Page", [violation()])))
    a = axe_store.enqueue("u@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_runner.run_job(axe_store.claim("r"))
    shown = []
    st = _routing_state(FakeUser())
    st.update(job_id=a, running=True, cancelling=False, queued_ahead=-1, form_error="")
    st["_load_history"] = lambda u: None
    st["_show"] = lambda scan, u: shown.append(scan["id"])

    async def get_user():
        return FakeUser()
    st["_user"] = get_user
    asyncio.run(AxeState.event_handlers["follow_job"].fn(st))
    assert shown == [axe_store.get_job(a)["scan_id"]] and st.running is False and st.job_id == 0
    _clear_queue()


def test_follow_job_reports_a_runner_error():
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    _clear_queue()
    a = axe_store.enqueue("u@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", _cfg(), {})
    axe_store.claim("r")
    axe_store.finish(a, "error", error="Sign-in failed: Okta didn't ask for a password.")
    st = _routing_state(FakeUser())
    st.update(job_id=a, running=True, cancelling=False, queued_ahead=-1, form_error="")
    asyncio.run(AxeState.event_handlers["follow_job"].fn(st))
    assert st.running is False and "Okta didn't ask" in st.form_error
    _clear_queue()


# ---- history without full results (Copilot #6) ----

def test_history_doesnt_load_results():
    from sqlalchemy import inspect as sa_inspect
    r = result(page("Login", [violation()]))
    axe_store.save_scan("h@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
    q = None
    import tdi_portal.axe_store as store
    rows = store.history(None, "h@okta.com")
    assert rows and "result" not in rows[0]
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    with Session(store.engine) as s:
        obj = s.scalars(select(store.AxeScan).options(store.defer(store.AxeScan.result)).limit(1)).first()
        assert "result" in sa_inspect(obj).unloaded


def test_guard_page_checks_each_paused_request(monkeypatch, allowlist):
    """Copilot #1, #2: every request Chromium pauses, each redirect hop
    included, is continued only if the policy allows it; else it's failed with
    BlockedByClient and never sent."""
    import asyncio
    monkeypatch.setattr(ax, "_resolves_private", lambda host: host == "alias-of-metadata.atko.ai")

    class CDP:
        def __init__(self):
            self.sent, self.handler = [], None

        async def send(self, method, params=None):
            self.sent.append((method, params or {}))

        def on(self, event, fn):
            self.handler = fn

    class Context:
        def __init__(self):
            self.cdp = CDP()

        async def new_cdp_session(self, page):
            return self.cdp

    async def run():
        ctx = Context()
        await ax.guard_page(ctx, object())
        assert ctx.cdp.sent[0][0] == "Fetch.enable"
        cases = [("https://one.uat.atko.ai/login", "Document", "continue"),
                 ("https://169.254.169.254/latest/meta-data/", "Document", "fail"),   # a redirect hop
                 ("https://alias-of-metadata.atko.ai/", "Document", "fail"),           # name -> blocked IP
                 ("https://evil.example.com/x.js", "Script", "fail"),
                 ("http://one.uat.atko.ai/", "Document", "fail"),
                 ("https://op3static2.oktacdn.com/w.js", "Script", "continue"),
                 ("https://op3static2.oktacdn.com/", "Document", "fail")]
        for n, (url, kind, want) in enumerate(cases):
            ctx.cdp.sent.clear()
            ctx.cdp.handler({"requestId": str(n), "request": {"url": url}, "resourceType": kind})
            for _ in range(20):
                await asyncio.sleep(0.01)
                if ctx.cdp.sent:
                    break
            method, params = ctx.cdp.sent[0]
            got = "continue" if method == "Fetch.continueRequest" else "fail"
            assert got == want, url
            if got == "fail":
                assert params["errorReason"] == "BlockedByClient"
    asyncio.run(run())



# ---- second Copilot review ----

def test_studio_sign_in_checks_the_address_before_sending_credentials(monkeypatch):
    """The authorize host resolving to a blocked address stops sign-in before
    the /api/v1/authn POST that carries the password."""
    import httpx
    sent = []

    def handler(request):
        sent.append((request.method, request.url.path))
        if request.url.path == "/api/auth/csrf":
            return httpx.Response(200, json={"csrfToken": "t"})
        if request.url.path == "/api/auth/signin/okta":
            return httpx.Response(302, headers={"location": "https://okta.atko.ai/oauth2/v1/authorize?client_id=x"})
        return httpx.Response(200, json={"status": "SUCCESS", "sessionToken": "s"})
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(ax, "_resolves_private", lambda host: host == "okta.atko.ai")
    with pytest.raises(ax.ScanError, match="doesn't open"):
        ax.studio_session_cookie("https://studio.uat.atko.ai", "u@okta.com", "pw")
    assert ("POST", "/api/v1/authn") not in sent


def test_popups_are_blocked_in_the_browser():
    """window.open() and target=_blank open no tab, so nothing can get past
    guard_page in a tab it never attached to."""
    import asyncio
    async_playwright = pytest.importorskip("playwright.async_api").async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=ax.BROWSER_ARGS)
            ctx = await browser.new_context()
            reqs = []
            ctx.on("request", lambda r: reqs.append(r.url))
            tab = await ctx.new_page()
            await tab.set_content('<a id="a" href="https://example.com/a" target="_blank">x</a>')
            await tab.evaluate("() => { window.open('https://example.com/w'); document.getElementById('a').click(); }")
            await tab.wait_for_timeout(1000)
            await browser.close()
            return [u for u in reqs if "example.com" in u]
    try:
        assert asyncio.run(run()) == []
    except Exception as e:  # no Chromium on this machine
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise


def test_workers_are_unavailable_in_the_browser():
    """A Worker is its own network target that guard_page can't see, so none
    may start, in the page or in a frame."""
    import asyncio
    async_playwright = pytest.importorskip("playwright.async_api").async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=ax.BROWSER_ARGS)
            ctx = await browser.new_context(service_workers="block")
            await ctx.add_init_script(ax.NO_WORKERS_JS)
            tab = await ctx.new_page()
            await tab.set_content('<iframe id="f" srcdoc="x"></iframe>')
            out = await tab.evaluate("""() => [typeof Worker, typeof SharedWorker,
                typeof document.getElementById('f').contentWindow.Worker]""")
            await browser.close()
            return out
    try:
        assert asyncio.run(run()) == ["undefined", "undefined", "undefined"]
    except Exception as e:  # no Chromium on this machine
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise


def test_websockets_to_refused_hosts_are_closed_in_the_browser(allowlist):
    """CDP Fetch doesn't pause WebSocket handshakes; guard_websockets must."""
    import asyncio
    async_playwright = pytest.importorskip("playwright.async_api").async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=ax.BROWSER_ARGS)
            ctx = await browser.new_context()
            await ax.guard_websockets(ctx)
            tab = await ctx.new_page()
            await tab.set_content("<p>x</p>")
            out = await tab.evaluate("""() => Promise.all(["wss://example.com/s", "ws://127.0.0.1:9/s"].map(u =>
                new Promise(done => { let opened = false; const w = new WebSocket(u);
                    w.onopen = () => { opened = true; };
                    w.onclose = e => done([opened, e.code]); })))""")
            await browser.close()
            return out
    try:
        assert asyncio.run(run()) == [[False, 1008], [False, 1008]]
    except Exception as e:  # no Chromium on this machine
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise


def test_compare_needs_the_same_url_not_just_the_name():
    before = result({**page("Settings", [violation(nodes=[node("#s")])]), "url": "https://one.uat.atko.ai/settings"})
    now = result({**page("Settings"), "url": "https://help.okta.com/settings"})
    assert ax.compare(now, before) is None  # different sites: nothing in common
    same = result({**page("Settings"), "url": "https://one.uat.atko.ai/settings"})
    assert ax.compare(same, before)["fixed"] == 1


def test_history_filters_before_the_limit():
    r = result(page("Login"))
    s = ax.summarize(r)
    old = axe_store.save_scan("me@okta.com", "okta_one_studio", "uat", "WCAG 2.1 AA", {}, s, r, 1)
    for _ in range(5):
        axe_store.save_scan("other@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, s, r, 1)
    assert old not in {x["id"] for x in axe_store.history(None, "me@okta.com", 3)}
    assert [x["id"] for x in axe_store.history(None, "me@okta.com", 3, project="okta_one_studio")] == [old]
    assert [x["id"] for x in axe_store.history(None, "me@okta.com", 3, by="me@okta.com")] == [old]
    assert all(x["id"] <= old for x in axe_store.history(None, "me@okta.com", 3, up_to=old))


def test_history_shows_more_and_filters_in_the_query(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, HISTORY_PAGE
    r = result(page("Login"))
    for _ in range(HISTORY_PAGE + 2):
        axe_store.save_scan("more@okta.com", "okta_one", "dev", "WCAG 2.1 AA", {}, ax.summarize(r), r, 1)
    user = FakeUser(email="more@okta.com", admin=True)
    st = _Stand(history_filter="mine", history_limit=HISTORY_PAGE, scan_id=0)
    st["_visible_projects"] = AxeState._visible_projects
    st["_fill_history"] = lambda u: AxeState._fill_history(st, u)

    async def get_user():
        return user
    st["_user"] = get_user
    AxeState._fill_history(st, user)
    assert len(st.history) == HISTORY_PAGE and st.history_more is True
    asyncio.run(AxeState.event_handlers["show_more_history"].fn(st))
    assert len(st.history) == HISTORY_PAGE + 2 and st.history_more is False


def test_switching_environment_rechecks_added_pages(monkeypatch):
    """A uat URL added on dev is public (another host); on uat it needs sign-in,
    and the other way round."""
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    user = FakeUser(teams=["okta_one"])
    uat_url = ax.base_url("okta_one", "uat") + "/settings"
    st = _Stand(project="okta_one", env="dev", running=False, sign_in=True, may_sign_in=True, form_error="",
                pages=[PageRow(name="Settings", url=uat_url, public=True, preset=False)])

    async def get_user():
        return user
    st["_user"] = get_user
    st["_load_pages"] = lambda u: AxeState._load_pages(st, u)
    asyncio.run(AxeState.event_handlers["set_env"].fn(st, "uat"))
    added = [p for p in st.pages if not p.preset]
    assert added[0].public is False and added[0].on is True
    asyncio.run(AxeState.event_handlers["set_env"].fn(st, "dev"))
    assert [p for p in st.pages if not p.preset][0].public is True


# ---- third Copilot review ----

def test_studio_sign_in_checks_its_own_host_first(monkeypatch):
    """Nothing is sent, not even the CSRF GET, to a Studio host that's off the
    allowlist or resolves to a blocked address."""
    import httpx
    sent = []
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(
        lambda r: sent.append(r.url.path) or httpx.Response(200, json={})), **kw))
    with pytest.raises(ax.ScanError, match="isn't a host"):
        ax.studio_session_cookie("https://studio.evil.example.com", "u@okta.com", "pw")
    monkeypatch.setattr(ax, "_resolves_private", lambda host: True)
    with pytest.raises(ax.ScanError, match="isn't a host"):
        ax.studio_session_cookie("https://studio.uat.atko.ai", "u@okta.com", "pw")
    assert sent == []


def test_page_names_with_a_pipe_compare_correctly():
    before = result(page("Settings | Mobile", [violation(nodes=[node("#a"), node("#b")])]))
    now = result(page("Settings | Mobile", [violation(nodes=[node("#b"), node("#c")])]))
    assert ax.compare(now, before) == {"fixed": 1, "new": 1, "open": 1, "pages": 1}
    assert [n["new"] for n in ax.by_rule(now, ax.new_finding_keys(now, before))[0]["nodes"]] == [False, True]


def test_cancellable_deadline_and_cancel():
    import asyncio

    async def never():
        await asyncio.sleep(3600)

    async def run(progress, timeout):
        return await ax._cancellable(never(), timeout, progress, "axe didn't finish")
    with pytest.raises(ax.ScanError, match="didn't finish"):
        asyncio.run(run(ax.ScanProgress(), 0.6))
    pr = ax.ScanProgress()
    pr.cancel.set()
    with pytest.raises(ax.Cancelled):
        asyncio.run(run(pr, 60))

    async def quick():
        return 42
    assert asyncio.run(ax._cancellable(quick(), 5, ax.ScanProgress(), "x")) == 42


def _local_site(handler_cls):
    import http.server
    import threading
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _scan_local(monkeypatch, status, screenshots, break_screenshot=False):
    """A real Chromium scan of a local page, with the outbound guard relaxed
    for 127.0.0.1 only."""
    import http.server
    pytest.importorskip("playwright")

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"<html lang=en><head><title>t</title></head><body><main><h1>Hi</h1><img src=x.png></main></body></html>"
            self.send_response(status)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = _local_site(H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"

    async def allow_all(u, navigation):
        return True
    monkeypatch.setattr(ax, "_hop_allowed", allow_all)
    monkeypatch.setattr(ax, "host_allowed", lambda u: True)
    if break_screenshot:
        from playwright.async_api import Page

        async def boom(self, **kw):
            raise RuntimeError("capture failed")
        monkeypatch.setattr(Page, "screenshot", boom)
    cfg = {"project": ax.CUSTOM, "env": "uat", "pages": [{"name": "Local", "url": url, "public": True, "action": ""}],
           "sign_in": False, "standard": "wcag21aa", "best_practice": True, "viewport": "desktop", "wait": "idle",
           "screenshots": screenshots}
    pr = ax.ScanProgress(steps=ax.plan_steps(cfg["pages"], False))
    try:
        return ax.run_scan(cfg, pr), pr
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise
    finally:
        srv.shutdown()


def test_http_error_pages_are_not_scanned(monkeypatch):
    with pytest.raises(ax.ScanError, match="HTTP 503"):
        _scan_local(monkeypatch, 503, screenshots=False)


def test_a_failed_screenshot_keeps_the_findings(monkeypatch):
    r, pr = _scan_local(monkeypatch, 200, screenshots=True, break_screenshot=True)
    pg = r["pages"][0]
    assert pg["error"] == "" and pg["violations"] and pg["screenshot"] == ""
    assert any("no screenshot" in line for line in pr.log)


# ---- Copilot review on the runner (#30) ----

def test_concurrent_enqueue_keeps_both_limits(monkeypatch):
    """Many tabs submitting at once: still one scan per person and no more
    than MAX_QUEUED waiting."""
    import threading
    _clear_queue()
    monkeypatch.setattr(axe_store, "MAX_QUEUED", 5)
    ok, refused, lock = [], [], threading.Lock()
    barrier = threading.Barrier(24)

    def submit(email):
        barrier.wait()
        try:
            j = axe_store.enqueue(email, ax.CUSTOM, "uat", "x", _cfg(), {})
            with lock:
                ok.append((email, j))
        except axe_store.QueueFull as e:
            with lock:
                refused.append(str(e))
    # 8 people, 3 tabs each, all at once.
    ts = [threading.Thread(target=submit, args=(f"race{n % 8}@okta.com",)) for n in range(24)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    emails = [e for e, _ in ok]
    assert len(emails) == len(set(emails))            # never two for one person
    assert len(ok) == 5 and len(refused) == 19          # and the cap holds
    _clear_queue()


def test_busy_runner_reaps_stale_jobs(monkeypatch):
    """A crashed runner's job is failed by a runner that's in the middle of
    its own scan, not only by an idle one."""
    import threading
    from datetime import timedelta
    from tdi_portal import axe_runner
    _clear_queue()
    dead = axe_store.enqueue("crashed@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    axe_store.claim("dead-runner")
    monkeypatch.setattr(axe_runner, "PROGRESS_S", 0.05)
    monkeypatch.setattr(axe_runner, "REAP_EVERY_S", 0.1)
    seen = {}

    def long_scan(cfg, progress):
        for _ in range(40):
            threading.Event().wait(0.02)
        seen["dead"] = axe_store.get_job(dead)["status"]
        return result(page("Login Page"))
    monkeypatch.setattr(ax, "run_scan", long_scan)
    mine = axe_store.enqueue("busy@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    job = axe_store.claim("busy-runner")
    # Make only the crashed runner's job look stale; ours heartbeats.
    from sqlalchemy import update as sa_update
    from sqlalchemy.orm import Session
    from datetime import datetime, timezone
    with Session(axe_store.engine) as s, s.begin():
        s.execute(sa_update(axe_store.AxeJob).where(axe_store.AxeJob.id == dead)
                  .values(heartbeat_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
    monkeypatch.setattr(axe_store, "STALE_AFTER", timedelta(seconds=30))
    axe_runner.run_job(job)
    assert seen["dead"] == "error" and "runner stopped" in axe_store.get_job(dead)["error"]
    assert axe_store.get_job(mine)["status"] == "done"
    _clear_queue()


def test_runner_survives_the_database_going_away(monkeypatch):
    """Saving and the fallback finish both fail: the runner backs off and
    keeps going instead of dying."""
    import threading
    from tdi_portal import axe_runner
    _clear_queue()
    monkeypatch.setattr(axe_runner, "DB_BACKOFF_S", 0.05)
    a = axe_store.enqueue("dbdown@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    b = axe_store.enqueue("after@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    calls = {"n": 0}

    def flaky_run_job(job):
        calls["n"] += 1
        if job["id"] == a:
            raise RuntimeError("connection refused")
        axe_store.finish(job["id"], "done", scan_id=1)
    real_finish = axe_store.finish

    def finish(job_id, *args, **kw):
        if job_id == a:
            raise RuntimeError("connection refused")
        return real_finish(job_id, *args, **kw)
    monkeypatch.setattr(axe_runner, "run_job", flaky_run_job)
    monkeypatch.setattr(axe_store, "finish", finish)
    stop = threading.Event()
    t = threading.Thread(target=axe_runner.run_forever, args=(stop, "r"))
    t.start()
    for _ in range(100):
        if axe_store.get_job(b)["status"] == "done":
            break
        threading.Event().wait(0.05)
    stop.set()
    t.join(5)
    assert not t.is_alive() and axe_store.get_job(b)["status"] == "done"   # still serving
    assert axe_store.get_job(a)["status"] == "running"                       # left for the reaper
    _clear_queue()


def test_task_protection_wraps_each_job(monkeypatch):
    import threading
    from tdi_portal import axe_runner
    _clear_queue()
    states = []
    monkeypatch.setattr(axe_runner, "set_protection", lambda on: states.append(on))
    monkeypatch.setattr(axe_runner, "run_job", lambda job: (states.append("scan"), axe_store.finish(job["id"], "done")))
    axe_store.enqueue("prot@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    stop = threading.Event()
    t = threading.Thread(target=axe_runner.run_forever, args=(stop, "r"))
    t.start()
    for _ in range(100):
        if "scan" in states and len(states) >= 3:
            break
        threading.Event().wait(0.05)
    stop.set()
    t.join(5)
    assert states[:3] == [True, "scan", False]
    _clear_queue()


def test_set_protection_calls_the_ecs_agent(monkeypatch):
    import httpx
    from tdi_portal import axe_runner
    sent = []
    monkeypatch.delenv("ECS_AGENT_URI", raising=False)
    monkeypatch.setattr(httpx, "put", lambda url, json, timeout: sent.append((url, json)) or httpx.Response(200, text="{}"))
    axe_runner.set_protection(True)
    assert sent == []                                        # not on ECS: nothing
    monkeypatch.setenv("ECS_AGENT_URI", "http://169.254.170.2/api/abc")
    axe_runner.set_protection(True)
    axe_runner.set_protection(False)
    assert sent[0] == ("http://169.254.170.2/api/abc/task-protection/v1/state",
                       {"ProtectionEnabled": True, "ExpiresInMinutes": axe_runner.PROTECT_MINUTES})
    assert sent[1][1] == {"ProtectionEnabled": False}

    def down(*a, **kw):
        raise httpx.ConnectError("agent down")
    monkeypatch.setattr(httpx, "put", down)
    axe_runner.set_protection(True)                          # logged, not raised


def test_release_puts_a_claimed_job_back():
    _clear_queue()
    a = axe_store.enqueue("rel@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    axe_store.claim("r1")
    axe_store.release(a)
    assert axe_store.get_job(a)["status"] == "queued" and axe_store.claim("r2")["runner"] == "r2"
    _clear_queue()


@pytest.mark.skipif(not __import__("os").environ.get("TDI_TEST_PG_URL"), reason="set TDI_TEST_PG_URL to a scratch Postgres")
def test_concurrent_enqueue_on_postgres(monkeypatch):
    import os
    import threading
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine(os.environ["TDI_TEST_PG_URL"], pool_size=30)
    axe_store.Base.metadata.create_all(eng, tables=[axe_store.AxeJob.__table__])
    monkeypatch.setattr(axe_store, "engine", eng)
    monkeypatch.setattr(axe_store, "MAX_QUEUED", 5)
    # The process lock would hide a missing database lock: take it out of play.
    import contextlib
    monkeypatch.setattr(axe_store, "_enqueue_lock", contextlib.nullcontext())
    with Session(eng) as s, s.begin():
        s.query(axe_store.AxeJob).delete()
    ok, lock = [], threading.Lock()
    barrier = threading.Barrier(24)

    def submit(email):
        barrier.wait()
        try:
            axe_store.enqueue(email, ax.CUSTOM, "uat", "x", _cfg(), {})
            with lock:
                ok.append(email)
        except axe_store.QueueFull:
            pass
    ts = [threading.Thread(target=submit, args=(f"pgrace{n % 8}@okta.com",)) for n in range(24)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(ok) == len(set(ok)) == 5


def test_a_failed_password_fill_never_carries_the_password(monkeypatch):
    """Copilot: Playwright's call log can include the fill() value. The error
    that leaves sign-in must not hold it, in its text or its chain."""
    import asyncio
    import logging
    import traceback
    secret = "hunter2-very-secret"

    class El:
        def __init__(self, fail=False):
            self.fail = fail

        async def fill(self, value):
            if self.fail:
                raise RuntimeError(f"Locator.fill: Element is not editable\n  - fill(\"{value}\")")

        async def press(self, key):
            pass

        async def click(self):
            pass

    class Page:
        async def goto(self, *a, **kw):
            pass

        async def close(self):
            pass

    async def new_tab(ctx):
        return Page()

    async def first(page, selectors, timeout):
        return El(fail=any("password" in s for s in selectors))
    monkeypatch.setattr(ax, "_new_tab", new_tab)
    monkeypatch.setattr(ax, "_first", first)
    with pytest.raises(ax.ScanError) as info:
        asyncio.run(ax.sign_in_okta_one(object(), "https://one.uat.atko.ai", "u@okta.com", secret))
    err = info.value
    assert secret not in str(err) and err.__cause__ is None and err.__suppress_context__
    rendered = "".join(traceback.format_exception(err))
    assert secret not in rendered
    rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "scan failed", (), (type(err), err, err.__traceback__))
    assert secret not in logging.Formatter().format(rec)


# ---- sharing a scan ----

def _axe_report(monkeypatch, scan_id, claims, teams=()):
    import asyncio
    from starlette.requests import Request
    from tdi_portal import tdi_portal as app
    monkeypatch.setattr(app, "request_claims", lambda headers: claims)
    monkeypatch.setattr(app.db, "get_grants", lambda email: (list(teams), []))
    scope = {"type": "http", "method": "GET", "path": f"/api/axe-report/{scan_id}", "headers": [],
             "query_string": b"", "path_params": {"scan_id": str(scan_id)}}
    return asyncio.run(app.open_axe_report(Request(scope)))


def test_report_link_follows_who_may_see_the_scan(monkeypatch):
    r = result(page("Login Page", [violation()]))
    team_scan = axe_store.save_scan("runner@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
    custom = axe_store.save_scan("runner@okta.com", ax.CUSTOM, "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
    me = {"email": "runner@okta.com", "groups": []}
    teammate = {"email": "mate@okta.com", "groups": []}
    admin = {"email": "boss@okta.com", "groups": ["tdi-devprod-portal-admin"]}

    ok = _axe_report(monkeypatch, team_scan, teammate, teams=["okta_one"])
    assert ok.status_code == 200 and b"nested-interactive" in ok.body
    assert "default-src 'none'" in ok.headers["content-security-policy"]
    assert ok.headers["cache-control"] == "private, no-store"
    assert _axe_report(monkeypatch, team_scan, me).status_code == 200            # whoever ran it
    assert _axe_report(monkeypatch, team_scan, admin).status_code == 200
    # Another team, or someone else's custom-URL scan: the same answer as a missing one.
    assert _axe_report(monkeypatch, team_scan, teammate, teams=["okta_one_studio"]).status_code == 404
    assert _axe_report(monkeypatch, custom, teammate, teams=["okta_one"]).status_code == 404
    assert _axe_report(monkeypatch, custom, me).status_code == 200
    assert _axe_report(monkeypatch, 999999, admin).status_code == 404
    assert _axe_report(monkeypatch, "1;drop", admin).status_code == 404
    assert _axe_report(monkeypatch, team_scan, {}).status_code == 401           # not signed in


def test_share_links_point_at_the_scan():
    from tdi_portal.pages.accessibility import AxeState
    st = _Stand(scan_id=42)
    assert AxeState.share_link.fget(st) == "/accessibility?scan=42"
    assert AxeState.report_link.fget(st) == "/reports/axescan_42.html"


def test_tab_and_route_share_one_access_rule():
    from tdi_portal.pages.accessibility import AxeState, may_open_scan
    scan = {"email": "a@okta.com", "project": "okta_one"}
    for user, expect in [(FakeUser(email="a@okta.com"), True), (FakeUser(email="b@okta.com"), False),
                         (FakeUser(email="b@okta.com", teams=["okta_one"]), True),
                         (FakeUser(email="b@okta.com", admin=True), True), (FakeUser(email=""), False)]:
        assert AxeState._may_open(user, scan) is expect
        assert may_open_scan(user._email, user.is_admin, user.can_see_team, scan) is expect


@pytest.fixture
def linked_scans():
    r = result(page("Login Page"))
    return [axe_store.save_scan(email, project, "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
            for email, project in [("a@okta.com", "okta_one"), ("a@okta.com", "okta_one"),
                                   ("z@okta.com", ax.CUSTOM)]]


def test_opening_a_shared_link_shows_that_scan(monkeypatch, linked_scans):
    mine, _, other = linked_scans
    monkeypatch.setattr(axe_store, "active_job", lambda email: pytest.fail("explicit links do not resume jobs"))
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(mine)})
    assert _visit_axe(st) == []
    assert st.scan_id == mine and not st.scan_notice
    st.router = _axe_router({"scan": str(other)})
    assert _visit_axe(st) == []
    assert st.scan_id == 0 and "isn't shared" in st.scan_notice
    assert not st.preview_open and not st.rules and not st.trend
    st.router = _axe_router({"scan": "99999999"})
    _visit_axe(st)
    assert st.scan_id == 0 and "doesn't exist" in st.scan_notice


@pytest.mark.parametrize("raw, expected", [("1", 1), ("00042", 42), (str(2**63 - 1), 2**63 - 1)])
def test_parse_scan_id_accepts_bounded_ascii_ids(raw, expected):
    from tdi_portal.pages.accessibility import parse_scan_id
    assert parse_scan_id(raw) == expected


@pytest.mark.parametrize("raw", ["", "0", "-1", "+1", " 1", "1 ", "1.0", "1e2", "١", "²", "１",
                                 "1/2", "1;drop", str(2**63), "9" * 5000, None, ["1", "2"], 1])
def test_parse_scan_id_refuses_invalid_values(raw):
    from tdi_portal.pages.accessibility import parse_scan_id
    assert parse_scan_id(raw) is None


@pytest.mark.parametrize("raw", ["", "0", "-1", "١", "²", str(2**63), "9" * 5000, ["1", "2"]])
def test_bad_explicit_link_never_falls_back_or_queries_its_id(monkeypatch, linked_scans, raw):
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})
    _visit_axe(st)
    st.preview_open, st.preview_html = True, "old report"
    st.router = _axe_router({"scan": raw})
    monkeypatch.setattr(axe_store, "get_scan", lambda *a: pytest.fail("malformed ID reached the database"))
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("invalid link resumed a job"))
    _visit_axe(st)
    assert st.scan_id == 0 and "invalid" in st.scan_notice
    assert not st.preview_html and not st.rules and not st.trend and not st.requested_report_link
    assert not any(h.selected for h in st.history)


@pytest.mark.parametrize("query", ["scan=", "scan"])
@pytest.mark.parametrize("loaded", [False, True])
def test_real_reflex_url_keeps_blank_scan_as_an_invalid_explicit_selection(monkeypatch, linked_scans, query, loaded):
    from reflex.istate.data import ReflexURL
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})
    if loaded:
        _visit_axe(st)
    st.router.url = ReflexURL(f"https://portal.example/accessibility/?{query}")
    assert "scan" not in st.router.url.query_parameters  # installed Reflex drops blanks
    monkeypatch.setattr(axe_store, "get_scan", lambda *a: pytest.fail("blank scan fell back to a saved result"))
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("blank scan resumed an active job"))
    _visit_axe(st)
    assert st.scan_id == 0 and "invalid" in st.scan_notice
    assert not st.rules and not st.trend and not st.requested_report_link


def test_exported_trailing_slash_scan_links_load_and_survive_job_completion(monkeypatch, linked_scans):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    old, requested, _ = linked_scans
    st = _routing_state(FakeUser(teams=["okta_one"]))
    st.router = _axe_router({"scan": str(old)}, "/accessibility/")
    _visit_axe(st)
    assert st.loaded and st.scan_id == old
    st.running, st.job_id = True, 500
    st.router = _axe_router({"scan": str(requested)}, "/accessibility/")
    _visit_axe(st)
    assert st.scan_id == old and "still running" in st.scan_notice
    monkeypatch.setattr(axe_store, "get_job", lambda job_id: {
        "id": job_id, "status": "done", "scan_id": old, "progress": {}, "error": ""})
    events = asyncio.run(AxeState.event_handlers["follow_job"].fn(st))
    assert st.scan_id == requested and not st.running and not st.scan_notice
    assert not any("redirect" in str(event) for event in events)


def test_loaded_visits_follow_a_b_a_and_refresh_access_without_resetting_form(monkeypatch, linked_scans):
    from tdi_portal.pages.accessibility import AxeState, PageRow
    user = FakeUser(teams=["okta_one"])
    st = _routing_state(user, {"scan": str(linked_scans[0])})
    calls = []

    async def get_user():
        calls.append("auth")
        return user
    st["_user"] = get_user
    st["_load_history"] = lambda u: (calls.append("history"), AxeState._load_history(st, u))
    _visit_axe(st)
    assert st.loaded and st.scan_id == linked_scans[0]
    st.pages.append(PageRow(name="Extra", url="https://example.com/", public=True, preset=False))
    st.sign_in, st.history_filter, st.history_limit = False, "mine", 24
    st["_load_pages"] = lambda u: pytest.fail("loaded visit reset the form")
    for scan_id in [linked_scans[1], linked_scans[0]]:
        st.router = _axe_router({"scan": str(scan_id)})
        _visit_axe(st)
        assert st.scan_id == scan_id and not st.scan_notice
    assert calls == ["auth", "history"] * 3
    assert st.pages[-1].name == "Extra" and not st.sign_in
    assert st.history_filter == "mine" and st.history_limit == 24
    user._teams.clear()
    user._can_scan = False
    _visit_axe(st)
    assert not st.may_scan and not st.may_sign_in and not st.scan_id
    assert "isn't shared" in st.scan_notice


def test_query_free_visit_keeps_selected_scan_and_resumes_jobs(monkeypatch, linked_scans):
    from tdi_portal.pages.accessibility import AxeState
    st = _routing_state(FakeUser(teams=["okta_one"]))
    monkeypatch.setattr(axe_store, "active_job", lambda *a: None)
    _visit_axe(st)
    assert st.scan_id == linked_scans[1]  # newest visible scan
    st.scan_id = linked_scans[0]
    st.view, st.impact_filter, st.query = "page", "serious", "region"
    _visit_axe(st)
    assert st.scan_id == linked_scans[0]  # no forced reset on a cached visit
    assert (st.view, st.impact_filter, st.query) == ("page", "serious", "region")
    job = {"id": 500, "project": "okta_one", "env": "uat", "progress": {}}
    monkeypatch.setattr(axe_store, "active_job", lambda *a: job)
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    assert _visit_axe(st) == [AxeState.follow_job]
    assert st.running and st.job_id == 500


def test_fresh_explicit_link_wins_over_active_job(monkeypatch, linked_scans):
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("should not look for a job"))
    _visit_axe(st)
    assert st.scan_id == linked_scans[0] and not st.running


def test_running_session_keeps_following_with_requested_report_link(monkeypatch, linked_scans):
    from tdi_portal.pages.accessibility import AxeState
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})
    _visit_axe(st)
    st.running, st.job_id = True, 500
    st.router = _axe_router({"scan": str(linked_scans[1])})
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("already following a job"))
    monkeypatch.setattr(axe_store, "request_cancel", lambda *a: pytest.fail("navigation must not cancel"))
    assert _visit_axe(st) == [AxeState.follow_job]
    assert st.running and st.job_id == 500 and st.scan_id == linked_scans[0]
    assert "still running" in st.scan_notice
    assert st.requested_report_link == f"/reports/axescan_{linked_scans[1]}.html"


@pytest.mark.parametrize("cancel_at", ["polling", "final_auth"])
@pytest.mark.parametrize("selection", ["absent", "allowed", "invalid", "forbidden"])
def test_cancelled_monitor_resumes_on_revisit(monkeypatch, linked_scans, cancel_at, selection):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    old, completed, forbidden = linked_scans
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(old)})
    _visit_axe(st)
    st.running, st.job_id = True, 500
    job = {"id": 500, "status": "running" if cancel_at == "polling" else "done",
           "scan_id": completed, "progress": {}, "error": ""}
    monkeypatch.setattr(axe_store, "get_job", lambda job_id: job)
    monkeypatch.setattr(axe_store, "request_cancel", lambda *a: pytest.fail("navigation cancelled the worker"))
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("lost the existing job"))

    async def exercise():
        paused = asyncio.Event()
        get_user, sync = st["_user"], st["_sync"]

        async def blocked_auth():
            paused.set()
            await asyncio.Event().wait()

        def signal_poll(job, ahead):
            sync(job, ahead)
            paused.set()

        if cancel_at == "final_auth":
            st["_user"] = blocked_auth
        else:
            st["_sync"] = signal_poll
        monitor = asyncio.create_task(AxeState.event_handlers["follow_job"].fn(st))
        await asyncio.wait_for(paused.wait(), 5)
        st.router = _axe_router(path="/dashboard")
        monitor.cancel()
        with pytest.raises(asyncio.CancelledError):
            await monitor
        assert st.running and st.job_id == 500
        assert job["status"] == ("running" if cancel_at == "polling" else "done")

        st["_user"], st["_sync"] = get_user, sync
        assert [event async for event in AxeState.event_handlers["load_if_needed"].fn(st)] == []
        query = {"absent": {}, "allowed": {"scan": str(old)}, "invalid": {"scan": ""},
                 "forbidden": {"scan": str(forbidden)}}[selection]
        st.router = _axe_router(query)
        events = [event async for event in AxeState.event_handlers["load_if_needed"].fn(st)]
        assert events == [AxeState.follow_job]
        assert st.running and st.job_id == 500
        if selection == "allowed":
            assert st.scan_id == old and "still running" in st.scan_notice
            assert st.requested_report_link == f"/reports/axescan_{old}.html"
        elif selection in ("invalid", "forbidden"):
            assert st.scan_id == 0 and st.scan_notice and not st.requested_report_link

        job["status"] = "done"
        completion = await AxeState.event_handlers["follow_job"].fn(st)
        assert not st.running and st.job_id == 0
        assert not any("redirect" in str(event) for event in completion)
        assert st.router.url.path == "/accessibility"
        if selection == "absent":
            assert st.scan_id == completed and not st.scan_notice
        elif selection == "allowed":
            assert st.scan_id == old and not st.scan_notice
        else:
            assert st.scan_id == 0 and st.scan_notice

    asyncio.run(exercise())


def test_repeated_running_visits_replace_the_monitor_without_duplicates(monkeypatch, linked_scans):
    import asyncio
    from reflex_base.event import Event
    from reflex_base.event.processor.event_processor import EventProcessor
    from reflex_base.registry import RegistrationContext
    from tdi_portal.pages.accessibility import AxeState
    handler = AxeState.event_handlers["follow_job"]
    assert handler.is_background and handler.supersedes
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})
    _visit_axe(st)
    st.running, st.job_id = True, 500
    monkeypatch.setattr(axe_store, "get_job", lambda job_id: {
        "id": job_id, "status": "running", "progress": {}})
    monkeypatch.setattr(axe_store, "request_cancel", lambda *a: pytest.fail("navigation cancelled the worker"))
    monkeypatch.setattr(axe_store, "active_job", lambda *a: pytest.fail("lost the existing job"))
    monkeypatch.setattr("tdi_portal.pages.accessibility.POLL_S", 60)

    async def exercise():
        synced = asyncio.Event()
        tasks, futures = [], []

        def record_monitor(job, ahead):
            tasks.append(asyncio.current_task())
            synced.set()
        st["_sync"] = record_monitor
        # Use the installed scheduler's public API, not a simulated cancellation flag.
        with RegistrationContext():
            RegistrationContext.register_event_handler(handler)
            async with EventProcessor().configure() as processor:
                for query in ({}, {"scan": str(linked_scans[1])}, {}):
                    st.router = _axe_router(query)
                    events = [event async for event in AxeState.event_handlers["load_if_needed"].fn(st)]
                    assert events == [AxeState.follow_job]
                    event = Event.from_event_type(events)[0]
                    synced.clear()
                    if len(futures) == 2:
                        # Revisit immediately after departure cancels the old chain;
                        # don't wait for that monitor's cancellation to settle.
                        futures[-1].cancel()
                    futures.append(await processor.enqueue("same-client", Event(name=event.name, payload={"self": st})))
                    await asyncio.wait_for(synced.wait(), 5)
                    assert all(task.cancelled() for task in tasks[:-1])
                    assert sum(not task.done() for task in tasks) == 1
                    assert all(future.cancelled() for future in futures[:-1])
                    assert st.running and st.job_id == 500
                futures[-1].cancel()
                with pytest.raises(asyncio.CancelledError):
                    await tasks[-1]
        assert len(tasks) == 3
        assert st.running and st.job_id == 500

    asyncio.run(exercise())


def test_cached_query_free_result_drops_a_newly_forbidden_baseline(monkeypatch, linked_scans):
    r = result(page("Login Page"))
    own = axe_store.save_scan("u@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
    user = FakeUser(teams=["okta_one"])
    st = _routing_state(user)
    st.compare = True
    monkeypatch.setattr(axe_store, "active_job", lambda *a: None)
    _visit_axe(st)
    assert st.scan_id == own and st.has_compare
    user._teams.clear()
    _visit_axe(st)
    assert st.scan_id == own and not st.has_compare and st.diff == {}


def test_running_link_revalidates_the_previous_result(monkeypatch, linked_scans):
    r = result(page("Login Page"))
    own = axe_store.save_scan("u@okta.com", "okta_one", "uat", "WCAG 2.1 AA", {}, ax.summarize(r), r, 3)
    user = FakeUser(teams=["okta_one"])
    st = _routing_state(user, {"scan": str(linked_scans[0])})
    _visit_axe(st)
    st.running, st.job_id = True, 500
    st.preview_open, st.preview_html = True, "old report"
    user._teams.clear()
    st.router = _axe_router({"scan": str(own)})
    _visit_axe(st)
    assert st.running and st.job_id == 500 and st.scan_id == 0
    assert not st.preview_html and not st.trend
    assert "still running" in st.scan_notice and st.requested_report_link == f"/reports/axescan_{own}.html"


@pytest.mark.parametrize("status", ["done", "error", "cancelled", "missing"])
@pytest.mark.parametrize("selection", ["allowed", "forbidden", "invalid", "absent", "away"])
def test_job_completion_reconciles_current_route(monkeypatch, linked_scans, status, selection):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    old, requested, forbidden = linked_scans
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(old)})
    _visit_axe(st)
    st.running, st.job_id = True, 500
    st.scan_notice, st.requested_report_link = "still running", "/reports/axescan_1.html"
    query = {"allowed": {"scan": str(requested)}, "forbidden": {"scan": str(forbidden)},
             "invalid": {"scan": "²"}, "absent": {}, "away": {"scan": str(requested)}}[selection]

    def get_job(job_id):
        # Simulate navigation while the background executor is loading the job.
        st.router = _axe_router(query, "/dashboard" if selection == "away" else "/accessibility")
        if status == "missing":
            return None
        return {"id": job_id, "status": status, "scan_id": old, "progress": {}, "error": "runner error"}
    monkeypatch.setattr(axe_store, "get_job", get_job)
    monkeypatch.setattr(axe_store, "request_cancel", lambda *a: pytest.fail("must not cancel"))
    events = asyncio.run(AxeState.event_handlers["follow_job"].fn(st))
    assert not st.running and st.job_id == 0
    assert not any("redirect" in str(event) for event in events)
    if selection == "allowed":
        assert st.scan_id == requested and not st.scan_notice and not st.requested_report_link
    elif selection in ("forbidden", "invalid"):
        assert st.scan_id == 0 and st.scan_notice and not st.requested_report_link
    else:
        assert st.scan_id == old


def test_visit_uses_query_after_auth_await(monkeypatch, linked_scans):
    st = _routing_state(FakeUser(teams=["okta_one"]), {"scan": str(linked_scans[0])})

    async def get_user():
        st.router = _axe_router({"scan": str(linked_scans[1])})
        return FakeUser(teams=["okta_one"])
    st["_user"] = get_user
    _visit_axe(st)
    assert st.scan_id == linked_scans[1]


def test_scan_navigation_components_are_canonical_links_with_section_anchors():
    from tdi_portal.pages.accessibility import accessibility_tab, history_card, activity_card, trend_card
    for component in [history_card(), activity_card(), trend_card()]:
        rendered = str(component)
        assert "/accessibility?scan=" in rendered
        assert "open_scan" not in rendered
    rendered = str(accessibility_tab())
    assert '/accessibility#axe-run' in rendered and '/accessibility#axe-history' in rendered
    assert 'id:"axe-run"' in rendered and 'id:"axe-history"' in rendered
    assert "scrollMarginTop" in rendered
    assert "reloadDocument" in rendered  # requested standalone HTML is HTTP navigation



# ---- session cookies for custom pages behind a login ----

PORTAL = "tdi-devprod-portal.atko.ai"


def test_check_cookies_rules():
    ok = ax.check_cookies([{"name": "AWSELBAuthSessionCookie-0", "value": "abc==", "host": PORTAL.upper()}], {PORTAL})
    assert ok == [{"name": "AWSELBAuthSessionCookie-0", "value": "abc==", "host": PORTAL}]
    bad = [
        ({"name": "a b", "value": "x", "host": PORTAL}, "name may only"),
        ({"name": "s", "value": "x; Domain=evil.com", "host": PORTAL}, "';'"),
        ({"name": "s", "value": "x\r\nSet-Cookie: y", "host": PORTAL}, "control"),
        ({"name": "s", "value": "", "host": PORTAL}, "empty"),
        ({"name": "s", "value": "x" * 9000, "host": PORTAL}, "too long"),
        ({"name": "s", "value": "x", "host": "okta.com"}, "add a page on that host"),  # not one of the scan's pages
    ]
    for cookie, says in bad:
        with pytest.raises(ax.ScanError, match=says):
            ax.check_cookies([cookie], {PORTAL})
    with pytest.raises(ax.ScanError, match="Up to"):
        ax.check_cookies([{"name": f"c{i}", "value": "x", "host": PORTAL} for i in range(6)], {PORTAL})


def test_cookie_value_never_reaches_the_browser_or_the_saved_scan(monkeypatch):
    """The value is backend-only state; the queued job has it until a runner
    claims it, then only name + host; the saved scan never has it."""
    import asyncio
    from tdi_portal import axe_runner
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    secret = "s3ss10n-v4lue-do-not-store"
    st = _forged(FakeUser(teams=["okta_one"]), project=ax.CUSTOM, env="uat")
    st.pages = [PageRow(name="Portal", url=f"https://{PORTAL}/?tab=overview", public=True, on=True, preset=False),
                PageRow(name="Okta", url="https://www.okta.com/", public=True, on=True, preset=False)]
    st["_fill_cookie_rows"] = lambda: AxeState._fill_cookie_rows(st)
    st.cookie_ack = True
    AxeState.event_handlers["add_cookie"].fn(st, {"name": "AWSELBAuthSessionCookie-0", "value": secret, "host": PORTAL})
    assert st.form_error == "" and st.cookie_rows == [{"name": "AWSELBAuthSessionCookie-0", "host": PORTAL,
                                                       "chars": str(len(secret))}]
    assert secret not in repr(st.cookie_rows)            # what the page sees
    st["_begin"] = lambda *a: AxeState._begin(st, *a)
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    job = axe_store.get_job(st.job_id)
    assert job["cfg"]["cookies"][0]["value"] == secret   # queued: the runner needs it
    assert [p["cookie"] for p in job["cfg"]["pages"]] == [True, False]  # only the page on that host

    seen = {}

    def fake_scan(cfg, progress):
        seen["cookies"] = cfg["cookies"]
        return result(page("Portal"))
    monkeypatch.setattr(ax, "run_scan", fake_scan)
    claimed = axe_store.claim("r")
    assert claimed["cfg"]["cookies"][0]["value"] == secret
    assert secret not in json_dump(axe_store.get_job(st.job_id))  # wiped from the row on claim
    axe_runner.run_job(claimed)
    assert seen["cookies"][0]["value"] == secret
    job = axe_store.get_job(st.job_id)
    scan = axe_store.get_scan(job["scan_id"])
    assert secret not in json_dump(job) and secret not in json_dump(scan)
    assert scan["options"]["cookies"] == [{"name": "AWSELBAuthSessionCookie-0", "host": PORTAL}]
    _clear_queue()


def json_dump(x):
    return json.dumps(x, default=str)


def test_cancelling_a_queued_scan_drops_its_cookie():
    _clear_queue()
    cfg = {**_cfg(), "cookies": [{"name": "s", "value": "secret-v", "host": PORTAL}]}
    j = axe_store.enqueue("cq@okta.com", ax.CUSTOM, "uat", "x", cfg, {})
    axe_store.request_cancel(j, "cq@okta.com")
    job = axe_store.get_job(j)
    assert job["status"] == "cancelled" and "secret-v" not in json_dump(job)
    _clear_queue()


def test_a_tampered_cookie_is_refused_at_start(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    st = _forged(FakeUser(teams=["okta_one"]), project=ax.CUSTOM, env="uat")
    st.pages = [PageRow(name="Okta", url="https://www.okta.com/", public=True, on=True, preset=False)]
    st.cookie_ack = True
    st._cookies = [{"name": "s", "value": "x", "host": "169.254.169.254"}]   # not one of the pages
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert "add a page on that host" in st.form_error and axe_store.active_job("u@okta.com") is None
    _clear_queue()


def test_removing_the_page_drops_its_cookie():
    from tdi_portal.pages.accessibility import AxeState, PageRow
    st = _Stand(pages=[PageRow(name="Portal", url=f"https://{PORTAL}/", preset=False)], form_error="",
                _cookies=[{"name": "s", "value": "v", "host": PORTAL}], cookie_rows=[])
    st["_custom_hosts"] = lambda: AxeState._custom_hosts(st)
    st["_fill_cookie_rows"] = lambda: AxeState._fill_cookie_rows(st)
    st["_prune_cookies"] = lambda: AxeState._prune_cookies(st)
    AxeState.event_handlers["remove_page"].fn(st, 0)
    assert st._cookies == [] and st.cookie_rows == []


def test_cookie_goes_only_to_its_host_in_the_browser(monkeypatch):
    """Real Chromium: the cookie reaches the page on its host, and not a page
    on another host in the same scan. The guarantee is the cookie's own
    host-only scope (added with url=https://<host>/, no Domain), so it holds
    whichever browser context a page is opened in."""
    import http.server
    pytest.importorskip("playwright")
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got[self.headers.get("Host", "").split(":")[0]] = self.headers.get("Cookie", "")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html lang=en><head><title>t</title></head><body><main><h1>x</h1></main></body></html>")

        def log_message(self, *a):
            pass
    srv = _local_site(H)
    port = srv.server_address[1]
    # Two names for the same local server, so "another host" is real to Chromium.
    from playwright.async_api import BrowserContext
    real_new_page = BrowserContext.new_page

    async def route_all(self):
        page = await real_new_page(self)

        async def to_local(route):
            u = route.request.url.replace("https://", "http://").replace("/", "/", 1)
            from urllib.parse import urlparse
            host = urlparse(u).hostname
            r = await route.fetch(url=u.replace(host, "127.0.0.1", 1).replace("127.0.0.1/", f"127.0.0.1:{port}/", 1),
                                  headers={**route.request.headers, "host": host})
            await route.fulfill(response=r)
        await page.route("**/*", to_local)
        return page
    monkeypatch.setattr(BrowserContext, "new_page", route_all)

    async def allow_all(u, navigation):
        return True
    monkeypatch.setattr(ax, "_hop_allowed", allow_all)
    monkeypatch.setattr(ax, "guard_page", lambda ctx, page: asyncio_noop())
    cfg = {"project": ax.CUSTOM, "env": "uat", "sign_in": False, "standard": "wcag21aa", "best_practice": False,
           "viewport": "desktop", "wait": "idle", "screenshots": False,
           "pages": [{"name": "Portal", "url": f"https://{PORTAL}/", "public": True, "action": "", "cookie": True},
                     {"name": "Other", "url": "https://other.atko.ai/", "public": True, "action": "", "cookie": False}],
           "cookies": [{"name": "AWSELBAuthSessionCookie-0", "value": "v4lue", "host": PORTAL}]}
    try:
        ax.run_scan(cfg, ax.ScanProgress(steps=ax.plan_steps(cfg["pages"], False)))
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise
    finally:
        srv.shutdown()
    assert set(got) == {PORTAL, "other.atko.ai"}, got
    assert "AWSELBAuthSessionCookie-0=v4lue" in got[PORTAL]
    assert "v4lue" not in got["other.atko.ai"]


async def _noop():
    return None


def asyncio_noop():
    return _noop()


def test_an_expired_cookie_reports_the_login_redirect(monkeypatch):
    """With a bad session cookie the site redirects to its login; that page
    must not be scanned and reported as the site."""
    import http.server
    pytest.importorskip("playwright")

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/login":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body><form>login</form></body></html>")
                return
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/login")
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = _local_site(H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"

    async def allow_all(u, navigation):
        return True
    monkeypatch.setattr(ax, "_hop_allowed", allow_all)
    monkeypatch.setattr(ax, "host_allowed", lambda u: True)
    cfg = {"project": ax.CUSTOM, "env": "uat", "sign_in": False, "standard": "wcag21aa", "best_practice": False,
           "viewport": "desktop", "wait": "idle", "screenshots": False,
           "pages": [{"name": "App", "url": url, "public": True, "action": "", "cookie": True}],
           "cookies": [{"name": "session", "value": "expired", "host": "127.0.0.1"}]}
    try:
        with pytest.raises(ax.ScanError, match="session cookie is missing, expired"):
            ax.run_scan(cfg, ax.ScanProgress(steps=ax.plan_steps(cfg["pages"], False)))
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise
    finally:
        srv.shutdown()


# ---- any site, but never the portal's own internals ----

def test_without_an_allowlist_internal_addresses_are_still_refused(monkeypatch):
    """No host list (the default): an unknown internal site is scanned, but a
    name that resolves to the metadata, ECS-credentials or loopback address is
    still refused before any request is sent, as is a literal one."""
    import asyncio
    assert ax.ALLOWED_HOSTS == []
    table = {"wiki.corp.example.net": "10.1.2.3", "sneaky.example.net": "169.254.169.254",
             "creds.example.net": "169.254.170.2", "self.example.net": "127.0.0.1"}
    monkeypatch.setattr(ax, "_resolves_private",
                        lambda host: ax._private_ip(__import__("ipaddress").ip_address(table.get(host, "8.8.8.8"))))

    async def check(url):
        return await ax._hop_allowed(url, True)
    assert asyncio.run(check("https://wiki.corp.example.net/")) is True
    for host in ("sneaky.example.net", "creds.example.net", "self.example.net"):
        assert asyncio.run(check(f"https://{host}/")) is False, host
    assert asyncio.run(check("https://169.254.169.254/latest/meta-data/")) is False
    assert asyncio.run(check("http://wiki.corp.example.net/")) is False


def test_websockets_to_loopback_are_still_closed_without_an_allowlist():
    import asyncio
    async_playwright = pytest.importorskip("playwright.async_api").async_playwright

    async def run():
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=ax.BROWSER_ARGS)
            ctx = await browser.new_context()
            await ax.guard_websockets(ctx)
            tab = await ctx.new_page()
            await tab.set_content("<p>x</p>")
            out = await tab.evaluate("""() => Promise.all(["wss://127.0.0.1:9/s", "ws://example.com/s"].map(u =>
                new Promise(done => { let opened = false; const w = new WebSocket(u);
                    w.onopen = () => { opened = true; };
                    w.onclose = e => done([opened, e.code]); })))""")
            await browser.close()
            return out
    try:
        assert asyncio.run(run()) == [[False, 1008], [False, 1008]]   # loopback, and plain ws://
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise

# ---- who may run a scan ----

def test_run_axe_scan_is_an_assignable_permission():
    from tdi_portal.roles import assignable_permissions, DEFAULT_PERMISSIONS, Permission, Role, effective_permissions
    assert Permission.RUN_AXE_SCAN.value in dict(assignable_permissions())          # shows on the Access tab
    assert Permission.RUN_AXE_SCAN not in DEFAULT_PERMISSIONS         # off until an Admin grants it
    assert Permission.RUN_AXE_SCAN in effective_permissions(Role.ADMIN, [])
    assert Permission.RUN_AXE_SCAN not in effective_permissions(Role.USER, [])
    assert Permission.RUN_AXE_SCAN in effective_permissions(Role.USER, ["run_axe_scan"])


def test_start_scan_needs_the_permission(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    st = _forged(FakeUser(teams=["okta_one"], can_scan=False), project=ax.CUSTOM, env="uat")
    st.pages = [PageRow(name="Login Page", url="https://one.uat.atko.ai/login", public=True, on=True, preset=False)]
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert "Run accessibility scans permission" in st.form_error and not st.running
    assert axe_store.active_job("u@okta.com") is None                 # nothing queued
    _clear_queue()


def test_without_the_permission_the_form_is_read_only():
    from tdi_portal.pages.accessibility import AxeState
    st = _Stand(project="okta_one", env="uat", form_error="")
    AxeState._load_pages(st, FakeUser(teams=["okta_one"], can_scan=False))
    assert st.may_scan is False and st.may_sign_in is False
    AxeState._load_pages(st, FakeUser(teams=["okta_one"]))
    assert st.may_scan is True and st.may_sign_in is True
    AxeState._load_pages(st, FakeUser(admin=True, can_scan=False))   # Admins hold every permission
    assert st.may_scan is True


def test_runner_secret_patterns_cover_new_test_users_only():
    """The Terraform default reads every *_Credentials test user, so a new
    project or environment needs no deploy, and nothing else (the portal's own
    secrets don't end in _Credentials)."""
    import fnmatch
    import re
    from pathlib import Path
    tf = Path(__file__).resolve().parents[1] / "terraform" / "variables.tf"
    block = tf.read_text().split('variable "axe_test_user_secret_patterns"', 1)[1].split("\n}\n", 1)[0]
    default = re.search(r'default\s*=\s*\[(.*?)\]', block).group(1)
    patterns = re.findall(r'"([^"]+)"', default)
    assert patterns == ["*_Credentials"]
    names = ["Okta_One_UAT_Credentials", "Okta_One_Studio_DEV_Credentials", "External_CS_UAT_Credentials",
             "Okta_One_UDP_UAT_Credentials", "New_Bot_QA_Credentials"]
    others = ["tdi-devprod-portal-gh-app", "OIDC_TDI_Portal_DemoOrg", "SlackConnections", "JiraConnection_DevprodPortal",
              "rds!db-20e7da54-9ac4-48dd-a3ae-9c87105c0612", "LangSmith_TestCredentials_UAT"]
    assert all(any(fnmatch.fnmatchcase(n, p) for p in patterns) for n in names)
    assert not any(fnmatch.fnmatchcase(n, p) for n in others for p in patterns)



# ---- test accounts only, never prod ----

def test_signed_in_scans_never_run_against_prod():
    """Every project's prod is public pages only: the test user isn't used
    there, and the form says why."""
    from tdi_portal.pages.accessibility import AxeState
    assert ax.NO_SIGN_IN == {(p, "prod") for p in ax.PROJECTS}
    for project in ax.PROJECTS:
        st = _Stand(project=project, env="prod", form_error="")
        AxeState._load_pages(st, FakeUser(admin=True))
        assert st.may_sign_in is False and st.sign_in is False
        assert all(p.on == p.public for p in st.pages)          # only public pages ticked
        st2 = _Stand(project=project, env="prod", may_sign_in=False)
        assert "Prod is public pages only" in AxeState.sign_in_note.fget(st2)


def test_start_scan_refuses_sign_in_in_prod_even_if_forced(monkeypatch):
    """A crafted request with sign-in on, against prod, is refused on the
    server before any secret is read."""
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    read = []
    monkeypatch.setattr(ax, "credentials", lambda *a: read.append(a) or ("u", "p"))
    st = _forged(FakeUser(admin=True), project="okta_one_studio", env="prod")
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert not read and not st.running and "need sign-in" in st.form_error


def test_cookies_need_the_test_account_confirmation():
    from tdi_portal.pages.accessibility import AxeState, PageRow
    st = _Stand(pages=[PageRow(name="Wiki", url="https://wiki.corp.example.net/", preset=False)], env="uat",
                form_error="", _cookies=[], cookie_rows=[], cookie_ack=False)
    st["_custom_hosts"] = lambda: AxeState._custom_hosts(st)
    st["_fill_cookie_rows"] = lambda: AxeState._fill_cookie_rows(st)
    AxeState.event_handlers["add_cookie"].fn(st, {"name": "sid", "value": "v", "host": "wiki.corp.example.net"})
    assert st._cookies == [] and "dedicated, low-privilege test account" in st.form_error
    AxeState.event_handlers["set_cookie_ack"].fn(st, True)
    AxeState.event_handlers["add_cookie"].fn(st, {"name": "sid", "value": "v", "host": "wiki.corp.example.net"})
    assert len(st._cookies) == 1 and st.form_error == ""
    AxeState.event_handlers["set_cookie_ack"].fn(st, False)   # withdrawn: the cookie goes with it
    assert st._cookies == [] and st.cookie_rows == []


def test_start_scan_refuses_unconfirmed_cookies(monkeypatch):
    """The confirmation is checked again on the server at start."""
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    st = _forged(FakeUser(teams=["okta_one"]), project=ax.CUSTOM, env="uat")
    st.pages = [PageRow(name="Wiki", url="https://wiki.corp.example.net/", public=True, on=True, preset=False)]
    st._cookies = [{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}]
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert "dedicated, low-privilege test account" in st.form_error and axe_store.active_job("u@okta.com") is None
    _clear_queue()


@pytest.mark.parametrize("host", sorted(ax.PROD_HOSTS))
def test_no_cookie_for_a_production_site(host):
    with pytest.raises(ax.ScanError, match="production site"):
        ax.check_cookies([{"name": "s", "value": "v", "host": host}], {host}, "uat")


def test_no_cookies_in_prod():
    with pytest.raises(ax.ScanError, match="dev and uat only"):
        ax.check_cookies([{"name": "s", "value": "v", "host": "wiki.corp.example.net"}], {"wiki.corp.example.net"}, "prod")
    assert ax.check_cookies([], set(), "prod") == []          # no cookies: fine


def test_switching_to_prod_drops_cookies(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    st = _Stand(project=ax.CUSTOM, env="uat", running=False, sign_in=False, may_sign_in=False, form_error="",
                pages=[PageRow(name="Wiki", url="https://wiki.corp.example.net/", public=True, preset=False)],
                _cookies=[{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}], cookie_rows=[])

    async def get_user():
        return FakeUser()
    st["_user"] = get_user
    st["_load_pages"] = lambda u: AxeState._load_pages(st, u)
    st["_fill_cookie_rows"] = lambda: AxeState._fill_cookie_rows(st)
    out = asyncio.run(AxeState.event_handlers["set_env"].fn(st, "prod"))
    assert st._cookies == [] and out is not None


def test_saved_scan_records_the_confirmation():
    from tdi_portal import axe_runner
    cfg = {**_cfg(), "cookies": [{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}],
           "test_account_confirmed": True}
    opts = axe_runner._saved_options(cfg)
    assert opts["test_account_confirmed"] is True and opts["cookies"] == [{"name": "sid", "host": "wiki.corp.example.net"}]
    assert "test_account_confirmed" not in axe_runner._saved_options(_cfg())


# ---- team activity: who ran which scan ----

def test_activity_lists_every_attempt_with_its_details(monkeypatch):
    from tdi_portal import axe_runner
    _clear_queue()
    pages = [{"name": "Login Page", "url": "https://one.uat.atko.ai/login", "public": True, "action": ""},
             {"name": "Landing Page", "url": "https://one.uat.atko.ai/", "public": False, "action": ""}]
    cfg = {**_cfg(pages), "project": "okta_one", "sign_in": True}
    monkeypatch.setattr(ax, "run_scan", lambda c, pr: result(page("Login Page", [violation()]), page("Landing Page")))
    ok = axe_store.enqueue("alice@okta.com", "okta_one", "uat", "WCAG 2.1 AA", cfg, {})
    axe_runner.run_job(axe_store.claim("r"))
    monkeypatch.setattr(ax, "run_scan", lambda c, pr: (_ for _ in ()).throw(ax.ScanError("Sign-in failed: no button")))
    bad = axe_store.enqueue("bob@okta.com", "okta_one", "dev", "WCAG 2.1 AA", cfg, {})
    axe_runner.run_job(axe_store.claim("r"))
    waiting = axe_store.enqueue("carol@okta.com", "okta_one", "uat", "WCAG 2.1 AA", cfg, {})

    rows = {r["id"]: r for r in axe_store.activity(["okta_one"], "x@okta.com")}
    assert [r["id"] for r in axe_store.activity(["okta_one"], "x@okta.com")][:3] == [waiting, bad, ok]  # newest first
    assert rows[ok]["status"] == "done" and rows[ok]["violations"] == 1 and rows[ok]["scan_id"]
    assert rows[ok]["pages"] == ["Login Page", "Landing Page"] and rows[ok]["sign_in"] is True
    assert rows[bad]["status"] == "error" and "Sign-in failed" in rows[bad]["error"] and rows[bad]["env"] == "dev"
    assert rows[waiting]["status"] == "queued"
    _clear_queue()


def test_activity_follows_who_may_see_what():
    _clear_queue()
    team = axe_store.enqueue("alice@okta.com", "okta_one", "uat", "x", _cfg(), {})
    studio = axe_store.enqueue("bob@okta.com", "okta_one_studio", "uat", "x", _cfg(), {})
    theirs = axe_store.enqueue("carol@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    mine = axe_store.enqueue("me@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    ids = lambda rows: {r["id"] for r in rows}  # noqa: E731
    assert ids(axe_store.activity(["okta_one"], "me@okta.com")) == {team, mine}       # my team + my own custom
    assert ids(axe_store.activity([], "me@okta.com")) == {mine}                        # no team: just mine
    assert ids(axe_store.activity(None, "admin@okta.com")) == {team, studio}           # admin: every project...
    assert ids(axe_store.activity(None, "admin@okta.com", everyone=True)) == {team, studio, theirs, mine}  # ...audit: all
    _clear_queue()


def test_activity_never_carries_a_cookie_value():
    """A job still queued holds the pasted value for its runner; the activity
    list shows the cookie's name only."""
    _clear_queue()
    cfg = {**_cfg(), "cookies": [{"name": "sid", "value": "queued-secret-value", "host": "wiki.corp.example.net"}]}
    axe_store.enqueue("me@okta.com", ax.CUSTOM, "uat", "x", cfg, {})
    rows = axe_store.activity(None, "me@okta.com", everyone=True)
    assert rows[0]["cookies"] == [{"name": "sid", "host": "wiki.corp.example.net"}]
    assert "queued-secret-value" not in json_dump(rows)
    from tdi_portal.pages.accessibility import _activity
    assert "queued-secret-value" not in repr(_activity(rows[0], True)) and "session cookie sid" in _activity(rows[0], True).detail
    _clear_queue()


def test_activity_row_text():
    from tdi_portal.pages.accessibility import _activity
    base = {"id": 1, "email": "alice@okta.com", "project": "okta_one", "env": "uat", "standard": "WCAG 2.1 AA",
            "status": "done", "error": "", "scan_id": 7, "pages": ["Login Page", "Landing Page"],
            "urls": ["https://one.uat.atko.ai/login", "https://one.uat.atko.ai/"], "sign_in": True, "cookies": [],
            "viewport": "desktop", "queued_at": 1_800_000_000, "duration_s": 42, "violations": 3, "failed_pages": 1}
    a = _activity(base, True)
    assert (a.who, a.title, a.status_label, a.color) == ("alice@okta.com", "Okta One", "Scanned", "green")
    assert a.detail == "2 pages · WCAG 2.1 AA · signed in as the test user · 42 s"
    assert a.outcome == "3 violations · 1 page(s) not scanned" and a.can_open
    c = _activity({**base, "project": ax.CUSTOM, "pages": ["Wiki"], "urls": ["https://wiki.corp.example.net/x"],
                   "sign_in": False, "status": "error", "error": "the page answered HTTP 503", "scan_id": 0}, True)
    assert c.detail.startswith("Wiki on wiki.corp.example.net") and c.outcome == "the page answered HTTP 503"
    assert c.status_label == "Failed" and not c.can_open                      # nothing saved to open
    assert _activity({**base, "status": "queued", "scan_id": 0}, True).outcome == "waiting for a runner"
    assert not _activity(base, False).can_open                                # listed, but not theirs to open


def test_only_admins_get_the_audit_view(monkeypatch):
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    calls = []
    monkeypatch.setattr(axe_store, "activity", lambda projects, email, everyone=False: calls.append(everyone) or [])
    for user, want in [(FakeUser(teams=["okta_one"]), False), (FakeUser(admin=True), True)]:
        st = _Stand(activity_scope="team", activity=[], is_admin_view=False)

        async def get_user(u=user):
            return u
        st["_user"] = get_user
        st["_visible_projects"] = AxeState._visible_projects
        st["_may_open"] = AxeState._may_open
        asyncio.run(AxeState.event_handlers["set_activity_scope"].fn(st, "all"))
        assert (st.activity_scope == "all") is want
        st.activity_scope = "all"                       # even if the browser forces it...
        asyncio.run(AxeState.event_handlers["refresh_activity"].fn(st))
        assert calls[-1] is want                        # ...a non-admin gets the team view


# ---- Admin-saved sites in the project dropdown ----

def _clear_sites():
    from sqlalchemy import delete
    from sqlalchemy.orm import Session
    with Session(axe_store.engine) as s, s.begin():
        s.execute(delete(axe_store.AxeSite))


def test_check_site_rules():
    name, bases, pages = ax.check_site(" Help Center ", {"dev": "", "uat": "https://help.uat.example.net/",
                                                          "prod": "https://help.example.net"},
                                       [{"name": "Home", "path": "/"}, {"name": "", "path": "/search?q=okta"}])
    assert name == "Help Center" and bases == {"uat": "https://help.uat.example.net", "prod": "https://help.example.net"}
    assert pages == [{"name": "Home", "path": "/"}, {"name": "/search?q=okta", "path": "/search?q=okta"}]
    bad = [
        ("", {"uat": "https://a.example.net"}, [{"name": "H", "path": "/"}], "name"),
        ("S", {}, [{"name": "H", "path": "/"}], "at least one environment"),
        ("S", {"uat": "http://a.example.net"}, [{"name": "H", "path": "/"}], "https"),
        ("S", {"uat": "https://169.254.169.254"}, [{"name": "H", "path": "/"}], "local to the portal"),
        ("S", {"uat": "https://a.example.net/app"}, [{"name": "H", "path": "/"}], "just https://host"),
        ("S", {"uat": "https://a.example.net"}, [{"name": "H", "path": "settings"}], "must start with /"),
        ("S", {"uat": "https://a.example.net"}, [{"name": "H", "path": "//evil.com/x"}], "must start with /"),
        ("S", {"uat": "https://a.example.net"}, [{"name": "H", "path": "/"}, {"name": "h", "path": "/x"}], "Two pages"),
        ("S", {"uat": "https://a.example.net"}, [], "at least one page"),
    ]
    for n, b, p, says in bad:
        with pytest.raises(ax.ScanError, match=says):
            ax.check_site(n, b, p)


def test_site_pages_follow_the_environment():
    site = {"bases": {"uat": "https://help.uat.example.net"}, "pages": [{"name": "Home", "path": "/"},
                                                                       {"name": "Settings", "path": "/settings"}]}
    assert ax.site_pages(site, "uat") == [
        {"name": "Home", "url": "https://help.uat.example.net/", "public": True, "action": ""},
        {"name": "Settings", "url": "https://help.uat.example.net/settings", "public": True, "action": ""}]
    assert ax.site_pages(site, "dev") == []


def test_store_saves_lists_and_deletes_sites():
    _clear_sites()
    a = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "Boss@okta.com")
    with pytest.raises(ValueError, match="already a saved site"):
        axe_store.save_site("help center", {"uat": "https://x.example.net"}, [{"name": "Home", "path": "/"}], "b@okta.com")
    axe_store.save_site("Help Centre", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "b@okta.com", a)
    sites = axe_store.list_sites()
    assert [(s["key"], s["name"], s["created_by"]) for s in sites] == [(f"site:{a}", "Help Centre", "boss@okta.com")]
    assert axe_store.site_id(f"site:{a}") == a and axe_store.site_id("okta_one") is None and axe_store.site_id("site:x") is None
    axe_store.delete_site(a)
    assert axe_store.list_sites() == []


def test_only_admins_see_saved_sites_in_the_dropdown():
    from tdi_portal.pages.accessibility import AxeState
    _clear_sites()
    sid = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "a@okta.com")
    for user, sees in [(FakeUser(admin=True), True), (FakeUser(teams=["okta_one"]), False)]:
        st = _Stand(project="okta_one", env="uat", form_error="")
        AxeState._load_pages(st, user)
        assert (f"site:{sid}" in [k for k, _ in st.project_options]) is sees
        assert st.project_options[-1][0] == ax.CUSTOM               # Custom URLs stays last
    _clear_sites()


def test_set_project_refuses_a_site_for_non_admins():
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    _clear_sites()
    sid = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"},
                              [{"name": "Home", "path": "/"}, {"name": "Settings", "path": "/settings"}], "a@okta.com")
    for user, ok in [(FakeUser(teams=["okta_one"]), False), (FakeUser(admin=True), True)]:
        st = _Stand(project="okta_one", env="uat", running=False, form_error="")

        async def get_user(u=user):
            return u
        st["_user"] = get_user
        st["_load_pages"] = lambda u, st=st: AxeState._load_pages(st, u)
        asyncio.run(AxeState.event_handlers["set_project"].fn(st, f"site:{sid}"))
        assert (st.project == f"site:{sid}") is ok
        if ok:
            assert [(p.name, p.url, p.public) for p in st.pages] == [
                ("Home", "https://help.uat.example.net/", True), ("Settings", "https://help.uat.example.net/settings", True)]
    _clear_sites()


def test_start_scan_on_a_site_uses_the_saved_urls_and_is_admin_only(monkeypatch):
    """The preset pages are rebuilt from the database, so a browser can't swap
    a saved page's URL; a non-admin can't scan a site at all."""
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_queue()
    _clear_sites()
    monkeypatch.setenv("TDI_AXE_EMBEDDED_RUNNER", "0")
    sid = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "a@okta.com")
    forged = [PageRow(name="Home", url="https://169.254.169.254/latest/", public=True, on=True, preset=True)]

    st = _forged(FakeUser(teams=["okta_one"]), project=f"site:{sid}", env="uat")
    st.pages = forged
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    assert "portal Admins" in st.form_error and axe_store.active_job("u@okta.com") is None

    st = _forged(FakeUser(email="boss@okta.com", admin=True), project=f"site:{sid}", env="uat")
    st.pages = forged
    st["_begin"] = lambda *a: AxeState._begin(st, *a)
    asyncio.run(AxeState.event_handlers["start_scan"].fn(st))
    job = axe_store.get_job(st.job_id)
    assert job["project"] == f"site:{sid}" and job["cfg"]["sign_in"] is False
    assert [p["url"] for p in job["cfg"]["pages"]] == ["https://help.uat.example.net/"]   # the saved URL, not the forged one
    _clear_queue()
    _clear_sites()


def test_site_scans_are_admin_only_to_open():
    from tdi_portal.pages.accessibility import _project_label, may_open_scan
    _clear_sites()
    sid = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "a@okta.com")
    scan = {"email": "boss@okta.com", "project": f"site:{sid}"}
    assert may_open_scan("boss@okta.com", True, lambda t: False, scan)
    assert not may_open_scan("member@okta.com", False, lambda t: True, scan)   # a team doesn't open it
    assert _project_label(f"site:{sid}") == "Help Center"
    axe_store.delete_site(sid)
    assert "deleted" in _project_label(f"site:{sid}")                         # history still labelled


def test_saving_a_site_is_admin_only():
    import asyncio
    from tdi_portal.pages.accessibility import AxeState
    _clear_sites()
    form = {"name": "Help Center", "dev": "", "uat": "https://help.uat.example.net", "prod": "",
            "pages": "Home | /\nSettings | /settings"}
    for user, saved in [(FakeUser(teams=["okta_one"]), False), (FakeUser(email="boss@okta.com", admin=True), True)]:
        st = _Stand(project="okta_one", env="uat", form_error="", site_form_error="", site_edit_id=0, site_dialog_open=True)

        async def get_user(u=user):
            return u
        st["_user"] = get_user
        st["_require_admin"] = lambda st=st: AxeState._require_admin(st)
        st["_load_pages"] = lambda u, st=st: AxeState._load_pages(st, u)
        asyncio.run(AxeState.event_handlers["save_site"].fn(st, form))
        assert bool(axe_store.list_sites()) is saved
        if saved:
            assert st.project.startswith("site:") and st.site_dialog_open is False
            assert axe_store.list_sites()[0]["pages"] == [{"name": "Home", "path": "/"}, {"name": "Settings", "path": "/settings"}]
        else:
            assert "Admins" in st.site_form_error
    _clear_sites()


def test_site_scans_stay_out_of_non_admin_lists():
    _clear_queue()
    r = result(page("Home"))
    scan = axe_store.save_scan("boss@okta.com", "site:9", "uat", "x", {}, ax.summarize(r), r, 1)
    job = axe_store.enqueue("boss@okta.com", "site:9", "uat", "x", _cfg(), {})
    ids = lambda rows: {x["id"] for x in rows}  # noqa: E731
    assert scan not in ids(axe_store.history(["okta_one"], "member@okta.com"))
    assert job not in ids(axe_store.activity(["okta_one"], "member@okta.com"))
    assert scan in ids(axe_store.history(None, "admin@okta.com")) and job in ids(axe_store.activity(None, "admin@okta.com"))
    _clear_queue()


# ---- Copilot review on #33 ----

def test_releasing_a_cookie_job_ends_it_instead_of_requeuing_it():
    """claim wipes the cookie value; a release must not hand the unusable
    copy to another runner."""
    _clear_queue()
    plain = axe_store.enqueue("p@okta.com", ax.CUSTOM, "uat", "x", _cfg(), {})
    cfg = {**_cfg(), "cookies": [{"name": "sid", "value": "secret-v", "host": "wiki.corp.example.net"}]}
    cookie = axe_store.enqueue("c@okta.com", ax.CUSTOM, "uat", "x", cfg, {})
    a, b = axe_store.claim("r1"), axe_store.claim("r1")
    assert {a["id"], b["id"]} == {plain, cookie}
    axe_store.release(plain)
    axe_store.release(cookie)
    assert axe_store.get_job(plain)["status"] == "queued"                    # handed back as before
    job = axe_store.get_job(cookie)
    assert job["status"] == "error" and "paste the cookie again" in job["error"]
    assert "secret-v" not in json_dump(job)
    again = axe_store.claim("r2")
    assert again["id"] == plain and axe_store.claim("r2") is None             # the cookie job is never reclaimed
    _clear_queue()


def test_run_forever_releases_a_cookie_job_on_shutdown(monkeypatch):
    """SIGTERM just as a runner claims: the cookie job ends with the retry
    message, the plain job goes back to the queue."""
    import threading
    from tdi_portal import axe_runner
    _clear_queue()
    cfg = {**_cfg(), "cookies": [{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}]}
    j = axe_store.enqueue("c@okta.com", ax.CUSTOM, "uat", "x", cfg, {})
    stop = threading.Event()
    real_claim = axe_store.claim

    def claim_then_stop(name):
        job = real_claim(name)
        stop.set()
        return job
    monkeypatch.setattr(axe_store, "claim", claim_then_stop)
    monkeypatch.setattr(axe_runner, "run_job", lambda job: pytest.fail("must not scan after stop"))
    axe_runner.run_forever(stop, "r")
    assert axe_store.get_job(j)["status"] == "error"
    _clear_queue()


def test_a_client_side_login_redirect_is_caught(monkeypatch):
    """The page loads, then JavaScript sends it to the login a moment later
    (after DOMContentLoaded, during the wait): not scanned as the app."""
    import http.server
    pytest.importorskip("playwright")

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            port = self.server.server_address[1]
            body = (b"<html><body><main><h1>Login</h1></main></body></html>" if self.path == "/login" else
                    f"<html><body><main><h1>App</h1></main><script>setTimeout(() => location.href = "
                    f"'http://localhost:{port}/login', 600)</script></body></html>".encode())
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = _local_site(H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"

    async def allow_all(u, navigation):
        return True
    monkeypatch.setattr(ax, "_hop_allowed", allow_all)
    monkeypatch.setattr(ax, "host_allowed", lambda u: True)
    cfg = {"project": ax.CUSTOM, "env": "uat", "sign_in": False, "standard": "wcag21aa", "best_practice": False,
           "viewport": "desktop", "wait": "5s", "screenshots": False,
           "pages": [{"name": "App", "url": url, "public": True, "action": "", "cookie": True}],
           "cookies": [{"name": "session", "value": "expired", "host": "127.0.0.1"}]}
    try:
        with pytest.raises(ax.ScanError, match="session cookie is missing, expired"):
            ax.run_scan(cfg, ax.ScanProgress(steps=ax.plan_steps(cfg["pages"], False)))
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("Chromium isn't installed")
        raise
    finally:
        srv.shutdown()


def test_switching_project_drops_the_old_pages_cookies():
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    st = _Stand(project=ax.CUSTOM, env="uat", running=False, form_error="", cookie_rows=[],
                pages=[PageRow(name="Wiki", url="https://wiki.corp.example.net/", public=True, preset=False)],
                _cookies=[{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}])

    async def get_user():
        return FakeUser(teams=["okta_one"])
    st["_user"] = get_user
    st["_load_pages"] = lambda u: AxeState._load_pages(st, u)
    for name in ("_custom_hosts", "_fill_cookie_rows", "_prune_cookies"):
        st[name] = (lambda n: (lambda *a: getattr(AxeState, n)(st, *a)))(name)
    asyncio.run(AxeState.event_handlers["set_project"].fn(st, "okta_one"))
    assert st.project == "okta_one" and st._cookies == [] and st.cookie_rows == []


# ---- Copilot second review on #33 ----

@pytest.mark.parametrize("host", sorted(h + "." for h in ax.PROD_HOSTS))
def test_no_cookie_for_a_production_site_with_a_trailing_dot(host):
    """one.atko.ai. is the same host as one.atko.ai."""
    with pytest.raises(ax.ScanError, match="production site"):
        ax.check_cookies([{"name": "s", "value": "v", "host": host}], {host}, "uat")


def test_a_former_admin_loses_their_saved_site_scans():
    """Ran a saved-site scan as an Admin, then lost the role: they can no longer
    open it (tab or /api/axe-report), list it in Recent scans or see it in
    Team activity."""
    from tdi_portal.pages.accessibility import may_open_scan
    _clear_queue()
    r = result(page("Home"))
    scan = axe_store.save_scan("ex@okta.com", "site:7", "uat", "x", {}, ax.summarize(r), r, 1)
    job = axe_store.enqueue("ex@okta.com", "site:7", "uat", "x", _cfg(), {})
    own_custom = axe_store.save_scan("ex@okta.com", ax.CUSTOM, "uat", "x", {}, ax.summarize(r), r, 1)
    row = {"email": "ex@okta.com", "project": "site:7"}
    assert may_open_scan("ex@okta.com", True, lambda t: False, row)          # while an Admin
    assert not may_open_scan("ex@okta.com", False, lambda t: True, row)      # after: not even as the owner
    assert may_open_scan("ex@okta.com", False, lambda t: False,
                         {"email": "ex@okta.com", "project": ax.CUSTOM})      # own custom scans are still theirs
    ids = lambda rows: {x["id"] for x in rows}  # noqa: E731
    hist = ids(axe_store.history([], "ex@okta.com"))
    assert scan not in hist and own_custom in hist
    assert job not in ids(axe_store.activity([], "ex@okta.com"))
    _clear_queue()


def test_a_former_admin_cant_open_the_report_link(monkeypatch):
    r = result(page("Home"))
    scan = axe_store.save_scan("ex@okta.com", "site:7", "uat", "x", {}, ax.summarize(r), r, 1)
    me = {"email": "ex@okta.com", "groups": []}
    assert _axe_report(monkeypatch, scan, me).status_code == 404
    assert _axe_report(monkeypatch, scan, {"email": "ex@okta.com", "groups": ["tdi-devprod-portal-admin"]}).status_code == 200


def test_site_names_are_read_once_per_list(monkeypatch):
    from tdi_portal.pages import accessibility as acc
    _clear_sites()
    sid = axe_store.save_site("Help Center", {"uat": "https://help.uat.example.net"}, [{"name": "Home", "path": "/"}], "a@okta.com")
    calls = {"get": 0, "list": 0}
    real_get, real_list = axe_store.get_site, axe_store.list_sites
    monkeypatch.setattr(axe_store, "get_site", lambda i: calls.__setitem__("get", calls["get"] + 1) or real_get(i))
    monkeypatch.setattr(axe_store, "list_sites", lambda: calls.__setitem__("list", calls["list"] + 1) or real_list())
    rows = [{"project": f"site:{sid}"}] * 100 + [{"project": "site:999"}, {"project": "okta_one"}]
    names = acc._site_names(rows)
    labels = [acc._project_label(r["project"], names) for r in rows]
    assert calls == {"get": 0, "list": 1}
    assert labels[0] == "Help Center" and "deleted" in labels[100] and labels[101] == "Okta One"
    assert acc._site_names([{"project": "okta_one"}]) == {} and calls["list"] == 1   # no sites: no query
    _clear_sites()


def test_saving_or_deleting_a_site_drops_stale_cookies():
    import asyncio
    from tdi_portal.pages.accessibility import AxeState, PageRow
    _clear_sites()
    form = {"name": "Help Center", "dev": "", "uat": "https://help.uat.example.net", "prod": "", "pages": "Home | /"}
    st = _Stand(project=ax.CUSTOM, env="uat", form_error="", site_form_error="", site_edit_id=0, site_dialog_open=True,
                pages=[PageRow(name="Wiki", url="https://wiki.corp.example.net/", public=True, preset=False)],
                _cookies=[{"name": "sid", "value": "v", "host": "wiki.corp.example.net"}], cookie_rows=[])

    async def get_user():
        return FakeUser(email="boss@okta.com", admin=True)
    st["_user"] = get_user
    st["_require_admin"] = lambda: AxeState._require_admin(st)
    st["_load_pages"] = lambda u: AxeState._load_pages(st, u)
    asyncio.run(AxeState.event_handlers["save_site"].fn(st, form))
    assert st.project.startswith("site:") and st._cookies == []
    st._cookies = [{"name": "sid", "value": "v", "host": "help.uat.example.net"}]
    asyncio.run(AxeState.event_handlers["delete_site"].fn(st, axe_store.site_id(st.project)))
    assert st.project == "okta_one" and st._cookies == []
    _clear_sites()
