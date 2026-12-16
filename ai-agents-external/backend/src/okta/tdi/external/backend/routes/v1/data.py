import random
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, status
from langchain_core.messages import SystemMessage, BaseMessage

from okta.tdi.external.backend.a2a.chat import chat_iterator, Tone, QuestionType
from okta.tdi.external.backend.data.db.client import insert_utterances, fetch_skill_categories, agent_db_cursor, \
    update_category_description, delete_category_utterances, insert_category
from okta.tdi.external.backend.data.prompts import FilePromptStorage
from okta.tdi.external.backend.embed.model import embed_iterator
from okta.tdi.external.backend.llm.client import llm_client
from okta.tdi.external.common.agent.state import MessageMetadata
from okta.tdi.external.common.aws.s3 import async_s3_json_upload, async_s3_json, \
    async_s3_list
from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import logger, safe_len, filter_none, default_if_none

log = logger(__name__)


router = APIRouter()


@dataclass
class SynthUtterancesRequest:
    size: int
    category: str
    description: str
    examples: list[str]


@router.post("/synth/utterances", status_code=status.HTTP_200_OK)
async def post_synth_utterances(request: SynthUtterancesRequest):
    if request.size <= 0:
        return {"message": "Size must be greater than 0."}
    capped_size = min(100, request.size)

    prompts_storage = FilePromptStorage("resources/prompts")
    prompt = await prompts_storage.load_prompt(
        category="synth",
        name="utterances",
        size_var=capped_size,
        category_var=request.category,
        description_var=request.description,
        examples_var="\n".join(request.examples)
    )

    log.info(f"Calling LLM to synthesize utterances for '{request.category}' category, size={capped_size}...")
    llm = llm_client("bedrock_converse:us.anthropic.claude-sonnet-4-6", temperature=0, read_timeout=300)
    message = await llm.ainvoke(input=[SystemMessage(content=prompt)])

    s3_key = f"utterances/{request.category.replace(' ', '_').lower()}.json"
    utterances = [it.strip() for it in message.content.split("\n")]
    log.info(f"Synthesized {len(utterances)} utterances for '{request.category}' category")
    utterances = list(filter(lambda it: 10 <= len(it) <= 150, utterances))
    log.info(f"After processing left {len(utterances)} utterances for '{request.category}' category")

    await async_s3_json_upload(Env.current().app_bucket, s3_key, {
        "category": request.category,
        "description": request.description,
        "utterances": [*request.examples, *utterances]
    })
    return {
        "message": f"Uploaded {len(request.examples) + len(utterances)} "
                   f"({len(request.examples)} examples, {len(utterances)} synthesized) to {s3_key}"
    }


@dataclass
class IngestUtterancesRequest:
    skill_id: str


@router.post("/ingest/utterances", status_code=status.HTTP_200_OK)
async def post_embed_ingest(request: IngestUtterancesRequest):

    categories = await fetch_skill_categories()
    category_name_to_id = {it["category_name"]: str(it["category_id"]) for it in categories}
    categories_by_ids = {str(it["category_id"]): it for it in categories}


    key = "utterances"
    s3_list = await async_s3_list(Env.current().app_bucket, key, output="key", predicate=lambda it: it.endswith(".json"))
    for json_s3_key in s3_list:
        utter_json = await async_s3_json(Env.current().app_bucket, json_s3_key)
        name = utter_json["category"]
        description = utter_json["description"]
        utterances = utter_json.get("utterances")
        if safe_len(utterances) == 0:
            log.info(f"Skipping {name} because no utterances found in {json_s3_key}")
            continue
        async with agent_db_cursor() as cur:
            if name in category_name_to_id:
                category_id = category_name_to_id[name]
                log.info(f"Category '{name}' already exists, re-ingesting utterances to existing category, id = {category_id}")
                if safe_len(description) > 0 and description != categories_by_ids[category_id]["category_description"]:
                    log.info(f"Updating description for '{name}' category, id = {category_id}")
                    await update_category_description(category_id, description, cursor=cur)
                deleted_rows = await delete_category_utterances(category_id, cursor=cur)
                log.info(f"Deleted {deleted_rows} utterances of '{name}' category, id = {category_id}")
            else:
                category_id = await insert_category(name, description, cursor=cur)
                log.info(f"Created new category '{name}', id = {category_id}")
            async for batch in embed_iterator(utterances, batch_size=128, output_batch=True, only_vectors=False):
                await insert_utterances(
                    skill_id=request.skill_id,
                    category_id=category_id,
                    utterances=batch,
                    cursor=cur
                )
            log.info(f"Ingested {len(utterances)} utterances of '{name}' category, id = {category_id}")

    log.info("Refreshing skill categories cache after ingestion")
    await fetch_skill_categories(cache_refresh=True)

    return {"message": "Ingestion completed"}


@dataclass
class SynthChatsRequest:
    size: int
    min_length: int
    max_length: int
    min_words: int
    max_words: int
    tone_distrib: dict[str, float]
    question_distrib: dict[str, float]
    synth_id: str | None = None
    output: Literal["s3", "response"] = "s3"


@router.post("/synth/chats", status_code=status.HTTP_200_OK)
async def post_synth_chats(request: SynthChatsRequest):

    def format_message(msg: BaseMessage) -> str:
        if msg.type == "human":
            tags = default_if_none(MessageMetadata.tags_of(msg), [])
            tone = next((tag.split(":")[1] for tag in tags if tag.startswith("TONE:")), None)
            qtype = next((tag.split(":")[1] for tag in tags if tag.startswith("QTYPE:")), None)
            formatted_tags = ", ".join(filter_none([tone, qtype]))
            if safe_len(formatted_tags) > 0:
                return f"{msg.type.upper()} [{formatted_tags}]: {msg.content}"
        return f"{msg.type.upper()}: {msg.content}"

    response = {"chats": []}
    for i in range(request.size):
        chat_history = []
        length = random.randint(request.min_length, request.max_length)
        async for m in chat_iterator(chat_length=length,
                                     min_words=request.min_words,
                                     max_words=request.max_words,
                                     include_prompt=False,
                                     tone_distrib={Tone[k]: v for k, v in request.tone_distrib.items()},
                                     question_distrib={QuestionType[k]: v for k, v in request.question_distrib.items()}):
            chat_history.append(m)
        if safe_len(chat_history) == 0:
            continue
        session_id = MessageMetadata.of(chat_history[0]).thread_id
        chat_dict = {
            "session_id": session_id,
            "chat": [format_message(m) for m in chat_history]
        }
        if request.output == "s3":
            s3_key = f"chats/{session_id}.json" if safe_len(request.synth_id) == 0 else f"chats/{request.synth_id}_{session_id}.json"
            await async_s3_json_upload(Env.current().app_bucket, s3_key, chat_dict)
        else:
            response["chats"].append(chat_dict)
    return response