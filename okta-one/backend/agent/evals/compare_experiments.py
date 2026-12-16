"""RCA tooling for LangSmith eval experiments.

Two modes:
  Comparison  – compare a new experiment against a baseline, surfacing regressions.
  Single      – audit one experiment standalone, surfacing low-scoring examples.

Usage (from repo root with .env loaded):

  # Comparison mode (--baseline required)
  python -m evals.compare_experiments \\
      --new  <id-or-name> \\
      --baseline <id-or-name>

  # Single-experiment mode (omit --baseline)
  python -m evals.compare_experiments --new <id-or-name>

Optional flags:
    --metric correctness        evaluator key  (default: correctness)
    --fail-threshold 0.8        score below which an example is "failing" in single mode (default: 0.8)
    --drop-threshold 0.1        min delta to call a regression in comparison mode (default: 0.1)
    --output rca.md             output path (default: auto-named under evals/RCA/)
    --top-n 20                  max examples shown per section (default: 15)
"""
import argparse
import os
import re
import sys
import textwrap
from collections import Counter
from datetime import datetime
from typing import Optional
from uuid import UUID

try:
    import dotenv
    dotenv.load_dotenv()
except ImportError:
    pass

from evals.langsmith_client import get_client

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EVALUATORS = [
    "correctness",
    "hallucination",
    "relevance",
    "specificity",
    "semantic_similarity",
    "format_compliance",
    "fallback_quality",
    "answer_grounding",
]

_HEDGING_PHRASES = [
    "can't confirm",
    "cannot confirm",
    "i'm not certain",
    "not something i can",
    "please verify",
    "would need to verify",
    "unable to confirm",
    "check with",
    "i cannot determine",
    "worth confirming",
]

_NEGATIVE_OPENERS = re.compile(
    r"^\s*(unfortunately,?\s*)?(headphones?|earphones?|[\w\s]+)"
    r"\s+(are|is)\s+(not\s+)?(reimbursable|eligible|covered|allowed)",
    re.IGNORECASE,
)
_POSITIVE_OPENERS = re.compile(
    r"^\s*(yes|you can|it (is|can be)|[\w\s]+ (can|are|is) (reimbursable|eligible|covered))",
    re.IGNORECASE,
)

_AMOUNT_RE = re.compile(r"\$[\d,]+|\b\d[\d,]*\s*(?:usd|inr|gbp|eur)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------


def _extract_answer(outputs: dict) -> str:
    """Pull the final text answer from a run's outputs dict."""
    if not outputs:
        return ""
    if "final_answer" in outputs:
        return outputs["final_answer"] or ""
    # routing-eval format
    if "agent_answer" in outputs:
        return outputs["agent_answer"] or ""
    # Legacy pipeline format
    try:
        results = outputs["_node_outputs"]["collect_result"]["parallel_skill_results"]
        return results[0].get("result", "") or ""
    except (KeyError, IndexError, TypeError):
        pass
    return str(outputs)


def _extract_question(inputs: dict) -> str:
    messages = inputs.get("messages", [])
    if messages:
        return messages[0].get("content", "")
    # routing-eval format
    return inputs.get("question") or ""


def _get_feedback_score(feedback_map: dict, key: str) -> Optional[float]:
    fb = feedback_map.get(key)
    if fb is None:
        return None
    return fb.score


def _get_output_score(outputs: dict, key: str) -> Optional[float]:
    """Score written into run outputs as ``<key>_score`` (routing-eval runs have no LangSmith feedback)."""
    val = (outputs or {}).get(f"{key}_score")
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _resolve_score(fb_map: dict, outputs: dict, key: str) -> Optional[float]:
    """LangSmith feedback wins; fall back to the score in the run outputs."""
    score = _get_feedback_score(fb_map, key)
    return score if score is not None else _get_output_score(outputs, key)


def _resolve_comments(fb_map: dict, outputs: dict) -> dict:
    """Judge comments from feedback, plus ``<key>_reason`` from run outputs for keys without feedback."""
    comments = {k: (fb_map[k].comment or "") for k in fb_map}
    for key in EVALUATORS:
        if not comments.get(key):
            reason = (outputs or {}).get(f"{key}_reason")
            if reason:
                comments[key] = str(reason)
    return comments


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


def _resolve_project(client, id_or_name: str):
    """Return a project object by UUID or name. Exits on failure."""
    # Try as UUID first
    try:
        UUID(id_or_name)
        return client.read_project(project_id=id_or_name)
    except (ValueError, Exception):
        pass

    # Fall back to name search
    for p in client.list_projects():
        if p.name == id_or_name:
            return p

    print(f"ERROR: experiment '{id_or_name}' not found.", file=sys.stderr)
    recent = sorted(
        client.list_projects(),
        key=lambda x: x.start_time or datetime.min,
        reverse=True,
    )[:10]
    print("Recent experiments:", file=sys.stderr)
    for p in recent:
        print(f"  {p.id}  {p.name}", file=sys.stderr)
    sys.exit(1)


def fetch_experiment_runs(client, id_or_name: str) -> list[dict]:
    """Return a list of dicts, one per root run, with feedback scores attached."""
    project = _resolve_project(client, id_or_name)
    print(f"  Fetching runs for '{project.name}' ({project.id})...")

    runs = list(client.list_runs(project_id=project.id, is_root=True))
    print(f"  {len(runs)} runs fetched.")

    if not runs:
        return []

    # Batch-fetch feedback in chunks to avoid 414 URI Too Long
    _CHUNK = 20
    run_ids = [str(r.id) for r in runs]
    feedback_by_run: dict[str, dict] = {}
    for i in range(0, len(run_ids), _CHUNK):
        chunk = run_ids[i : i + _CHUNK]
        for fb in client.list_feedback(run_ids=chunk):
            rid = str(fb.run_id)
            if rid not in feedback_by_run:
                feedback_by_run[rid] = {}
            feedback_by_run[rid][fb.key] = fb

    results = []
    for run in runs:
        rid = str(run.id)
        fb_map = feedback_by_run.get(rid, {})
        results.append(
            {
                "run_id": rid,
                "example_id": str(run.reference_example_id) if run.reference_example_id else None,
                "question": _extract_question(run.inputs or {}),
                "answer": _extract_answer(run.outputs or {}),
                "scores": {k: _resolve_score(fb_map, run.outputs or {}, k) for k in EVALUATORS},
                "feedback_comments": _resolve_comments(fb_map, run.outputs or {}),
                "inputs": run.inputs or {},
                "outputs": run.outputs or {},
                "error": run.error,
            }
        )
    return results


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def compare_runs(
    new_runs: list[dict],
    baseline_runs: list[dict],
    metric: str,
    drop_threshold: float,
) -> tuple[list[dict], list[dict], list[dict]]:
    """
    Match runs by reference_example_id, then split into:
      dropped   – new score < baseline score - threshold
      improved  – new score > baseline score + threshold
      unchanged – everything else
    """
    baseline_by_example = {r["example_id"]: r for r in baseline_runs if r["example_id"]}
    new_by_example = {r["example_id"]: r for r in new_runs if r["example_id"]}

    common = set(baseline_by_example) & set(new_by_example)
    print(f"  Matched {len(common)} examples by reference_example_id.")

    dropped, improved, unchanged = [], [], []
    for eid in common:
        new_r = new_by_example[eid]
        base_r = baseline_by_example[eid]
        new_score = new_r["scores"].get(metric)
        base_score = base_r["scores"].get(metric)
        if new_score is None or base_score is None:
            continue
        delta = new_score - base_score
        entry = {
            "example_id": eid,
            "question": new_r["question"],
            "new_score": new_score,
            "baseline_score": base_score,
            "delta": delta,
            "new_answer": new_r["answer"],
            "baseline_answer": base_r["answer"],
            "new_run_id": new_r["run_id"],
            "baseline_run_id": base_r["run_id"],
            "new_scores": new_r["scores"],
            "baseline_scores": base_r["scores"],
            "new_feedback_comments": new_r["feedback_comments"],
        }
        if delta < -drop_threshold:
            dropped.append(entry)
        elif delta > drop_threshold:
            improved.append(entry)
        else:
            unchanged.append(entry)

    dropped.sort(key=lambda x: x["delta"])
    return dropped, improved, unchanged


# ---------------------------------------------------------------------------
# Pattern detection
# ---------------------------------------------------------------------------


def _detect_patterns(entry: dict) -> list[str]:
    """Return list of pattern tags for a single dropped example."""
    new_ans = entry["new_answer"].lower()
    base_ans = entry["baseline_answer"].lower()
    patterns = []

    # ANSWER_INVERSION: new opens negatively when baseline opens positively
    new_first_sent = new_ans[:250]
    base_first_sent = base_ans[:250]
    if _NEGATIVE_OPENERS.search(new_first_sent) and _POSITIVE_OPENERS.search(base_first_sent):
        patterns.append("ANSWER_INVERSION")

    # MISSING_AMOUNTS: baseline has dollar/currency figures that new omits
    base_amounts = set(_AMOUNT_RE.findall(base_ans))
    new_amounts = set(_AMOUNT_RE.findall(new_ans))
    if base_amounts and not base_amounts.issubset(new_amounts):
        missing = base_amounts - new_amounts
        if len(missing) >= 1:
            patterns.append("MISSING_AMOUNTS")

    # MISSING_COUNTRY_CONTEXT: baseline is country-specific, new is generic
    country_markers = ["india", " inr ", "₹", "india-based", "india-specific", "in india"]
    if any(m in base_ans for m in country_markers) and not any(m in new_ans for m in country_markers):
        patterns.append("MISSING_COUNTRY_CONTEXT")

    # HEDGING: new uses uncertainty language
    if any(phrase in new_ans for phrase in _HEDGING_PHRASES):
        patterns.append("HEDGING")

    # VERBOSE_PREAMBLE: new adds content not found in baseline (possible hallucination)
    new_words = set(new_ans.split())
    base_words = set(base_ans.split())
    unique_to_new = new_words - base_words
    if len(unique_to_new) > 40 and len(new_ans) > len(base_ans) * 1.4:
        patterns.append("ADDED_CONTENT")

    return patterns or ["OTHER"]


def classify_patterns(dropped: list[dict]) -> dict[str, list[dict]]:
    pattern_map: dict[str, list[dict]] = {}
    for entry in dropped:
        tags = _detect_patterns(entry)
        entry["patterns"] = tags
        for tag in tags:
            pattern_map.setdefault(tag, []).append(entry)
    return pattern_map


# ---------------------------------------------------------------------------
# Metric stats helpers
# ---------------------------------------------------------------------------


def _avg(scores: list[float]) -> float:
    return sum(scores) / len(scores) if scores else 0.0


def _metric_summary(runs: list[dict]) -> dict[str, float]:
    summary = {}
    for metric in EVALUATORS:
        vals = [r["scores"][metric] for r in runs if r["scores"].get(metric) is not None]
        if vals:
            summary[metric] = _avg(vals)
    return summary


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------



def _truncate(text: str, max_chars: int = 350) -> str:
    text = text.strip()
    return text if len(text) <= max_chars else text[:max_chars] + "…"


def render_report(
    new_name: str,
    baseline_name: str,
    metric: str,
    dropped: list[dict],
    improved: list[dict],
    unchanged: list[dict],
    pattern_map: dict[str, list[dict]],
    new_summary: dict[str, float],
    baseline_summary: dict[str, float],
    top_n: int,
) -> str:
    total = len(dropped) + len(improved) + len(unchanged)
    new_avg = new_summary.get(metric, 0)
    base_avg = baseline_summary.get(metric, 0)
    delta_avg = new_avg - base_avg
    sign = "+" if delta_avg >= 0 else ""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: list[str] = []

    def h(level: int, text: str):
        lines.append(f"\n{'#' * level} {text}\n")

    def p(text: str):
        lines.append(text)

    def rule():
        lines.append("\n---\n")

    # ---- Header ----
    h(1, "Experiment Comparison RCA")
    p(f"_Generated {ts}_\n")
    p(f"| | Experiment | `{metric}` avg |")
    p(f"|---|---|---|")
    p(f"| **New** | `{new_name}` | **{new_avg:.4f}** |")
    p(f"| **Baseline** | `{baseline_name}` | {base_avg:.4f} |")
    p(f"| **Delta** | | `{sign}{delta_avg:.4f}` ({sign}{delta_avg*100:.2f} pts) |")

    # ---- Example counts ----
    rule()
    h(2, "Regression Overview")
    p(f"| Bucket | Count | % of total |")
    p(f"|---|---|---|")
    p(f"| Regressed (drop > threshold) | **{len(dropped)}** | {100*len(dropped)/max(total,1):.1f}% |")
    p(f"| Improved | {len(improved)} | {100*len(improved)/max(total,1):.1f}% |")
    p(f"| Unchanged | {unchanged.__len__()} | {100*len(unchanged)/max(total,1):.1f}% |")
    p(f"| Total compared | {total} | — |")

    # ---- All-metric comparison table ----
    rule()
    h(2, "All-Metric Comparison")
    p(f"| Metric | Baseline | New | Delta |")
    p(f"|---|---|---|---|")
    all_metrics = sorted(set(list(new_summary) + list(baseline_summary)))
    for m in all_metrics:
        n = new_summary.get(m)
        b = baseline_summary.get(m)
        if n is None or b is None:
            continue
        d = n - b
        sign_d = "+" if d >= 0 else ""
        flag = " ⚠️" if d < -0.02 else (" ✅" if d > 0.02 else "")
        p(f"| {m} | {b:.4f} | {n:.4f} | `{sign_d}{d:.4f}`{flag} |")

    # ---- Score distribution (filled in by caller via regex substitution) ----
    rule()
    h(2, f"`{metric}` Score Distribution")
    p("__SCORE_DISTRIBUTION_TABLE__")

    # ---- Failure patterns ----
    rule()
    h(2, "Failure Pattern Breakdown")

    pattern_descriptions = {
        "ANSWER_INVERSION": (
            "New answer leads with a negative framing (not reimbursable / not eligible) "
            "when the correct answer is positive -- the policy exception is not surfaced first."
        ),
        "MISSING_AMOUNTS": "New answer omits specific dollar/currency thresholds that the baseline provides explicitly.",
        "MISSING_COUNTRY_CONTEXT": "New answer gives a generic response without the country-specific policy detail that baseline includes.",
        "HEDGING": (
            "New answer hedges (I cannot confirm, please verify) "
            "where baseline gives a definitive answer."
        ),
        "ADDED_CONTENT": (
            "New answer is significantly longer with added content not present in baseline "
            "-- possible hallucination or incorrect qualifications."
        ),
        "OTHER": "Regression does not match a named heuristic pattern -- review manually.",
    }

    p(f"| Pattern | Count | % of regressions | Description |")
    p(f"|---|---|---|---|")
    for tag, entries in sorted(pattern_map.items(), key=lambda x: -len(x[1])):
        desc = pattern_descriptions.get(tag, "—")
        p(f"| `{tag}` | {len(entries)} | {100*len(entries)/max(len(dropped),1):.0f}% | {desc} |")

    # ---- Top regressions ----
    rule()
    h(2, f"Top {min(top_n, len(dropped))} Regressions (worst first)")

    for i, entry in enumerate(dropped[:top_n]):
        q = _truncate(entry["question"], 200)
        new_ans = _truncate(entry["new_answer"], 350)
        base_ans = _truncate(entry["baseline_answer"], 350)
        tags = ", ".join(f"`{t}`" for t in entry.get("patterns", []))
        judge_comment = entry.get("new_feedback_comments", {}).get(metric, "").strip()
        p(f"\n**[{i+1}]** delta=`{entry['delta']:.2f}` | baseline=`{entry['baseline_score']:.2f}` → new=`{entry['new_score']:.2f}` | {tags}")
        p(f"\n> **Q:** {q}")
        if judge_comment:
            p(f"\n> **Judge:** _{judge_comment}_")
        p(f"\n<details><summary>Baseline answer</summary>\n\n{base_ans}\n\n</details>")
        p(f"\n<details><summary>New answer</summary>\n\n{new_ans}\n\n</details>")

    # ---- Pattern deep-dives ----
    rule()
    h(2, "Pattern Deep-Dives")

    for tag, entries in sorted(pattern_map.items(), key=lambda x: -len(x[1])):
        if tag == "OTHER":
            continue
        h(3, f"`{tag}` — {len(entries)} examples")
        desc = pattern_descriptions.get(tag, "")
        if desc:
            p(f"_{desc}_\n")
        for entry in entries[:5]:
            q = _truncate(entry["question"], 180)
            new_ans = _truncate(entry["new_answer"], 300)
            base_ans = _truncate(entry["baseline_answer"], 300)
            judge_comment = entry.get("new_feedback_comments", {}).get(metric, "").strip()
            p(f"\n- **Q:** {q}")
            if judge_comment:
                p(f"  - **Judge:** _{judge_comment}_")
            p(f"  - **Baseline:** {base_ans}")
            p(f"  - **New:** {new_ans}")
            p(f"  - delta: `{entry['delta']:.2f}`")

    # ---- Improved examples ----
    if improved:
        rule()
        h(2, f"Improvements ({len(improved)} examples)")
        for entry in improved[:min(5, len(improved))]:
            q = _truncate(entry["question"], 180)
            p(f"- delta=`+{entry['delta']:.2f}` | {q}")

    rule()
    p(f"_Report generated by `evals/compare_experiments.py` at {ts}_")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Single-experiment pattern detection
# ---------------------------------------------------------------------------

_JUDGE_CONTRADICTION = re.compile(
    r"\bdirectly contradicts\b|\bopposite conclusion\b|\bcontradicts the reference\b"
    r"|\binverts the answer\b|\bfundamentally wrong\b|\bcritical error\b",
    re.IGNORECASE,
)
_JUDGE_FABRICATION = re.compile(
    r"\bfabricat\w+\b|\bnot supported by\b|\bunverified\b|\bno source\b"
    r"|\bnot grounded\b|\bcannot be verified\b|\bnot in the reference\b",
    re.IGNORECASE,
)
_JUDGE_OMISSION = re.compile(
    r"\bomits\b|\bomitted\b|\bmissing\b|\bdoes not mention\b|\bfails to mention\b"
    r"|\bfails to address\b|\bno mention of\b|\bneglects\b",
    re.IGNORECASE,
)
_JUDGE_URGENCY = re.compile(
    r"\bmissed the urgency\b|\bmisses the urgency\b|\bmisreads the situation\b"
    r"|\bignores the constraint\b|\bfails to acknowledge\b",
    re.IGNORECASE,
)


def _detect_single_patterns(entry: dict, metric: str) -> list[str]:
    """Pattern detection for single-experiment mode (no baseline available)."""
    ans = entry["answer"].lower()
    judge = entry["feedback_comments"].get(metric, "").lower()
    patterns = []

    if _JUDGE_CONTRADICTION.search(judge):
        patterns.append("WRONG_CONCLUSION")

    if _JUDGE_FABRICATION.search(judge):
        patterns.append("FABRICATED_SPECIFICS")

    if _JUDGE_OMISSION.search(judge):
        patterns.append("MISSING_KEY_INFO")

    if _JUDGE_URGENCY.search(judge):
        patterns.append("MISSED_CONTEXT")

    if any(phrase in ans for phrase in _HEDGING_PHRASES):
        patterns.append("HEDGING")

    return patterns or ["OTHER"]


def classify_single_patterns(failing: list[dict], metric: str) -> dict[str, list[dict]]:
    pattern_map: dict[str, list[dict]] = {}
    for entry in failing:
        tags = _detect_single_patterns(entry, metric)
        entry["patterns"] = tags
        for tag in tags:
            pattern_map.setdefault(tag, []).append(entry)
    return pattern_map


# ---------------------------------------------------------------------------
# Single-experiment report renderer
# ---------------------------------------------------------------------------

_SINGLE_PATTERN_DESCRIPTIONS = {
    "WRONG_CONCLUSION": (
        "Judge identifies the answer as directly contradicting the reference -- "
        "the core conclusion is inverted or fundamentally incorrect."
    ),
    "FABRICATED_SPECIFICS": (
        "Judge flags specific claims (numbers, thresholds, contacts) that are not "
        "grounded in retrieved sources or the reference answer."
    ),
    "MISSING_KEY_INFO": (
        "Judge notes the answer omits information the user needs to act correctly."
    ),
    "MISSED_CONTEXT": (
        "Judge says the answer ignored important situational context (urgency, "
        "constraints, or user-stated limitations)."
    ),
    "HEDGING": (
        "Answer uses uncertainty language (cannot confirm, please verify) where "
        "a definitive answer was available."
    ),
    "OTHER": "Does not match a named pattern -- review judge comment manually.",
}


def render_single_report(
    exp_name: str,
    metric: str,
    failing: list[dict],
    passing: list[dict],
    pattern_map: dict[str, list[dict]],
    summary: dict[str, float],
    fail_threshold: float,
    top_n: int,
) -> str:
    total = len(failing) + len(passing)
    avg = summary.get(metric, 0)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: list[str] = []

    def h(level: int, text: str):
        lines.append(f"\n{'#' * level} {text}\n")

    def p(text: str):
        lines.append(text)

    def rule():
        lines.append("\n---\n")

    h(1, "Single-Experiment RCA")
    p(f"_Generated {ts}_\n")
    p(f"| | |")
    p(f"|---|---|")
    p(f"| **Experiment** | `{exp_name}` |")
    p(f"| **Metric** | `{metric}` |")
    p(f"| **Average score** | **{avg:.4f}** |")
    p(f"| **Fail threshold** | `< {fail_threshold}` |")

    rule()
    h(2, "Overview")
    p(f"| Bucket | Count | % of total |")
    p(f"|---|---|---|")
    p(f"| Failing (score < {fail_threshold}) | **{len(failing)}** | {100*len(failing)/max(total,1):.1f}% |")
    p(f"| Passing | {len(passing)} | {100*len(passing)/max(total,1):.1f}% |")
    p(f"| Total | {total} | — |")

    rule()
    h(2, "All-Metric Summary")
    p(f"| Metric | Avg score |")
    p(f"|---|---|")
    for m, v in sorted(summary.items()):
        flag = " ⚠️" if v < 0.7 else (" ✅" if v >= 0.9 else "")
        p(f"| {m} | {v:.4f}{flag} |")

    rule()
    h(2, f"`{metric}` Score Distribution")
    p("__SCORE_DISTRIBUTION_TABLE__")

    rule()
    h(2, "Failure Pattern Breakdown")
    p(f"| Pattern | Count | % of failures | Description |")
    p(f"|---|---|---|---|")
    for tag, entries in sorted(pattern_map.items(), key=lambda x: -len(x[1])):
        desc = _SINGLE_PATTERN_DESCRIPTIONS.get(tag, "—")
        p(f"| `{tag}` | {len(entries)} | {100*len(entries)/max(len(failing),1):.0f}% | {desc} |")

    rule()
    h(2, f"Top {min(top_n, len(failing))} Failing Examples (worst first)")
    for i, entry in enumerate(failing[:top_n]):
        q = _truncate(entry["question"], 200)
        ans = _truncate(entry["answer"], 400)
        score = entry["scores"].get(metric)
        tags = ", ".join(f"`{t}`" for t in entry.get("patterns", []))
        judge = entry["feedback_comments"].get(metric, "").strip()
        p(f"\n**[{i+1}]** score=`{score:.2f}` | {tags}")
        p(f"\n> **Q:** {q}")
        if judge:
            p(f"\n> **Judge:** _{judge}_")
        p(f"\n<details><summary>Answer</summary>\n\n{ans}\n\n</details>")

    rule()
    h(2, "Pattern Deep-Dives")
    for tag, entries in sorted(pattern_map.items(), key=lambda x: -len(x[1])):
        if tag == "OTHER":
            continue
        h(3, f"`{tag}` — {len(entries)} examples")
        desc = _SINGLE_PATTERN_DESCRIPTIONS.get(tag, "")
        if desc:
            p(f"_{desc}_\n")
        for entry in entries[:5]:
            q = _truncate(entry["question"], 180)
            ans = _truncate(entry["answer"], 300)
            judge = entry["feedback_comments"].get(metric, "").strip()
            score = entry["scores"].get(metric)
            p(f"\n- **Q:** {q}")
            if judge:
                p(f"  - **Judge:** _{judge}_")
            p(f"  - **Answer:** {ans}")
            p(f"  - score: `{score:.2f}`")

    rule()
    p(f"_Report generated by `evals/compare_experiments.py` at {ts}_")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# All-run stat helpers (need access to original run lists)
# ---------------------------------------------------------------------------


def _score_distribution(runs: list[dict], metric: str) -> Counter:
    dist: Counter = Counter()
    for r in runs:
        s = r["scores"].get(metric)
        if s is not None:
            bucket = round(round(s * 5) / 5, 1)  # round to nearest 0.2
            dist[bucket] += 1
    return dist


def _render_distribution_table(
    new_runs: list[dict], baseline_runs: list[dict], metric: str
) -> str:
    new_dist = _score_distribution(new_runs, metric)
    base_dist = _score_distribution(baseline_runs, metric)
    all_buckets = sorted(set(list(new_dist) + list(base_dist)))
    lines = [f"| Score | Baseline | New |", f"|---|---|---|"]
    for b in all_buckets:
        lines.append(f"| {b:.1f} | {base_dist.get(b, 0)} | {new_dist.get(b, 0)} |")
    return "\n".join(lines)


def _render_single_distribution_table(runs: list[dict], metric: str) -> str:
    dist = _score_distribution(runs, metric)
    all_buckets = sorted(dist.keys())
    lines = [f"| Score | Count |", f"|---|---|"]
    for b in all_buckets:
        lines.append(f"| {b:.1f} | {dist[b]} |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _write_run_chunks(runs: list[dict], exp_id: str, output_dir: str) -> None:
    import json as _json
    import math as _math

    _RUNS_CHUNK = 10
    exp_dir = os.path.join(output_dir, exp_id)
    os.makedirs(exp_dir, exist_ok=True)
    n_chunks = _math.ceil(len(runs) / _RUNS_CHUNK)
    for i in range(n_chunks):
        chunk = runs[i * _RUNS_CHUNK : (i + 1) * _RUNS_CHUNK]
        with open(os.path.join(exp_dir, f"runs_{i+1:03d}.json"), "w") as f:
            _json.dump(chunk, f, indent=2, default=str)
    print(f"Run data written to:  {exp_dir}/ ({n_chunks} chunks)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="RCA tooling for LangSmith eval experiments.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Examples:
              # Comparison mode
              python -m evals.compare_experiments \\
                  --new  ce09e82a-49a6-4248-9146-e5031d5dbba5 \\
                  --baseline 69c35cff-3b84-4d21-bcf8-958c2042c994

              # Single-experiment mode
              python -m evals.compare_experiments \\
                  --new  ce09e82a-49a6-4248-9146-e5031d5dbba5 \\
                  --metric correctness --fail-threshold 0.8
            """
        ),
    )
    parser.add_argument("--new", required=True, metavar="ID_OR_NAME",
                        help="Experiment to analyse (new/candidate in comparison mode)")
    parser.add_argument("--baseline", default=None, metavar="ID_OR_NAME",
                        help="Reference experiment (omit for single-experiment mode)")
    parser.add_argument("--metric", default="correctness",
                        help="Evaluator key to analyse (default: correctness)")
    parser.add_argument("--drop-threshold", type=float, default=0.1,
                        help="[comparison] min delta to call a regression (default: 0.1)")
    parser.add_argument("--fail-threshold", type=float, default=0.8,
                        help="[single] score below which an example is failing (default: 0.8)")
    parser.add_argument("--output", default=None,
                        help="Output file path (default: auto-named under evals/RCA/)")
    parser.add_argument("--top-n", type=int, default=15,
                        help="Max examples shown per section (default: 15)")
    args = parser.parse_args()

    client = get_client()

    # ------------------------------------------------------------------ #
    # Resolve output directory                                            #
    # ------------------------------------------------------------------ #
    if args.output:
        output_path = args.output
        output_dir = os.path.dirname(os.path.abspath(output_path))
    else:
        output_dir = os.path.join(os.path.dirname(__file__), "RCA")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(output_dir, f"rca_{ts}.md")
    os.makedirs(output_dir, exist_ok=True)

    # ------------------------------------------------------------------ #
    # Fetch                                                               #
    # ------------------------------------------------------------------ #
    print(f"\nFetching experiment: {args.new}")
    new_runs = fetch_experiment_runs(client, args.new)
    new_proj = _resolve_project(client, args.new)

    # ------------------------------------------------------------------ #
    # Single-experiment mode                                              #
    # ------------------------------------------------------------------ #
    if args.baseline is None:
        print(f"\nSingle-experiment mode — metric: '{args.metric}', fail threshold: {args.fail_threshold}")

        failing = sorted(
            [r for r in new_runs if (r["scores"].get(args.metric) or 1.0) < args.fail_threshold],
            key=lambda r: r["scores"].get(args.metric) or 0.0,
        )
        passing = [r for r in new_runs if (r["scores"].get(args.metric) or 1.0) >= args.fail_threshold]
        print(f"  Failing: {len(failing)}  Passing: {len(passing)}")

        print("Classifying failure patterns...")
        pattern_map = classify_single_patterns(failing, args.metric)

        summary = _metric_summary(new_runs)

        report = render_single_report(
            exp_name=new_proj.name,
            metric=args.metric,
            failing=failing,
            passing=passing,
            pattern_map=pattern_map,
            summary=summary,
            fail_threshold=args.fail_threshold,
            top_n=args.top_n,
        )
        dist_table = _render_single_distribution_table(new_runs, args.metric)
        report = report.replace("__SCORE_DISTRIBUTION_TABLE__", dist_table)

        with open(output_path, "w") as f:
            f.write(report)
        print(f"\nReport written to: {output_path}")
        _write_run_chunks(new_runs, str(new_proj.id), output_dir)
        return

    # ------------------------------------------------------------------ #
    # Comparison mode                                                     #
    # ------------------------------------------------------------------ #
    print(f"\nFetching baseline experiment: {args.baseline}")
    baseline_runs = fetch_experiment_runs(client, args.baseline)
    baseline_proj = _resolve_project(client, args.baseline)

    print(f"\nComparing on metric: '{args.metric}' (drop threshold: {args.drop_threshold})")
    dropped, improved, unchanged = compare_runs(
        new_runs, baseline_runs, args.metric, args.drop_threshold
    )
    print(f"  Dropped: {len(dropped)}  Improved: {len(improved)}  Unchanged: {len(unchanged)}")

    print("Classifying failure patterns...")
    pattern_map = classify_patterns(dropped)

    new_summary = _metric_summary(new_runs)
    baseline_summary = _metric_summary(baseline_runs)

    report = render_report(
        new_name=new_proj.name,
        baseline_name=baseline_proj.name,
        metric=args.metric,
        dropped=dropped,
        improved=improved,
        unchanged=unchanged,
        pattern_map=pattern_map,
        new_summary=new_summary,
        baseline_summary=baseline_summary,
        top_n=args.top_n,
    )
    dist_table = _render_distribution_table(new_runs, baseline_runs, args.metric)
    report = report.replace("__SCORE_DISTRIBUTION_TABLE__", dist_table)

    with open(output_path, "w") as f:
        f.write(report)
    print(f"\nReport written to: {output_path}")
    _write_run_chunks(new_runs, str(new_proj.id), output_dir)
    _write_run_chunks(baseline_runs, str(baseline_proj.id), output_dir)


if __name__ == "__main__":
    main()
