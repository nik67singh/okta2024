"""A2A judge prompt — template-based, loads metrics from YAML.

Metric definitions are loaded from testdata/baseline_metrics.yaml (synced from
ai-agents-external/eval/resources/baseline_metrics.yaml). When dev team updates
metric definitions, just copy the YAML file — no code changes needed.

The judge prompt template matches a2a.yaml (judge: key) from the dev team's repo.

Last synced: 2026-05-31
Source:
  - Template: ai-agents-external/backend/resources/prompts/a2a.yaml (judge: key)
  - Metrics: ai-agents-external/eval/resources/baseline_metrics.yaml
"""

from pathlib import Path

import yaml

_METRICS_PATH = Path(__file__).parent / "testdata" / "baseline_metrics.yaml"

_JUDGE_TEMPLATE = """\
You are an expert Quality Assurance Judge specializing in evaluating AI Assistant responses.
Your goal is to provide a fair, objective, and detailed critique of an assistant's responses based on a specific user query.

Evaluate the response based on the following dimensions using a continuous scale from 0.0 to 1.0.
You are encouraged to use decimals (e.g., 0.2, 0.65, 0.9) to provide a precise reflection of quality:

{metrics}

Follow these steps strictly before providing a final score:
1. Analyze the Intent: Summarize what the user is actually asking for.
2. Critique the Response: Evaluate the response against the dimensions above. Point out specific strengths and weaknesses.
3. Reasoning: Explain why you are assigning specific scores. Be critical but fair.
4. Scoring: Provide a score using continuous scale from 0.0 to 1.0 for each dimension above.
5. Grading Note: Use 0.05 increments or decrements for scoring to allow for nuance in evaluation. Avoid rounding to whole numbers.

User's query was:
{{{{user_query}}}}

AI Assistant received the following instructions to answer the user's query.
The instructions also include ground truth knowledge base context, chat history and user's query:
\"\"\"
{{{{instructions_content}}}}
\"\"\"

AI Assistant replied:
{{{{assistant_response}}}}

Provide your evaluation verdict in the following JSON format:
{{
    "verdict": {{
        "user_intent": "...",
        "scores": {{
            {scores}
        }},
        "reasoning": {{
            {reasoning}
        }}
    }}
}}

Your evaluation verdict in the JSON format:"""


def _load_metrics() -> dict:
    with open(_METRICS_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_judge_prompt() -> str:
    """Build the A2A judge prompt from template + YAML metrics."""
    metrics = _load_metrics()

    metrics_block = "\n\n".join(
        f"{i}. {m['name']} ({m['score_range']} score): {m['definition']}\n"
        f" - ({m['scoring_guide']})"
        for i, m in enumerate(metrics.values(), 1)
    )

    scores_block = ",\n            ".join(f'"{mid}": 0' for mid in metrics)
    reasoning_block = ",\n            ".join(f'"{mid}": "..."' for mid in metrics)

    return _JUDGE_TEMPLATE.format(
        metrics=metrics_block,
        scores=scores_block,
        reasoning=reasoning_block,
    )


A2A_JUDGE_PROMPT = build_judge_prompt()
