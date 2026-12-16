"""
IT Case LangSmith eval runner — the LangSmith front-end for the IT
ticket-routing flow. Drives a LangSmith dataset through the conversation
engine in ``src/core/``, grades it with the four deterministic ``it_case_*``
evaluators, and lands the result in a LangSmith experiment.

Three verbs, one entry point:

    # Run the eval
    python -m evals.mcp.servicenow.it_case.run_it_case
    python -m evals.mcp.servicenow.it_case.run_it_case --dataset train --limit 1
    python -m evals.mcp.servicenow.it_case.run_it_case --session-cookie <cookie>

    # Score only rows whose RITM-vs-INC label is settled
    python -m evals.mcp.servicenow.it_case.run_it_case --exclude-ambiguous

    # Download an experiment's rows + evaluator feedback as JSON
    python -m evals.mcp.servicenow.it_case.run_it_case --download-experiment <id>
    python -m evals.mcp.servicenow.it_case.run_it_case --download-experiment <id> \
        --output-dir /tmp/it-case

    # Re-run the rows that errored out, then merge into a full-dataset experiment
    python -m evals.mcp.servicenow.it_case.run_it_case --rerun-experiment <id>
    python -m evals.mcp.servicenow.it_case.run_it_case --rerun-experiment <id> \
        --rerun-list-only

No ServiceNow incidents are created
────────────────────────────────────
The graded signal is ``prepare_it_case``'s decision, not an actual incident
creation. ``prepare_it_case`` is ungated so it always runs and returns its
status; ``create_incident`` is gated ``always`` and is what writes to live
ServiceNow. This eval never approves that gate.

Environment variables (loaded from backend/agent/.env)
──────────────────────────────────────────────────────
    IT_CASE_SERVER_URL / LANGGRAPH_DEV_URL / LANGGRAPH_URL   LangGraph server
    LANGGRAPH_GRAPH_NAME     assistant id (default: okta-one-orchestrator)
    IT_CASE_MAX_TURNS        max turns per example (default: 8)
    LANGCHAIN_EVAL_PROJECT   LangSmith project for eval traces
    EVAL_RUN_ID              stable experiment suffix (default: timestamp)
    EVAL_API_URL             API host for the /auth/me context fetch
    EVAL_SESSION_COOKIE      okta1_session cookie (same as --session-cookie)
    TEST_USER_ID / TEST_REF_ID   fallbacks when no session cookie is given
    IDGW_BASE_URL            required for ref_id auto-refresh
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
_evals_root = next(p for p in Path(__file__).resolve().parents if p.name == "evals")
_agent_dir = _evals_root.parent  # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from evals.user_context import DEFAULT_EVAL_API_URL, fetch_user_context  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.download import download as download_experiment  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.examples import load_examples  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.rerun import rerun_failed_rows  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.runner import run_eval  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.suite import print_score_table, select as select_evaluators  # noqa: E402
from evals.mcp.servicenow.it_case.src.langsmith.config import (  # noqa: E402
    DATASET_ALIASES,
    DEFAULT_DATASET,
    DEFAULT_SEED,
    RERUN_FEEDBACKS,
    RESULTS_DIR,
    is_it_case_dataset,
    resolve_dataset,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="IT Case eval runner — LangSmith datasets, experiments, re-runs.",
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
        "--limit", type=int, default=None,
        help="Cap the run to a random subset of this size. Each row drives real "
             "MCP calls, so use --limit 1 to smoke auth/ref_id/tool health before "
             "a full run. Reproducible for a given --seed.",
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED,
        help=f"Seed for --limit sampling (default: {DEFAULT_SEED}). Vary it to draw "
             "a different subset of the same size.",
    )
    parser.add_argument(
        "--exclude-ambiguous", dest="exclude_ambiguous", action="store_true",
        help="Skip rows flagged ambiguous_question=true — the RITM-vs-INC labels "
             "still awaiting adjudication by the IT POC. Scoring them as failures "
             "understates accuracy, since prepare_it_case answered consistently "
             "and it is the label that is disputed. Needs a v2 dataset; v1 has the "
             "flag false on every row.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=None,
        help="Max concurrent examples (default: 4). Raise to finish large runs "
             "inside the ~60-min auth-token window.",
    )
    parser.add_argument(
        "--max-turns", dest="max_turns", type=int, default=None, metavar="N",
        help="Max conversation turns per example (default: IT_CASE_MAX_TURNS or 8).",
    )
    parser.add_argument(
        "--server-url", dest="server_url", default=None,
        help="LangGraph server URL (default: IT_CASE_SERVER_URL / LANGGRAPH_DEV_URL "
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
        help="okta1_session cookie value. Supplies a real user context and enables "
             "ref_id auto-refresh so multi-hour runs don't die on a stale ref_id.",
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
    if not is_it_case_dataset(dataset_name):
        raise RuntimeError(
            f"'{dataset_name}' is not an IT-case dataset. This runner only grades "
            f"IT-case rows; use `python -m evals.run_local --dataset {dataset_name}` "
            "for the general suites."
        )

    evaluators = select_evaluators(cli.evaluators)
    eval_context = fetch_user_context(cli.api_url, cli.session_cookie)
    print(f"[it_case] User context   : user_id={eval_context.get('user_id') or '?'}")

    examples = load_examples(
        dataset_name, cli.limit, cli.seed,
        exclude_ambiguous=cli.exclude_ambiguous,
    )
    if not examples:
        print(f"[it_case] No examples found in '{dataset_name}' — upload it first:\n"
              f"          ./.venv/bin/python -m evals.datasets.create {dataset_name}")
        # Nothing was graded — an empty input must not read as a passing run.
        return False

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

    passed = print_score_table(outcome.scores, note=outcome.note)
    print(f"[it_case] Experiment: {outcome.experiment_name}")
    if outcome.experiment_id:
        print(f"[it_case] Experiment id: {outcome.experiment_id}")
        if outcome.agent_errors:
            print("[it_case] Re-run the skipped rows with:\n"
                  f"          python -m evals.mcp.servicenow.it_case.run_it_case "
                  f"--rerun-experiment {outcome.experiment_id}")
    return passed


def main() -> None:
    cli = _build_parser().parse_args()

    if cli.session_cookie:
        cli.session_cookie = cli.session_cookie.strip().strip('"').strip("'")

    if cli.download_experiment and cli.rerun_experiment:
        print("[it_case] --download-experiment and --rerun-experiment are separate "
              "verbs; pass only one.")
        sys.exit(2)

    try:
        if cli.download_experiment:
            download_experiment(cli.download_experiment, cli.output_dir)
            sys.exit(0)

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
            sys.exit(0 if outcome.passed else 1)

        sys.exit(0 if _run_dataset_eval(cli) else 1)

    except KeyboardInterrupt:
        print("\n[it_case] Interrupted.")
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: map to exit code 2
        print(f"\n[it_case] Infrastructure error: {exc}")
        sys.exit(2)


if __name__ == "__main__":
    main()
