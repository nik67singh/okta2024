"""
Shared Test: Semantic Similarity Evaluator
==========================================
Evaluates if outputs are semantically similar to reference answers,
even if the exact wording differs.

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access.
"""

import csv
import os
from pathlib import Path

import numpy as np
import pytest
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge
from tdi_ai_testing.openevals.llm import create_bedrock_embeddings
from tdi_ai_testing.openevals.tests.test_llm_as_judge_evaluator import (
    _extract_str,
    _invoke_live_agent_answer,
    _resolve_reference_output,
    _upload_csv_rows_to_langsmith_dataset,
)


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


def _get_bedrock_embeddings():
    return create_bedrock_embeddings(_get_config())


@pytest.mark.openevals
@pytest.mark.semantic
class TestSemanticSimilarityEvaluator:
    """Test cases for semantic similarity evaluation — shared across all bots."""

    def test_embedding_similarity(self, bot_config, skip_if_no_api_key):
        """Test semantic similarity using embeddings."""
        import numpy as np

        embeddings_model = _get_bedrock_embeddings()

        def compute_cosine_similarity(vec1, vec2):
            vec1, vec2 = np.array(vec1), np.array(vec2)
            return float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))

        def similarity_evaluator(outputs, reference_outputs):
            vec1 = embeddings_model.embed_query(outputs)
            vec2 = embeddings_model.embed_query(reference_outputs)
            return {"score": compute_cosine_similarity(vec1, vec2)}

        reference = "The authentication process uses multi-factor verification."
        output_similar = "MFA is used during the login procedure for added security."
        output_different = "The weather in San Francisco is usually mild."

        result_similar = similarity_evaluator(outputs=output_similar, reference_outputs=reference)
        result_different = similarity_evaluator(outputs=output_different, reference_outputs=reference)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] SEMANTIC SIMILARITY — EMBEDDING")
        print(f"{'='*50}")
        print(f"Similar score: {result_similar['score']:.4f}")
        print(f"Different score: {result_different['score']:.4f}")

        assert result_similar["score"] > result_different["score"]

    def test_llm_semantic_equivalence(self, bot_config, skip_if_no_api_key):
        """Test semantic equivalence using LLM-as-Judge."""
        semantic_evaluator = create_bedrock_llm_judge(
            get_test_config=_get_config(),
            prompt="""Determine if these two statements are semantically equivalent.

Statement A (Reference): {reference_outputs}
Statement B (Output): {outputs}

Consider:
- Do they convey the same core meaning?
- Are the key facts the same?
- Would a reader get the same information from both?

Score 1 if semantically equivalent, 0.5 if partially, 0 if different.""",
            feedback_key="semantic_equivalence",
        )

        reference = "Okta provides identity management solutions for enterprises."
        paraphrase = "Enterprise-grade identity and access management is what Okta offers."

        result = semantic_evaluator(outputs=paraphrase, reference_outputs=reference)

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] SEMANTIC SIMILARITY — LLM EQUIVALENCE")
        print(f"{'='*50}")
        print(f"Score: {result.get('score', 'N/A')}")

        assert result["score"] >= 0.8, "Paraphrase should be semantically equivalent"

    def test_answer_similarity_threshold(self, bot_config, skip_if_no_api_key):
        """Test similarity with a threshold for pass/fail."""
        import numpy as np

        embeddings_model = _get_bedrock_embeddings()

        def compute_cosine_similarity(vec1, vec2):
            vec1, vec2 = np.array(vec1), np.array(vec2)
            return float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))

        def similarity_evaluator(outputs, reference_outputs):
            vec1 = embeddings_model.embed_query(outputs)
            vec2 = embeddings_model.embed_query(reference_outputs)
            return {"score": compute_cosine_similarity(vec1, vec2)}

        SIMILARITY_THRESHOLD = 0.75

        test_cases = [
            {
                "reference": "To reset your password, click the 'Forgot Password' link.",
                "output": "Use the forgot password option to change your credentials.",
                "expected_pass": True,
            },
            {
                "reference": "To reset your password, click the 'Forgot Password' link.",
                "output": "Our company was founded in 2009.",
                "expected_pass": False,
            },
            {
                "reference": "Multi-factor authentication adds an extra layer of security.",
                "output": "MFA provides additional security by requiring multiple verification methods.",
                "expected_pass": True,
            },
        ]

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] SEMANTIC SIMILARITY — THRESHOLD ({SIMILARITY_THRESHOLD})")
        print(f"{'='*50}")

        for i, case in enumerate(test_cases, 1):
            result = similarity_evaluator(outputs=case["output"], reference_outputs=case["reference"])
            score = result.get("score", 0)
            passed = score >= SIMILARITY_THRESHOLD
            print(f"  Case {i}: score={score:.4f} passed={passed} expected={case['expected_pass']}")


# ── CSV loader for dataset-driven semantic similarity tests ──────────────────

def _load_semantic_csv(bot_config):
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
                or row.get("reference_answer") or row.get("answer") or ""
            ).strip()
            if question:
                rows.append({"input": question, "reference": reference})

    return (rows, str(csv_path)) if rows else (None, None)


# ═══════════════════════════════════════════════════════════════════════════════
#  Dataset-driven semantic similarity test (live agent + LangSmith tracing)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.openevals
@pytest.mark.semantic
class TestDatasetSemanticSimilarity:
    """Semantic similarity tests driven from CSV/LangSmith dataset via ls_evaluate().

    Dataset resolution order (mirrors LLM-as-judge, exact-match, and hallucination):
    1. ``datasets.semantic_similarity`` CSV  → uploaded as a managed LangSmith dataset
    2. ``langsmith_dataset``                 → existing LangSmith dataset used directly
    """

    def test_dataset_semantic_similarity(self, bot_config, skip_if_no_api_key):
        """Invoke the live agent per row, score with cosine embedding similarity, trace in LangSmith."""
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
            f"{bot_config.bot_name}-semantic-similarity-"
            f"{datetime.datetime.now().strftime('%Y%m%d-%H%M')}"
        )

        # ── 1. Try CSV first ─────────────────────────────────────────────────
        csv_rows, csv_source = _load_semantic_csv(bot_config)
        if csv_rows is not None:
            ls_rows = [
                {
                    "inputs": {"input": r["input"]},
                    "outputs": {"reference": r["reference"]} if r["reference"] else {},
                    "metadata": {"source": "csv", "source_file": Path(csv_source).name},
                }
                for r in csv_rows
            ]
            managed_dataset_name = f"{bot_config.bot_name}-semantic-similarity-dataset-{ts}"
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
            dataset_name = (
                bot_config.langsmith_dataset
            )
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
        print(f"[{bot_config.bot_name}] DATASET SEMANTIC SIMILARITY")
        print(f"  Dataset : {dataset_label}")
        print(f"  Source  : {data_source}")
        print(f"  Experiment prefix : {experiment_prefix}")
        print(f"{'='*60}")

        embeddings_model = _get_bedrock_embeddings()
        score_threshold = 0.75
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

        from tdi_ai_testing.aws.rds_tool import RDSTool as Tool

        # Evaluator: cosine similarity between live response and reference output
        def _semantic_similarity_evaluator(run, example):
            row_counter[0] += 1
            idx = row_counter[0]

            inputs_str = _extract_str(example.inputs or {}, "input", "question", "query")
            outputs_str = _extract_str(run.outputs or {}, "output", "answer", "response")
            reference_str = _resolve_reference_output(
                example.outputs or {}, metadata=example.metadata or {}
            )

            if not reference_str:
                return {"key": "semantic_similarity", "score": None, "comment": "no reference"}

            vec1 = np.array(embeddings_model.embed_query(outputs_str))
            vec2 = np.array(embeddings_model.embed_query(reference_str))
            score = float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))

            try:
                Tool.CreateNewRecordToRDS("eval_results", {
                    "bot_name":        bot_config.bot_name,
                    "thread_ref":      str((example.metadata or {}).get("source_row", idx)),
                    "turn_number":     1,
                    "eval_type":       "semantic_similarity",
                    "environment":     bot_config.env,
                    "score":           round(score, 4),
                    "question":        inputs_str[:2000],
                    "agent_response":  outputs_str[:4000],
                    "reference_answer": reference_str[:2000],
                    "run_id":          experiment_prefix,
                })
            except Exception:
                pass  # DB write failure must never break the eval run

            print(f"  [{idx:03d}] score={score:.4f}  Q: {inputs_str[:80]}")
            if score < score_threshold:
                failures.append(
                    f"  Row {idx}: score={score:.4f} < threshold={score_threshold}\n"
                    f"         Q        : {inputs_str[:100]}\n"
                    f"         Expected : {reference_str[:100]}\n"
                    f"         Got      : {outputs_str[:100]}"
                )
            return {"key": "semantic_similarity", "score": score}

        try:
            ls_evaluate(
                _target,
                data=data_for_evaluate,
                evaluators=[_semantic_similarity_evaluator],
                experiment_prefix=experiment_prefix,
                description=(
                    f"Semantic similarity run for '{bot_config.bot_name}' "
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
            pytest.fail(f"Semantic similarity evaluation failed: {exc}")

        total = row_counter[0]
        print(f"\n  Total: {total}  Passed: {total - len(failures)}  Failed: {len(failures)}")
        print(f"{'='*60}\n")

        assert not failures, (
            f"{len(failures)} row(s) failed semantic similarity "
            f"(threshold={score_threshold}) for bot '{bot_config.bot_name}' "
            f"(dataset: {dataset_label}):\n" + "\n".join(failures)
        )
