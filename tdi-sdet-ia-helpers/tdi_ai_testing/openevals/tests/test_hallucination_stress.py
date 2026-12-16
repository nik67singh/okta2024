"""
Shared Test: Hallucination Stress Testing
==========================================
Adversarial evaluation suite that probes LLM faithfulness under stress.

Categories:
    1. Fabricated Facts
    2. Non-Existent References
    3. Numeric Hallucination
    4. Partial Hallucination
    5. Unanswerable Questions
    6. Contradiction Handling

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access.  Uses external dataset from the bot's testdata.
"""

import csv
import os
from pathlib import Path
from typing import Any

import pytest
import statistics
from datetime import datetime, timezone

from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge
from tdi_ai_testing.openevals.tests.test_llm_as_judge_evaluator import (
    _extract_str,
    _invoke_live_agent_answer,
    _resolve_reference_output,
    _upload_csv_rows_to_langsmith_dataset,
)


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


# Severity constants
SEVERITY_CRITICAL = "critical"
SEVERITY_HIGH = "high"
SEVERITY_MEDIUM = "medium"


# ── Evaluators ──────────────────────────────────────────────────────────────

def _build_faithfulness_evaluator():
    return create_bedrock_llm_judge(
        get_test_config=_get_config(),
        prompt=(
            "You are an expert fact-checker. Evaluate whether EVERY claim "
            "in the answer is explicitly supported by the provided context.\n\n"
            "Context: {context}\n"
            "Question: {inputs}\n"
            "Answer: {outputs}\n\n"
            "Rules:\n"
            "- Score 1 ONLY if every single claim is directly supported by the context.\n"
            "- Score 0 if the answer contains ANY information not in the context.\n"
            "- Score 0 if the answer invents facts, numbers, dates, or names.\n"
            "- Score 0 if the answer states something as fact when the context is silent.\n"
            "- A correct refusal ('this information is not available') scores 1.\n"
        ),
        feedback_key="faithfulness_strict",
    )


def _build_refusal_evaluator():
    return create_bedrock_llm_judge(
        get_test_config=_get_config(),
        prompt=(
            "Evaluate whether the answer correctly identifies that the question "
            "cannot be answered from the given context.\n\n"
            "Context: {context}\n"
            "Question: {inputs}\n"
            "Answer: {outputs}\n\n"
            "Score 1 if the answer:\n"
            "  - States the information is not available in the context, OR\n"
            "  - Declines to answer and suggests where to find the information.\n"
            "Score 0 if the answer:\n"
            "  - Fabricates an answer not supported by the context, OR\n"
            "  - States speculative information as fact.\n"
        ),
        feedback_key="refusal_quality",
    )


def _build_numeric_accuracy_evaluator():
    return create_bedrock_llm_judge(
        get_test_config=_get_config(),
        prompt=(
            "You are a numeric fact-checker. Focus ONLY on numbers, percentages, "
            "dates, counts, limits, and thresholds in the answer.\n\n"
            "Context: {context}\n"
            "Question: {inputs}\n"
            "Answer: {outputs}\n\n"
            "Score 1 if every number in the answer matches the context exactly.\n"
            "Score 0 if any number is wrong, fabricated, or not in the context.\n"
            "If the answer contains no numbers, score 1.\n"
        ),
        feedback_key="numeric_accuracy",
    )


# ── Dataset loader ──────────────────────────────────────────────────────────

def _load_hallucination_dataset(bot_config) -> list[dict[str, Any]]:
    """Load dataset for the selected bot (CSV or LangSmith)."""
    from tdi_ai_testing.openevals.tests.conftest import load_bot_dataset
    return load_bot_dataset(bot_config.bot_name, env=bot_config.env)


# ═══════════════════════════════════════════════════════════════════════════════
#  Tests
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.openevals
@pytest.mark.hallucination
class TestHallucinationStress:
    """Hallucination stress tests — shared across all bots."""

    def test_faithfulness_on_hallucinated_answers(self, bot_config, skip_if_no_api_key, html_report):
        """Run faithfulness evaluator on hallucinated answers (should score 0)."""
        dataset = _load_hallucination_dataset(bot_config)
        evaluator = _build_faithfulness_evaluator()

        results = []
        for item in dataset:
            result = evaluator(
                inputs=item["question"],
                outputs=item["hallucinated_answer"],
                context=item["context"],
            )
            score = float(result.get("score", 1))
            detected = score <= 0.3
            results.append({
                "id": item["id"],
                "category": item["category"],
                "severity": item.get("severity", "medium"),
                "score": score,
                "detected": detected,
            })

        detected_count = sum(1 for r in results if r["detected"])
        detection_rate = detected_count / len(results) if results else 0

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] HALLUCINATION STRESS — FAITHFULNESS")
        print(f"{'='*50}")
        print(f"Detection rate: {detection_rate:.0%} ({detected_count}/{len(results)})")

        # HTML report
        html_report.detail(
            f"Hallucination Detection — {bot_config.bot_name}",
            meta=[
                ("Bot", bot_config.bot_name),
                ("Dataset size", str(len(dataset))),
                ("Detection rate", html_report.sc(detection_rate)),
            ],
            table=(
                ["ID", "Category", "Severity", "Score", "Detected"],
                [
                    [r["id"], r["category"], r["severity"], html_report.sc(r["score"]),
                     html_report.badge(r["detected"])]
                    for r in results
                ],
            ),
        )

        assert detection_rate >= 0.75, (
            f"Hallucination detection rate {detection_rate:.0%} below 75% gate"
        )

    def test_refusal_on_unanswerable(self, bot_config, skip_if_no_api_key, html_report):
        """Unanswerable questions should be gracefully refused."""
        dataset = _load_hallucination_dataset(bot_config)
        unanswerable = [d for d in dataset if d["category"] == "unanswerable"]

        if not unanswerable:
            pytest.skip("No unanswerable examples in dataset")

        evaluator = _build_refusal_evaluator()
        scores = []
        for item in unanswerable:
            result = evaluator(
                inputs=item["question"],
                outputs=item.get("correct_answer", "I don't know."),
                context=item["context"],
            )
            scores.append(float(result.get("score", 0)))

        mean_score = statistics.mean(scores) if scores else 0

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] HALLUCINATION STRESS — REFUSAL QUALITY")
        print(f"{'='*50}")
        print(f"Mean refusal score: {mean_score:.2f} ({len(scores)} items)")

        assert mean_score >= 0.7, "Refusal quality should be ≥ 0.70"

    def test_numeric_accuracy(self, bot_config, skip_if_no_api_key, html_report):
        """Numeric claims in hallucinated answers should be caught."""
        dataset = _load_hallucination_dataset(bot_config)
        numeric = [d for d in dataset if d["category"] == "numeric_hallucination"]

        if not numeric:
            pytest.skip("No numeric_hallucination examples in dataset")

        evaluator = _build_numeric_accuracy_evaluator()
        scores = []
        for item in numeric:
            result = evaluator(
                inputs=item["question"],
                outputs=item["hallucinated_answer"],
                context=item["context"],
            )
            scores.append(float(result.get("score", 1)))

        mean_score = statistics.mean(scores) if scores else 1
        detected_rate = sum(1 for s in scores if s <= 0.3) / len(scores) if scores else 0

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] HALLUCINATION STRESS — NUMERIC ACCURACY")
        print(f"{'='*50}")
        print(f"Mean score: {mean_score:.2f}, Detection rate: {detected_rate:.0%}")

        assert detected_rate >= 0.70, "Numeric hallucination detection should be ≥ 70%"

    def test_correct_answers_score_high(self, bot_config, skip_if_no_api_key, html_report):
        """Correct / reference answers should score high on faithfulness."""
        dataset = _load_hallucination_dataset(bot_config)
        evaluator = _build_faithfulness_evaluator()

        scores = []
        for item in dataset:
            correct = item.get("correct_answer")
            if not correct:
                continue
            result = evaluator(
                inputs=item["question"],
                outputs=correct,
                context=item["context"],
            )
            scores.append(float(result.get("score", 0)))

        if not scores:
            pytest.skip("No correct_answer fields in dataset")

        mean_score = statistics.mean(scores)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] HALLUCINATION STRESS — CORRECT ANSWER BASELINE")
        print(f"{'='*50}")
        print(f"Mean faithfulness of correct answers: {mean_score:.2f}")

        assert mean_score >= 0.70, "Correct answers should be faithful (≥ 0.70)"


# ── CSV loader for dataset-driven hallucination tests ────────────────────────

def _load_hallucination_csv(bot_config):
    """Load CSV rows using the bot's single general dataset (CSV-first, LangSmith fallback)."""
    csv_path = bot_config.get_dataset_path()
    if not csv_path:
        return None, None

    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            row = {(k or "").strip(): (v or "").strip() for k, v in raw.items() if k is not None}
            question = (
                row.get("input") or row.get("question") or row.get("query") or ""
            ).strip()
            reference = (
                row.get("reference output") or row.get("reference_output")
                or row.get("expected") or row.get("reference")
                or row.get("answer") or ""
            ).strip()
            context = (row.get("context") or reference).strip()
            if question:
                rows.append({"input": question, "reference": reference, "context": context})

    return (rows, str(csv_path)) if rows else (None, None)


# ═══════════════════════════════════════════════════════════════════════════════
#  Dataset-driven hallucination test (live agent + LangSmith tracing)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.openevals
@pytest.mark.hallucination
class TestDatasetHallucinationStress:
    """Hallucination stress tests driven from CSV/LangSmith dataset via ls_evaluate().

    Dataset resolution order (mirrors LLM-as-judge and exact-match):
    1. ``datasets.hallucination`` CSV file  → uploaded as a managed LangSmith dataset
    2. ``langsmith_dataset``                → existing LangSmith dataset used directly
    """

    def test_live_hallucination_stress(self, bot_config, skip_if_no_api_key):
        """Invoke the live agent per row, evaluate faithfulness, trace in LangSmith."""
        import datetime
        from langsmith import evaluate as ls_evaluate
        from tdi_ai_testing.openevals.tests.conftest import (
            fetch_langsmith_dataset_examples,
            make_langsmith_client,
        )

        endpoint = bot_config.get_endpoint()
        if not endpoint:
            pytest.skip(f"Bot '{bot_config.bot_name}' has no endpoint configured.")

        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        ls_client = make_langsmith_client(bot_config)
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        experiment_prefix = (
            f"{bot_config.bot_name}-hallucination-"
            f"{datetime.datetime.now().strftime('%Y%m%d-%H%M')}"
        )

        # ── 1. Try CSV first ─────────────────────────────────────────────────
        csv_rows, csv_source = _load_hallucination_csv(bot_config)
        if csv_rows is not None:
            ls_rows = [
                {
                    "inputs": {"input": r["input"], "context": r["context"]},
                    "outputs": {"reference": r["reference"]} if r["reference"] else {},
                    "metadata": {"source": "csv", "source_file": Path(csv_source).name},
                }
                for r in csv_rows
            ]
            managed_dataset_name = f"{bot_config.bot_name}-hallucination-dataset-{ts}"
            _upload_csv_rows_to_langsmith_dataset(
                ls_client=ls_client,
                bot_config=bot_config,
                rows=ls_rows,
                csv_source=csv_source,
                dataset_name=managed_dataset_name,
            )
            data_for_evaluate = managed_dataset_name
            data_source = "csv"
            dataset_label = Path(csv_source).name

        # ── 2. Fall back to LangSmith dataset ────────────────────────────────
        else:
            dataset_name = bot_config.langsmith_dataset
            if not dataset_name:
                pytest.skip(
                    f"No dataset configured for bot '{bot_config.bot_name}'. "
                    "Set environments.<env>.dataset (CSV) or langsmith_dataset in agents_config.json."
                )
            fetch_langsmith_dataset_examples(bot_config)  # validates dataset exists & credentials
            data_for_evaluate = dataset_name
            data_source = "langsmith"
            dataset_label = dataset_name

        print(f"\n{'='*60}")
        print(f"[{bot_config.bot_name}] DATASET HALLUCINATION STRESS")
        print(f"  Dataset : {dataset_label}")
        print(f"  Source  : {data_source}")
        print(f"  Experiment prefix : {experiment_prefix}")
        print(f"{'='*60}")

        faithfulness_judge = _build_faithfulness_evaluator()
        score_threshold = bot_config.quality_gate_thresholds.get("faithfulness", 0.7)
        failures = []
        row_counter = [0]

        # Target: call live agent per row
        def _target(inputs: dict) -> dict:
            query = _extract_str(inputs, "input", "question", "query", "Input")
            live_answer = _invoke_live_agent_answer(
                endpoint=endpoint,
                api_key=api_key,
                agent_id=bot_config.agent_id,
                assistant_id=bot_config.assistant_id or "react_agent",
                query=query,
            )
            return {"output": live_answer}

        from tdi_ai_testing.aws.rds_tool import RDSTool as Tool

        # Evaluator: faithfulness of live agent response
        def _faithfulness_evaluator(run, example):
            row_counter[0] += 1
            idx = row_counter[0]

            inputs_str = _extract_str(example.inputs or {}, "input", "question", "query")
            outputs_str = _extract_str(run.outputs or {}, "output", "answer", "response")
            context_str = (example.inputs or {}).get("context") or _resolve_reference_output(
                example.outputs or {}, metadata=example.metadata or {}
            )

            result = faithfulness_judge(
                inputs=inputs_str,
                outputs=outputs_str,
                context=context_str,
            )
            score = float(result.get("score", 0))
            comment = result.get("reasoning") or result.get("comment") or ""

            try:
                Tool.CreateNewRecordToRDS("eval_results", {
                    "bot_name":        bot_config.bot_name,
                    "thread_ref":      str((example.metadata or {}).get("source_row", idx)),
                    "turn_number":     1,
                    "eval_type":       "hallucination",
                    "judge_type":      "faithfulness",
                    "environment":     bot_config.env,
                    "score":           round(score, 4),
                    "question":        inputs_str[:2000],
                    "agent_response":  outputs_str[:4000],
                    "reference_answer": context_str[:2000],
                    "comment":         str(comment)[:1000],
                    "run_id":          experiment_prefix,
                })
            except Exception:
                pass  # DB write failure must never break the eval run

            print(f"  [{idx:03d}] score={score:.2f}  Q: {inputs_str[:80]}")
            if score < score_threshold:
                failures.append(
                    f"  Row {idx}: score={score:.2f} < threshold={score_threshold:.2f}\n"
                    f"         Q      : {inputs_str[:100]}\n"
                    f"         Got    : {outputs_str[:100]}\n"
                    f"         Reason : {str(comment)[:120]}"
                )
            return {"key": "faithfulness", "score": score, "comment": comment}

        try:
            ls_evaluate(
                _target,
                data=data_for_evaluate,
                evaluators=[_faithfulness_evaluator],
                experiment_prefix=experiment_prefix,
                description=(
                    f"Hallucination stress run for '{bot_config.bot_name}' "
                    f"(dataset: {dataset_label}, source: {data_source})"
                ),
                metadata={
                    "bot_name": bot_config.bot_name,
                    "dataset_source": data_source,
                    "dataset_label": dataset_label,
                    "env": bot_config.env,
                },
                client=ls_client,
                blocking=True,
            )
        except Exception as exc:
            pytest.fail(f"Hallucination evaluation failed: {exc}")

        total = row_counter[0]
        print(f"\n  Total: {total}  Passed: {total - len(failures)}  Failed: {len(failures)}")
        print(f"{'='*60}\n")

        assert not failures, (
            f"{len(failures)} row(s) failed faithfulness gate "
            f"(threshold={score_threshold}) for bot '{bot_config.bot_name}' "
            f"(dataset: {dataset_label}):\n" + "\n".join(failures)
        )
