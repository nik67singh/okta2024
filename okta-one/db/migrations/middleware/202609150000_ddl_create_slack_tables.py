"""create slack_identity and slack_thread_map tables

Backs the Slack channel for Dex: which Okta identity a Slack user is bound to,
and which LangGraph thread a Slack thread corresponds to.

Keyed on (enterprise_id, slack_user_id), NOT team_id. In an Enterprise Grid org a
user has one global ID but team_id varies by session/workspace, so keying on
team_id would make one employee link once per workspace.

Thread mappings are per-user: no caller may ever resolve a Dex thread belonging to
a different Okta identity, which the slack_thread_map PK enforces structurally
rather than leaving to a code check.

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. Rows bind a Slack account to an Okta identity, which is the
authorization fact the agent acts on. No credentials or message content here
(those stay in Redis), but the mapping itself is Restricted.

Revision ID: 202609150000
Revises: 202608100000
Create Date: 2026-09-15
"""
from alembic import op


revision = "202609150000"
down_revision = "202608100000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # enterprise_id is '' rather than NULL for non-Grid installs so it can sit in
    # a primary key (Postgres PKs reject NULLs) without a partial-index workaround.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS slack_identity (
            enterprise_id TEXT        NOT NULL DEFAULT '',
            slack_user_id TEXT        NOT NULL,
            user_sub      TEXT        NOT NULL,
            linked_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (enterprise_id, slack_user_id)
        )
        """
    )
    # Reverse lookup: "which Slack accounts are bound to this Okta user?" Not
    # unique — one person may link from more than one Slack org.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_slack_identity_user_sub "
        "ON slack_identity (user_sub)"
    )

    # slack_channel_id is in the PK because thread_ts is only unique within a
    # channel, not globally.
    #
    # user_sub is in the PK so one Slack thread can hold one Dex thread PER USER.
    # In a DM that is always exactly one participant, so this is inert today. It
    # matters for channel support: several people can reply in the same channel
    # thread, and without user_sub the second replier's lookup would resolve to
    # the first one's Dex thread and run the agent against their conversation.
    #
    # channel_type is Slack's event field (im / channel / group / mpim). Recorded
    # now — while only 'im' occurs — so channel rows can be told apart later
    # without a backfill that cannot classify existing rows.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS slack_thread_map (
            enterprise_id    TEXT        NOT NULL DEFAULT '',
            slack_channel_id TEXT        NOT NULL,
            slack_thread_ts  TEXT        NOT NULL,
            slack_user_id    TEXT        NOT NULL,
            lgp_thread_id    TEXT        NOT NULL,
            user_sub         TEXT        NOT NULL,
            channel_type     TEXT        NOT NULL DEFAULT '',
            created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (enterprise_id, slack_channel_id, slack_thread_ts, user_sub)
        )
        """
    )
    # Dex → Slack. A HITL interrupt knows only lgp_thread_id and needs to find
    # where in Slack to post the approval card. UNIQUE because the mapping is 1:1.
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_slack_thread_map_lgp_thread_id "
        "ON slack_thread_map (lgp_thread_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_slack_thread_map_slack_user "
        "ON slack_thread_map (enterprise_id, slack_user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_slack_thread_map_user_sub "
        "ON slack_thread_map (user_sub)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_slack_thread_map_user_sub")
    op.execute("DROP INDEX IF EXISTS idx_slack_thread_map_slack_user")
    op.execute("DROP INDEX IF EXISTS idx_slack_thread_map_lgp_thread_id")
    op.execute("DROP TABLE IF EXISTS slack_thread_map")
    op.execute("DROP INDEX IF EXISTS idx_slack_identity_user_sub")
    op.execute("DROP TABLE IF EXISTS slack_identity")
