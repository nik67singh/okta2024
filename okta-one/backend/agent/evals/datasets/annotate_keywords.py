"""
Annotate pr-regression dataset examples with ``gold_keywords``.

Extracts 3-8 resolution keywords from each example's reference answer
using the Bedrock Claude judge, then updates the example's outputs on
LangSmith.

Usage:
    python -m evals.datasets.annotate_keywords                       # default dataset
    python -m evals.datasets.annotate_keywords --dataset pr-regression
    python -m evals.datasets.annotate_keywords --dry-run             # preview only
"""
import argparse
import json
import os
import sys
from pathlib import Path

_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from langchain_core.prompts import ChatPromptTemplate
from langsmith import Client
from pydantic import BaseModel, Field

from evals.evaluators.llm_judge import _get_judge_llm

DEFAULT_DATASET_NAME = "pr-regression"


class KeywordExtraction(BaseModel):
    """Structured output for keyword extraction."""
    keywords: list[str] = Field(
        description="3-8 lowercase resolution keywords/phrases that any correct answer must include.",
        min_length=3,
        max_length=8,
    )


KEYWORD_EXTRACTION_PROMPT = ChatPromptTemplate.from_messages([("system", """\
Given this IT/workplace support reference answer, extract 3-8 key resolution \
keywords or short phrases that any correct answer MUST include.

Focus on:
- Action verbs (submit, approve, navigate, click)
- System/tool names (Workday, Okta, ServiceNow)
- Policy terms (PTO, expense, reimbursement)
- Specific steps or outcomes

Return lowercase keywords. Prefer 2-3 word phrases over single generic words.

## Category
{category}

## Reference Answer
{reference}

Extract the keywords.\
""")])


def main():
    parser = argparse.ArgumentParser(description="Annotate dataset with gold_keywords")
    parser.add_argument("--dataset", default=DEFAULT_DATASET_NAME)
    parser.add_argument("--dry-run", action="store_true", help="Preview without updating")
    parser.add_argument("--limit", type=int, default=0, help="Process only N examples (0=all)")
    args = parser.parse_args()

    client = Client()

    datasets = list(client.list_datasets(dataset_name=args.dataset))
    if not datasets:
        print(f"[error] Dataset '{args.dataset}' not found.")
        sys.exit(1)

    ds = datasets[0]
    print(f"[annotate] Dataset: {ds.name} (id={ds.id})")

    examples = list(client.list_examples(dataset_id=ds.id))
    print(f"[annotate] Total examples: {len(examples)}")

    llm = _get_judge_llm()
    structured_llm = llm.with_structured_output(KeywordExtraction)
    chain = KEYWORD_EXTRACTION_PROMPT | structured_llm

    annotated = 0
    skipped = 0

    for i, ex in enumerate(examples):
        if args.limit and i >= args.limit:
            break

        outputs = ex.outputs or {}
        if outputs.get("gold_keywords"):
            print(f"  skip (already annotated): {ex.id}")
            skipped += 1
            continue

        reference = outputs.get("final_answer", "")
        if not reference:
            print(f"  skip (no reference answer): {ex.id}")
            skipped += 1
            continue

        category = (ex.metadata or {}).get("category", "general")

        result = chain.invoke({"reference": reference, "category": category})
        keywords = [kw.lower().strip() for kw in result.keywords if kw.strip()]

        if args.dry_run:
            question = ""
            messages = (ex.inputs or {}).get("messages", [])
            if messages:
                question = messages[0].get("content", "")[:60]
            print(f"  [{category}] {question}...")
            print(f"    keywords: {keywords}")
        else:
            updated_outputs = {**outputs, "gold_keywords": keywords}
            client.update_example(
                example_id=ex.id,
                outputs=updated_outputs,
            )
            print(f"  annotated ({len(keywords)} kw): {ex.id}")

        annotated += 1

    print(f"\n[annotate] Done: {annotated} {'previewed' if args.dry_run else 'annotated'}, {skipped} skipped")


if __name__ == "__main__":
    main()
