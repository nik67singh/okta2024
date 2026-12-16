"""Onboarding tab: a self-service guide from first access to the GitOps Deployment check.

All content (steps, links, commands, bots) lives in onboarding_content.py. The
step cards are built from it once, at compile time; OnboardingState only holds
what the user picks (path, bot, env, suite name) and what they've ticked off, so
switching a path or a bot sends a few booleans and strings, not the page.
"""

import re

import reflex as rx
from reflex_base.vars.base import Var

from tdi_portal import onboarding_content as c
from tdi_portal.nav import NavState
from tdi_portal.pages.dashboard import ALL, DAY_OPTIONS, MUTED, ReportsState, _cutoff, _project_label
from tdi_portal.ui import (CARD, GRAD_TEXT, HERO, HERO_BADGE, HERO_BTN, HERO_GHOST, NARROW_700, NO_MOTION, focus_ring,
                           scale_vars)

# snake_case that ECR also accepts as a repo path segment: no leading, trailing
# or doubled underscore (my_bot_ and my__bot are rejected by ECR).
SUITE_NAME = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
SUITE_NAME_MAX = 64
SECRET_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*")
DEFAULT_NEW_SUITE = "my_new_bot"
# Troubleshooting shows on the full guide and on the hands-on paths.
FAQ_PATHS = {"", "run", "debug"}
PATH_IDS = {p["id"] for p in c.PATHS}


def _one(value: str | list[str]) -> str:
    # Radix segmented controls send a list when multi-select is possible.
    return value[0] if isinstance(value, list) and value else value if isinstance(value, str) else ""


def _dashboard_scope(reports: list[dict], project: str, env: str, days: str) -> tuple[str, str, str]:
    """(env, days, note) for "Open Dashboard", so it never lands on an empty,
    unexplained view. Falls back to all envs when the project has no reports for
    the chosen env (e.g. UDP has no prod reports), and widens the range to the
    smallest one that includes the project's latest report. note says what was
    changed and why; empty when nothing was. Reports not loaded yet: unchanged."""
    if not reports:
        return env, days, ""
    mine = [r for r in reports if r["project"] == project]
    if not mine:
        return ALL, days, f"No reports for {_project_label(project)} yet."
    notes = []
    if not any(r["env"] == env for r in mine):
        notes.append(f"No {env.upper()} reports for {_project_label(project)}, so showing all envs.")
        env = ALL
    scoped = [r for r in mine if env in (ALL, r["env"])]
    latest = max(r["uploaded_at"] for r in scoped)
    if days != ALL and latest < _cutoff(int(days)):
        widened = next((v for v, _ in DAY_OPTIONS if v != ALL and latest >= _cutoff(int(v))), ALL)
        label = dict(DAY_OPTIONS)[widened].lower()
        notes.append(f"Its latest report is older than the current range, so showing {label}.")
        days = widened
    return env, days, " ".join(notes)


class OnboardingState(rx.State):
    path: str = ""
    # Ticked steps survive a reload; stored as a comma-separated string because
    # LocalStorage only holds strings.
    done_csv: str = rx.LocalStorage("", name="tdi_onboarding_done", sync=True)
    # Collapsed cards, same format. Marking a step done collapses it, so the
    # next one is in view; the chevron opens or closes any card by hand.
    collapsed_csv: str = rx.LocalStorage("", name="tdi_onboarding_collapsed", sync=True)
    env_bot: str = c.BOT_IDS[0]
    env: str = "uat"
    report_bot: str = c.BOT_IDS[0]
    report_env: str = "uat"
    ecr_mode: str = "existing"
    ecr_bot: str = c.BOT_IDS[0]
    ecr_tag: str = "latest"
    # Its own env, not the .env builder's: on the Ship path that step is hidden,
    # and changing one step's env must not silently change another's command.
    ecr_env: str = "uat"
    new_suite: str = DEFAULT_NEW_SUITE
    new_env: str = "dev"
    # Editable: secret_prefix() can't know a suite's acronyms (UDP, CS). Empty
    # means "use the suggested one".
    new_prefix: str = ""

    # ---- path & progress ----

    @rx.var
    def visible_steps(self) -> list[str]:
        return c.steps_for(self.path)

    @rx.var
    def step_numbers(self) -> dict[str, str]:
        """"01", "02"… for the visible steps, so a card's number follows the path."""
        return {sid: f"{i + 1:02d}" for i, sid in enumerate(self.visible_steps)}

    @rx.var
    def done(self) -> list[str]:
        return [s for s in self.done_csv.split(",") if s in c.STEP_IDS]

    @rx.var
    def collapsed(self) -> list[str]:
        return [s for s in self.collapsed_csv.split(",") if s in c.STEP_IDS]

    @rx.var
    def all_collapsed(self) -> bool:
        return set(self.visible_steps) <= set(self.collapsed)

    @rx.var
    def nav_items(self) -> list[dict[str, str]]:
        titles = {s["id"]: (s["nav"], s["color"]) for s in c.STEPS}
        done = set(self.done)
        return [
            {"id": sid, "n": str(i + 1), "title": titles[sid][0], "color": titles[sid][1], "done": "1" if sid in done else ""}
            for i, sid in enumerate(self.visible_steps)
        ]

    @rx.var
    def progress_label(self) -> str:
        visible = self.visible_steps
        return f"{len(set(self.done) & set(visible))} / {len(visible)}"

    @rx.var
    def progress_pct(self) -> int:
        visible = self.visible_steps
        return round(100 * len(set(self.done) & set(visible)) / len(visible)) if visible else 0

    @rx.var
    def path_color(self) -> str:
        return next((p["color"] for p in c.PATHS if p["id"] == self.path), "blue")

    @rx.var
    def path_label(self) -> str:
        p = next((p for p in c.PATHS if p["id"] == self.path), None)
        return f"{p['label']} · {len(self.visible_steps)} steps · {p['desc']}" if p else ""

    @rx.var
    def show_faq(self) -> bool:
        return self.path in FAQ_PATHS

    @rx.event
    def choose_path(self, path_id: str):
        # Clicking the selected path again clears it.
        if path_id not in PATH_IDS:
            return
        self.path = "" if path_id == self.path else path_id
        if self.path:
            return rx.scroll_to("onboarding-steps")

    @rx.event
    def select_path(self, path_id: str):
        # For calls to action ("Start a new project"): always selects, never
        # toggles off, so a second click doesn't undo the first.
        if path_id in PATH_IDS:
            self.path = path_id
            return rx.scroll_to("onboarding-steps")

    @rx.event
    def clear_path(self):
        self.path = ""

    @rx.event
    def toggle_done(self, step_id: str):
        if step_id not in c.STEP_IDS:
            return
        done = set(self.done) ^ {step_id}
        self.done_csv = ",".join(s for s in c.STEP_IDS if s in done)
        self._set_collapsed(step_id, step_id in done)

    def _set_collapsed(self, step_id: str, collapse: bool):
        collapsed = set(self.collapsed) - {step_id} | ({step_id} if collapse else set())
        self.collapsed_csv = ",".join(s for s in c.STEP_IDS if s in collapsed)

    @rx.event
    def toggle_collapsed(self, step_id: str):
        if step_id in c.STEP_IDS:
            self._set_collapsed(step_id, step_id not in self.collapsed)

    @rx.event
    def toggle_all_collapsed(self):
        # Only the steps on screen: expanding "all" on one path shouldn't open
        # cards the user closed on another.
        collapse = not self.all_collapsed
        collapsed = set(self.collapsed) - set(self.visible_steps) | (set(self.visible_steps) if collapse else set())
        self.collapsed_csv = ",".join(s for s in c.STEP_IDS if s in collapsed)

    @rx.event
    def go_to(self, target: str):
        if target.startswith("tab:"):
            return NavState.set_active_tab(target.removeprefix("tab:"))
        if target not in c.STEP_IDS:
            return
        if target not in self.visible_steps:
            self.path = ""
        # Jumping to a step is asking to read it.
        self._set_collapsed(target, False)
        return rx.scroll_to(f"step-{target}")

    # ---- local env (.env builder) ----

    @rx.var
    def env_file(self) -> str:
        return (
            "# config/.env\n"
            f"TEST_ENV={self.env}\n"
            f"AWS_PROFILE={c.AWS_PROFILE}\n"
            f"SECRET_NAME_LOCATOR={c.secret_name(c.bot(self.env_bot)['secret'], self.env)}\n"
            "PLAYWRIGHT_HEADLESS=1"
        )

    # ---- reports ----

    @rx.var
    def report_scope(self) -> str:
        # Same display names as the Dashboard's filters, so the two never disagree.
        return f"{_project_label(self.report_bot)} · {self.report_env.upper()}"

    @rx.var
    def report_slack(self) -> dict[str, str]:
        b = c.bot(self.report_bot)
        shared = [_project_label(o["id"]) for o in c.BOTS if o["slack"] == b["slack"] and o["id"] != b["id"]]
        return {
            "label": _project_label(b["id"]),
            "channel": b["slack"],
            "href": c.SLACK_ARCHIVE + b["slack"],
            "shared": f"Shared with {', '.join(shared)}" if shared else "",
        }

    @rx.event
    async def open_dashboard(self):
        # Calls the Dashboard's own filter handlers in one state update, so its
        # dependent dropdowns reset exactly as a user click would, and the tab
        # never renders with only half the filters applied.
        reports = await self.get_state(ReportsState)
        handlers = ReportsState.event_handlers
        handlers["set_project_filter"].fn(reports, self.report_bot)
        # reports._reports is already only what this user may see (ReportsState._rescope).
        env, days, note = _dashboard_scope(reports._reports, self.report_bot, self.report_env, reports.days_filter)
        handlers["set_env_filter"].fn(reports, env)
        # A wider range may need older summaries read first; pass on the load it asks for.
        load = handlers["set_days_filter"].fn(reports, days) if days != reports.days_filter else None
        nav = await self.get_state(NavState)
        nav.active_tab = "dashboard"
        events = [rx.call_script("window.scrollTo({top: 0})")] + ([load] if load is not None else [])
        if note:
            events.append(rx.toast.info(note, duration=6000))
        return events

    # ---- ECR / GitOps Deployment ----

    @rx.var
    def ecr_tag_clean(self) -> str:
        return self.ecr_tag.strip() or "latest"

    @rx.var
    def ecr_publish_cmd(self) -> str:
        return (
            f"gh workflow run {c.PUBLISH_WORKFLOW} -R {c.REPO} --ref main \\\n"
            f"  -f bot_suite={self.ecr_bot} -f image_tag={self.ecr_tag_clean}"
        )

    @rx.var
    def ecr_images(self) -> str:
        return f"{c.ecr_image(self.ecr_bot, self.ecr_tag_clean)}\n{c.ecr_image(self.ecr_bot, '<short-sha>')}"

    @rx.var
    def ecr_verify_cmd(self) -> str:
        secret = c.secret_name(c.bot(self.ecr_bot)["secret"], self.ecr_env)
        return (
            f"SECRET_NAME_LOCATOR={secret} \\\n"
            f"BOT_SUITE={self.ecr_bot} TEST_ENV={self.ecr_env} IMAGE_TAG={self.ecr_tag_clean} \\\n"
            "  bash scripts/docker/run_test_docker.sh"
        )

    @rx.var
    def suite_valid(self) -> bool:
        name = self.new_suite.strip()
        return len(name) <= SUITE_NAME_MAX and bool(SUITE_NAME.fullmatch(name))

    @rx.var
    def suite(self) -> str:
        name = self.new_suite.strip()
        return name if self.suite_valid else DEFAULT_NEW_SUITE

    @rx.var
    def suite_usable(self) -> bool:
        """Valid and not already a suite. Commands are only shown when true: for
        a taken name they would copy UDP into the existing folder, add a
        duplicate workflow option and ask for a second gate."""
        return self.suite_valid and not self.suite_taken

    @rx.var
    def suite_taken(self) -> bool:
        return self.suite in c.BOT_IDS

    @rx.var
    def suggested_prefix(self) -> str:
        return c.secret_prefix(self.suite)

    @rx.var
    def prefix(self) -> str:
        return self.new_prefix.strip() or self.suggested_prefix

    @rx.var
    def prefix_valid(self) -> bool:
        # Secrets Manager allows more, but every existing secret is Word_Word.
        return bool(SECRET_PREFIX.fullmatch(self.prefix))

    @rx.var
    def new_secret(self) -> str:
        # Falls back to the suggested prefix while a typed one is invalid, so the
        # callout and the copied hand-off never name a secret that can't exist.
        return c.secret_name(self.prefix if self.prefix_valid else self.suggested_prefix, self.new_env)

    @rx.var
    def new_scaffold_cmd(self) -> str:
        return (
            f"git checkout -b add-{self.suite.replace('_', '-')}-suite\n"
            f"cp -r bot_tests/okta_one_udp bot_tests/{self.suite}     # smallest existing suite"
        )

    @rx.var
    def new_gate_cmd(self) -> str:
        return f"TEST_ENV={self.new_env} python bot_tests/{self.suite}/run_argo_pipeline_tests.py   # must pass locally first"

    @rx.var
    def new_workflow_diff(self) -> str:
        # Unified-diff style: one marker column (" " or "+") before every line,
        # so deleting the "+" leaves the new option at the file's 10-space indent.
        lines = ["      bot_suite:", "        type: choice", "        options:", *(f"          - {b}" for b in c.BOT_IDS)]
        return "\n".join(f" {line}" for line in lines) + f"\n+          - {self.suite}"

    @rx.var
    def new_publish_cmd(self) -> str:
        return (
            f"gh workflow run {c.PUBLISH_WORKFLOW} -R {c.REPO} --ref main \\\n"
            f"  -f bot_suite={self.suite} -f image_tag=latest"
        )

    @rx.var
    def new_image(self) -> str:
        return c.ecr_image(self.suite, "<short-sha>")

    @rx.var
    def handoff_message(self) -> str:
        return (
            f"Hi team, please add a GitOps Deployment post-sync check for {self.suite}.\n"
            f"• Image: {self.new_image}\n"
            f"• Env: TEST_ENV={self.new_env}\n"
            f"• Command: none (default entrypoint runs bot_tests/{self.suite}/run_argo_pipeline_tests.py)\n"
            "• Exit code: non-zero = block promotion\n"
            f"• AWS: IRSA role with read on {self.new_secret} and s3://{c.REPORT_BUCKET}"
        )

    # ---- setters: values arrive from the browser, so only known ones are kept ----

    @rx.event
    def set_env_bot(self, value: str | list[str]):
        value = _one(value)
        if value in c.BOT_IDS:
            self.env_bot = value

    @rx.event
    def set_env(self, value: str | list[str]):
        value = _one(value)
        if value in c.ENVS:
            self.env = value

    @rx.event
    def set_report_bot(self, value: str | list[str]):
        value = _one(value)
        if value in c.BOT_IDS:
            self.report_bot = value

    @rx.event
    def set_report_env(self, value: str | list[str]):
        value = _one(value)
        if value in c.REPORT_ENVS:
            self.report_env = value

    @rx.event
    def set_ecr_mode(self, value: str):
        if value in ("existing", "new"):
            self.ecr_mode = value

    @rx.event
    def set_ecr_bot(self, value: str | list[str]):
        value = _one(value)
        if value in c.BOT_IDS:
            self.ecr_bot = value

    @rx.event
    def set_ecr_env(self, value: str | list[str]):
        value = _one(value)
        if value in c.ENVS:
            self.ecr_env = value

    @rx.event
    def set_ecr_tag(self, value: str):
        # Docker tag rules: 128 chars of [A-Za-z0-9_.-], not starting with . or -.
        self.ecr_tag = re.sub(r"[^A-Za-z0-9_.-]", "", value)[:128].lstrip(".-")

    @rx.event
    def set_new_suite(self, value: str):
        self.new_suite = value[:SUITE_NAME_MAX]
        # A prefix typed for the old name would be wrong for the new one.
        self.new_prefix = ""

    @rx.event
    def set_new_prefix(self, value: str):
        self.new_prefix = value[:SUITE_NAME_MAX]

    @rx.event
    def set_new_env(self, value: str | list[str]):
        value = _one(value)
        if value in c.ENVS:
            self.new_env = value


# ─────────────────────────────── styling ───────────────────────────────
# Each section is coloured by one Radix scale name ("blue", "violet", …):
# step 3 tint, 6 border, 9 solid, 11 text. They are the theme's own steps, so
# light and dark mode both stay in contrast.

def tint(color: str, step: int) -> str:
    return f"var(--{color}-{step})"


# The thin blue-violet-pink strip along a card's top edge (a "&::before").
TOP_STRIP = {"content": '""', "position": "absolute", "inset": "0 0 auto", "height": "3px",
             "background": "linear-gradient(90deg,var(--blue-9),var(--violet-9),var(--pink-9))"}
# A row in the sidebar's Get help list.
HELP_LINK = {"display": "block", "padding": "6px", "margin": "0 -6px", "border_radius": "6px", "color": "var(--gray-12)",
             "&:hover": {"background": "var(--gray-a3)"}}
# The tinted box around a step's pickers, in the step card's colour.
PICKER_PANEL = {"border": "1px solid var(--c6)", "border_radius": "8px",
                "background": "color-mix(in srgb,var(--c9) 4%,var(--color-panel-solid))",
                "padding": "14px", "margin": "12px 0"}
# A step's numbered list: a counter in a circle, joined to the next by a line.
SUBSTEPS = {"list_style": "none", "margin": "0", "padding": "0", "counter_reset": "ss"}
SUBSTEP = {
    "position": "relative", "padding": "14px 0 4px 34px", "counter_increment": "ss",
    "&::before": {"content": "counter(ss)", "position": "absolute", "left": "0", "top": "15px", "width": "22px",
                  "height": "22px", "border_radius": "50%", "display": "grid", "place_items": "center",
                  "font_size": "11px", "font_weight": "600", "background": "var(--c3)", "color": "var(--c11)",
                  "border": "1px solid var(--c6)"},
    "&::after": {"content": '""', "position": "absolute", "left": "11px", "top": "42px", "bottom": "-14px",
                 "width": "1px", "background": "linear-gradient(var(--c6),var(--gray-a4))"},
    "&:last-child::after": {"display": "none"},
}


def icon_badge(icon: str, color: str, size: str = "36px", solid: bool = True) -> rx.Component:
    return rx.center(
        rx.icon(icon, size=18 if size == "36px" else 15),
        width=size,
        height=size,
        flex_shrink="0",
        border_radius="10px",
        background=tint(color, 9) if solid else tint(color, 3),
        # The scale's own contrast colour: white on most, dark on amber/yellow.
        color=f"var(--{color}-contrast)" if solid else tint(color, 11),
        box_shadow=f"0 6px 14px -6px {tint(color, 9)}" if solid else "none",
    )


def hero_stat(s) -> rx.Component:
    """One stat tile in a gradient hero. s is a dict or a Var of one, with
    icon, color, value and label (Overview, Onboarding and GitHub Actions)."""
    return rx.hstack(
        rx.center(rx.icon(s["icon"], size=17), width="34px", height="34px", border_radius="9px",
                  background="white", color="var(--" + s["color"] + "-9)", flex_shrink="0"),
        rx.vstack(rx.text(s["value"], size="5", weight="bold", line_height="1.1"),
                  rx.text(s["label"], size="1", opacity="0.8"), spacing="0"),
        align="center", padding="14px", border_radius="12px",
        background="rgba(255,255,255,.12)", border="1px solid rgba(255,255,255,.2)",
    )


def copy_to_clipboard(text) -> rx.event.EventSpec:
    """Copy in the browser, straight from the click, and toast the real outcome.

    Not a backend event: a round trip first would put the write outside the
    click, which Safari/Firefox can refuse, and rx.set_clipboard reports nothing
    back, so the old toast said "Copied" even when the write was denied.
    """
    value = text if isinstance(text, Var) else Var.create(text)
    return rx.call_function(Var(_js_expr=(
        "(() => { const toast = refs['__toast'];"
        f" const text = {value};"
        " const fail = (why) => toast?.error('Copy failed' + why + ' Select the text and copy it manually.');"
        " if (!navigator.clipboard?.writeText) { fail(': this page can\\'t use the clipboard.'); return; }"
        " navigator.clipboard.writeText(text).then("
        "() => toast?.success('Copied to clipboard', { duration: 1500 }),"
        "(e) => fail(e?.name === 'NotAllowedError' ? ': clipboard permission was denied.' : '.')); })"
    )))


def code(text, copyable: bool = True) -> rx.Component:
    """Monospace block. text is a str or a Var (for the builders)."""
    return rx.box(
        rx.el.pre(text, margin="0", padding="12px 44px 12px 14px", white_space="pre", overflow_x="auto",
                  font_family="var(--code-font-family)", font_size="12.5px", line_height="1.65"),
        rx.cond(
            copyable,
            rx.icon_button(rx.icon("copy", size=14), on_click=copy_to_clipboard(text), size="1", variant="ghost",
                           color_scheme="gray", position="absolute", top="8px", right="8px", aria_label="Copy"),
        ),
        position="relative",
        background="var(--gray-2)",
        border="1px solid var(--gray-a5)",
        border_radius="8px",
        margin_y="10px",
        width="100%",
    )


def kv(rows: list[tuple]) -> rx.Component:
    return rx.data_list.root(
        *[rx.data_list.item(rx.data_list.label(k, min_width="140px"), rx.data_list.value(v)) for k, v in rows],
        size="2",
        margin_y="10px",
    )


def substep(title: str, *children) -> rx.Component:
    return rx.el.li(
        rx.text(title, weight="bold", size="2"),
        *children,
        style=SUBSTEP,
    )


def sub_text(*children) -> rx.Component:
    return rx.text(*children, size="2", color="var(--gray-11)")


def link_button(*children, href, aria_label=None, **button_props) -> rx.Component:
    """An external link styled as a button: one <a> in the DOM (Radix asChild),
    not a <button> inside an <a>, which is invalid nested interactive markup
    and gives keyboard and screen-reader users two focus stops for one action."""
    anchor = {"aria_label": aria_label} if aria_label is not None else {}
    return rx.button(
        rx.el.a(*children, href=href, target="_blank", rel="noopener noreferrer", **anchor),
        as_child=True,
        **button_props,
    )


def support_link() -> rx.Component:
    return rx.link(c.SUPPORT_CHANNEL["name"], href=c.SUPPORT_URL, is_external=True, rel="noopener noreferrer", weight="medium")


def ext_button(label: str, href: str, primary: bool = False, size: str = "2") -> rx.Component:
    return link_button(label, rx.icon("external-link", size=14), href=href, size=size,
                       variant="solid" if primary else "outline", color_scheme=None if primary else "gray")


def segmented(options: list[tuple[str, str]], value, on_change) -> rx.Component:
    return rx.segmented_control.root(
        *[rx.segmented_control.item(label, value=v) for v, label in options],
        value=value,
        on_change=on_change,
        size="1",
    )


def simple_table(headers: list[str], rows: list[tuple]) -> rx.Component:
    return rx.table.root(
        rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in headers])),
        rx.table.body(*[rx.table.row(*[rx.table.cell(cell) for cell in row]) for row in rows]),
        variant="surface",
        size="1",
        width="100%",
        margin_y="10px",
    )


def inline_code(text: str) -> rx.Component:
    return rx.code(text, variant="ghost", size="2")


def bot_label(bot_id: str) -> str:
    # The Dashboard's names, so the picker and "already filtered to …" agree.
    return _project_label(bot_id)


BOT_OPTIONS = [(b["id"], bot_label(b["id"])) for b in c.BOTS]


def _slack_help_links() -> list[dict]:
    """One link per reports channel, labelled with every bot that posts there."""
    channels: dict[str, list[dict]] = {}
    for b in c.BOTS:
        channels.setdefault(b["slack"], []).append(b)
    return [
        {"label": " & ".join(bot_label(b["id"]) for b in bots) + " reports", "href": c.SLACK_ARCHIVE + ch,
         "icon": "hash", "color": bots[0]["color"]}
        for ch, bots in channels.items()
    ]


HELP_LINKS = _slack_help_links() + c.HELP_LINKS
# Values stay lowercase (they are S3 folder names and TEST_ENV values); labels
# are upper case, the way the Dashboard shows envs.
ENV_OPTIONS = [(e, e.upper()) for e in c.ENVS]
REPORT_ENV_OPTIONS = [(e, e.upper()) for e in c.REPORT_ENVS]


# ─────────────────────────────── hero & pickers ───────────────────────────────

def hero() -> rx.Component:
    return rx.box(
        rx.box(
            rx.badge(rx.icon("sparkles", size=12), "Onboarding · TDI DevProd", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Get started with ", rx.el.span("TDI test automation", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Everything you need to start writing and running tests from day one: access, the framework, CI, "
                    "GitOps Deployment checks and reporting, all in one place.", size="3", opacity="0.88", max_width="560px"),
            rx.hstack(
                rx.button(rx.icon("folder-plus", size=15), "Start a new project", on_click=OnboardingState.select_path("new"),
                          style=HERO_BTN),
                link_button(rx.icon("key-round", size=15), "Request AWS access", href=c.AWS_ACCESS_FORM,
                            variant="outline", style=HERO_GHOST),
                spacing="2",
                margin_top="20px",
                wrap="wrap",
            ),
        ),
        rx.grid(*[hero_stat(s) for s in c.HERO_STATS], columns=rx.breakpoints(initial="1", xs="2"), spacing="3"),
        style=HERO,
    )


def path_card(p: dict) -> rx.Component:
    on = OnboardingState.path == p["id"]
    n = len(c.steps_for(p["id"]))
    # The chosen path is filled in its colour: icon, check and step count.
    shadow = "0 10px 24px -14px var(--c9)"
    on_shadow = "0 0 0 3px color-mix(in srgb,var(--c9) 16%,transparent)," + shadow
    return rx.el.button(
        rx.hstack(
            rx.center(rx.icon(p["icon"], size=17),
                      style={"width": "32px", "height": "32px", "border_radius": "8px",
                             "background": rx.cond(on, "var(--c9)", "var(--c3)"),
                             "color": rx.cond(on, "var(--cc)", "var(--c11)"), "transition": "all .15s"}),
            rx.spacer(),
            rx.center(rx.icon("check", size=11, stroke_width=3),
                      style={"width": "18px", "height": "18px", "border_radius": "50%",
                             "border": rx.cond(on, "1.5px solid var(--c9)", "1.5px solid var(--gray-a7)"),
                             "color": rx.cond(on, "var(--cc)", "transparent"),
                             "background": rx.cond(on, "var(--c9)", "transparent")}),
            width="100%",
            align="start",
        ),
        rx.text(p["label"], weight="bold", size="2", margin_top="10px"),
        rx.text(p["desc"], size="1", color="var(--gray-11)", flex="1"),
        rx.text(f"{n} step{'s' if n != 1 else ''}", size="1",
                style={"color": rx.cond(on, "var(--c11)", "var(--gray-10)"), "margin_top": "6px",
                       "font_weight": rx.cond(on, "600", "inherit")}),
        on_click=OnboardingState.choose_path(p["id"]),
        # Toggle buttons, not radios: clicking the chosen path again clears it
        # (back to every step), which a radio can't do. Each is a native
        # <button>, so Tab reaches it and Enter/Space press it.
        type="button",
        aria_pressed=rx.cond(on, "true", "false"),
        style={
            "all": "unset",  # first, so the rules below win over it
            **scale_vars(p["color"]),
            "box_sizing": "border-box", "position": "relative", "overflow": "hidden", "display": "flex",
            "flex_direction": "column", "gap": "4px", "padding": "14px", "cursor": "pointer", "border_radius": "12px",
            "border": rx.cond(on, "1px solid var(--c9)", "1px solid var(--gray-a5)"),
            "background": rx.cond(on, "linear-gradient(180deg,var(--c3),var(--color-panel-solid) 90%)",
                                  "var(--color-panel-solid)"),
            "box_shadow": rx.cond(on, on_shadow, "none"),
            "transition": "border-color .15s,box-shadow .2s,transform .2s",
            **focus_ring(),
            # A strip in the path's colour along the top, shown on hover and when chosen.
            "&::before": {"content": '""', "position": "absolute", "inset": "0 0 auto", "height": "3px",
                          "background": "var(--c9)", "opacity": rx.cond(on, "1", "0"), "transition": "opacity .2s"},
            # The chosen path keeps its own border and shadow under the pointer.
            "&:hover": {"border_color": rx.cond(on, "var(--c9)", "var(--c6)"), "transform": "translateY(-1px)",
                        "box_shadow": rx.cond(on, on_shadow, shadow)},
            "&:hover::before": {"opacity": "1"},
            **NO_MOTION,
        },
    )


def path_picker() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.vstack(rx.text("What do you want to do?", weight="bold", size="3"),
                      rx.text("Choose a path to see only the steps you need.", size="2", color=MUTED), spacing="0"),
            rx.spacer(),
            rx.cond(OnboardingState.path != "",
                    rx.button(rx.icon("x", size=14), "Show all steps", variant="ghost", color_scheme="gray", size="1",
                              on_click=OnboardingState.clear_path)),
            align="end",
            margin_bottom="12px",
            width="100%",
        ),
        rx.grid(*[path_card(p) for p in c.PATHS], columns=rx.breakpoints(initial="2", sm="3", lg="5"), spacing="3",
                role="group", aria_label="What do you want to do?"),
        margin_bottom="32px",
    )


# ─────────────────────────────── sidebar ───────────────────────────────

def nav_item(item: dict) -> rx.Component:
    done = item["done"] != ""
    return rx.el.button(
        rx.center(
            rx.cond(done, rx.icon("check", size=12, stroke_width=3), rx.text(item["n"], size="1", weight="bold")),
            # A done step's number turns into a green check.
            style={"width": "20px", "height": "20px", "flex": "none", "border_radius": "50%",
                   "border": rx.cond(done, "1.5px solid var(--green-9)", "1.5px solid var(--c6)"),
                   "background": rx.cond(done, "var(--green-9)", "var(--c3)"),
                   "color": rx.cond(done, "var(--green-contrast)", "var(--c11)")},
        ),
        rx.text(item["title"], size="2"),
        on_click=OnboardingState.go_to(item["id"]),
        style={"all": "unset", **scale_vars(item["color"]), "box_sizing": "border-box", "display": "flex",
               "align_items": "center", "gap": "10px", "width": "100%", "padding": "7px 8px", "border_radius": "6px",
               "cursor": "pointer", "color": "var(--gray-11)",
               "&:hover": {"background": "var(--c3)", "color": "var(--gray-12)"}, **focus_ring()},
    )


def sidebar() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.hstack(rx.text("Your progress", weight="bold", size="2"), rx.spacer(),
                      rx.text(OnboardingState.progress_label, size="1", color=MUTED), width="100%"),
            rx.progress(value=OnboardingState.progress_pct, size="1", margin_y="10px"),
            rx.vstack(rx.foreach(OnboardingState.nav_items, nav_item), spacing="0", width="100%"),
            rx.button(rx.icon(rx.cond(OnboardingState.all_collapsed, "chevrons-up-down", "chevrons-down-up"), size=14),
                      rx.cond(OnboardingState.all_collapsed, "Expand all steps", "Collapse all steps"),
                      on_click=OnboardingState.toggle_all_collapsed, variant="ghost", color_scheme="gray", size="1",
                      margin_top="8px"),
            style={**CARD, "position": "relative", "overflow": "hidden", "&::before": TOP_STRIP},
            padding="16px",
            width="100%",
        ),
        rx.box(
            rx.text("Get help", size="1", weight="bold", color=MUTED, text_transform="uppercase", letter_spacing="0.05em", margin_bottom="8px"),
            *[
                rx.link(rx.hstack(rx.icon(h["icon"], size=15, color=tint(h["color"], 11)), rx.text(h["label"], size="2"),
                                  align="center", spacing="2"),
                        href=h["href"], is_external=True, rel="noopener noreferrer", underline="none", style=HELP_LINK)
                for h in HELP_LINKS
            ],
            # The FAQ only renders on some paths; the link only where it can scroll to it.
            rx.cond(
                OnboardingState.show_faq,
                # A button, not a link: rx.link renders href="#", and following
                # it jumps back to the top right after the scroll.
                rx.el.button(rx.hstack(rx.icon("circle-help", size=15, color=tint("orange", 11)), rx.text("Troubleshooting", size="2"),
                                       align="center", spacing="2"),
                             on_click=rx.scroll_to("onboarding-faq"), type="button",
                             # Looks like the links above, across the same full width.
                             style={"all": "unset", "box_sizing": "border-box", **HELP_LINK,
                                    "width": "calc(100% + 12px)", "cursor": "pointer", **focus_ring()}),
            ),
            style=CARD,
            padding="14px 16px",
            width="100%",
        ),
        spacing="4",
        position=rx.breakpoints(initial="static", md="sticky"),
        top="calc(var(--portal-header-height, 52px) + 28px)",
        width="100%",
    )


# ─────────────────────────────── step cards ───────────────────────────────

def step_card(step: dict, *body) -> rx.Component:
    sid, color = step["id"], step["color"]
    done = OnboardingState.done.contains(sid)
    collapsed = OnboardingState.collapsed.contains(sid)
    return rx.cond(
        OnboardingState.visible_steps.contains(sid),
        rx.box(
            rx.hstack(
                rx.cond(done, icon_badge("check", "green"), icon_badge(step["icon"], color)),
                rx.vstack(
                    rx.heading(
                        rx.el.span(OnboardingState.step_numbers[sid],
                                   style={"color": "var(--c11)", "font_weight": "700", "margin_right": "8px"}),
                        step["title"], size="4", weight="bold",
                    ),
                    rx.text(step["desc"], size="2", color="var(--gray-11)"),
                    spacing="1",
                    flex="1",
                    min_width="0",
                ),
                rx.hstack(
                    *([rx.badge(rx.icon("clock", size=12), step["time"], variant="surface", color_scheme="gray", radius="full")]
                      if step["time"] else []),
                    rx.button(rx.cond(done, rx.icon("check", size=14), rx.fragment()), rx.cond(done, "Done", "Mark done"),
                              on_click=OnboardingState.toggle_done(sid), size="1",
                              variant=rx.cond(done, "soft", "outline"), color_scheme=rx.cond(done, "green", "gray")),
                    rx.icon_button(rx.icon(rx.cond(collapsed, "chevron-down", "chevron-up"), size=16),
                                   on_click=OnboardingState.toggle_collapsed(sid), size="1", variant="ghost", color_scheme="gray",
                                   aria_label=rx.cond(collapsed, "Expand " + step["title"], "Collapse " + step["title"]),
                                   aria_expanded=~collapsed, aria_controls=f"step-body-{sid}",
                                   title=rx.cond(collapsed, "Expand", "Collapse")),
                    spacing="2",
                    align="center",
                    flex_shrink="0",
                    # On a narrow screen the actions take a row of their own, on the right.
                    style={NARROW_700: {"flex_basis": "100%", "flex_wrap": "wrap", "justify_content": "flex-end"}},
                ),
                align="start",
                spacing="4",
                # No line under the head when there's no body below it.
                style={"padding": "18px 20px",
                       "border_bottom": rx.cond(collapsed, "0", "1px solid var(--gray-a5)"),
                       "background": "linear-gradient(180deg,var(--c3),transparent)",
                       NARROW_700: {"flex_wrap": "wrap"}},
            ),
            # Hidden, not removed: the pickers inside keep their values.
            rx.box(*body, id=f"step-body-{sid}", hidden=collapsed,
                   style={"padding": "6px 20px 20px 70px", NARROW_700: {"padding_left": "20px"}}),
            id=f"step-{sid}",
            # A done step's top edge turns green.
            style={**CARD, **scale_vars(color), "scroll_margin_top": "calc(var(--portal-header-height,52px) + 28px)",
                   "overflow": "hidden", "width": "100%",
                   "border_top": rx.cond(done, "3px solid var(--green-9)", "3px solid var(--c9)")},
        ),
    )


STEPS_BY_ID = {s["id"]: s for s in c.STEPS}


def start_step() -> rx.Component:
    return step_card(
        STEPS_BY_ID["start"],
        rx.el.ol(
            substep("Check what already exists",
                    sub_text("Look in the ", rx.el.button("Dashboard", on_click=[NavState.set_active_tab("dashboard"), rx.call_script("window.scrollTo({top: 0})")],
                                                  type="button",
                                                  # Reads as a link inside the sentence.
                                                  style={"all": "unset", "color": "var(--accent-11)", "cursor": "pointer",
                                                         "text_decoration": "underline", "text_underline_offset": "2px",
                                                         "&:focus-visible": {**focus_ring()["&:focus-visible"],
                                                                             "border_radius": "2px"}}),
                             " for existing suites (Okta One, Studio, UDP, External CS). Extending one is often faster than starting over.")),
            substep("Raise a DevProd intake request",
                    sub_text("Include the project, environments, test types you need and target dates."),
                    rx.callout(rx.text("The intake form link isn't set yet. Ask in ", support_link(), " for now."),
                               icon="info", size="1", color_scheme="amber", margin_top="10px")),
            substep("Request the repo in Terminus",
                    sub_text("Repos can't be created directly in GitHub. Request ", inline_code("<project>-regression-tests"),
                             " in Terminus; it creates an empty repo in ", inline_code("atko-bt"), " for you."),
                    rx.callout(rx.text("The Terminus request link isn't set yet. Ask in ", support_link(), " for now."),
                               icon="info", size="1", color_scheme="amber", margin_top="10px")),
            substep("Copy the template into it and push",
                    code(c.COMMANDS["template"]),
                    sub_text("The template brings the standard layout: ", inline_code("sample_tests/"), ", ", inline_code("requirements.txt"),
                             ", a Dockerfile, ", inline_code("scripts/"), " and the GitHub workflows.")),
            substep("Use the standard test categories",
                    sub_text("The Dashboard groups reports by these names. Pass one as ", inline_code("--test-category"), "."),
                    simple_table(["Category", "Use for"], [(inline_code(k), v) for k, v in c.TEST_CATEGORIES])),
            style=SUBSTEPS,
        ),
    )


def access_step() -> rx.Component:
    return step_card(
        STEPS_BY_ID["access"],
        rx.el.ol(
            substep("Request AWS account access",
                    sub_text("Submit the BT AWS access form with these values. Once it's approved, the account appears in your AWS SSO portal."),
                    kv([
                        ("Account", rx.text(inline_code(c.AWS_PROFILE), " · ", inline_code(c.AWS_ACCOUNT), " · ", c.AWS_REGION)),
                        ("Access level", rx.text(rx.text.strong("ReadOnly"), " to run tests · ", rx.text.strong("PowerUser"), " only if you maintain secrets")),
                        ("Business reason", "Run TDI AI-agent regression tests: read test secrets, S3 reports and ECR images."),
                    ]),
                    rx.hstack(ext_button("Open AWS access form", c.AWS_ACCESS_FORM, primary=True),
                              rx.link("Read the access guide", href=c.AWS_ACCESS_GUIDE, is_external=True, rel="noopener noreferrer", size="2"),
                              align="center", spacing="4", wrap="wrap")),
            substep("Sign in with AWS SSO and verify",
                    code(c.COMMANDS["aws_sso"]),
                    sub_text("Or run ", inline_code("bash scripts/aws_sso_login.sh"), " from the test repo, which logs in and verifies in one step.")),
            substep("Authenticate to JFrog",
                    code(c.COMMANDS["jfrog"]),
                    rx.callout(rx.text(rx.text.strong("401 from pip? "), "Your JFrog token has expired or the shim isn't active. Re-run ",
                                       inline_code("ocm auth artifactory"), " or use ", inline_code("ocm shim pip install …"), ". ",
                                       rx.link("JFrog setup guide", href=c.JFROG_GUIDE, is_external=True, rel="noopener noreferrer")),
                               icon="triangle_alert", size="1", color_scheme="amber")),
            substep("GitHub", sub_text("You need write access to ", inline_code(c.REPO), " to trigger workflows.")),
            style=SUBSTEPS,
        ),
    )


def local_step() -> rx.Component:
    return step_card(
        STEPS_BY_ID["local"],
        rx.el.ol(
            substep("Clone and install",
                    code(c.COMMANDS["clone"])),
            substep("Configure your environment",
                    sub_text("Credentials are read from AWS Secrets Manager. The ", inline_code(".env"), " file only says which secret to use."),
                    rx.box(
                        rx.hstack(
                            rx.vstack(rx.text("Bot under test", size="1", weight="bold", color=MUTED),
                                      segmented(BOT_OPTIONS, OnboardingState.env_bot, OnboardingState.set_env_bot), spacing="1"),
                            rx.vstack(rx.text("Environment", size="1", weight="bold", color=MUTED),
                                      segmented(ENV_OPTIONS, OnboardingState.env, OnboardingState.set_env), spacing="1"),
                            spacing="5", wrap="wrap",
                        ),
                        code(OnboardingState.env_file),
                        style=PICKER_PANEL,
                    ),
                    code(c.COMMANDS["env_copy"])),
            substep("Run a suite",
                    sub_text("Always run from the repo root. Imports resolve through ", inline_code("pythonpath = ."), " in ", inline_code("pytest.ini"), "."),
                    rx.tabs.root(
                        rx.tabs.list(*[rx.tabs.trigger(label, value=label) for label, _ in c.RUN_COMMANDS], size="1"),
                        *[rx.tabs.content(code(cmd), value=label) for label, cmd in c.RUN_COMMANDS],
                        default_value=c.RUN_COMMANDS[0][0],
                        margin_top="10px",
                    ),
                    rx.accordion.root(
                        rx.accordion.item(
                            header="Login, MFA or SSL problems?",
                            content=sub_text("Set ", inline_code("PLAYWRIGHT_HEADLESS=0"), " to watch the browser, or set ",
                                             inline_code("OKTA_ONE_SESSION"), " to an existing okta1_session cookie. For the Slack "
                                             '"self-signed certificate" error, run ', inline_code("bash scripts/refresh_slack_cert.sh"), "."),
                            value="help",
                        ),
                        collapsible=True, type="single", variant="outline", color_scheme="gray", margin_top="10px",
                    )),
            style=SUBSTEPS,
        ),
    )


def reports_step() -> rx.Component:
    flow = ["Test run", f"S3 · {c.REPORT_BUCKET}", "Dashboard", "Slack"]
    slack = OnboardingState.report_slack
    return step_card(
        STEPS_BY_ID["reports"],
        rx.hstack(*[rx.badge(f, variant="surface", color_scheme="gray", radius="full", size="2") for f in flow],
                  spacing="2", wrap="wrap", margin_y="12px"),
        rx.box(
            rx.hstack(
                rx.vstack(rx.text("Your project", size="1", weight="bold", color=MUTED),
                          segmented(BOT_OPTIONS, OnboardingState.report_bot, OnboardingState.set_report_bot), spacing="1"),
                rx.vstack(rx.text("Environment", size="1", weight="bold", color=MUTED),
                          segmented(REPORT_ENV_OPTIONS, OnboardingState.report_env, OnboardingState.set_report_env), spacing="1"),
                spacing="5", wrap="wrap",
            ),
            style=PICKER_PANEL,
        ),
        rx.grid(
            rx.box(
                rx.hstack(icon_badge("chart-column", "blue", size="32px", solid=False), rx.text("View in Dashboard", weight="bold"), align="center"),
                sub_text("Run history, pass/fail, duration and frequent failures, already filtered to ",
                         rx.text.strong(OnboardingState.report_scope), "."),
                rx.button("Open Dashboard", rx.icon("arrow-right", size=14), on_click=OnboardingState.open_dashboard, width="100%"),
                style={**CARD, "display": "flex", "flex_direction": "column", "gap": "10px", "padding": "16px"},
            ),
            rx.box(
                rx.hstack(icon_badge("hash", "plum", size="32px", solid=False), rx.text("Slack alerts", weight="bold"), rx.spacer(),
                          rx.cond(slack["shared"] != "", rx.badge(slack["shared"], variant="surface", radius="full")), align="center", width="100%"),
                sub_text("Pass/fail summaries with report links for ", rx.text.strong(slack["label"]), ": nightly, on-demand and GitOps Deployment runs."),
                kv([("Channel ID", inline_code(slack["channel"]))]),
                link_button("Open in Slack", rx.icon("external-link", size=14), href=slack["href"],
                            variant="outline", color_scheme="gray", width="100%"),
                style={**CARD, "display": "flex", "flex_direction": "column", "gap": "10px", "padding": "16px"},
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            margin_y="12px",
        ),
        rx.accordion.root(
            rx.accordion.item(
                header="Reports from a local run",
                content=rx.box(
                    sub_text("Local runs write to ", inline_code("reports/"), " and aren't uploaded, so they won't appear on the Dashboard."),
                    code(c.COMMANDS["local_reports"]),
                ),
                value="local",
            ),
            collapsible=True, type="single", variant="outline", color_scheme="gray",
        ),
    )


def ci_step() -> rx.Component:
    return step_card(
        STEPS_BY_ID["ci"],
        simple_table(["Nightly orchestrator", "Schedule (UTC)", "Runs"],
                     [(n, rx.badge(rx.icon("calendar", size=12), t, variant="surface", color_scheme="gray"), rx.text(r, size="1", color=MUTED))
                      for _, n, t, r in c.ORCHESTRATORS]),
        sub_text("To run a suite yourself, go to ", rx.text.strong("Actions → choose the workflow → Run workflow"), " on GitHub."),
        rx.hstack(ext_button("Open GitHub Actions", f"{c.REPO_URL}/actions", primary=True), margin_top="14px"),
    )


def ecr_existing() -> rx.Component:
    return rx.el.ol(
        substep("Build and push the image",
                sub_text("Trigger ", rx.text.strong("Build & Publish Docker Image to ECR"), ". It builds for ", inline_code("linux/arm64"),
                         " and pushes ", inline_code(":tag"), " and ", inline_code(":<short-sha>"), "."),
                rx.box(
                    rx.hstack(
                        rx.vstack(rx.text("Project", size="1", weight="bold", color=MUTED),
                                  segmented(BOT_OPTIONS, OnboardingState.ecr_bot, OnboardingState.set_ecr_bot), spacing="1"),
                        rx.vstack(rx.text("Environment", size="1", weight="bold", color=MUTED),
                                  segmented(ENV_OPTIONS, OnboardingState.ecr_env, OnboardingState.set_ecr_env), spacing="1"),
                        rx.vstack(rx.text("image_tag", size="1", weight="bold", color=MUTED),
                                  rx.input(value=OnboardingState.ecr_tag, on_change=OnboardingState.set_ecr_tag, width="140px", size="2"), spacing="1"),
                        spacing="5", wrap="wrap",
                    ),
                    code(OnboardingState.ecr_publish_cmd),
                    rx.text("Published image", size="1", weight="bold", color=MUTED),
                    code(OnboardingState.ecr_images),
                    ext_button("Open “Run workflow”", c.PUBLISH_WORKFLOW_URL, primary=True, size="1"),
                    style=PICKER_PANEL,
                ),
                rx.callout(rx.text(rx.text.strong("Pin GitOps Deployment to the short-sha tag. "), inline_code("latest"), " moves with every build of that suite."),
                           icon="info", size="1")),
        substep("Test the image locally, the way GitOps Deployment runs it",
                code(OnboardingState.ecr_verify_cmd),
                sub_text("Use ", inline_code("USE_LOCAL=1"), " to build from your checkout instead of pulling. Add pytest arguments to run any suite inside the image.")),
        substep("Update the tag in GitOps Deployment",
                sub_text("If GitOps Deployment is pinned to a short-sha, ask the platform team (or open a PR in the deploy repo) to move it to the new tag. "
                         "If it tracks ", inline_code("latest"), ", the next sync picks up the new image.")),
        style=SUBSTEPS,
    )


def ecr_new() -> rx.Component:
    return rx.fragment(
        rx.box(
            rx.hstack(
                rx.vstack(rx.text("New suite name", size="1", weight="bold", color=MUTED),
                          rx.input(value=OnboardingState.new_suite, on_change=OnboardingState.set_new_suite, width="220px",
                                   font_family="var(--code-font-family)", spell_check=False,
                                   color_scheme=rx.cond(OnboardingState.suite_valid, "gray", "red")),
                          spacing="1"),
                rx.vstack(rx.text("First environment", size="1", weight="bold", color=MUTED),
                          segmented(ENV_OPTIONS, OnboardingState.new_env, OnboardingState.set_new_env), spacing="1"),
                spacing="5", wrap="wrap", align="end",
            ),
            rx.text(
                rx.cond(OnboardingState.suite_valid,
                        rx.cond(OnboardingState.suite_taken, "That suite already exists. Use “Existing project” instead.",
                                "Lowercase snake_case. Used as the folder, the ECR path and the secret prefix."),
                        "Lowercase letters and digits, words joined by single underscores, starting with a letter "
                        "(e.g. payments_bot). ECR rejects a leading, trailing or doubled underscore."),
                size="1",
                color=rx.cond(OnboardingState.suite_usable, MUTED, "var(--red-11)"),
                margin_top="8px",
            ),
            style=PICKER_PANEL,
        ),
        rx.cond(
            OnboardingState.suite_usable,
            rx.el.ol(
                substep("Add the suite folder",
                        sub_text("The workflow refuses to build unless the folder exists ", rx.text.strong("and"),
                                 " contains a gate runner, otherwise the image's default entrypoint would break."),
                        code(OnboardingState.new_scaffold_cmd),
                        rx.box(
                            rx.hstack(rx.icon("folder-plus", size=14, color=MUTED), rx.code("bot_tests/" + OnboardingState.suite + "/", variant="ghost"), align="center"),
                            rx.hstack(rx.icon("file-text", size=14, color=MUTED), rx.code("conftest.py", variant="ghost"),
                                      rx.text("fixtures, login, client", size="1", color=MUTED), align="center", padding_left="20px"),
                            rx.hstack(rx.icon("file-text", size=14, color=MUTED), rx.code("smoke/", variant="ghost"),
                                      rx.text("P0 tests used by the gate", size="1", color=MUTED), align="center", padding_left="20px"),
                            rx.hstack(rx.icon("shield-check", size=14, color="var(--red-11)"), rx.code("run_argo_pipeline_tests.py", variant="ghost"),
                                      rx.badge("required", color_scheme="red", size="1"), align="center", padding_left="20px"),
                            style={"border": "1px solid var(--gray-a5)", "border_radius": "8px", "padding": "8px 12px",
                                   "display": "flex", "flex_direction": "column", "gap": "4px"},
                        )),
                substep("Write the gate script",
                        sub_text("Keep it to ", rx.text.strong("P0 smoke only"), ", run in parallel with a ", rx.text.strong("5-minute cap"),
                                 ". Upload reports with ", inline_code("--test-category pr_gate_test"), ", post to Slack, and ",
                                 rx.text.strong("exit non-zero on failure"), ", since that's how GitOps Deployment reads a failure."),
                        code(OnboardingState.new_gate_cmd)),
                substep("Set up the test user secret",
                        sub_text("Existing secrets are named ", inline_code("{Prefix}_{ENV}_Credentials"), " and keep acronyms in "
                                 "capitals (", inline_code("Okta_One_UDP"), ", ", inline_code("External_CS"), "). Adjust the "
                                 "suggested prefix if your suite has one."),
                        rx.hstack(
                            rx.vstack(rx.text("Secret prefix", size="1", weight="bold", color=MUTED),
                                      rx.input(value=OnboardingState.new_prefix, placeholder=OnboardingState.suggested_prefix,
                                               on_change=OnboardingState.set_new_prefix.debounce(200), width="220px",
                                               font_family="var(--code-font-family)", spell_check=False,
                                               color_scheme=rx.cond(OnboardingState.prefix_valid, "gray", "red"),
                                               aria_invalid=rx.cond(OnboardingState.prefix_valid, "false", "true"),
                                               aria_describedby="ob-prefix-hint"),
                                      spacing="1"),
                            rx.vstack(rx.text("Secret name", size="1", weight="bold", color=MUTED),
                                      rx.code(OnboardingState.new_secret, size="2"), spacing="1"),
                            spacing="5", wrap="wrap", align="end", margin_top="10px",
                        ),
                        rx.cond(~OnboardingState.prefix_valid,
                                rx.text("Use letters and digits in words joined by single underscores (e.g. Payments_BOT). "
                                        "Until it's valid, the name below uses the suggested prefix.",
                                        id="ob-prefix-hint", size="1", color="var(--red-11)", margin_top="6px")),
                        rx.callout(rx.text("The gate script you copied builds the ", rx.text.strong("UDP"), " secret name. Change it "
                                           "to read exactly ", rx.code(OnboardingState.new_secret, variant="ghost"),
                                           ", or it will look for a secret that doesn't exist. Create the secret in the "
                                           "Secrets tab (coming soon) or ask DevProd."),
                                   icon="triangle_alert", size="1", color_scheme="amber", margin_top="10px")),
                substep("Add the suite to the workflow's options",
                        sub_text("In ", inline_code(f".github/workflows/{c.PUBLISH_WORKFLOW}"), ", add it to the ", inline_code("bot_suite"),
                                 " choices, then merge to ", inline_code("main"), "."),
                        code(OnboardingState.new_workflow_diff)),
                substep("Publish the first image",
                        sub_text("On the first run the workflow ", rx.text.strong("creates the ECR repository"), " for you, then pushes ",
                                 inline_code(":latest"), " and ", inline_code(":<short-sha>"), "."),
                        code(OnboardingState.new_publish_cmd),
                        rx.text("Image for GitOps Deployment", size="1", weight="bold", color=MUTED),
                        code(OnboardingState.new_image)),
                substep("Hand off to the GitOps Deployment / platform team",
                        sub_text("They own the post-sync Job manifest. Send them:"),
                        kv([
                            ("Image", rx.code(OnboardingState.new_image, variant="ghost", word_break="break-all")),
                            ("Env var", rx.code("TEST_ENV=" + OnboardingState.new_env, variant="ghost")),
                            ("Command", "None, the default entrypoint runs the gate"),
                            ("AWS access", "IRSA role with read on the secret and the S3 reports bucket"),
                        ]),
                        rx.button(rx.icon("copy", size=14), "Copy hand-off message", variant="outline", color_scheme="gray", size="1",
                                  on_click=copy_to_clipboard(OnboardingState.handoff_message),
                                  # Not with a half-typed invalid prefix still on screen.
                                  disabled=~OnboardingState.prefix_valid,
                                  title=rx.cond(OnboardingState.prefix_valid, "", "Fix the secret prefix first"))),
                style=SUBSTEPS,
            ),
            rx.callout("Enter a new, valid suite name above to see the commands for it.",
                       icon="info", size="1", color_scheme="gray", margin_top="12px"),
        ),
    )


def ecr_step() -> rx.Component:
    def mode_card(value: str, title: str, desc: str) -> rx.Component:
        return rx.radio_cards.item(
            rx.vstack(rx.text(title, weight="bold", size="2"), rx.text(desc, size="1", color="var(--gray-11)"), spacing="1", align="start"),
            value=value,
        )

    return step_card(
        STEPS_BY_ID["ecr"],
        rx.radio_cards.root(
            mode_card("existing", "Existing project", "The suite is already in the repo: Okta One, Studio, UDP or External CS. Rebuild and publish a new image."),
            mode_card("new", "New project", "First image for a new bot. Add the suite and its gate script, then publish and hand off to GitOps Deployment."),
            value=OnboardingState.ecr_mode,
            on_value_change=OnboardingState.set_ecr_mode,
            columns=rx.breakpoints(initial="1", sm="2"),
            color_scheme="amber",
            margin_y="14px",
        ),
        rx.cond(OnboardingState.ecr_mode == "new", ecr_new(), ecr_existing()),
    )


def observe_step() -> rx.Component:
    return step_card(
        STEPS_BY_ID["observe"],
        rx.tabs.root(
            rx.tabs.list(rx.tabs.trigger("Grafana", value="grafana"), rx.tabs.trigger("Splunk", value="splunk"), size="1"),
            rx.tabs.content(
                simple_table(["Folder", "Open it when"],
                             [(rx.hstack(rx.link(name, href=c.GRAFANA_URL, is_external=True, rel="noopener noreferrer"),
                                         *([rx.badge("Confirm", color_scheme="amber", size="1")] if confirm else []), align="center"),
                               rx.text(when, size="1")) for name, when, confirm in c.GRAFANA_FOLDERS]),
                rx.hstack(ext_button("Open Grafana", c.GRAFANA_URL, size="1"),
                          rx.text("Sign in with Okta SSO. Set the time range to the run time ±10 min.", size="1", color=MUTED),
                          align="center", spacing="3", wrap="wrap"),
                value="grafana",
            ),
            rx.tabs.content(
                rx.callout("Splunk index, sourcetype and role aren't set yet. Ask DevProd which index your bot logs to.",
                           icon="info", size="1", color_scheme="amber", margin_top="10px"),
                kv([("Useful fields", rx.hstack(*[inline_code(f) for f in ("service", "environment", "session_id", "path")], spacing="2"))]),
                value="splunk",
            ),
            default_value="grafana",
            margin_top="10px",
        ),
    )


def faq() -> rx.Component:
    return rx.box(
        rx.text("Troubleshooting", weight="bold", size="3", margin_bottom="8px"),
        rx.accordion.root(
            *[rx.accordion.item(header=q, content=sub_text(a), value=str(i)) for i, (q, a) in enumerate(c.FAQ)],
            collapsible=True, type="single", variant="ghost", color_scheme="gray",
        ),
        id="onboarding-faq",
        style=CARD,
        padding="16px",
    )


STEP_BUILDERS = {
    "start": start_step, "access": access_step, "local": local_step, "reports": reports_step,
    "ci": ci_step, "ecr": ecr_step, "observe": observe_step,
}
# Same startup failure as onboarding_content.validate(): a step added to STEPS
# without a builder here (or the reverse) stops the app, instead of a KeyError
# at page compile with no hint of which step.
if set(STEP_BUILDERS) != set(c.STEP_IDS):
    raise ValueError(f"STEP_BUILDERS and STEPS differ: {sorted(set(STEP_BUILDERS) ^ set(c.STEP_IDS))}")


def steps_column() -> rx.Component:
    # Debug orders its steps report → logs → local rerun. Each path's order is
    # fixed, so the ordered list is built once per path here instead of per render.
    def ordered(ids: list[str]) -> rx.Component:
        return rx.vstack(*[STEP_BUILDERS[i]() for i in ids], spacing="5", width="100%")

    reordered = [p for p in c.PATHS if p.get("order")]
    body = ordered(c.STEP_IDS)
    for p in reordered:
        body = rx.cond(OnboardingState.path == p["id"], ordered(c.steps_for(p["id"])), body)

    return rx.vstack(
        rx.cond(
            OnboardingState.path != "",
            rx.hstack(
                rx.text("Your path", size="1", weight="bold", text_transform="uppercase", letter_spacing="0.06em", color="var(--c11)"),
                rx.text(OnboardingState.path_label, size="2"),
                align="center", spacing="3", width="100%",
                style={**scale_vars(OnboardingState.path_color), "padding": "12px 16px", "border_radius": "12px",
                       "border": "1px solid var(--c6)", "background": "linear-gradient(90deg,var(--c3),var(--color-panel-solid))"},
            ),
        ),
        body,
        rx.cond(OnboardingState.show_faq, faq()),
        id="onboarding-steps",
        spacing="5",
        width="100%",
        min_width="0",
    )


def onboarding_tab() -> rx.Component:
    return rx.box(
        hero(),
        path_picker(),
        rx.grid(
            sidebar(),
            steps_column(),
            columns=rx.breakpoints(initial="1", md="248px minmax(0, 1fr)"),
            spacing="7",
            align="start",
        ),
        padding_y="2em",
        width="100%",
    )
