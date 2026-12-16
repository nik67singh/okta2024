"""
Build the ``routing-sanity`` trajectory dataset on dev.

The original ``routing-sanity`` dataset was built on the UAT environment and
does not exist on dev.  Rather than hand-craft routing questions, this script
samples real questions from the existing *positive* output-quality datasets
(KOTA, POPS, Expense) and re-annotates them with expected-trajectory metadata
so the trajectory evaluator suite can score routing + node sequence + tools.

This reuses the shared annotation logic (``get_template`` +
``CATEGORY_SKILL_MAP``) that built ``trajectory-regression`` — the same
"happy path" RAG-hybrid template applies to all three domains.

Usage:
    python -m evals.datasets.build_routing_sanity --dry-run   # preview only
    python -m evals.datasets.build_routing_sanity             # build + upload
"""
import argparse
import ast
import hashlib
import logging
import uuid
from pathlib import Path

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

from langsmith import Client

from evals.datasets.trajectory_templates import get_template

logger = logging.getLogger(__name__)

# ── Target dataset ────────────────────────────────────────────────────────────
ROUTING_SANITY_DATASET = "routing-sanity"

# ── Source datasets → category ─────────────────────────────────────────────────
# 10 examples each → 30-example routing sanity set.
SOURCES: list[tuple[str, str]] = [
    ("kota-positive", "kota"),
    ("pops-semantic-regression", "pops"),
    ("expense-positive-regression", "expense"),
]
PER_SOURCE = 10

# ── Category → expected routed skill ────────────────────────────────────────
# Verified (2026-06) against the deployed agent: the routed skill is observable
# only as ``load_skill.active_skill`` inside the skill_execution subgraph. Its
# stable identifier is ``system_prompt_name`` (the display ``skill_name`` is
# "Expensepert"/"People Ops *"/"Kota").  The remote runner synthesizes
# ``router_result`` from active_skill, and the trajectory evaluator's
# ``_get_routed_skill`` prefers ``system_prompt_name``.
#
# As of 2026-06 the single "People Ops" skill was SPLIT into three active
# sub-skills, each with its own system_prompt_name:
#   pops-bot-workday-system-prompt / pops-bot-info-system-prompt /
#   pops-bot-servicenow-system-prompt
# A POPS query may legitimately route to any of them, so we annotate POPS with
# the family PREFIX ``pops-bot-`` — ``routing_match`` treats a trailing "-" as a
# prefix match (and also family-normalizes), so any pops-bot-* sub-skill passes.
# Expense/Kota are single skills with stable names → exact identifiers.
CATEGORY_SKILL_MAP: dict[str, str] = {
    "pops": "pops-bot-",
    "expense": "expense-bot-system-prompt",
    "kota": "ask-bt-system-prompt",
}


def _example_id(text: str) -> str:
    """Deterministic ID from input text (same scheme as Phase-2 builder)."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _coerce_messages(raw) -> list[dict] | None:
    """Source ``inputs.messages`` is stored as a repr string — parse to a list.

    Returns a list of ``{"role", "content"}`` dicts, or None if unparseable /
    empty.
    """
    if isinstance(raw, list):
        msgs = raw
    elif isinstance(raw, str):
        try:
            msgs = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return None
    else:
        return None
    if not isinstance(msgs, list) or not msgs:
        return None
    # Validate shape: every entry needs a content string
    for m in msgs:
        if not isinstance(m, dict) or not m.get("content"):
            return None
    return msgs


def _build_examples(client: Client) -> list[dict]:
    """Sample + annotate trajectory examples from the positive datasets."""
    examples: list[dict] = []
    for src_name, category in SOURCES:
        skill = CATEGORY_SKILL_MAP[category]
        traj = get_template(category=category, expected_skill=skill)
        taken = 0
        seen_ids: set[str] = set()
        for ex in client.list_examples(dataset_name=src_name):
            if taken >= PER_SOURCE:
                break
            msgs = _coerce_messages((ex.inputs or {}).get("messages"))
            if not msgs:
                continue
            last_user = msgs[-1]["content"]
            eid = _example_id(last_user)
            if eid in seen_ids:
                continue
            seen_ids.add(eid)
            country = (ex.inputs or {}).get("country", "US")
            examples.append({
                "inputs": {
                    "messages": msgs,
                    "country": country,
                    "user_id": "eval-user",
                    "session_id": f"routing-sanity-{uuid.uuid4()}",
                },
                "outputs": {
                    "expected_skill": skill,
                    "expected_nodes": traj["expected_nodes"],
                    "expected_tools": traj.get("expected_tools", []),
                    "max_steps": traj["max_steps"],
                },
                "metadata": {
                    "category": category,
                    "source": f"sampled:{src_name}",
                    "expected_skill": skill,
                    "example_id": eid,
                },
            })
            taken += 1
        logger.info("Sampled %d/%d from %s", taken, PER_SOURCE, src_name)
        if taken < PER_SOURCE:
            print(f"  ⚠ only {taken} usable examples in {src_name} (wanted {PER_SOURCE})")
    return examples


def _upload(client: Client, examples: list[dict], dry_run: bool) -> None:
    if dry_run:
        print(f"\n[dry-run] Would create '{ROUTING_SANITY_DATASET}' with "
              f"{len(examples)} examples\n")
        for ex in examples:
            cat = ex["metadata"]["category"]
            q = ex["inputs"]["messages"][-1]["content"].replace("\n", " ")[:72]
            o = ex["outputs"]
            print(f"  [{cat:7s}] skill={o['expected_skill']:8s} "
                  f"steps≤{o['max_steps']} tools={o['expected_tools']}")
            print(f"            q: {q}...")
        print(f"\n[dry-run] nodes (all): {examples[0]['outputs']['expected_nodes']}")
        return

    datasets = list(client.list_datasets(dataset_name=ROUTING_SANITY_DATASET))
    if datasets:
        ds = datasets[0]
        print(f"Reusing dataset '{ROUTING_SANITY_DATASET}' (id={ds.id})")
    else:
        ds = client.create_dataset(
            dataset_name=ROUTING_SANITY_DATASET,
            description="Routing/trajectory sanity set: 10 each from kota / "
                        "pops / expense positive datasets, annotated with the "
                        "fast_path_rag_hybrid trajectory template. Built on dev "
                        "to replace the UAT-only routing-sanity dataset.",
        )
        print(f"Created dataset '{ROUTING_SANITY_DATASET}' (id={ds.id})")

    existing_ids = {
        (ex.metadata or {}).get("example_id")
        for ex in client.list_examples(dataset_id=ds.id)
    }
    created = skipped = 0
    for ex in examples:
        if ex["metadata"]["example_id"] in existing_ids:
            skipped += 1
            continue
        client.create_example(
            inputs=ex["inputs"],
            outputs=ex["outputs"],
            metadata=ex["metadata"],
            dataset_id=ds.id,
        )
        created += 1
    print(f"Uploaded: {created} created, {skipped} skipped (already present).")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Build routing-sanity trajectory dataset.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview sampled + annotated examples without uploading.")
    args = parser.parse_args()

    client = Client()
    examples = _build_examples(client)
    print(f"\nBuilt {len(examples)} trajectory examples "
          f"({PER_SOURCE} each from {len(SOURCES)} sources).")
    _upload(client, examples, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
