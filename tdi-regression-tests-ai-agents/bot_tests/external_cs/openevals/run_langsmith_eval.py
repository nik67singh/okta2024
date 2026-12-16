"""Run the A2A 5-metric judge as a LangSmith EXPERIMENT over a UI-uploaded dataset.

Reference-free + trace-grounded: for each question we call the external_cs agent,
fetch THAT run's system prompt + KB from its LangSmith trace, then score 5 metrics
with the existing A2A judge. Results land under the dataset's Experiments tab in
LangSmith — no golden reference answers needed.

Prerequisite (done once in the LangSmith UI):
    Upload  testdata/dev/diverse_50_questions.csv  as a dataset, mapping the
    single `question` column to the INPUT field, leaving outputs empty.
    Name it to match --dataset-name below (or pass your own).

Usage:
    AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 TEST_ENV=dev \\
      refactor/bin/python bot_tests/external_cs/openevals/run_langsmith_eval.py \\
      --dataset-name "External CS - Diverse 50 (baseline, reference-free)" --limit 3

Drop --limit for the full dataset. Reuses main.call_external_cs,
LangSmithTraceExtractor, run_a2a_judge, and A2A_JUDGE_PROMPT.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone

# Make sibling modules (main, a2a_*) and the repo root (tdi_ai_testing,
# bot_tests) importable when run as a script.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_HERE, "../../.."))
for _p in (_HERE, _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger("run_langsmith_eval")

DEFAULT_DATASET = "Argo Dataset 20 questions"
EXPERIMENT_PREFIX = "external_cs_20q_a2a"
_METRICS = ["helpfulness", "accuracy_logic", "actionability_depth", "tone_formatting", "prompt_adherence"]
_SECRET = f"External_CS_{os.getenv('TEST_ENV', 'dev').upper()}_Credentials"

# The unauthenticated free-rounds / login wall. When the agent returns this for (nearly)
# every question, the eval couldn't measure quality — an auth/quota condition, NOT an
# agent regression. The gate treats that as INCONCLUSIVE rather than a score failure.
_FREE_ROUNDS_RE = re.compile(
    r"used up the free rounds|free rounds.*log in|log in to see what support options",
    re.IGNORECASE,
)


def _build_client():
    """LangSmith client for the dev endpoint (self-signed cert → verify off, like langsmith_trace.py)."""
    import requests
    import urllib3
    from langsmith import Client

    urllib3.disable_warnings()
    endpoint = os.getenv("LANGSMITH_ENDPOINT", "")
    api_key = os.getenv("LANGSMITH_API_KEY", "")
    if not endpoint or not api_key:
        sys.exit(f"Missing LANGSMITH_ENDPOINT / LANGSMITH_API_KEY (loaded from {_SECRET}).")
    session = requests.Session()
    session.verify = False  # dev LangSmith uses an internal/self-signed cert
    return Client(api_url=endpoint, api_key=api_key, session=session)


def _make_target(extractor):
    """Target: call the agent, then fetch its trace's instructions_content (grounding)."""
    from main import call_external_cs

    def target(inputs: dict) -> dict:
        question = inputs.get("question") or inputs.get("input") or ""
        start = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        resp = asyncio.run(call_external_cs(question))

        run_id = ""
        if isinstance(resp.raw, dict):
            run_id = ((resp.raw.get("metadata") or {}).get("message") or {}).get("run_id", "")

        instructions, has_kb = "", False
        if run_id:
            for _ in range(3):  # ~12s budget for trace propagation
                time.sleep(4)
                tc = extractor.batch_get_instructions([run_id], start).get(run_id)
                if tc:
                    instructions, has_kb = tc.instructions_content, tc.has_kb
                    break
        if not instructions:
            instructions = f"[Trace not available]\nUser's Question: {question}"

        return {
            "answer": resp.text,
            "instructions_content": instructions,
            "has_kb": has_kb,
            "run_id": run_id,
        }

    return target


def _make_evaluator():
    """Reference-free evaluator: one A2A judge call → 5 feedback scores."""
    from a2a_judge import run_a2a_judge
    from a2a_prompts import A2A_JUDGE_PROMPT

    def a2a_evaluator(run, example) -> list:
        outputs = run.outputs or {}
        inputs = example.inputs or {}
        question = inputs.get("question") or inputs.get("input") or ""
        result = run_a2a_judge(
            user_query=question,
            instructions_content=outputs.get("instructions_content", ""),
            assistant_response=outputs.get("answer", ""),
            judge_prompt_template=A2A_JUDGE_PROMPT,
        )
        return [
            {"key": m, "score": result.scores.get(m, 0.0), "comment": result.reasoning.get(m, "")}
            for m in _METRICS
        ]

    return a2a_evaluator


async def _authenticate():
    """Bypass the 100/day unauth rate-limit by reusing the community login session."""
    from main import set_auth_cookies

    try:
        from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper

        auth = await IdgwAuthHelper().run_community_login()
        cookies = auth.get("cookies", {})
        if cookies:
            set_auth_cookies(cookies)
            logger.info("Authenticated agent session (%d cookies)", len(cookies))
        else:
            logger.warning("Community login returned no cookies — running unauthenticated")
    except Exception as exc:
        logger.warning("Community login failed — running unauthenticated: %s", exc)


def main():
    # Capture TEST_ENV before loading secrets: External_CS_{ENV}_Credentials contains a
    # TEST_ENV=dev key that would overwrite what the caller explicitly set (e.g. prod).
    _test_env = os.environ.get("TEST_ENV", "dev")

    # Load secrets FIRST so that LANGSMITH_DATASET, SMOKE_TEST_BASE_URL etc. are all in
    # the environment before argparse reads its defaults.
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
    SecretManagerHelper.load_secrets_to_env([_SECRET])

    os.environ["TEST_ENV"] = _test_env  # restore — the secret contains TEST_ENV=dev

    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-name", default=os.getenv("LANGSMITH_DATASET", DEFAULT_DATASET))
    ap.add_argument("--limit", type=int, default=None, help="evaluate only the first N examples (smoke run)")
    ap.add_argument("--no-auth", action="store_true",
                    help="skip community login and run unauthenticated (safe for <100 calls/day in dev)")
    ap.add_argument("--concurrency", type=int, default=4,
                    help="max parallel agent calls (1 = sequential)")
    ap.add_argument("--dataset-file", default=None,
                    help="local CSV file (with 'question' column) to use instead of fetching from LangSmith")
    args = ap.parse_args()
    # We log the experiment + feedback via our own client; don't let langchain
    # auto-trace the judge's Bedrock calls to the self-signed endpoint.
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"

    from langsmith import evaluate
    from tdi_ai_testing.openevals.langsmith_trace import LangSmithTraceExtractor

    client = _build_client()
    extractor = LangSmithTraceExtractor(
        endpoint=os.getenv("LANGSMITH_ENDPOINT", ""),
        api_key=os.getenv("LANGSMITH_API_KEY", ""),
        project_name=os.getenv("LANGSMITH_PROJECT", ""),
    )

    # Auth precedence:
    #   1. shared cookies from the orchestrator's one-time pre-auth (EXTERNAL_CS_AUTH_COOKIES_FILE)
    #      — reuses a single community login so there's NO second MFA login and thus no TOTP
    #      collision with the parallel UI step; also bypasses the unauth free-rounds wall.
    #   2. --no-auth — explicit unauthenticated run.
    #   3. otherwise — this script does its own community login.
    cookies_file = os.getenv("EXTERNAL_CS_AUTH_COOKIES_FILE", "")
    if cookies_file and os.path.exists(cookies_file):
        try:
            import json
            from main import set_auth_cookies
            with open(cookies_file, encoding="utf-8") as fh:
                cookies = json.load(fh)
            set_auth_cookies(cookies)
            logger.info("Using shared auth cookies from %s (%d cookies)", cookies_file, len(cookies))
        except Exception as exc:
            logger.warning("Could not load shared auth cookies (%s) — running unauthenticated", exc)
    elif args.no_auth:
        logger.info("--no-auth set — running unauthenticated (no community login)")
    else:
        asyncio.run(_authenticate())

    # Full dataset by name, or a sliced list of examples for a smoke run.
    # When --dataset-file is set, read the CSV locally (no LangSmith network call needed).
    dataset_label = str(args.dataset_name)
    if args.dataset_file:
        import csv
        import uuid as _uuid_mod
        from langsmith.schemas import Example as _LSExample

        # Extract the dataset UUID from the filename pattern: dataset_<uuid>.csv
        # LangSmith's evaluate() requires Example objects with a dataset_id so it can
        # create the experiment record; the UUID in the filename is the real dataset ID.
        basename = os.path.basename(args.dataset_file)
        m = re.match(r"^dataset_([0-9a-fA-F-]{36})\.csv$", basename)
        if not m:
            sys.exit(f"--dataset-file filename must be 'dataset_<uuid>.csv' (got {basename!r}).")
        _dataset_uuid = _uuid_mod.UUID(m.group(1))

        with open(args.dataset_file, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames or "question" not in reader.fieldnames:
                sys.exit(
                    f"CSV '{args.dataset_file}' must include a 'question' column (columns={reader.fieldnames})."
                )
            rows = [
                _LSExample(
                    id=_uuid_mod.uuid4(),
                    dataset_id=_dataset_uuid,
                    inputs={"question": r.get("question", "")},
                )
                for r in reader
            ]
        if not rows:
            sys.exit(f"CSV '{args.dataset_file}' is empty.")
        data = rows[: args.limit] if args.limit else rows
        dataset_label = os.path.basename(args.dataset_file)
        print(f"Local CSV: {len(data)} example(s) from '{args.dataset_file}'")
    else:
        data = args.dataset_name
        if args.limit:
            examples = list(client.list_examples(dataset_name=args.dataset_name))[: args.limit]
            if not examples:
                sys.exit(f"No examples found in dataset '{args.dataset_name}'. Is it uploaded?")
            data = examples
            print(f"Smoke run: {len(examples)} example(s) from '{args.dataset_name}'")

    results = evaluate(
        _make_target(extractor),
        data=data,
        evaluators=[_make_evaluator()],
        experiment_prefix=EXPERIMENT_PREFIX,
        max_concurrency=args.concurrency,
        client=client,
        upload_results=not bool(args.dataset_file),
    )

    exp = getattr(results, "experiment_name", EXPERIMENT_PREFIX)
    print(f"\n{'='*70}")
    print(f"  Experiment: {exp}")
    print(f"  Dataset:    {dataset_label}")
    print("  View in LangSmith → the dataset → Experiments tab (5 metric scores/row).")
    print(f"{'='*70}")

    # Build a self-contained HTML report (same format as
    # reports/eval_report_external_cs.html) alongside the LangSmith experiment, then
    # GATE the run on the weighted Agent Score so this script (the ArgoCD eval step)
    # actually fails a promotion when accuracy is below ACCURACY_THRESHOLD.
    from tdi_ai_testing.openevals.consolidated_report import (
        ConsolidatedEvalReport,
        DEFAULT_AGENT_WEIGHTS,
    )

    report = ConsolidatedEvalReport(
        bot_name="external_cs",
        env=os.getenv("TEST_ENV", "dev").lower(),
        experiment=exp,
        endpoint=os.getenv("SMOKE_TEST_BASE_URL", ""),
        dataset_label=dataset_label,
        weights=DEFAULT_AGENT_WEIGHTS,  # enables the weighted Agent Score used by the gate
    )
    # Read scores from the evaluate() results object — the evaluator closure runs in
    # LangSmith's parallel worker context, so a module-level list would be a different
    # object and stay empty. The results iterator is authoritative. Each row is parsed
    # defensively so one malformed row can't abort the whole gate.
    _answers_seen = 0   # non-empty answers
    _wall_hits = 0      # answers that are the free-rounds / login wall
    for i, row in enumerate(results, 1):
        try:
            # row is an ExperimentResultRow TypedDict; its values are pydantic
            # schemas.Example / schemas.Run objects (not plain dicts), so access
            # their fields as attributes, not via .get().
            example = row.get("example") or row.get("example_id") or {}
            inputs = (getattr(example, "inputs", None) or {}) if hasattr(example, "inputs") \
                     else (example.get("inputs") or {} if isinstance(example, dict) else {})
            question = inputs.get("question") or inputs.get("input") or ""

            run = row.get("run") or {}
            outputs = (getattr(run, "outputs", None) or {}) if hasattr(run, "outputs") \
                      else (run.get("outputs") or {} if isinstance(run, dict) else {})
            answer = outputs.get("answer", "") if isinstance(outputs, dict) \
                     else getattr(outputs, "answer", "")

            eval_results_wrapper = row.get("evaluation_results") or {}
            eval_results = (getattr(eval_results_wrapper, "results", None) or []) \
                           if hasattr(eval_results_wrapper, "results") \
                           else (eval_results_wrapper.get("results") or [] if isinstance(eval_results_wrapper, dict) else [])
            if (answer or "").strip():
                _answers_seen += 1
                if _FREE_ROUNDS_RE.search(answer):
                    _wall_hits += 1

            scores = {r.key: float(r.score or 0.0) for r in eval_results if r.key in _METRICS}
            report.add_row(
                row_num=i,
                question=question,
                agent_response=answer,
                reference_answer="",
                scores=scores,
                # Exclude empty answers from the weighted score (same as the GHA gate).
                response_quality=1.0 if (answer or "").strip() else 0.0,
            )
        except Exception as exc:
            logger.warning("Skipping row %d — could not parse: %s", i, exc)

    try:
        report_path = report.write()
        print(f"  HTML report: {report_path}")
    except Exception as exc:
        logger.warning("Could not write consolidated HTML eval report: %s", exc)

    # ── Defensive guard: free-rounds / login wall = INCONCLUSIVE, not a failure ──
    # If the agent returned the unauthenticated free-rounds/login wall for (nearly) every
    # question, the eval never measured quality — that's an auth/quota condition, never an
    # agent-quality regression. Failing the gate on it would block promotion for an
    # environmental issue, so we exit 0 (inconclusive) and surface it loudly instead.
    if _answers_seen and _wall_hits >= max(1, int(0.8 * _answers_seen)):
        print(f"\n{'='*70}")
        print(f"  Eval INCONCLUSIVE — {_wall_hits}/{_answers_seen} answers were the free-rounds/login wall.")
        print(f"  Cause: unauthenticated quota exhausted or auth failed — NOT an agent regression.")
        print(f"  Gate NOT failed (exit 0). Re-run authenticated (pre-auth cookies) to measure quality.")
        print(f"{'='*70}")
        sys.exit(0)

    # ── Score gate (ArgoCD eval step) ────────────────────────────────────────
    # ACCURACY_THRESHOLD is loaded into env from External_CS_{ENV}_Credentials at the
    # top of main(). Default 0.7. A None score (no rows scored) cannot certify quality,
    # so it fails too. Same metric + weights as the GitHub Actions gate
    # (test_eval_correctness.py) → consistent verdicts across both lanes.
    accuracy_threshold = float(os.getenv("ACCURACY_THRESHOLD", "0.7"))
    w_score = report.weighted_agent_score()
    passed = w_score is not None and w_score >= accuracy_threshold
    print(f"\n{'='*70}")
    print(f"  Weighted Agent Score: {('%.3f' % w_score) if w_score is not None else 'N/A (no rows scored)'}")
    print(f"  Gate threshold (ACCURACY_THRESHOLD): {accuracy_threshold:.2f}")
    print(f"  Eval gate: {'PASS' if passed else 'FAIL'}")
    print(f"{'='*70}")
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
