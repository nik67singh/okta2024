"""
Extract the correct country for each question in PopsDatasetPositive.csv using an LLM.

Reads the Question + Answer columns, asks a Claude model to determine which country
the question pertains to (based on keywords like insurance programs, legal references,
country mentions, etc.), and writes a new CSV with an added 'country' column.

Usage:
    python -m evals.datasets.extract_country_from_csv
    python -m evals.datasets.extract_country_from_csv --dry-run
    python -m evals.datasets.extract_country_from_csv --max 5
    python -m evals.datasets.extract_country_from_csv --input ../../docs/PopsDatasetPositive.csv
"""
import argparse
import asyncio
import csv
import json
import os
import sys
from pathlib import Path

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

import boto3
from langchain_aws import ChatBedrockConverse

DOCS_DIR = Path(__file__).resolve().parents[4] / "docs"
DEFAULT_INPUT = DOCS_DIR / "PopsDatasetPositive.csv"

_MODEL = os.getenv("EVAL_COUNTRY_MODEL", "us.anthropic.claude-haiku-5-5")

EXTRACTION_PROMPT = (
    "You are analyzing HR support tickets to determine which country's policies apply.\n\n"
    "Given the question and answer from an HR ticket, determine the country that the "
    "question is about. Look for:\n"
    "- Explicit country mentions (USA, India, Australia, etc.)\n"
    "- Country-specific programs (I-9 = USA, Medibank = Australia, COBRA = USA, PF/Gratuity = India)\n"
    "- Currency mentions (USD, INR, AUD, PHP)\n"
    "- Location-specific references (states, cities, local laws)\n"
    "- If the question is about general HR topics with no country indicators, default to \"US\"\n\n"
    'Respond with ONLY a JSON object: {{"country": "<ISO-2 code>", "reasoning": "<brief explanation>"}}\n\n'
    "Valid ISO-2 codes: US, IN, AU, PH, GB, CA, DE, FR, JP, SG, IE\n\n"
    "Question:\n{question}\n\n"
    "Answer:\n{answer}"
)


def _get_llm() -> ChatBedrockConverse:
    client = boto3.client(
        "bedrock-runtime",
        region_name=os.getenv("AWS_REGION", "us-west-2"),
    )
    return ChatBedrockConverse(
        client=client,
        model=_MODEL,
        temperature=0.0,
        max_tokens=200,
    )


def _extract_country(llm, question: str, answer: str) -> tuple[str, str]:
    """Ask the LLM to determine the country. Returns (iso2_code, reasoning)."""
    prompt = EXTRACTION_PROMPT.format(question=question[:2000], answer=answer[:1000])
    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        # Parse JSON from response
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(content[start:end])
            return data.get("country", "US"), data.get("reasoning", "")
    except Exception as e:
        print(f"  [warn] LLM extraction failed: {e}")
    return "US", "fallback - extraction failed"


def run(input_path: Path, output_path: Path, max_rows: int, dry_run: bool):
    """Read CSV, extract country for each row, write output."""
    if not input_path.exists():
        print(f"Input CSV not found: {input_path}")
        sys.exit(1)

    with open(input_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if max_rows > 0:
        rows = rows[:max_rows]

    print(f"Input:  {input_path.name} ({len(rows)} rows)")
    print(f"Output: {output_path}")
    print(f"Model:  {_MODEL}")
    print()

    if dry_run:
        print("[dry-run] Would process rows and extract countries. Exiting.")
        return

    llm = _get_llm()

    for i, row in enumerate(rows):
        question = row.get("Question", "")
        answer = row.get("Answer", "")
        country, reasoning = _extract_country(llm, question, answer)
        row["country"] = country
        preview = question[:60].replace("\n", " ")
        print(f"  [{i+1}/{len(rows)}] {country} — {preview}...")
        if i < 5:
            print(f"         Reasoning: {reasoning}")

    # Write output
    out_fieldnames = ["country"] + [f for f in fieldnames if f != "country"]
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone! Written {len(rows)} rows to {output_path}")

    # Summary
    countries = {}
    for row in rows:
        c = row.get("country", "US")
        countries[c] = countries.get(c, 0) + 1
    print(f"\nCountry distribution: {json.dumps(countries, indent=2)}")


def main():
    parser = argparse.ArgumentParser(
        description="Extract country from PopsDatasetPositive.csv questions via LLM."
    )
    parser.add_argument(
        "--input", default=str(DEFAULT_INPUT),
        help=f"Input CSV path (default: {DEFAULT_INPUT.name})",
    )
    parser.add_argument(
        "--output", default="",
        help="Output CSV path (default: input with _with_country suffix)",
    )
    parser.add_argument("--max", type=int, default=0, help="Max rows (0 = all).")
    parser.add_argument("--dry-run", action="store_true", help="Preview only.")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if args.output:
        output_path = Path(args.output).resolve()
    else:
        output_path = input_path.with_stem(input_path.stem + "_with_country")

    run(input_path, output_path, args.max, args.dry_run)


if __name__ == "__main__":
    main()
