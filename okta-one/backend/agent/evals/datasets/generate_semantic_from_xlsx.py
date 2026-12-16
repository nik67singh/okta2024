"""
Generate a semantic-regression CSV from a raw "positive" POPS export.

Takes a raw production export (Slack/ticket conversations — noisy: ticket IDs,
forwarded email threads, names, PII) and, for each row, asks a Bedrock Claude
model to produce:

  1. "Semantically Similar Question" — the underlying HR question rewritten as a
     single clean, self-contained sentence (ticket number / greetings / names /
     signatures / email-thread quoting stripped; specifics generalized).
  2. "Inferred Country" — the country whose policy applies, or "Global" when the
     question has no country-specific signal.

The output CSV keeps ALL original columns and appends those two, matching the
column names in PopsDataset_Arnab.csv so it can drop into the
`pops-semantic-regression` pattern in create.py.

This mirrors extract_country_from_csv.py (same Bedrock wiring) but reads .xlsx
and does the semantic rewrite + country in one call per row.

Usage:
    python -m evals.datasets.generate_semantic_from_xlsx --input ../../docs/New_AskPOPS_Positive_data_1st_Jun.xlsx --max 5
    python -m evals.datasets.generate_semantic_from_xlsx --input ../../docs/New_AskPOPS_Positive_data_1st_Jun.xlsx
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

# ── Resolve agent/.env (so Bedrock creds / region load) ─────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

import boto3
import openpyxl
from langchain_aws import ChatBedrockConverse

DOCS_DIR = Path(__file__).resolve().parents[4] / "docs"

_MODEL = os.getenv("EVAL_SEMANTIC_MODEL", "us.anthropic.claude-haiku-5-5")

# New columns appended to the output (names match PopsDataset_Arnab.csv).
SEMANTIC_COL = "Semantically Similar Question"
COUNTRY_COL = "Inferred Country"

# Reconstructed from the real input -> output pairs in PopsDataset_Arnab.csv.
SYSTEM_PROMPT = (
    "You normalize messy HR support tickets into clean evaluation questions.\n\n"
    "Each input is the raw text of an HR ticket sent to the People Operations "
    "(POPS) team. It is noisy: it may start with 'Ticket HRC#######', and contain "
    "greetings, sender names, email signatures, forwarded/quoted email threads "
    "(lines starting with '>'), @-mentions, and dumped form fields.\n\n"
    "Your job, for each ticket, is to produce TWO things:\n\n"
    "1. semantic_question: the SINGLE underlying question the employee is actually "
    "asking, rewritten as one clean, self-contained sentence a user would type to "
    "an HR assistant. Rules:\n"
    "   - Drop the ticket number, greetings, names, signatures, and any quoted/"
    "forwarded email text.\n"
    "   - Generalize personal specifics into the general policy question (e.g. a "
    "specific person's name or a specific course title becomes 'a training session'; "
    "specific dates are dropped) UNLESS the specific is essential to the answer.\n"
    "   - Keep the meaning faithful to what the ticket needs answered. Do not invent "
    "details. Phrase it neutrally (first person is fine), end with a question mark.\n\n"
    "2. inferred_country: the country whose HR policy applies. Look for explicit "
    "country mentions, country-specific programs (I-9/COBRA = United States, "
    "Medibank = Australia, PF/Gratuity = India), currencies (USD/INR/AUD/PHP), and "
    "local laws. Use the full country name (e.g. 'United States', 'Australia', "
    "'India'). If the country is ambiguous or there is no clear country-specific "
    "signal, default to 'United States'.\n\n"
    "Respond with ONLY a JSON object and nothing else:\n"
    '{"semantic_question": "<clean question>", "inferred_country": "<country or Global>"}'
)

# A couple of real exemplars (paraphrased from the established semantic set) to
# anchor tone and the level of generalization.
FEW_SHOT = (
    "Example ticket:\n"
    "Ticket HRC0482096 : Hello, Does a life event qualify for me to switch from one "
    "health insurance to another, or can that only be done during open enrollment? "
    "Thanks in advance! Ryan\n"
    "Expected JSON:\n"
    '{"semantic_question": "Is it possible to change my medical insurance plan due '
    'to a life event outside of the standard open enrollment period?", '
    '"inferred_country": "United States"}\n\n'
    "Example ticket:\n"
    "Ticket HRC0482451 : Ignore this Shyla! I accidentally assigned you to a training "
    "that is meant for mgrs at the moment. On Wed, Oct 1, 2025 wrote: > Dear Shyla, > "
    "Thank you for enrolling in the live instructor-led Behavioral Interview Training...\n"
    "Expected JSON:\n"
    '{"semantic_question": "How can I unenroll or withdraw from a training session I '
    'was assigned to by mistake?", "inferred_country": "United States"}'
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
        max_tokens=400,
    )


def _generate(llm, question: str) -> tuple[str, str]:
    """Return (semantic_question, inferred_country) for one raw ticket."""
    prompt = (
        f"{SYSTEM_PROMPT}\n\n{FEW_SHOT}\n\n"
        f"Now do the same for this ticket.\n\nTicket:\n{question[:4000]}"
    )
    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        if isinstance(content, list):  # converse can return content blocks
            content = " ".join(
                b.get("text", "") if isinstance(b, dict) else str(b) for b in content
            )
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(content[start:end])
            sq = (data.get("semantic_question") or "").strip()
            country = (data.get("inferred_country") or "United States").strip()
            if sq:
                return sq, country or "United States"
    except Exception as e:
        print(f"  [warn] generation failed: {e}")
    return "", "United States"


# ── Country-only inference (no semantic rewrite) ────────────────────────────
# For datasets whose questions are already clean (e.g. Kota IT/helpdesk), we
# only need the country.  Same full-name + lean-US convention as above.
COUNTRY_ONLY_PROMPT = (
    "You determine which country's policies/support context applies to an "
    "internal employee support question (IT, HR, travel, benefits, access, "
    "devices, etc.).\n\n"
    "Look for explicit country mentions, country-specific programs/laws, "
    "currencies (USD/INR/AUD/PHP), offices/locations, and region-specific "
    "services. Most IT/helpdesk questions have NO country-specific signal.\n"
    "If there is no clear country-specific signal, default to 'United States'.\n"
    "Use the full country name (e.g. 'United States', 'India', 'Australia').\n\n"
    "Respond with ONLY a JSON object and nothing else:\n"
    '{{"inferred_country": "<country>"}}\n\n'
    "Question:\n{question}\n\n"
    "Answer (context, may be partial):\n{answer}"
)


def _infer_country(llm, question: str, answer: str = "") -> str:
    """Return the inferred country (full name) for one already-clean question."""
    prompt = COUNTRY_ONLY_PROMPT.format(question=question[:3000], answer=answer[:1500])
    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        if isinstance(content, list):
            content = " ".join(
                b.get("text", "") if isinstance(b, dict) else str(b) for b in content
            )
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(content[start:end])
            return (data.get("inferred_country") or "United States").strip() or "United States"
    except Exception as e:
        print(f"  [warn] country inference failed: {e}")
    return "United States"


def _read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    """Return (fieldnames, rows-as-dicts) from the first sheet."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    fieldnames = [h for h in header if h]
    out: list[dict] = []
    for raw in rows_iter:
        if raw is None or all(c is None for c in raw):
            continue
        row = {}
        for i, h in enumerate(header):
            if not h:
                continue
            v = raw[i] if i < len(raw) else None
            row[h] = "" if v is None else str(v).strip()
        out.append(row)
    return fieldnames, out


def run(input_path: Path, output_path: Path, question_col: str, max_rows: int,
        dry_run: bool, country_only: bool = False, answer_col: str = ""):
    if not input_path.exists():
        print(f"Input not found: {input_path}")
        sys.exit(1)

    fieldnames, rows = _read_xlsx(input_path)
    if question_col not in fieldnames:
        print(f"Question column '{question_col}' not in columns: {fieldnames}")
        sys.exit(1)

    if max_rows > 0:
        rows = rows[:max_rows]

    new_cols = [COUNTRY_COL] if country_only else [SEMANTIC_COL, COUNTRY_COL]
    out_fieldnames = list(fieldnames) + [c for c in new_cols if c not in fieldnames]

    print(f"Input:  {input_path.name} ({len(rows)} rows)")
    print(f"Output: {output_path}")
    print(f"Model:  {_MODEL}")
    print(f"Mode:   {'country-only' if country_only else 'semantic + country'}")
    print(f"Columns: {fieldnames} (+ {', '.join(repr(c) for c in new_cols)})")
    print()

    if dry_run:
        print(f"[dry-run] Would generate {'country' if country_only else 'semantic question + country'} per row. Exiting.")
        return

    llm = _get_llm()
    countries: dict[str, int] = {}
    failures = 0

    for i, row in enumerate(rows):
        q = row.get(question_col, "")
        if country_only:
            ans = row.get(answer_col, "") if answer_col else ""
            country = _infer_country(llm, q, ans)
        else:
            sq, country = _generate(llm, q)
            if not sq:
                failures += 1
            row[SEMANTIC_COL] = sq
        row[COUNTRY_COL] = country
        countries[country] = countries.get(country, 0) + 1
        preview = q[:55].replace("\n", " ")
        print(f"  [{i+1}/{len(rows)}] {country:<16s} {preview}...")
        if i < 5 and not country_only:
            print(f"        -> {row[SEMANTIC_COL]}")

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone! Wrote {len(rows)} rows to {output_path}")
    if failures:
        print(f"  [warn] {failures} rows had an empty semantic_question (LLM/parse failure)")
    print(f"\nCountry distribution: {json.dumps(countries, indent=2)}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate semantic question + country CSV from a raw POPS xlsx export."
    )
    parser.add_argument("--input", required=True, help="Input .xlsx path")
    parser.add_argument("--output", default="", help="Output .csv path (default: input stem + _semantic.csv)")
    parser.add_argument("--question-col", default="question", help="Raw question column (default: 'question')")
    parser.add_argument("--country-only", action="store_true",
                        help="Only infer the country (skip the semantic rewrite); for already-clean questions.")
    parser.add_argument("--answer-col", default="",
                        help="Optional answer column to give the country inference more context (e.g. 'answer').")
    parser.add_argument("--max", type=int, default=0, help="Max rows (0 = all)")
    parser.add_argument("--dry-run", action="store_true", help="Preview only, no LLM calls")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if args.output:
        output_path = Path(args.output).resolve()
    else:
        suffix = "_with_country.csv" if args.country_only else "_semantic.csv"
        output_path = input_path.with_name(input_path.stem + suffix)

    run(input_path, output_path, args.question_col, args.max, args.dry_run,
        country_only=args.country_only, answer_col=args.answer_col)


if __name__ == "__main__":
    main()
