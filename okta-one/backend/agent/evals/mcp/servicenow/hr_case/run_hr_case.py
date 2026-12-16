"""
HR Case eval runner — the single front-end for the HR ticket-creation flow.
Drives a LangSmith dataset through the conversation engine in ``src/core/``,
grades it with the four deterministic ``hr_case_*`` evaluators, and lands the
result in a LangSmith experiment.

Five verbs, one entry point:

    # Run the eval
    python -m evals.mcp.servicenow.hr_case.run_hr_case
    python -m evals.mcp.servicenow.hr_case.run_hr_case --dataset train --limit 1
    python -m evals.mcp.servicenow.hr_case.run_hr_case --session-cookie <cookie>

    # Run one part at a time, then combine the parts into one score
    python -m evals.mcp.servicenow.hr_case.run_hr_case --dataset train --split p1/4
    python -m evals.mcp.servicenow.hr_case.run_hr_case --dataset train --split p2/4
    python -m evals.mcp.servicenow.hr_case.run_hr_case --merge-experiments train

    # Download an experiment's rows + evaluator feedback as JSON
    python -m evals.mcp.servicenow.hr_case.run_hr_case --download-experiment <id>
    python -m evals.mcp.servicenow.hr_case.run_hr_case --download-experiment <id> \
        --output-dir /tmp/hr-case

    # Re-run the rows that errored out, then merge into a full-dataset experiment
    python -m evals.mcp.servicenow.hr_case.run_hr_case --rerun-experiment <id>
    python -m evals.mcp.servicenow.hr_case.run_hr_case --rerun-experiment <id> \
        --rerun-list-only

    # Read back what you have run (experiment ids, splits, scores)
    python -m evals.mcp.servicenow.hr_case.run_hr_case --list-runs
    python -m evals.mcp.servicenow.hr_case.run_hr_case --list-runs 50

Splitting a run
───────────────
``--split pN/M`` divides the dataset into M contiguous, near-equal parts and
runs one (or several: ``--split p1,p2/4``, ``--split [p1,p2]/4``). Parts are
positional and derived, not stored on the dataset, so the same ``pN/M`` means the
same rows for any dataset of the same length — including the next ``-vN``
revision. Each part is its own experiment with its own mean;
``--merge-experiments`` copies their rows and feedback into one experiment so you
read a single full-dataset score. Nothing is re-executed or re-graded by the
merge.

This exists because the IDGW ref_id expires ~15 min into a run and the
re-exchange can be refused by Okta policy, so a 300-row run cannot finish on one
credential. Split it, refresh the cookie between parts, then combine:

    … --dataset train --split p1/4      # refresh the cookie between parts
    … --dataset train --split p2/4
    … --dataset train --split p3/4
    … --dataset train --split p4/4
    … --merge-experiments train         # finds the four parts itself

``--merge-experiments train`` (or ``test``, or a full dataset name) resolves to
the latest *complete* split set for that dataset: the newest run of each part,
from the log. It prints what it found and **refuses before creating anything**
when a part is missing, so you can never read three quarters of a dataset as a
full-dataset score. Re-run one part and merge again to pick up the new one.

Resolving by dataset rather than recency is what makes this usable mid-session:
while waiting on a cookie refresh you naturally alternate datasets, so the log
reads p1/train, p1/test, p2/train, p2/test … and ``last:4`` would pick two parts
of each. ``last:N`` and explicit ids both still work.

Run log
───────
Every run appends a record to ``logs/runs.json`` (gitignored) — experiment id,
dataset, split, row count, scores, pass/fail. It is a personal control file,
never a diff, and lives outside ``results/`` because that directory holds
command *output* and gets cleared. ``--list-runs`` prints it and
``--merge-experiments last:N`` reads it, which is what makes the split workflow
above practical: you never have to copy an id by hand. Override the location with
``EVAL_RUN_LOG``, or its length with ``EVAL_RUN_LOG_MAX`` (default 200).

No ServiceNow tickets are created
─────────────────────────────────
The graded signal is ``prepare_hr_case``'s decision, not a submission.
``prepare_hr_case`` is ungated so it always runs and returns its status;
``submit_hr_case`` is gated ``always`` and is what writes to live ServiceNow.
This eval never approves that gate.

Environment variables (loaded from backend/agent/.env)
──────────────────────────────────────────────────────
    HR_CASE_SERVER_URL / LANGGRAPH_DEV_URL / LANGGRAPH_URL   LangGraph server
    LANGGRAPH_GRAPH_NAME     assistant id (default: okta-one-orchestrator)
    HR_CASE_MAX_TURNS        max turns per example (default: 8)
    HR_CASE_TICKET_REQUEST   ticket ask appended to the opening turn (empty = off)
    LANGCHAIN_EVAL_PROJECT   LangSmith project for eval traces
    EVAL_RUN_ID              stable experiment suffix (default: timestamp)
    EVAL_API_URL             API host for the /auth/me context fetch
    EVAL_SESSION_COOKIE      okta1_session cookie (same as --session-cookie)
    TEST_USER_ID / TEST_REF_ID   fallbacks when no session cookie is given
    IDGW_BASE_URL            required for ref_id auto-refresh
    EVAL_RUN_LOG             run-log path (default: logs/runs.json)
    EVAL_RUN_LOG_MAX         records kept in the run log (default: 200)
    AWS_PROFILE / AWS_REGION / EVAL_FILLING_AGENT_MODEL   Bedrock filling agent

Exit codes
──────────
    0   all evaluators met their thresholds (or nothing to re-run)
    1   at least one evaluator failed its threshold
    2   infrastructure error (auth, server unreachable, bad arguments)
    130 interrupted
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# ── Resolve paths and load .env ──────────────────────────────────────────────
# Walk up to the `evals` package root rather than counting parents, so this
# survives the package being nested deeper.
_evals_root = next(p for p in Path(__file__).resolve().parents if p.name == "evals")
_agent_dir = _evals_root.parent  # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from evals.user_context import DEFAULT_EVAL_API_URL, fetch_user_context  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.combine import combine_split_experiments  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.download import download as download_experiment  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.examples import load_examples  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.rerun import rerun_failed_rows  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.runner import run_eval  # noqa: E402
from evals.mcp.servicenow.src.langsmith.runlog import format_runs, log_run, read_runs, run_log_path  # noqa: E402
from evals.mcp.servicenow.src.langsmith.splitsets import latest_split_set  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.suite import print_score_table, select as select_evaluators  # noqa: E402
from evals.mcp.servicenow.hr_case.src.langsmith.config import (  # noqa: E402
    DATASET_ALIASES,
    DEFAULT_DATASET,
    DEFAULT_SEED,
    LOGS_DIR,
    RERUN_FEEDBACKS,
    RESULTS_DIR,
    dataset_family_matcher,
    is_hr_case_dataset,
    resolve_dataset,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="HR Case eval runner — LangSmith datasets, experiments, re-runs.",
    )
    parser.add_argument(
        "--dataset", default=DEFAULT_DATASET,
        help=f"LangSmith dataset name, or the alias "
             f"{'/'.join(sorted(DATASET_ALIASES))} (default: {DEFAULT_DATASET})",
    )
    parser.add_argument(
        "--evaluators", nargs="+", default=None,
        help="Run only evaluators whose name contains one of these strings "
             "(e.g. --evaluators outcome category). Errors if nothing matches.",
    )
    parser.add_argument(
        "--split", default=None, metavar="SPEC",
        help="Run only part of the dataset, as equal-sized contiguous parts: "
             "p1/3, p2/4, or several at once (p1,p2/4). The /N is the number of "
             "parts and defaults to 3. Each invocation lands as its own "
             "experiment; combine them afterwards with --merge-experiments. Use "
             "this to fit a run inside the ref_id window (~15 min).",
    )
    parser.add_argument(
        "--merge-experiments", dest="merge_experiments", nargs="+", default=None,
        metavar="EXPERIMENT_ID",
        help="Combine split experiments into a single experiment with one "
             "full-dataset score. Nothing is re-executed or re-graded — the "
             "existing feedback rows are copied into the new view. Pass a "
             f"dataset ({'/'.join(sorted(DATASET_ALIASES))} or a full name) to "
             "merge its latest complete split set, refusing if a part is "
             "missing; or 'last:N' for the N most recent split runs; or "
             "explicit experiment ids.",
    )
    parser.add_argument(
        "--list-runs", dest="list_runs", nargs="?", type=int, const=20, default=None,
        metavar="N",
        help="Print the local run log (experiment ids, splits, scores) and exit. "
             f"Defaults to the last 20. Log file: {run_log_path(LOGS_DIR)}",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Cap the run to a random subset of this size. Each row drives real "
             "MCP calls, so use --limit 1 to smoke auth/ref_id/tool health before "
             "a full run. Reproducible for a given --seed. Applied within --split "
             "when both are given.",
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED,
        help=f"Seed for --limit sampling (default: {DEFAULT_SEED}). Vary it to draw "
             "a different subset of the same size.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=None,
        help="Max concurrent examples (default: 4). Raise to finish large runs "
             "inside the ~60-min auth-token window.",
    )
    parser.add_argument(
        "--max-turns", dest="max_turns", type=int, default=None, metavar="N",
        help="Max conversation turns per example (default: HR_CASE_MAX_TURNS or 8).",
    )
    parser.add_argument(
        "--server-url", dest="server_url", default=None,
        help="LangGraph server URL (default: HR_CASE_SERVER_URL / LANGGRAPH_DEV_URL "
             "/ LANGGRAPH_URL / http://localhost:2024).",
    )
    parser.add_argument(
        "--assistant-id", dest="assistant_id", default=None,
        help="LangGraph assistant/graph name (default: LANGGRAPH_GRAPH_NAME or "
             "okta-one-orchestrator).",
    )
    parser.add_argument(
        "--api-url", default=os.environ.get("EVAL_API_URL", DEFAULT_EVAL_API_URL),
        help=f"API host used to fetch the /auth/me user context "
             f"(default: {DEFAULT_EVAL_API_URL}).",
    )
    parser.add_argument(
        "--session-cookie", default=os.environ.get("EVAL_SESSION_COOKIE"),
        help="okta1_session cookie value. Supplies a real user context (ref_id for "
             "the ServiceNow MCP tools) and enables ref_id auto-refresh so "
             "multi-hour runs don't die on a stale ref_id.",
    )
    parser.add_argument(
        "--download-experiment", default=None, metavar="EXPERIMENT_ID",
        help="Download all runs + evaluator feedback for a LangSmith experiment id "
             "as JSON, then exit (no eval is run).",
    )
    parser.add_argument(
        "--output-dir", default=None, metavar="DIR",
        help=f"Directory for --download-experiment output (default: {RESULTS_DIR}).",
    )
    parser.add_argument(
        "--rerun-experiment", default=None, metavar="EXPERIMENT_ID",
        help="Re-execute the rows of this experiment whose evaluator feedback "
             "matches any --rerun-feedback, then merge the re-run with the source "
             "experiment's other rows into a new full-dataset experiment.",
    )
    parser.add_argument(
        "--rerun-feedback", nargs="+", default=list(RERUN_FEEDBACKS), metavar="COMMENT",
        help="Feedback comment substring(s) identifying rows to re-run; a row "
             "matches if any is contained in its feedback comment (default: "
             + " | ".join(repr(c) for c in RERUN_FEEDBACKS) + ").",
    )
    parser.add_argument(
        "--rerun-list-only", action="store_true",
        help="With --rerun-experiment, only list the matching rows; don't re-execute.",
    )
    return parser


def _run_dataset_eval(cli: argparse.Namespace) -> bool:
    """Run the eval for one dataset; returns True when all thresholds are met."""
    dataset_name = resolve_dataset(cli.dataset)
    if not is_hr_case_dataset(dataset_name):
        raise RuntimeError(
            f"'{dataset_name}' is not an HR-case dataset. This runner only grades "
            f"HR-case rows; use `python -m evals.run_local --dataset {dataset_name}` "
            "for the general suites."
        )

    evaluators = select_evaluators(cli.evaluators)
    eval_context = fetch_user_context(cli.api_url, cli.session_cookie)
    print(f"[hr_case] User context   : user_id={eval_context.get('user_id') or '?'}")

    examples = load_examples(dataset_name, cli.limit, cli.seed, split=cli.split)
    if not examples:
        print(f"[hr_case] No examples found in '{dataset_name}' — upload it first:\n"
              f"          ./.venv/bin/python -m evals.datasets.create {dataset_name}")
        return True

    outcome = run_eval(
        dataset_name,
        examples=examples,
        eval_context=eval_context,
        session_cookie=cli.session_cookie,
        evaluators=evaluators,
        concurrency=cli.concurrency,
        server_url=cli.server_url,
        assistant_id=cli.assistant_id,
        max_turns=cli.max_turns,
    )

    note = outcome.note
    if cli.split:
        split_note = (f"  --split {cli.split}: this score covers the split only, "
                      "not the full dataset")
        note = f"{note}\n{split_note}" if note else split_note
    passed = print_score_table(outcome.scores, note=note)
    print(f"[hr_case] Experiment: {outcome.experiment_name}")
    if outcome.experiment_id:
        print(f"[hr_case] Experiment id: {outcome.experiment_id}")

    logged = log_run(
        LOGS_DIR,
        kind="split" if cli.split else "run",
        experiment_id=outcome.experiment_id,
        experiment_name=outcome.experiment_name,
        dataset=dataset_name,
        split=cli.split,
        rows=outcome.total,
        scores=outcome.scores,
        passed=passed,
        log_prefix="[hr_case]",
    )
    if logged:
        print(f"[hr_case] Logged to: {logged}")

    if outcome.experiment_id:
        if cli.split:
            print("[hr_case] Run the remaining split(s), then combine them with:\n"
                  "          python -m evals.mcp.servicenow.hr_case.run_hr_case "
                  "--merge-experiments last:N")
        if outcome.agent_errors:
            print("[hr_case] Re-run the skipped rows with:\n"
                  f"          python -m evals.mcp.servicenow.hr_case.run_hr_case "
                  f"--rerun-experiment {outcome.experiment_id}")
    return passed


def _dataset_row_count(dataset_name: str) -> int | None:
    """Example count for a dataset, or None if LangSmith can't be reached.

    Used only to tell you whether the parts actually cover the dataset. A
    lookup failure must not block a merge whose parts are all present.
    """
    try:
        from langsmith import Client  # noqa: PLC0415
        return int(Client().read_dataset(dataset_name=dataset_name).example_count or 0)
    except Exception:  # noqa: BLE001 - advisory only
        return None


def _resolve_split_set(token: str) -> list[str]:
    """Resolve a dataset name/alias to the ids of its latest complete split set.

    Prints the preflight table either way, so a refusal tells you *which* part is
    missing rather than just that something is.
    """
    split_set = latest_split_set(read_runs(LOGS_DIR), dataset_family_matcher(token))
    if split_set is None:
        raise RuntimeError(
            f"--merge-experiments {token}: no split runs for '{token}' in the log. "
            f"Run the parts first (--dataset {token} --split p1/4), or pass "
            "experiment ids explicitly. See --list-runs."
        )

    print(f"[hr_case] Latest split set for '{token}':")
    for line in split_set.describe(
        expected_rows=_dataset_row_count(split_set.dataset)
    ).splitlines():
        print(f"[hr_case]   {line}")

    if not split_set.complete:
        missing = ", ".join(f"p{i}/{split_set.total}" for i in split_set.missing)
        raise RuntimeError(
            f"--merge-experiments {token}: the split set is incomplete — "
            f"{missing} never ran. Nothing was merged. Run the missing part(s) "
            f"with:\n          python -m evals.mcp.servicenow.hr_case.run_hr_case "
            f"--dataset {split_set.dataset} "
            f"--split {','.join(f'p{i}' for i in split_set.missing)}/{split_set.total}"
        )

    ids = split_set.experiment_ids
    if len(ids) < 2:
        raise RuntimeError(
            f"--merge-experiments {token}: the whole dataset ran as one "
            f"experiment ({ids[0] if ids else 'none'}) — there is nothing to "
            "merge. It is already a full-dataset score."
        )
    return ids


def _resolve_merge_ids(tokens: list[str]) -> list[str]:
    """Expand a ``--merge-experiments`` argument list.

    Three forms, in the order you reach for them:

    * a dataset name or alias (``train``, ``hr-case-test-v4``) — the latest
      complete split set for it, refusing before it creates anything if a part
      is missing. This is the everyday form.
    * ``last:N`` — the N most recent split runs, whatever dataset they belong
      to. Only correct when those N really were the last thing you ran;
      interleaving train and test parts (as a cookie-refresh session does)
      makes it pick parts of both, which ``combine_experiments`` then refuses.
    * explicit experiment ids.
    """
    if len(tokens) == 1 and tokens[0].lower().startswith("last:"):
        count_text = tokens[0].split(":", 1)[1]
        if not count_text.isdigit() or int(count_text) < 2:
            raise RuntimeError(
                f"--merge-experiments {tokens[0]}: N must be a number >= 2"
            )
        count = int(count_text)
        runs = [
            r for r in read_runs(LOGS_DIR)
            if r.get("kind") == "split" and r.get("experiment_id")
        ]
        if len(runs) < count:
            raise RuntimeError(
                f"--merge-experiments last:{count} needs {count} logged split "
                f"run(s); the log has {len(runs)}. Run --list-runs to see them."
            )
        picked = runs[-count:]
        print(f"[hr_case] last:{count} resolved to:")
        for record in picked:
            print(f"[hr_case]   {record['experiment_id']}  "
                  f"({record.get('dataset')} {record.get('split') or '-'})")
        return [str(r["experiment_id"]) for r in picked]

    # A single token that isn't a UUID is a dataset: ids are the explicit form,
    # so anything else is the name of something you ran.
    if len(tokens) == 1 and not _looks_like_experiment_id(tokens[0]):
        return _resolve_split_set(tokens[0])

    return tokens


def _looks_like_experiment_id(token: str) -> bool:
    """Whether a token is a UUID rather than a dataset name."""
    import uuid  # noqa: PLC0415
    try:
        uuid.UUID(token)
    except ValueError:
        return False
    return True


def main() -> None:
    cli = _build_parser().parse_args()

    if cli.session_cookie:
        cli.session_cookie = cli.session_cookie.strip().strip('"').strip("'")

    verbs = [
        name for name, value in (
            ("--download-experiment", cli.download_experiment),
            ("--rerun-experiment", cli.rerun_experiment),
            ("--merge-experiments", cli.merge_experiments),
        ) if value
    ]
    if len(verbs) > 1:
        print(f"[hr_case] {', '.join(verbs)} are separate verbs; pass only one.")
        sys.exit(2)
    if cli.merge_experiments and cli.split:
        print("[hr_case] --split runs a dataset; --merge-experiments combines "
              "finished runs. Pass only one.")
        sys.exit(2)

    try:
        if cli.list_runs is not None:
            print(f"[hr_case] Run log: {run_log_path(LOGS_DIR)}")
            print(format_runs(read_runs(LOGS_DIR), limit=cli.list_runs))
            sys.exit(0)

        if cli.download_experiment:
            download_experiment(cli.download_experiment, cli.output_dir)
            sys.exit(0)

        if cli.merge_experiments:
            ids = _resolve_merge_ids(cli.merge_experiments)
            if len(ids) < 2:
                print(f"[hr_case] --merge-experiments needs at least 2 experiment "
                      f"ids. Pass a dataset "
                      f"({'/'.join(sorted(DATASET_ALIASES))}) to resolve a split "
                      f"set, or last:N with N >= 2.")
                sys.exit(2)
            outcome = combine_split_experiments(ids)
            logged = log_run(
                LOGS_DIR,
                kind="combined",
                experiment_id=outcome.merged_id,
                experiment_name=outcome.merged_name,
                dataset=outcome.dataset,
                rows=outcome.rows,
                scores=outcome.scores,
                passed=outcome.passed,
                url=outcome.url,
                combined_from=ids,
                extra={"duplicates_dropped": outcome.duplicates},
                log_prefix="[combine]",
            )
            if logged:
                print(f"[combine] Logged to: {logged}")
            sys.exit(0 if outcome.passed else 1)

        if cli.rerun_experiment:
            outcome = rerun_failed_rows(
                cli.rerun_experiment,
                eval_context=fetch_user_context(cli.api_url, cli.session_cookie),
                feedback_comments=cli.rerun_feedback,
                session_cookie=cli.session_cookie,
                limit=cli.limit,
                concurrency=cli.concurrency,
                server_url=cli.server_url,
                assistant_id=cli.assistant_id,
                max_turns=cli.max_turns,
                list_only=cli.rerun_list_only,
            )
            if outcome.merged_id:
                logged = log_run(
                    LOGS_DIR,
                    kind="rerun",
                    experiment_id=outcome.merged_id,
                    experiment_name=outcome.merged_name,
                    passed=outcome.passed,
                    combined_from=[cli.rerun_experiment],
                    extra={"rows_rerun": outcome.rerun},
                    log_prefix="[rerun]",
                )
                if logged:
                    print(f"[rerun] Logged to: {logged}")
            sys.exit(0 if outcome.passed else 1)

        sys.exit(0 if _run_dataset_eval(cli) else 1)

    except KeyboardInterrupt:
        print("\n[hr_case] Interrupted.")
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: map to exit code 2
        print(f"\n[hr_case] Infrastructure error: {exc}")
        sys.exit(2)


if __name__ == "__main__":
    main()
