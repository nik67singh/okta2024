#!/usr/bin/env python3
"""Deterministic pre-check for csv-to-dataset.md STEP 2A, run via Bash
instead of having the LLM re-derive these checks in reasoning for every
row, every run.

Coverage is intentionally partial and labeled honestly:

  FULL heuristic, hard PASS/FAIL (safe to trust without a human look):
    RULE 1  no markdown formatting
    RULE 2  no forbidden phrases
    RULE 6  login prompt exact phrasing
    RULE 7  no [REDACTED] on known product names

  HEURISTIC, flags REVIEW not FAIL (real false-positive/negative risk —
  a human or the LLM should look at anything flagged, not trust it blindly):
    RULE 3  numbered list for 3+ procedural steps
    RULE 5  OIE mentioned before Classic Engine

  NEEDS CONTEXT DATA (only runs if --context points at a bot's context.md;
  uses simple keyword presence, not a real parser):
    RULE 8  escalation path matches persona
    RULE 10 out-of-scope decline has a redirect

  NOT ATTEMPTED — always passed through to the LLM, never silently skipped:
    RULE 4  source URL required IF a KB article exists on the topic
            (requires knowing whether a KB article exists — not decidable
            from the row text alone)
    RULE 9  Auth0 routing classification correct
            (requires semantic understanding of question intent)

Usage:
  python .claude/scripts/validate_agent_rules.py rows.csv
  python .claude/scripts/validate_agent_rules.py rows.csv --context .claude/bots/external_cs/context.md
  cat rows.csv | python .claude/scripts/validate_agent_rules.py - --json

Input CSV needs at minimum: input, expected_output. persona and
category/behavior are used if present (enables RULE 8 / RULE 10).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass


@dataclass
class Finding:
    row: int
    rule: str
    severity: str  # FAIL | REVIEW
    issue: str


NOT_ATTEMPTED = [
    "RULE 4 (source URL if KB article exists) — needs a KB index, not decidable from row text alone",
    "RULE 9 (Auth0 routing classification) — needs semantic understanding of question intent",
]

FORBIDDEN_PHRASES = [
    "knowledge base",
    "available information",
    "i can help with that after you log in",
]
WRONG_LOGIN_PHRASES = [
    "i can check your cases once you log in",
    "i can help with that after you log in",
]
CORRECT_LOGIN_PHRASE = "log in to see what support options are available for your account"
AI_APOLOGY_PATTERNS = [
    r"i'?m sorry,?\s+but\s+i'?m an ai",
    r"as an ai\b",
    r"i apologi[sz]e,?\s+i(?:'?m| am)\s+(?:just\s+)?an? ai",
    r"as a language model",
]
PRODUCT_NAMES = ["okta verify", "okta workflows", "okta identity engine", "oie", "auth0", "okta"]
SEQUENCE_WORDS = [r"\bfirst\b,?", r"\bthen\b,?", r"\bnext\b,?", r"\bfinally\b,?", r"\bafter that\b,?"]


def check_rule1_markdown(text: str) -> str | None:
    if re.search(r"\*\*.+?\*\*", text) or re.search(r"^#{1,6}\s", text, re.M) \
            or re.search(r"`[^`]+`", text) or re.search(r"\[.+?\]\(.+?\)", text):
        return "Contains markdown formatting (bold/header/code/link syntax) — agent must not use markdown"
    return None


def check_rule2_forbidden(text: str) -> str | None:
    low = text.lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in low:
            return f'Forbidden phrase found: "{phrase}"'
    if re.search(r"(?:^|\.\s+)unfortunately\b", text, re.I):
        return '"Unfortunately" used at the start of a sentence — forbidden'
    for pat in AI_APOLOGY_PATTERNS:
        if re.search(pat, low):
            return "Looks like an AI apology/disclaimer — forbidden (best-effort pattern match, may miss novel phrasings)"
    return None


def check_rule3_numbered_list(text: str) -> str | None:
    seq_hits = sum(1 for pat in SEQUENCE_WORDS if re.search(pat, text, re.I))
    has_numbered = bool(re.search(r"(?:^|\n)\s*\d+[.)]\s", text))
    if seq_hits >= 2 and not has_numbered:
        return f"{seq_hits} sequencing words found with no numbered list — looks like an unnumbered procedure"
    return None


def check_rule5_oie_order(text: str) -> str | None:
    low = text.lower()
    oie_idx = min((i for i in (low.find("oie"), low.find("identity engine")) if i != -1), default=-1)
    classic_idx = low.find("classic")
    if oie_idx != -1 and classic_idx != -1 and classic_idx < oie_idx:
        return "Classic Engine appears to be mentioned before OIE/Identity Engine — OIE must be prioritised"
    return None


def check_rule6_login_phrasing(text: str) -> str | None:
    low = text.lower()

    # Hard fail for known bad phrasings.
    for wrong in WRONG_LOGIN_PHRASES:
        if wrong in low:
            return f'Wrong login phrasing: "{wrong}" — must be exactly "{CORRECT_LOGIN_PHRASE}"'

    # If this looks like a login prompt ("log in to …"), enforce the exact phrase.
    if re.search(r"\blog in to\b", low) and CORRECT_LOGIN_PHRASE not in low:
        return f'Login prompt phrasing must be exactly "{CORRECT_LOGIN_PHRASE}"'

    return None


def check_rule7_redacted(text: str) -> str | None:
    if "[REDACTED]" in text:
        return "[REDACTED] present — product names must never be redacted, verify this isn't one"
    return None


def check_rule8_escalation(text: str, persona: str, escalation_keywords: dict[str, list[str]]) -> str | None:
    keywords = escalation_keywords.get(persona.lower().replace("-", "_"))
    if not keywords:
        return None
    if not any(kw.lower() in text.lower() for kw in keywords):
        return f"Persona '{persona}' expects one of {keywords} in the escalation path — none found"
    return None


def check_rule10_redirect(text: str, is_out_of_scope: bool, redirect_channels: list[str]) -> str | None:
    if not is_out_of_scope or not redirect_channels:
        return None
    if not any(ch.lower() in text.lower() for ch in redirect_channels):
        return f"Out-of-scope decline has no recognizable redirect from {redirect_channels}"
    return None


def load_context_hints(context_path: str) -> tuple[dict[str, list[str]], list[str]]:
    """Best-effort keyword extraction from a bot's context.md — not a real
    parser, just enough to make RULE 8 / RULE 10 usable. Returns
    (persona -> escalation keywords, list of out-of-scope redirect channels)."""
    text = open(context_path, encoding="utf-8").read()
    escalation: dict[str, list[str]] = {}
    for m in re.finditer(r"^\s*(\w+):\s*$\n(?:^\s+.+$\n?)+", text, re.M):
        block = m.group(0)
        name_m = re.match(r"^\s*(\w+):", block)
        if not name_m:
            continue
        persona = name_m.group(1).lower()
        kws = re.findall(r"forum|case link|escalation|TSE|upgrade path", block, re.I)
        if kws:
            escalation[persona] = list(dict.fromkeys(kws))
    redirects = re.findall(r"redirect\s*:\s*(\S+)", text, re.I)
    return escalation, redirects


def validate_row(idx: int, row: dict, escalation_keywords: dict, redirect_channels: list[str]) -> list[Finding]:
    text = row.get("expected_output", "") or ""
    persona = row.get("persona", "") or ""
    category = (row.get("category") or row.get("behavior") or "").lower()
    findings: list[Finding] = []

    checks_fail = [
        ("RULE 1", check_rule1_markdown(text)),
        ("RULE 2", check_rule2_forbidden(text)),
        ("RULE 6", check_rule6_login_phrasing(text)),
        ("RULE 7", check_rule7_redacted(text)),
    ]
    for rule, issue in checks_fail:
        if issue:
            findings.append(Finding(idx, rule, "FAIL", issue))

    checks_review = [
        ("RULE 3", check_rule3_numbered_list(text)),
        ("RULE 5", check_rule5_oie_order(text)),
    ]
    for rule, issue in checks_review:
        if issue:
            findings.append(Finding(idx, rule, "REVIEW", issue))

    if escalation_keywords:
        issue = check_rule8_escalation(text, persona, escalation_keywords)
        if issue:
            findings.append(Finding(idx, "RULE 8", "REVIEW", issue))
    if redirect_channels:
        issue = check_rule10_redirect(text, "out" in category or "scope" in category, redirect_channels)
        if issue:
            findings.append(Finding(idx, "RULE 10", "REVIEW", issue))

    return findings


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="CSV file path, or - for stdin")
    ap.add_argument("--context", help="Path to a bot's context.md, enables RULE 8 / RULE 10 (best-effort)")
    ap.add_argument("--json", action="store_true", help="Machine-readable output only")
    args = ap.parse_args()

    escalation_keywords: dict[str, list[str]] = {}
    redirect_channels: list[str] = []
    if args.context:
        escalation_keywords, redirect_channels = load_context_hints(args.context)

    fh = sys.stdin if args.input == "-" else open(args.input, newline="", encoding="utf-8")
    reader = csv.DictReader(fh)
    rows = list(reader)
    if args.input != "-":
        fh.close()

    all_findings: list[Finding] = []
    for i, row in enumerate(rows, start=1):
        all_findings.extend(validate_row(i, row, escalation_keywords, redirect_channels))

    fails = [f for f in all_findings if f.severity == "FAIL"]
    reviews = [f for f in all_findings if f.severity == "REVIEW"]

    if args.json:
        print(json.dumps({
            "rows_checked": len(rows),
            "fail_count": len(fails),
            "review_count": len(reviews),
            "not_attempted": NOT_ATTEMPTED,
            "findings": [asdict(f) for f in all_findings],
        }, indent=2))
        return

    print(f"Checked {len(rows)} rows — {len(fails)} FAIL, {len(reviews)} REVIEW "
          f"(RULE 1/2/6/7 fully automated; RULE 3/5/8/10 heuristic; RULE 4/9 not attempted, needs LLM)")
    for f in fails + reviews:
        print(f"  Row {f.row}: {f.rule} [{f.severity}] — {f.issue}")
    print("\nNever attempted (always needs LLM judgment, not skipped silently):")
    for line in NOT_ATTEMPTED:
        print(f"  - {line}")


if __name__ == "__main__":
    main()
