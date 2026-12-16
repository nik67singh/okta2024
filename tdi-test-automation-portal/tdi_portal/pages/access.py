"""Access tab (Admin only): manage teams and permissions, and give each
User their teams and permissions. All of it is stored in the database and read
from there."""

import asyncio

import reflex as rx

from tdi_portal import db, roles
from tdi_portal.auth import UserState
from tdi_portal.github_actions import WORKFLOW_PROJECTS
from tdi_portal.pages.dashboard import PANEL
from tdi_portal.pages.onboarding import hero_stat
from tdi_portal.roles import Role
from tdi_portal.ui import GRAD_TEXT, HERO, HERO_BADGE, page_loader, two_columns, wide_page


def _perm_labels(keys) -> str:
    if roles.ALL in keys:
        return roles.ALL_PERMISSIONS_LABEL
    return ", ".join(label for key, label in roles.assignable_permissions() if key in keys) or "—"


def _project_options() -> list[str]:
    return sorted(set(WORKFLOW_PROJECTS.values()) | roles.known_projects())


LOAD_ERROR = "Unable to load access settings. Please try again."


def _read_access() -> dict:
    """Everything the tab shows: users, teams and permissions, read in one go."""
    roles.reload()
    all_teams = roles.all_teams()
    defaults = roles.default_permissions()
    assignable = roles.assignable_permissions()
    builtin = {p.value for p in roles.Permission}
    return {
        "project_options": _project_options(),
        "all_perm_options": [{"key": k, "label": label} for k, label in assignable],
        "permissions": [
            {"key": k, "label": label, "builtin": "1" if k in builtin else ""} for k, label in assignable
        ],
        "teams": [
            {
                "key": t.key,
                "label": t.label,
                "projects": ", ".join(t.projects) or "—",
                "permissions": _perm_labels(set(t.permissions)),
                "deletable": "" if t.key == roles.DEFAULT_TEAM_KEY else "1",
            }
            for t in all_teams
        ],
        "team_options": [{"key": roles.ALL, "label": roles.ALL_TEAMS_LABEL}] + [
            {"key": t.key, "label": t.label} for t in all_teams
        ],
        "perm_options": [{"key": roles.ALL, "label": roles.ALL_PERMISSIONS_LABEL}] + [
            {"key": k, "label": label} for k, label in assignable if k not in defaults
        ],
        "users": [
            {
                "email": u["email"],
                "role": u["role"],
                "last_login": u["last_login"],
                "teams": ", ".join(roles.team_label(t) for t in u["teams"] if t == roles.ALL or roles.team_by_key(t)) or "—",
                # The raw keys (comma-free: team keys are slugs), for counting
                # members: the label "All teams" and labels with commas can't be split back.
                "team_keys": ",".join(t for t in u["teams"] if t == roles.ALL or roles.team_by_key(t)),
                "permissions": _perm_labels(u["permissions"]),
            }
            for u in db.list_users()
        ],
    }


class AccessState(rx.State):
    users: list[dict[str, str]] = []
    new_email: str = ""
    editing: str = ""
    deleting: str = ""
    edit_teams: list[str] = []
    edit_perms: list[str] = []
    teams: list[dict[str, str]] = []
    team_options: list[dict[str, str]] = []  # every team, for the user checklist
    perm_options: list[dict[str, str]] = []  # permissions a user can be given on top of the defaults
    all_perm_options: list[dict[str, str]] = []  # every permission, for teams
    permissions: list[dict[str, str]] = []
    perm_open: bool = False
    perm_key: str = ""  # empty = creating a new permission
    perm_label: str = ""
    deleting_perm: str = ""
    project_options: list[str] = []
    # team editor
    team_open: bool = False
    team_key: str = ""  # empty = creating a new team
    team_name: str = ""
    team_projects: list[str] = []
    team_perms: list[str] = []
    deleting_team: str = ""
    loaded: bool = False  # the current lists were read successfully
    load_error: str = ""
    _refresh_revision: int = 0  # newer loads and mutation refreshes invalidate older reads
    # Saving, adding or deleting a user, team or permission: the button spins, and a
    # second click (queued behind the first) finds nothing left to do instead of a wrong error.
    busy: bool = False

    @rx.var
    def access_stats(self) -> list[dict[str, str]]:
        """The hero's four numbers, from the list already loaded (no extra reads).
        Admins get everything from Okta, so only Users can be "without teams"."""
        users = self.users
        return [
            {"label": "Users", "value": str(len(users)), "icon": "users", "color": "blue"},
            {"label": "Admins", "value": str(sum(u["role"] == Role.ADMIN.value for u in users)),
             "icon": "shield-check", "color": "violet"},
            {"label": "Without teams", "value": str(sum(u["role"] != Role.ADMIN.value and u["teams"] == "—" for u in users)),
             "icon": "user-x", "color": "amber"},
            {"label": "Never logged in", "value": str(sum(u["last_login"] == "Never" for u in users)),
             "icon": "clock", "color": "gray"},
        ]

    @rx.var
    def needs_attention(self) -> list[dict[str, str]]:
        """Side column: Users who can't see any project yet (no team), then
        anyone who has never logged in. From the loaded list; at most 8."""
        out = [{"email": u["email"], "why": "no team yet"} for u in self.users
               if u["role"] != Role.ADMIN.value and u["teams"] == "—"]
        out += [{"email": u["email"], "why": "never logged in"} for u in self.users
                if u["last_login"] == "Never" and all(o["email"] != u["email"] for o in out)]
        return out[:8]

    @rx.var
    def team_sizes(self) -> list[dict[str, str]]:
        """Side column: each team and how many Users are in it."""
        out = []
        for t in self.teams:
            # Membership by key, with the same rule as access checks: an
            # "All teams" grant is in every team. Each user counts once.
            n = sum(1 for u in self.users if roles.in_team((u.get("team_keys") or "").split(","), t["key"]))
            out.append({"label": t["label"], "count": str(n)})
        return out

    async def _require_admin(self) -> bool:
        return (await self.get_state(UserState)).is_admin

    def _publish(self, data: dict):
        for name, value in data.items():
            setattr(self, name, value)
        self.loaded, self.load_error = True, ""

    def _refresh(self):
        self._refresh_revision += 1  # a load still reading is now out of date
        try:
            data = _read_access()
        except Exception:
            # The write went through; the re-read didn't. Offer Retry rather than
            # leave the tables waiting on a load that won't publish any more.
            self.load_error = LOAD_ERROR
            raise
        self._publish(data)

    @rx.event(background=True)
    async def load(self):
        """In the background, so the page's other loads (and a shared ?tab=
        link) don't wait on the lists; the tables show a skeleton meanwhile."""
        async with self:
            if not await self._require_admin():
                return
            self._refresh_revision += 1
            revision = self._refresh_revision
            self.loaded, self.load_error = False, ""
        try:
            data = await asyncio.get_running_loop().run_in_executor(None, _read_access)
        except Exception:
            async with self:
                if revision == self._refresh_revision:
                    self.load_error = LOAD_ERROR
            return
        async with self:
            if revision == self._refresh_revision:
                self._publish(data)

    @rx.event
    async def start_edit(self, email: str):
        if not await self._require_admin():
            return
        self.edit_teams, perms = db.get_grants(email)
        self.edit_perms = perms
        self.editing = email

    @rx.event
    def toggle_team(self, key: str, on: bool):
        self.edit_teams = [t for t in self.edit_teams if t != key] + ([key] if on else [])

    @rx.event
    def toggle_perm(self, key: str, on: bool):
        self.edit_perms = [p for p in self.edit_perms if p != key] + ([key] if on else [])

    @rx.event
    async def save(self):
        if self.busy or not self.editing:
            return  # already saved by the first click
        # Re-checked here: the UI being hidden is not enforcement.
        me = await self.get_state(UserState)
        if not me.is_admin:
            yield rx.toast.error("Admins only")
            return
        self.busy = True
        yield  # show the spinner before the database write
        try:
            db.set_grants(self.editing, self.edit_teams, self.edit_perms, granted_by=me.email)
            self.editing = ""
            self._refresh()
        finally:
            self.busy = False
        yield rx.toast.success("Access updated")

    @rx.event
    def set_new_email(self, value: str):
        self.new_email = value

    @rx.event
    async def add_user(self):
        email = self.new_email.strip().lower()
        if self.busy or not email:
            return  # empty field (the button is disabled then), or already added by the first submit
        if not (await self._require_admin()):
            yield rx.toast.error("Admins only")
            return
        if "@" not in email or " " in email:
            yield rx.toast.error("Enter a valid email address")
            return
        self.busy = True
        yield
        try:
            db.add_user(email)
            self.new_email = ""
            self._refresh()
        finally:
            self.busy = False
        yield AccessState.start_edit(email)  # straight into the checklist

    @rx.event
    def cancel(self):
        self.editing = ""

    @rx.event
    async def ask_delete(self, email: str):
        if await self._require_admin():
            self.deleting = email

    @rx.event
    def cancel_delete(self):
        self.deleting = ""

    @rx.event
    async def confirm_delete(self):
        email = self.deleting
        if self.busy or not email:
            return  # already removed by the first click
        # Re-checked here: the UI being hidden is not enforcement.
        me = await self.get_state(UserState)
        if not me.is_admin:
            self.deleting = ""
            yield rx.toast.error("Admins only")
            return
        if email == me.email:
            self.deleting = ""
            yield rx.toast.error("You can't remove yourself")
            return
        self.busy = True
        yield  # the dialog stays open, its Delete button spinning
        try:
            if next((u for u in db.list_users() if u["email"] == email), {}).get("role") == Role.ADMIN.value:
                message = rx.toast.error("Admins come from Okta and can't be removed here")
            else:
                db.delete_user(email)
                self._refresh()
                message = rx.toast.success(f"Removed {email}")
        finally:
            self.busy, self.deleting = False, ""
        yield message

    @rx.event
    def set_open(self, open: bool):
        if not open:
            self.editing = ""

    # ---- teams ----

    @rx.event
    async def new_team(self):
        # Not before the lists arrive: the dialog's project and permission options come with them.
        if self.loaded and await self._require_admin():
            self.team_key, self.team_name, self.team_projects, self.team_perms = "", "", [], []
            self.team_open = True

    @rx.event
    async def edit_team(self, key: str):
        if not await self._require_admin():
            return
        team = roles.team_by_key(key)
        if team is None:
            return
        self.team_key, self.team_name = team.key, team.label
        self.team_projects = list(team.projects)
        self.team_perms = sorted(team.permissions)
        self.team_open = True

    @rx.event
    def set_team_name(self, value: str):
        self.team_name = value

    @rx.event
    def toggle_team_project(self, key: str, on: bool):
        self.team_projects = [p for p in self.team_projects if p != key] + ([key] if on else [])

    @rx.event
    def toggle_team_perm(self, key: str, on: bool):
        self.team_perms = [p for p in self.team_perms if p != key] + ([key] if on else [])

    @rx.event
    def set_team_open(self, open: bool):
        self.team_open = open

    @rx.event
    async def save_team(self):
        if self.busy or not self.team_open:
            return  # already saved by the first click
        me = await self.get_state(UserState)
        if not me.is_admin:
            yield rx.toast.error("Admins only")
            return
        name = self.team_name.strip()
        if not name or len(name) > 100:
            yield rx.toast.error("Enter a team name (up to 100 characters)")
            return
        key = self.team_key or roles.team_key_for(name)
        if not key:
            yield rx.toast.error("Team name needs letters or digits")
            return
        if not self.team_key and roles.team_by_key(key):
            yield rx.toast.error("A team with that name already exists")
            return
        valid = {k for k, _ in roles.assignable_permissions()}
        self.busy = True
        yield  # show the spinner before the database write
        try:
            db.save_team(key, name, self.team_projects, [p for p in self.team_perms if p in valid], by=me.email)
            self.team_open = False
            self._refresh()
        finally:
            self.busy = False
        yield rx.toast.success("Team saved")

    @rx.event
    async def ask_delete_team(self, key: str):
        if await self._require_admin():
            self.deleting_team = key

    @rx.event
    def cancel_delete_team(self):
        self.deleting_team = ""

    @rx.event
    async def confirm_delete_team(self):
        key = self.deleting_team
        if self.busy or not key:
            return  # already deleted by the first click
        me = await self.get_state(UserState)
        if not me.is_admin:
            self.deleting_team = ""
            yield rx.toast.error("Admins only")
            return
        if key == roles.DEFAULT_TEAM_KEY:
            self.deleting_team = ""
            yield rx.toast.error("The default team can't be deleted")
            return
        self.busy = True
        yield  # the dialog stays open, its Delete button spinning
        try:
            db.delete_team(key)
            self._refresh()
        finally:
            self.busy, self.deleting_team = False, ""
        yield rx.toast.success("Team deleted")

    # ---- permissions ----

    @rx.event
    async def new_permission(self):
        if self.loaded and await self._require_admin():
            self.perm_key, self.perm_label = "", ""
            self.perm_open = True

    @rx.event
    async def edit_permission(self, key: str):
        if not await self._require_admin():
            return
        label = dict(roles.assignable_permissions()).get(key)
        if label is not None:
            self.perm_key, self.perm_label, self.perm_open = key, label, True

    @rx.event
    def set_perm_label(self, value: str):
        self.perm_label = value

    @rx.event
    def set_perm_open(self, open: bool):
        self.perm_open = open

    @rx.event
    async def save_permission(self):
        if self.busy or not self.perm_open:
            return  # already saved by the first click
        me = await self.get_state(UserState)
        if not me.is_admin:
            yield rx.toast.error("Admins only")
            return
        label = self.perm_label.strip()
        if not label or len(label) > 100:
            yield rx.toast.error("Enter a permission name (up to 100 characters)")
            return
        key = self.perm_key or roles.key_for(label)
        if not key or key in roles.RESERVED_PERMISSION_KEYS:
            yield rx.toast.error("Pick a different permission name")
            return
        if not self.perm_key and key in dict(roles.assignable_permissions()):
            yield rx.toast.error(f"A permission with key '{key}' already exists")
            return
        self.busy = True
        yield  # show the spinner before the database write
        try:
            db.save_permission(key, label, by=me.email)
            self.perm_open = False
            self._refresh()
        finally:
            self.busy = False
        yield rx.toast.success("Permission saved")

    @rx.event
    async def ask_delete_permission(self, key: str):
        if await self._require_admin():
            self.deleting_perm = key

    @rx.event
    def cancel_delete_permission(self):
        self.deleting_perm = ""

    @rx.event
    async def confirm_delete_permission(self):
        key = self.deleting_perm
        if self.busy or not key:
            return  # already deleted by the first click
        me = await self.get_state(UserState)
        if not me.is_admin:
            self.deleting_perm = ""
            yield rx.toast.error("Admins only")
            return
        self.busy = True
        yield  # the dialog stays open, its Delete button spinning
        try:
            if db.delete_permission(key):
                self._refresh()
                message = rx.toast.success("Permission deleted")
            else:
                message = rx.toast.error("Built-in permissions can't be deleted")
        finally:
            self.busy, self.deleting_perm = False, ""
        yield message

def _check_option(selected, handler):
    return lambda o: rx.checkbox(
        o["label"], checked=selected.contains(o["key"]), on_change=lambda on: handler(o["key"], on)
    )


def _row(u) -> rx.Component:
    return rx.table.row(
        rx.table.cell(u["email"]),
        rx.table.cell(rx.badge(u["role"], variant="soft")),
        rx.table.cell(u["teams"]),
        rx.table.cell(u["permissions"]),
        rx.table.cell(u["last_login"]),
        rx.table.cell(
            rx.cond(
                u["role"] == Role.ADMIN.value,
                rx.text("Full access", size="1", color_scheme="gray"),
                rx.hstack(
                    rx.button("Edit", size="1", variant="soft", on_click=AccessState.start_edit(u["email"])),
                    rx.button(
                        "Delete",
                        size="1",
                        variant="soft",
                        color_scheme="red",
                        on_click=AccessState.ask_delete(u["email"]),
                    ),
                    spacing="2",
                ),
            )
        ),
    )


def _dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Edit access"),
            rx.dialog.description(AccessState.editing),
            rx.vstack(
                rx.text("Teams", weight="bold", size="2"),
                rx.foreach(AccessState.team_options, _check_option(AccessState.edit_teams, AccessState.toggle_team)),
                rx.text("Extra permissions", weight="bold", size="2"),
                rx.foreach(AccessState.perm_options, _check_option(AccessState.edit_perms, AccessState.toggle_perm)),
                spacing="2",
                margin_y="12px",
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.cancel,
                          disabled=AccessState.busy),
                rx.button("Save", on_click=AccessState.save, loading=AccessState.busy),
                justify="end",
            ),
        ),
        open=AccessState.editing != "",
        on_open_change=AccessState.set_open,
    )


def _team_row(t) -> rx.Component:
    return rx.table.row(
        rx.table.cell(t["label"]),
        rx.table.cell(t["projects"]),
        rx.table.cell(t["permissions"]),
        rx.table.cell(
            rx.hstack(
                rx.button("Edit", size="1", variant="soft", on_click=AccessState.edit_team(t["key"])),
                rx.cond(
                    t["deletable"] != "",
                    rx.button(
                        "Delete", size="1", variant="soft", color_scheme="red",
                        on_click=AccessState.ask_delete_team(t["key"]),
                    ),
                ),
                spacing="2",
            )
        ),
    )


def _team_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(AccessState.team_key == "", "New team", "Edit team")),
            rx.vstack(
                rx.input(placeholder="Team name", value=AccessState.team_name, on_change=AccessState.set_team_name),
                rx.text("Projects it owns", weight="bold", size="2"),
                rx.foreach(
                    AccessState.project_options,
                    lambda p: rx.checkbox(
                        p,
                        checked=AccessState.team_projects.contains(p),
                        on_change=lambda on: AccessState.toggle_team_project(p, on),
                    ),
                ),
                rx.text("Permissions its members get", weight="bold", size="2"),
                rx.foreach(
                    AccessState.all_perm_options,
                    _check_option(AccessState.team_perms, AccessState.toggle_team_perm),
                ),
                spacing="2",
                margin_y="12px",
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.set_team_open(False),
                          disabled=AccessState.busy),
                rx.button("Save", on_click=AccessState.save_team, loading=AccessState.busy),
                justify="end",
            ),
        ),
        open=AccessState.team_open,
        on_open_change=AccessState.set_team_open,
    )


def _perm_row(p) -> rx.Component:
    return rx.table.row(
        rx.table.cell(p["label"]),
        rx.table.cell(rx.code(p["key"])),
        rx.table.cell(rx.cond(p["builtin"] != "", "Built-in", "Custom")),
        rx.table.cell(
            rx.hstack(
                rx.button("Rename", size="1", variant="soft", on_click=AccessState.edit_permission(p["key"])),
                rx.cond(
                    p["builtin"] == "",
                    rx.button(
                        "Delete", size="1", variant="soft", color_scheme="red",
                        on_click=AccessState.ask_delete_permission(p["key"]),
                    ),
                ),
                spacing="2",
            )
        ),
    )


def _permission_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(AccessState.perm_key == "", "New permission", "Rename permission")),
            rx.dialog.description(
                rx.cond(
                    AccessState.perm_key == "",
                    "The key is made from the name and can't change afterwards.",
                    "Key (used by the backend): " + AccessState.perm_key,
                )
            ),
            rx.input(
                placeholder="Permission name", value=AccessState.perm_label, on_change=AccessState.set_perm_label,
                margin_y="12px",
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.set_perm_open(False),
                          disabled=AccessState.busy),
                rx.button("Save", on_click=AccessState.save_permission, loading=AccessState.busy),
                justify="end",
            ),
        ),
        open=AccessState.perm_open,
        on_open_change=AccessState.set_perm_open,
    )


def _delete_permission_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete permission?"),
            rx.alert_dialog.description(
                "It is removed from every team, user. Backend checks for its key will fail for everyone but Admins."
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.cancel_delete_permission,
                          disabled=AccessState.busy),
                rx.button("Delete", color_scheme="red", on_click=AccessState.confirm_delete_permission,
                          loading=AccessState.busy),
                justify="end",
                margin_top="16px",
            ),
        ),
        open=AccessState.deleting_perm != "",
    )


def _permissions_section() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.heading("Permissions", size="4"),
            rx.button("Add permission", size="1", variant="soft", on_click=AccessState.new_permission,
                      disabled=~AccessState.loaded),
            align="center",
        ),
        rx.text(
            "Code checks a permission by its key, e.g. UserState.can(\"key\"). "
            "Built-in permissions are already checked by the portal; new ones apply once code references their key.",
            size="2",
            color_scheme="gray",
        ),
        _loaded_table(AccessState.permissions, ["Name", "Key", "Type", ""], _perm_row, "No permissions yet."),
        _permission_dialog(),
        _delete_permission_dialog(),
        spacing="3",
        width="100%",
    )


def _delete_team_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete team?"),
            rx.alert_dialog.description(
                "Members lose access through this team, and its projects fall back to the default team."
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.cancel_delete_team,
                          disabled=AccessState.busy),
                rx.button("Delete", color_scheme="red", on_click=AccessState.confirm_delete_team,
                          loading=AccessState.busy),
                justify="end",
                margin_top="16px",
            ),
        ),
        open=AccessState.deleting_team != "",
    )


def _teams_section() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.heading("Teams", size="4"),
            rx.button("Add team", size="1", variant="soft", on_click=AccessState.new_team,
                      disabled=~AccessState.loaded),
            align="center",
        ),
        rx.text(
            "A team owns projects and carries a permission set that its members get. "
            "Changes apply on the next page load or refresh.",
            size="2",
            color_scheme="gray",
        ),
        _loaded_table(AccessState.teams, ["Team", "Projects", "Permissions", ""], _team_row, "No teams yet."),
        _team_dialog(),
        _delete_team_dialog(),
        spacing="3",
        width="100%",
    )


def _delete_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Remove user?"),
            rx.alert_dialog.description(
                AccessState.deleting
                + " and all their team and permission grants will be deleted. If they still have "
                "Okta access they reappear on their next login with default permissions only."
            ),
            rx.hstack(
                rx.button("Cancel", variant="soft", color_scheme="gray", on_click=AccessState.cancel_delete,
                          disabled=AccessState.busy),
                rx.button("Delete", color_scheme="red", on_click=AccessState.confirm_delete, loading=AccessState.busy),
                justify="end",
                margin_top="16px",
            ),
        ),
        open=AccessState.deleting != "",
    )


def _loaded_table(items, headers: list[str], row, empty: str) -> rx.Component:
    """One Access list: a load error with Retry, a skeleton while reading, the
    table, or `empty`. All three lists come from the same read, so they share it."""
    return rx.box(
        rx.cond(
            AccessState.load_error != "",
            rx.center(
                rx.vstack(
                    rx.callout(AccessState.load_error, icon="triangle_alert", color_scheme="red", size="1"),
                    rx.button("Retry", on_click=AccessState.load, variant="soft"),
                    align="center",
                ),
                height="120px",
            ),
            rx.cond(
                AccessState.loaded,
                rx.cond(
                    items.length() > 0,
                    rx.table.root(
                        rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in headers])),
                        rx.table.body(rx.foreach(items, row)),
                        width="100%",
                        class_name="portal-table",
                    ),
                    rx.center(rx.text(empty, size="2", color_scheme="gray"), height="120px"),
                ),
                rx.skeleton(rx.box(height="160px"), loading=True, width="100%"),
            ),
        ),
        padding="8px 12px",
        width="100%",
        **PANEL,
    )


def _users_table() -> rx.Component:
    return _loaded_table(AccessState.users, ["Email", "Role", "Teams", "Permissions", "Last login", ""], _row,
                         "No users yet.")


def _users_section() -> rx.Component:
    return rx.vstack(
        rx.form(
            rx.hstack(
                rx.input(
                    placeholder="Add user by Okta email",
                    value=AccessState.new_email,
                    on_change=AccessState.set_new_email,
                    aria_label="Add user by Okta email",
                    width="100%",
                    max_width="320px",
                ),
                rx.button(
                    "Add & assign",
                    type="submit",
                    variant="soft",
                    loading=AccessState.busy & (AccessState.editing == "") & (AccessState.deleting == ""),
                    # Explicit disabled overrides Radix's own disable-while-loading, so include busy.
                    disabled=(AccessState.new_email.strip() == "") | AccessState.busy,
                ),
                wrap="wrap",
                width="100%",
            ),
            on_submit=lambda _: AccessState.add_user(),
            width="100%",
        ),
        _users_table(),
        _dialog(),
        _delete_dialog(),
        spacing="3",
        width="100%",
    )


def _tab(label: str, value: str, count) -> rx.Component:
    return rx.tabs.trigger(
        rx.hstack(rx.text(label), rx.badge(count, variant="soft", size="1"), spacing="2", align="center"),
        value=value,
    )


def hero() -> rx.Component:
    """Banner like the other tabs': who can use the portal, and how many still need access set."""
    return rx.box(
        rx.box(
            rx.badge(rx.icon("lock", size=12), "Access · Admins only", variant="surface", color_scheme="gray",
                     high_contrast=True, radius="full", style=HERO_BADGE),
            rx.heading("Access ", rx.el.span("management", style=GRAD_TEXT),
                       size="8", weight="bold", margin_top="14px", margin_bottom="10px", letter_spacing="-0.03em"),
            rx.text("Users appear here after their first login. Admin and User come from Okta; "
                    "teams and permissions are set here.", size="3", opacity="0.88", max_width="560px"),
        ),
        # Hidden until the list is read: zeros before that would look like real numbers.
        rx.cond(AccessState.loaded,
                rx.grid(rx.foreach(AccessState.access_stats, hero_stat), columns=rx.breakpoints(initial="1", xs="2"), spacing="3")),
        style=HERO,
    )


def _side_title(text: str) -> rx.Component:
    return rx.text(text, size="1", weight="bold", color="var(--gray-11)", text_transform="uppercase",
                   letter_spacing=".08em", margin_bottom="8px")


def attention_card() -> rx.Component:
    def row(u) -> rx.Component:
        return rx.hstack(rx.icon("user-x", size=14, color="var(--amber-10)", flex_shrink="0"),
                         rx.text(u["email"], size="2", style={"overflow": "hidden", "text_overflow": "ellipsis",
                                                              "white_space": "nowrap"}, flex="1", min_width="0"),
                         rx.badge(u["why"], color_scheme="amber", variant="soft", size="1", flex_shrink="0"),
                         spacing="2", align="center", width="100%", padding="6px 0",
                         border_bottom="1px solid var(--gray-a4)")
    return rx.box(
        _side_title("Needs attention"),
        rx.cond(AccessState.needs_attention.length() > 0,
                rx.box(rx.foreach(AccessState.needs_attention, row)),
                rx.hstack(rx.icon("circle-check", size=14, color="var(--green-10)"),
                          rx.text("Everyone has a team and has logged in.", size="2", color="var(--gray-11)"),
                          spacing="2", align="center")),
        style=PANEL, padding="16px", width="100%",
    )


def teams_card() -> rx.Component:
    def row(t) -> rx.Component:
        return rx.hstack(rx.text(t["label"], size="2"), rx.spacer(),
                         rx.badge(t["count"], " ", rx.cond(t["count"] == "1", "user", "users"), variant="soft",
                                  color_scheme="gray", size="1"),
                         width="100%", align="center", padding="5px 0")
    return rx.box(_side_title("Teams"), rx.foreach(AccessState.team_sizes, row), style=PANEL, padding="16px", width="100%")


def how_access_card() -> rx.Component:
    return rx.box(
        _side_title("How access works"),
        rx.el.ol(
            rx.el.li("Admin or User comes from the person's Okta groups; it can't be changed here."),
            rx.el.li("A team decides which projects a User sees, and carries a permission set its members get."),
            rx.el.li("Permissions given to a person add to their teams' sets. Admins hold everything."),
            style={"margin": "0", "padding_left": "18px", "list_style": "decimal", "font_size": "13px", "line_height": "1.7",
                   "color": "var(--gray-11)"},
        ),
        style=PANEL, padding="16px", width="100%",
    )


def access_tab() -> rx.Component:
    # The Accessibility tab's structure: wide, the Users / Teams / Permissions
    # tables in the main column, who needs attention and the teams beside them.
    return rx.cond(
        UserState.is_admin,
        wide_page(
            hero(),
            two_columns(main=[rx.tabs.root(
                rx.tabs.list(
                    _tab("Users", "users", AccessState.users.length()),
                    _tab("Teams", "teams", AccessState.teams.length()),
                    _tab("Permissions", "permissions", AccessState.permissions.length()),
                ),
                rx.tabs.content(_users_section(), value="users", padding_top="16px"),
                rx.tabs.content(_teams_section(), value="teams", padding_top="16px"),
                rx.tabs.content(_permissions_section(), value="permissions", padding_top="16px"),
                default_value="users",
                width="100%",
            )],
                side=[rx.cond(AccessState.loaded, attention_card()), rx.cond(AccessState.loaded, teams_card()),
                      how_access_card()]),
        ),
        # Not "Admins only" to an Admin whose identity hasn't arrived yet.
        rx.cond(UserState.user_checked, rx.callout("Admins only.", icon="lock", color_scheme="red"),
                page_loader("Checking your access…")),
    )
