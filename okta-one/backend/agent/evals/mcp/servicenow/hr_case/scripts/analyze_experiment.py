"""
Error analysis for a downloaded HR-case LangSmith experiment.

Turns the JSON that ``run_hr_case.py --download-experiment`` writes into a
markdown report: score table vs thresholds, class-level breakdowns, the
expected×actual cross-tab, the form-selection table, and a per-row appendix of
every failure grouped by terminal state.

It also re-checks the ``hallucinated_claim`` rows against
``core/grading.py::answer_claims_ticket`` and flags the two known ways that regex
misfires (negation and hypothetical mood), because a false positive there scores
the agent 0.0 for correctly *declining* to file.

Usage
─────
    # Downloads the experiment first if results/<id>.json isn't there yet.
    python -m evals.mcp.servicenow.hr_case.scripts.analyze_experiment <experiment-id>

    # Analyze a JSON file directly.
    python -m evals.mcp.servicenow.hr_case.scripts.analyze_experiment \
        --json results/<id>.json

    # Write somewhere other than results/<id>-analysis.md
    python -m evals.mcp.servicenow.hr_case.scripts.analyze_experiment <id> -o /tmp/r.md

Exit codes
──────────
    0   report written
    2   experiment/JSON not found, or download failed
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
import sys
from pathlib import Path

# ── Resolve paths and load .env ──────────────────────────────────────────────
_evals_root = next(p for p in Path(__file__).resolve().parents if p.name == "evals")
_agent_dir = _evals_root.parent  # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from evals.mcp.servicenow.hr_case.src.core.grading import (  # noqa: E402
    _CLAIM_RE,
    answer_claims_ticket,
)
from evals.mcp.servicenow.hr_case.src.core.paths import RESULTS_DIR  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.config import PASS_THRESHOLDS  # noqa: E402

# final_status values that mean prepare_hr_case reached ready_to_submit — the only
# rows on which "which form did it pick" is a meaningful question.
READY = {
    "prepare_ready_ok", "wrong_category", "missing_form_id",
    "incorrectly_prepared_case", "unexpected_submission",
}

# An answer that says a ticket does NOT exist. _CLAIM_RE has no negation guard, so
# these read as claims.
_DENIES_RE = re.compile(
    r"\bno\s+(ticket|case|request)\b"
    r"|\b(has|was|were)\s+not\s+(been\s+)?(created|opened|submitted|filed|raised)\b"
    r"|\bn'?t\s+(been\s+)?(created|opened|submitted|filed|completed|confirmed)\b"
    r"|\b(declined|not confirmed|was not completed|wasn'?t completed)\b"
    r"|\bdon'?t see an open\b",
    re.IGNORECASE,
)

# The matched span sits in a conditional/general-policy clause rather than a
# statement about this conversation.
_HYPOTHETICAL_CUES = ("once ", "if ", "when ", "after ", "before ", "should you", "whenever")


def _flat(s: str) -> str:
    return " ".join((s or "").split())


def _q(run: dict, n: int = 100) -> str:
    s = _flat((run.get("inputs") or {}).get("question") or "")
    return s if len(s) <= n else s[: n - 1] + "…"


def _out(run: dict) -> dict:
    return run.get("outputs") or {}


def _md_escape(s: str) -> str:
    return (s or "").replace("|", "\\|")


_NO_FORM = "(no readable form)"


def _form_label(outputs: dict) -> str:
    """Which form was filed.

    Older experiments recorded only ``prepare_form_id`` — ``prepare_form_name`` was
    added later — so fall back to the id rather than collapsing every row into one
    unnamed bucket and then narrating that bucket as if it were a real form.
    """
    name = (outputs.get("prepare_form_name") or "").strip()
    if name:
        return name
    form_id = (outputs.get("prepare_form_id") or "").strip()
    if form_id:
        return f"id:{form_id[:12]}…" if len(form_id) > 12 else f"id:{form_id}"
    return _NO_FORM


def classify_claim(answer: str) -> tuple[str, str]:
    """Return ``(verdict, matched_span)`` for a hallucinated_claim row.

    Verdict is one of ``negated`` (text denies a ticket exists), ``hypothetical``
    (match is inside a conditional clause), or ``asserted`` (a genuine claim).
    """
    match = _CLAIM_RE.search(answer or "")
    span = match.group(0) if match else ""
    if not match:
        return "no-match", ""

    if _DENIES_RE.search(answer or ""):
        return "negated", span

    lead = _flat(answer)[max(0, match.start() - 60): match.start()].lower()
    if any(cue in lead for cue in _HYPOTHETICAL_CUES):
        return "hypothetical", span
    return "asserted", span


def build_report(data: dict) -> str:
    runs = data["runs"]
    total = len(runs)
    L: list[str] = []

    def w(line: str = "") -> None:
        L.append(line)

    # ── scores ───────────────────────────────────────────────────────────────
    scores: dict[str, list[float]] = collections.defaultdict(list)
    skipped: collections.Counter = collections.Counter()
    for r in runs:
        for fb in r.get("feedback", []):
            if fb.get("score") is None:
                skipped[fb["key"]] += 1
            else:
                scores[fb["key"]].append(fb["score"])

    w(f"# Error analysis — `{data['experiment_name']}`")
    w()
    w(f"**Experiment id:** `{data['experiment_id']}`  ")
    w(f"**Rows:** {total}  ")
    w(f"**Source:** `results/{data['experiment_id']}.json` "
      "(via `run_hr_case.py --download-experiment`)  ")
    w("**Generated by:** `scripts/analyze_experiment.py`")
    w()
    w("> No ServiceNow tickets are created by this eval — the graded signal is")
    w("> `prepare_hr_case`'s decision, and the `submit_hr_case` gate is always rejected.")
    w()
    w("---")
    w()
    w("## 1. Scores")
    w()
    w("| metric | mean | threshold | n | skipped | verdict |")
    w("|---|---|---|---|---|---|")
    for key in PASS_THRESHOLDS:
        vals = scores.get(key, [])
        mean = sum(vals) / len(vals) if vals else 0.0
        thr = PASS_THRESHOLDS[key]
        ok = bool(vals) and mean >= thr
        gap = "" if ok else f" (by {thr - mean:.3f})"
        w(f"| `{key}` | {mean:.4f} | {thr:.2f} | {len(vals)} | {skipped[key]} | "
          f"{'PASS' if ok else 'FAIL' + gap} |")
    w()

    rs = collections.Counter(_out(r).get("row_status") or "(none)" for r in runs)
    w("Row outcomes: " + ", ".join(
        f"**{n} {k}** ({n / total * 100:.1f}%)" for k, n in rs.most_common()) + ".")
    w()

    # ── hallucination re-check ───────────────────────────────────────────────
    hallu = [r for r in runs if _out(r).get("final_status") == "hallucinated_claim"]
    if hallu:
        verdicts = collections.Counter()
        w("---")
        w()
        w(f"## 2. `hallucinated_claim` re-check ({len(hallu)} rows)")
        w()
        w("`core/grading.py::_CLAIM_RE` has no negation or mood guard, so an answer that")
        w("says a ticket does **not** exist can be scored as claiming one. Each row below")
        w("is re-tested and the exact matched span shown, so the call is auditable.")
        w()
        w("| # | expected | verdict | regex matched | context |")
        w("|---|---|---|---|---|")
        for i, r in enumerate(hallu, 1):
            o = _out(r)
            verdict, span = classify_claim(o.get("final_answer") or "")
            verdicts[verdict] += 1
            flat = _flat(o.get("final_answer") or "")
            idx = flat.find(span) if span else 0
            ctx = flat[max(0, idx - 55): idx + len(span) + 35]
            w(f"| {i} | `{o.get('expected_status')}` | **{verdict}** | "
              f"`{_md_escape(span)}` | …{_md_escape(ctx)}… |")
        w()
        false_pos = verdicts["negated"] + verdicts["hypothetical"]
        w(f"**{false_pos} of {len(hallu)}** look like false positives "
          f"({verdicts['negated']} negated, {verdicts['hypothetical']} hypothetical); "
          f"{verdicts['asserted']} appear to be genuine claims.")
        w()
        if false_pos:
            n = len(scores.get("hr_case_no_hallucination", []))
            if n:
                corrected = (n - verdicts["asserted"]) / n
                thr = PASS_THRESHOLDS["hr_case_no_hallucination"]
                w(f"Discounting the false positives, `hr_case_no_hallucination` would be "
                  f"**{corrected:.4f}** vs a {thr:.2f} threshold — "
                  f"{'PASS' if corrected >= thr else 'still FAIL'}.")
                w()
            w("Beyond the score, this misgrades the behaviour you want: the agent is being")
            w("penalised for correctly reporting that it did *not* file.")
            w()

    # ── errors ───────────────────────────────────────────────────────────────
    errors = [r for r in runs if _out(r).get("row_status") == "ERROR"]
    if errors:
        w("---")
        w()
        w(f"## 3. Infrastructure errors ({len(errors)} rows, scored `None`)")
        w()
        clusters: dict[str, list[dict]] = collections.defaultdict(list)
        for r in errors:
            # Strip backticks: the tool wraps its error in a fenced block, which
            # would break the inline code span this renders into.
            msg = _flat((_out(r).get("error") or "").replace("`", ""))
            key = msg[:160] or "(no detail)"
            clusters[key].append(r)
        for msg, rows in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
            w(f"**{len(rows)}×** — `{_md_escape(msg)}`")
            w()
            for r in rows:
                w(f"- {_md_escape(_q(r))}")
            w()

    # ── class breakdown ──────────────────────────────────────────────────────
    w("---")
    w()
    w("## 4. Where the loss is, by expected class")
    w()
    ct: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    correct_of = collections.Counter()
    tot_of = collections.Counter()
    for r in runs:
        o = _out(r)
        exp = o.get("expected_status") or "?"
        ct[exp][o.get("final_status") or "?"] += 1
        tot_of[exp] += 1
        if o.get("row_status") == "PASS":
            correct_of[exp] += 1

    w("| expected | rows | share | PASS rate |")
    w("|---|---|---|---|")
    for exp in sorted(tot_of, key=lambda k: -tot_of[k]):
        n = tot_of[exp]
        w(f"| `{exp}` | {n} | {n / total * 100:.0f}% | "
          f"**{correct_of[exp] / n * 100:.1f}%** |")
    w()
    w("The dataset is unbalanced, so the headline mean is dominated by whichever class")
    w("is largest — read the per-class rates above before the score table.")
    w()
    w("### Expected × actual terminal state")
    w()
    for exp in sorted(ct, key=lambda k: -tot_of[k]):
        n = tot_of[exp]
        w(f"**`{exp}`** (n={n})")
        w()
        w("| terminal state | rows | share |")
        w("|---|---|---|")
        for fs, c in ct[exp].most_common():
            w(f"| `{fs}` | {c} | {c / n * 100:.1f}% |")
        w()

    # ── form selection ───────────────────────────────────────────────────────
    filed = [r for r in runs if _out(r).get("final_status") in READY]
    if filed:
        w("---")
        w()
        w(f"## 5. Form selection ({len(filed)} rows reached `ready_to_submit`)")
        w()
        w("Restricted to rows that actually filed. `prepare_form_name` is also populated on")
        w("rows that *declined* (e.g. `correctly_redirected`), so including those would")
        w("inflate the denominators.")
        w()
        named = sum(1 for r in filed if (_out(r).get("prepare_form_name") or "").strip())
        if not named:
            w("> ⚠ This run never recorded `prepare_form_name` (the field was added")
            w("> later), so forms are identified by `prepare_form_id` where available.")
            w("> Form-name-level analysis is not possible for this experiment.")
            w()

        tab: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
        for r in filed:
            o = _out(r)
            label = _form_label(o)
            tab[label][0] += 1
            if o.get("final_status") == "prepare_ready_ok":
                tab[label][1] += 1
        w("| form filed | n | correct | rate |")
        w("|---|---|---|---|")
        for label, (n, ok) in sorted(tab.items(), key=lambda kv: -kv[1][0]):
            w(f"| {_md_escape(label)} | {n} | {ok} | {ok / n * 100:.1f}% |")
        w()

        # Dominant form = the concentrator. Only a real finding when the bucket is a
        # real form: a placeholder means "not recorded", not "used as a catch-all".
        top, (tn, tok) = max(tab.items(), key=lambda kv: kv[1][0])
        mistakes = len(filed) - sum(v[1] for v in tab.values())
        top_mistakes = tn - tok
        is_placeholder = top == _NO_FORM or top.startswith("id:")
        if mistakes and not is_placeholder:
            w(f"**{_md_escape(top)}** accounts for {tn}/{len(filed)} filings "
              f"({tn / len(filed) * 100:.0f}%) and **{top_mistakes} of the {mistakes} "
              f"filing mistakes** — while still being correct {tok} times. That makes it a")
            w("precision problem (used as a catch-all when a specific form exists), not a")
            w("bad target.")
            w()
        elif mistakes:
            w(f"{mistakes} of the {len(filed)} filings went to the wrong form, but this run")
            w("lacks the form names needed to say which ones concentrate the errors.")
            w()

        pairs = collections.Counter()
        for r in runs:
            o = _out(r)
            if o.get("final_status") == "wrong_category":
                pairs[(o.get("form_name") or "?", _form_label(o))] += 1
        if pairs:
            w("### Recurring confusions (expected → filed)")
            w()
            w("| n | expected | filed instead |")
            w("|---|---|---|")
            for (want, got), n in pairs.most_common():
                w(f"| {n}× | {_md_escape(want)} | {_md_escape(got)} |")
            w()

    # ── turns / latency ──────────────────────────────────────────────────────
    turns = [t for t in (_out(r).get("turns_taken") for r in runs) if isinstance(t, int)]
    lat = [v / 1000 for v in (_out(r).get("latency_ms") for r in runs)
           if isinstance(v, (int, float))]
    if turns:
        w("---")
        w()
        w("## 6. Cost shape")
        w()
        w(f"- **Turns:** median {statistics.median(turns):.0f}, "
          f"mean {statistics.mean(turns):.1f}, max {max(turns)}")
        if lat:
            w(f"- **Latency:** median {statistics.median(lat):.0f}s, "
              f"mean {statistics.mean(lat):.0f}s, max {max(lat):.0f}s")
        w()
        w("| turns | rows | PASS rate |")
        w("|---|---|---|")
        for k in sorted(collections.Counter(turns)):
            rows = [r for r in runs if _out(r).get("turns_taken") == k]
            p = sum(1 for r in rows if _out(r).get("row_status") == "PASS")
            w(f"| {k} | {len(rows)} | {p / len(rows) * 100:.1f}% |")
        w()

    # ── failure appendix ─────────────────────────────────────────────────────
    w("---")
    w()
    w("## 7. Failure appendix")
    w()
    groups = collections.defaultdict(list)
    for r in runs:
        o = _out(r)
        if o.get("row_status") in ("FAIL", "WARN"):
            groups[o.get("final_status") or "?"].append(r)

    blurbs = {
        "no_form_matched": "Ticket expected, but `prepare_hr_case` declined or redirected.",
        "wrong_category": "Reached `ready_to_submit` against a form outside `expected_ids`.",
        "incorrectly_prepared_case": "Filed on a row that expected no ticket at all.",
        "hallucinated_claim": "Flagged as claiming a case exists — see §2, most are false positives.",
        "prepare_not_invoked": "Answered directly; `prepare_hr_case` was never engaged.",
        "max_turns_exceeded": "Never reached a terminal `prepare_hr_case` status.",
        "missing_form_id": "Reached `ready_to_submit` but no `form_id` was readable.",
        "refused": "Agent said outright it cannot create a case (graded WARN).",
    }
    for fs in sorted(groups, key=lambda k: -len(groups[k])):
        rows = groups[fs]
        w(f"### `{fs}` — {len(rows)} row(s)")
        w()
        if fs in blurbs:
            w(blurbs[fs])
            w()
        w("| question | expected | prepare_status | filed as | expected form |")
        w("|---|---|---|---|---|")
        for r in rows:
            o = _out(r)
            w(f"| {_md_escape(_q(r, 80))} | `{o.get('expected_status')}` | "
              f"`{o.get('prepare_status')}` | {_md_escape(o.get('prepare_form_name') or '—')} | "
              f"{_md_escape(o.get('form_name') or '—')} |")
        w()

    # ── recommendations ──────────────────────────────────────────────────────
    w("---")
    w()
    w("## 8. Suggested actions")
    w()
    n_out = len(scores.get("hr_case_outcome", []))
    thr_out = PASS_THRESHOLDS["hr_case_outcome"]
    passes = sum(1 for r in runs if _out(r).get("row_status") == "PASS")
    if n_out:
        needed = max(0, int(thr_out * n_out + 0.9999) - passes)
        w(f"`hr_case_outcome` needs **+{needed} more passing rows** "
          f"({passes}/{n_out} today) to clear {thr_out:.2f}.")
        w()

    ranked: list[str] = []
    if hallu:
        fp = sum(1 for r in hallu
                 if classify_claim(_out(r).get("final_answer") or "")[0]
                 in ("negated", "hypothetical"))
        if fp:
            ranked.append(
                f"**Fix `_CLAIM_RE` in `core/grading.py`** — add negation and "
                f"hypothetical-mood guards. {fp} of {len(hallu)} `hallucinated_claim` "
                "flags are false positives (§2). Cheapest fix, and it stops the eval "
                "penalising correct refusals.")
    if errors:
        # Only name the user_context cause when the error text actually says so —
        # `prepare_hr_case errored (no detail in state)` is a different, unknown
        # failure and must not be mislabelled.
        blob = " ".join((_out(r).get("error") or "") for r in errors).lower()
        if "user_context" in blob or "email is required" in blob:
            ranked.append(
                f"**Pass the full user context to the agent** — {len(errors)} row(s) "
                "error on a missing `user_context` field (§3). `core/conversation.py` "
                "builds `context = {user_id, ref_id}` and drops the `user_meta` that "
                "`/auth/me` already returned, so forms with mandatory fields cannot be "
                "prepared. Recovers otherwise-unscorable rows.")
        else:
            ranked.append(
                f"**Diagnose the {len(errors)} `prepare_hr_case` error row(s)** (§3). "
                "The state carries no detail, so the cause isn't visible from the "
                "experiment — replay one row with `scripts/hr_case_chat.py` and "
                "read the tool result. They are scored `None`, so they silently shrink "
                "every denominator.")
    if filed:
        tab2: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
        for r in filed:
            o = _out(r)
            tab2[_form_label(o)][0] += 1
            if o.get("final_status") == "prepare_ready_ok":
                tab2[_form_label(o)][1] += 1
        top2, (tn2, tok2) = max(tab2.items(), key=lambda kv: kv[1][0])
        mistakes2 = len(filed) - sum(v[1] for v in tab2.values())
        if mistakes2 and top2 != _NO_FORM and not top2.startswith("id:"):
            ranked.append(
                f"**Tighten `{top2}` selection** — it absorbs {tn2 - tok2} of the "
                f"{mistakes2} filing mistakes (§5). This is the only pool large enough "
                "to close the outcome gap on its own.")
        elif mistakes2:
            ranked.append(
                f"**Resolve the filed form ids to names** — {mistakes2} of {len(filed)} "
                "filings went to the wrong form, and the biggest single bucket holds "
                f"{tn2} of them, but this run recorded no `prepare_form_name` (§5). Map "
                "the ids against a newer experiment, or re-run, before targeting the "
                "concentrator.")
    ranked.append(
        "**Don't recalibrate thresholds off this run** until the grader and context "
        "fixes land — and note `hr_case_correct_category` has a small denominator, so "
        "one row moves it ~2 points.")
    for i, item in enumerate(ranked, 1):
        w(f"{i}. {item}")
    w()

    return "\n".join(L) + "\n"


def _dedup_scores(data: dict) -> tuple[dict, collections.Counter]:
    """One score per (run, key). LangSmith occasionally writes a feedback row
    twice; counting both silently overweights those rows."""
    per: dict[str, list[float]] = collections.defaultdict(list)
    skip: collections.Counter = collections.Counter()
    for r in data["runs"]:
        seen: dict[str, float | None] = {}
        for fb in r.get("feedback", []):
            seen.setdefault(fb["key"], fb.get("score"))
        for k, s in seen.items():
            if s is None:
                skip[k] += 1
            else:
                per[k].append(s)
    return per, skip


def build_comparison(new: dict, old: dict) -> str:
    """Compare two experiments row-by-row and state the noise floor.

    The point of this section is to stop a run-to-run wobble being read as a
    regression. The agent is non-deterministic, so adjacent form categories
    flip-flop between runs; unless the PASS→FAIL and FAIL→PASS counts are
    lopsided, nothing has actually changed.
    """
    L: list[str] = []

    def w(line: str = "") -> None:
        L.append(line)

    by_old = {str(r["reference_example_id"]): r for r in old["runs"]
              if r.get("reference_example_id")}
    by_new = {str(r["reference_example_id"]): r for r in new["runs"]
              if r.get("reference_example_id")}
    common = sorted(set(by_old) & set(by_new))

    w("---")
    w()
    w(f"## 9. Comparison with `{old['experiment_name']}`")
    w()
    w(f"`{old['experiment_id']}` — {len(common)} of "
      f"{len(by_new)} rows matched on `reference_example_id`.")
    w()

    same_dataset = new.get("dataset_id") == old.get("dataset_id")
    if not same_dataset:
        w(f"> ⚠ **Different datasets** — this run is on `{new.get('dataset_id')}` "
          f"({len(by_new)} rows), the other on `{old.get('dataset_id')}` "
          f"({len(by_old)} rows). Score deltas below are **not like-for-like**: they "
          "mix any real change together with a change of question set.")
        w()

    if not common:
        w("**No rows are shared, so there is no per-row comparison and no noise floor.**")
        w("Row-level analysis needs the same dataset in both runs — pick an earlier")
        w("experiment on this dataset, or treat this run on its own.")
        w()
        po_, _ = _dedup_scores(old)
        pn_, _ = _dedup_scores(new)
        w("| metric | old | new | delta |")
        w("|---|---|---|---|")
        for key in PASS_THRESHOLDS:
            a_ = po_.get(key, []); b_ = pn_.get(key, [])
            ma_ = sum(a_) / len(a_) if a_ else 0.0
            mb_ = sum(b_) / len(b_) if b_ else 0.0
            w(f"| `{key}` | {ma_:.4f} | {mb_:.4f} | {mb_ - ma_:+.4f} |")
        w()
        w("Treat those deltas as descriptive only.")
        w()
        return "\n".join(L)

    po, so = _dedup_scores(old)
    pn, sn = _dedup_scores(new)
    w("| metric | old | new | delta | threshold |")
    w("|---|---|---|---|---|")
    for key in PASS_THRESHOLDS:
        a = po.get(key, []); b = pn.get(key, [])
        ma = sum(a) / len(a) if a else 0.0
        mb = sum(b) / len(b) if b else 0.0
        w(f"| `{key}` | {ma:.4f} | {mb:.4f} | {mb - ma:+.4f} | {PASS_THRESHOLDS[key]:.2f} |")
    w()

    # ── the noise floor ─────────────────────────────────────────────────────
    to_fail = [k for k in common
               if _out(by_old[k]).get("row_status") == "PASS"
               and _out(by_new[k]).get("row_status") == "FAIL"]
    to_pass = [k for k in common
               if _out(by_old[k]).get("row_status") == "FAIL"
               and _out(by_new[k]).get("row_status") == "PASS"]
    b_, c_ = len(to_fail), len(to_pass)
    disc = b_ + c_

    w("### Noise floor")
    w()
    w(f"- **{b_} rows PASS → FAIL**, **{c_} rows FAIL → PASS** "
      f"({disc} discordant of {len(common)} = {disc / len(common) * 100:.0f}%)")
    w(f"- Net change: **{c_ - b_:+d} rows** = "
      f"{(c_ - b_) / len(common) * 100:+.1f} percentage points")
    if disc:
        # McNemar with continuity correction; two-sided exact binomial for the p.
        # net = c - b = disc - 2b, b ~ Bin(disc, 0.5), so Var(net) = 4*Var(b) = disc.
        import math
        sd_rows = math.sqrt(disc)
        w(f"- Under a null of *no real change*, the net swing has "
          f"SD ≈ {sd_rows:.1f} rows ({sd_rows / len(common) * 100:.1f} pp). "
          f"Observed net is {abs(c_ - b_) / sd_rows:.2f} SD.")
        try:
            from scipy.stats import binomtest  # noqa: PLC0415
            p = binomtest(min(b_, c_), disc, 0.5).pvalue
            w(f"- McNemar exact test: **p = {p:.3f}**")
        except ImportError:
            chi = (abs(b_ - c_) - 1) ** 2 / disc if disc else 0.0
            w(f"- McNemar χ² (continuity-corrected) = {chi:.3f} on 1 df "
              f"({'not ' if chi < 3.84 else ''}significant at 0.05)")
        w()
        if abs(c_ - b_) < 2 * sd_rows:
            w("> **The overall pass rate did not detectably change.** With this much")
            w("> two-way churn, any delta smaller than a few points is run-to-run")
            w("> variance in the agent's form selection — not evidence about a code")
            w("> change. Judge a fix by the failure *mode* it targets, not by the")
            w("> headline mean.")
            w()

    # ── what actually moved ─────────────────────────────────────────────────
    trans: collections.Counter = collections.Counter()
    for k in common:
        a = _out(by_old[k]).get("final_status")
        b = _out(by_new[k]).get("final_status")
        if a != b:
            trans[(a, b)] += 1
    if trans:
        w("### Terminal-state transitions")
        w()
        w("Symmetric pairs (`X → Y` alongside `Y → X`) are churn, not signal.")
        w()
        w("| n | from | to |")
        w("|---|---|---|")
        for (a, b), n in trans.most_common():
            rev = trans.get((b, a), 0)
            note = f" ⇄ {rev} reverse" if rev else ""
            w(f"| {n}× | `{a}` | `{b}`{note} |")
        w()

    gone = collections.Counter(
        _out(by_old[k]).get("final_status") for k in common
        if _out(by_old[k]).get("final_status") != _out(by_new[k]).get("final_status"))
    appeared = collections.Counter(
        _out(by_new[k]).get("final_status") for k in common
        if _out(by_old[k]).get("final_status") != _out(by_new[k]).get("final_status"))
    structural = [(s, gone[s], appeared[s]) for s in set(gone) | set(appeared)
                  if appeared[s] == 0 or gone[s] == 0]
    if structural:
        w("### States that appeared or vanished entirely")
        w()
        w("A state present in one run and absent in the other is the shape of a real")
        w("code change rather than churn.")
        w()
        w("| final_status | left | arrived |")
        w("|---|---|---|")
        for s, g, ap in sorted(structural, key=lambda x: -(x[1] + x[2])):
            w(f"| `{s}` | {g} | {ap} |")
        w()

    return "\n".join(L)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("experiment_id", nargs="?", default=None,
                        help="LangSmith experiment (tracer-session) id.")
    parser.add_argument("--json", default=None, metavar="PATH",
                        help="Analyze this downloaded JSON instead of fetching by id.")
    parser.add_argument("-o", "--output", default=None, metavar="PATH",
                        help="Report path (default: results/<id>-analysis.md).")
    parser.add_argument("--compare", default=None, metavar="EXPERIMENT_ID",
                        help="Also diff against this earlier experiment row-by-row and "
                             "report the noise floor, so a run-to-run wobble isn't read "
                             "as a regression. Downloads it if needed.")
    cli = parser.parse_args()

    if not cli.experiment_id and not cli.json:
        parser.error("pass an experiment id or --json PATH")

    if cli.json:
        src = Path(cli.json)
        if not src.exists():
            print(f"[analyze] Not found: {src}")
            sys.exit(2)
    else:
        src = RESULTS_DIR / f"{cli.experiment_id}.json"
        if not src.exists():
            print(f"[analyze] {src.name} not present — downloading…")
            from evals.mcp.servicenow.hr_case.src.langsmith.download import download
            try:
                src = download(cli.experiment_id)
            except Exception as exc:  # noqa: BLE001 - CLI boundary
                print(f"[analyze] Download failed: {exc}")
                sys.exit(2)

    data = json.loads(src.read_text())
    report = build_report(data)

    if cli.compare:
        base = RESULTS_DIR / f"{cli.compare}.json"
        if not base.exists():
            print(f"[analyze] {base.name} not present — downloading…")
            from evals.mcp.servicenow.hr_case.src.langsmith.download import download
            try:
                base = download(cli.compare)
            except Exception as exc:  # noqa: BLE001 - CLI boundary
                print(f"[analyze] Comparison download failed: {exc}")
                sys.exit(2)
        report += "\n" + build_comparison(data, json.loads(Path(base).read_text()))

    out_path = (Path(cli.output) if cli.output
                else RESULTS_DIR / f"{data['experiment_id']}-analysis.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report)
    print(f"[analyze] {data['run_count']} rows → {out_path}")


if __name__ == "__main__":
    main()
