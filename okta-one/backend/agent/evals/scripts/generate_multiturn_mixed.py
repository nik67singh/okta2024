"""
Generate 100 new multi-turn conversations by mixing questions/answers sampled
from three existing single-turn golden datasets (kota-golden-v2,
expense-positive-regression, pops-golden-v5), matching the schema of the
existing "multiturnReference" LangSmith dataset, and upload them into a new
dataset "multiturnMixedV1".

Prerequisites:
    1. VPN on.
    2. LangSmith open and logged in in the browser.
    3. Source the LangSmith env file: source backend/agent/docs/newenv.env

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/generate_multiturn_mixed.py

Schema (matches multiturnReference exactly):
    inputs:  {"turns": [{"question": "..."}...], "user_id": "eval-user",
              "conversation_id": "mt-mixed-<n>"}
    outputs: {"final_answer": "<last turn's reference answer>",
              "turn_references": [{"expected_skill": "...",
                                    "reference_answer": "..."}...]}
    metadata: {"source": "curated_multiturn_mixed", "pattern": "...",
               "category": "multiturn_replay", "num_turns": N,
               "example_id": "...", "description": "...",
               "dataset_split": ["base"], "conversation_id": "mt-mixed-<n>"}

Per user decision: the deprecated per-turn "country" field is omitted (the
runner treats it as optional — see evals/run_local.py:719).

Patterns (mirroring the existing multiturnReference mix):
    - cross_domain_three_way : 3 turns, all 3 skills, shuffled order   (~50)
    - cross_domain_switch    : 2 turns, 2 different skills             (~30)
    - same_domain_followup   : 2-3 turns, same skill throughout        (~20)

Run:
    source backend/agent/docs/newenv.env
    python3 generate_multiturn_mixed.py
"""

import os
import random
import sys
from itertools import permutations

from langsmith import Client
from langsmith.schemas import DataType

SOURCE_DATASETS = {
    "kota": "kota-golden-v2",
    "EXPENSE_BOT": "expense-positive-regression",
    "POPS_BOT": "pops-golden-v5",
}
SKILL_LABELS = list(SOURCE_DATASETS.keys())

TARGET_DATASET_NAME = "multiturnMixedV1"
TARGET_DATASET_DESC = (
    "100 synthetic multi-turn conversations mixing questions/reference answers "
    "sampled from kota-golden-v2, expense-positive-regression, and "
    "pops-golden-v5. Same schema as multiturnReference (per-turn "
    "expected_skill + reference_answer) for use with the --api stateful "
    "multi-turn replay driver."
)

N_CONVERSATIONS = 100
SEED = 20260803  # fixed seed for reproducibility

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LS_API_KEY = os.environ.get("LANGSMITH_API_KEY", "")

if not LS_ENDPOINT or not LS_API_KEY:
    print("ERROR: LANGSMITH_ENDPOINT and LANGSMITH_API_KEY must be set.")
    print("  Run: source backend/agent/docs/newenv.env")
    sys.exit(1)


def _extract_qa(example) -> tuple[str, str]:
    messages = (example.inputs or {}).get("messages") or []
    question = (messages[0].get("content") if messages else "") or ""
    answer = (example.outputs or {}).get("final_answer", "") or ""
    return question.strip(), answer.strip()


def load_source_pools(client: Client) -> dict[str, list[tuple[str, str]]]:
    pools = {}
    for skill, ds_name in SOURCE_DATASETS.items():
        ds = client.read_dataset(dataset_name=ds_name)
        examples = list(client.list_examples(dataset_id=ds.id))
        pairs = [_extract_qa(e) for e in examples]
        pairs = [(q, a) for q, a in pairs if q and a]
        random.shuffle(pairs)
        pools[skill] = pairs
        print(f"  Loaded {len(pairs)} usable Q/A pairs from '{ds_name}' (skill={skill})")
    return pools


def _pattern_plan(n: int) -> list[str]:
    """Fixed 50/30/20 split of pattern types across n conversations, shuffled."""
    n_three_way = round(n * 0.50)
    n_switch = round(n * 0.30)
    n_followup = n - n_three_way - n_switch
    plan = (
        ["cross_domain_three_way"] * n_three_way
        + ["cross_domain_switch"] * n_switch
        + ["same_domain_followup"] * n_followup
    )
    random.shuffle(plan)
    return plan


def _skill_order_for_pattern(pattern: str) -> list[str]:
    if pattern == "cross_domain_three_way":
        return list(random.choice(list(permutations(SKILL_LABELS, 3))))
    if pattern == "cross_domain_switch":
        a, b = random.sample(SKILL_LABELS, 2)
        return [a, b]
    if pattern == "same_domain_followup":
        skill = random.choice(SKILL_LABELS)
        n_turns = random.choice([2, 3])
        return [skill] * n_turns
    raise ValueError(pattern)


def _skill_display(skill: str) -> str:
    return {"kota": "KOTA", "EXPENSE_BOT": "EXPENSE", "POPS_BOT": "POPS"}[skill]


def build_conversations(pools: dict[str, list[tuple[str, str]]], n: int) -> list[dict]:
    # Per-skill cursor so we don't reuse a Q/A pair until the pool is exhausted.
    cursors = {skill: 0 for skill in SKILL_LABELS}

    def _next_pair(skill: str) -> tuple[str, str]:
        pool = pools[skill]
        idx = cursors[skill] % len(pool)
        cursors[skill] += 1
        return pool[idx]

    conversations = []
    for i, pattern in enumerate(_pattern_plan(n), 1):
        skill_order = _skill_order_for_pattern(pattern)
        turns = []
        turn_references = []
        for skill in skill_order:
            question, answer = _next_pair(skill)
            turns.append({"question": question})
            turn_references.append({"expected_skill": skill, "reference_answer": answer})

        conv_id = f"mt-mixed-{i:03d}"
        description = " → ".join(_skill_display(s) for s in skill_order)
        conversations.append({
            "inputs": {
                "turns": turns,
                "user_id": "eval-user",
                "conversation_id": conv_id,
            },
            "outputs": {
                "final_answer": turn_references[-1]["reference_answer"],
                "turn_references": turn_references,
            },
            "metadata": {
                "source": "curated_multiturn_mixed",
                "pattern": pattern,
                "category": "multiturn_replay",
                "num_turns": len(turns),
                "example_id": f"mixedv1-{i:03d}",
                "description": f"{pattern}: {description}",
                "dataset_split": ["base"],
                "conversation_id": conv_id,
            },
        })
    return conversations


def upload(client: Client, conversations: list[dict]) -> None:
    try:
        ds = client.read_dataset(dataset_name=TARGET_DATASET_NAME)
        print(f"Dataset '{TARGET_DATASET_NAME}' already exists (id={ds.id}).")
    except Exception:
        ds = client.create_dataset(
            dataset_name=TARGET_DATASET_NAME,
            description=TARGET_DATASET_DESC,
            data_type=DataType.kv,
        )
        print(f"Created dataset '{TARGET_DATASET_NAME}' (id={ds.id}).")

    client.create_examples(
        dataset_id=ds.id,
        inputs=[c["inputs"] for c in conversations],
        outputs=[c["outputs"] for c in conversations],
        metadata=[c["metadata"] for c in conversations],
    )
    print(f"Uploaded {len(conversations)} conversations to '{TARGET_DATASET_NAME}'.")
    print(f"View at: {LS_ENDPOINT.replace('/api', '')}/datasets/{ds.id}")


def main() -> None:
    random.seed(SEED)
    client = Client(api_url=LS_ENDPOINT, api_key=LS_API_KEY)

    print("Loading source datasets…")
    pools = load_source_pools(client)

    print(f"Building {N_CONVERSATIONS} mixed multi-turn conversations…")
    conversations = build_conversations(pools, N_CONVERSATIONS)

    from collections import Counter
    pattern_counts = Counter(c["metadata"]["pattern"] for c in conversations)
    print(f"  Pattern mix: {dict(pattern_counts)}")

    upload(client, conversations)


if __name__ == "__main__":
    main()
