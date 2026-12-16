"""Single source of truth for roles, teams and permissions.

Two layers:
  * Role  — comes from Okta OIG via the groups claim: Admin or User. Nothing
            finer lives in Okta.
  * Team / Permission — configured by an Admin on the Access tab and stored in
            the database (see db.py). A Team owns projects and carries a
            permission set; a User gets the permissions of every team they are
            in, plus the defaults and any individual grants. Admins implicitly
            hold everything.

Teams and permissions are data: BUILTIN_TEAMS and PERMISSION_LABELS only seed
the database; DEFAULT_PERMISSIONS (what every signed-in User gets) is fixed in code. The Permission
enum names the built-in permissions the code already checks; an Admin can add
more on the Access tab and the backend references them by key. To gate an
action, call UserState.can(Permission.X) or UserState.can("my_key") server-side
— hiding a button is not enforcement.
"""

import re
import time
from dataclasses import dataclass
from enum import Enum

from tdi_portal import db

GROUP_PREFIX = "tdi-devprod-portal-"


class Role(str, Enum):
    """Value is the UI label; the Okta group is GROUP_PREFIX + name.lower()."""

    ADMIN = "Admin"
    USER = "User"

    @property
    def group(self) -> str:
        return GROUP_PREFIX + self.name.lower()


class Permission(str, Enum):
    VIEW_REPORTS = "view_reports"
    TRIGGER_JOB = "trigger_job"
    ONBOARD_TEST = "onboard_test"
    RUN_AXE_SCAN = "run_axe_scan"
    MANAGE_ACCESS = "manage_access"  # Admin only; not assignable in the UI


PERMISSION_LABELS = {
    Permission.VIEW_REPORTS: "View reports",
    Permission.TRIGGER_JOB: "Trigger jobs",
    Permission.ONBOARD_TEST: "Onboard tests",
    Permission.RUN_AXE_SCAN: "Run accessibility scans",
}
# Every signed-in User gets these before any grant. Fixed in code, not editable.
DEFAULT_PERMISSIONS = frozenset({Permission.VIEW_REPORTS})
# Never assignable or creatable: MANAGE_ACCESS is Admin-only, "*" is the All grant.
RESERVED_PERMISSION_KEYS = frozenset({Permission.MANAGE_ACCESS.value, "*"})

# Stored in user_grants as a team or a permission: "all teams" / "all assignable
# permissions", for someone who should see and do everything but isn't an Admin
# (MANAGE_ACCESS, and so the Access tab, stays Admin-only).
ALL = "*"
ALL_TEAMS_LABEL = "All teams"
ALL_PERMISSIONS_LABEL = "All permissions"

# Projects with no team of their own (infra, or a workflow the portal doesn't
# track) belong to this one. It can't be deleted.
DEFAULT_TEAM_KEY = "devprod"

# Seed only: written to the database the first time the portal starts.
BUILTIN_TEAMS = [
    {"key": "okta_one", "label": "Okta One", "projects": ["okta_one"], "permissions": []},
    {"key": "okta_one_studio", "label": "Okta One Studio", "projects": ["okta_one_studio"], "permissions": []},
    {"key": "external_cs", "label": "External CS", "projects": ["external_cs"], "permissions": []},
    {"key": "udp", "label": "UDP", "projects": ["okta_one_udp"], "permissions": []},
    {"key": DEFAULT_TEAM_KEY, "label": "DevProd", "projects": [], "permissions": []},
]


@dataclass(frozen=True)
class Team:
    key: str
    label: str
    projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()  # permission keys


@dataclass(frozen=True)
class _Config:
    teams: dict[str, Team]
    defaults: frozenset[str]
    permissions: dict[str, str]  # assignable permission key -> label, builtin first


def _keep(keys, valid) -> frozenset[str]:
    return frozenset(k for k in keys if k in valid)


# Read from the database, then reused for CONFIG_TTL seconds: the Dashboard asks
# per row. Edits on the Access tab call reload() so this server sees them at once;
# other tasks pick them up within the TTL.
CONFIG_TTL = 10.0
_cache: tuple[float, _Config] | None = None


def reload() -> None:
    global _cache
    _cache = None


def _config() -> _Config:
    global _cache
    cached = _cache  # read once: reload() may clear it from another thread
    if cached is not None and time.monotonic() - cached[0] < CONFIG_TTL:
        return cached[1]
    db.seed_config(
        BUILTIN_TEAMS,
        [{"key": p.value, "label": label} for p, label in PERMISSION_LABELS.items()],
    )
    permissions = {p["key"]: p["label"] for p in db.list_permissions()}
    teams = {
        t["key"]: Team(t["key"], t["label"], tuple(t["projects"]), _keep(t["permissions"], permissions))
        for t in db.list_teams()
    }
    if DEFAULT_TEAM_KEY not in teams:  # never leave projects without an owner
        teams[DEFAULT_TEAM_KEY] = Team(DEFAULT_TEAM_KEY, "DevProd")
    config = _Config(teams, _keep((p.value for p in DEFAULT_PERMISSIONS), permissions), permissions)
    _cache = (time.monotonic(), config)
    return config


def assignable_permissions() -> list[tuple[str, str]]:
    """(key, label) of every permission an Admin can hand out."""
    return list(_config().permissions.items())


def permission_label(key: str) -> str:
    return ALL_PERMISSIONS_LABEL if key == ALL else _config().permissions.get(key, key)


def all_teams() -> list[Team]:
    return sorted(_config().teams.values(), key=lambda t: t.label.lower())


def team_by_key(key: str) -> Team | None:
    return _config().teams.get(key)


def team_label(key: str) -> str:
    if key == ALL:
        return ALL_TEAMS_LABEL
    team = team_by_key(key)
    return team.label if team else key


def team_for_project(project: str | None) -> Team:
    teams = _config().teams
    for team in teams.values():
        if project and project in team.projects:
            return team
    return teams[DEFAULT_TEAM_KEY]


def known_projects() -> set[str]:
    """Projects some team owns explicitly."""
    return {p for t in _config().teams.values() for p in t.projects}


def default_permissions() -> frozenset[str]:
    return _config().defaults


def key_for(label: str) -> str:
    """A stable storage key for a new team or permission, from its name."""
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:60]


team_key_for = key_for


def role_from_groups(groups) -> Role:
    """Admin if the user is in the Okta admin group; everyone else is a User."""
    if isinstance(groups, str):
        groups = [groups]
    return Role.ADMIN if Role.ADMIN.group in (groups or []) else Role.USER


def effective_permissions(role: Role, granted, team_keys=()) -> frozenset[str]:
    """Permission keys: defaults + the permission sets of the user's teams + their
    individual grants. "All permissions" grants every assignable one; "All teams"
    brings every team's set. Admins hold everything, including MANAGE_ACCESS."""
    config = _config()
    if role is Role.ADMIN:
        return frozenset(config.permissions) | {Permission.MANAGE_ACCESS.value}
    perms = set(config.defaults) | set(_keep(granted, config.permissions))
    if ALL in granted:
        perms |= set(config.permissions)
    for key in (config.teams if ALL in team_keys else team_keys):
        if key in config.teams:
            perms |= config.teams[key].permissions
    return frozenset(perms)


def in_team(team_keys, team_key: str) -> bool:
    return ALL in team_keys or team_key in team_keys


def team_permissions(role: Role, granted, team_key: str) -> frozenset[str]:
    """What this user may do within one team (assuming they're in it): Admins
    everything; a User the defaults, their individual grants and that team's set."""
    config = _config()
    if role is Role.ADMIN:
        return frozenset(config.permissions) | {Permission.MANAGE_ACCESS.value}
    team = config.teams.get(team_key)
    if team is None:
        return frozenset()
    extra = set(config.permissions) if ALL in granted else set(_keep(granted, config.permissions))
    return config.defaults | team.permissions | extra
