import json
from dataclasses import dataclass

from langchain_core.messages import SystemMessage

from okta.tdi.external.backend.a2a.chat import ChatEntry
from okta.tdi.external.backend.data.prompts import prompts_storage
from okta.tdi.external.backend.llm.client import llm_client
from okta.tdi.external.common.utils import safe_float


@dataclass
class Metric:
    id: str
    name: str
    definition: str
    score_range: str
    scoring_guide: str

    @staticmethod
    def from_dict(d: dict) -> list['Metric']:
        return [Metric(id=key, **val) for key, val in d.items()]


@dataclass
class Verdict:
    user_intent: str
    scores: dict[str, float]
    reasoning: dict[str, float]

    @staticmethod
    def from_judge(content: str) -> 'Verdict':
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.endswith("```"):
            content = content[:-3]
        data = json.loads(content)
        return Verdict(
            user_intent=data["verdict"]["user_intent"],
            scores={k: safe_float(v) for k, v in data["verdict"]["scores"].items()},
            reasoning=data["verdict"]["reasoning"]
        )


@dataclass
class ChatEvalResult:
    input_content: str
    output_content: str
    verdict: Verdict


async def judge_eval(entry: ChatEntry, metrics: list[Metric]) -> ChatEvalResult:

    scores_format = ",\n".join([f'"{m.id}": 0' for m in metrics])
    reasoning_format = ",\n".join([f'"{m.id}": "..."' for m in metrics])
    metrics_format = "\n\n".join(
        [f"{i + 1}. {m.name} ({m.score_range}): {m.definition}\n- ({m.scoring_guide})" for i, m in enumerate(metrics)]
    )

    judge_prompt = await prompts_storage().load_prompt(
        "a2a", "judge",
        metrics=metrics_format,
        scores=scores_format,
        reasoning=reasoning_format,
        user_query=entry.input.content,
        assistant_response=entry.output.content,
        instructions_content=entry.prompt.content,
    )

    judge_llm = llm_client("bedrock_converse:us.anthropic.claude-opus-4-6-v1", temperature=0, read_timeout=300)

    verdict = Verdict.from_judge(
        (await judge_llm.ainvoke(input=[SystemMessage(content=judge_prompt)])).content
    )
    return ChatEvalResult(
        input_content=entry.input.content,
        output_content=entry.output.content,
        verdict=verdict
    )
