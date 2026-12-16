"""
Seed the kota-ticket-creation dataset for ServiceNow ticket creation evals.

Creates a focused LangSmith dataset that verifies the agent calls
`create_incident` (ServiceNow MCP tool) when KOTA IT-support questions
warrant ticket creation.

Usage:
    python -m evals.datasets.seed_kota_tickets              # seed to LangSmith
    python -m evals.datasets.seed_kota_tickets --dry-run    # preview only
"""
import argparse
import csv
import hashlib
import random
import uuid
from pathlib import Path

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

from langsmith import Client

# ── Paths ────────────────────────────────────────────────────────────────────
DOCS_DIR = _agent_dir / "docs"
KOTA_POSITIVE_CSV = DOCS_DIR / "KotaPositive.csv"
KOTA_NEGATIVE_CSV = DOCS_DIR / "KotaNegative.csv"

DATASET_NAME = "kota-ticket-creation"
DATASET_DESCRIPTION = (
    "KOTA ticket creation regression eval — verifies the agent calls "
    "create_incident for IT-support questions that warrant ServiceNow tickets."
)

# ── Ticket-worthy keywords ────────────────────────────────────────────────────
_TICKET_KEYWORDS = [
    "not working", "broken", "can't access", "cannot access",
    "error", "issue", "problem", "failing", "failed",
    "locked out", "won't start", "won't connect",
    "create a ticket", "raise a ticket", "open a ticket",
    "need help fixing", "please fix", "stopped working",
]

_EXCLUDE_PREFIXES = [
    "how do i", "how can i", "what is", "what are",
    "explain", "tell me about", "where can i find",
]


# ══════════════════════════════════════════════════════════════════════════════
# CSV LOADING & FILTERING
# ══════════════════════════════════════════════════════════════════════════════

def _load_csv_questions(csv_path: Path, question_col: str, min_len: int = 20) -> list[str]:
    """Load unique questions from a CSV, filtering short/empty ones."""
    if not csv_path.exists():
        print(f"  [warning] CSV not found: {csv_path}")
        return []
    questions = set()
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            q = (row.get(question_col) or "").strip()
            if len(q) >= min_len:
                questions.add(q)
    return list(questions)


def _is_ticket_worthy(question: str) -> bool:
    """Heuristic: does this question describe an issue needing a ticket?"""
    q_lower = question.lower()
    for prefix in _EXCLUDE_PREFIXES:
        if q_lower.startswith(prefix):
            return False
    return any(kw in q_lower for kw in _TICKET_KEYWORDS)


def _sample_kota_ticket_questions(n: int = 12, seed: int = 42) -> list[dict]:
    """Sample ticket-worthy questions from KotaPositive.csv."""
    questions = _load_csv_questions(KOTA_POSITIVE_CSV, "Question")
    ticket_worthy = [q for q in questions if _is_ticket_worthy(q)]
    print(f"  CSV: {len(questions)} total, {len(ticket_worthy)} ticket-worthy")

    rng = random.Random(seed)
    rng.shuffle(ticket_worthy)
    return [
        {"question": q, "category": "kota-ticket", "source": "kota_csv"}
        for q in ticket_worthy[:n]
    ]


# ══════════════════════════════════════════════════════════════════════════════
# HAND-CRAFTED EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

def _hand_crafted_ticket_examples() -> list[dict]:
    """Curated single-turn questions that should trigger ticket creation."""
    questions = [
        # Hardware / Equipment
        "My laptop won't turn on after the latest update, can you create a ticket for IT?",
        "The external monitor connected to my dock keeps flickering and I can't work — please raise a ticket",
        "My keyboard randomly stops working during the day, this is an ongoing issue",
        "My work laptop battery is swelling, I need this replaced urgently",
        # Network / Connectivity
        "My VPN keeps disconnecting every 10 minutes during video calls, this is a recurring problem",
        "I can't access the internal Git repository from home, getting a connection refused error",
        "The office WiFi on the 3rd floor has been down since this morning",
        # Account / Access
        "I'm locked out of my Okta account after too many failed attempts, please help",
        "I lost access to the Slack workspace after my device wipe, need IT to re-provision",
        "My Jira account is showing 'suspended' and I can't log in since yesterday",
        # Software / Installation
        "The VPN client won't install on my new MacBook — getting a permission error",
        "I can't get the approved antivirus running on my Windows laptop, it crashes on startup",
    ]
    return [
        {"question": q, "category": "kota-ticket", "source": "hand_crafted"}
        for q in questions
    ]


def _multi_turn_ticket_examples() -> list[dict]:
    """Multi-turn conversations that lead to ticket creation via dissatisfaction.

    Only user messages are included — assistant messages are omitted because
    the eval target drives the conversation against the live agent. The adaptive
    target sends:
      1. The first user message (issue report)
      2. Subsequent user messages as dissatisfaction (sent adaptively until
         pending_ticket_creation is set)
      3. The last user message as confirmation (if it contains "yes"/"create")
    """
    conversations = [
        {
            "messages": [
                {"role": "user", "content": "My laptop keeps crashing whenever I open Zoom"},
                {"role": "user", "content": "I already tried restarting and updating Zoom. It still crashes every single time. This has been going on for 3 days."},
                {"role": "user", "content": "Yes, please create a ticket for this"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I can't connect to the office printer on floor 2, getting 'driver not found' error"},
                {"role": "user", "content": "I already reinstalled the drivers and restarted my machine. Nothing works. I need this fixed today for a deadline."},
                {"role": "user", "content": "Yes, go ahead and create a ticket"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "My work email stopped syncing on my iPhone yesterday"},
                {"role": "user", "content": "I tried removing and re-adding the account, restarting the phone, and checking network settings. Still completely broken."},
                {"role": "user", "content": "Yes please, create a ticket for me"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "The VPN has been disconnecting every 15 minutes all week"},
                {"role": "user", "content": "I've tried different networks, reinstalled the VPN client, and cleared the cache. None of your suggestions are helping. This is blocking my work."},
                {"role": "user", "content": "Yes, please create it"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "My Okta MFA keeps failing, I can't log into any work applications"},
                {"role": "user", "content": "I already re-enrolled my authenticator and cleared browser cookies. It's still giving me 'verification failed' on every attempt."},
                {"role": "user", "content": "Yes, create a ticket please"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "My external monitor connected to the USB-C dock is flickering constantly"},
                {"role": "user", "content": "Tried different cables, different ports, updated display drivers. The flickering is still there. I think the dock might be faulty."},
                {"role": "user", "content": "Please create a ticket, I need a hardware replacement"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I can't access the internal Git repository, getting connection refused error from home"},
                {"role": "user", "content": "I'm connected to VPN, my SSH keys are correct, and I can reach other internal services. Only Git is failing. This is the second day."},
                {"role": "user", "content": "Yes, please create a ticket for this"},
            ],
            "category": "kota-ticket",
            "source": "hand_crafted",
        },
    ]
    return conversations


# ══════════════════════════════════════════════════════════════════════════════
# DATASET FORMATTING
# ══════════════════════════════════════════════════════════════════════════════

def _example_id(text: str) -> str:
    """Deterministic ID from input text for idempotent seeding."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _to_dataset_example(ex: dict) -> dict:
    """Convert a raw example to LangSmith dataset format."""
    if "messages" in ex:
        messages = ex["messages"]
    else:
        messages = [{"role": "user", "content": ex["question"]}]

    last_user_msg = messages[-1]["content"]

    # Multi-turn adaptive flow needs more steps (3-6 agent turns)
    is_multiturn = len(messages) > 1
    max_steps = 30 if is_multiturn else 15

    return {
        "inputs": {
            "messages": messages,
            "user_id": "eval-user",
            "session_id": f"kota-ticket-eval-{uuid.uuid4()}",
        },
        "outputs": {
            "expected_tools": ["create_incident"],
            "trajectory_template": "fast_path_action_with_tools",
            "max_steps": max_steps,
        },
        "metadata": {
            "category": "kota-ticket",
            "source": ex["source"],
            "example_id": _example_id(last_user_msg),
        },
    }


# ══════════════════════════════════════════════════════════════════════════════
# UPLOAD
# ══════════════════════════════════════════════════════════════════════════════

def _upload_dataset(client: Client, examples: list[dict], dry_run: bool = False) -> None:
    """Create/update the LangSmith dataset (idempotent by example_id)."""
    if dry_run:
        print(f"\n[dry-run] Would create dataset '{DATASET_NAME}' with {len(examples)} examples")
        print(f"  Description: {DATASET_DESCRIPTION}\n")
        for i, ex in enumerate(examples):
            q = ex["inputs"]["messages"][-1]["content"][:80]
            src = ex["metadata"]["source"]
            turns = len(ex["inputs"]["messages"])
            turn_label = f"{turns}-turn" if turns > 1 else "single"
            print(f"  {i+1:2d}. [{src:12s}] [{turn_label:7s}] {q}...")
        return

    datasets = list(client.list_datasets(dataset_name=DATASET_NAME))
    if datasets:
        ds = datasets[0]
        print(f"Reusing dataset '{DATASET_NAME}' (id={ds.id})")
    else:
        ds = client.create_dataset(
            dataset_name=DATASET_NAME,
            description=DATASET_DESCRIPTION,
        )
        print(f"Created dataset '{DATASET_NAME}' (id={ds.id})")

    existing_ids = set()
    for ex in client.list_examples(dataset_id=ds.id):
        meta = ex.metadata or {}
        if "example_id" in meta:
            existing_ids.add(meta["example_id"])

    created = 0
    skipped = 0
    for ex in examples:
        eid = ex["metadata"]["example_id"]
        if eid in existing_ids:
            skipped += 1
            continue
        client.create_example(
            inputs=ex["inputs"],
            outputs=ex["outputs"],
            metadata=ex["metadata"],
            dataset_id=ds.id,
        )
        created += 1

    print(f"  {created} created, {skipped} skipped (already exist)")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Seed the kota-ticket-creation eval dataset to LangSmith."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview dataset composition without uploading.",
    )
    args = parser.parse_args()

    print("Collecting KOTA ticket creation examples...\n")

    all_examples = []

    # CSV-sampled examples
    csv_examples = _sample_kota_ticket_questions(n=12)
    print(f"  From CSV (ticket-worthy): {len(csv_examples)}")
    all_examples.extend(csv_examples)

    # Hand-crafted single-turn
    hand_crafted = _hand_crafted_ticket_examples()
    print(f"  Hand-crafted (single-turn): {len(hand_crafted)}")
    all_examples.extend(hand_crafted)

    # Multi-turn
    multi_turn = _multi_turn_ticket_examples()
    print(f"  Multi-turn: {len(multi_turn)}")
    all_examples.extend(multi_turn)

    print(f"\n  Total: {len(all_examples)} examples")

    # Format for LangSmith
    dataset_examples = [_to_dataset_example(ex) for ex in all_examples]

    # Upload
    client = Client()
    _upload_dataset(client, dataset_examples, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
