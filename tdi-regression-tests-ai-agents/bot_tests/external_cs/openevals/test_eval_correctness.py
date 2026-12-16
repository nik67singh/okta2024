"""External CS Bot — A2A judge quality gate test.

Uses the dev team's unified judge prompt (a2a.yaml) which scores all 5 quality
metrics in a single LLM call. Instructions_content (system prompt + KB articles)
is fetched from LangSmith traces — no reference answer needed.

Batch flow:
  Phase 1: Call agent for all rows, retry empty responses once
  Phase 2: Wait for LangSmith trace propagation (5s)
  Phase 3: Batch-fetch instructions_content from LangSmith
  Phase 4: Run A2A judge for each row (1 call per row → 5 scores)
  Phase 5: Compute score from traced rows only, show confidence

Usage:
    pytest bot_tests/external_cs/openevals/test_eval_correctness.py -v -s
    pytest bot_tests/external_cs/openevals/test_eval_correctness.py -v -s --limit=10
    pytest bot_tests/external_cs/openevals/test_eval_correctness.py -v -s --limit=20 --dataset=business
"""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone

import pytest

from tdi_ai_testing.types import AgentResponse
from tdi_ai_testing.openevals.geval import reset_judge_llm, _get_judge_llm
from a2a_judge import run_a2a_judge
from tdi_ai_testing.openevals.consolidated_report import (
    ConsolidatedEvalReport,
    DEFAULT_AGENT_WEIGHTS,
)
from a2a_prompts import A2A_JUDGE_PROMPT
from main import _NO_ANSWER_PREFIX

logger = logging.getLogger(__name__)


# The per-metric pass bar shown in the report and the hard gate are both driven by
# ACCURACY_THRESHOLD (read at runtime from the External_CS_{ENV}_Credentials secret),
# so DEV/UAT can carry different bars with no code change. See test_multi_evaluator.
# Metric weights come from the shared constant so this gate and the ArgoCD-lane gate
# (run_langsmith_eval.py) compute the same weighted Agent Score.
WEIGHTS = DEFAULT_AGENT_WEIGHTS


def _response_quality_score(text: str) -> float:
    if not text or not text.strip() or text.startswith(_NO_ANSWER_PREFIX):
        return 0.0
    return 1.0


def _confidence_label(traced: int, total_scored: int) -> str:
    if total_scored == 0:
        return "None"
    ratio = traced / total_scored
    if ratio >= 0.8:
        return "High"
    if ratio >= 0.3:
        return "Medium"
    return "Low"


@pytest.mark.openevals
@pytest.mark.asyncio
async def test_multi_evaluator(call_agent, eval_dataset, test_config, trace_extractor):
    """Batch eval: agent calls → LangSmith trace fetch → A2A judge."""
    reset_judge_llm()
    _get_judge_llm()

    # Single source of truth for the quality bar: the ACCURACY_THRESHOLD key in the
    # External_CS_{ENV}_Credentials secret (loaded into env by the autouse session
    # fixture before this test runs). Read here — not at module level — because the
    # secret isn't in the environment until that fixture fires. Defaults to 0.7.
    accuracy_threshold = float(os.getenv("ACCURACY_THRESHOLD", "0.7"))
    thresholds = {m: accuracy_threshold for m in WEIGHTS}

    experiment_id = f"qa-accuracy-{uuid.uuid4().hex[:8]}"
    report = ConsolidatedEvalReport(
        bot_name="external_cs",
        env=os.environ.get("TEST_ENV", "dev").lower(),
        experiment=experiment_id,
        endpoint=os.environ.get("SMOKE_TEST_BASE_URL", "https://ai-agents.dev.agents.okta.com/api"),
        dataset_label=f"Eval Dataset - {len(eval_dataset)} rows",
        thresholds=thresholds,
        weights=WEIGHTS,
    )

    # ── Phase 1: Call agent for all rows (retry empty once) ──────────────────
    batch_start = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    agent_results: list[dict] = []

    print(f"\n  Phase 1: Calling agent for {len(eval_dataset)} rows\n")

    for i, row in enumerate(eval_dataset, 1):
        question = row["input"]

        print(f"  [{i}/{len(eval_dataset)}] {question[:70]}...")
        response: AgentResponse = await call_agent(question)

        # Retry once if empty
        if _response_quality_score(response.text) == 0.0:
            print(f"    Empty response — retrying once...")
            await asyncio.sleep(2)
            response = await call_agent(question)

        run_id = ""
        if response.raw and isinstance(response.raw, dict):
            metadata = response.raw.get("metadata") or {}
            message = metadata.get("message") or {}
            run_id = message.get("run_id", "")

        agent_results.append({
            "row_num": i,
            "question": question,
            "response": response,
            "run_id": run_id,
        })

    # ── Phase 2: Wait for trace propagation ──────────────────────────────────
    print("\n  Phase 2: Waiting 5s for LangSmith trace propagation...")
    await asyncio.sleep(5)

    # ── Phase 3: Batch-fetch instructions_content ────────────────────────────
    run_ids = [r["run_id"] for r in agent_results if r["run_id"]]
    print(f"\n  Phase 3: Fetching {len(run_ids)} traces from LangSmith...")

    trace_map = trace_extractor.batch_get_instructions(
        run_ids=run_ids,
        batch_start_time=batch_start,
    )
    print(f"    Found: {len(trace_map)}/{len(run_ids)} traces")

    # ── Phase 4: A2A Judge ───────────────────────────────────────────────────
    empty_count = 0
    traced_count = 0
    fallback_count = 0

    print(f"\n  Phase 4: Running A2A judge\n")

    for result in agent_results:
        i = result["row_num"]
        question = result["question"]
        response = result["response"]
        run_id = result["run_id"]

        rq_score = _response_quality_score(response.text)
        if rq_score == 0.0:
            empty_count += 1
            print(f"  [{i}] EMPTY/ERROR response (excluded from scoring)")
            report.add_row(
                row_num=i,
                question=question,
                agent_response=response.text,
                reference_answer="",
                scores={e: 0.0 for e in thresholds},
                response_quality=0.0,
            )
            continue

        # Get instructions_content from LangSmith trace
        trace_content = trace_map.get(run_id)
        has_trace = False
        if trace_content:
            instructions_content = trace_content.instructions_content
            has_trace = True
            traced_count += 1
            print(f"  [{i}] LangSmith trace: {len(instructions_content)} chars (kb={trace_content.has_kb})")
        else:
            instructions_content = f"[Trace not available]\nUser's Question: {question}"
            fallback_count += 1
            print(f"  [{i}] LangSmith trace: NOT FOUND (using fallback)")

        judge_result = run_a2a_judge(
            user_query=question,
            instructions_content=instructions_content,
            assistant_response=response.text,
            judge_prompt_template=A2A_JUDGE_PROMPT,
        )
        row_scores = judge_result.scores

        report.add_row(
            row_num=i,
            question=question,
            agent_response=response.text,
            reference_answer="traced" if has_trace else "fallback",
            scores=row_scores,
            response_quality=rq_score,
        )

        scores_str = " | ".join(f"{k}={v:.2f}" for k, v in row_scores.items())
        print(f"    {scores_str}")

    # ── Phase 5: Compute scores + report ─────────────────────────────────────
    total_scored = traced_count + fallback_count
    confidence = _confidence_label(traced_count, total_scored)

    # Compute weighted score from traced rows only (if available), else all scored rows
    scored_rows = [r for r in report._rows if r["response_quality"] > 0.0]
    traced_rows = [r for r in scored_rows if r["reference_answer"] == "traced"]
    score_source = traced_rows if traced_rows else scored_rows

    per_metric: dict[str, list[float]] = {e: [] for e in thresholds}
    for r in score_source:
        for e in thresholds:
            if e in r["scores"]:
                per_metric[e].append(r["scores"][e])
    metric_avgs = {e: (sum(v) / len(v)) if v else 0.0 for e, v in per_metric.items()}
    w_score = report._compute_weighted_score(metric_avgs)

    report.confidence = confidence
    report.scored_summary = (
        f"Scored: {len(score_source)}/{len(eval_dataset)} "
        f"({traced_count} traced, {fallback_count} fallback, {empty_count} empty)"
    )

    report_path = report.write()
    print(f"\n  HTML report: {report_path}")

    # Upload to S3 + generate CloudFront signed URL. Not for a run that keeps
    # its results local: the TDI portal's laptop runs, and its CI runs with
    # "Report to the Dashboard" off, set PORTAL_NO_PUBLISH.
    try:
        if os.environ.get("PORTAL_NO_PUBLISH") == "1":
            raise RuntimeError("kept local (PORTAL_NO_PUBLISH)")
        from tdi_ai_testing.tools.upload_report_to_s3 import generate_cloudfront_signed_url
        from tdi_ai_testing.utils.report_publisher import upload_file_to_s3

        bucket = os.environ.get("REPORTS_S3_BUCKET", "tdi-ai-regression-tests")
        cf_secret = os.environ.get("CLOUDFRONT_SECRET_NAME", "Cloudfront_S3_Distribution_E7RMKLJ97G4VO_tdi-ai-regression-tests")
        region = os.environ.get("AWS_REGION", "us-west-2")

        # PROJECT_NAME/TEST_ENV/TEST_CATEGORY/TIMESTAMP/<file> — same key structure
        # upload_report_to_s3 uses, so this report lands next to the ones published
        # via the publish-report GitHub Action and stays discoverable by the
        # centralized dashboard.
        project_name = os.environ.get("PROJECT_NAME", "external_cs")
        test_category = os.environ.get("TEST_CATEGORY", "openevals_test")
        run_timestamp = os.environ.get("TEST_TIMESTAMP") or datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H-%M-%S.%f"
        )[:-3] + "Z"
        object_key = f"{project_name}/{os.environ.get('TEST_ENV', 'dev').lower()}/{test_category}/{run_timestamp}/{report_path.name}"

        uploaded_key = upload_file_to_s3(str(report_path), category="eval", bucket_name=bucket, object_key=object_key)
        if uploaded_key:
            cf = generate_cloudfront_signed_url(object_key=uploaded_key, secret_name=cf_secret, region=region)
            print(f"  Report URL: {cf['signed_url']}")
    except Exception as exc:
        logger.warning("Report upload/signing skipped: %s", exc)

    print(f"\n{'='*70}")
    print(f"  SUMMARY: {len(eval_dataset)} rows evaluated")
    print(f"  Scored: {len(score_source)} ({traced_count} with trace, {fallback_count} without)")
    print(f"  Empty/error (excluded): {empty_count}")
    print(f"  Confidence: {confidence}")
    if w_score is not None:
        print(f"  Weighted Agent Score: {w_score:.3f}")
    print(f"  Gate threshold (ACCURACY_THRESHOLD): {accuracy_threshold:.2f}")
    print(f"{'='*70}\n")

    # ── Hard gate ────────────────────────────────────────────────────────────
    # Fail when the weighted dataset accuracy is below ACCURACY_THRESHOLD. Placed
    # last so the HTML report + S3 upload always happen, even on a failing gate.
    # A None score (no rows scored) cannot certify quality, so it fails too.
    assert w_score is not None and w_score >= accuracy_threshold, (
        f"Eval gate FAILED: weighted dataset accuracy "
        f"{('%.3f' % w_score) if w_score is not None else 'N/A (no rows scored)'} "
        f"< ACCURACY_THRESHOLD {accuracy_threshold:.2f}"
    )
