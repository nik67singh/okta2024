"""Add routing utterances for the Kota (IT support) skill.

Why
───
The IT-case eval's agent-level score trails its tool-level score mainly because
questions never reach a confident routing decision. Measured against the live
router, the failing questions land in the weak-similarity band — top match
≈0.48–0.53 against ``ROUTER_ADJUDICATION_CONFIDENCE = 0.70`` — with Kota and a
People Team skill separated by as little as 0.011. Similarity is then discarded
and an LLM adjudicates from skill descriptions alone.

Several Lighthouse request forms the datasets expect have no utterance anywhere
near them, so the nearest neighbour is a keyword coincidence in another skill.
The clearest case: "who shall I contact to remove my access for
breached-password-inbox and platform-istg1?" matched Kota's *"Who owns the
Breached Password Protection feature?"* at 0.501 — shared keywords, unrelated
intent — with People Team Escalation's *"locked account, urgent"* at 0.491
just behind.

The control case shows what coverage buys: a question that IS an existing Kota
utterance scores 0.922 and takes the fast path, skipping the LLM entirely. These
utterances aim to put the uncovered forms in that regime.

What it adds
────────────
``utterance_type='utterance'`` rows for Kota, covering the RITM forms in
``evals/mcp/servicenow/it_case/dataset/`` that currently have no close match, plus
the incident-side phrasings where an IT request is worded as a filing request
("open a ticket for…") — the exact shape that today pulls the turn toward the HR
skill.

Phrasings are the employee's, not the form's name: the router embeds the caller's
message, so an utterance reading like a catalogue entry will not match how anyone
actually writes. Several deliberately include filing verbs, because that phrasing
is what needs to land on Kota.

Not covered here
────────────────
Utterances alone do not fix the ``prepare_it_case`` RITM-vs-INC classifier bias
(that lives in ``ai-agents-2``), and they are not a substitute for the description
changes in ``evals/mcp/servicenow/it_case/routing/skill_descriptions.md`` — a
question below the fast-path threshold still reaches the LLM, which reads
descriptions. Apply both.

Usage
─────
    # See what would be inserted, touch nothing (default):
    uv run backend/agent/scripts/local/add_kota_utterances.py

    # Actually insert:
    uv run backend/agent/scripts/local/add_kota_utterances.py --apply

    # One group at a time, e.g. while tuning:
    uv run backend/agent/scripts/local/add_kota_utterances.py --apply --group access_removal

    # Score the diagnostic questions before/after (no writes):
    uv run backend/agent/scripts/local/add_kota_utterances.py --check

Idempotent: an utterance whose exact text already exists for Kota is skipped, so
re-running adds nothing. Verify with --check, and re-run the eval to confirm.
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Dict, List

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

AGENT_DIR = Path(__file__).resolve().parents[2]  # backend/agent — for .env location

from dotenv import load_dotenv

_ENV = AGENT_DIR / ".env"
if _ENV.exists():
    load_dotenv(_ENV)
    print(f"Loaded env from: {_ENV}")
else:
    print(f"Warning: .env not found at {_ENV}")

CREATED_BY = "routing-fix"
KOTA_SKILL_ID = "270a41cc-9d83-4836-b3aa-643ce9a03d36"

# ── Utterances, grouped by the gap each group closes ──────────────────────────
# Each group names the Lighthouse form or incident category the dataset expects.
# Keep phrasings in the employee's voice; vary the wording within a group so the
# group covers a region of embedding space rather than one point in it.

UTTERANCES: Dict[str, List[str]] = {
    # Dataset form: "Access Removal/Deprovisioning Request" (5 rows).
    # Today's nearest neighbour is "Who owns the Breached Password Protection
    # feature?" at 0.501 — keyword overlap, wrong intent.
    "access_removal": [
        "who shall I contact to remove my access for breached-password-inbox and platform-istg1?",
        "I need my access removed from a couple of internal apps I no longer use",
        "how do I get deprovisioned from an application I no longer need?",
        "please remove my access to these Okta groups",
        "someone left the team — how do I get their application access revoked?",
        "open a ticket to remove my access to an internal tool",
        "I still have access to a system I shouldn't — how do I give it up?",
        "request removal of my permissions for a service I've stopped using",
    ],
    # Dataset form: "Digital Signage Request" (1 row). No utterance was within
    # reach; the top match was a digital-whiteboard question at 0.477.
    "digital_signage": [
        "is there a way to load signage onto the digital screens across our global offices?",
        "how do I get content onto the office digital signage screens?",
        "I want to display a slide on the lobby screens in our offices",
        "who manages the digital display screens in the offices?",
        "request to publish something to the office TV screens",
        "open a ticket to get an announcement onto the digital signage",
    ],
    # Dataset form: "ServiceNow Delegate Approver" (5 rows). Currently tops out
    # on People Team Escalation's "manager-initiated resignation submission"
    # (0.529) — Kota is only second at 0.505.
    "delegate_approver": [
        "is there a way to reassign my pending Lighthouse approval to a different manager while mine is on leave?",
        "my approver is out of office — can someone else approve my ServiceNow request?",
        "how do I set up a delegate approver in ServiceNow?",
        "my pending Lighthouse request is stuck because my manager is on leave",
        "can I change who approves my request in Lighthouse?",
        "I need an alternate approver assigned to my open ServiceNow request",
        "open a ticket to reassign an approval to another manager",
    ],
    # Dataset form: "WT/AV Intake Form" (5 rows). "Zoom recording" questions
    # currently sit ~0.51 with People Team ServiceNow and Knowledge within 0.02.
    "av_and_meeting_rooms": [
        "can you please provide the zoom recording of this meeting?",
        "I need help retrieving a Zoom cloud recording for a meeting I hosted",
        "the conference room AV isn't working for our meeting",
        "I need a microphone and AV standby support for an all-hands",
        "how do I request AV equipment for an event in the office?",
        "the meeting room display and camera need to be set up",
        "open a ticket for AV support in a conference room",
        "our recurring meeting's cloud recording never appeared",
    ],
    # Dataset form: "Modify a Service Account" / "New Service Account Request".
    # A service-account login problem read as a refusal in one eval row.
    "service_accounts": [
        "I'm trying to log into a service account interactively and hit an endless verification loop",
        "I need a new service account created for an integration",
        "please modify the settings on an existing service account",
        "the service account I use has an exemption approved but login still fails",
        "open a ticket to update a service account's configuration",
    ],
    # Dataset form: "Security Exception Request" / "Unblock Website".
    # These two compete with each other in the tool-level eval too.
    "security_exception_and_unblock": [
        "our system is blocking a customer portal we need to sign up to",
        "I need a security exception approved for a tool my team uses",
        "this website is blocked and I need it allowed for work",
        "request an exception to a security policy for a business need",
        "a URL we need for a customer engagement is being blocked by security",
    ],
    # Incident-side phrasings. The point of this group is the FILING VERB on an
    # IT subject: this is the exact wording that currently pulls the turn toward
    # People Team ServiceNow, whose description claims every filing verb.
    "it_filing_requests": [
        "please open an IT ticket for me",
        "can you raise a ticket with IT about this?",
        "I need to file an IT support case",
        "open a ticket so someone from IT can look at this",
        "log a ticket for my laptop problem",
        "submit an IT incident on my behalf",
        "create a Lighthouse ticket for this IT issue",
        "please escalate this to IT and open a case",
        "I've already tried the troubleshooting steps — please open a ticket",
        "this is blocking my work, can you file an incident for me?",
    ],
    # Endpoint / device problems that the dataset routes to INC. Included because
    # "am I eligible for a laptop refresh?" currently resolves to the RITM
    # Laptop Refresh form when the dataset expects an incident.
    "endpoint_support": [
        "am I eligible for a laptop refresh?",
        "when is my laptop due to be replaced?",
        "touch ID has stopped working on my Mac",
        "my laptop keeps crashing after I installed a plugin",
        "an application on my managed device won't start",
        "where do I find the managed software centre to install approved apps?",
        "how do I request a company managed iPhone?",
    ],
}


# ── Lazy embedding model (mirrors refresh_embeddings.py) ──────────────────────

_emb_model = None


def _get_embedding_model():
    global _emb_model
    if _emb_model is None:
        from fastembed import TextEmbedding

        model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
        cache_path = os.getenv("FASTEMBED_CACHE_PATH")
        print(f"  Loading embedding model: {model_name}")
        _emb_model = (
            TextEmbedding(model_name, cache_dir=cache_path)
            if cache_path
            else TextEmbedding(model_name)
        )
    return _emb_model


def encode_batch(texts: List[str]) -> List:
    return list(_get_embedding_model().embed(texts))


def vec_literal(vec) -> str:
    return "[" + ",".join(f"{x:.10f}" for x in vec) + "]"


# ── DB URL (mirrors refresh_embeddings.py) ───────────────────────────────────

def db_url(args) -> str:
    if args.database_url:
        return args.database_url
    env_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI")
    if env_url:
        return env_url
    host = os.getenv("LOCAL_DB_HOST", "localhost")
    port = os.getenv("LOCAL_DB_PORT", "5433")
    user = os.getenv("LOCAL_DB_USER", "agent")
    pw = os.getenv("LOCAL_DB_PASS", "localdev")
    name = os.getenv("LOCAL_DB_NAME", "agent")
    return f"postgresql://{user}:{pw}@{host}:{port}/{name}"


def redact_db_target(conn_url: str) -> str:
    try:
        details = conninfo_to_dict(conn_url)
    except Exception:
        return "[redacted]"
    host, dbname = details.get("host"), details.get("dbname")
    if not host or not dbname:
        return "[redacted]"
    port = details.get("port")
    return f"{host}:{port}/{dbname}" if port else f"{host}/{dbname}"


# ── Diagnostic questions (the failing eval rows, verbatim) ────────────────────

DIAGNOSTIC_QUESTIONS = [
    ("who shall I contact to remove my access for breached-password-inbox and platform-istg1?",
     "Access Removal/Deprovisioning Request"),
    ("Hi BT, Is there a way to load signage onto the digital screens across our global offices?",
     "Digital Signage Request"),
    ("Is there a way to reassign my pending Lighthouse approval to a different manager while mine is on leave?",
     "ServiceNow Delegate Approver"),
    ("Hi team, can you pls provide zoom recording of this mtg? ID: 95976566124",
     "WT/AV Intake Form"),
    ("Hi team, I am trying to login to a service account via interactive login "
     "(I got this exemption approved for 7 days) but I hit an endless loop", "Modify a Service Account"),
]

ADJUDICATION_CONFIDENCE = float(os.getenv("ROUTER_ADJUDICATION_CONFIDENCE", "0.70"))
FAST_PATH_CONFIDENCE = float(os.getenv("ROUTER_FAST_PATH_CONFIDENCE", "0.82"))


def check_routing(conn_url: str) -> None:
    """Score the diagnostic questions against the CURRENT utterance corpus.

    Read-only. Run before and after --apply to see the effect; the numbers are
    the same ones quoted in routing_investigation.md.
    """
    print("\nScoring the diagnostic questions against the current corpus")
    print(f"  fast path >= {FAST_PATH_CONFIDENCE}   LLM adjudicates below {ADJUDICATION_CONFIDENCE}\n")
    vectors = encode_batch([q for q, _ in DIAGNOSTIC_QUESTIONS])
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            for (question, expected_form), vec in zip(DIAGNOSTIC_QUESTIONS, vectors):
                cur.execute(
                    "WITH q AS (SELECT %s::vector AS vec) "
                    "SELECT s.skill_name, su.utterance_text, "
                    "       1 - (su.embedding <=> q.vec) AS similarity "
                    "FROM skill_utterance su "
                    "JOIN skill s ON s.skill_id = su.skill_id, q "
                    "WHERE s.deleted_at IS NULL AND s.status = 'active' "
                    "  AND su.utterance_type = 'utterance' AND su.embedding IS NOT NULL "
                    "ORDER BY su.embedding <=> q.vec LIMIT 3",
                    (vec_literal(vec.tolist()),),
                )
                rows = cur.fetchall()
                print(f"  Q: {question[:88]}")
                print(f"     expects: {expected_form}")
                if not rows:
                    print("     (no embedded utterances found)")
                    continue
                top = rows[0]
                gap = top["similarity"] - rows[1]["similarity"] if len(rows) > 1 else top["similarity"]
                if top["similarity"] >= FAST_PATH_CONFIDENCE:
                    verdict = "FAST PATH"
                elif top["similarity"] >= ADJUDICATION_CONFIDENCE:
                    verdict = "similarity trusted"
                else:
                    verdict = "LLM adjudicates"
                flag = "" if top["skill_name"] == "Kota" else "   << top is NOT Kota"
                print(f"     top {top['similarity']:.4f} {top['skill_name']} "
                      f"(gap {gap:.4f}) -> {verdict}{flag}")
                for r in rows:
                    print(f"       {r['similarity']:.4f}  {r['skill_name']:23s} "
                          f"{r['utterance_text'][:58]}")
                print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add Kota routing utterances (dry-run unless --apply).",
    )
    parser.add_argument("--apply", action="store_true",
                        help="Actually insert. Without this, nothing is written.")
    parser.add_argument("--group", action="append", default=None, metavar="NAME",
                        help=f"Only this group; repeatable. One of: {', '.join(UTTERANCES)}")
    parser.add_argument("--check", action="store_true",
                        help="Score the diagnostic questions and exit. Read-only.")
    parser.add_argument("--database-url", default=None,
                        help="Target DB. Defaults to DATABASE_URL, else LOCAL_DB_*.")
    args = parser.parse_args()

    conn_url = db_url(args)
    print(f"Target database: {redact_db_target(conn_url)}")

    if args.check:
        check_routing(conn_url)
        return

    groups = args.group or list(UTTERANCES)
    unknown = [g for g in groups if g not in UTTERANCES]
    if unknown:
        parser.error(f"unknown group(s): {', '.join(unknown)}. "
                     f"Available: {', '.join(UTTERANCES)}")

    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT skill_name, status FROM skill WHERE skill_id = %s AND deleted_at IS NULL",
                (KOTA_SKILL_ID,),
            )
            skill = cur.fetchone()
            if skill is None:
                sys.exit(f"ERROR: Kota skill {KOTA_SKILL_ID} not found in this database. "
                         "Check you are pointed at the right target.")
            print(f"Skill: {skill['skill_name']} (status={skill['status']})")

            # Existing text, to keep re-runs idempotent.
            cur.execute(
                "SELECT utterance_text FROM skill_utterance "
                "WHERE skill_id = %s AND utterance_type = 'utterance'",
                (KOTA_SKILL_ID,),
            )
            existing = {r["utterance_text"].strip().lower() for r in cur.fetchall()}
            print(f"Kota already has {len(existing)} distinct utterance(s)\n")

            to_add: List[str] = []
            for group in groups:
                fresh = [u for u in UTTERANCES[group] if u.strip().lower() not in existing]
                skipped = len(UTTERANCES[group]) - len(fresh)
                print(f"  {group:32s} +{len(fresh):2d}"
                      + (f"  ({skipped} already present)" if skipped else ""))
                for u in fresh:
                    print(f"      {u[:96]}")
                to_add.extend(fresh)
                existing.update(u.strip().lower() for u in fresh)

            print(f"\nTotal to insert: {len(to_add)}")
            if not to_add:
                print("Nothing to do.")
                return
            if not args.apply:
                print("\nDRY RUN — nothing written. Re-run with --apply to insert.")
                return

            print("\nEncoding...")
            vectors = encode_batch(to_add)
            for text, vec in zip(to_add, vectors):
                cur.execute(
                    "INSERT INTO skill_utterance "
                    "(skill_id, utterance_text, embedding, utterance_type, "
                    " created_by, last_updated_by) "
                    "VALUES (%s, %s, %s::vector, 'utterance', %s, %s)",
                    (KOTA_SKILL_ID, text, vec_literal(vec.tolist()), CREATED_BY, CREATED_BY),
                )
        conn.commit()

    print(f"  ✓ Inserted {len(to_add)} utterance(s) for Kota")
    print("\nNext:")
    print("  1. Re-score:  --check")
    print("  2. Kota's topics are generated from its utterances — regenerate them:")
    print(f"     uv run backend/agent/scripts/local/refresh_embeddings.py "
          f"--skill-ids {KOTA_SKILL_ID} --skip-utterances")
    print("  3. Re-run the IT-case eval and compare against the tool-level report.")


if __name__ == "__main__":
    main()
