from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import (
    BigInteger,
    Column,
    String,
    Table,
    Text,
    Boolean,
    ForeignKey,
    DateTime,
    Integer,
    Float,
    LargeBinary,
)
from sqlalchemy.dialects.postgresql import UUID, ENUM, JSONB
from sqlalchemy.sql import func
import uuid
import os
import optional_columns
from config import (
    DATABASE_URL,
    USE_LOCAL_DB,
    DB_HOST,
)
from enums import (
    StudioEntityType,
    StudioRbacAction,
    StudioRbacResource,
)

# Local DB and pgbouncer sidecar (localhost) don't use TLS on the client hop;
# direct RDS connections require SSL.
_connect_args = {
    "command_timeout": 60,
    "server_settings": {
        "application_name": "ai-studio-api",
    },
}
if not USE_LOCAL_DB and DB_HOST not in ("localhost", "127.0.0.1"):
    _connect_args["ssl"] = "require"

engine = create_async_engine(
    DATABASE_URL,
    echo=os.getenv("DEBUG", "false").lower() == "true",
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
    connect_args=_connect_args,
)

AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

# Enums
processing_status_enum = ENUM(
    "ready", "error", "in progress", name="processing_status", create_type=False
)
llm_config_type_enum = ENUM("question", "answer", name="llm_config_type", create_type=False)


class DocumentCollections(Base):
    __tablename__ = "documentcollections"

    collection_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    collection_name = Column(Text, nullable=False)
    collection_description = Column(Text)
    status = Column(processing_status_enum)
    is_deleted = Column(Boolean, default=False, nullable=False)
    last_modified_user = Column(Text)
    last_modified_date = Column(DateTime(timezone=True), server_default=func.now())


class Tool(Base):
    __tablename__ = "agent_tools"

    tool_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tool_server_name = Column(Text)
    tool_name = Column(Text)
    tool_description = Column(Text)
    input_schema = Column(JSONB)
    tool_server_url = Column(Text)
    aws_secret_name = Column(Text)
    status = Column(Text, default="active")  # active | pending | disabled
    auth_method = Column(Text, default="none")  # none | m2m_auth0 | okta_bearer | okta_workload | okta_agent_delegated | api_key
    deleted_at = Column(DateTime(timezone=True), server_default=func.now())
    last_modified_date = Column(DateTime(timezone=True), server_default=func.now())
    last_modified_user = Column(Text)


# BTGAI-3671 added these two columns. The image can deploy before its migration, so while the
# database lacks them every SELECT of Tool defers them instead of failing the whole query.
optional_columns.install(Tool, Tool.tool_description, Tool.input_schema)


class DataTypeMapping(Base):
    __tablename__ = "datatypemapping"

    datasource_type = Column(String(100), primary_key=True)
    datasource_field_name = Column(String(100), nullable=False, default="url")
    description = Column(String(255))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class KendraIndex(Base):
    __tablename__ = "kendraindex"

    mapping_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    collection_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documentcollections.collection_id"),
        nullable=False,
    )
    kendra_index_id = Column(Text, nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    last_modified_date = Column(DateTime(timezone=True), server_default=func.now())
    last_modified_user = Column(Text)


class KendraDataSources(Base):
    __tablename__ = "kendradatasources"

    mapping_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kendra_datasource_id = Column(Text, primary_key=True)
    datasource_type = Column(Text)
    is_deleted = Column(Boolean, default=False, nullable=False)
    last_modified_date = Column(DateTime(timezone=True), server_default=func.now())
    last_modified_user = Column(Text)
    doc_detail_id = Column(UUID(as_uuid=True))
    status = Column(Text, default="active")


class KendraSearchConfig(Base):
    __tablename__ = "kendraSearchConfig"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pod_name = Column(String(255))
    type = Column(String(100))
    collection_id = Column(UUID(as_uuid=True), ForeignKey("documentcollections.collection_id"))
    llm_model = Column(String(255), default="us.amazon.nova-micro-v1:0")
    llm_prompt = Column(Text)
    llm_enabled = Column(Boolean, default=True)
    llm_max_tokens = Column(Integer, default=50)
    synonyms = Column(JSONB)


class SkillCategory(Base):
    __tablename__ = "skill_category"

    category_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_name = Column(String(100), nullable=False, unique=True)
    category_description = Column(Text)
    display_name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False, unique=True)
    subtitle = Column(String(200))
    logo_svg = Column(Text)
    capabilities = Column(JSONB, nullable=False, default=list)
    status = Column(String(20), nullable=False, default="active")
    display_order = Column(Integer)
    # Sensitivity rank used by v_skill_router. This is not UI display order.
    priority = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
    deleted_at = Column(DateTime(timezone=True))
    created_by = Column(String(100), nullable=False)
    last_updated_by = Column(String(100), nullable=False)


class Skill(Base):
    __tablename__ = "skill"

    skill_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    skill_name = Column(String(100), nullable=False, unique=True)
    skill_description = Column(Text, nullable=False)
    system_prompt_name = Column(String(200))
    status = Column(
        String(20), default="draft", nullable=False
    )  # SkillStatus (skills/status.py): draft|staging|pending|active|deactivated|failed
    # No FK: collection_id may point at documentcollections (Kendra) or rag-DB data_collection_configs (UDP).
    collection_id = Column(UUID(as_uuid=True))
    collection_source = Column(String(20))
    is_fga = Column(Boolean, default=False, nullable=False)
    min_confidence = Column(Float, default=0.70)
    escalation_rule = Column(JSONB)
    guardrail_config = Column(JSONB)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), nullable=False)
    created_by = Column(String(255))
    last_updated_by = Column(String(255))
    deleted_at = Column(DateTime, server_default=func.now(), nullable=False)
    category_id = Column(UUID(as_uuid=True), ForeignKey("skill_category.category_id"))
    # Set once at clone time (POST /api/skills/{id}/clone); NULL for skills authored
    # directly. "cloned from" provenance, NOT a version chain — a clone is an
    # independent skill from creation onward, and editing either side never forks a
    # new row (contrast data_collection_configs' internal_id/version/parent_id).
    # Also load bearing for collision detection: check_skill_collisions excludes a
    # skill's whole clone family, since a fresh clone's utterances are byte-identical
    # to its source's and would otherwise self-collide in both directions.
    # Added by alembic 202608280000 (agent chain) — see db/migrations/versions/.
    source_skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"))


class SkillUtterance(Base):
    __tablename__ = "skill_utterance"

    utterance_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"), nullable=False)
    utterance_text = Column(Text, nullable=False)
    # 'utterance' (authored/synthetic phrasings) | 'topic' (extracted subject areas).
    # create_type=False: the enum type is owned by the Alembic migration, not the ORM.
    utterance_type = Column(
        ENUM("utterance", "topic", name="utterance_type_enum", create_type=False),
        nullable=False,
        server_default="'utterance'",
    )
    created_by = Column(Text, nullable=False)
    last_updated_by = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SkillToolConfig(Base):
    __tablename__ = "skill_tool_config"

    skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"), primary_key=True)
    tool_id = Column(UUID(as_uuid=True), ForeignKey("agent_tools.tool_id"), primary_key=True)
    injected_params = Column(JSONB, default=dict, nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    created_by = Column(String, nullable=False)
    last_updated_by = Column(String, nullable=False)
    deleted_at = Column(DateTime, nullable=True)


class SkillAuditLog(Base):
    """One row per change the Studio API makes to a skill (BTGAI-3870).

    Append-only: a DB trigger rejects UPDATE and DELETE. ``changes`` holds only what changed,
    as ``{"<field>": {"from": <old>, "to": <new>}}``; a prompt edit is recorded as
    ``{"system_prompt": {"changed": true}}`` because LangSmith owns the prompt text.
    Added by alembic 202610290000 (agent chain).
    """

    __tablename__ = "skill_audit_log"

    audit_id = Column(BigInteger, primary_key=True, autoincrement=True)
    skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"), nullable=False)
    action = Column(String(50), nullable=False)
    changed_by = Column(Text, nullable=False)
    changed_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    changes = Column(JSONB, default=dict, nullable=False)
    request_id = Column(Text)


class EvalJob(Base):
    __tablename__ = "eval_jobs"

    eval_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status = Column(
        Text, nullable=False, default="running"
    )  # running | completed | error | cancelled
    skill_ids = Column(JSONB, default=list, nullable=False)
    skill_names = Column(JSONB, default=list, nullable=False)
    dataset_id = Column(Text, nullable=False, default="")
    total = Column(Integer, nullable=False, default=0)
    completed = Column(Integer, nullable=False, default=0)
    correct = Column(Integer, nullable=False, default=0)
    accuracy_pct = Column(Float, nullable=False, default=0.0)
    # hitl_2turn | routing_quality | full_quality — chosen at run-creation
    # time, drives which judges _run_single_example calls and which
    # columns/tiles the frontend renders. Defaults to routing_quality (the
    # pre-existing behavior) so old rows/clients keep working.
    eval_type = Column(Text, nullable=False, default="routing_quality")
    avg_correctness = Column(Float, nullable=True)
    avg_hallucination = Column(Float, nullable=True)
    avg_relevance = Column(Float, nullable=True)
    avg_specificity = Column(Float, nullable=True)
    avg_format_compliance = Column(Float, nullable=True)
    results = Column(JSONB, default=list, nullable=False)
    experiment_id = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    # The human-readable experiment name. Historically generated
    # (routing-eval-{skills}-{timestamp}) and pushed only to LangSmith as the
    # session name — nullable because no row before BTGAI-3313 ever had one.
    name = Column(Text, nullable=True)
    # Who started the run. Previously only in the audit log (eval_job.run's
    # actor field), not queryable on the row itself. Nullable for the same
    # reason as name.
    created_by = Column(Text, nullable=True)
    # Explicit rerun lineage (BTGAI-3313): set only when this job is a rerun
    # of another, pointing at the source. NULL for every originally-run
    # experiment. Self-referential FK so an app-level accident (pointing at a
    # made-up id) is caught by Postgres, not silently stored.
    rerun_of = Column(UUID(as_uuid=True), ForeignKey("eval_jobs.eval_id"), nullable=True)
    # Optional free-text note set at run-creation time (BTGAI-3419) — per-run, not
    # per-dataset (that's StudioDataset.description, a different table/concept).
    # Nullable because no row before this migration ever had one, and because an
    # empty/whitespace-only value is normalized to NULL at the request boundary
    # rather than stored as "".
    description = Column(Text, nullable=True)

    # Queue-based pipeline (BTGAI-3366). A run says which pod is working on it and until when; a
    # sweeper treats a lapsed lease as a run whose pod is gone. All nullable or server-defaulted so
    # rows written before the migration read back unchanged.
    claimed_by = Column(Text, nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    attempt = Column(Integer, server_default="0", nullable=False)
    # Where this run's per-question answers, and its compacted results, are in S3.
    answers_prefix = Column(Text, nullable=True)
    results_key = Column(Text, nullable=True)
    # The caller's session cookie, AES-GCM encrypted (eval_secrets.py); wiped once the answer
    # phase ends. Never read into API responses.
    bff_session_enc = Column(LargeBinary, nullable=True)
    progress_done = Column(Integer, server_default="0", nullable=False)
    last_progress_at = Column(DateTime(timezone=True), nullable=True)


# These columns land with their migration, and the image can deploy first: while the database lacks
# them every SELECT of EvalJob defers them instead of failing the whole query.
EVAL_JOB_QUEUE_COLUMNS = (
    EvalJob.claimed_by,
    EvalJob.lease_expires_at,
    EvalJob.attempt,
    EvalJob.answers_prefix,
    EvalJob.results_key,
    EvalJob.bff_session_enc,
    EvalJob.progress_done,
    EvalJob.last_progress_at,
)
optional_columns.install(EvalJob, *EVAL_JOB_QUEUE_COLUMNS)


class StudioDataset(Base):
    """First-party metadata for a Golden Dataset (BTGAI-3313).

    The dataset itself — its examples/questions — lives entirely in LangSmith;
    this row only carries what LangSmith has no owner-scoped concept of and what
    Studio needs without an N-call fan-out: who uploaded it, when, a cached
    name/description (avoiding a LangSmith round trip just to list datasets),
    and the per-dataset run lock.

    Named studio_datasets, not the plainer `datasets`: a same-named table
    already exists elsewhere in this cluster's agent database, in a different
    logical DB Studio cannot reach across due to an SRE-enforced cross-DB
    access boundary — the Studio-prefixed name avoids ever colliding with or
    being mistaken for it, matching the studio_user/studio_role_assignment
    naming precedent already established for Studio-owned tables here.

    dataset_id is TEXT, unconstrained, matching EvalJob.dataset_id's existing
    type — there is no real FK to reach for, since the referenced row lives
    outside this Postgres instance.
    """

    __tablename__ = "studio_datasets"

    dataset_id = Column(Text, primary_key=True)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=False, default="")
    uploaded_by = Column(Text, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Per-dataset run lock (BTGAI-3313, resolved scope: per-dataset, not global).
    # NULL means idle; a live eval_jobs.eval_id means a run currently owns this
    # dataset. FK into eval_jobs so an app-level accident (locking with a
    # made-up id) is caught by Postgres, not silently stored.
    locked_by_eval_id = Column(UUID(as_uuid=True), ForeignKey("eval_jobs.eval_id"), nullable=True)


class StudioFeedback(Base):
    """Thumbs-up/down + "Report a problem?" feedback on a Test-tab chat response
    (BTGAI-3415/BTGAI-3288).

    A new, Studio-owned store — deliberately not the middleware `feedback` table
    the older chat surface and Observability's /feedback/parse read from, since
    Studio does not hold a write connection to that database (resolved via Slack
    with Deepankar Chanda/Aneesh Dua, not assumed). Named studio_feedback, not
    the plainer `feedback`, for the same reason studio_datasets isn't named
    `datasets`: a same-named table already exists elsewhere (the middleware
    chain), and the Studio-prefixed name avoids any confusion between the two.

    Append-only, matching that middleware table's own resolved convention: a
    resubmission on the same message inserts a new row rather than overwriting.
    routed_skill_id/correct_skill_id are FKs into skill.skill_id (not plain
    text) so a made-up id is caught by Postgres, matching EvalJob.rerun_of's
    reasoning; the paired *_name columns are the resolved name at submission
    time, so display never needs a join and survives a later rename/delete of
    the referenced skill.
    """

    __tablename__ = "studio_feedback"

    feedback_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    thread_id = Column(Text, nullable=False)
    message_id = Column(Text, nullable=False)
    helpful = Column(Boolean, nullable=False)
    # NULL when helpful=True (a thumbs-up carries no category). create_type=False:
    # the enum type is owned by the Alembic migration, not the ORM.
    category = Column(
        ENUM(
            "inaccurate",
            "missing_content",
            "slow_or_buggy",
            "misrouted",
            name="studio_feedback_category_enum",
            create_type=False,
        ),
    )
    detail = Column(Text)
    routed_skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"))
    routed_skill_name = Column(Text)
    # Only set when category == "misrouted".
    correct_skill_id = Column(UUID(as_uuid=True), ForeignKey("skill.skill_id"))
    correct_skill_name = Column(Text)
    # Always sourced from the verified JWT Principal server-side, never from
    # client input.
    submitted_by_email = Column(Text, nullable=False)
    submitted_by_user_id = Column(Text)
    # BTGAI-3294: context captured alongside the thumbs-up/down so the
    # observability Feedback tab can be served from this table instead of
    # the middleware `feedback` table. question/answer/source_docs are
    # client-forwarded (already visible to the browser when it renders the
    # message); channel is always the literal "studio", hardcoded at
    # submission time; run_id is resolved server-side via a dedicated BFF
    # lookup, since the client has no legitimate way to know the LangGraph
    # Platform run id. source_docs is JSONB ({uri, title} list), not the
    # middleware table's flattened TEXT[] of URIs-only, so titles survive.
    question = Column(Text)
    answer = Column(Text)
    source_docs = Column(JSONB)
    run_id = Column(Text)
    channel = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class StudioUser(Base):
    """Studio identity registry — one row per human who has ever signed in.

    Created by alembic revision 202607310003 (db/migrations/versions/), NOT by
    Base.metadata.create_all. The startup hook in main.py scopes create_all to
    eval_jobs only, so this model is read/write-only against the migrated table —
    keep it that way, or the schema forks from the migration chain.

    Rows are written by middleware/rbac.py's provision_user() on login. Every
    studio_role_assignment row FKs into user_id, so a human must exist here before
    any role can be granted to them.
    """

    __tablename__ = "studio_user"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Stored lower-cased. Also the join key against the legacy created_by /
    # last_modified_user audit strings, which are mixed-case.
    email = Column(Text, nullable=False, unique=True)
    # JWT `sub`. Stable across an email change, which email is not — nullable
    # because a row backfilled from an audit string has no token to read it from.
    user_sub = Column(Text, nullable=True, unique=True)
    display_name = Column(Text, nullable=True)
    # active | deactivated. A deactivated user is refused with 401, not silently
    # downgraded to read-only.
    status = Column(Text, nullable=False, default="active")
    first_login_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_login_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# The role grants StudioUser rows are the subjects of — read and written by
# middleware/rbac.py. Created by the same alembic revision as studio_user
# (202607310003), NOT by Base.metadata.create_all; the startup hook in main.py
# scopes create_all to eval_jobs only.
#
# A Core Table rather than a declarative model, for two reasons:
#
#   * Declarative requires a primary key, and this table's is not knowable from
#     this repo — the revision that declares it lives in the migration chain.
#     Guessing a column name here would fork the ORM from the real schema.
#   * Nothing loads this as an entity. Every query in middleware/rbac.py is
#     Core-style (select/update/insert against columns), so a Table is all the
#     mapping those need.
#
# Only the columns middleware/rbac.py touches are declared, and no FKs: this is
# a query surface, not a schema definition. Adding a column here does not add it
# to the database.
#
# The two ENUM types are load bearing, not decoration. Postgres will not compare
# a studio_role column to a text parameter ("operator does not exist:
# studio_role = text"), and it is these types that make SQLAlchemy's asyncpg
# dialect emit the `$1::studio_role` bind cast that the comparison needs.
studio_role_assignment = Table(
    "studio_role_assignment",
    Base.metadata,
    Column("user_id", UUID(as_uuid=True), nullable=False),
    # 'owner' and 'skill_sme' are scoped to one entity; 'super_admin' and 'reviewer' are
    # global, with entity_type and entity_id both NULL. 'any_user' is NOT listed here — it is never a
    # valid studio_role_assignment.role value (studio_role_assignment's scope_shape CHECK
    # constraint, 202609240002, only permits 'super_admin' | 'owner' | 'skill_sme' shapes),
    # only a studio_rbac_policy.min_role value — see that Column below.
    Column(
        "role",
        ENUM(
            "owner",
            "super_admin",
            "skill_sme",
            "reviewer",
            name="studio_role",
            create_type=False,
        ),
    ),
    # Labels come from the StudioEntityType mirror, which nothing in this repo checks against
    # the migration that owns the DB type — so a label missing here is missing from this
    # Column too. create_type=False keeps that one-sided: SQLAlchemy never issues CREATE TYPE
    # from this list, it only sends these strings for an existing type to validate.
    Column(
        "entity_type",
        ENUM(
            *(m.value for m in StudioEntityType),
            name="studio_entity_type",
            create_type=False,
        ),
    ),
    Column("entity_id", UUID(as_uuid=True)),
    Column("granted_by", UUID(as_uuid=True), nullable=False),
    Column("granted_at", DateTime(timezone=True)),
    # Revocation is soft: revoked_at IS NULL means the grant is live, and every
    # uniqueness guarantee rbac.py relies on is a partial index over that.
    Column("revoked_at", DateTime(timezone=True)),
    Column("revoked_by", UUID(as_uuid=True)),
)


studio_role_assumption = Table(
    "studio_role_assumption",
    Base.metadata,
    Column("assumption_id", UUID(as_uuid=True), primary_key=True),
    Column("actor_user_id", UUID(as_uuid=True), nullable=False),
    # Reuses the shared studio_role type in full — see studio_rbac_policy.min_role above for
    # why 'any_user' is a valid value here even though it is never a studio_role_assignment.role.
    Column(
        "assumed_role",
        ENUM(
            "owner",
            "super_admin",
            "any_user",
            "skill_sme",
            "reviewer",
            name="studio_role",
            create_type=False,
        ),
        nullable=False,
    ),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
)


# BTGAI-3248's environment-specific RBAC policy table. Created by alembic revision
# 202609210000 (db/migrations/versions/), NOT by Base.metadata.create_all — same
# query-surface Core Table pattern as studio_role_assignment above, for the same
# reason: nothing loads this as an entity, every query against it in
# middleware/rbac.py is Core-style, and its real primary key lives in the migration.
#
# Every column that names a closed set is ENUM(..., create_type=False), same load-bearing
# reason as studio_role_assignment above: Postgres will not compare e.g. a
# studio_rbac_resource column to a text bind, and these types are what make asyncpg emit
# the `$1::studio_rbac_resource` cast the comparison needs. min_role reuses the existing
# studio_role type (owner | super_admin) rather than a duplicate — see the migration's
# docstring for why. filter_by_owner is a plain boolean, not an enum: there is exactly one
# row-level filter behavior today (Feedback), so it has no named variants to enumerate.
studio_rbac_policy = Table(
    "studio_rbac_policy",
    Base.metadata,
    Column(
        "resource",
        ENUM(
            *(m.value for m in StudioRbacResource),
            name="studio_rbac_resource",
            create_type=False,
        ),
        nullable=False,
    ),
    Column(
        "action",
        ENUM(
            *(m.value for m in StudioRbacAction),
            name="studio_rbac_action",
            create_type=False,
        ),
        nullable=False,
    ),
    # Reuses the shared studio_role type in full, all 4 labels — unlike the
    # studio_role_assignment.role Column above, 'any_user' IS valid here (it means "no
    # floor beyond require_authenticated" — see skills/routes.py's skill:create binding),
    # and 'skill_sme' is valid here too (require_policy()'s third enforcement branch,
    # middleware/rbac.py) even though it's the studio_role_assignment side of that grant
    # that actually holds the per-skill row.
    Column(
        "min_role",
        ENUM(
            "owner",
            "super_admin",
            "any_user",
            "skill_sme",
            "reviewer",
            name="studio_role",
            create_type=False,
        ),
    ),
    Column("filter_by_owner", Boolean, nullable=False, default=False),
)


# Database dependency
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
