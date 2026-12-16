"""Accessibility tab: run an axe-core scan from the portal and read the results.

Ad hoc only. Someone picks a project (its standard pages load, the same ones
the CI suite scans) or adds URLs, starts a scan, follows it live, then reads
the findings by rule or by page and downloads the report (HTML in the CI
report's layout, CSV, or raw axe JSON). Every scan is saved (axe_store.py), so
reports can be downloaded again and the next scan is compared with the last.

The scan itself runs on an axe runner (axe_runner.py), its own ECS service
with headless Chromium, never in the portal's container. start_scan checks
the request, queues it (axe_store.enqueue) and follows the job row every
0.8 s; a page reload picks the same job up again. Locally the portal runs one
runner on a thread (TDI_AXE_EMBEDDED_RUNNER).

Access, all checked on the server:
  * Running a scan needs the Run accessibility scans permission (an Admin
    grants it on the Access tab; Admins hold it). Anyone signed in can still
    read the scans they may see and download their reports.
  * With it, any page on an allowed host can be scanned signed out.
  * Signing in as a project's test user needs membership of the team that owns
    the project (UserState.can_see_team), as do that project's saved scans.
    Admins see every scan.
  * One queued or running scan per person. How many run at once is the
    number of runners; the rest wait in the queue, in order.
"""

import asyncio
import dataclasses
import logging
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl

import reflex as rx
from reflex_base.vars.base import Var

from tdi_portal import axe_runner as ax_runner
from tdi_portal import axe_scan as ax
from tdi_portal import axe_store
from tdi_portal.auth import UserState
from tdi_portal.nav import scroll_to_fragment
from tdi_portal.pages.dashboard import MUTED, PANEL
from tdi_portal.roles import Permission, team_for_project
from tdi_portal.ui import GRAD_TEXT, HERO, HERO_BADGE, page_loader, scale_vars, two_columns, wide_page

log = logging.getLogger(__name__)

POLL_S = 0.8

PROJECT_OPTIONS = [(k, v["label"]) for k, v in ax.PROJECTS.items()] + [(ax.CUSTOM, "Custom URLs")]
IMPACT_COLOR = {"critical": "red", "serious": "orange", "moderate": "amber", "minor": "blue"}
IMPACT_FILTERS = [("all", "All")] + [(k, k.title()) for k in ax.IMPACTS]
DOWNLOADS = {"html": ("text/html", "html"), "csv": ("text/csv", "csv"), "json": ("application/json", "json")}
TREND_SCANS = 8
HISTORY_PAGE = 12  # rows in Recent scans; "Show more" adds this many again


@dataclasses.dataclass
class PageRow:
    name: str = ""
    url: str = ""
    public: bool = False
    action: str = ""
    on: bool = True
    preset: bool = True


@dataclasses.dataclass
class Step:
    label: str = ""
    state: str = "pending"
    note: str = ""


@dataclasses.dataclass
class NodeRow:
    page: str = ""
    target: str = ""
    html: str = ""
    summary: str = ""
    new: bool = False


@dataclasses.dataclass
class RuleRow:
    id: str = ""
    impact: str = "minor"
    color: str = "blue"
    description: str = ""
    help: str = ""
    help_url: str = ""
    wcag: str = ""
    count: int = 0
    pages: str = ""
    fixes: list[str] = dataclasses.field(default_factory=list)
    nodes: list[NodeRow] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class PageResult:
    name: str = ""
    url: str = ""
    violations: int = 0
    elements: int = 0
    worst: str = ""
    passed: int = 0
    review: int = 0
    error: str = ""


@dataclasses.dataclass
class Check:
    id: str = ""
    description: str = ""
    help_url: str = ""
    pages: str = ""


@dataclasses.dataclass
class Segment:
    impact: str = ""
    color: str = "gray"
    count: int = 0
    width: str = "0%"


@dataclasses.dataclass
class HistoryRow:
    id: int = 0
    title: str = ""
    env: str = ""
    when: str = ""
    by: str = ""
    violations: int = 0
    failed_pages: int = 0
    selected: bool = False


@dataclasses.dataclass
class ActivityRow:
    """One scan attempt, for Team activity: who ran what, where, and how it went."""
    id: int = 0
    who: str = ""
    title: str = ""          # project label
    env: str = ""
    status: str = ""         # done / error / cancelled / queued / running
    status_label: str = ""
    color: str = "gray"
    detail: str = ""         # pages, standard, sign-in, cookie names, duration
    outcome: str = ""        # "3 violations", the error, "waiting for a runner"
    when: str = ""
    when_full: str = ""
    scan_id: int = 0
    can_open: bool = False


ACTIVITY_STATUS = {"done": ("Scanned", "green"), "error": ("Failed", "red"), "cancelled": ("Cancelled", "gray"),
                   "queued": ("Queued", "amber"), "running": ("Running", "blue")}


@dataclasses.dataclass
class TrendBar:
    id: int = 0
    label: str = ""          # "Oct 22"
    time: str = ""           # "13:10"
    violations: int = 0
    elements: int = 0
    height: str = "0%"
    current: bool = False
    zero: bool = False       # nothing failing: drawn as a green baseline, not a bar


def _when(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%b %d, %H:%M UTC")


def _ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if s < 86400:
        return f"{int(s // 3600)} h ago"
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%b %d")


def _project_label(key: str, site_names: dict[str, str] | None = None) -> str:
    """A project's label. For a list of rows, pass site_names (from
    _site_names(), read once) so saved sites aren't looked up row by row."""
    if key in ax.PROJECTS:
        return ax.PROJECTS[key]["label"]
    sid = axe_store.site_id(key)
    if sid is not None:
        if site_names is None:
            site = axe_store.get_site(sid)
            return site["name"] if site else f"Saved site #{sid} (deleted)"
        return site_names.get(key) or f"Saved site #{sid} (deleted)"
    return "Custom URLs"


def _site_names(rows: list[dict]) -> dict[str, str]:
    """Saved-site names for these rows, in one query (none if no row is a site)."""
    if not any(axe_store.site_id(r["project"]) is not None for r in rows):
        return {}
    return {s["key"]: s["name"] for s in axe_store.list_sites()}


def parse_scan_id(raw: str) -> int | None:
    """Accept only positive ASCII IDs that fit the database's signed integer."""
    if not isinstance(raw, str) or not 1 <= len(raw) <= 19 or not raw.isascii() or not raw.isdigit():
        return None
    value = int(raw)
    return value if 0 < value <= 2**63 - 1 else None


def report_meta(scan: dict) -> dict:
    return {"title": _project_label(scan["project"]), "env": scan["env"], "when": _when(scan["started_at"]),
            "by": scan["email"], "standard": scan["standard"]}


def may_open_scan(email: str, is_admin: bool, can_see_team, scan: dict) -> bool:
    """Who may open a saved scan: the person who ran it, Admins, and, for a
    project's scan, that project's team. Custom-URL scans stay with whoever ran
    them. Shared by the tab and the /api/axe-report route."""
    if not email:
        return False
    if is_admin:
        return True
    # Saved sites are Admin-only, so their scans are too: checked before the
    # owner rule, so someone who ran one as an Admin loses it with the role.
    if axe_store.site_id(scan["project"]) is not None:
        return False
    if scan["email"] == email.lower():
        return True
    return scan["project"] in ax.PROJECTS and can_see_team(team_for_project(scan["project"]))


def _own_host(url: str, base: str) -> bool:
    from urllib.parse import urlparse

    if not base:
        return False
    try:
        target, origin = urlparse(url), urlparse(base)
        target_port = 443 if target.port is None else target.port
        origin_port = 443 if origin.port is None else origin.port
    except ValueError:
        return False
    return target.hostname == origin.hostname and target_port == origin_port


def _activity(r: dict, can_open: bool, site_names: dict[str, str] | None = None) -> ActivityRow:
    label, color = ACTIVITY_STATUS.get(r["status"], (r["status"].title(), "gray"))
    pages = r["pages"]
    page_text = pages[0] if len(pages) == 1 else f"{len(pages)} pages" if pages else "no pages"
    if pages and r["project"] == ax.CUSTOM:  # custom pages: say where, not just how many
        from urllib.parse import urlparse
        hosts = sorted({(urlparse(u).hostname or "") for u in r["urls"]} - {""})
        page_text += " on " + ", ".join(hosts[:2]) + ("…" if len(hosts) > 2 else "")
    bits = [page_text, r["standard"]]
    if r["sign_in"]:
        bits.append("signed in as the test user")
    if r["cookies"]:
        bits.append("session cookie " + ", ".join(c["name"] for c in r["cookies"]))
    if r["duration_s"]:
        bits.append(f"{r['duration_s']} s")
    if r["status"] == "done":
        n = r["violations"] or 0
        outcome = f"{n} violation{'s' if n != 1 else ''}" + (f" · {r['failed_pages']} page(s) not scanned"
                                                               if r["failed_pages"] else "")
    elif r["status"] == "error":
        outcome = r["error"] or "The scan didn't finish."
    elif r["status"] == "queued":
        outcome = "waiting for a runner"
    elif r["status"] == "running":
        outcome = "scanning now"
    else:
        outcome = ""
    return ActivityRow(id=r["id"], who=r["email"], title=_project_label(r["project"], site_names), env=r["env"],
                       status=r["status"], status_label=label, color=color, detail=" · ".join(b for b in bits if b),
                       outcome=outcome[:300], when=_ago(r["queued_at"]), when_full=_when(r["queued_at"]),
                       scan_id=r["scan_id"], can_open=can_open and bool(r["scan_id"]))


def _pages_text(pages: dict[str, int]) -> str:
    return " · ".join(f"{name} ({n})" for name, n in pages.items())


class AxeState(rx.State):
    # ---- the form ----
    project: str = "okta_one"
    env: str = "uat"
    pages: list[PageRow] = []
    sign_in: bool = True
    standard: str = ax.DEFAULT_STANDARD
    viewport: str = "desktop"
    wait: str = "idle2"
    best_practice: bool = True
    screenshots: bool = True
    compare: bool = True
    form_error: str = ""
    # Signed-in scans of the selected project are allowed (team membership).
    may_sign_in: bool = False
    # Session cookies pasted for custom pages behind a login. Backend-only
    # (leading underscore): the value is never sent back to the browser; the
    # page only sees name + host (cookie_rows).
    _cookies: list[dict] = []
    cookie_rows: list[dict[str, str]] = []
    cookies_open: bool = False
    # "This is a dedicated, low-privilege test account" for pasted cookies.
    # Required, checked on the server, and saved with the scan.
    cookie_ack: bool = False
    # Run accessibility scans permission: without it the tab is read-only.
    may_scan: bool = False

    # ---- a scan in progress ----
    running: bool = False
    cancelling: bool = False
    steps: list[Step] = []
    log_lines: list[str] = []
    elapsed: str = ""
    scan_title: str = ""
    job_id: int = 0
    queued_ahead: int = -1  # scans ahead in the queue; -1 once a runner has it

    # ---- the scan shown ----
    scan_id: int = 0
    scan_notice: str = ""
    requested_report_link: str = ""
    title: str = ""
    meta_line: str = ""
    standard_shown: str = ""
    error: str = ""
    totals: dict[str, int] = {}
    impact_note: str = ""
    rules_note: str = ""
    passed_note: str = ""
    review_note: str = ""
    wcag_note: str = ""
    segments: list[Segment] = []
    has_compare: bool = False
    diff: dict[str, int] = {}
    diff_since: str = ""
    view: str = "rule"
    impact_filter: str = "all"
    query: str = ""
    rules: list[RuleRow] = []
    page_results: list[PageResult] = []
    review: list[Check] = []
    passed: list[Check] = []
    preview_open: bool = False
    preview_html: str = ""
    trend: list[TrendBar] = []
    trend_title: str = ""
    trend_note: str = ""      # "−2 vs the scan before" / "no change" / "first scan"
    trend_color: str = "gray"
    trend_peak: int = 0

    # ---- Admin-saved sites in the project dropdown ----
    project_options: list[list[str]] = [list(o) for o in PROJECT_OPTIONS]
    sites: list[dict[str, str]] = []          # for the manage dialog: id, name, envs, pages
    site_dialog_open: bool = False
    site_edit_id: int = 0                     # 0 = new
    site_form_error: str = ""
    _site_cache: list[dict] = []              # backend-only: the saved sites, for the dialog prefill

    # ---- team activity ----
    activity: list[ActivityRow] = []
    activity_scope: str = "team"   # "team", or "all" (admins: the audit log)
    is_admin_view: bool = False

    # ---- history and the hero ----
    history: list[HistoryRow] = []
    history_filter: str = "all"
    history_limit: int = HISTORY_PAGE
    history_more: bool = False
    loaded: bool = False
    hero: list[dict[str, str]] = []

    # Backend only: the whole rule list, before the filters.
    _all_rules: list[dict] = []
    _history: list[dict] = []

    # ---- access ----

    async def _user(self) -> UserState:
        user = await self.get_state(UserState)
        user.refresh_grants()
        return user

    @staticmethod
    def _visible_projects(user: UserState) -> list[str] | None:
        """None for admins (every project); otherwise the projects of the user's teams."""
        if user.is_admin:
            return None
        return [p for p in ax.PROJECTS if user.can_see_team(team_for_project(p))]

    @staticmethod
    def _may_open(user: UserState, scan: dict) -> bool:
        return may_open_scan(user._email, user.is_admin, user.can_see_team, scan)

    # ---- loading ----

    @rx.event
    async def load_if_needed(self):
        user = await self._user()
        # Read the current URL after awaiting auth, not a stale entry URL.
        if self.router.url.path.rstrip("/") != "/accessibility":
            return
        if not self.loaded:
            self._load_pages(user)
            self.loaded = True
        else:
            project = self.project
            self._load_project_options(user)
            if self.project != project:  # a saved site was deleted or access was revoked
                self._load_pages(user)
                self._prune_cookies()
            else:
                self._refresh_form_access(user)
                if not self.may_sign_in:
                    self.sign_in = False
                    self.pages = [dataclasses.replace(p, on=p.on and p.public) for p in self.pages]
        self._load_history(user)
        # Explicit selections, including bad links, never fall back to another
        # result or automatically resume a job from another session.
        if self._select_route_scan(user):
            if self.running:
                yield AxeState.follow_job
            return
        if self.scan_id:
            scan = axe_store.get_scan(self.scan_id)
            if scan is None or not self._may_open(user, scan):
                self._clear_scan()
            else:
                self._show(scan, user)  # recheck comparison access as well
        if self.running:
            # Navigation can cancel an on_load child monitor, not the worker job.
            yield AxeState.follow_job
            return
        job = axe_store.active_job(user._email) if user._email else None
        if job is not None:
            self._begin(job["id"], job["project"], job["env"], job["progress"].get("steps", []))
            self._sync(job)
            if ax_runner.embedded_enabled():
                ax_runner.start_embedded()
            yield AxeState.follow_job
            return
        if not self.scan_id and self._history:
            scan = axe_store.get_scan(self._history[0]["id"])
            if scan and self._may_open(user, scan):
                self._show(scan, user)

    def _select_route_scan(self, user: UserState) -> bool:
        """Handle an explicit selection; False means the URL has no scan key."""
        self.scan_notice, self.requested_report_link = "", ""
        # Reflex's query_parameters drops blank values; ?scan= is still explicit.
        params = dict(parse_qsl(self.router.url.query, keep_blank_values=True))
        if "scan" not in params:
            return False
        scan_id = parse_scan_id(params["scan"])
        if scan_id is None:
            self._clear_scan()
            self.scan_notice = "That scan link is invalid. Choose a scan from Recent scans."
            return True
        scan = axe_store.get_scan(scan_id)
        if scan is None or not self._may_open(user, scan):
            self._clear_scan()
            self.scan_notice = "That scan doesn't exist or isn't shared with you."
            return True
        if self.running:
            if self.scan_id:
                current = axe_store.get_scan(self.scan_id)
                if current and self._may_open(user, current):
                    self._show(current, user)
                else:
                    self._clear_scan()
            self.scan_notice = "A scan is still running in this session. The requested scan will open when it finishes; " \
                "you can open its standalone report now."
            self.requested_report_link = f"/reports/axescan_{scan_id}.html"
        else:
            self._show(scan, user)
        return True

    def _clear_scan(self) -> None:
        """Do not leave a different or newly forbidden result behind a bad link."""
        self.scan_id = 0
        self.title = self.meta_line = self.standard_shown = self.error = ""
        self.impact_note = self.rules_note = self.passed_note = self.review_note = self.wcag_note = ""
        self.totals, self.diff = {}, {}
        self.segments, self.rules, self._all_rules, self.page_results, self.review, self.passed = [], [], [], [], [], []
        self.has_compare, self.diff_since = False, ""
        self.preview_open, self.preview_html = False, ""
        self.trend, self.trend_title, self.trend_note, self.trend_color, self.trend_peak = [], "", "", "gray", 0
        self.history = [dataclasses.replace(h, selected=False) for h in self.history]

    def _load_project_options(self, user: UserState) -> list[dict]:
        """Built-in projects + Custom URLs for everyone; Admins also get the
        saved sites. Returns the sites (Admins) for reuse."""
        sites = axe_store.list_sites() if user.is_admin else []
        self.project_options = [list(o) for o in PROJECT_OPTIONS[:-1]] + \
            [[s["key"], s["name"]] for s in sites] + [list(PROJECT_OPTIONS[-1])]
        self.sites = [{"id": str(s["id"]), "name": s["name"], "envs": ", ".join(e for e in ax.ENVS if s["bases"].get(e)),
                       "pages": str(len(s["pages"]))} for s in sites]
        if axe_store.site_id(self.project) is not None and self.project not in {s["key"] for s in sites}:
            self.project = "okta_one"   # deleted, or not an Admin any more
        return sites

    def _refresh_form_access(self, user: UserState) -> None:
        self.may_scan = user.can(Permission.RUN_AXE_SCAN)
        self.may_sign_in = self.may_scan and self.project in ax.PROJECTS and (self.project, self.env) not in ax.NO_SIGN_IN \
            and user.can_see_team(team_for_project(self.project))

    def _load_pages(self, user: UserState) -> None:
        self._load_project_options(user)
        self._refresh_form_access(user)
        self.sign_in = self.may_sign_in
        sid = axe_store.site_id(self.project)
        site = axe_store.get_site(sid) if sid is not None and user.is_admin else None
        presets = ax.site_pages(site, self.env) if site else ax.preset_pages(self.project, self.env)
        self.pages = [PageRow(name=p["name"], url=p["url"], public=p["public"], action=p["action"]) for p in presets]
        # Without sign-in, signed-in pages would only show the login redirect.
        if not self.may_sign_in:
            self.pages = [dataclasses.replace(p, on=p.public) for p in self.pages]
        self.form_error = ""

    def _load_history(self, user: UserState) -> None:
        if not user._email:
            self._history, self.history, self.hero = [], [], []
            return
        self._history = axe_store.history(self._visible_projects(user), user._email)
        self._fill_history(user)
        self._fill_hero()

    def _fill_history(self, user: UserState) -> None:
        # The filter goes into the query, so older matching scans aren't cut
        # off by newer ones that don't match. One extra row says there's more.
        f = self.history_filter
        rows = axe_store.history(self._visible_projects(user), user._email, self.history_limit + 1,
                                 project=f if f not in ("all", "mine") else None,
                                 by=user._email if f == "mine" else None)
        self.history_more = len(rows) > self.history_limit
        names = _site_names(rows)
        self.history = [HistoryRow(id=r["id"], title=_project_label(r["project"], names), env=r["env"], when=_ago(r["started_at"]),
                                   by=r["email"].split("@")[0], violations=r["summary"].get("violations", 0),
                                   failed_pages=r["summary"].get("failed_pages", 0), selected=r["id"] == self.scan_id)
                        for r in rows[:self.history_limit]]

    def _fill_hero(self) -> None:
        month = [r for r in self._history if r["started_at"] > time.time() - 30 * 86400]
        latest = self._history[0] if self._history else None
        same = [r for r in self._history if latest and r["project"] == latest["project"] and r["env"] == latest["env"]]
        delta = ""
        if len(same) > 1:
            d = same[0]["summary"].get("violations", 0) - same[1]["summary"].get("violations", 0)
            delta = "no change" if d == 0 else f"{d:+d}"
        self.hero = [
            {"icon": "scan-search", "color": "teal", "value": str(len(month)), "label": "scans · last 30 days"},
            {"icon": "triangle-alert", "color": "orange",
             "value": str(latest["summary"].get("violations", 0)) if latest else "—",
             "label": f"violations · latest {_project_label(latest['project'])} scan" if latest else "violations · no scans yet"},
            {"icon": "git-compare", "color": "green", "value": delta or "—", "label": "vs the scan before it"},
            {"icon": "badge-check", "color": "blue", "value": ax.STANDARDS[ax.DEFAULT_STANDARD][0], "label": "default standard"},
        ]

    # ---- form events ----

    # ---- saved sites (Admin only) ----

    @rx.var
    def site_form(self) -> dict[str, str]:
        """Prefill for the site dialog: the site being edited, or blanks."""
        site = next((s for s in self._site_cache if s["id"] == self.site_edit_id), None) if self.site_edit_id else None
        out = {"name": site["name"] if site else ""}
        for env in ax.ENVS:
            out[env] = site["bases"].get(env, "") if site else ""
        out["pages"] = "\n".join(f"{p['name']} | {p['path']}" for p in site["pages"]) if site else "Home | /"
        return out

    async def _require_admin(self) -> UserState | None:
        user = await self._user()
        return user if user.is_admin else None

    @rx.event
    async def open_site_dialog(self, site_id: int = 0):
        user = await self._require_admin()
        if user is None:
            return rx.toast.error("Saved sites are for portal Admins.")
        self._site_cache = axe_store.list_sites()
        self.site_edit_id = int(site_id or 0)
        self.site_form_error = ""
        self.site_dialog_open = True

    @rx.event
    def set_site_dialog_open(self, value: bool):
        if not value:
            self.site_dialog_open, self.site_form_error = False, ""

    @rx.event
    def close_site_dialog(self):
        self.site_dialog_open = False
        self.site_form_error = ""

    @rx.event
    async def save_site(self, form: dict):
        user = await self._require_admin()
        if user is None:
            self.site_form_error = "Saved sites are for portal Admins."
            return
        pages = []
        for line in str(form.get("pages", "")).splitlines():
            if not line.strip():
                continue
            name, _, path = line.partition("|")
            if not _:
                name, path = "", name
            pages.append({"name": name.strip(), "path": path.strip()})
        try:
            name, bases, pages = ax.check_site(str(form.get("name", "")), {e: form.get(e, "") for e in ax.ENVS}, pages)
            sid = axe_store.save_site(name, bases, pages, user._email, self.site_edit_id or None)
        except (ax.ScanError, ValueError) as e:
            self.site_form_error = str(e)
            return
        self.site_dialog_open = False
        self.project = axe_store.site_key(sid)
        self._load_pages(user)
        self._prune_cookies()  # the added pages were replaced by the site's
        return rx.toast.success(f"Saved {name}. It's in the Project list (Admins only).")

    @rx.event
    async def delete_site(self, site_id: int):
        user = await self._require_admin()
        if user is None:
            return rx.toast.error("Saved sites are for portal Admins.")
        site = axe_store.get_site(int(site_id))
        axe_store.delete_site(int(site_id))
        if self.project == axe_store.site_key(int(site_id)):
            self.project = "okta_one"
        self._site_cache = axe_store.list_sites()
        if self.site_edit_id == int(site_id):
            self.site_edit_id = 0
        self._load_pages(user)
        self._prune_cookies()
        return rx.toast.info(f"Removed {site['name'] if site else 'the site'} from the list. Its past scans stay in history.")

    @rx.event
    async def set_project(self, value: str):
        if self.running:
            return
        user = await self._user()
        allowed = {k for k, _ in PROJECT_OPTIONS}
        if user.is_admin:  # saved sites: Admins only, checked here too
            allowed |= {s["key"] for s in axe_store.list_sites()}
        if value not in allowed:
            return
        self.project = value
        self._load_pages(user)
        # The added pages went with the old project, so their cookies go too;
        # left behind, they'd block the next scan with no way to remove them.
        # (set_env keeps the added pages, and so their cookies.)
        self._prune_cookies()

    @rx.event
    async def set_env(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value not in ax.ENVS or self.running:
            return
        self.env = value
        added = [p for p in self.pages if not p.preset]
        self._load_pages(await self._user())
        # Whether an added URL needs sign-in depends on the environment: it's on
        # the project's own host only if that's the new environment's host.
        base = ax.base_url(self.project, self.env)
        added = [dataclasses.replace(p, public=not _own_host(p.url, base)) for p in added]
        self.pages = self.pages + [dataclasses.replace(p, on=p.on and (p.public or self.sign_in)) for p in added]
        if self.env not in ax.SIGN_IN_ENVS and self._cookies:  # prod: public pages only
            self._cookies = []
            self._fill_cookie_rows()
            return rx.toast.info("Session cookies were removed: prod scans run on public pages only.")

    @rx.event
    def toggle_page(self, index: int):
        if 0 <= index < len(self.pages):
            p = self.pages[index]
            if not p.public and not self.sign_in and not p.on:
                self.form_error = f"{p.name} needs sign-in; turn on \"Sign in before scanning\" first." if self.may_sign_in \
                    else f"{p.name} needs sign-in, which isn't available to you here."
                return
            self.pages = [dataclasses.replace(x, on=not x.on) if i == index else x for i, x in enumerate(self.pages)]
            self.form_error = ""

    @rx.event
    def remove_page(self, index: int):
        self.pages = [p for i, p in enumerate(self.pages) if i != index]
        self._prune_cookies()

    # ---- session cookies for custom pages ----

    def _custom_hosts(self) -> set[str]:
        from urllib.parse import urlparse
        return {(urlparse(p.url).hostname or "").lower() for p in self.pages if not p.preset}

    def _prune_cookies(self) -> None:
        hosts = self._custom_hosts()
        self._cookies = [c for c in self._cookies if c["host"] in hosts]
        self._fill_cookie_rows()

    def _fill_cookie_rows(self) -> None:
        self.cookie_rows = [{"name": c["name"], "host": c["host"], "chars": str(len(c["value"]))} for c in self._cookies]

    @rx.event
    def toggle_cookies(self):
        self.cookies_open = not self.cookies_open

    @rx.event
    def set_cookie_ack(self, value: bool):
        self.cookie_ack = bool(value)
        if not self.cookie_ack:  # withdrawn: drop what was added under it
            self._cookies = []
            self._fill_cookie_rows()

    @rx.event
    def add_cookie(self, form: dict):
        """From the form's own fields (see add_page). The value field is a
        password input and is cleared straight away."""
        hosts = self._custom_hosts()
        host = str(form.get("host", "")).strip().lower() or (next(iter(hosts)) if len(hosts) == 1 else "")
        if not self.cookie_ack:
            self.form_error = "Confirm the cookie is from a dedicated test account first. " + ax.TEST_ACCOUNT_WARNING
            return rx.set_value("ax-cookie-value", "")
        try:
            new = ax.check_cookies([{"name": form.get("name", ""), "value": form.get("value", ""), "host": host}],
                                   hosts, self.env)[0]
            kept = [c for c in self._cookies if (c["name"], c["host"]) != (new["name"], new["host"])]
            self._cookies = ax.check_cookies(kept + [new], hosts, self.env)
        except ax.ScanError as e:
            self.form_error = str(e)
            return rx.set_value("ax-cookie-value", "")
        self.form_error = ""
        self._fill_cookie_rows()
        return [rx.set_value("ax-cookie-name", ""), rx.set_value("ax-cookie-value", "")]

    @rx.event
    def remove_cookie(self, index: int):
        self._cookies = [c for i, c in enumerate(self._cookies) if i != index]
        self._fill_cookie_rows()

    @rx.var
    def cookie_hosts_str(self) -> str:
        """"|host|host|" for the page rows' badge (a plain string match)."""
        return "|" + "|".join(r["host"] for r in self.cookie_rows) + "|"

    @rx.var
    def cookies_allowed(self) -> bool:
        return self.env in ax.SIGN_IN_ENVS

    @rx.var
    def custom_hosts(self) -> list[str]:
        from urllib.parse import urlparse
        return sorted({(urlparse(p.url).hostname or "").lower() for p in self.pages if not p.preset})

    @rx.event
    def add_page(self, form: dict):
        # From the form's own fields, so a click right after typing can't race
        # an input's debounced on_change.
        new_name, new_url = str(form.get("name", ""))[:60], str(form.get("url", ""))[:2000]
        try:
            url = ax.check_url(new_url)
        except ax.ScanError as e:
            self.form_error = str(e)
            return
        if len(self.pages) >= ax.MAX_PAGES:
            self.form_error = f"A scan can have up to {ax.MAX_PAGES} pages."
            return
        name = new_name.strip() or (url.split("://", 1)[1].split("?")[0].rstrip("/") or url)
        if any(p.name == name for p in self.pages):
            self.form_error = f"There's already a page called {name}."
            return
        # A custom URL is scanned signed in only if it's on the project's own host.
        self.pages = self.pages + [PageRow(name=name, url=url, public=not _own_host(url, ax.base_url(self.project, self.env)),
                                           preset=False)]
        self.form_error = ""
        return [rx.set_value("ax-new-name", ""), rx.set_value("ax-new-url", "")]

    @rx.event
    def set_sign_in(self, value: bool):
        if value and not self.may_sign_in:
            return
        self.sign_in = value
        if not value:
            self.pages = [dataclasses.replace(p, on=p.on and p.public) for p in self.pages]
        else:
            self.pages = [dataclasses.replace(p, on=True) if p.preset else p for p in self.pages]

    @rx.event
    def set_standard(self, value: str):
        if value in ax.STANDARDS:
            self.standard = value

    @rx.event
    def set_viewport(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in ax.VIEWPORTS:
            self.viewport = value

    @rx.event
    def set_wait(self, value: str):
        if value in ax.WAITS:
            self.wait = value

    @rx.event
    def set_best_practice(self, value: bool):
        self.best_practice = bool(value)

    @rx.event
    def set_screenshots(self, value: bool):
        self.screenshots = bool(value)

    @rx.event
    def set_compare(self, value: bool):
        self.compare = bool(value)

    @rx.var
    def chosen(self) -> int:
        return sum(1 for p in self.pages if p.on)

    @rx.var
    def estimate(self) -> str:
        n = sum(1 for p in self.pages if p.on)
        secs = 6 + n * 7 + (15 if self.sign_in and any(p.on and not p.public for p in self.pages) else 0) \
            + sum(12 for p in self.pages if p.on and p.action == "chat")
        return f"about {secs} s for {n} page{'s' if n != 1 else ''}"

    @rx.var
    def sign_in_note(self) -> str:
        if self.project == ax.CUSTOM:
            return "Custom URLs are scanned signed out. Pick a project to scan its pages as the test user."
        if (self.project, self.env) in ax.NO_SIGN_IN:
            return f"Prod is public pages only: signed-in scans use the test user in dev and uat, never against " \
                   f"{_project_label(self.project)} prod."
        if not self.may_sign_in:
            return f"Signing in as the {_project_label(self.project)} test user is for the " \
                   f"{team_for_project(self.project).label} team. You can still scan its public pages."
        return f"Signs in once as the {_project_label(self.project)} test user ({self.env}), from Secrets Manager, " \
               "and reuses the session for every page. The password never reaches your browser or the report."

    # ---- running a scan ----

    @rx.event(background=True)
    async def start_scan(self):
        async with self:
            if self.running:
                return
            started_from = self.router.url
            user = await self._user()
            email = user._email
            if not email:
                self.form_error = "Sign in to the portal to run a scan."
                return
            # Re-read from the database: an Admin may have removed it meanwhile.
            if not user.can(Permission.RUN_AXE_SCAN):
                self.may_scan = False
                self.form_error = "Running accessibility scans needs the Run accessibility scans permission. " \
                    "Ask a portal Admin to grant it on the Access tab."
                return
            chosen = [p for p in self.pages if p.on]
            if not chosen:
                self.form_error = "Pick at least one page."
                return
            # A saved site: Admins only, and its preset pages come from the
            # database, not from what the browser holds.
            sid = axe_store.site_id(self.project)
            if sid is not None:
                site = axe_store.get_site(sid) if user.is_admin else None
                if site is None:
                    self.form_error = "Saved sites are for portal Admins." if not user.is_admin else \
                        "That saved site no longer exists. Pick another project."
                    return
                saved = {p["name"]: p["url"] for p in ax.site_pages(site, self.env)}
                chosen = [dataclasses.replace(p, url=saved[p.name], public=True) if p.preset and p.name in saved else p
                          for p in chosen if not p.preset or p.name in saved]
                if not chosen:
                    self.form_error = f"{site['name']} has no {self.env} URL. Pick another environment."
                    return
            if len(chosen) > ax.MAX_PAGES:
                self.form_error = f"A scan can have up to {ax.MAX_PAGES} pages."
                return
            base = ax.base_url(self.project, self.env)
            try:
                # Added URLs: worked out again against this environment's host.
                pages = [{"name": p.name, "url": ax.check_url(p.url),
                          "public": p.public if p.preset else not _own_host(p.url, base),
                          "action": p.action if p.action in ax.ACTIONS else ""} for p in chosen]
            except ax.ScanError as e:
                self.form_error = str(e)
                return
            if self._cookies and not self.cookie_ack:
                self.form_error = "Confirm the session cookie is from a dedicated test account. " + ax.TEST_ACCOUNT_WARNING
                return
            try:
                cookies = ax.check_cookies(self._cookies, self._custom_hosts(), self.env)
            except ax.ScanError as e:
                self.form_error = str(e)
                return
            cookie_hosts = {c["host"] for c in cookies}
            for pg, row in zip(pages, chosen):
                from urllib.parse import urlparse as _up
                pg["cookie"] = not row.preset and (_up(pg["url"]).hostname or "").lower() in cookie_hosts
            # Re-checked here: the switch is only a hint.
            sign_in = self.sign_in and self.project in ax.PROJECTS and (self.project, self.env) not in ax.NO_SIGN_IN \
                and user.can_see_team(team_for_project(self.project))
            if not sign_in and any(not p["public"] for p in pages):
                self.form_error = "Some pages need sign-in, which isn't available to you here. Untick them to go on."
                return
            cfg = {"project": self.project, "env": self.env, "pages": pages, "sign_in": sign_in,
                   "standard": self.standard, "best_practice": self.best_practice, "viewport": self.viewport,
                   "wait": self.wait, "screenshots": self.screenshots, "cookies": cookies,
                   "test_account_confirmed": bool(cookies) and self.cookie_ack}
            standard = ax.standard_label(self.standard, self.best_practice)
            steps = ax.plan_steps(pages, sign_in)
            try:
                job_id = axe_store.enqueue(email, self.project, self.env, standard, cfg, {"steps": steps, "log": []})
            except axe_store.QueueFull as e:
                self.form_error = str(e)
                return
            except Exception as e:  # database down
                log.exception("couldn't queue the accessibility scan")
                self.form_error = f"Couldn't start the scan ({type(e).__name__}). Try again in a moment."
                return
            self._begin(job_id, self.project, self.env, steps)
            events = []
            # A newly accepted scan supersedes the old saved-scan link, but
            # never pull someone back if they navigated while auth was loading.
            if self.router.url == started_from and started_from.path.rstrip("/") == "/accessibility" \
                    and "scan" in dict(parse_qsl(started_from.query, keep_blank_values=True)):
                self.scan_notice, self.requested_report_link = "", ""
                events.append(rx.redirect("/accessibility#axe-run"))
        if ax_runner.embedded_enabled():
            ax_runner.start_embedded()
        return events + [AxeState.follow_job, AxeState.refresh_activity]

    def _begin(self, job_id: int, project: str, env: str, steps: list[dict]) -> None:
        self.job_id, self.queued_ahead = job_id, -1
        self.running, self.cancelling, self.form_error = True, False, ""
        self.scan_title = f"{_project_label(project)} · {env}"
        self.steps, self.log_lines, self.elapsed = [Step(**x) for x in steps], [], "0:00"

    @rx.event(background=True, supersedes=True)
    async def follow_job(self):
        """Follow the job; a newer visit replaces any previous monitor."""
        async with self:
            job_id = self.job_id
        if not job_id:
            return
        loop = asyncio.get_running_loop()
        while True:
            try:
                job = await loop.run_in_executor(None, axe_store.get_job, job_id)
                ahead = await loop.run_in_executor(None, axe_store.queue_position, job_id) \
                    if job and job["status"] == "queued" else -1
            except Exception:  # the database blinked; try again
                log.exception("couldn't read accessibility job %s", job_id)
                await asyncio.sleep(POLL_S * 3)
                continue
            async with self:
                if self.job_id != job_id:  # another tab / a newer scan took over
                    return
                if job is None:
                    job = {"status": "error", "error": "The scan is no longer in the queue. Start it again.", "scan_id": 0}
                self._sync(job, ahead)
                if job["status"] not in axe_store.ACTIVE:
                    break
            await asyncio.sleep(POLL_S)

        scan = None
        if job["status"] == "done":
            try:
                scan = await loop.run_in_executor(None, axe_store.get_scan, job["scan_id"])
            except Exception:
                log.exception("couldn't load accessibility scan %s", job["scan_id"])
        async with self:
            if self.job_id != job_id:
                return
            # Keep the job resumable if navigation cancels this final auth read.
            user = await self._user()
            self.running, self.cancelling, self.job_id, self.queued_ahead = False, False, 0, -1
            # The URL may have changed while the job/result was fetched. Never
            # replace its requested scan with this job's result or navigate back.
            self._load_history(user)
            if self.router.url.path.rstrip("/") == "/accessibility" and not self._select_route_scan(user) and scan:
                if self._may_open(user, scan):
                    self._show(scan, user)
                else:
                    self._clear_scan()
                    self.scan_notice = "That scan doesn't exist or isn't shared with you."
            # Team activity lists every attempt, failed and cancelled too.
            if job["status"] == "cancelled":
                return [rx.toast.info("Scan cancelled."), AxeState.refresh_activity]
            if job["status"] == "error" or scan is None:
                self.form_error = job["error"] or "The scan finished but couldn't be loaded. Find it under Recent scans."
                return [rx.toast.error("The scan didn't finish."), AxeState.refresh_activity]
        n = scan["summary"]["violations"]
        return [rx.toast.success(f"Scan finished: {n} violation{'s' if n != 1 else ''}.", duration=5000),
                AxeState.refresh_activity]

    def _sync(self, job: dict, ahead: int = -1) -> None:
        progress = job.get("progress") or {}
        if progress.get("steps"):
            self.steps = [Step(**x) for x in progress["steps"]]
        self.log_lines = progress.get("log", [])[-8:]
        secs = int(progress.get("elapsed", 0))
        self.elapsed = f"{secs // 60}:{secs % 60:02d}"
        self.queued_ahead = ahead

    @rx.var
    def progress_pct(self) -> int:
        if not self.steps:
            return 0
        done = sum(1 for s in self.steps if s.state in ("done", "error"))
        return int(100 * (done + 0.5 * any(s.state == "active" for s in self.steps)) / len(self.steps))

    @rx.var
    def queue_note(self) -> str:
        if self.queued_ahead <= 0:
            return "next in line"
        return f"{self.queued_ahead} scan{'s' if self.queued_ahead != 1 else ''} ahead"

    @rx.var
    def step_note(self) -> str:
        done = sum(1 for s in self.steps if s.state in ("done", "error"))
        return f"step {min(done + 1, len(self.steps))} of {len(self.steps)} · {self.elapsed}"

    @rx.event
    async def cancel_scan(self):
        if not self.job_id:
            return
        user = await self.get_state(UserState)
        try:
            axe_store.request_cancel(self.job_id, user._email)
        except Exception:
            log.exception("couldn't cancel accessibility job %s", self.job_id)
            return rx.toast.error("Couldn't cancel the scan. Try again.")
        self.cancelling = True

    # ---- showing a scan ----

    def _show(self, scan: dict, user: UserState) -> None:
        """Show one scan. `user` is the viewer with fresh grants: the scan
        compared against must be one they may open too, or there's no
        comparison (its findings would leak through the counts and badges)."""
        result, summary = scan["result"], scan["summary"]
        filters = (self.view, self.impact_filter, self.query) if self.scan_id == scan["id"] else ("rule", "all", "")
        self.scan_id = scan["id"]
        self.title = f"{_project_label(scan['project'])} · {scan['env']}"
        self.standard_shown = scan["standard"]
        opts = scan["options"]
        self.meta_line = " · ".join(x for x in [
            f"Scanned {summary.get('pages', 0)} page{'s' if summary.get('pages', 0) != 1 else ''}",
            _when(scan["started_at"]), f"{scan['duration_s']} s", f"by {scan['email']}",
            f"axe-core {result.get('axe_version', '')}" if result.get("axe_version") else "",
            result.get("browser", ""), "signed in" if opts.get("sign_in") else "signed out"] if x)
        self.totals = {k: summary.get(k, 0) for k in ("violations", "rules", "elements", "passed", "review", "wcag", "failed_pages")}
        impact = summary.get("impact", {})
        rules, n_pages = summary.get("rules", 0), summary.get("pages", 0)
        self.rules_note = f"{rules} rule{'s' if rules != 1 else ''} across {n_pages} page{'s' if n_pages != 1 else ''}"
        self.impact_note = " · ".join(f"{impact[k]} {k}" for k in ax.IMPACTS if impact.get(k)) or "nothing failing"
        self.passed_note = " · ".join(str(len(pg.get("passes", []))) for pg in result.get("pages", [])) + " per page" \
            if len(result.get("pages", [])) > 1 else "on 1 page"
        incomplete = [(pg["name"], c["id"]) for pg in result.get("pages", []) for c in pg.get("incomplete", [])]
        self.review_note = f"{incomplete[0][1]} on {incomplete[0][0]}" if len(incomplete) == 1 else \
            ("axe couldn't decide; check by hand" if incomplete else "nothing to check by hand")
        criteria = sorted({c for pg in result.get("pages", []) for v in pg.get("violations", [])
                           for c in ax.wcag_criteria(v.get("tags", []))})
        self.wcag_note = ", ".join(criteria[:3]) + ("…" if len(criteria) > 3 else "") if criteria else "no success criterion failed"
        total = sum(impact.values()) or 1
        self.segments = [Segment(impact=k, color=IMPACT_COLOR[k], count=impact.get(k, 0), width=f"{100 * impact.get(k, 0) / total:.1f}%")
                         for k in ax.IMPACTS if impact.get(k)]
        self.error = "" if not summary.get("failed_pages") else \
            f"{summary['failed_pages']} of {summary['pages']} pages couldn't be scanned; see By page."

        previous = axe_store.previous_scan(scan["project"], scan["env"], scan["id"], scan["email"]) if self.compare else None
        if previous is not None and not self._may_open(user, previous):
            previous = None
        diff = ax.compare(result, previous["result"], scan["standard"], previous["standard"]) if previous else None
        # Badges only when the comparison stands, over the same pages it counted.
        new_keys = ax.new_finding_keys(result, previous["result"]) if diff else set()
        self.has_compare = diff is not None
        self.diff = diff or {}
        self.diff_since = _when(previous["started_at"]).rsplit(",", 1)[0] if previous else ""

        self._all_rules = ax.by_rule(result, new_keys)
        self.view, self.impact_filter, self.query = filters
        self._filter_rules()
        self.page_results = []
        for pg in result.get("pages", []):
            vs = pg.get("violations", [])
            worst = next((k for k in ax.IMPACTS if any((v.get("impact") or "minor") == k for v in vs)), "")
            self.page_results.append(PageResult(
                name=pg["name"], url=pg.get("final_url") or pg["url"], violations=len(vs),
                elements=sum(len(v.get("nodes", [])) for v in vs), worst=worst, passed=len(pg.get("passes", [])),
                review=len(pg.get("incomplete", [])), error=pg.get("error", "")))
        self.review = self._checks(result, "incomplete")
        self.passed = self._checks(result, "passes")
        self.preview_open, self.preview_html = False, ""
        self._fill_trend(scan, user)
        self.history = [dataclasses.replace(h, selected=h.id == self.scan_id) for h in self.history]

    @staticmethod
    def _checks(result: dict, kind: str) -> list[Check]:
        merged: dict[str, dict] = {}
        for pg in result.get("pages", []):
            for c in pg.get(kind, []):
                m = merged.setdefault(c.get("id", ""), {"description": c.get("help") or c.get("description", ""),
                                                        "help_url": c.get("helpUrl", ""), "pages": []})
                m["pages"].append(pg["name"])
        return [Check(id=k, description=v["description"], help_url=v["help_url"], pages=", ".join(v["pages"]))
                for k, v in sorted(merged.items())]

    def _fill_trend(self, scan: dict, user: UserState) -> None:
        # Its own query: the scans of this project and environment up to this
        # one, however many other scans came since.
        same = axe_store.history(self._visible_projects(user), user._email, TREND_SCANS, project=scan["project"],
                                 env=scan["env"], by=scan["email"] if scan["project"] == ax.CUSTOM else None,
                                 up_to=scan["id"])
        same = list(reversed(same))
        counts = [r["summary"].get("violations", 0) for r in same]
        top = max(counts + [1])
        self.trend = [TrendBar(id=r["id"], label=_when(r["started_at"]).rsplit(",", 1)[0],
                               time=datetime.fromtimestamp(r["started_at"], timezone.utc).strftime("%H:%M"),
                               violations=n, elements=r["summary"].get("elements", 0),
                               height=f"{max(8, 100 * n / top):.0f}%", current=r["id"] == scan["id"], zero=n == 0)
                      for r, n in zip(same, counts)]
        self.trend_peak = max(counts + [0])
        self.trend_title = f"{_project_label(scan['project'])} · {scan['env']}"
        at = next((i for i, r in enumerate(same) if r["id"] == scan["id"]), len(same) - 1)
        if at <= 0:
            self.trend_note, self.trend_color = "first scan", "gray"
        else:
            d = counts[at] - counts[at - 1]
            self.trend_note = "no change" if d == 0 else f"{d:+d} vs before"
            self.trend_color = "gray" if d == 0 else ("red" if d > 0 else "green")

    def _filter_rules(self) -> None:
        q = self.query.strip().lower()
        rows = []
        for r in self._all_rules:
            if self.impact_filter != "all" and r["impact"] != self.impact_filter:
                continue
            if q and q not in r["id"].lower() and q not in r["help"].lower() and \
                    not any(q in n["target"].lower() or q in n["page"].lower() for n in r["nodes"]):
                continue
            rows.append(RuleRow(id=r["id"], impact=r["impact"], color=IMPACT_COLOR.get(r["impact"], "gray"), description=r["description"], help=r["help"],
                                help_url=r["help_url"], wcag=r["wcag"], count=r["count"], pages=_pages_text(r["pages"]),
                                fixes=r["fixes"], nodes=[NodeRow(**n) for n in r["nodes"][:50]]))
        self.rules = rows

    @rx.var
    def impact_tabs(self) -> list[dict[str, str]]:
        counts = {k: 0 for k in ax.IMPACTS}
        for r in self._all_rules:
            counts[r["impact"]] = counts.get(r["impact"], 0) + 1
        return [{"id": k, "label": label + (f" {counts[k]}" if k in counts else f" {len(self._all_rules)}"),
                 "on": "1" if self.impact_filter == k else ""}
                for k, label in IMPACT_FILTERS if k == "all" or counts.get(k)]

    @rx.event
    def set_view(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        if value in ("rule", "page"):
            self.view = value

    @rx.event
    def set_impact_filter(self, value: str):
        if value in dict(IMPACT_FILTERS):
            self.impact_filter = value
            self._filter_rules()

    @rx.event
    def set_query(self, value: str):
        self.query = value[:200]
        self._filter_rules()

    @rx.event
    async def set_history_filter(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) else value
        self.history_filter = value
        self.history_limit = HISTORY_PAGE
        self._fill_history(await self._user())

    @rx.event
    async def show_more_history(self):
        self.history_limit += HISTORY_PAGE
        self._fill_history(await self._user())

    @rx.event
    async def refresh_activity(self):
        """Team activity: every scan attempt on the projects this person may
        see (plus their own custom scans), failed and cancelled ones too. The
        admin audit view adds everyone's custom-URL scans; only admins get it,
        checked here."""
        user = await self._user()
        if not user._email:
            self.activity = []
            return
        admin = user.is_admin
        scope = self.activity_scope if admin else "team"
        self.is_admin_view = admin
        try:
            rows = axe_store.activity(self._visible_projects(user), user._email, everyone=scope == "all")
        except Exception:
            log.exception("couldn't read accessibility activity")
            return
        names = _site_names(rows)
        self.activity = [_activity(r, self._may_open(user, r), names) for r in rows]

    @rx.event
    async def set_activity_scope(self, value: str | list[str]):
        value = value[0] if isinstance(value, list) and value else value
        if value == "all" and not (await self._user()).is_admin:
            return  # server-side: only admins see the full log
        if value in ("team", "all"):
            self.activity_scope = value
            return AxeState.refresh_activity

    @rx.event
    async def refresh_history(self):
        self._load_history(await self._user())

    # ---- downloads ----

    async def _scan_for_download(self) -> dict | None:
        user = await self._user()
        scan = axe_store.get_scan(self.scan_id) if self.scan_id else None
        return scan if scan and self._may_open(user, scan) else None

    @staticmethod
    def _report_meta(scan: dict) -> dict:
        return report_meta(scan)

    @rx.event
    async def download(self, fmt: str):
        if fmt not in DOWNLOADS:
            return
        scan = await self._scan_for_download()
        if scan is None:
            return rx.toast.error("You don't have access to that scan.")
        meta = self._report_meta(scan)
        if fmt == "html":
            data = ax.report_html(scan["result"], meta)
        elif fmt == "csv":
            data = ax.report_csv(scan["result"])
        else:
            data = ax.report_json(scan["result"], {**meta, "project": scan["project"], "summary": scan["summary"]})
        mime, ext = DOWNLOADS[fmt]
        day = datetime.fromtimestamp(scan["started_at"], timezone.utc).strftime("%Y-%m-%d_%H%M")
        return rx.download(data=data, filename=ax.report_name(meta["title"], scan["env"], day, ext), mime_type=mime)

    @rx.var
    def share_link(self) -> str:
        """This scan in the portal; the page adds its own address."""
        return f"/accessibility?scan={self.scan_id}"

    @rx.var
    def report_link(self) -> str:
        """The authenticated standalone HTML report, for Slack or Jira."""
        return f"/reports/axescan_{self.scan_id}.html"

    @rx.event
    async def open_preview(self):
        scan = await self._scan_for_download()
        if scan is None:
            return rx.toast.error("You don't have access to that scan.")
        self.preview_html = ax.report_html(scan["result"], self._report_meta(scan))
        self.preview_open = True

    @rx.event
    def set_preview_open(self, value: bool):
        self.preview_open = value
        if not value:
            self.preview_html = ""


# ---------------------------------------------------------------- UI

def panel(*children, **props) -> rx.Component:
    return rx.box(*children, width="100%", min_width="0", **{**PANEL, **props})


def section_title(n: str, text: str) -> rx.Component:
    return rx.hstack(rx.center(n, class_name="ax-step-n"), rx.text(text, size="3", weight="bold"), align="center", spacing="2")


def label(text: str) -> rx.Component:
    return rx.text(text, class_name="ax-label")


def segmented(options, value, on_change, **props) -> rx.Component:
    return rx.segmented_control.root(
        *[rx.segmented_control.item(text, value=v) for v, text in options], value=value, on_change=on_change, size="1", **props)


def select(label_text, options, value, on_change, **props) -> rx.Component:
    # label_text names the trigger for screen readers; the visible caption
    # beside it is plain text and isn't associated with the control.
    return rx.select.root(
        rx.select.trigger(width="100%", aria_label=label_text),
        rx.select.content(*[rx.select.item(text, value=v) for v, text in options]),
        value=value, on_change=on_change, **props)


def switch(text, checked, on_change, note=None, disabled=False) -> rx.Component:
    return rx.el.label(
        rx.switch(checked=checked, on_change=on_change, disabled=disabled, size="1"),
        rx.text(text, size="2"),
        *([rx.text(note, size="2", color=MUTED)] if note is not None else []),
        class_name="ax-switch",
    )


def impact_badge(impact, **props) -> rx.Component:
    return rx.badge(impact, color_scheme=rx.match(impact, *IMPACT_COLOR.items(), "gray"), variant="soft", **props)


def hero() -> rx.Component:
    def stat(s) -> rx.Component:
        return rx.hstack(
            rx.center(rx.icon(s["icon"], size=17), width="34px", height="34px", border_radius="9px", background="white",
                      color="var(--" + s["color"] + "-9)", flex_shrink="0"),
            rx.vstack(rx.text(s["value"], size="5", weight="bold", line_height="1.1"),
                      rx.text(s["label"], size="1", opacity="0.8"), spacing="0"),
            align="center", padding="14px", border_radius="12px",
            background="rgba(255,255,255,.12)", border="1px solid rgba(255,255,255,.2)",
        )

    return rx.box(
        rx.box(
            rx.badge(rx.icon("accessibility", size=12), "Accessibility · axe-core", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Accessibility ", rx.el.span("scans", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Scan any bot UI against WCAG with axe-core, see what fails and where, and download the same "
                    "HTML report the business already reviews.", size="3", opacity="0.88", max_width="560px"),
        ),
        rx.cond(AxeState.hero.length() > 0, rx.grid(rx.foreach(AxeState.hero, stat), columns="2", spacing="3")),
        style=HERO,
    )


def page_row(p: PageRow, i) -> rx.Component:
    return rx.el.div(
        rx.checkbox(checked=p.on, on_change=lambda _: AxeState.toggle_page(i), aria_label="Scan " + p.name),
        rx.vstack(
            rx.hstack(
                rx.text(p.name, size="2", weight="medium"),
                rx.cond(p.public, rx.badge("public", variant="soft", color_scheme="gray", size="1"),
                        rx.badge(rx.icon("lock", size=10), "signed in", variant="soft", color_scheme="blue", size="1")),
                rx.cond(~p.preset & AxeState.cookie_hosts_str.contains("|" + p.url.split("/")[2].lower() + "|"),
                        rx.badge(rx.icon("cookie", size=10), "session cookie", variant="soft", color_scheme="amber", size="1")),
                rx.cond(p.action == "chat", rx.tooltip(rx.badge(rx.icon("message-square", size=10), "sends a message",
                                                                variant="soft", color_scheme="violet", size="1"),
                                                       content=ax.ACTIONS["chat"])),
                spacing="2", align="center", wrap="wrap",
            ),
            rx.text(p.url, size="1", color=MUTED, class_name="ax-mono ax-ellipsis"),
            spacing="0", min_width="0", flex="1",
        ),
        rx.cond(~p.preset, rx.icon_button(rx.icon("x", size=14), on_click=AxeState.remove_page(i), variant="ghost",
                                          color_scheme="gray", size="1", aria_label="Remove " + p.name)),
        class_name=rx.cond(p.on, "ax-page", "ax-page off"),
    )


def cookie_section() -> rx.Component:
    """Session cookies for added pages behind their own login (e.g. the portal
    itself): pasted from the browser's dev tools, sent only to that host, used
    for this scan only."""
    def row(c, i) -> rx.Component:
        return rx.hstack(
            rx.icon("cookie", size=14, color="var(--amber-10)"),
            rx.text(c["name"], size="2", weight="medium", class_name="ax-mono"),
            rx.text("for ", c["host"], " · ", c["chars"], " characters", size="1", color=MUTED),
            rx.spacer(),
            rx.icon_button(rx.icon("x", size=13), on_click=AxeState.remove_cookie(i), variant="ghost", color_scheme="gray",
                           size="1", aria_label="Remove cookie " + c["name"]),
            align="center", spacing="2", width="100%",
        )

    return rx.cond(
        AxeState.custom_hosts.length() > 0,
        rx.box(
            rx.el.button(
                rx.icon(rx.cond(AxeState.cookies_open, "chevron-down", "chevron-right"), size=14),
                rx.text("Added pages behind their own login? Use a session cookie", size="2"),
                rx.cond(AxeState.cookie_rows.length() > 0,
                        rx.badge(AxeState.cookie_rows.length(), variant="soft", color_scheme="amber", size="1")),
                on_click=AxeState.toggle_cookies, type="button", class_name="ax-disclose",
                aria_expanded=rx.cond(AxeState.cookies_open, "true", "false"),
            ),
            rx.cond(AxeState.cookies_open, rx.vstack(
                rx.callout(
                    rx.vstack(
                        rx.text("Test accounts only, dev and uat only", weight="bold", size="2"),
                        rx.text(ax.TEST_ACCOUNT_WARNING, size="2"),
                        rx.text("Never paste your own session: a personal or admin session token in a scan is a "
                                "security risk we don't take on. No test account for the site? Scan its public "
                                "pages instead.", size="1"),
                        spacing="1",
                    ),
                    icon="shield-alert", color_scheme="red", size="1", width="100%",
                ),
                rx.cond(
                    AxeState.cookies_allowed,
                    rx.vstack(
                        rx.checkbox("This cookie is from a dedicated, low-privilege test account created for automated "
                                    "scanning, not my own or an admin account.",
                                    checked=AxeState.cookie_ack, on_change=AxeState.set_cookie_ack, size="1",
                                    id="ax-cookie-ack"),
                        rx.text("Sign the test account in to the site in a private window, copy its session cookie "
                                "from the dev tools (Application > Cookies), and paste it here. It's sent only to "
                                "that host over https, used for this scan only, and never saved with the scan or "
                                "the report.", size="1", color=MUTED),
                        rx.foreach(AxeState.cookie_rows, row),
                        rx.cond(AxeState.cookie_ack, rx.form(
                            rx.hstack(
                                rx.input(name="name", placeholder="Cookie name", width="190px", aria_label="Cookie name",
                                         id="ax-cookie-name", class_name="ax-mono"),
                                rx.input(name="value", placeholder="Value", type="password", flex="1",
                                         aria_label="Cookie value", id="ax-cookie-value", auto_complete=False,
                                         class_name="ax-mono"),
                                rx.cond(AxeState.custom_hosts.length() > 1,
                                        rx.el.select(rx.foreach(AxeState.custom_hosts, lambda h: rx.el.option(h, value=h)),
                                                     name="host", aria_label="Cookie host", class_name="ax-hostpick")),
                                rx.button(rx.icon("plus", size=14), "Add", type="submit", variant="soft"),
                                spacing="2", width="100%", align="center",
                            ),
                            on_submit=AxeState.add_cookie, reset_on_submit=False, width="100%",
                        )),
                        spacing="2", width="100%",
                    ),
                    rx.text("Session cookies aren't available in prod: prod scans run on public pages only. "
                            "Switch to dev or uat to scan behind a login.", size="2", color=MUTED),
                ),
                spacing="2", width="100%", margin_top="8px", class_name="ax-cookies",
            )),
            margin_top="6px", width="100%",
        ),
    )


def scan_form() -> rx.Component:
    return panel(
        rx.box(
            section_title("1", "What to scan"),
            rx.text("Pick a project to load its standard pages, or add any URL.", size="1", color=MUTED, class_name="ax-indent"),
            rx.hstack(
                rx.box(label("Project"),
                       rx.select.root(
                           rx.select.trigger(width="100%", aria_label="Project"),
                           rx.select.content(rx.foreach(AxeState.project_options,
                                                        lambda o: rx.select.item(o[1], value=o[0]))),
                           value=AxeState.project, on_change=AxeState.set_project, disabled=AxeState.running),
                       width="240px"),
                rx.box(label("Environment"), segmented([(e, e) for e in ax.ENVS], AxeState.env, AxeState.set_env)),
                rx.cond(UserState.is_admin,
                        rx.box(label("Saved sites · Admins"),
                               rx.button(rx.icon("bookmark-plus", size=14), "Manage saved sites",
                                         on_click=AxeState.open_site_dialog(0), variant="soft", color_scheme="gray",
                                         size="2", type="button"))),
                spacing="4", wrap="wrap", class_name="ax-indent", margin_top="12px", align="end",
            ),
            rx.box(
                rx.hstack(label("Pages"), rx.text(AxeState.chosen, " of ", AxeState.pages.length(), " selected",
                                                   size="1", color=MUTED), spacing="2", align="baseline"),
                rx.cond(AxeState.pages.length() > 0,
                        rx.box(rx.foreach(AxeState.pages, page_row), class_name="ax-pages"),
                        rx.text("No pages yet. Add a URL below.", size="2", color=MUTED, class_name="ax-pages ax-empty")),
                rx.form(
                    rx.hstack(
                        rx.input(name="name", placeholder="Name, e.g. Settings page", width="200px", aria_label="Page name",
                                 id="ax-new-name"),
                        rx.input(name="url", placeholder="https://one.uat.atko.ai/settings", flex="1", class_name="ax-mono",
                                 aria_label="Page URL", id="ax-new-url"),
                        rx.button(rx.icon("plus", size=14), "Add", type="submit", variant="soft"),
                        spacing="2", width="100%",
                    ),
                    on_submit=AxeState.add_page, reset_on_submit=False, margin_top="8px",
                ),
                class_name="ax-indent", margin_top="16px",
            ),
            class_name="ax-group",
        ),
        rx.box(
            section_title("2", "Sign-in"),
            rx.vstack(
                switch("Sign in before scanning", AxeState.sign_in, AxeState.set_sign_in,
                       note="uses the project's test user", disabled=~AxeState.may_sign_in),
                rx.callout(AxeState.sign_in_note, icon="info", size="1",
                           color_scheme=rx.cond(AxeState.may_sign_in, "blue", "gray"), width="100%"),
                cookie_section(),
                spacing="2", class_name="ax-indent", margin_top="10px",
            ),
            class_name="ax-group",
        ),
        rx.box(
            section_title("3", "Rules & options"),
            rx.grid(
                rx.box(label("Standard"), select("Standard", [(k, v[0]) for k, v in ax.STANDARDS.items()], AxeState.standard,
                                                 AxeState.set_standard)),
                rx.box(label("Viewport"), segmented([(k, v[0]) for k, v in ax.VIEWPORTS.items()], AxeState.viewport,
                                                    AxeState.set_viewport)),
                rx.box(label("Wait after load"), select("Wait after load", list(ax.WAITS.items()), AxeState.wait, AxeState.set_wait)),
                columns=rx.breakpoints(initial="1", sm="3"), spacing="4", class_name="ax-indent", margin_top="12px",
            ),
            rx.hstack(
                switch("Include best-practice rules", AxeState.best_practice, AxeState.set_best_practice),
                switch("Screenshot each page", AxeState.screenshots, AxeState.set_screenshots),
                switch("Compare with last scan", AxeState.compare, AxeState.set_compare),
                spacing="5", wrap="wrap", class_name="ax-indent", margin_top="14px",
            ),
            class_name="ax-group",
        ),
        rx.cond(AxeState.form_error != "",
                rx.box(rx.callout(AxeState.form_error, icon="triangle_alert", color_scheme="red", size="1"), padding="0 18px 12px")),
        rx.hstack(
            rx.hstack(rx.icon("clock", size=13), rx.text(AxeState.estimate, " · one scan at a time per person", size="1"),
                      color=MUTED, align="center", spacing="1"),
            rx.spacer(),
            rx.cond(AxeState.may_scan, rx.fragment(),
                    rx.text("Running scans needs the Run accessibility scans permission (ask a portal Admin).",
                            size="1", color=MUTED)),
            rx.button(rx.icon("scan-search", size=16), "Start scan", on_click=AxeState.start_scan, size="3",
                      loading=AxeState.running, disabled=(AxeState.chosen == 0) | ~AxeState.may_scan),
            class_name="ax-foot", align="center",
        ),
    )


def step_row(s: Step) -> rx.Component:
    icon = rx.match(
        s.state,
        ("done", rx.icon("circle-check", size=16, color="var(--green-9)")),
        ("error", rx.icon("circle-x", size=16, color="var(--red-9)")),
        ("active", rx.spinner(size="1")),
        rx.icon("circle", size=16, color="var(--gray-7)"),
    )
    return rx.hstack(
        rx.center(icon, width="18px"),
        rx.text(s.label, size="2", weight=rx.cond(s.state == "active", "bold", "regular"),
                color=rx.cond(s.state == "pending", "var(--gray-10)", "var(--gray-12)")),
        rx.spacer(),
        rx.text(s.note, size="1", color=rx.cond(s.state == "error", "var(--red-11)", MUTED), class_name="ax-ellipsis",
                max_width="55%"),
        align="center", spacing="2", width="100%", class_name="ax-steprow",
    )


def scanning_card() -> rx.Component:
    return panel(
        rx.hstack(
            rx.box(class_name="ax-live"),
            rx.text(rx.cond(AxeState.queued_ahead >= 0, "Waiting for a runner · ", "Scanning "), AxeState.scan_title,
                    size="3", weight="bold"),
            rx.spacer(),
            rx.text(rx.cond(AxeState.queued_ahead >= 0, AxeState.queue_note, AxeState.step_note), size="1", color=MUTED),
            rx.button(rx.icon("square", size=12), rx.cond(AxeState.cancelling, "Cancelling…", "Cancel"),
                      on_click=AxeState.cancel_scan, disabled=AxeState.cancelling, variant="soft", color_scheme="gray", size="1"),
            align="center", spacing="3",
        ),
        rx.progress(value=AxeState.progress_pct, margin_top="14px", size="1"),
        rx.vstack(rx.foreach(AxeState.steps, step_row), spacing="0", margin_top="12px", width="100%"),
        rx.el.pre(rx.foreach(AxeState.log_lines, lambda l: rx.el.div(l)), class_name="ax-log", aria_live="polite"),
        padding="18px",
    )


def kpi(title, value, note, color) -> rx.Component:
    return rx.box(
        rx.text(title, size="1", color=MUTED),
        rx.text(value, font_size="26px", weight="bold", letter_spacing="-0.02em", line_height="1.15", margin_top="4px"),
        rx.text(note, size="1", color=MUTED, line_height="1.35"),
        class_name="ax-kpi", style=scale_vars(color),
    )


def copy_link(kind: str) -> rx.event.EventSpec:
    """Copy a share link (kind: "scan" or "report") in the browser, straight
    from the click. The link is read from share_menu's data attributes, which
    the page keeps current; the portal's own address is added in front."""
    return rx.call_function(Var(_js_expr=(
        "(() => { const toast = refs['__toast'];"
        f" const p = document.getElementById('ax-share-links')?.dataset.{kind} || '';"
        " if (!p) { toast?.error('Open a scan first.'); return; }"
        " const url = window.location.origin + (p.startsWith('/') ? p : window.location.pathname + p);"
        " if (!navigator.clipboard?.writeText) { toast?.error('Copy failed. Link: ' + url); return; }"
        " navigator.clipboard.writeText(url).then(() => toast?.success('Link copied. Anyone who can see this scan can open it.', { duration: 2500 }),"
        " () => toast?.error('Copy failed. Link: ' + url)); })"
    )))


def share_menu() -> rx.Component:
    def item(kind, icon, title, sub) -> rx.Component:
        return rx.menu.item(
            rx.hstack(rx.icon(icon, size=15), rx.vstack(rx.text(title, size="2", weight="medium"),
                                                        rx.text(sub, size="1", color=MUTED), spacing="0"),
                      align="center", spacing="3"),
            on_click=copy_link(kind), height="auto", padding_y="6px",
        )

    return rx.fragment(
        rx.el.span(id="ax-share-links", hidden=True,
                   custom_attrs={"data-scan": AxeState.share_link, "data-report": AxeState.report_link}),
        rx.menu.root(
            rx.menu.trigger(rx.button(rx.icon("share-2", size=15), "Share", rx.icon("chevron-down", size=14),
                                      variant="outline", color_scheme="gray")),
            rx.menu.content(
                item("scan", "link", "Copy link to this scan", "Opens it in the portal, with history and compare"),
                item("report", "file-code", "Copy link to the HTML report", "The full report on its own page, for Slack or Jira"),
                rx.menu.separator(),
                rx.box(rx.text("Only people who can see this scan can open the links: you, Admins, and the project's team.",
                               size="1", color=MUTED), padding="4px 10px", max_width="300px"),
                align="end",
            ),
        ),
    )


def download_menu() -> rx.Component:
    def item(fmt, icon, title, sub) -> rx.Component:
        return rx.menu.item(
            rx.hstack(rx.icon(icon, size=15), rx.vstack(rx.text(title, size="2", weight="medium"),
                                                        rx.text(sub, size="1", color=MUTED), spacing="0"),
                      align="center", spacing="3"),
            on_click=AxeState.download(fmt), height="auto", padding_y="6px",
        )

    return rx.menu.root(
        rx.menu.trigger(rx.button(rx.icon("download", size=15), "Download report", rx.icon("chevron-down", size=14))),
        rx.menu.content(
            item("html", "file-code", "HTML report", "Same layout as the CI accessibility report"),
            item("csv", "sheet", "CSV", "One row per failing element, for Jira or Sheets"),
            item("json", "braces", "Raw axe JSON", "Full axe-core output, per page"),
            align="end",
        ),
    )


def node_block(n: NodeRow) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.badge(n.page, variant="soft", color_scheme="gray", size="1"),
            rx.cond(n.new, rx.badge("new", color_scheme="red", variant="solid", size="1")),
            rx.code(n.target, size="1", class_name="ax-ellipsis", variant="ghost", flex="1", min_width="0"),
            rx.tooltip(rx.icon_button(rx.icon("copy", size=12), on_click=[rx.set_clipboard(n.target),
                                                                          rx.toast("Selector copied.", duration=2000)],
                                      variant="ghost", color_scheme="gray", size="1", aria_label="Copy selector"),
                       content="Copy selector"),
            align="center", spacing="2", width="100%",
        ),
        rx.el.pre(n.html, class_name="ax-snippet"),
        rx.cond(n.summary != "", rx.text(n.summary, size="1", color=MUTED, white_space="pre-line")),
        class_name="ax-node",
    )


def rule_row(r: RuleRow) -> rx.Component:
    return rx.el.details(
        rx.el.summary(
            rx.icon("chevron-right", size=15, class_name="ax-chev"),
            impact_badge(r.impact),
            rx.vstack(
                rx.hstack(rx.text(r.help, size="2", weight="bold"), rx.code(r.id, size="1", variant="soft", color_scheme="gray"),
                          spacing="2", align="center", wrap="wrap"),
                rx.text(r.pages, size="1", color=MUTED),
                spacing="0", flex="1", min_width="0",
            ),
            rx.cond(r.wcag != "—", rx.text(r.wcag, size="1", color=MUTED, class_name="ax-hide-sm", max_width="200px",
                                           text_align="right")),
            rx.badge(r.count, " el.", variant="outline", color_scheme="gray"),
            class_name="ax-rule-sum",
        ),
        rx.box(
            rx.text(r.description, size="2", color="var(--gray-11)"),
            rx.grid(
                rx.vstack(rx.text("Failing elements", class_name="ax-label"), rx.foreach(r.nodes, node_block),
                          spacing="2", width="100%", min_width="0"),
                rx.vstack(
                    rx.text("How to fix", class_name="ax-label"),
                    rx.el.ul(rx.foreach(r.fixes, lambda f: rx.el.li(rx.text(f, size="2"))), class_name="ax-fixes"),
                    rx.link(rx.hstack(rx.text("Learn more on Deque University", size="2"), rx.icon("external-link", size=12),
                                      spacing="1", align="center"), href=r.help_url, is_external=True),
                    spacing="2", min_width="0",
                ),
                columns=rx.breakpoints(initial="1", md="2"), spacing="5", margin_top="12px", class_name="ax-rule-grid",
            ),
            class_name="ax-rule-body",
        ),
        class_name="ax-rule", style=scale_vars(r.color),
    )


def by_page_table() -> rx.Component:
    def row(p: PageResult) -> rx.Component:
        return rx.table.row(
            rx.table.cell(rx.vstack(rx.text(p.name, size="2", weight="medium"),
                                    rx.link(p.url, href=p.url, is_external=True, size="1", class_name="ax-mono ax-ellipsis",
                                            max_width="360px", display="block"), spacing="0")),
            rx.cond(
                p.error != "",
                rx.table.cell(rx.text("Couldn't scan: ", p.error, size="2", color="var(--red-11)"), col_span=4),
                rx.fragment(
                    rx.table.cell(rx.text(p.violations, weight="bold"), rx.text(" · ", p.elements, " el.", as_="span", color=MUTED,
                                                                                size="1")),
                    rx.table.cell(rx.cond(p.worst != "", impact_badge(p.worst), rx.badge("none", color_scheme="green",
                                                                                          variant="soft"))),
                    rx.table.cell(p.passed),
                    rx.table.cell(p.review),
                ),
            ),
        )

    return rx.table.root(
        rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                       ("Page", "Violations", "Worst impact", "Passed", "Needs review")])),
        rx.table.body(rx.foreach(AxeState.page_results, row)),
        size="1", width="100%",
    )


def check_list(items, empty: str) -> rx.Component:
    def row(c: Check) -> rx.Component:
        return rx.hstack(
            rx.code(c.id, size="1", variant="soft", color_scheme="gray"),
            rx.text(c.description, size="1", flex="1", min_width="0"),
            rx.text(c.pages, size="1", color=MUTED, class_name="ax-hide-sm"),
            rx.cond(c.help_url != "", rx.link(rx.icon("external-link", size=12), href=c.help_url, is_external=True,
                                              aria_label="Learn more about " + c.id)),
            align="center", spacing="2", width="100%", class_name="ax-check",
        )

    return rx.cond(items.length() > 0, rx.box(rx.foreach(items, row), class_name="ax-checks"),
                   rx.text(empty, size="1", color=MUTED, padding="0 18px 14px 44px"))


def results_card() -> rx.Component:
    impact_tab = lambda t: rx.button(  # noqa: E731
        t["label"], on_click=AxeState.set_impact_filter(t["id"]), size="1", radius="full",
        variant=rx.cond(t["on"] == "1", "solid", "soft"),
        color_scheme=rx.match(t["id"], *IMPACT_COLOR.items(), "gray"))

    return panel(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text(AxeState.title, size="4", weight="bold"),
                    rx.badge(rx.icon("triangle-alert", size=12), AxeState.totals["violations"], " violations",
                             color_scheme=rx.cond(AxeState.totals["violations"] > 0, "orange", "green"), variant="soft"),
                    rx.badge(AxeState.standard_shown, variant="soft", color_scheme="gray"),
                    spacing="2", align="center", wrap="wrap",
                ),
                rx.text(AxeState.meta_line, size="1", color=MUTED),
                rx.cond(AxeState.has_compare, rx.hstack(
                    rx.badge(rx.icon("check", size=12), AxeState.diff["fixed"], " fixed since ", AxeState.diff_since,
                             color_scheme="green", variant="soft"),
                    rx.badge(AxeState.diff["new"], " new", color_scheme=rx.cond(AxeState.diff["new"] > 0, "red", "gray"),
                             variant="soft"),
                    rx.badge(AxeState.diff["open"], " still open", variant="soft", color_scheme="gray"),
                    spacing="2", margin_top="6px", wrap="wrap",
                )),
                spacing="1", flex="1", min_width="0",
            ),
            rx.hstack(
                rx.button(rx.icon("eye", size=15), "Preview report", on_click=AxeState.open_preview, variant="outline",
                          color_scheme="gray"),
                share_menu(),
                download_menu(),
                spacing="2", wrap="wrap",
            ),
            align="start", padding="18px", wrap="wrap", spacing="4",
        ),
        rx.cond(AxeState.error != "", rx.box(rx.callout(AxeState.error, icon="triangle_alert", color_scheme="amber", size="1"),
                                             padding="0 18px 12px")),
        rx.grid(
            kpi("Violations", AxeState.totals["violations"], AxeState.rules_note, "orange"),
            kpi("Elements affected", AxeState.totals["elements"], AxeState.impact_note, "red"),
            kpi("Checks passed", AxeState.totals["passed"], AxeState.passed_note, "green"),
            kpi("Needs review", AxeState.totals["review"], AxeState.review_note, "amber"),
            kpi("WCAG failures", AxeState.totals["wcag"], AxeState.wcag_note, "blue"),
            columns=rx.breakpoints(initial="2", md="5"), spacing="3", padding="0 18px",
        ),
        rx.cond(AxeState.segments.length() > 0, rx.box(
            rx.text("Failing elements by impact", size="1", color=MUTED),
            rx.el.div(rx.foreach(AxeState.segments, lambda s: rx.tooltip(
                rx.el.div(class_name="ax-seg", style={**scale_vars(s.color), "width": s.width}),
                content=s.impact + ": " + s.count.to_string())), class_name="ax-impbar", role="img",
                aria_label="Failing elements by impact: " + AxeState.impact_note),
            rx.hstack(rx.foreach(AxeState.segments, lambda s: rx.hstack(
                rx.box(class_name="ax-dot", style=scale_vars(s.color)),
                rx.text(s.impact, " ", s.count, size="1", color="var(--gray-11)"), align="center", spacing="1")),
                spacing="4", margin_top="6px", wrap="wrap"),
            padding="16px 18px 4px",
        )),
        rx.hstack(
            segmented([("rule", "By rule"), ("page", "By page")], AxeState.view, AxeState.set_view),
            # Rules per impact (the bar above counts elements, so 1 rule can be 6 elements).
            rx.cond(AxeState.view == "rule", rx.hstack(rx.text("Rules:", size="1", color=MUTED),
                                                       rx.foreach(AxeState.impact_tabs, impact_tab),
                                                       spacing="1", wrap="wrap", align="center")),
            rx.spacer(),
            rx.cond(AxeState.view == "rule", rx.input(rx.input.slot(rx.icon("search", size=14)), placeholder="Search rules, selectors…",
                                                      value=AxeState.query, on_change=AxeState.set_query.debounce(250),
                                                      width="240px", aria_label="Search rules")),
            align="center", spacing="3", wrap="wrap", class_name="ax-toolbar",
        ),
        rx.cond(
            AxeState.view == "rule",
            rx.cond(AxeState.rules.length() > 0, rx.box(rx.foreach(AxeState.rules, rule_row)),
                    rx.center(rx.text(rx.cond(AxeState.totals["violations"] > 0, "No rule matches the filters.",
                                              "No violations found. Nice."), size="2", color=MUTED), padding="28px")),
            rx.box(by_page_table(), padding="4px 18px 12px"),
        ),
        rx.el.details(
            rx.el.summary(rx.icon("chevron-right", size=15, class_name="ax-chev"), rx.icon("circle-help", size=15, color="var(--amber-9)"),
                          rx.text(AxeState.totals["review"], " need review", size="2", weight="bold"),
                          rx.text("axe couldn't decide; check these by hand", size="1", color=MUTED), class_name="ax-coll-sum"),
            check_list(AxeState.review, "Nothing to review."),
            class_name="ax-coll",
        ),
        rx.el.details(
            rx.el.summary(rx.icon("chevron-right", size=15, class_name="ax-chev"), rx.icon("circle-check", size=15, color="var(--green-9)"),
                          rx.text(AxeState.passed.length(), " rules passed", size="2", weight="bold"),
                          rx.text(AxeState.totals["passed"], " checks across all pages", size="1", color=MUTED),
                          class_name="ax-coll-sum"),
            check_list(AxeState.passed, "No rule passed."),
            class_name="ax-coll",
        ),
    )


def activity_row(a: ActivityRow) -> rx.Component:
    return rx.hstack(
        rx.icon(rx.match(a.status, ("done", "circle-check"), ("error", "circle-x"), ("cancelled", "square"),
                         ("running", "loader"), "clock"),
                size=15, color="var(--" + a.color + "-10)", flex_shrink="0", margin_top="2px"),
        rx.vstack(
            rx.text(rx.text.strong(a.who), " scanned ", rx.text.strong(a.title), " ",
                    rx.badge(a.env, variant="soft", color_scheme="gray", size="1"), size="2"),
            rx.text(a.detail, size="1", color=MUTED, class_name="ax-activity-detail"),
            rx.cond(a.outcome != "",
                    rx.text(a.outcome, size="1", color=rx.cond(a.status == "error", "var(--red-11)", "var(--gray-11)"))),
            spacing="0", min_width="0", flex="1",
        ),
        rx.badge(a.status_label, color_scheme=a.color, variant="soft", size="1", flex_shrink="0"),
        rx.tooltip(rx.text(a.when, size="1", color=MUTED, flex_shrink="0", white_space="nowrap"), content=a.when_full),
        rx.cond(a.can_open,
                rx.tooltip(rx.link(rx.icon("arrow-up-right", size=13),
                                   href="/accessibility?scan=" + a.scan_id.to_string(),
                                   color=MUTED, padding="6px", aria_label="Open this scan"),
                           content="Open this scan"),
                rx.box(width="24px", flex_shrink="0")),
        align="start", spacing="3", width="100%", class_name="ax-activity",
    )


def activity_card() -> rx.Component:
    """Who ran which scan, on what, and how it went: every attempt, failed and
    cancelled ones too. Saved scans only show the finished ones."""
    return panel(
        rx.hstack(
            rx.icon("users", size=16, color=MUTED),
            rx.text("Team activity", size="3", weight="bold"),
            rx.text("who scanned what, with which settings, and how it went", size="1", color=MUTED,
                    class_name="ax-hide-sm"),
            rx.spacer(),
            rx.cond(AxeState.is_admin_view,
                    rx.segmented_control.root(
                        rx.segmented_control.item("Your teams", value="team"),
                        rx.segmented_control.item("Audit log · everyone", value="all"),
                        value=AxeState.activity_scope, on_change=AxeState.set_activity_scope, size="1")),
            rx.button(rx.icon("refresh-cw", size=13), "Update", on_click=AxeState.refresh_activity, size="1",
                      variant="soft", color_scheme="gray"),
            align="center", spacing="2", wrap="wrap", width="100%",
        ),
        rx.cond(AxeState.activity_scope == "all",
                rx.text("Every scan anyone started, custom URLs included. Admins only.", size="1", color=MUTED,
                        margin_top="6px")),
        rx.cond(AxeState.activity.length() > 0,
                rx.vstack(rx.foreach(AxeState.activity, activity_row), spacing="0", width="100%", margin_top="8px",
                          class_name="ax-activity-list"),
                rx.text("No scans yet.", size="2", color=MUTED, margin_top="8px")),
        padding="16px 18px", on_mount=AxeState.refresh_activity,
    )


def history_card() -> rx.Component:
    def row(h: HistoryRow) -> rx.Component:
        return rx.link(
            rx.vstack(
                rx.hstack(rx.text(h.title, size="2", weight="medium"), rx.badge(h.env, variant="soft", color_scheme="gray", size="1"),
                          spacing="2", align="center"),
                rx.text(h.when, " · ", h.by, size="1", color=MUTED),
                spacing="0", flex="1", min_width="0", align="start",
            ),
            rx.cond(h.failed_pages > 0, rx.tooltip(rx.icon("triangle-alert", size=13, color="var(--amber-9)"),
                                                   content="Some pages couldn't be scanned")),
            rx.badge(h.violations, color_scheme=rx.cond(h.violations > 0, "orange", "green"), variant="soft"),
            href="/accessibility?scan=" + h.id.to_string(),
            class_name=rx.cond(h.selected, "ax-hist on", "ax-hist"),
            aria_label="Open the " + h.title + " " + h.env + " scan from " + h.when,
        )

    return panel(
        rx.box(
            rx.hstack(rx.text("Recent scans", size="2", weight="bold"), rx.spacer(),
                      rx.text("yours + your teams'", size="1", color=MUTED), align="center"),
            segmented([("all", "All")] + [(k, v["label"].replace("Okta One ", "")) for k, v in ax.PROJECTS.items()]
                      + [("mine", "Mine")], AxeState.history_filter, AxeState.set_history_filter, margin_top="10px",
                      width="100%", class_name="ax-histseg"),
            padding="16px 16px 8px",
        ),
        rx.cond(AxeState.history.length() > 0, rx.box(rx.foreach(AxeState.history, row), padding="0 8px 8px"),
                rx.text("No scans yet. Start one on the left.", size="2", color=MUTED, padding="8px 16px 16px")),
        rx.cond(AxeState.history_more,
                rx.box(rx.button("Show more", variant="ghost", size="1", on_click=AxeState.show_more_history, type="button"),
                       padding="0 16px 12px")),
        id="axe-history", scroll_margin_top="calc(var(--portal-header-height,52px) + 16px)",
        on_mount=scroll_to_fragment("axe-history"),
    )


def trend_card() -> rx.Component:
    """Violations per scan, oldest to newest, for the scan shown's project and
    environment. Each bar has its count on top and its date below; the scan
    shown is highlighted, a clean scan is a green baseline, and any bar opens
    that scan."""
    def bar(b: TrendBar) -> rx.Component:
        return rx.tooltip(
            rx.link(
                rx.box(
                    rx.text(b.violations, class_name=rx.cond(b.current, "ax-tv on", "ax-tv")),
                    rx.box(class_name=rx.cond(b.zero, "ax-tb zero", rx.cond(b.current, "ax-tb on", "ax-tb")),
                           style={"height": rx.cond(b.zero, "3px", b.height)}),
                    class_name="ax-tcol",
                ),
                rx.text(b.label, class_name=rx.cond(b.current, "ax-tl on", "ax-tl")),
                href="/accessibility?scan=" + b.id.to_string(), class_name="ax-tslot",
                aria_label=b.label + " " + b.time + ": " + b.violations.to_string() + " violations",
            ),
            content=b.label + ", " + b.time + " UTC · " + b.violations.to_string() + " violations, "
            + b.elements.to_string() + " elements",
        )

    return rx.cond(AxeState.trend.length() > 1, panel(
        rx.hstack(
            rx.text("Violations over time", size="2", weight="bold"),
            rx.spacer(),
            rx.badge(AxeState.trend_note, color_scheme=AxeState.trend_color, variant="soft", size="1",
                     white_space="nowrap", flex_shrink="0"),
            align="center", width="100%", spacing="2",
        ),
        rx.text(AxeState.trend_title, " · last ", AxeState.trend.length(), " scans", size="1", color=MUTED),
        rx.cond(
            AxeState.trend_peak > 0,
            rx.box(
                rx.box(rx.text(AxeState.trend_peak, class_name="ax-tax"), rx.text("0", class_name="ax-tax"),
                       class_name="ax-taxis", aria_hidden="true"),
                rx.box(rx.foreach(AxeState.trend, bar), class_name="ax-tbars", role="group",
                       aria_label="Violations in the last scans; select one to open it"),
                class_name="ax-tchart",
            ),
            rx.box(
                rx.box(rx.foreach(AxeState.trend, bar), class_name="ax-tbars flat", role="group",
                       aria_label="No violations in the last scans; select one to open it"),
                rx.hstack(rx.icon("circle-check", size=14, color="var(--green-10)"),
                          rx.text("No violations in any of these scans.", size="1", color="var(--green-11)"),
                          spacing="1", align="center", justify="center", class_name="ax-tclean"),
                class_name="ax-tchart flat",
            ),
        ),
        rx.hstack(
            rx.hstack(rx.box(class_name="ax-tkey on"), rx.text("this scan", size="1", color=MUTED), spacing="1", align="center"),
            rx.hstack(rx.box(class_name="ax-tkey zero"), rx.text("no violations", size="1", color=MUTED), spacing="1",
                      align="center"),
            rx.spacer(),
            rx.text("select a bar to open it", size="1", color=MUTED),
            spacing="3", align="center", width="100%", margin_top="8px", wrap="wrap",
        ),
        padding="16px",
    ))


def how_card() -> rx.Component:
    return panel(
        rx.text("How this works", size="2", weight="bold"),
        rx.el.ol(
            rx.el.li("The portal queues the scan; a scan runner opens each page in headless Chromium, signed in as the project's test user if needed."),
            rx.el.li("axe-core runs inside the page: the same engine as the CI accessibility suite."),
            rx.el.li("Results are saved with the scan, so its report can be downloaded again later."),
            class_name="ax-how",
        ),
        rx.callout("Automated rules catch about 30–40% of WCAG issues. Keyboard and screen-reader checks still need a person.",
                   icon="info", color_scheme="amber", size="1", margin_top="10px"),
        padding="16px",
    )


def site_dialog() -> rx.Component:
    """Admin only: save a set of URLs as a dropdown entry, with a base URL per
    environment and page paths. The form re-mounts per site (key) so its
    defaults load fresh."""
    def site_row(s) -> rx.Component:
        return rx.hstack(
            rx.vstack(rx.text(s["name"], size="2", weight="medium"),
                      rx.text(s["pages"], " page(s) · ", s["envs"], size="1", color=MUTED), spacing="0", flex="1", min_width="0"),
            rx.button("Edit", on_click=AxeState.open_site_dialog(s["id"].to(int)), size="1", variant="soft", type="button"),
            rx.alert_dialog.root(
                rx.alert_dialog.trigger(rx.icon_button(rx.icon("trash-2", size=13), size="1", variant="ghost", color_scheme="red",
                                                       aria_label="Delete " + s["name"], type="button")),
                rx.alert_dialog.content(
                    rx.alert_dialog.title("Delete " + s["name"] + "?"),
                    rx.alert_dialog.description("It leaves the Project list. Its past scans stay in history.", size="2"),
                    rx.hstack(rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
                              rx.alert_dialog.action(rx.button("Delete", color_scheme="red",
                                                               on_click=AxeState.delete_site(s["id"].to(int)))),
                              justify="end", spacing="2", margin_top="12px"),
                    max_width="420px",
                ),
            ),
            align="center", spacing="2", width="100%", class_name="ax-siterow",
        )

    def env_input(env: str) -> rx.Component:
        return rx.hstack(
            rx.badge(env, variant="soft", color_scheme="gray", width="44px", justify_content="center"),
            rx.input(name=env, default_value=AxeState.site_form[env], placeholder=f"https://myapp.{env}.example.com",
                     flex="1", class_name="ax-mono", aria_label=f"{env} base URL"),
            spacing="2", align="center", width="100%",
        )

    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(AxeState.site_edit_id > 0, "Edit saved site", "Saved sites")),
            rx.dialog.description("Save a set of URLs as an entry in the Project list, so you don't retype them. "
                                  "Admins only: other people don't see these entries or their scans.", size="2", color=MUTED),
            rx.cond(AxeState.sites.length() > 0,
                    rx.vstack(rx.foreach(AxeState.sites, site_row), spacing="0", width="100%", margin_top="12px",
                              class_name="ax-sitelist")),
            rx.form(
                rx.vstack(
                    rx.text(rx.cond(AxeState.site_edit_id > 0, "Editing", "Add a site"), size="2", weight="bold",
                            margin_top="10px"),
                    rx.input(name="name", default_value=AxeState.site_form["name"], placeholder="Name, e.g. Help Center",
                             width="100%", aria_label="Site name"),
                    rx.text("Base URL per environment (leave out the ones it doesn't have)", size="1", color=MUTED),
                    *[env_input(e) for e in ax.ENVS],
                    rx.text("Pages: one per line, Name | /path", size="1", color=MUTED),
                    rx.text_area(name="pages", default_value=AxeState.site_form["pages"], rows="5", width="100%",
                                 class_name="ax-mono", aria_label="Pages",
                                 placeholder="Home | /\nSettings | /settings\nSearch | /search?q=okta"),
                    rx.callout("Saved sites scan signed out. Prod stays public pages only.", icon="info", size="1",
                               color_scheme="gray", width="100%"),
                    rx.cond(AxeState.site_form_error != "",
                            rx.callout(AxeState.site_form_error, icon="triangle_alert", color_scheme="red", size="1", width="100%")),
                    rx.hstack(
                        rx.cond(AxeState.site_edit_id > 0,
                                rx.button("New site instead", on_click=AxeState.open_site_dialog(0), variant="ghost",
                                          type="button", size="2")),
                        rx.spacer(),
                        rx.button("Close", on_click=AxeState.close_site_dialog, variant="soft", color_scheme="gray",
                                  type="button"),
                        rx.button(rx.icon("save", size=14), rx.cond(AxeState.site_edit_id > 0, "Save changes", "Save site"),
                                  type="submit"),
                        width="100%", spacing="2", margin_top="4px",
                    ),
                    spacing="2", width="100%",
                ),
                on_submit=AxeState.save_site, reset_on_submit=False, key=AxeState.site_edit_id.to_string(),
            ),
            max_width="560px",
        ),
        open=AxeState.site_dialog_open,
        on_open_change=AxeState.set_site_dialog_open,
    )


def preview_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.hstack(
                rx.dialog.title("Report preview", size="3", margin="0"),
                rx.spacer(),
                rx.button(rx.icon("download", size=14), "Download", on_click=AxeState.download("html"), size="1"),
                rx.dialog.close(rx.icon_button(rx.icon("x", size=14), variant="soft", color_scheme="gray", size="1",
                                               aria_label="Close preview")),
                align="center", spacing="2", padding="12px 16px", border_bottom="1px solid var(--gray-a5)",
            ),
            # Sandboxed: the report is static HTML; no scripts, links open in a new tab.
            rx.el.iframe(src_doc=AxeState.preview_html, title="Accessibility report preview", class_name="ax-frame",
                         sandbox="allow-popups allow-popups-to-escape-sandbox"),
            max_width="1100px", width="94vw", padding="0", overflow="hidden",
        ),
        open=AxeState.preview_open,
        on_open_change=AxeState.set_preview_open,
    )


def accessibility_tab() -> rx.Component:
    return wide_page(
        rx.el.style(AX_CSS),
        preview_dialog(),
        site_dialog(),
        hero(),
        rx.hstack(
            rx.link("Run a scan", href="/accessibility#axe-run"),
            rx.link("Recent scans", href="/accessibility#axe-history"),
            spacing="4", margin_y="3", aria_label="AxeScan sections",
        ),
        rx.cond(
            UserState.signed_in,
            two_columns(
                main=[rx.cond(AxeState.scan_notice != "", rx.callout(
                          rx.vstack(
                              rx.text(AxeState.scan_notice, size="2"),
                              rx.cond(AxeState.requested_report_link != "",
                                      rx.link("Open the requested scan's HTML report", href=AxeState.requested_report_link,
                                              is_external=True, reload_document=True)),
                              spacing="2",
                          ),
                          icon="info", color_scheme="amber", width="100%", role="status",
                      )),
                      rx.box(rx.cond(AxeState.running, scanning_card(), scan_form()),
                             id="axe-run", width="100%",
                             scroll_margin_top="calc(var(--portal-header-height,52px) + 16px)",
                             on_mount=scroll_to_fragment("axe-run")),
                      rx.cond((AxeState.scan_id > 0) & ~AxeState.running, results_card()),
                      activity_card()],
                side=[history_card(), trend_card(), how_card()],
            ),
            # Not "Sign in" to someone whose identity hasn't arrived yet.
            rx.cond(UserState.user_checked,
                    rx.callout("Sign in to the portal to run accessibility scans.", icon="lock", color_scheme="gray"),
                    page_loader("Checking your sign-in…")),
        ),
    )


# Colours come from ui.scale_vars (--c3/--c6/--c9/--c11) on each element.
AX_CSS = """
.ax-group{padding:18px;border-bottom:1px solid var(--gray-a4)}
.ax-indent{margin-left:30px}
@media(max-width:640px){.ax-indent{margin-left:0}}
.ax-step-n{width:22px;height:22px;border-radius:50%;background:var(--accent-3);color:var(--accent-11);font-size:12px;font-weight:700}
.ax-label{display:block;font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--gray-10);margin-bottom:6px}
.ax-pages{margin-top:6px;border:1px solid var(--gray-a5);border-radius:10px;overflow:hidden}
.ax-empty{display:block;padding:14px}
.ax-page{display:flex;align-items:center;gap:12px;padding:10px 12px;border-bottom:1px solid var(--gray-a4)}
.ax-page:last-child{border-bottom:0}
.ax-page.off{opacity:.55}
.ax-mono{font-family:var(--code-font-family)}
.ax-ellipsis{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.ax-switch{display:inline-flex;align-items:center;gap:8px;cursor:pointer}
.ax-foot{padding:14px 18px;background:var(--gray-a2);border-radius:0 0 10px 10px}
.ax-live{width:10px;height:10px;border-radius:50%;background:var(--blue-9);box-shadow:0 0 0 4px var(--blue-a4);animation:ax-pulse 1.4s infinite}
@keyframes ax-pulse{50%{box-shadow:0 0 0 7px var(--blue-a2)}}
@media(prefers-reduced-motion:reduce){.ax-live{animation:none}}
.ax-steprow{padding:7px 0;border-bottom:1px dashed var(--gray-a4)}
.ax-steprow:last-child{border-bottom:0}
.ax-log{margin:12px 0 0;padding:10px 12px;border-radius:8px;background:var(--gray-a3);font-family:var(--code-font-family);
  font-size:11.5px;line-height:1.6;color:var(--gray-11);white-space:pre-wrap;word-break:break-word;min-height:40px}
.ax-kpi{position:relative;overflow:hidden;padding:12px 14px;border:1px solid var(--gray-a5);border-radius:10px;background:var(--color-panel-solid);min-width:0}
.ax-kpi::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--c9)}
.ax-impbar{display:flex;height:10px;border-radius:99px;overflow:hidden;margin-top:6px;background:var(--gray-a3);gap:2px}
.ax-seg{height:100%;background:var(--c9)}
.ax-dot{width:9px;height:9px;border-radius:3px;background:var(--c9)}
.ax-toolbar{padding:14px 18px;border-top:1px solid var(--gray-a4);border-bottom:1px solid var(--gray-a4);margin-top:12px}
.ax-rule{border-bottom:1px solid var(--gray-a4)}
.ax-rule-sum{display:flex;align-items:center;gap:12px;padding:12px 18px;cursor:pointer;list-style:none;position:relative}
.ax-rule-sum::-webkit-details-marker,.ax-coll-sum::-webkit-details-marker{display:none}
.ax-rule-sum::before{content:"";position:absolute;left:0;top:10px;bottom:10px;width:3px;border-radius:0 3px 3px 0;background:var(--c9)}
.ax-rule-sum:hover{background:var(--gray-a2)}
.ax-rule-sum:focus-visible,.ax-coll-sum:focus-visible{outline:2px solid var(--accent-8);outline-offset:-2px}
.ax-chev{flex-shrink:0;color:var(--gray-10);transition:transform .15s}
details[open]>summary .ax-chev{transform:rotate(90deg)}
.ax-rule-body{padding:4px 18px 18px 46px}
@media(max-width:640px){.ax-rule-body{padding-left:18px}.ax-hide-sm{display:none!important}}
.ax-node{padding:10px;border:1px solid var(--gray-a5);border-radius:8px;background:var(--gray-a2);width:100%;min-width:0}
.ax-snippet{margin:6px 0 4px;padding:8px 10px;border-radius:6px;background:var(--gray-a3);font-family:var(--code-font-family);
  font-size:11.5px;white-space:pre-wrap;word-break:break-all;color:var(--gray-12);max-height:120px;overflow:auto}
.ax-fixes{margin:0;padding-left:18px;display:grid;gap:4px}
.ax-coll{border-top:1px solid var(--gray-a4)}
.ax-coll-sum{display:flex;align-items:center;gap:8px;padding:12px 18px;cursor:pointer;list-style:none}
.ax-checks{padding:0 18px 12px 44px;max-height:320px;overflow:auto}
.ax-check{padding:5px 0;border-bottom:1px dashed var(--gray-a4)}
.ax-histseg{grid-auto-columns:minmax(0,1fr)!important}
.ax-sitelist{border:1px solid var(--gray-a5);border-radius:10px;max-height:220px;overflow-y:auto}
.ax-siterow{padding:8px 10px;border-bottom:1px solid var(--gray-a4)}
.ax-siterow:last-child{border-bottom:0}
.ax-activity{padding:10px 2px;border-bottom:1px solid var(--gray-a4)}
.ax-activity:last-child{border-bottom:0}
.ax-activity-list{max-height:520px;overflow-y:auto}
.ax-activity-detail{overflow-wrap:anywhere}
.ax-disclose{display:flex;align-items:center;gap:6px;background:none;border:0;padding:4px 0;color:var(--gray-11);cursor:pointer}
.ax-disclose:hover{color:var(--gray-12)}
.ax-cookies{padding:10px 12px;border:1px dashed var(--amber-6);border-radius:8px;background:var(--amber-2)}
.ax-hostpick{height:32px;border-radius:6px;border:1px solid var(--gray-7);background:var(--gray-2);color:var(--gray-12);padding:0 8px}
.ax-histseg .rt-SegmentedControlItemLabel{padding:0 4px;overflow:hidden;text-overflow:ellipsis}
.ax-hist{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:8px;width:100%;padding:9px 10px;border-radius:8px;cursor:pointer}
.ax-hist:hover{background:var(--gray-a3)}
.ax-hist.on{background:var(--accent-a3)}
.ax-hist:focus-visible{outline:2px solid var(--accent-8)}
.ax-tchart{display:grid;grid-template-columns:auto minmax(0,1fr);gap:8px;margin-top:14px}
.ax-tchart.flat{display:block}
.ax-taxis{display:flex;flex-direction:column;justify-content:space-between;height:120px;padding-bottom:1px}
.ax-tax{font-size:10px;line-height:1;color:var(--gray-9);text-align:right;font-variant-numeric:tabular-nums}
.ax-tbars{display:flex;align-items:flex-end;justify-content:space-around;gap:4px;height:120px;min-width:0;
  border-bottom:1px solid var(--gray-a6);
  background:linear-gradient(to top,transparent calc(50% - .5px),var(--gray-a3) calc(50% - .5px),var(--gray-a3) calc(50% + .5px),transparent calc(50% + .5px))}
.ax-tbars.flat{height:44px;background:none}
.ax-tslot{all:unset;box-sizing:border-box;flex:1 1 0;min-width:0;max-width:52px;height:100%;display:flex;
  flex-direction:column;align-items:center;cursor:pointer;position:relative}
.ax-tslot:hover .ax-tb{filter:brightness(1.25)}
.ax-tslot:hover .ax-tv{color:var(--gray-12)}
.ax-tslot:focus-visible{outline:2px solid var(--accent-8);outline-offset:2px;border-radius:4px}
.ax-tcol{flex:1;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:3px}
.ax-tv{font-size:11px;font-weight:600;line-height:1;color:var(--gray-10);font-variant-numeric:tabular-nums}
.ax-tv.on{color:var(--orange-11)}
.ax-tb{width:min(100%,26px);border-radius:4px 4px 0 0;background:var(--gray-7);transition:height .25s ease}
.ax-tb.on{background:linear-gradient(to top,var(--orange-9),var(--amber-9))}
.ax-tb.zero{width:min(100%,26px);background:var(--green-9);border-radius:2px}
.ax-tl{position:absolute;top:100%;margin-top:6px;font-size:10px;line-height:1.2;color:var(--gray-9);white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;max-width:100%}
.ax-tl.on{color:var(--gray-12);font-weight:600}
.ax-tbars + .ax-tclean,.ax-tchart .ax-tbars{margin-bottom:22px}
.ax-tclean{margin-top:6px}
.ax-tkey{width:10px;height:10px;border-radius:2px;background:var(--gray-7)}
.ax-tkey.on{background:var(--orange-9)}
.ax-tkey.zero{background:var(--green-9);height:3px}
.ax-how{margin:8px 0 0;padding-left:18px;list-style:decimal;font-size:13px;line-height:1.7;color:var(--gray-11)}
.ax-frame{width:100%;height:75vh;border:0;background:#fff;display:block}
"""
