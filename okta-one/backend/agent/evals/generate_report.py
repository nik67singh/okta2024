"""Generate Excel report from LangSmith eval experiment results.

Creates a detailed per-example breakdown showing why each example scored
below 80% on any evaluator, including the G-Eval chain-of-thought reasoning.

Usage:
    python -m evals.generate_report --experiment <experiment-name>
    python -m evals.generate_report --experiment <experiment-name> --threshold 0.8
"""
import argparse
import os
import sys
from datetime import datetime

import dotenv
import pandas as pd

dotenv.load_dotenv()

from evals.langsmith_client import get_client


SCORE_THRESHOLD = 0.8
EVALUATORS = [
    "correctness",
    "hallucination",
    "relevance",
    "specificity",
    "semantic_similarity",
    "format_compliance",
    "fallback_quality",
    "answer_grounding",
]

# Only these evaluators trigger inclusion in the "below threshold" report.
CORE_EVALUATORS = [
    "correctness",
    "hallucination",
]


def _get_question_from_inputs(inputs: dict) -> str:
    messages = inputs.get("messages", [])
    if messages:
        return messages[0].get("content", "")
    return ""


def generate_report(experiment_name: str, threshold: float = SCORE_THRESHOLD) -> str:
    client = get_client()

    # Find the project
    projects = list(client.list_projects())
    project = None
    for p in projects:
        if p.name == experiment_name:
            project = p
            break

    if not project:
        print(f"ERROR: Experiment '{experiment_name}' not found.")
        print("Recent experiments:")
        # Try listing by reference dataset
        all_projects = sorted(projects, key=lambda x: x.start_time or datetime.min, reverse=True)
        for p in all_projects[:10]:
            print(f"  {p.name}")
        sys.exit(1)

    print(f"Found experiment: {project.name} (id={project.id})")

    # Get all runs
    runs = list(client.list_runs(project_id=project.id))
    print(f"Total runs: {len(runs)}")

    # Collect per-example data
    rows = []
    for run in runs:
        # Get feedback for this run
        feedbacks = list(client.list_feedback(run_ids=[run.id]))

        # Extract question
        inputs = run.inputs or {}
        question = _get_question_from_inputs(inputs)

        # Extract agent answer
        outputs = run.outputs or {}
        agent_answer = outputs.get("final_answer", "")

        # Extract reference
        reference = ""
        if run.reference_example_id:
            try:
                example = client.read_example(run.reference_example_id)
                reference = (example.outputs or {}).get("final_answer", "")
            except Exception:
                pass

        # Build scores and comments
        scores = {}
        comments = {}
        for fb in feedbacks:
            if fb.key in EVALUATORS:
                scores[fb.key] = fb.score
                comments[fb.key] = fb.comment or ""

        # Check if any CORE evaluator score is below threshold
        below_threshold = {
            k: v for k, v in scores.items()
            if v is not None and v < threshold and k in CORE_EVALUATORS
        }

        if not below_threshold:
            continue

        row = {
            "question": question,
            "agent_answer": agent_answer,
            "reference_answer": reference,
            "run_id": str(run.id),
        }

        # Add scores and reasons for CORE evaluators only
        for evaluator in CORE_EVALUATORS:
            row[f"score_{evaluator}"] = scores.get(evaluator)
            score = scores.get(evaluator)
            if score is not None and score < threshold:
                row[f"reason_{evaluator}"] = comments.get(evaluator, "")
            else:
                row[f"reason_{evaluator}"] = ""

        row["failed_evaluators"] = ", ".join(
            f"{k}={v:.2f}" for k, v in sorted(below_threshold.items(), key=lambda x: x[1])
        )

        rows.append(row)

    print(f"Examples below {threshold*100:.0f}% threshold: {len(rows)} / {len(runs)}")

    if not rows:
        print("All examples passed! No report needed.")
        return ""

    # Create DataFrame
    df = pd.DataFrame(rows)

    # Reorder columns
    fixed_cols = ["question", "agent_answer", "reference_answer", "failed_evaluators", "run_id"]
    score_cols = [f"score_{e}" for e in CORE_EVALUATORS]
    reason_cols = [f"reason_{e}" for e in CORE_EVALUATORS]
    col_order = fixed_cols + score_cols + reason_cols
    col_order = [c for c in col_order if c in df.columns]
    df = df[col_order]

    # Sort by number of failures (worst first)
    df["_n_failures"] = df["failed_evaluators"].apply(lambda x: len(x.split(",")))
    df = df.sort_values("_n_failures", ascending=False).drop(columns=["_n_failures"])

    # Write to Excel
    output_dir = os.path.join(os.path.dirname(__file__), "reports")
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = experiment_name.replace("/", "_")[:50]
    output_path = os.path.join(output_dir, f"{safe_name}_{timestamp}.xlsx")

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Below Threshold", index=False)

        # Summary sheet
        summary_data = []
        for evaluator in EVALUATORS:
            col = f"score_{evaluator}"
            if col in df.columns:
                all_scores = [s for s in df[col] if s is not None]
                if all_scores:
                    summary_data.append({
                        "evaluator": evaluator,
                        "examples_below_80": len([s for s in all_scores if s < threshold]),
                        "mean_score_of_failures": sum(s for s in all_scores if s < threshold) / max(len([s for s in all_scores if s < threshold]), 1),
                    })
        if summary_data:
            pd.DataFrame(summary_data).to_excel(writer, sheet_name="Summary", index=False)

    print(f"Report saved: {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate eval report from LangSmith experiment")
    parser.add_argument("--experiment", required=True, help="Experiment/project name in LangSmith")
    parser.add_argument("--threshold", type=float, default=SCORE_THRESHOLD, help="Score threshold (default 0.8)")
    args = parser.parse_args()

    generate_report(args.experiment, args.threshold)
