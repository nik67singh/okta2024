"""
Shared Test: Exact Match Evaluator
====================================
Tests if the LLM output exactly matches the expected reference answer.
Useful for deterministic outputs like classifications, entity extractions.

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
No AWS credentials required for the hardcoded cases (pure string comparison).
Dataset-driven test requires a live endpoint and AWS credentials.
"""

import csv
import os
from pathlib import Path

import pytest
from openevals import exact_match

from tdi_ai_testing.openevals.tests.test_llm_as_judge_evaluator import (
    _extract_str,
    _invoke_live_agent_answer,
    _resolve_reference_output,
    _upload_csv_rows_to_langsmith_dataset,
)


def _load_csv_dataset(bot_config):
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
                row.get("input") or row.get("question") or row.get("query") or row.get("prompt") or ""
            ).strip()
            reference = (
                row.get("reference output") or row.get("reference_output")
                or row.get("expected") or row.get("reference")
                or row.get("answer") or row.get("output") or ""
            ).strip()
            if question:
                rows.append({"input": question, "reference": reference})

    return (rows, str(csv_path)) if rows else (None, None)


@pytest.mark.openevals
class TestExactMatchEvaluator:
    """Test cases for Exact Match evaluator — shared across all bots."""

    def test_exact_match_pass(self, bot_config):
        """Test when output exactly matches expected."""
        inputs = "Classify this email: 'Your order has been shipped'"
        outputs = "SHIPPING_NOTIFICATION"
        reference_outputs = "SHIPPING_NOTIFICATION"

        result = exact_match(
            inputs=inputs,
            outputs=outputs,
            reference_outputs=reference_outputs,
        )

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] EXACT MATCH EVALUATOR — PASS CASE")
        print(f"{'='*50}")
        print(f"Input: {inputs}")
        print(f"Output: {outputs}")
        print(f"Expected: {reference_outputs}")
        print(f"Score: {result['score']}")

        assert result["score"] == 1, "Exact match should return score of 1"

    def test_exact_match_fail(self, bot_config):
        """Test when output does not match expected."""
        inputs = "Classify this email: 'Meeting tomorrow at 3pm'"
        outputs = "MEETING_INVITE"
        reference_outputs = "CALENDAR_EVENT"

        result = exact_match(
            inputs=inputs,
            outputs=outputs,
            reference_outputs=reference_outputs,
        )

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] EXACT MATCH EVALUATOR — FAIL CASE")
        print(f"{'='*50}")
        print(f"Input: {inputs}")
        print(f"Output: {outputs}")
        print(f"Expected: {reference_outputs}")
        print(f"Score: {result['score']}")

        assert result["score"] == 0, "Non-matching should return score of 0"

    def test_exact_match_case_sensitive(self, bot_config):
        """Test case sensitivity in exact match."""
        inputs = "Extract the company name"
        outputs = "OKTA"
        reference_outputs = "Okta"

        result = exact_match(
            inputs=inputs,
            outputs=outputs,
            reference_outputs=reference_outputs,
        )

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] EXACT MATCH EVALUATOR — CASE SENSITIVITY")
        print(f"{'='*50}")
        print(f"Output: '{outputs}' vs Expected: '{reference_outputs}'")
        print(f"Score: {result['score']}")
        print("Note: Exact match is case-sensitive by default")

        assert result["score"] == 0


@pytest.mark.openevals
class TestDatasetExactMatch:
    """Drive exact-match evaluation from the bot's golden CSV or LangSmith dataset."""

    def test_dataset_exact_match(self, bot_config, skip_if_no_api_key):
        """Invoke the live agent per dataset row and score with exact_match.

        Dataset resolution order (mirrors LLM-as-judge):
        1. ``datasets.golden`` CSV file  → uploaded as a managed LangSmith dataset
        2. ``langsmith_dataset``         → existing LangSmith dataset used directly
        """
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
        experiment_prefix = f"{bot_config.bot_name}-exact-match-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}"

        # ── 1. Try CSV first ─────────────────────────────────────────────────
        csv_rows, csv_source = _load_csv_dataset(bot_config)
        if csv_rows is not None:
            ls_rows = [
                {
                    "inputs": {"input": r["input"]},
                    "outputs": {"reference": r["reference"]} if r["reference"] else {},
                    "metadata": {"source": "csv", "source_file": Path(csv_source).name},
                }
                for r in csv_rows
            ]
            managed_dataset_name = f"{bot_config.bot_name}-exactmatch-dataset-{ts}"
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
        print(f"[{bot_config.bot_name}] DATASET EXACT MATCH")
        print(f"  Dataset : {dataset_label}")
        print(f"  Source  : {data_source}")
        print(f"  Experiment prefix : {experiment_prefix}")
        print(f"{'='*60}")

        failures = []
        row_counter = [0]

        # Target: call the live agent per row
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

        # Evaluator: wrap exact_match as a LangSmith-compatible evaluator and track failures
        def _exact_match_evaluator(run, example):
            row_counter[0] += 1
            idx = row_counter[0]

            inputs_str = _extract_str(example.inputs or {}, "input", "question", "query")
            outputs_str = _extract_str(run.outputs or {}, "output", "answer", "response")
            reference_str = _resolve_reference_output(example.outputs or {}, metadata=example.metadata or {})

            result = exact_match(
                inputs=inputs_str,
                outputs=outputs_str,
                reference_outputs=reference_str,
            )
            score = result["score"]

            print(f"  [{idx:03d}] score={score}  Q: {inputs_str[:80]}")
            if not score:
                failures.append(
                    f"  Row {idx}: score=0\n"
                    f"         Q       : {inputs_str[:100]}\n"
                    f"         Expected: {reference_str[:100]}\n"
                    f"         Got     : {outputs_str[:100]}"
                )
            return {"key": "exact_match", "score": score}

        try:
            ls_evaluate(
                _target,
                data=data_for_evaluate,
                evaluators=[_exact_match_evaluator],
                experiment_prefix=experiment_prefix,
                description=(
                    f"Exact-match run for '{bot_config.bot_name}' "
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
            pytest.fail(f"Exact-match evaluation failed: {exc}")

        total = row_counter[0]
        print(f"\n  Total: {total}  Passed: {total - len(failures)}  Failed: {len(failures)}")
        print(f"{'='*60}\n")

        assert not failures, (
            f"{len(failures)} row(s) failed exact match for bot '{bot_config.bot_name}' "
            f"(dataset: {dataset_label}):\n" + "\n".join(failures)
        )
