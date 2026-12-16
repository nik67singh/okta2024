from enum import Enum

from skills.status import SkillStatus


class CollectionSource(str, Enum):
    Kendra = "Kendra"
    UDP = "UDP"


class ConsumerKind(str, Enum):
    Skill = "skill"
    Agent = "agent"


# skill.status value of a retired ("Deactivated") Expert Agent (BTGAI-3776). Only the super-admin
# deactivate/reactivate routes in skills/routes.py may move a skill into or out of it, and a skill
# in this status is read-only everywhere.
SKILL_STATUS_DEACTIVATED = SkillStatus.Deactivated


class ToolStatus(str, Enum):
    """The states of an MCP tool registration (`agent_tools.status`, BTGAI-3257).

    Mirror of the `agent_tools_status_check` constraint on agent_tools.status.
    """

    Active = "active"
    Pending = "pending"
    Disabled = "disabled"

    def __str__(self) -> str:
        """The label, not "ToolStatus.Active" — see StudioEntityType.__str__ for why."""
        return self.value


class TransitionStatus(str, Enum):
    """The review-workflow states for `DataSourceConfig`/`DataCollectionConfig`.

    Backs `VALID_TRANSITIONS` and the `status` field on the transition request
    bodies in rag/routes.py, so Pydantic rejects unknown status strings with a
    422 instead of routes.py silently falling through `VALID_TRANSITIONS.get(...)`
    to an empty set. The `status` DB column itself stays `Text` (migrations for
    these RAG tables are owned by the connectors repo, not this one), so this is
    an application-layer contract, not a Postgres enum — do not assume the two
    are kept in sync by anything other than manual review.
    """

    Draft = "draft"
    PendingReview = "pending_review"
    Approved = "approved"
    Rejected = "rejected"
    Active = "active"
    Inactive = "inactive"
    Archived = "archived"

    def __str__(self) -> str:
        """The label, not "TransitionStatus.Draft" — see StudioEntityType.__str__ for why."""
        return self.value


class StudioEntityType(str, Enum):
    """Mirror of the Postgres `studio_entity_type` enum — the scope an `owner` grant can name.

    Product nouns, singular, and deliberately NOT table names so renaming a table cannot
    invalidate stored grants; that reasoning lives with the DDL, in the revision that runs
    CREATE TYPE studio_entity_type.

    UNVERIFIED COPY. Nothing in this repo checks these labels against that DDL — the migration
    is not here, and a test that scanned for it was removed when it left. So this list can drift
    from the database silently, in either direction: a label added by a revision this build
    predates is simply unknown here, and a member whose spelling no longer matches a real label
    produces `CAST('...' AS studio_entity_type)` errors at the point of use. Treat editing these
    members as editing schema, and check the migration chain rather than this file. That exposure
    is why `owned_entity_ids` groups off whatever values the rows actually carry instead of
    filtering through this enum, and why the `ownership` map of GET /api/rbac/access is annotated
    Dict[str, ...] and merely documents these labels rather than enforcing them.

    Declaration order is meant to match the DDL. Postgres orders an enum by declaration, so
    reordering these members would misdescribe how `ORDER BY entity_type` actually sorts — and
    with the pin gone, nothing but review will catch it.

    A `str` mixin, not a bare Enum, and code depends on that: members key the per-type
    registries in middleware/rbac.py, which are looked up with the raw string an HTTP path
    param carries. `hash(StudioEntityType.Skill) == hash("skill")`, so both spellings reach the
    same entry. Dropping the mixin would turn every one of those lookups into a silent miss.

    `eval` is absent because the DB enum has no such label — an eval carries no owner row and
    derives permission from its parent Expert Agents (design R3). So not every entity-type
    string in this codebase is a member of this enum, and a payload keyed by entity type (the
    `ownership` map of GET /api/rbac/access) cannot be typed as Dict[StudioEntityType, ...].
    """

    Skill = "skill"
    Tool = "tool"
    DocumentCollection = "document_collection"
    UdpDataCollection = "udp_data_collection"
    UdpDataSource = "udp_data_source"

    def __str__(self) -> str:
        """The label, not "StudioEntityType.Skill".

        Load bearing, and NOT cosmetic. Python 3.11 changed __format__ on mixin enums to include
        the class name, so without this an f-string of a member renders "StudioEntityType.Skill"
        — and members reach three format strings that already existed and expect the bare label:
        middleware/rbac.py's audit field `entity=f"{entity_type}:{entity_id}"`, and the
        404/403 detail messages beside it ("No such skill: ..."), which are user facing.

        Overriding __str__ is enough for %s and format() alike: Enum.__format__ delegates to
        str(self). Pinned by tests/test_studio_enums.py, because the failure is a wrong string in
        a log line and an error message rather than an exception, and nothing else would catch it.
        """
        return self.value


class StudioRbacResource(str, Enum):
    """Mirror of the Postgres `studio_rbac_resource` enum (BTGAI-3248) — the `resource` half
    of a `studio_rbac_policy` row's (resource, action) key.

    The first five are the resources BTGAI-3248 names (see the RFD's permission matrix and
    require_policy's call sites in skills/routes.py and eval_routes.py). Dashboard, Tools and
    Data (BTGAI-3773) gate only which Studio pages render for a caller; the Tools and Data API
    routes keep their own guards and never call require_policy() with these.

    Unlike StudioEntityType, this IS checked against the live database: middleware.rbac's
    verify_rbac_enums_match_db() compares this enum's members against the live
    studio_rbac_resource Postgres type once at app startup (main.py's `_verify_rbac_enums`
    hook) and crashes startup on any mismatch — see that function's docstring for why a
    startup check is the right point rather than sourcing the enum from the database
    directly. See StudioEntityType's docstring for why this is a `str` mixin.
    """

    Skill = "skill"
    Chat = "chat"
    EvalRun = "eval_run"
    Dataset = "dataset"
    Feedback = "feedback"
    # Page-read resources for Studio's no-role experience (BTGAI-3773, migration
    # 202610190000). Only the UI reads these — no route calls require_policy() on them.
    Dashboard = "dashboard"
    Tools = "tools"
    Data = "data"
    # Page-read resource for /digital-coworkers (BTGAI-3773, migration 202610210002); the page
    # used to follow skill:read. Same rule: only the UI reads it.
    Coworkers = "coworkers"

    def __str__(self) -> str:
        return self.value


class StudioRbacAction(str, Enum):
    """Mirror of the Postgres `studio_rbac_action` enum (BTGAI-3248) — the `action` half of a
    `studio_rbac_policy` row's (resource, action) key. See StudioRbacResource's docstring.
    """

    Create = "create"
    Edit = "edit"
    Use = "use"
    Run = "run"
    Upload = "upload"
    Read = "read"

    def __str__(self) -> str:
        return self.value
