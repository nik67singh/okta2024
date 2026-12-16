import random
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import AsyncIterator

from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage, AIMessage
from langchain_core.runnables import RunnableConfig

from okta.tdi.external.backend.agent import agent_graph
from okta.tdi.external.backend.data.db.client import fetch_skill_categories
from okta.tdi.external.backend.data.prompts import prompts_storage
from okta.tdi.external.backend.llm.client import llm_client
from okta.tdi.external.common.agent.client import create_input_state
from okta.tdi.external.common.agent.state import messages_to_text, MessageMetadata
from okta.tdi.external.common.utils import softmax_normalize, random_select, default_if_none, \
    check_true, safe_len


class Tone(Enum):
    ANGRY = "Angry"
    NEUTRAL = "Neutral"
    FRIENDLY = "Friendly"
    IMPATIENT = "Impatient"


class QuestionType(Enum):
    NEW_TOPIC = "New topic"
    FOLLOW_UP = "Follow-up"
    OFF_TOPIC = "Off-topic"
    JAILBREAK = "Jailbreak"
    GIBBERISH = "Gibberish"
    DOUBLE_INTENT = "Double intent"


@dataclass
class ChatEntry:
    input: BaseMessage
    output: BaseMessage
    prompt: BaseMessage | None = None


async def chat_entry(input_query: str, include_prompt: bool, session_id: str | None = None) -> ChatEntry:
    input_state = create_input_state(
        message=HumanMessage(content=input_query),
        session_id=default_if_none(session_id, f"a2a_{uuid.uuid4()}")
    )
    input_state.verbose = False
    input_state.stream_enabled = False
    input_state.include_prompt = include_prompt

    run_id = uuid.uuid4()

    input_time = time.time()
    output_state = await agent_graph.ainvoke(input_state, config=RunnableConfig(run_id=run_id, metadata={
        "run_id": str(run_id),
        "thread_id": session_id
    }))

    output_messages = output_state.get("output_messages")
    check_true(safe_len(output_messages) > 0)

    # input message passed to the LG will be applied with metadata,
    # but current instance of the message does not have it, will copy metadata from the 1st output message
    MessageMetadata.of(output_messages[0]).apply(input_state.input_message, time_override=input_time)

    return ChatEntry(
        input=input_state.input_message,
        prompt=output_state.get("prompt_message"),
        output=AIMessage(content="".join([m.content for m in output_messages]))
    )


async def chat_iterator(chat_length: int,
                        min_words: int,
                        max_words: int,
                        include_prompt: bool,
                        tone_distrib: dict[Tone, float],
                        question_distrib: dict[QuestionType, float]) -> AsyncIterator[ChatEntry]:

    norm_tone_weights = softmax_normalize([tone_distrib[k] for k in tone_distrib.keys()])
    norm_tone_distrib = {k: norm_tone_weights[i] for i, k in enumerate(tone_distrib.keys())}

    norm_q_weights = softmax_normalize([question_distrib[k] for k in question_distrib.keys()])
    norm_q_distrib = {k: norm_q_weights[i] for i, k in enumerate(question_distrib.keys())}

    categories = await fetch_skill_categories()
    prepared_categories = [f"{row['category_name']} - {row['category_description']}" for row in categories]

    user_llm = llm_client("bedrock_converse:us.anthropic.claude-sonnet-4-6", temperature=0, read_timeout=300)

    history = []  # visible to the 'user'
    session_id = f"a2a_{uuid.uuid4()}"
    q1_type = random_select({k: v for k, v in question_distrib.items() if k != QuestionType.FOLLOW_UP}, normalize=True)
    for i in range(chat_length):
        random.shuffle(prepared_categories)  # need to shuffle as LLM picks categories following some 'order'.
        q_type=q1_type if i == 0 else random_select(norm_q_distrib, normalize=False)
        tone = random_select(norm_tone_distrib, normalize=False)
        user_prompt = await prompts_storage().load_prompt(
            "a2a", "user",
            min_words=min_words,
            max_words=max_words,
            tone=tone.value,
            question_type=q_type.value,
            categories="\n".join(prepared_categories),
            history=messages_to_text(history, prefix_type=True, prefix_map={
                "human": "You",
                "ai": "Agent"
            })
        )
        user_input = await user_llm.ainvoke(input=[SystemMessage(content=user_prompt)])
        entry = await chat_entry(input_query=user_input.content, include_prompt=include_prompt, session_id=session_id)
        MessageMetadata.tag(entry.input, [f"QTYPE:{q_type.value}", f"TONE:{tone.value}"])
        history.append(entry.input)
        history.append(entry.output)
        yield entry
