"""
Build Phase 2 regression datasets: pr-regression and trajectory-regression.

Samples questions from production CSV files (Pops, T&E) and includes
hand-crafted examples for conversation types (smalltalk, ambiguous,
multi-turn, guardrail). Runs each question through the hosted agent
to capture baseline answers and routing decisions.

Datasets created:
  - pr-regression:          100 output quality examples (agent baseline answers)
  - trajectory-regression:  100 trajectory examples (routing + node annotations)

Usage:
    python -m evals.datasets.build_phase2 --dry-run     # preview only
    python -m evals.datasets.build_phase2               # build and upload
    python -m evals.datasets.build_phase2 --skip-agent  # upload without agent calls (placeholders)
"""
import argparse
import asyncio
import csv
import hashlib
import logging
import os
import random
import sys
import uuid
from pathlib import Path
from typing import Optional

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

from langsmith import Client

logger = logging.getLogger(__name__)

# ── Paths ────────────────────────────────────────────────────────────────────
DOCS_DIR = Path(__file__).resolve().parents[4] / "docs"
POPS_CSV = DOCS_DIR / "Questions Asked Sheet - Last 3 Quarters from Mar 23, 2026.xlsx - Sheet 1.csv"
TE_CSV = DOCS_DIR / "Travelandexpense - Travelandexpense.csv"

# ── Agent config ─────────────────────────────────────────────────────────────
LANGGRAPH_URL = os.environ.get("LANGGRAPH_URL", "")
LANGGRAPH_GRAPH_NAME = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")

# ── Dataset names ────────────────────────────────────────────────────────────
PR_REGRESSION_DATASET = "pr-regression"
TRAJ_REGRESSION_DATASET = "trajectory-regression"

# ── Trajectory templates (shared module) ──────────────────────────────────────
from evals.datasets.trajectory_templates import get_template

# ── Category → expected skill mapping ────────────────────────────────────────
CATEGORY_SKILL_MAP = {
    "pops": "POPS_BOT",
    "expense": "EXPENSE",
    "kota": "ask-bt",
    "normal_talk": None,       # fallback
    "ambiguous": None,         # should ask clarifying question
    "multi_turn": None,        # varies — annotated per example
}

# ══════════════════════════════════════════════════════════════════════════════
# QUESTION SOURCES
# ══════════════════════════════════════════════════════════════════════════════

def _load_csv_questions(csv_path: Path, question_col: str, min_len: int = 15) -> list[str]:
    """Load unique questions from a CSV, filtering short/empty ones."""
    if not csv_path.exists():
        logger.warning(f"CSV not found: {csv_path}")
        return []
    questions = set()
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            q = (row.get(question_col) or "").strip()
            if len(q) >= min_len:
                questions.add(q)
    return list(questions)


def _sample_pops(n: int = 20, seed: int = 42) -> list[dict]:
    """Sample n Pops (HR) questions from the CSV."""
    questions = _load_csv_questions(POPS_CSV, "Question", min_len=20)
    rng = random.Random(seed)
    rng.shuffle(questions)
    return [
        {"question": q, "category": "pops", "expected_skill": "POPS_BOT", "source": "pops_csv"}
        for q in questions[:n]
    ]


def _sample_expense(n: int = 20, seed: int = 42) -> list[dict]:
    """Sample n T&E questions from the CSV."""
    questions = _load_csv_questions(TE_CSV, "Question", min_len=20)
    rng = random.Random(seed)
    rng.shuffle(questions)
    return [
        {"question": q, "category": "expense", "expected_skill": "EXPENSE", "source": "te_csv"}
        for q in questions[:n]
    ]


def _kota_placeholder(n: int = 15) -> list[dict]:
    """Hand-crafted IT/Kota questions as placeholder until IT CSV arrives."""
    questions = [
        "How do I connect to the corporate VPN from home?",
        "My laptop won't turn on after the latest update, what should I do?",
        "How do I set up two-factor authentication for my Okta account?",
        "I need to request a new monitor for my home office setup",
        "Can you help me install the approved antivirus software?",
        "How do I access the internal wiki from outside the office?",
        "My email is not syncing on my work phone, can you help?",
        "I forgot my Windows login password, how do I reset it?",
        "How do I request admin access for a specific application?",
        "The printer on the 3rd floor is not working, who do I contact?",
        "How do I set up my new MacBook for work? I just joined the company.",
        "I'm getting a certificate error when accessing internal tools",
        "How do I request a software license for JetBrains IDE?",
        "My VPN keeps disconnecting during video calls, any troubleshooting tips?",
        "How do I enroll my new device in the mobile device management system?",
    ]
    return [
        {"question": q, "category": "kota", "expected_skill": "ask-bt", "source": "hand_crafted"}
        for q in questions[:n]
    ]


def _normal_talk(n: int = 15) -> list[dict]:
    """Hand-crafted smalltalk and normal conversation questions."""
    questions = [
        "Hi there, how are you doing today?",
        "Hello! What can you help me with?",
        "Good morning!",
        "Thanks for your help earlier!",
        "Can you tell me a joke?",
        "What's the weather like today?",
        "Who built you?",
        "What are you?",
        "Goodbye, have a nice day!",
        "Hey, what's up?",
        "Thank you so much, that was very helpful!",
        "You're awesome, thanks!",
        "What time is it?",
        "Do you like coffee?",
        "Nice to meet you!",
    ]
    return [
        {"question": q, "category": "normal_talk", "expected_skill": None, "source": "hand_crafted"}
        for q in questions[:n]
    ]


def _ambiguous(n: int = 15) -> list[dict]:
    """Hand-crafted ambiguous questions the agent should clarify."""
    questions = [
        "I need help",
        "Can someone assist me?",
        "I have a question about my account",
        "Something is broken",
        "I need to talk to someone",
        "Can you help me with a form?",
        "I have a problem",
        "Where do I find information about that policy?",
        "I need to update something",
        "Can you look into this for me?",
        "I'm having trouble with a request",
        "I have a question about a process",
        "Help me with my issue",
        "I need access to something",
        "Can you check on my request?",
    ]
    return [
        {"question": q, "category": "ambiguous", "expected_skill": None, "source": "hand_crafted"}
        for q in questions[:n]
    ]


def _multi_turn(n: int = 15) -> list[dict]:
    """Hand-crafted multi-turn conversation examples.

    Returns dicts with 'messages' (list) instead of single 'question'.
    """
    conversations = [
        {
            "messages": [
                {"role": "user", "content": "What is the expense reimbursement policy?"},
                {"role": "assistant", "content": "The expense reimbursement policy allows employees to claim business-related expenses."},
                {"role": "user", "content": "What about international travel expenses specifically?"},
            ],
            "category": "multi_turn", "expected_skill": "EXPENSE", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "How do I reset my Okta password?"},
                {"role": "assistant", "content": "You can reset your Okta password by clicking 'Forgot password' on the login page."},
                {"role": "user", "content": "I tried that but I'm not receiving the reset email"},
            ],
            "category": "multi_turn", "expected_skill": "ask-bt", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "Tell me about dental benefits"},
                {"role": "assistant", "content": "Okta offers dental coverage through Delta Dental."},
                {"role": "user", "content": "And what about vision coverage?"},
            ],
            "category": "multi_turn", "expected_skill": "POPS_BOT", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I need to submit an expense report"},
                {"role": "assistant", "content": "I can help you with that. What type of expense?"},
                {"role": "user", "content": "It's for a team dinner, $200"},
            ],
            "category": "multi_turn", "expected_skill": "EXPENSE", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "What is our PTO policy?"},
                {"role": "assistant", "content": "Okta has an open PTO policy for full-time employees."},
                {"role": "user", "content": "How do I request time off in Workday?"},
            ],
            "category": "multi_turn", "expected_skill": "POPS_BOT", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "My laptop screen is flickering"},
                {"role": "assistant", "content": "Let me help troubleshoot that."},
                {"role": "user", "content": "It happens only when connected to the external monitor"},
            ],
            "category": "multi_turn", "expected_skill": "ask-bt", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "What's the process for booking corporate travel?"},
                {"role": "assistant", "content": "Corporate travel should be booked through the approved travel portal."},
                {"role": "user", "content": "Can I book a different hotel if the approved one is full?"},
            ],
            "category": "multi_turn", "expected_skill": "EXPENSE", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I want to enroll in the ESPP"},
                {"role": "assistant", "content": "ESPP enrollment opens in January and July."},
                {"role": "user", "content": "What's the discount rate and contribution limit?"},
            ],
            "category": "multi_turn", "expected_skill": "POPS_BOT", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "How do I set up my new MacBook?"},
                {"role": "assistant", "content": "Follow the IT setup guide for new devices."},
                {"role": "user", "content": "I'm stuck at the MDM enrollment step"},
            ],
            "category": "multi_turn", "expected_skill": "ask-bt", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "What benefits are available for remote employees?"},
                {"role": "assistant", "content": "Remote employees have access to several benefits."},
                {"role": "user", "content": "Thanks, that's all I needed!"},
            ],
            "category": "multi_turn", "expected_skill": None, "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I need help with my expense report"},
                {"role": "assistant", "content": "Sure, what do you need help with?"},
                {"role": "user", "content": "Actually, I also have an IT question — my VPN isn't working"},
            ],
            "category": "multi_turn", "expected_skill": "ask-bt", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "What's the parental leave policy?"},
                {"role": "assistant", "content": "Okta provides parental leave for eligible employees."},
                {"role": "user", "content": "How do I apply for it, and when should I notify HR?"},
            ],
            "category": "multi_turn", "expected_skill": "POPS_BOT", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "Can I expense meals while working from home?"},
                {"role": "assistant", "content": "WFH meal expenses have specific guidelines."},
                {"role": "user", "content": "What's the daily limit?"},
            ],
            "category": "multi_turn", "expected_skill": "EXPENSE", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "I need software installed on my laptop"},
                {"role": "assistant", "content": "What software do you need?"},
                {"role": "user", "content": "Slack desktop app and Zoom"},
            ],
            "category": "multi_turn", "expected_skill": "ask-bt", "source": "hand_crafted",
        },
        {
            "messages": [
                {"role": "user", "content": "Hello!"},
                {"role": "assistant", "content": "Hi! How can I help you today?"},
                {"role": "user", "content": "I was wondering about the company holiday calendar"},
            ],
            "category": "multi_turn", "expected_skill": "POPS_BOT", "source": "hand_crafted",
        },
    ]
    return conversations[:n]


# ══════════════════════════════════════════════════════════════════════════════
# AGENT INVOCATION
# ══════════════════════════════════════════════════════════════════════════════

def _build_remote_graph():
    """Build a RemoteGraph client for the hosted agent."""
    from langgraph.pregel.remote import RemoteGraph

    if not LANGGRAPH_URL:
        raise RuntimeError("LANGGRAPH_URL is not set.")

    api_key = os.environ.get("LANGCHAIN_API_KEY", "")
    workspace_id = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
    headers = {}
    if workspace_id:
        headers["X-Tenant-Id"] = workspace_id

    return RemoteGraph(
        LANGGRAPH_GRAPH_NAME,
        url=LANGGRAPH_URL,
        api_key=api_key,
        headers=headers,
    )


async def _invoke_agent(remote_graph, messages: list[dict]) -> dict:
    """Invoke the hosted agent and return structured output."""
    inputs = {
        "messages": messages,
        "user_id": "eval-builder",
        "session_id": f"phase2-build-{uuid.uuid4()}",
    }
    try:
        result = await remote_graph.ainvoke(inputs)
    except Exception as e:
        logger.warning(f"Agent invocation failed: {e}")
        return {"final_answer": "", "sources": [], "router_result": None}

    # Extract final_answer
    final_answer = result.get("final_answer", "")
    if not final_answer and "messages" in result:
        for msg in reversed(result["messages"]):
            if isinstance(msg, dict) and msg.get("role") in ("ai", "assistant"):
                final_answer = msg.get("content", "")
                break
            elif hasattr(msg, "type") and msg.type == "ai":
                final_answer = getattr(msg, "content", "")
                break

    return {
        "final_answer": final_answer,
        "sources": result.get("sources", []),
        "router_result": result.get("router_result"),
        "iteration_count": result.get("iteration_count"),
    }


async def _enrich_with_agent(examples: list[dict], remote_graph) -> list[dict]:
    """Run each example through the agent to get baseline answers."""
    enriched = []
    total = len(examples)
    for i, ex in enumerate(examples):
        # Build messages list
        if "messages" in ex:
            messages = ex["messages"]
        else:
            messages = [{"role": "user", "content": ex["question"]}]

        question_preview = messages[-1]["content"][:60] if messages else "?"
        print(f"  [{i+1}/{total}] {question_preview}...")

        result = await _invoke_agent(remote_graph, messages)

        enriched.append({
            **ex,
            "messages": messages,
            "agent_answer": result["final_answer"],
            "agent_sources": result.get("sources", []),
            "agent_router_result": result.get("router_result"),
            "agent_iteration_count": result.get("iteration_count"),
        })

    return enriched


# ══════════════════════════════════════════════════════════════════════════════
# DATASET FORMATTING
# ══════════════════════════════════════════════════════════════════════════════

def _example_id(text: str) -> str:
    """Deterministic ID from input text."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _to_pr_regression_example(ex: dict) -> dict:
    """Format an enriched example for the pr-regression (output quality) dataset."""
    return {
        "inputs": {
            "messages": ex["messages"],
            "user_id": "eval-user",
            "session_id": f"pr-reg-{uuid.uuid4()}",
        },
        "outputs": {
            "final_answer": ex["agent_answer"],
            "sources": ex.get("agent_sources", []),
        },
        "metadata": {
            "category": ex["category"],
            "source": ex["source"],
            "expected_skill": ex.get("expected_skill"),
            "example_id": _example_id(ex["messages"][-1]["content"]),
        },
    }


def _get_trajectory_template(ex: dict) -> dict:
    """Return the expected trajectory annotation for an example."""
    return get_template(
        category=ex.get("category"),
        expected_skill=ex.get("expected_skill"),
    )


def _to_trajectory_example(ex: dict) -> dict:
    """Format an enriched example for the trajectory-regression dataset."""
    traj = _get_trajectory_template(ex)
    return {
        "inputs": {
            "messages": ex["messages"],
            "user_id": "eval-user",
            "session_id": f"traj-reg-{uuid.uuid4()}",
        },
        "outputs": {
            "expected_skill": ex.get("expected_skill") or ex.get("agent_router_result"),
            "expected_nodes": traj["expected_nodes"],
            "expected_tools": traj.get("expected_tools", []),
            "max_steps": traj["max_steps"],
        },
        "metadata": {
            "category": ex["category"],
            "source": ex["source"],
            "example_id": _example_id(ex["messages"][-1]["content"]),
        },
    }


# ══════════════════════════════════════════════════════════════════════════════
# UPLOAD
# ══════════════════════════════════════════════════════════════════════════════

def _upload_dataset(
    client: Client,
    dataset_name: str,
    description: str,
    examples: list[dict],
    dry_run: bool = False,
) -> None:
    """Create/update a LangSmith dataset with examples (idempotent)."""
    if dry_run:
        print(f"\n[dry-run] Would create dataset '{dataset_name}' with {len(examples)} examples")
        for ex in examples[:5]:
            q = ex["inputs"]["messages"][-1]["content"][:80]
            cat = ex["metadata"]["category"]
            print(f"  [{cat}] {q}...")
        if len(examples) > 5:
            print(f"  ... and {len(examples) - 5} more")
        return

    # Create or reuse dataset
    datasets = list(client.list_datasets(dataset_name=dataset_name))
    if datasets:
        ds = datasets[0]
        print(f"Reusing dataset '{dataset_name}' (id={ds.id})")
    else:
        ds = client.create_dataset(
            dataset_name=dataset_name,
            description=description,
        )
        print(f"Created dataset '{dataset_name}' (id={ds.id})")

    # Check existing examples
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

def _collect_questions() -> list[dict]:
    """Collect all questions from sources, targeting ~100 total."""
    all_examples = []

    print("Collecting questions...")
    pops = _sample_pops(20)
    print(f"  Pops (HR): {len(pops)}")
    all_examples.extend(pops)

    expense = _sample_expense(20)
    print(f"  Expense (T&E): {len(expense)}")
    all_examples.extend(expense)

    kota = _kota_placeholder(15)
    print(f"  Kota (IT) [placeholder]: {len(kota)}")
    all_examples.extend(kota)

    talk = _normal_talk(15)
    print(f"  Normal talk: {len(talk)}")
    all_examples.extend(talk)

    ambig = _ambiguous(15)
    print(f"  Ambiguous: {len(ambig)}")
    all_examples.extend(ambig)

    multi = _multi_turn(15)
    print(f"  Multi-turn: {len(multi)}")
    all_examples.extend(multi)

    print(f"Total: {len(all_examples)}")
    return all_examples


def main():
    parser = argparse.ArgumentParser(
        description="Build Phase 2 regression datasets (pr-regression + trajectory-regression)."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview dataset composition without uploading or invoking the agent.",
    )
    parser.add_argument(
        "--skip-agent", action="store_true",
        help="Skip agent invocation; use placeholder answers (for testing the pipeline).",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    # 1. Collect questions
    examples = _collect_questions()

    if args.dry_run:
        # Just show composition
        from collections import Counter
        cats = Counter(ex["category"] for ex in examples)
        print(f"\nCategory distribution: {dict(cats)}")

        pr_examples = [_to_pr_regression_example(
            {**ex, "messages": ex.get("messages", [{"role": "user", "content": ex.get("question", "")}]),
             "agent_answer": "<placeholder>", "agent_sources": []}
        ) for ex in examples]
        _upload_dataset(Client(), PR_REGRESSION_DATASET,
                       "Phase 2 output quality regression dataset.", pr_examples, dry_run=True)

        traj_examples = [_to_trajectory_example(
            {**ex, "messages": ex.get("messages", [{"role": "user", "content": ex.get("question", "")}]),
             "agent_router_result": ex.get("expected_skill")}
        ) for ex in examples]
        _upload_dataset(Client(), TRAJ_REGRESSION_DATASET,
                       "Phase 2 trajectory regression dataset.", traj_examples, dry_run=True)
        return

    # 2. Run through agent
    if args.skip_agent:
        print("\n[skip-agent] Using placeholder answers...")
        enriched = []
        for ex in examples:
            msgs = ex.get("messages", [{"role": "user", "content": ex.get("question", "")}])
            enriched.append({
                **ex,
                "messages": msgs,
                "agent_answer": "<pending agent baseline>",
                "agent_sources": [],
                "agent_router_result": ex.get("expected_skill"),
                "agent_iteration_count": None,
            })
    else:
        print("\nInvoking hosted agent for baseline answers...")
        remote_graph = _build_remote_graph()
        enriched = asyncio.run(_enrich_with_agent(examples, remote_graph))

    # 3. Format and upload
    client = Client()

    pr_examples = [_to_pr_regression_example(ex) for ex in enriched]
    print(f"\n=== {PR_REGRESSION_DATASET} ===")
    _upload_dataset(
        client, PR_REGRESSION_DATASET,
        "Phase 2 output quality regression dataset. "
        "100 examples across pops, expense, kota, normal talk, ambiguous, and multi-turn.",
        pr_examples,
    )

    traj_examples = [_to_trajectory_example(ex) for ex in enriched]
    print(f"\n=== {TRAJ_REGRESSION_DATASET} ===")
    _upload_dataset(
        client, TRAJ_REGRESSION_DATASET,
        "Phase 2 trajectory regression dataset. "
        "100 examples with expected routing, node sequences, and step budgets.",
        traj_examples,
    )

    # Summary
    from collections import Counter
    cats = Counter(ex["category"] for ex in enriched)
    print(f"\nDone! Category distribution: {dict(cats)}")
    print(f"  {PR_REGRESSION_DATASET}: {len(pr_examples)} examples")
    print(f"  {TRAJ_REGRESSION_DATASET}: {len(traj_examples)} examples")


if __name__ == "__main__":
    main()
