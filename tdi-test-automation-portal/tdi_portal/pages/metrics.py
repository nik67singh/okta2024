"""Metrics tab: traffic, CPU, memory and scaling of each project's services, from Grafana Cloud.

The platform EKS clusters send their metrics to Grafana Cloud; grafana.py reads
them back. Scoped like the Dashboard: a User sees the projects their teams own,
an Admin sees all, and access is re-checked in every handler.
"""

import asyncio
import time
from typing import Any

import reflex as rx

from tdi_portal import grafana
from tdi_portal.auth import UserState
from tdi_portal.pages.dashboard import (
    AXIS_LINE, GRID, MUTED, PALETTE, TICK, TOOLTIP, _project_label, card_head, dash_card, empty_note, filter_select,
    link_button, project_label, small_table,
)
from tdi_portal.roles import team_for_project
from tdi_portal.ui import COMPACT, GRAD_TEXT, HERO, HERO_BADGE, PANEL, wide_page

DEFAULT_ENV = "prod"
DEFAULT_RANGE = "6h"
RANGE_LABELS = {key: label for key, label, _, _ in grafana.RANGES}
RANGE_SECONDS = {key: seconds for key, _, seconds, _ in grafana.RANGES}
CHARTS = grafana.RANGED  # every chart on the tab, by its grafana.queries() key

# The page's tabs, as in Grafana's namespace view, and the page of Grafana's
# Kubernetes app each one's "Open in Grafana" goes to. Traffic is counted at
# the Istio sidecars, closest to Grafana's Network page; autoscalers have no
# page of their own there, so Scaling goes to the overview.
TABS = (("overview", "Overview"), ("traffic", "Traffic"), ("cpu", "CPU"), ("memory", "Memory"), ("scaling", "Scaling"))
GRAFANA_PAGES = {"overview": "overview", "traffic": "network", "cpu": "cpu", "memory": "memory", "scaling": "overview"}

# The Overview tab's headline numbers: (key, icon, colour, label).
TILES = (
    ("requests", "arrow-left-right", "blue", "Requests per second"),
    ("errors", "circle-alert", "red", "Error rate (5xx)"),
    ("latency", "timer", "amber", "Latency p95"),
    ("cpu", "cpu", "blue", "CPU"),
    ("memory", "memory-stick", "violet", "Memory"),
    ("restarts", "rotate-ccw", "orange", "Restarts"),
    ("oom", "triangle-alert", "red", "OOM-killed pods"),
    ("at_max", "layers", "teal", "Autoscalers at max"),
)
NO_TILES = {key: {"value": "—", "note": "", "alert": ""} for key, _, _, _ in TILES}


def _colored(series: list[dict], taken: dict[str, str]) -> list[dict]:
    """Give each line a palette colour, keeping a service's colour from the
    other charts (`taken`) so it looks the same in all of them. A chart has at most
    MAX_LINES (= len(PALETTE)) lines, so a free colour is always left."""
    used = {taken[s["name"]] for s in series if s["name"] in taken}
    free = iter(c for c in PALETTE if c not in used)
    colored = []
    for s in series:
        color = taken.get(s["name"]) or next(free)
        taken[s["name"]] = color
        colored.append({**s, "color": color})
    return colored


def _amount(value: float | None, digits: int) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _percent(used: float | None, of: float | None) -> str:
    return "—" if used is None or not of else f"{100 * used / of:.0f}%"


def _with_unit(value: float | None, digits: int, unit: str) -> str:
    return "—" if value is None else f"{value:.{digits}f}{unit}"


def _usage_row(u: dict) -> dict[str, str]:
    return {
        "service": u["service"],
        "cpu": _amount(u["cpu"], 3),
        "cpu_request": _amount(u["cpu_request"], 3),
        "cpu_pct": _percent(u["cpu"], u["cpu_request"]),
        "throttled": _with_unit(u["throttled"], 0, "%"),
        "memory": _amount(u["memory"], 0),
        "memory_limit": _amount(u["memory_limit"], 0),
        "memory_pct": _percent(u["memory"], u["memory_limit"]),
        "restarts": _amount(u["restarts"], 0),
        "oom_pods": str(int(u["oom_pods"])),
    }


def _traffic_row(t: dict) -> dict[str, str]:
    return {
        "service": t["service"],
        "rps": _amount(t["rps"], 2),
        "errors": _with_unit(t["errors"], 1, "%"),
        "p50": _with_unit(t["p50"], 0, " ms"),
        "p95": _with_unit(t["p95"], 0, " ms"),
        "p99": _with_unit(t["p99"], 0, " ms"),
    }


def _scaling_row(h: dict) -> dict[str, str]:
    current, top = h["current"], h["max"]
    if current is None or top is None:
        headroom = "—"
    elif current >= top:
        headroom = "At max"
    else:
        headroom = f"{top - current:.0f} more"
    return {
        "name": h["name"],
        "current": _amount(current, 0),
        "min": _amount(h["min"], 0),
        "max": _amount(top, 0),
        "headroom": headroom,
    }


def _tiles(data: dict) -> dict[str, dict[str, str]]:
    """The Overview tab's numbers across the project's services. "alert" is "1"
    for one worth a look: any 5xx share of 1% or more, restarts, OOM kills or
    an autoscaler at its max."""
    traffic, usage, scaling = data["traffic"], data["usage"], data["scaling"]
    rps = sum(t["rps"] or 0 for t in traffic)
    # Each service's 5xx share weighted by its traffic: the share of all requests.
    errors = sum((t["rps"] or 0) * (t["errors"] or 0) for t in traffic) / rps if rps else None
    p95 = max((t["p95"] for t in traffic if t["p95"] is not None), default=None)
    # Usage against requests and limits only where a service has them.
    cpu = [(u["cpu"] or 0, u["cpu_request"]) for u in usage if u["cpu_request"]]
    memory = [(u["memory"] or 0, u["memory_limit"]) for u in usage if u["memory_limit"]]
    restarts = sum(u["restarts"] or 0 for u in usage)
    oom = sum(u["oom_pods"] or 0 for u in usage)
    at_max = sum(h["current"] is not None and h["max"] is not None and h["current"] >= h["max"] for h in scaling)

    def tile(value: str, note: str, alert: bool = False) -> dict[str, str]:
        return {"value": value, "note": note, "alert": "1" if alert else ""}

    return {
        "requests": tile(f"{rps:.2f}", f"across {len(traffic)} service" + ("" if len(traffic) == 1 else "s")),
        "errors": tile(_with_unit(errors, 1, "%"), "of all requests", errors is not None and errors >= 1),
        "latency": tile(_with_unit(p95, 0, " ms"), "the slowest service"),
        "cpu": tile(_percent(sum(c for c, _ in cpu), sum(r for _, r in cpu)), "of CPU requests in use"),
        "memory": tile(_percent(sum(m for m, _ in memory), sum(limit for _, limit in memory)), "of memory limits in use"),
        "restarts": tile(f"{restarts:.0f}", "container restarts in the range", restarts >= 1),
        "oom": tile(f"{oom:.0f}", "pods whose last stop was out of memory", oom >= 1),
        "at_max": tile(f"{at_max} of {len(scaling)}", "more load queues instead of adding pods", at_max >= 1),
    }


def _window_label(start: int, end: int) -> str:
    """A window moved back in time, e.g. "Nov 16 08:00 – 14:00" (UTC)."""
    first, last = time.gmtime(start), time.gmtime(end)
    same_day = first[:3] == last[:3]
    return f"{time.strftime('%b %d %H:%M', first)} – {time.strftime('%H:%M' if same_day else '%b %d %H:%M', last)}"


class MetricsState(rx.State):
    allowed_projects: list[str] = []  # projects this user may see that have metrics
    access_checked: bool = False
    signed_in: bool = False
    configured: bool = False
    project: str = ""
    env: str = DEFAULT_ENV
    range_key: str = DEFAULT_RANGE
    # Where the window ends (unix seconds) once it's moved back in time; 0 is
    # "up to now", as for Grafana's quick ranges.
    end_at: int = 0
    tab: str = "overview"
    loading: bool = False
    loaded: bool = False
    loaded_at: str = ""
    error: str = ""
    # Per chart (keys: CHARTS). Every key is always present, so the page never reads a missing one.
    chart_rows: dict[str, list[dict[str, Any]]] = {name: [] for name in CHARTS}
    chart_series: dict[str, list[dict[str, str]]] = {name: [] for name in CHARTS}
    chart_hidden: dict[str, int] = {name: 0 for name in CHARTS}
    usage_rows: list[dict[str, str]] = []
    traffic_rows: list[dict[str, str]] = []
    scaling_rows: list[dict[str, str]] = []
    tiles: dict[str, dict[str, str]] = NO_TILES  # keys: TILES, always all present

    # ---- access: the same rule as the Dashboard and Performance tabs ----

    async def _allowed(self) -> list[str]:
        """Projects with metrics this user may see, from their current grants
        (re-read from the database, so access changed on the Access tab applies at once)."""
        user = await self.get_state(UserState)
        user.refresh_grants()
        self.signed_in = bool(user.email)
        return [p for p in grafana.NAMESPACES if user.can_see_team(team_for_project(p))]

    def _rescope(self, allowed: list[str]):
        """Keep the selection on a project this user may see, and drop the data
        shown for one they no longer may."""
        self.allowed_projects, self.access_checked = allowed, True
        if self.project not in allowed:
            self.project = allowed[0] if allowed else ""
            self._clear()

    def _clear(self):
        self.chart_rows = {name: [] for name in CHARTS}
        self.chart_series = {name: [] for name in CHARTS}
        self.chart_hidden = {name: 0 for name in CHARTS}
        self.usage_rows, self.traffic_rows, self.scaling_rows = [], [], []
        self.tiles = NO_TILES
        self.loaded, self.loaded_at, self.error = False, "", ""

    def _apply(self, data: dict):
        taken: dict[str, str] = {}
        self.chart_rows = {name: data[name]["rows"] for name in CHARTS}
        self.chart_series = {name: _colored(data[name]["series"], taken) for name in CHARTS}
        self.chart_hidden = {name: data[name]["hidden"] for name in CHARTS}
        self.usage_rows = [_usage_row(u) for u in data["usage"]]
        self.traffic_rows = [_traffic_row(t) for t in data["traffic"]]
        self.scaling_rows = [_scaling_row(h) for h in data["scaling"]]
        self.tiles = _tiles(data)
        self.loaded, self.loaded_at = True, time.strftime("%H:%M UTC", time.gmtime())

    @rx.var
    def no_access(self) -> bool:
        return self.access_checked and not self.allowed_projects

    @rx.var
    def env_options(self) -> list[str]:
        return list(grafana.CLUSTERS)

    @rx.var
    def range_label(self) -> str:
        """"Last 6 hours", or the window's own times once it's moved back."""
        if not self.end_at:
            return RANGE_LABELS.get(self.range_key, "")
        return _window_label(self.end_at - RANGE_SECONDS.get(self.range_key, 0), self.end_at)

    @rx.var
    def is_live(self) -> bool:
        return not self.end_at

    @rx.var
    def can_zoom_out(self) -> bool:
        return self.range_key != grafana.RANGES[-1][0]

    @rx.var
    def grafana_href(self) -> str:
        """The same project, env, window and tab in Grafana's Kubernetes app."""
        if self.project not in grafana.NAMESPACES or self.range_key not in RANGE_SECONDS:
            return ""
        return grafana.k8s_app_url(self.project, self.env, GRAFANA_PAGES.get(self.tab, "overview"),
                                   RANGE_SECONDS[self.range_key], self.end_at or None)

    # ---- loading ----

    @rx.event
    async def load_page(self):
        self.configured = grafana.is_configured()
        self._rescope(await self._allowed())
        if self.configured and self.project and not self.loaded:
            return MetricsState.load

    @rx.event
    def refresh(self):
        return MetricsState.load

    @rx.event(background=True)
    async def load(self):
        owns_load = False
        try:
            async with self:
                if self.loading:
                    return  # the running load sees a changed selection and loads again
                try:
                    self._rescope(await self._allowed())
                except Exception as e:  # noqa: BLE001 - e.g. a database error: say so, stay retryable
                    self.error = f"Couldn't check your access: {type(e).__name__}"
                    return
                if not (self.configured and self.project):
                    return
                self.loading = owns_load = True
                wanted = (self.project, self.env, self.range_key, self.end_at)
            try:
                data = await asyncio.get_running_loop().run_in_executor(
                    None, lambda: grafana.project_metrics(*wanted[:3], end=wanted[3] or None))
                failure = ""
            except grafana.GrafanaError as e:
                data, failure = None, str(e)
            except Exception as e:  # noqa: BLE001 - e.g. the secret can't be read: show it, keep the page working
                data, failure = None, f"Couldn't load metrics: {type(e).__name__}"
            async with self:
                self._rescope(await self._allowed())
                if (self.project, self.env, self.range_key, self.end_at) != wanted:
                    # The selection changed (or access was removed) during the fetch.
                    return MetricsState.load
                if data is not None:
                    self._apply(data)
                self.error = failure
        finally:
            # Navigation can cancel on-load tasks; the next visit must be able to retry.
            if owns_load:
                async with self:
                    self.loading = False

    # ---- filters: each re-reads the user's grants first ----

    @rx.event
    async def set_project(self, value: str):
        self._rescope(await self._allowed())
        if value in self.allowed_projects and value != self.project:
            self.project = value
            self._clear()
            return MetricsState.load

    @rx.event
    async def set_env(self, value: str):
        self._rescope(await self._allowed())
        if value in grafana.CLUSTERS and value != self.env:
            self.env = value
            self._clear()
            return MetricsState.load

    @rx.event
    async def set_range(self, value: str):
        """A quick range: the last `value` up to now, as in Grafana."""
        self._rescope(await self._allowed())
        if value in RANGE_LABELS and (value != self.range_key or self.end_at):
            self.range_key, self.end_at = value, 0
            self._clear()
            return MetricsState.load

    @rx.event
    async def shift(self, direction: int):
        """Grafana's « and »: the window moves back (-1) or forward (1) by half its
        length. Forward stops at now, where the window follows the clock again."""
        self._rescope(await self._allowed())
        now = int(time.time())
        end = (self.end_at or now) + direction * RANGE_SECONDS[self.range_key] // 2
        end_at = 0 if end >= now else end
        if end_at != self.end_at:
            self.end_at = end_at
            self._clear()
            return MetricsState.load

    @rx.event
    async def zoom_out(self):
        """Grafana's zoom out: the next longer quick range, around the same middle
        (up to now when that would end later)."""
        self._rescope(await self._allowed())
        keys = list(RANGE_SECONDS)
        i = keys.index(self.range_key)
        if i + 1 == len(keys):
            return
        now = int(time.time())
        seconds, longer = RANGE_SECONDS[keys[i]], RANGE_SECONDS[keys[i + 1]]
        end = (self.end_at or now) - seconds // 2 + longer // 2
        self.range_key, self.end_at = keys[i + 1], 0 if end >= now else end
        self._clear()
        return MetricsState.load

    @rx.event
    def set_tab(self, value: str):
        # Every tab shows the same loaded data, so switching fetches nothing.
        if value in dict(TABS):
            self.tab = value


# ---- UI ----

def time_button(icon: str, label: str, on_click, disabled=False) -> rx.Component:
    return rx.icon_button(rx.icon(icon, size=15), on_click=on_click, disabled=disabled, variant="soft",
                          color_scheme="gray", aria_label=label, title=label)


def quick_range(key: str, label: str) -> rx.Component:
    chosen = MetricsState.is_live & (MetricsState.range_key == key)
    return rx.popover.close(
        rx.button(
            label, rx.spacer(), rx.cond(chosen, rx.icon("check", size=14)),
            on_click=MetricsState.set_range(key),
            variant=rx.cond(chosen, "soft", "ghost"), color_scheme="gray", size="2", width="100%",
            style={"justify_content": "flex-start", "margin": "0"},
        )
    )


def time_picker() -> rx.Component:
    """Grafana's time controls: « and » move the window back and forward by half
    its length, the range opens the quick ranges, and zoom out widens it."""
    return rx.hstack(
        time_button("chevrons-left", "Move back in time", MetricsState.shift(-1)),
        rx.popover.root(
            rx.popover.trigger(
                rx.button(rx.icon("clock", size=15), MetricsState.range_label, rx.icon("chevron-down", size=14),
                          variant="soft", color_scheme="gray", aria_label="Time range")),
            rx.popover.content(
                rx.vstack(
                    rx.text("Quick ranges", size="1", weight="medium", color=MUTED, padding="0 8px 4px"),
                    *[quick_range(key, label) for key, label, _, _ in grafana.RANGES],
                    rx.text("Times are UTC. « and » move the window by half its length.",
                            size="1", color=MUTED, padding="6px 8px 0", max_width="220px"),
                    spacing="1", align="stretch",
                ),
                side="bottom", align="start", style={"padding": "8px"},
            ),
        ),
        time_button("chevrons-right", "Move forward in time", MetricsState.shift(1), MetricsState.is_live),
        time_button("zoom-out", "Zoom out", MetricsState.zoom_out, ~MetricsState.can_zoom_out),
        spacing="1", align="center",
    )


def filters() -> rx.Component:
    return rx.hstack(
        filter_select(MetricsState.allowed_projects, MetricsState.project, MetricsState.set_project,
                      "All projects", "", project_label, aria_label="Project"),
        filter_select(MetricsState.env_options, MetricsState.env, MetricsState.set_env,
                      "All envs", "", lambda e: e.upper(), aria_label="Environment"),
        time_picker(),
        rx.spacer(),
        rx.cond(
            MetricsState.loading,
            rx.hstack(rx.spinner(size="1"), rx.text("Loading…", size="2", color=MUTED), align="center", spacing="2"),
            rx.cond(MetricsState.loaded_at != "", rx.text("Updated " + MetricsState.loaded_at, size="2", color=MUTED)),
        ),
        rx.button(rx.icon("refresh-cw", size=14), "Refresh", on_click=MetricsState.refresh,
                  loading=MetricsState.loading, disabled=~MetricsState.configured, variant="soft"),
        align="center", wrap="wrap", spacing="3", width="100%",
        # Sticky under the top bar, as on the Dashboard; with the two-row header it scrolls.
        style={"position": "sticky", "top": "var(--portal-header-height,52px)", "z_index": "20", "padding": "10px 0",
               "background": "color-mix(in srgb,var(--color-background) 88%,transparent)",
               "backdrop_filter": "blur(8px)", COMPACT: {"position": "static"}},
    )


def hero() -> rx.Component:
    return rx.box(
        # One box, so all of it sits in the hero grid's first column.
        rx.box(
            rx.badge(rx.icon("activity", size=12), "Insights · Metrics", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("How each service ", rx.el.span("is doing", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Traffic, errors and latency, CPU and memory against requests and limits, restarts, and how "
                    "close each service is to its autoscaling ceiling, from the metrics the platform clusters send "
                    "to Grafana Cloud.",
                    size="3", opacity="0.88", max_width="560px"),
        ),
        style=HERO,
    )


def no_access_notice() -> rx.Component:
    """Signed out, or none of the user's team projects has metrics here."""
    return rx.box(
        rx.hstack(
            rx.center(rx.icon("lock", size=22), width="44px", height="44px", border_radius="12px",
                      background="var(--amber-3)", color="var(--amber-11)", flex_shrink="0"),
            rx.vstack(
                rx.cond(
                    MetricsState.signed_in,
                    rx.fragment(
                        rx.text("No projects to show yet", weight="bold", size="4"),
                        rx.text("You see the metrics of the teams you're a member of. Metrics cover "
                                + ", ".join(_project_label(p) for p in grafana.NAMESPACES)
                                + " so far. If you aren't on one of those teams, ask a portal admin to add you on "
                                "the Access tab.", size="2", color="var(--gray-11)"),
                    ),
                    rx.fragment(
                        rx.text("Sign in to see metrics", weight="bold", size="4"),
                        rx.text("Each project's metrics are shown to the team that owns it. Sign in with Okta to "
                                "see your team's.", size="2", color="var(--gray-11)"),
                    ),
                ),
                spacing="1",
            ),
            align="center", spacing="4",
        ),
        padding="24px", width="100%", **PANEL,
    )


def metric_chart(name: str, icon: str, color: str, title: str, unit: str, empty: str) -> rx.Component:
    """One line chart of CHARTS[name], one line per service."""
    rows, series, hidden = MetricsState.chart_rows[name], MetricsState.chart_series[name], MetricsState.chart_hidden[name]
    chart = rx.recharts.line_chart(
        rx.recharts.cartesian_grid(stroke=GRID, vertical=False),
        rx.foreach(series, lambda s: rx.recharts.line(
            data_key=s["key"], name=s["name"], unit=unit, stroke=s["color"], stroke_width=2, type_="monotone",
            dot=False, is_animation_active=False,
            # Without a fill, Recharts fills the hover dot with the line's own colour.
            active_dot={"r": 4, "stroke": "var(--gray-2)", "strokeWidth": 2},
        )),
        rx.recharts.x_axis(data_key="when", tick=TICK, tick_line=False, custom_attrs=AXIS_LINE, min_tick_gap=24),
        rx.recharts.y_axis(tick=TICK, tick_line=False, axis_line=False, width=56),
        rx.recharts.graphing_tooltip(**TOOLTIP, cursor={"stroke": "var(--gray-a7)"}),
        rx.recharts.legend(icon_type="plainline", custom_attrs={"wrapperStyle": {"fontSize": "12px", "color": "var(--gray-11)"}}),
        data=rows,
        height=240,
        width="100%",
        margin={"top": 10, "right": 16, "left": 0, "bottom": 0},
    )
    subtitle = rx.cond(
        hidden > 0,
        MetricsState.range_label + " · UTC · the " + str(grafana.MAX_LINES) + " highest shown",
        MetricsState.range_label + " · UTC",
    )
    return dash_card(
        icon, color, title, subtitle,
        rx.cond(
            MetricsState.loaded,
            rx.cond(rows.length() > 0, chart, empty_note(empty)),
            rx.skeleton(rx.box(height="240px"), loading=True, width="100%"),
        ),
    )


def latest_table(icon: str, title: str, subtitle: str, headers: list[str], rows, cells, empty: str) -> rx.Component:
    return dash_card(
        icon, "gray", title, subtitle,
        rx.cond(
            MetricsState.loaded,
            rx.cond(
                rows.length() > 0,
                rx.box(small_table(headers, rows, cells), overflow_x="auto", width="100%"),
                empty_note(empty),
            ),
            rx.skeleton(rx.box(height="120px"), loading=True, width="100%"),
        ),
    )


def chart_row(*charts) -> rx.Component:
    # Three across from lg (80em = 1280px); below that one per row, never two plus an orphan.
    return rx.grid(*charts, columns=rx.breakpoints(initial="1", lg=str(min(3, len(charts)))), spacing="4", width="100%")


def stat_tile(key: str, icon: str, color: str, label: str) -> rx.Component:
    tile = MetricsState.tiles[key]
    return rx.box(
        card_head(icon, color, label, tile["note"]),
        rx.cond(
            MetricsState.loaded,
            rx.text(tile["value"], size="7", weight="bold", letter_spacing="-0.02em", margin_top="12px",
                    color=rx.cond(tile["alert"] == "1", "var(--red-11)", "var(--gray-12)")),
            rx.skeleton(rx.box(height="36px"), loading=True, width="60%", margin_top="12px"),
        ),
        padding="16px", width="100%", min_width="0", **PANEL,
    )


NO_TRAFFIC = "No requests in this range (traffic is counted at each service's Istio sidecar)"
NO_DATA = "No data for this project in this range"
NO_AUTOSCALERS = "No autoscalers in this project"


def tab_intro(text: str) -> rx.Component:
    return rx.text(text, size="2", color=MUTED)


def overview_tab() -> rx.Component:
    return rx.vstack(
        tab_intro("The project's services at a glance; each tab has the detail."),
        rx.grid(*[stat_tile(*t) for t in TILES], columns=rx.breakpoints(initial="1", sm="2", lg="4"),
                spacing="4", width="100%"),
        chart_row(
            metric_chart("requests", "arrow-left-right", "blue", "Requests per second", " req/s", NO_TRAFFIC),
            metric_chart("cpu", "cpu", "blue", "CPU usage", " cores", NO_DATA),
        ),
        spacing="4", width="100%",
    )


def traffic_tab() -> rx.Component:
    return rx.vstack(
        tab_intro("Requests each service received, counted by its Istio sidecar."),
        chart_row(
            metric_chart("requests", "arrow-left-right", "blue", "Requests per second", " req/s", NO_TRAFFIC),
            metric_chart("errors", "circle-alert", "red", "Error rate (5xx)", "%", NO_TRAFFIC),
            metric_chart("latency", "timer", "amber", "Latency p95", " ms", NO_TRAFFIC),
        ),
        latest_table(
            "table", "Traffic now", "Each service's latest request rate, error rate and response times",
            ["Service", "Requests/s", "Errors (5xx)", "p50", "p95", "p99"],
            MetricsState.traffic_rows,
            lambda r: [r["service"], r["rps"], r["errors"], r["p50"], r["p95"], r["p99"]],
            NO_TRAFFIC,
        ),
        spacing="4", width="100%",
    )


def cpu_tab() -> rx.Component:
    return rx.vstack(
        tab_intro("CPU each service uses, against what it requests, and how often it hits its limit."),
        chart_row(
            metric_chart("cpu", "cpu", "blue", "CPU usage", " cores", NO_DATA),
            metric_chart("throttling", "gauge", "orange", "CPU throttled", "%",
                         "No throttling data (only services with a CPU limit are throttled)"),
        ),
        latest_table(
            "table", "CPU now", "Latest values per service",
            ["Service", "CPU (cores)", "CPU request", "% of request", "Throttled"],
            MetricsState.usage_rows,
            lambda r: [r["service"], r["cpu"], r["cpu_request"], r["cpu_pct"], r["throttled"]],
            "No running services found",
        ),
        spacing="4", width="100%",
    )


def memory_tab() -> rx.Component:
    return rx.vstack(
        tab_intro("Memory each service uses, against its limit, and the restarts and OOM kills that come with it."),
        metric_chart("memory", "memory-stick", "violet", "Memory usage", " MiB", NO_DATA),
        latest_table(
            "table", "Memory now", "Latest values per service; restarts are over the chosen range",
            ["Service", "Memory (MiB)", "Memory limit", "% of limit", "Restarts", "OOM-killed pods"],
            MetricsState.usage_rows,
            lambda r: [r["service"], r["memory"], r["memory_limit"], r["memory_pct"], r["restarts"], r["oom_pods"]],
            "No running services found",
        ),
        spacing="4", width="100%",
    )


def scaling_tab() -> rx.Component:
    return rx.vstack(
        tab_intro("Replicas each autoscaler is running, against its minimum and maximum."),
        rx.grid(
            metric_chart("replicas", "layers", "teal", "Replicas", " pods", NO_AUTOSCALERS),
            latest_table(
                "table", "Autoscaling now", "At max means more load queues instead of adding pods",
                ["Autoscaler", "Replicas", "Min", "Max", "Headroom"],
                MetricsState.scaling_rows,
                lambda r: [r["name"], r["current"], r["min"], r["max"], r["headroom"]],
                NO_AUTOSCALERS,
            ),
            columns=rx.breakpoints(initial="1", lg="2"), spacing="4", width="100%",
        ),
        spacing="4", width="100%",
    )


def metrics_tabs() -> rx.Component:
    """Overview, Traffic, CPU, Memory and Scaling as tabs, as in Grafana's
    namespace view, with a link to the same view in Grafana for more."""
    pages = {"overview": overview_tab, "traffic": traffic_tab, "cpu": cpu_tab, "memory": memory_tab,
             "scaling": scaling_tab}
    return rx.tabs.root(
        rx.hstack(
            rx.tabs.list(*[rx.tabs.trigger(label, value=key) for key, label in TABS], size="2"),
            rx.spacer(),
            rx.cond(
                MetricsState.grafana_href != "",
                link_button("Open in Grafana", rx.icon("external-link", size=14), href=MetricsState.grafana_href,
                            size="2", variant="outline", color_scheme="gray",
                            title="This project's namespace in Grafana, on the same cluster and time range"),
            ),
            align="center", wrap="wrap", spacing="3", width="100%",
        ),
        *[rx.tabs.content(pages[key](), value=key, padding_top="16px") for key, _ in TABS],
        value=MetricsState.tab,
        on_change=MetricsState.set_tab,
        width="100%",
    )


def metrics_tab() -> rx.Component:
    return wide_page(
        rx.cond(
            MetricsState.no_access,
            no_access_notice(),
            rx.vstack(
                filters(),
                hero(),
                rx.cond(
                    MetricsState.access_checked & ~MetricsState.configured,
                    rx.callout("Grafana metrics aren't set up on this portal yet (TDI_GRAFANA_SECRET_ARN isn't set).",
                               icon="info", color_scheme="gray", width="100%"),
                    rx.fragment(
                        rx.cond(MetricsState.error != "",
                                rx.callout(MetricsState.error, icon="triangle_alert", color_scheme="red", width="100%")),
                        metrics_tabs(),
                    ),
                ),
                spacing="4", width="100%",
            ),
        ),
    )
