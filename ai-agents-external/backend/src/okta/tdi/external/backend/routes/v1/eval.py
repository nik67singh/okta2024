from dataclasses import dataclass

from fastapi import status, APIRouter

from okta.tdi.external.backend.a2a.chat import chat_iterator, Tone, QuestionType, chat_entry
from okta.tdi.external.backend.a2a.eval import judge_eval, Metric
from okta.tdi.external.common.utils import logger

log = logger(__name__)


router = APIRouter()


@dataclass
class QueryEvalRequest:
    input_content: str
    metrics: dict


@dataclass
class SynthEvalRequest:
    chat_length: int
    chats_count: int
    metrics: dict


@router.post("/judge/query", status_code=status.HTTP_200_OK)
async def post_judge_query_eval(request: QueryEvalRequest):
    metrics = Metric.from_dict(request.metrics)
    entry = await chat_entry(input_query=request.input_content, include_prompt=True)
    return await judge_eval(entry, metrics)


@router.post("/judge/synth", status_code=status.HTTP_200_OK)
async def post_judge_synth_eval(request: SynthEvalRequest):
    metrics = Metric.from_dict(request.metrics)
    res = {
        "chats": []
    }
    for i in range(request.chats_count):
        chat_dict = {"chat": {
            "entries": []
        }}
        async for e in chat_iterator(chat_length=request.chat_length,
                                     min_words=1,
                                     max_words=20,
                                     include_prompt=True,
                                     tone_distrib={Tone.NEUTRAL: 1.0},
                                     question_distrib={QuestionType.NEW_TOPIC: 0.001, QuestionType.FOLLOW_UP: 0.999}):
            eval_result = await judge_eval(e, metrics)
            chat_dict["chat"]["entries"].append(eval_result)
        res["chats"].append(chat_dict)
    return res
