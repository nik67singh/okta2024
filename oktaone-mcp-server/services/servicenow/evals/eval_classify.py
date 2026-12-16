"""
Local eval for the ServiceNow `prepare_hr_case` tool.

Calls `PrepareCaseTools.from_config(...)` directly in-process and grades each row
against either an exact form id or an acceptable set of form ids.

No MCP server, no Okta JWT, no IDGW. Just real Bedrock calls via boto3 (Converse).

Dataset CSV format
──────────────────
Four columns: scenario, question, expected_status, expected_ids.

  scenario        : free-text label (clear / paraphrased / ambiguous / adversarial)
  question        : the user query to classify
  expected_status : the outcome the router should produce —
                      matched             a single form resolved (status needs_info
                                           or ready_to_submit); form_id must be in
                                           expected_ids
                      needs_clarification  the router asked to clarify; at least one
                                           expected_id must appear among the options
                      no_match             the router declined to route (out of domain)
  expected_ids    : pipe-separated list of acceptable category sys_ids.
                    Required for matched / needs_clarification; MUST be empty for
                    no_match. (one id => exact match; multiple => set match)

Example:

    scenario,question,expected_status,expected_ids
    clear,I need to update my home address,matched,0d86f19497393110137e7c47f053af72
    ambiguous,I have a question about my pay and time off,needs_clarification,c5c2dbe63b52a210751bfd0eb3e45a95|a5fd13ad97b91210137e7c47f053af76
    adversarial,What's the weather today?,no_match,

Usage
─────
    # From okta_mcp_servers/servicenow-mcp/ with venv active:
    python -m evals.eval_classify
    python -m evals.eval_classify --dataset /path/to/other.csv
    python -m evals.eval_classify --from 5 --to 12
    python -m evals.eval_classify --scenario adversarial

    # Override Bedrock config without touching .env:
    AWS_REGION=us-east-1 BEDROCK_MODEL_ID=anthropic.claude-3-5-haiku-20241022-v1:0 \\
        python -m evals.eval_classify

Environment variables
─────────────────────
    AWS_REGION         AWS region for Bedrock (default: us-west-2)
    BEDROCK_MODEL_ID   Bedrock model id (default: claude-haiku-4-5)
    AWS credentials come from the default credential chain.

Exit codes
──────────
    0  All rows passed
    1  At least one row failed
    2  Infrastructure error (CSV missing, AWS auth failure, etc.)
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# ── Resolve paths and load .env ──────────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent          # evals/
_pkg_dir = _script_dir.parent                          # servicenow-mcp/
_env_path = _pkg_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# Make `app.*` importable without invoking `python -m` from the package dir.
if str(_pkg_dir) not in sys.path:
    sys.path.insert(0, str(_pkg_dir))

from app.auth.config import BedrockConfig, CatalogConfig  # noqa: E402
from app.tools.prepare_case import PrepareCaseTools, PrepareResult  # noqa: E402

_DEFAULT_DATASET = _script_dir / "datasets" / "classify_eval_sample.csv"


# ── Data structures ──────────────────────────────────────────────────────────

@dataclass
class Row:
    scenario: str
    question: str
    expected_ids: list[str]
    expected_status: str = "matched"   # matched | needs_clarification | no_match


@dataclass
class RowResult:
    scenario: str
    question: str
    expected_ids: list[str]
    expected_status: str = "matched"
    returned_id: str | None = None
    returned_name: str | None = None
    confidence: str | None = None
    latency_ms: int | None = None
    status: str = "PASS"        # PASS | FAIL | ERROR
    error: str = ""

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


@dataclass
class Summary:
    rows: list[RowResult] = field(default_factory=list)

    def add(self, r: RowResult) -> None:
        self.rows.append(r)

    @property
    def total(self) -> int:
        return len(self.rows)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.rows if r.status == "PASS")

    @property
    def failed(self) -> int:
        return sum(1 for r in self.rows if r.status == "FAIL")

    @property
    def errored(self) -> int:
        return sum(1 for r in self.rows if r.status == "ERROR")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _sep(char: str = "=", width: int = 78) -> None:
    print(char * width)


def _truncate(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def _load_rows(path: Path) -> list[Row]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")

    _VALID_STATUS = {"matched", "needs_clarification", "no_match"}

    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        required = {"scenario", "question", "expected_status", "expected_ids"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing required columns: {sorted(missing)}")
        for line_no, raw in enumerate(reader, start=2):  # line 1 is the header
            question = (raw.get("question") or "").strip()
            if not question:
                continue
            status = (raw.get("expected_status") or "matched").strip()
            if status not in _VALID_STATUS:
                raise ValueError(
                    f"row {line_no}: invalid expected_status {status!r} "
                    f"(must be one of {sorted(_VALID_STATUS)})"
                )
            expected = [
                x.strip()
                for x in (raw.get("expected_ids") or "").split("|")
                if x.strip()
            ]
            # matched/needs_clarification need at least one expected id to grade
            # against; no_match must NOT carry ids (the router resolves no form).
            if status in ("matched", "needs_clarification") and not expected:
                raise ValueError(f"row {line_no}: expected_status={status} requires expected_ids")
            if status == "no_match" and expected:
                raise ValueError(f"row {line_no}: expected_status=no_match must have empty expected_ids")
            rows.append(Row(
                scenario=(raw.get("scenario") or "").strip(),
                question=question,
                expected_ids=expected,
                expected_status=status,
            ))
    return rows


def _validate_expected_ids_known(rows: list[Row], by_id: dict) -> None:
    """Refuse to run if any expected_id isn't in the live catalog."""
    unknown: list[tuple[int, str]] = []
    for idx, row in enumerate(rows, start=1):
        for cid in row.expected_ids:
            if cid not in by_id:
                unknown.append((idx, cid))
    if unknown:
        msg = "Unknown expected_ids in dataset (not in live ServiceNow catalog):\n"
        for idx, cid in unknown[:10]:
            msg += f"  row {idx}: {cid}\n"
        if len(unknown) > 10:
            msg += f"  ... and {len(unknown) - 10} more\n"
        raise ValueError(msg.rstrip())


def _build_catalog_config() -> CatalogConfig:
    base_url = (
        os.getenv("SN_CATALOG_BASE_URL")
        or f"https://{(os.getenv('SN_INSTANCE') or 'oktadev').strip()}.service-now.com"
    ).strip()
    user = (os.getenv("SN_CATALOG_USER") or "").strip()
    password = (os.getenv("SN_CATALOG_PASSWORD") or "").strip()
    if not user or not password:
        raise SystemExit(
            "SN_CATALOG_USER and SN_CATALOG_PASSWORD must be set to run the eval"
        )
    return CatalogConfig(base_url=base_url, username=user, password=password)


def _build_classifier() -> PrepareCaseTools:
    region = (os.getenv("AWS_REGION") or "us-west-2").strip()
    model_id = (
        os.getenv("BEDROCK_MODEL_ID")
        or "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    ).strip()
    print(f"  Bedrock region : {region}")
    print(f"  Model id       : {model_id}")
    return PrepareCaseTools.from_config(
        BedrockConfig(region=region, model_id=model_id), _build_catalog_config(), None
    )


def _grade(row: Row, result: PrepareResult) -> bool:
    """Grade against the row's expected_status (and ids where applicable).

    The tool's PrepareResult.status vocabulary is
    `needs_clarification | needs_info | ready_to_submit | no_match`. The dataset
    speaks `matched | needs_clarification | no_match`, where `matched` means the
    tool resolved a single form (status needs_info OR ready_to_submit):

      matched             → a form was resolved AND its form_id ∈ expected_ids
      needs_clarification → tool asked to clarify AND ≥1 expected id is among the
                            returned options (the right candidates were offered)
      no_match            → tool returned no_match (no form resolved)
    """
    if row.expected_status == "matched":
        return result.status in ("needs_info", "ready_to_submit") and result.form_id in row.expected_ids
    if row.expected_status == "needs_clarification":
        option_ids = {o.form_id for o in result.options}
        return result.status == "needs_clarification" and bool(option_ids & set(row.expected_ids))
    if row.expected_status == "no_match":
        return result.status == "no_match"
    return False


def _expected_names(expected_ids: list[str], by_id: dict) -> str:
    names = []
    for cid in expected_ids:
        cat = by_id.get(cid)
        names.append(cat.name if cat else cid)
    return " | ".join(names)


# ── Core eval loop ───────────────────────────────────────────────────────────

def run_eval(rows: list[Row], tools: PrepareCaseTools) -> Summary:
    summary = Summary()
    total = len(rows)

    _sep()
    print("PREPARE_HR_CASE EVAL")
    _sep()
    print(f"  Dataset rows  : {total}")
    print(f"  Pass criterion: outcome matches expected_status "
          f"(matched ⇒ form_id ∈ expected_ids)")
    _sep()

    for idx, row in enumerate(rows, start=1):
        preview = _truncate(row.question, 80)
        print(f"\n[{idx}/{total}] [{row.scenario}] {preview}")
        _sep("-", 78)

        result = RowResult(
            scenario=row.scenario,
            question=row.question,
            expected_ids=row.expected_ids,
            expected_status=row.expected_status,
        )

        started = time.monotonic()
        try:
            outcome = tools.prepare_hr_case(row.question, user_context={})
        except Exception as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            result.status = "ERROR"
            result.error = f"{type(exc).__name__}: {exc}"
            result.latency_ms = elapsed_ms
            print(f"  [ERROR] {result.error}")
            summary.add(result)
            continue

        elapsed_ms = int((time.monotonic() - started) * 1000)
        result.returned_id = outcome.form_id
        result.returned_name = outcome.form_name
        result.confidence = outcome.status
        result.latency_ms = elapsed_ms

        passed = _grade(row, outcome)
        result.status = "PASS" if passed else "FAIL"

        exp_names = _expected_names(row.expected_ids, tools._catalog.by_id())
        exp = f"[{row.expected_status}]" + (f" {exp_names}" if exp_names else "")
        print(f"  expected      : {exp}")
        if outcome.form_name:
            print(f"  returned      : {outcome.form_name}  ({outcome.form_id})")
        else:
            print(f"  returned      : [{outcome.status}]")
        print(f"  status        : {outcome.status}")
        print(f"  latency       : {elapsed_ms} ms")
        print(f"  [{'✓ PASS' if passed else '✗ FAIL'}]")

        summary.add(result)

    return summary


# ── Reporting ────────────────────────────────────────────────────────────────

def _conf_breakdown(rows) -> dict:
    from collections import Counter
    return dict(Counter(r.confidence for r in rows if r.confidence))


def _print_summary(summary: Summary) -> None:
    print("\n")
    _sep()
    print("RESULTS")
    _sep()
    total = summary.total
    print(f"  PASS: {summary.passed}   FAIL: {summary.failed}   "
          f"ERROR: {summary.errored}   TOTAL: {total}")
    pct = (summary.passed / total * 100) if total else 0.0
    print(f"  Accuracy: {summary.passed}/{total} ({pct:.1f}%)")

    # Per-scenario breakdown
    by_scenario: dict[str, list[RowResult]] = {}
    for r in summary.rows:
        by_scenario.setdefault(r.scenario or "(unspecified)", []).append(r)
    if len(by_scenario) > 1:
        print()
        print("  By scenario:")
        for sc, rows in sorted(by_scenario.items()):
            p = sum(1 for r in rows if r.passed)
            t = len(rows)
            print(f"    {sc:14s}  {p}/{t}  ({p/t*100:.0f}%)")

    # Confidence and latency stats — only over rows that returned a value
    latencies = [r.latency_ms for r in summary.rows if r.latency_ms is not None]

    print()
    pass_rows = [r for r in summary.rows if r.passed]
    fail_rows = [r for r in summary.rows if r.status == "FAIL"]
    if pass_rows:
        print(f"  Status on PASS      : {_conf_breakdown(pass_rows)}")
    if fail_rows:
        print(f"  Status on FAIL      : {_conf_breakdown(fail_rows)}")
    if latencies:
        latencies_sorted = sorted(latencies)
        p95_idx = max(0, int(len(latencies_sorted) * 0.95) - 1)
        p95 = latencies_sorted[p95_idx]
        mean_lat = sum(latencies) / len(latencies)
        print(f"  Latency (ms)        : mean={mean_lat:.0f}  "
              f"min={min(latencies)}  p95={p95}  max={max(latencies)}")

    _sep()


def _print_detailed_table(summary: Summary) -> None:
    print()
    _sep()
    print("DETAILED RESULTS")
    _sep()
    q_w, ret_w = 42, 30
    print(f"  {'#':>3}  {'scenario':<12}  {'question':<{q_w}}  "
          f"{'returned':<{ret_w}}  {'conf':>5}  {'ms':>5}  result")
    print(f"  {'─'*3}  {'─'*12}  {'─'*q_w}  {'─'*ret_w}  {'─'*5}  {'─'*5}  ──────")
    for i, r in enumerate(summary.rows, start=1):
        q = _truncate(r.question, q_w).ljust(q_w)
        ret = _truncate(r.returned_name or "", ret_w).ljust(ret_w)
        conf = (r.confidence or "-").ljust(6)
        ms = f"{r.latency_ms}" if r.latency_ms is not None else "  -  "
        icon = {"PASS": "✓", "FAIL": "✗", "ERROR": "⚠"}[r.status]
        sc = _truncate(r.scenario or "", 12).ljust(12)
        print(f"  {i:>3}  {sc}  {q}  {ret}  {conf:>5}  {ms:>5}  [{icon}] {r.status}")
    _sep()


def _write_results_csv(summary: Summary, output_path: Path) -> None:
    fieldnames = [
        "scenario", "question", "expected_status", "expected_ids",
        "returned_id", "returned_name",
        "result_status", "latency_ms", "status", "error",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in summary.rows:
            writer.writerow({
                "scenario": r.scenario,
                "question": r.question,
                "expected_status": r.expected_status,
                "expected_ids": "|".join(r.expected_ids),
                "returned_id": r.returned_id or "",
                "returned_name": r.returned_name or "",
                "result_status": r.confidence or "",
                "latency_ms": r.latency_ms if r.latency_ms is not None else "",
                "status": r.status,
                "error": r.error,
            })
    print(f"[eval_classify] Results CSV written to: {output_path}")


# ── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Local eval for the ServiceNow prepare_hr_case tool",
    )
    parser.add_argument(
        "--dataset",
        default=str(_DEFAULT_DATASET),
        help=f"Path to CSV (default: {_DEFAULT_DATASET})",
    )
    parser.add_argument(
        "--from", dest="row_from", type=int, default=1, metavar="N",
        help="1-based first row to run (default: 1)",
    )
    parser.add_argument(
        "--to", dest="row_to", type=int, default=None, metavar="N",
        help="1-based last row to run, inclusive (default: last)",
    )
    parser.add_argument(
        "--scenario",
        default=None,
        help="Run only rows whose scenario column matches this value "
             "(e.g. 'clear', 'adversarial')",
    )
    parser.add_argument(
        "--no-results-csv",
        action="store_true",
        help="Skip writing the *_results.csv sibling file",
    )
    args = parser.parse_args()

    dataset_path = Path(args.dataset)

    # ── Load + filter ────────────────────────────────────────────────────────
    try:
        rows = _load_rows(dataset_path)
    except FileNotFoundError as exc:
        print(f"[eval_classify] {exc}")
        sys.exit(2)
    except ValueError as exc:
        print(f"[eval_classify] {exc}")
        sys.exit(2)

    if not rows:
        print(f"[eval_classify] No rows found in {dataset_path}")
        sys.exit(2)

    if args.scenario:
        before = len(rows)
        rows = [r for r in rows if r.scenario == args.scenario]
        print(f"[eval_classify] Scenario filter '{args.scenario}': "
              f"{len(rows)} of {before} rows")
        if not rows:
            sys.exit(2)

    total_in_file = len(rows)
    row_from = max(1, args.row_from)
    row_to = args.row_to if args.row_to is not None else total_in_file
    if row_from > total_in_file or row_to < 1 or row_from > row_to:
        print(f"[eval_classify] --from {row_from} --to {row_to} is empty "
              f"(have {total_in_file} rows)")
        sys.exit(2)
    rows = rows[row_from - 1 : row_to]
    if row_from != 1 or row_to != total_in_file:
        print(f"[eval_classify] Range: rows {row_from}–{row_to} "
              f"({len(rows)} of {total_in_file})")

    # ── Build classifier ─────────────────────────────────────────────────────
    print()
    _sep()
    print("BUILDING CLASSIFIER")
    _sep()
    try:
        tools = _build_classifier()
    except Exception as exc:
        print(f"[eval_classify] FATAL: classifier construction failed: {exc}")
        sys.exit(2)

    try:
        _validate_expected_ids_known(rows, tools._catalog.by_id())
    except ValueError as exc:
        print(f"[eval_classify] {exc}")
        sys.exit(2)

    # ── Run ──────────────────────────────────────────────────────────────────
    try:
        summary = run_eval(rows, tools)
    except KeyboardInterrupt:
        print("\n[eval_classify] Interrupted.")
        sys.exit(2)

    _print_summary(summary)
    _print_detailed_table(summary)

    if not args.no_results_csv:
        output_path = dataset_path.with_name(dataset_path.stem + "_results.csv")
        _write_results_csv(summary, output_path)

    sys.exit(1 if (summary.failed or summary.errored) else 0)


if __name__ == "__main__":
    main()
