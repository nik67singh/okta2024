"""
Shared Test: LLM-as-Judge Evaluator
=====================================
Uses an LLM to evaluate the quality of another LLM's output.
Most flexible evaluator for subjective quality assessment.

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access.
"""

import pytest
import os
import csv
import json
from pathlib import Path
import requests
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge
from tdi_ai_testing.openevals.consolidated_report import ConsolidatedEvalReport
from tdi_ai_testing.openevals.geval import (
    correctness as geval_correctness,
    hallucination as geval_hallucination,
    relevance as geval_relevance,
    reset_judge_llm,
    _get_judge_llm,
)


# ── normalise a dict to a plain string, handling any casing of common keys ──
def _extract_str(d: dict, *keys: str, fallback: str = "") -> str:
    """Return the first matching value from *d* for any of *keys* (case-insensitive)."""
    lower_map = {k.lower(): v for k, v in d.items()}
    for key in keys:
        val = lower_map.get(key.lower())
        if val:
            return str(val)
    # last resort: stringify the whole dict
    return str(d) if d else fallback


def _extract_message_text(content) -> str:  # noqa: ANN001
    """Normalise LangGraph message content payload into plain text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("content") or item.get("value")
                if text:
                    parts.append(str(text))
            elif item is not None:
                parts.append(str(item))
        return "\n".join(parts).strip()
    if isinstance(content, dict):
        text = content.get("text") or content.get("content") or content.get("value")
        if text:
            return str(text)
    return str(content)


def _invoke_live_agent_answer(
    *,
    endpoint: str,
    api_key: str | None,
    agent_id: str,
    assistant_id: str,
    query: str,
) -> str:
    """Call the deployed endpoint and return the assistant's final text answer."""
    from tdi_ai_testing.auth import get_auth_headers

    max_attempts = 3
    headers = {"Content-Type": "application/json"}

    # v4 endpoints require Auth0 Bearer token; v3 endpoints use LangSmith API key
    auth_headers = get_auth_headers(endpoint=endpoint)
    if auth_headers:
        headers.update(auth_headers)
    elif api_key:
        headers["x-api-key"] = api_key

    input_message = {
        "messages": [
            {
                "type": "user",
                "content": [{"text": query, "type": "text"}],
            }
        ]
    }
    config = {
        "configurable": {"agent_id": agent_id},
        "assistant_id": assistant_id,
    }

    last_exc: Exception | None = None
    base = endpoint.rstrip("/")

    for attempt in range(1, max_attempts + 1):
        try:
            create_resp = requests.post(
                f"{base}/threads",
                headers=headers,
                json={},
                timeout=30,
            )
            create_resp.raise_for_status()
            thread_id = create_resp.json().get("thread_id")
            if not thread_id:
                raise ValueError("Missing thread_id from /threads response")

            run_resp = requests.post(
                f"{base}/threads/{thread_id}/runs/wait",
                headers=headers,
                json={
                    "assistant_id": assistant_id,
                    "input": input_message,
                    "config": config,
                },
                timeout=120,
            )
            run_resp.raise_for_status()
            response = run_resp.json()

            messages = response.get("messages", []) if isinstance(response, dict) else []
            if not messages:
                return ""
            final_message = messages[-1]
            content = final_message.get("content") if isinstance(final_message, dict) else final_message
            return _extract_message_text(content)
        except Exception as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise

    if last_exc is not None:
        raise last_exc
    return ""


def _get_config():
    """Lazy import to avoid circular import at module level."""
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


def _find_agent_csv_testdata(
    bot_name: str,
    env: str = "dev",
    csv_filename: str | None = None,
) -> Path | None:
    """Return a CSV file from bot_tests/<bot>/openevals/testdata/<env>/.

    When ``csv_filename`` is provided, resolve that exact file.
    Otherwise, pick the best available CSV in the env directory heuristically.
    """
    project_root = Path(__file__).resolve().parents[3]
    testdata_dir = project_root / "bot_tests" / bot_name / "openevals" / "testdata" / env
    if not testdata_dir.exists():
        return None

    if csv_filename:
        explicit = testdata_dir / csv_filename
        return explicit if explicit.exists() else None

    candidates = sorted(testdata_dir.glob("*.csv"))
    if not candidates:
        return None

    preferred = [p for p in candidates if "llm" in p.name.lower() or "judge" in p.name.lower()]
    return preferred[0] if preferred else candidates[0]


def _parse_csv_testdata(
    bot_name: str,
    env: str = "dev",
    csv_filename: str | None = None,
    csv_path: "Path | None" = None,
) -> tuple[list[dict], str] | None:
    """Load and normalize bot CSV rows into LangSmith evaluate-compatible examples.

    Pass ``csv_path`` directly (e.g. from ``bot_config.get_dataset_path()``) to
    bypass the filename-based lookup entirely.

    Expected columns (case-insensitive, flexible aliases)
    ------------------------------------------------------
    - question/input/query
    - expected/reference/answer/output (optional)
    - judge_type (optional)
    - score_threshold, helpfulness_score_threshold, correctness_score_threshold (optional)
    - metadata (optional JSON object)
    """
    if csv_path is None:
        csv_path = _find_agent_csv_testdata(bot_name, env=env, csv_filename=csv_filename)
    if not csv_path:
        return None

    rows: list[dict] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, raw_row in enumerate(reader, start=2):
            row = {str(key).strip(): (value or "").strip() for key, value in raw_row.items() if key is not None}

            question = _extract_str(
                row,
                "question", "Question", "input", "Input", "query", "Query", "prompt", "Prompt",
                fallback="",
            ).strip()
            if not question:
                continue

            expected = _extract_str(
                row,
                "expected", "Expected", "reference", "Reference",
                "reference_output", "Reference_Output",
                "answer", "Answer", "output", "Output",
                fallback="",
            ).strip()

            metadata: dict = {
                "source": "csv",
                "source_file": csv_path.name,
                "source_row": index,
            }

            if row.get("judge_type"):
                metadata["judge_type"] = row.get("judge_type")

            for threshold_key in (
                "score_threshold",
                "helpfulness_score_threshold",
                "correctness_score_threshold",
                "faithfulness_score_threshold",
                "relevance_score_threshold",
                "conciseness_score_threshold",
            ):
                raw_threshold = row.get(threshold_key)
                if not raw_threshold:
                    continue
                try:
                    metadata[threshold_key] = float(raw_threshold)
                except ValueError:
                    metadata[threshold_key] = raw_threshold

            raw_metadata = row.get("metadata")
            if raw_metadata:
                try:
                    parsed_meta = json.loads(raw_metadata)
                    if isinstance(parsed_meta, dict):
                        metadata.update(parsed_meta)
                except Exception:
                    metadata["metadata_parse_error"] = "invalid_json"

            rows.append(
                {
                    "inputs": {"input": question},
                    "outputs": {"output": expected} if expected else {},
                    "metadata": metadata,
                }
            )

    return (rows, str(csv_path)) if rows else None


def _upload_csv_rows_to_langsmith_dataset(
    ls_client,
    bot_config,
    rows: list[dict],
    csv_source: str,
    dataset_name: str,
) -> str:
    """Upload CSV rows into a LangSmith dataset so CSV-backed runs create real experiments."""
    examples: list[dict] = []
    csv_name = Path(csv_source).name

    for row in rows:
        inputs = row.get("inputs") or {}
        expected_outputs = row.get("outputs") or {}
        metadata = dict(row.get("metadata") or {})
        reference_output = _resolve_reference_output(expected_outputs, metadata=metadata, inputs=inputs)

        metadata.setdefault("source", "csv")
        metadata.setdefault("source_file", csv_name)

        uploaded_outputs = {"reference": reference_output} if reference_output else {}
        examples.append(
            {
                "inputs": inputs,
                "outputs": uploaded_outputs,
                "metadata": metadata,
            }
        )

    ls_client.create_dataset(
        dataset_name=dataset_name,
        description=(
            f"Managed CSV dataset for bot '{bot_config.bot_name}' uploaded from '{csv_name}' "
            "for LLM-as-judge evaluation."
        ),
        metadata={
            "bot_name": bot_config.bot_name,
            "dataset_source": "csv",
            "csv_file": csv_name,
            "managed_by": "test_live_dataset_judge",
        },
    )
    ls_client.create_examples(dataset_name=dataset_name, examples=examples, max_concurrency=3)
    return dataset_name


# ═══════════════════════════════════════════════════════════════════════════════
#  Live LangSmith dataset judge
# ═══════════════════════════════════════════════════════════════════════════════

# Per-row judge_type → (feedback_key, prompt template)
_JUDGE_PROMPTS: dict[str, tuple[str, str]] = {
    "helpfulness": (
        "helpfulness",
        """You are evaluating the helpfulness of an AI assistant's response.

Question: {inputs}
Response: {outputs}

Rate the helpfulness on a scale of 0-1:
- 1: Very helpful, directly addresses the question with useful information
- 0.5: Somewhat helpful, partially addresses the question
- 0: Not helpful, does not address the question or is incorrect

Provide your score and brief reasoning.""",
    ),
    "correctness": (
        "correctness",
        """Evaluate if the following response is factually correct.

Question: {inputs}
Response: {outputs}
Reference Answer: {reference_outputs}

Score 1 if the response is factually correct, 0 if incorrect.
Provide reasoning for your score.""",
    ),
    "conciseness": (
        "conciseness",
        """Evaluate the conciseness of this response.

Question: {inputs}
Response: {outputs}

Score from 0-1:
- 1: Perfectly concise, no unnecessary words
- 0.5: Acceptable but could be shorter
- 0: Too verbose or contains irrelevant information""",
    ),
    "relevance": (
        "relevance",
        """Evaluate whether the response is relevant to the question asked.

Question: {inputs}
Response: {outputs}

Score from 0-1:
- 1: Fully relevant, directly addresses the question
- 0.5: Partially relevant, some off-topic content
- 0: Irrelevant or unrelated to the question""",
    ),
    "faithfulness": (
        "faithfulness",
        """Evaluate whether the response is faithful to the provided context/reference.

Question: {inputs}
Response: {outputs}
Reference: {reference_outputs}

Score 1 if the response does not contradict the reference, 0 if it does.
Provide reasoning.""",
    ),
}

_DEFAULT_JUDGE_TYPE = "helpfulness"

_GEVAL_EVALUATORS: dict[str, tuple] = {
    "correctness":  (geval_correctness,   "correctness"),
    "faithfulness": (geval_hallucination, "faithfulness"),
    "relevance":    (geval_relevance,     "relevance"),
}


def _resolve_reference_output(
    expected_outputs: dict | None,
    metadata: dict | None = None,
    inputs: dict | None = None,
) -> str:
    """Resolve reference output text while avoiding judge metadata leakage."""
    expected_outputs = expected_outputs or {}
    metadata = metadata or {}
    inputs = inputs or {}

    reference = _extract_str(
        expected_outputs,
        "reference", "Reference", "expected", "Expected",
        "reference_outputs", "Reference_Outputs",
        "output", "Output", "answer", "Answer",
        fallback="",
    ).strip()
    if reference:
        return reference

    reference = _extract_str(
        metadata,
        "reference", "Reference", "expected", "Expected",
        "reference_outputs", "Reference_Outputs",
        fallback="",
    ).strip()
    if reference:
        return reference

    return _extract_str(
        inputs,
        "reference", "Reference", "expected", "Expected",
        "reference_outputs", "Reference_Outputs",
        fallback="",
    ).strip()


def _resolve_row_judge_types(metadata: dict, expected_outputs: dict, inputs: dict | None = None) -> list[str]:
    """Resolve one or more judge types for a dataset row.

    Rules
    -----
    - If ``metadata.judge_type`` is provided, use it.
      Supports a string, a comma-separated string, or a list/tuple/set.
    - Otherwise, default to ``helpfulness``.
    - If a reference answer exists on the expected outputs/metadata, also add
      ``correctness`` so rows are checked for both usefulness and factual match.
    """
    raw = metadata.get("judge_type")
    if isinstance(raw, str) and raw.strip():
        judge_types = [part.strip().lower() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, (list, tuple, set)):
        judge_types = [str(part).strip().lower() for part in raw if str(part).strip()]
    else:
        judge_types = [_DEFAULT_JUDGE_TYPE]

    reference_str = _resolve_reference_output(expected_outputs, metadata=metadata, inputs=inputs or {})
    if raw in (None, "", []):
        if reference_str and "correctness" not in judge_types:
            judge_types.append("correctness")

    seen: set[str] = set()
    deduped: list[str] = []
    for judge_type in judge_types:
        if judge_type and judge_type not in seen:
            seen.add(judge_type)
            deduped.append(judge_type)
    return deduped or [_DEFAULT_JUDGE_TYPE]


def _build_evaluator(judge_type: str):
    """Return a cached Bedrock LLM-judge evaluator for the given judge_type."""
    geval_entry = _GEVAL_EVALUATORS.get(judge_type.lower())
    if geval_entry is not None:
        return geval_entry
    entry = _JUDGE_PROMPTS.get(judge_type.lower(), _JUDGE_PROMPTS[_DEFAULT_JUDGE_TYPE])
    feedback_key, prompt = entry
    return create_bedrock_llm_judge(
        get_test_config=_get_config(),
        prompt=prompt,
        feedback_key=feedback_key,
    ), feedback_key


@pytest.mark.openevals
@pytest.mark.llm_judge
class TestLiveDatasetJudge:
    """Fetch examples from bot CSV or LangSmith dataset and judge each row.

    Each dataset example must have:
      - ``inputs``  : dict  — forwarded as ``inputs`` to the evaluator
      - ``outputs`` : dict  — forwarded as ``outputs``  (the agent's response)

    Optional per-row metadata keys:
      - ``metadata.judge_type``      : one of helpfulness | correctness (G-Eval) |
                                       conciseness | relevance (G-Eval) |
                                       faithfulness (G-Eval)
                                       (default: helpfulness)
      - ``metadata.score_threshold`` : float override for pass threshold
                                       (default: bot quality-gate threshold
                                        for the judge_type, else 0.7)
      - ``outputs.reference``        : reference answer used by correctness /
                                       faithfulness prompts
    """

    def test_live_dataset_judge(self, bot_config, skip_if_no_api_key):
        """Evaluate every example in bot CSV testdata (preferred) or LangSmith dataset."""
        from tdi_ai_testing.openevals.tests.conftest import (
            fetch_langsmith_dataset_examples,
            make_langsmith_client,
        )
        import datetime

        # Dataset resolution: CSV first, LangSmith fallback.
        resolved_csv_path = bot_config.get_dataset_path()
        csv_bundle = (
            _parse_csv_testdata(bot_config.bot_name, csv_path=resolved_csv_path)
            if resolved_csv_path else None
        )

        if csv_bundle:
            rows, csv_source = csv_bundle
            data_source = "csv"
            dataset_label = f"csv::{Path(csv_source).name}"
        else:
            dataset_name = bot_config.langsmith_dataset
            if dataset_name:
                rows = fetch_langsmith_dataset_examples(bot_config)
                data_source = "langsmith"
                data_for_evaluate = dataset_name
                dataset_label = dataset_name
            else:
                pytest.skip(
                    f"No dataset configured for bot '{bot_config.bot_name}'. "
                    "Set environments.<env>.dataset (CSV) or langsmith_dataset in agents_config.json."
                )

        print(f"\n{'='*60}")
        print(f"[{bot_config.bot_name}] LIVE DATASET JUDGE")
        print(f"  Dataset : {dataset_label or '(not set)'}")
        print(f"  Version : latest")
        print(f"  Source  : {data_source}")
        print(f"{'='*60}")
        print(f"  Fetched : {len(rows)} example(s)\n")

        endpoint = bot_config.get_endpoint()
        if not endpoint:
            pytest.skip(f"Bot '{bot_config.bot_name}' has no endpoint configured for env '{bot_config.env}'.")
        endpoint_api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")

        failures: list[str] = []
        evaluator_cache: dict[str, tuple] = {}

        # Pre-initialise G-Eval judge with the bot's config (model/region/creds).
        reset_judge_llm()
        _get_judge_llm(get_test_config=_get_config())

        # ── build langsmith.evaluate()-compatible evaluator functions ────────
        # evaluate() calls: evaluator(run, example) → EvaluationResult
        # We build one closure per judge_type that re-uses the cached Bedrock judge.

        def _make_ls_evaluator(judge_type: str):
            """Return a LangSmith-compatible evaluator closure for judge_type."""
            if judge_type not in evaluator_cache:
                evaluator_cache[judge_type] = _build_evaluator(judge_type)
            evaluator_or_judge, feedback_key = evaluator_cache[judge_type]
            is_geval = judge_type.lower() in _GEVAL_EVALUATORS

            def _evaluator(run, example):  # noqa: ANN001
                inp = example.inputs or {}
                live_out = run.outputs or {}
                expected_out = example.outputs or {}
                meta = example.metadata or {}

                # LangSmith rows can be nested (inputs/reference_outputs) depending on ingestion schema.
                normalized_inputs = inp
                if isinstance(inp.get("inputs"), str) and not _extract_str(inp, "question", "input", "query"):
                    normalized_inputs = {
                        "input": str(inp.get("inputs") or "").strip(),
                        **{k: v for k, v in inp.items() if k != "inputs"},
                    }

                inputs_str  = _extract_str(normalized_inputs,  "question", "input", "Input", "query", "Query")
                outputs_str = _extract_str(live_out,  "answer",   "output", "Output", "response", "Response")
                reference_str = _resolve_reference_output(expected_out, metadata=meta, inputs=inp)

                if is_geval:
                    result = evaluator_or_judge(run, example)
                    score = result.score
                    comment = result.comment or ""
                else:
                    eval_kwargs: dict = {"inputs": inputs_str, "outputs": outputs_str}
                    if reference_str:
                        eval_kwargs["reference_outputs"] = reference_str
                    result = evaluator_or_judge(**eval_kwargs)
                    score = result.get("score", 0)
                    comment = result.get("comment") or result.get("reasoning") or ""

                try:
                    from tdi_ai_testing.aws.rds_tool import RDSTool as Tool
                    Tool.CreateNewRecordToRDS("eval_results", {
                        "bot_name":        bot_config.bot_name,
                        "thread_ref":      str(meta.get("source_row", "")),
                        "turn_number":     1,
                        "eval_type":       "llm_judge",
                        "judge_type":      judge_type,
                        "environment":     bot_config.env,
                        "score":           round(float(score), 4) if score is not None else None,
                        "question":        inputs_str[:2000],
                        "agent_response":  outputs_str[:4000],
                        "reference_answer": (reference_str or "")[:2000],
                        "comment":         str(comment)[:1000],
                        "run_id":          experiment_prefix,
                    })
                except Exception:
                    pass  # DB write failure must never break the eval run

                return {
                    "key":     feedback_key,
                    "score":   score,
                    "comment": comment,
                }

            _evaluator.__name__ = f"llm_judge_{judge_type}"
            return _evaluator

        # Determine which judge types are needed across all rows.
        needed_judge_types: set[str] = set()
        for row in rows:
            inputs = row.get("inputs") or {}
            meta = row.get("metadata") or {}
            expected_out = row.get("outputs") or {}
            for judge_type in _resolve_row_judge_types(meta, expected_out, inputs=inputs):
                needed_judge_types.add(judge_type)

        evaluators_for_ls = [_make_ls_evaluator(jt) for jt in sorted(needed_judge_types)]

        # ── experiment prefix: <bot>-llm-judge-<YYYYMMDD-HHMM> ──────────────
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M")
        experiment_prefix = f"{bot_config.bot_name}-llm-judge-{ts}"
        print(f"  Experiment prefix : {experiment_prefix}")

        report_writer = ConsolidatedEvalReport(
            bot_name=bot_config.bot_name,
            env=bot_config.env,
            experiment=experiment_prefix,
            endpoint=endpoint,
            dataset_label=dataset_label,
        )

        ls_client = make_langsmith_client(bot_config)
        if data_source == "csv":
            managed_dataset_name = (
                f"{bot_config.bot_name}-csv-dataset-"
                f"{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
            )
            data_for_evaluate = _upload_csv_rows_to_langsmith_dataset(
                ls_client=ls_client,
                bot_config=bot_config,
                rows=rows,
                csv_source=csv_source,
                dataset_name=managed_dataset_name,
            )
            print(f"  LangSmith dataset : {managed_dataset_name}")

        # ── target function: generate LIVE output from endpoint per example ────
        def _passthrough_target(inputs: dict) -> dict:  # noqa: ANN001
            """Generate a fresh answer from the deployed agent endpoint."""
            query = _extract_str(inputs, "question", "input", "Input", "query", "Query")
            live_answer = _invoke_live_agent_answer(
                endpoint=endpoint,
                api_key=endpoint_api_key,
                agent_id=bot_config.agent_id,
                assistant_id=bot_config.assistant_id or "react_agent",
                query=query,
            )
            return {
                "output": live_answer,
                "response": live_answer,
            }

        # ── run langsmith.evaluate() ─────────────────────────────────────────
        try:
            from langsmith import evaluate as ls_evaluate  # noqa: PLC0415

            results = ls_evaluate(
                _passthrough_target,
                data=data_for_evaluate,
                evaluators=evaluators_for_ls,
                experiment_prefix=experiment_prefix,
                description=(
                    f"LLM-as-judge run for '{bot_config.bot_name}' "
                    f"(dataset: {dataset_label}, source: {data_source})"
                ),
                metadata={
                    "bot_name":              bot_config.bot_name,
                    "dataset_version":       "latest",
                    "dataset_source":        data_source,
                    "dataset_label":         dataset_label,
                    "bedrock_model_id":      bot_config.bedrock_model_id,
                    "env":                   bot_config.env,
                },
                client=ls_client,
                blocking=True,
            )
        except Exception as exc:
            pytest.fail(f"LLM-judge execution failed: {exc}")

        # ── collect results & apply quality gate ─────────────────────────────
        # ConsolidatedEvalReport is one row per QUESTION with a {evaluator: score}
        # dict (evaluator columns are derived dynamically), so we accumulate each
        # question's judge scores across the inner loop and add a single row after.
        # row_thresholds feeds the report's per-evaluator pass/fail colouring and is
        # applied to the report just before write().
        row_thresholds: dict[str, float] = {}
        for idx, res in enumerate(results, start=1):
            row = rows[idx - 1] if idx <= len(rows) else {}
            inp = row.get("inputs", {})
            out = row.get("outputs", {})
            run_obj = getattr(res, "run", None)
            run_outputs = getattr(run_obj, "outputs", {}) if run_obj is not None else {}
            meta = row.get("metadata") or {}
            row_judge_types = _resolve_row_judge_types(meta, out, inputs=inp)

            # Stable per-question fields (identical across this question's judges).
            inputs_str  = _extract_str(inp, "question", "input", "Input", "query")
            outputs_str = _extract_str(run_outputs or out, "answer", "output", "Output", "response")
            reference_str = _extract_str(
                row.get("outputs") or {}, "reference_answer", "reference", "answer", "expected"
            )

            row_scores: dict[str, float] = {}
            eval_results = res.evaluation_results.get("results", []) if hasattr(res, "evaluation_results") else []
            for er in eval_results:
                eval_key = er.key if hasattr(er, "key") else (er.get("key") if isinstance(er, dict) else _DEFAULT_JUDGE_TYPE)
                eval_key = str(eval_key or _DEFAULT_JUDGE_TYPE).lower()
                score = er.score if hasattr(er, "score") else (er.get("score", 0) if isinstance(er, dict) else 0)
                comment = (er.comment if hasattr(er, "comment") else er.get("comment", "")) or ""
                score_threshold = float(
                    meta.get(f"{eval_key}_score_threshold")
                    or meta.get("score_threshold")
                    or bot_config.quality_gate_thresholds.get(eval_key, 0.7)
                )

                print(f"  [{idx:03d}] judge_type={eval_key:<14} score={score}  threshold={score_threshold:.2f}")
                if comment:
                    print(f"        feedback: {str(comment)[:120]}")

                if eval_key not in row_judge_types:
                    continue

                # A None score means the judge returned nothing → treated as passing
                # (matches prior behaviour) and left out of the score columns.
                passed = score is None or float(score) >= score_threshold
                if score is not None:
                    row_scores[eval_key] = float(score)
                    row_thresholds.setdefault(eval_key, score_threshold)

                if not passed:
                    failures.append(
                        f"  Row {idx} [{eval_key}] score {score} < threshold {score_threshold:.2f}"
                        + (f"\n         Q: {inputs_str[:100]}" if inputs_str else "")
                        + (f"\n         A: {outputs_str[:100]}" if outputs_str else "")
                    )

            if row_scores:
                report_writer.add_row(
                    row_num=idx,
                    question=inputs_str,
                    agent_response=outputs_str,
                    reference_answer=reference_str,
                    scores=row_scores,
                    response_quality=1.0 if (outputs_str or "").strip() else 0.0,
                )

        report_writer.thresholds = row_thresholds
        report_path = report_writer.write()
        print(f"\n{'='*60}")
        print(f"  Experiment : {experiment_prefix}")
        print(f"  Rows evaluated : {len(rows)}")
        print(f"  Quality gate failures : {len(failures)}")
        print(f"  Eval report    : {report_path}")
        print(f"{'='*60}\n")

        assert not failures, (
            f"{len(failures)} row(s) failed LLM-judge quality gate "
            f"for bot '{bot_config.bot_name}' (dataset: {dataset_label}):\n"
            + "\n".join(failures)
        )
