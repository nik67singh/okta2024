"""studio RBAC schema — studio_user + studio_role_assignment

Introduces authoring authorization for Okta One Studio (RBAC Phase 1 / UAT). Today any
authenticated user can create, edit or delete any Expert Agent, Tool or Collection;
ownership exists only as the audit strings created_by / last_modified_user and is never
enforced. This revision creates the store that makes ownership enforceable.

Two tables, two enums, four indexes:

  studio_user            — identity registry, one row per human who has ever signed in.
                           Provisioned idempotently at login (design §4.3) so every role
                           row has a stable FK target instead of an email string scattered
                           across the schema, and so a leaver is deactivated in one place.
  studio_role_assignment — the mapping table. One row per LIVE grant of a role to a user,
                           optionally scoped to a single entity. Super Admin is a global
                           row (NULL entity); Owner names (entity_type, entity_id). Both
                           role kinds share one table: one write path, one audit trail,
                           one query shape, and Phase 2 custom roles become a new enum
                           value rather than a new table.

Non-owner is never written. Storing "user X does not own entity Y" for every user × every
entity is a combinatorial table nobody can keep correct — absence of a grant *is* the
read-only default the permission matrix asks for.

Revoke is soft: `revoked_at IS NULL` means the grant is live. Every index below carries
that predicate so an authz check only ever scans live grants.

Nothing was enforced or populated by this revision when it first shipped — it only created
the store and left both tables EMPTY. Authorization is now enforced unconditionally by
middleware/rbac.py; policies are populated by later RBAC seed migrations.

Two consequences applied when this schema revision originally shipped empty:

* No `super_admin` row initially existed, so Super-Admin-only operations were unavailable
  until role assignments were populated.
* No skill initially had an owner assignment, so pre-existing entities required a later
  ownership backfill.

The later backfill supplies a granting principal for `granted_by`, which is NOT NULL.

Purely additive and replay-safe: CREATE ... IF NOT EXISTS throughout, and enum creation is
wrapped in a duplicate_object-tolerant DO block because Postgres has no
CREATE TYPE IF NOT EXISTS. Safe to re-run in local/CI.

Revision ID: 202607310003
Revises: 202608010002
Create Date: 2026-07-31

Note the parent is NOT the revision this was authored against. It was written with
down_revision = "202607310002", but 202608010001 (skill utterance reseed) had already
claimed that same parent, so merging both produced two heads and `alembic upgrade head`
aborted with "Multiple head revisions are present for given argument 'head'". Re-parented
onto 202608010002, the tip of that other line, to put the chain back on one line.

Ordering is safe in either position: this revision only CREATEs its own two tables and two
enums, populates nothing, and never reads or writes skill_utterance — so it neither depends
on the reseed/backfill pair nor affects them. Hence the plain re-parent rather than a merge
revision. The revision ID keeps its 2026-07-31 stamp even though it now runs after the
08-01 pair; renaming an ID that may already be recorded in an alembic_version row somewhere
is the riskier edit, and IDs are opaque to alembic.
"""
from alembic import op


revision = "202607310003"
down_revision = "202608010002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── studio_user ───────────────────────────────────────────────
    # Three identifiers, three distinct jobs — none of them redundant:
    #
    #   user_id   internal surrogate, and the ONLY thing FKs point at. It has to be
    #             independent of any token claim because an identity row must be creatable
    #             BEFORE the person's first login: the created_by ownership backfill has an
    #             email and nothing else, and granting co-ownership to a colleague who has
    #             not opened Studio yet has the same problem.
    #   user_sub  the Okta `sub` claim from the verified id_token — the platform-wide
    #             identity key, named to match `user_sub` in docs/business-events-glossary.md
    #             and the value api/ keys thread ownership off. Nullable: a row provisioned
    #             from an audit string has no token to read it from.
    #   email     the human-facing key, and the join key against the legacy created_by /
    #             last_modified_user audit strings — hence stored lower-cased, since those
    #             are mixed-case.
    #
    # gen_random_uuid() is built in from PG13 (already relied on by the initial skills
    # schema), so no pgcrypto here.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS studio_user (
            user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email          TEXT        NOT NULL UNIQUE,
            user_sub       TEXT        UNIQUE,
            display_name   TEXT,
            status         TEXT        NOT NULL DEFAULT 'active',
            first_login_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_login_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        COMMENT ON TABLE studio_user IS
        'Studio identity registry — one row per human who has ever signed in, created
idempotently at login. Exists to give every studio_role_assignment row a stable FK target
and to give the platform one place to deactivate a leaver. Created empty: rows appear as
people sign in.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_user.email IS
        'Verified email from the JWT, stored LOWER-CASED. Lower-casing matters because this
is also the join key against the legacy created_by / last_modified_user audit strings, which
are mixed-case, for any future ownership backfill.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_user.user_sub IS
        'The Okta `sub` claim from the verified id_token — the same value the platform calls
user_sub (docs/business-events-glossary.md) and that api/ keys thread ownership off, so Studio
authoring identities and platform identities share one namespace. Studio validates id_tokens
(audience = client_id); note that Okta puts this identifier in `uid` on org-AS ACCESS tokens,
where `sub` is the login instead — so a future path that accepts access tokens must read
`uid or sub`, not `sub`. Nullable: a row provisioned from an audit string has no token.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_user.status IS
        'active | deactivated. A deactivated user resolves to 401, NOT to a principal with
no roles — a leaver is refused, not silently downgraded to read-only.'
        """
    )

    # ── enums ─────────────────────────────────────────────────────
    # No CREATE TYPE IF NOT EXISTS in Postgres; swallow duplicate_object so the revision
    # replays cleanly in local/CI.
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE studio_role AS ENUM ('super_admin', 'owner');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
        """
    )

    # Product nouns, singular — deliberately NOT table names, so a table rename doesn't
    # invalidate stored grants. Provenance:
    #   from the RBAC sheet : skill, tool, document_collection, udp_data_collection
    #   added here          : udp_data_source — absent from the sheet, but it has a live
    #                         mutating endpoint, so an otherwise-unguarded path
    #   excluded            : eval_jobs        — permission derives from the parent skill
    #                                            via eval_jobs.skill_ids, so no rows here
    #                         connector_configs — read-only surface (GET /connectors only)
    #                         skill_category, space — mutating endpoints exist, but Owner is
    #                                            inert for them in UAT (Super-Admin-only),
    #                                            so there are no owner rows to store
    #                         legacy `agent` table — pending the guard-or-delete decision
    #
    # Adding a label back later is ALTER TYPE studio_entity_type ADD VALUE 'space'. That is
    # transactional from PG12, but the new label cannot be *used* in the same transaction
    # that adds it — so a Phase 2 revision must add the label and write rows that reference
    # it in two separate revisions.
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE studio_entity_type AS ENUM (
                'skill', 'tool', 'document_collection',
                'udp_data_collection', 'udp_data_source'
            );
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
        """
    )

    # ── studio_role_assignment ────────────────────────────────────
    # scope_shape is what keeps the single-table design honest: a global role may not
    # carry an entity, and a scoped role must carry BOTH halves (an entity_type with a
    # NULL entity_id would silently widen an Owner grant to every entity of that type).
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS studio_role_assignment (
            id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id      UUID        NOT NULL REFERENCES studio_user(user_id),
            role         studio_role NOT NULL,
            entity_type  studio_entity_type,
            entity_id    UUID,
            granted_by   UUID        NOT NULL REFERENCES studio_user(user_id),
            granted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at   TIMESTAMPTZ,
            revoked_by   UUID        REFERENCES studio_user(user_id),

            CONSTRAINT scope_shape CHECK (
                (role = 'super_admin' AND entity_type IS     NULL AND entity_id IS     NULL) OR
                (role = 'owner'       AND entity_type IS NOT NULL AND entity_id IS NOT NULL)
            )
        )
        """
    )
    op.execute(
        """
        COMMENT ON TABLE studio_role_assignment IS
        'One row per LIVE grant of a role to a user. Global roles (super_admin) have a NULL
entity; scoped roles (owner) name one. Non-owner is never stored — absence of a row is the
read-only default. Revoke is soft: live grants are those with revoked_at IS NULL.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_role_assignment.entity_id IS
        'Polymorphic entity key, resolved against entity_type. Deliberately NOT a foreign
key: UDP collections and data sources live in a separate database, so one column cannot be
constrained against every target. Referential integrity is enforced in the service layer —
this is the main tradeoff of the design.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN studio_role_assignment.revoked_at IS
        'Soft revoke. NULL = live. Rows are never deleted, so the grant/revoke history
stays auditable and a re-grant after a revoke is a new row.'
        """
    )

    # One live grant per (user, role, entity). Re-granting after a revoke is allowed
    # because the predicate excludes revoked rows.
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_sra_live_scoped ON studio_role_assignment
            (user_id, role, entity_type, entity_id) WHERE revoked_at IS NULL
        """
    )
    # Needed SEPARATELY, not redundant with the index above: Postgres treats NULLs as
    # distinct in a unique index, so with entity_type / entity_id both NULL the scoped
    # index would happily accept duplicate global grants for the same user.
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_sra_live_global ON studio_role_assignment
            (user_id, role) WHERE revoked_at IS NULL AND entity_type IS NULL
        """
    )
    # "who owns entity X" — the single-entity authz check on every mutating route.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sra_by_entity ON studio_role_assignment
            (entity_type, entity_id) WHERE revoked_at IS NULL
        """
    )
    # "what does this user hold" — principal resolution, and the ONE query that annotates
    # a whole list response (not one query per row). Also the index Beta's "My Agents"
    # default facet needs.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sra_by_user ON studio_role_assignment
            (user_id) WHERE revoked_at IS NULL
        """
    )


def downgrade() -> None:
    # Reverse dependency order: the grant table references studio_user and both enums,
    # so it goes first. Dropping the table takes its four indexes with it.
    op.execute("DROP TABLE IF EXISTS studio_role_assignment")
    op.execute("DROP TABLE IF EXISTS studio_user")
    op.execute("DROP TYPE IF EXISTS studio_entity_type")
    op.execute("DROP TYPE IF EXISTS studio_role")
