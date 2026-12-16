"""dml_reseed skill_utterance + refresh skill descriptions for three skills

Two related data changes for the same three skills, run together in one migration:

1. skill_utterance reseed — deletes ONLY the ``skill_utterance`` rows for the three skills
   in ``_SKILL_IDS`` (the rest of the table is left untouched), then reloads them from the
   committed dump at versions/data/202608020001_prod_seed.sql. That dump is filtered to
   those three skills and holds one plain statement per row::

       INSERT INTO skill_utterance (cols)
       SELECT <values>;

   Rows are seeded with a NULL ``embedding`` (the column is omitted from the insert) and
   ``created_by`` / ``last_updated_by`` = ``alembic_migration_script``. A follow-up
   migration backfills the embeddings.

2. skill_description refresh — updates ONLY the ``skill_description`` column for the same
   three skills. The skill rows already exist and are NOT re-inserted; no other column is
   touched. The statements are embedded inline in ``_SKILL_DESCRIPTION_UPDATES`` below so
   the exact new copy is reviewable in the migration.

Flow
----
``upgrade()`` deletes the three skills' rows from ``skill_utterance`` (scoped DELETE — safe,
nothing has an inbound FK to it; ``skill_utterance.skill_id`` is the child side of the FK to
``skill``), executes every INSERT from the dump, then applies the skill_description UPDATEs.
Every statement runs in its own SAVEPOINT: one that errors is LOGGED and SKIPPED so a single
bad statement can't abort the whole migration.

Notes
-----
* NOT gated on OKTA_ONE_SKIP_DATA_SEED — meant to run in UAT and Prod. The only guard is a
  skip-with-warning if the utterance dump file is absent.
* Utterance statements are split on blank lines (the dump never puts a blank line inside a
  statement); do NOT split on ';' — utterance_text values may contain semicolons.

Revision ID: 202608010001
Revises: 202607310002
Create Date: 2026-08-01
"""
import logging
import re
from pathlib import Path
from typing import Iterator, Sequence, Union

from alembic import op
from sqlalchemy.exc import SQLAlchemyError

# revision identifiers, used by Alembic.
revision: str = "202608010001"
down_revision: Union[str, None] = "202607310002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.data_seed")

_DATA_DIR = Path(__file__).resolve().parent / "data"
_DUMP = _DATA_DIR / "202608020001_prod_seed.sql"

# Cap on how many individual skips we log in full before summarizing the rest, so a
# large number of orphaned child rows doesn't flood the migration output.
_MAX_SKIP_LOGS = 25

# The three skills this migration reseeds. Only these skills' skill_utterance rows are
# deleted + reinserted, and only these skills' skill_description is refreshed.
_SKILL_IDS = (
    '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5',
    '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c',
    '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3',
)

# Inline skill_description refreshes for the three skills above. The skill rows already
# exist — each statement updates ONLY skill_description (nothing else is touched). Copy is
# lifted verbatim from data/skill_202608021117.sql.
_SKILL_DESCRIPTION_UPDATES = (
    """UPDATE skill SET skill_description = 'Creates and files NEW HR cases/tickets in ServiceNow on the caller''s behalf,
and tracks their existing ones.

USE WHENEVER the caller asks to create, open, file, raise, log, or submit a
ticket, case, or form — regardless of subject matter. This includes topics that
are also covered by policy documentation: benefits, 401(k)/retirement/pension,
FSA/HSA, payroll and payslips, tax, equity/stock, PTO and leave paperwork,
onboarding, training/Cornerstone, recognition/Oktappreciate, badge and
facilities, contractor/Magnit, Workday data corrections, Greenhouse, and
Okta access.

An explicit request to file a ticket or submit a form OVERRIDES the topic.
"Create a ticket to <anything>" belongs here, not in policy lookup.

Also handles: status of an existing case, listing the caller''s open cases,
adding follow-up comments, retrieving case history.

Do NOT use for: "what is / how does this work / who is eligible" policy
questions with no request to file anything (use People Ops Knowledge);
self-service transactions the caller performs themselves in Workday
(use People Ops Workday); or the sensitive and disputed matters owned by
People Ops Escalation.'
WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc5'::uuid""",
    """UPDATE skill SET skill_description = 'Handles HR-sensitive queries that People Ops has designated as out-of-scope for chatbot self-service. Must handle: voluntary and manager-submitted resignations; involuntary termination, layoffs, reductions in force, and severance; medical and mental-health details and coverage questions; ADA and accommodation requests and permanent medical exceptions; compensation disputes; ethics, conflict-of-interest, and code-of-conduct concerns, policy-violation and illegal-activity reporting, and whistleblower reports; discrimination, harassment, misconduct, bullying, hostile-environment, workplace-violence/threat, and retaliation complaints — including follow-up on stalled or unaddressed reports and interpersonal conflict with a manager; HIPAA and medical-privacy violations; good-standing, rehire-, and transfer-eligibility checks; mid-year benefits enrollment errors; tax-advantaged account over-contributions; third-party benefits portal access issues (SSO, ineligibility/data-sync, FNU/legal-name mismatches); retirement/401k contribution reporting issues (file-feed delays, missing contributions); coordination of statutory leaves, benefits continuation during unpaid leave, and overpayment recovery; medical/dental claim denials, prior-authorization, continuity-of-care, coordination-of-benefits, and network provider disputes; EMEA/country-specific statutory benefit and pension issues; international relocation and immigration; and legal name changes involving court orders. Always creates a case in ServiceNow via People Portal or returns the canonical hand-off message; never attempts to answer the underlying question.'
WHERE skill_id = '9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c'::uuid""",
    """UPDATE skill SET skill_description = 'Explains Okta HR/People Ops POLICY, PROCESS, and ELIGIBILITY — answers
"what is this / how does this work / who is eligible / where do I find it"
from the POPS knowledge base. READ-ONLY: fetches documentation only.

HANDOFF RULE (applies before any topic below): if the caller asks to create,
open, file, raise, log, or submit a ticket, case, or form — even on a topic
listed here — do not answer. Route to People Ops ServiceNow.

Explains Okta HR/People Ops POLICY, PROCESS, and ELIGIBILITY — answers "what is this / how does this work / who is eligible / where do I find it" questions from the POPS knowledge base. This skill fetches data from documentation only. Read-only: never changes data, runs Workday transactions, files HR cases, or handles individual disputes, complaints, or reports. Covers policy and process guidance across: benefits (healthcare, financial, retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick, parental and other leaves of absence; payroll, tax, payslips, equity/stock (E*TRADE), commissions, and compensation/salary/job-range PROGRAMS (pay bands, promotion cycles, spot-award and one-time payment programs); performance management, OARs, SMART goals, appraisals; onboarding and offboarding PROCESS OVERVIEW; employee-data-change procedures; office locations, amenities, meeting rooms, badges, workplace requests; work arrangements, remote/hybrid, WFH exceptions; international travel and duty of care, working from abroad, travel-support and business-visa letters; employment-verification PROCESS; I-9 and right-to-work POLICY; gifting and Oktappreciate (recognition, points, Oktaversary, swag); recruiting, referrals, contractor inquiries; Okta University training, Okta Voice, HR reports and systems, knowledge-article requests, PII erasure; Workers'' Compensation POLICY; Okta Core Values and Door 2 principles/strategy; and general employment policies. To perform a Workday self-service action (check leave/PTO/sick/time-off/voluntary-time-off balances, submit or adjust time-off/PTO/voluntary-time-off requests, get direct reports, update preferred name or name, update business title, generate the caller''s reference letter), use People Ops Workday. For anything about an individual''s own situation or that requires an HR case, use People Ops Escalation. For status of existing HR cases, use People Ops ServiceNow.
'
WHERE skill_id = '8cbbb9f9-cabe-46b6-847f-f72e8be65cc3'::uuid""",
)


def _statements(sql_text: str) -> Iterator[str]:
    """Yield individual SQL statements from the utterance dump.

    Statements are separated by blank lines; comment-only / section-header blocks are
    dropped. Splitting on blank lines (not on ';') is deliberate — some values contain
    semicolons, but no statement contains an internal blank line.
    """
    normalized = sql_text.replace("\r\n", "\n")
    for block in re.split(r"\n\s*\n", normalized):
        stmt = block.strip()
        if stmt and "insert" in stmt.lower():
            yield stmt


def upgrade() -> None:
    conn = op.get_bind()
    _reseed_skill_utterance(conn)
    _update_skill_descriptions(conn)


def _reseed_skill_utterance(conn) -> None:
    if not _DUMP.exists():
        log.warning("no seed dump at %s — skipping skill_utterance reseed.", _DUMP)
        return

    # Delete only the rows for the skills we're reseeding — the rest of the table is left
    # alone. Nothing references skill_utterance, so this cascades nowhere.
    # _SKILL_IDS are trusted hardcoded constants — safe to interpolate directly.
    id_list = ",".join(f"'{s}'::uuid" for s in _SKILL_IDS)
    deleted = conn.exec_driver_sql(
        f"DELETE FROM skill_utterance WHERE skill_id IN ({id_list})"
    ).rowcount or 0
    log.info("cleared skill_utterance for %d skill(s) — deleted=%d row(s).",
             len(_SKILL_IDS), deleted)

    applied = skipped = 0
    for stmt in _statements(_DUMP.read_text(encoding="utf-8")):
        nested = conn.begin_nested()  # SAVEPOINT
        try:
            conn.exec_driver_sql(stmt)  # raw execute: no bind-param / '%' processing
            nested.commit()
            applied += 1
        except SQLAlchemyError as e:
            nested.rollback()
            skipped += 1
            if skipped <= _MAX_SKIP_LOGS:
                orig = str(getattr(e, "orig", e)).splitlines()[0]
                log.warning("skipped statement — %s | %s", orig, stmt.splitlines()[0][:140])
            elif skipped == _MAX_SKIP_LOGS + 1:
                log.warning("… further skipped statements suppressed (see final summary).")

    log.info(
        "skill_utterance reseed complete — deleted=%d, executed=%d, skipped=%d",
        deleted, applied, skipped,
    )


def _update_skill_descriptions(conn) -> None:
    """Apply the inline skill_description UPDATEs, one SAVEPOINT each.

    An UPDATE that matches no row is not an error (the skill is simply absent in this
    env) — it is counted and logged so a partial-env run stays visible.
    """
    applied = skipped = unmatched = 0
    for stmt in _SKILL_DESCRIPTION_UPDATES:
        nested = conn.begin_nested()  # SAVEPOINT
        try:
            rowcount = conn.exec_driver_sql(stmt).rowcount or 0
            nested.commit()
            applied += 1
            if rowcount == 0:
                unmatched += 1
                log.warning(
                    "skill_description update matched 0 rows — %s",
                    stmt.splitlines()[-1].strip(),
                )
        except SQLAlchemyError as e:
            nested.rollback()
            skipped += 1
            orig = str(getattr(e, "orig", e)).splitlines()[0]
            log.warning(
                "skipped skill_description update — %s | %s",
                orig, stmt.splitlines()[-1].strip(),
            )

    log.info(
        "skill_description updates complete — executed=%d, skipped=%d, matched_0_rows=%d",
        applied, skipped, unmatched,
    )


def downgrade() -> None:
    """No-op.

    The upgrade deletes and reloads the three skills' skill_utterance rows and overwrites
    their skill_description in place, so the pre-migration contents are not recoverable
    here — a downgrade cannot faithfully restore them. Intentionally does nothing rather
    than deleting or blanking rows that a rollback shouldn't touch.
    """
    log.warning(
        "skill_utterance reseed + skill_description refresh are irreversible (prior "
        "contents were overwritten); downgrade is a no-op."
    )
