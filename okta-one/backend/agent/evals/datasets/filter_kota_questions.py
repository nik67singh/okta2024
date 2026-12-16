"""
Quality-filter raw Kota Q&A turns down to standalone, on-domain questions.

The raw export (`Kota - Q_A (1).xlsx`) is individual user *turns* from multi-turn
Slack threads, so many "questions" are follow-ups ("ok what next", "yes im on
vpn"), bare fragments ("macbook"), chatter, or belong to other assistants
(HR/benefits/401k/expense). This script asks a Bedrock Claude model to KEEP only
messages that are:

  1. self-contained — answerable without prior conversation context,
  2. clear/unambiguous — a real question or request (not chatter/ack/greeting),
  3. in Kota's IT/BT helpdesk scope (devices, access, accounts, software,
     network, security, SaaS tools) — drop HR/benefits/payroll/expense/equity.

Original wording is preserved (no rewriting). Messages are classified in small
BATCHES (one LLM call per batch) run CONCURRENTLY via a thread pool, so ~5k rows
finish in a few minutes. Exact duplicates are collapsed first to save calls.

Output xlsx: sheet `Kept` (first/active → feeds cluster_sample_kota) and
`All_Classified` (full audit: every row + keep + reason).

Prereqs: AWS_PROFILE=okta-bt-genai-infra-dev + `aws sso login` (Bedrock).

Usage:
    python -m evals.datasets.filter_kota_questions --input "/Users/.../Kota - Q_A (1).xlsx" --max 60
    python -m evals.datasets.filter_kota_questions --input "/Users/.../Kota - Q_A (1).xlsx"
"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)
if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

import boto3
import openpyxl
from langchain_aws import ChatBedrockConverse

QUESTION_COL = "question"
ANSWER_COL = "answer"
REASON_COL = "filter_reason"

_MODEL = os.getenv("EVAL_FILTER_MODEL", "us.anthropic.claude-haiku-4-5-20251001-v1:0")

_VALID_REASONS = {"ok", "followup", "ambiguous", "chatter", "out_of_scope"}

SYSTEM_PROMPT = (
    "You screen user messages sent to Kota — Okta's internal IT / BT helpdesk "
    "assistant — to build a clean evaluation set of real, standalone questions.\n\n"
    "For each message, set keep=true ONLY IF ALL of these hold:\n"
    "  1. SELF-CONTAINED: it can be answered on its own, with no prior "
    "conversation. Reject follow-ups that reference earlier context — e.g. "
    "\"ok what are the steps\", \"yes im connected to the vpn\", \"it still "
    "doesn't work\", \"what about the second one\".\n"
    "  2. CLEAR: it's an actual question or support request, not a bare fragment "
    "(\"macbook\", \"its not appearing\"), greeting, thanks, or acknowledgement.\n"
    "  3. IN SCOPE for IT/BT helpdesk: devices/laptops, access & accounts, "
    "passwords/MFA, software & SaaS tools, network/VPN, security, provisioning. "
    "Reject things that belong to HR/People or Finance assistants: benefits, "
    "401k, payroll, expenses/reimbursement, equity/RSU, leave/PTO policy.\n\n"
    "Otherwise keep=false. Assign exactly one reason:\n"
    "  ok          — kept (passes all three)\n"
    "  followup    — depends on earlier conversation\n"
    "  ambiguous   — too vague/fragmentary to answer\n"
    "  chatter     — greeting/thanks/ack/non-question\n"
    "  out_of_scope— HR/benefits/finance/expense/equity, not IT/BT\n\n"
    "A short bot-answer snippet is given only as context (e.g. if the bot had to "
    "ask for clarification, the message was probably ambiguous). Judge the "
    "message itself.\n\n"
    "Respond with ONLY a JSON object mapping each number to its verdict, for ALL "
    "items, nothing else:\n"
    '{"1": {"keep": true, "reason": "ok"}, "2": {"keep": false, "reason": "followup"}}'
)


def _get_llm() -> ChatBedrockConverse:
    client = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "us-west-2"))
    return ChatBedrockConverse(client=client, model=_MODEL, temperature=0.0, max_tokens=1500)


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def _read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(it)]
    fields = [h for h in header if h]
    out = []
    for raw in it:
        if raw is None or all(c is None for c in raw):
            continue
        row = {}
        for i, h in enumerate(header):
            if not h:
                continue
            v = raw[i] if i < len(raw) else None
            row[h] = "" if v is None else str(v).strip()
        out.append(row)
    return fields, out


def _build_prompt(batch: list[dict]) -> str:
    lines = []
    for i, r in enumerate(batch, 1):
        q = (r.get(QUESTION_COL) or "").replace("\n", " ")[:500]
        a = (r.get(ANSWER_COL) or "").replace("\n", " ")[:150]
        lines.append(f"{i}. MESSAGE: {q}\n   (bot answer snippet: {a})")
    return f"{SYSTEM_PROMPT}\n\nItems ({len(batch)}):\n" + "\n".join(lines)


def _parse(content, n: int) -> dict[int, dict] | None:
    if isinstance(content, list):
        content = " ".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    start, end = content.find("{"), content.rfind("}") + 1
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(content[start:end])
    except json.JSONDecodeError:
        return None
    verdicts = {}
    for k, v in data.items():
        try:
            idx = int(k)
        except (ValueError, TypeError):
            continue
        if isinstance(v, dict):
            keep = bool(v.get("keep"))
            reason = str(v.get("reason", "")).strip().lower()
            verdicts[idx] = {"keep": keep, "reason": reason if reason in _VALID_REASONS else ("ok" if keep else "ambiguous")}
    if len(verdicts) < n:  # incomplete → treat as failure (caller retries/defaults)
        return None
    return verdicts


def _classify_batch(llm, batch: list[dict]) -> list[dict]:
    """Return per-item {keep, reason}; retries once, then defaults to keep (audited)."""
    for attempt in range(2):
        try:
            resp = llm.invoke(_build_prompt(batch))
            verdicts = _parse(resp.content if hasattr(resp, "content") else str(resp), len(batch))
            if verdicts is not None:
                return [verdicts.get(i + 1, {"keep": True, "reason": "ok"}) for i in range(len(batch))]
        except Exception as e:
            print(f"  [warn] batch failed (attempt {attempt+1}): {e}", flush=True)
    # Persistent failure: keep them (don't silently lose data) but flag for audit.
    return [{"keep": True, "reason": "unfiltered"} for _ in batch]


def run(input_path: Path, output_path: Path, batch_size: int, concurrency: int, max_rows: int):
    if not input_path.exists():
        print(f"Input not found: {input_path}"); sys.exit(1)

    fields, rows = _read_xlsx(input_path)
    if QUESTION_COL not in fields:
        print(f"'{QUESTION_COL}' not in columns: {fields}"); sys.exit(1)
    rows = [r for r in rows if (r.get(QUESTION_COL) or "").strip()]

    # Exact-dedup first (saves LLM calls); keep first occurrence.
    seen, deduped = set(), []
    for r in rows:
        key = _norm_text(r[QUESTION_COL])
        if key not in seen:
            seen.add(key); deduped.append(r)
    print(f"Rows with question: {len(rows)} | after exact-dedup: {len(deduped)}", flush=True)
    if max_rows > 0:
        deduped = deduped[:max_rows]

    batches = [deduped[i:i + batch_size] for i in range(0, len(deduped), batch_size)]
    print(f"Classifying {len(deduped)} messages in {len(batches)} batches "
          f"(size {batch_size}, concurrency {concurrency})...", flush=True)

    llm = _get_llm()
    done = 0
    results: list[list[dict]] = [None] * len(batches)  # type: ignore

    def _work(bi):
        nonlocal done
        out = _classify_batch(llm, batches[bi])
        done += 1
        if done % 20 == 0 or done == len(batches):
            print(f"  {done}/{len(batches)} batches", flush=True)
        return bi, out

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for bi, out in ex.map(_work, range(len(batches))):
            results[bi] = out

    # Stitch verdicts back onto rows.
    classified: list[dict] = []
    for batch, verdicts in zip(batches, results):
        for r, v in zip(batch, verdicts):
            rr = dict(r)
            rr[REASON_COL] = v["reason"]
            rr["_keep"] = v["keep"]
            classified.append(rr)

    kept = [r for r in classified if r["_keep"]]
    from collections import Counter
    reasons = Counter(r[REASON_COL] for r in classified)
    print(f"\nKept {len(kept)} / {len(classified)} "
          f"({100*len(kept)/max(1,len(classified)):.1f}%)", flush=True)
    print("Reason breakdown:", dict(reasons.most_common()), flush=True)

    _write(output_path, fields, kept, classified)
    print(f"\nDone! Wrote {len(kept)} kept rows (+ full audit) to {output_path}", flush=True)


def _write(output_path: Path, fields: list[str], kept: list[dict], classified: list[dict]):
    out_cols = list(fields) + [REASON_COL]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Kept"
    ws.append(out_cols)
    for r in kept:
        ws.append([r.get(c, "") for c in out_cols])

    ws2 = wb.create_sheet("All_Classified")
    audit_cols = list(fields) + [REASON_COL, "keep"]
    ws2.append(audit_cols)
    for r in classified:
        ws2.append([r.get(c, "") for c in fields] + [r.get(REASON_COL, ""), bool(r.get("_keep"))])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def main():
    p = argparse.ArgumentParser(description="LLM keep/drop filter for raw Kota questions.")
    p.add_argument("--input", required=True, help="Input .xlsx path (raw Kota Q&A export)")
    p.add_argument("--output", default="", help="Output .xlsx (default: docs/Kota_Filtered.xlsx)")
    p.add_argument("--batch-size", type=int, default=15, help="Messages per LLM call")
    p.add_argument("--concurrency", type=int, default=8, help="Concurrent batches")
    p.add_argument("--max", type=int, default=0, help="Max messages (0 = all; for sampling)")
    args = p.parse_args()

    input_path = Path(args.input).resolve()
    output_path = (Path(args.output).resolve() if args.output
                   else _agent_dir / "docs" / "Kota_Filtered.xlsx")
    run(input_path, output_path, args.batch_size, args.concurrency, args.max)


if __name__ == "__main__":
    main()
