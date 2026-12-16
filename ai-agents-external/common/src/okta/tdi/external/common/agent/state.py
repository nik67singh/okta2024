import time
from collections import deque
from enum import Enum
from typing import Annotated, Any, Literal

from frozendict import frozendict
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import add_messages
from pydantic import BaseModel, Field

from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import safe_len, filter_none, none_if_absent, default_if_absent, default_if_none

EMPTY_STATE = frozendict()


def merge_mapped_messages(left: dict[Any, list], right: dict[Any, list]) -> dict[Any, list]:
    """
    Merges two dictionaries mapping lists of messages, uses shallow copy.
    Left lists preceding right lists in case of key collision, right lists are appended to left lists.
    """
    merged = left.copy()
    for key, val in right.items():
        if key not in merged:
            merged[key] = val
        elif safe_len(val) > 0:
            merged[key].extend(val)
    return merged


def messages_to_text(messages: list[BaseMessage], prefix_type: bool = True, prefix_map: dict | None = None) -> str:
    """
    Note: the built-in get_buffer_string won't work with generic BaseMessage
    """
    return "\n".join([
        f"{default_if_absent(prefix_map, message.type, message.type)}: {message.content}"
        if prefix_type else str(message.content) for message in messages
    ])


class StateConstants(Enum):
    No = "__no__"
    Yes = "__yes__"
    Done = "__done__"
    Action = "__action__"
    Question = "__question__"
    Unknown = "__unknown__"

    @staticmethod
    def of(message: BaseMessage) -> 'StateConstants':
        content = message.content.strip()
        if content == StateConstants.No.value:
            return StateConstants.No
        if content == StateConstants.Yes.value:
            return StateConstants.Yes
        return StateConstants.Unknown


class UserProfile(BaseModel):
    name: str | None = None
    cases: list[dict] | None = None  # [{"case_id": str, "case_status": str, "case_title": str, "case_description": str}]

    def cases_content(self) -> list[str]:
        return [f"{case.get('case_title')}: {case.get('case_description')}" for case in self.cases] if safe_len(self.cases) > 0 else []

    def filter_cases(self, mask: list[bool]):
        if self.cases is None:
            return
        n = min(safe_len(self.cases), safe_len(mask))
        self.cases = [self.cases[i] for i in range(n) if mask[i]]


class IntentState(BaseModel):
    """
    Some intent initiated by a user, this is what user wants to achieve next,
    not their response to clarifying or confirmation questions from the agent.
    """

    # links intent with persisted DB skills
    skill_id: str | None = None
    category_id: str | None = None

    topic: str | None = None  # e.g. category description (e.g. VPN configuration) or action description (e.g. Create new user)
    is_follow_up: bool | None = None  # whether user's intent is to follow up on some past interaction, if False, means intent is new
    intent_type: Literal["question", "action"] | None = None


class MessageMetadata(BaseModel):
    timestamp: float | None = None  # seconds since epoch
    tags: list[str] | None = None  # any arbitrary tags, diagnostic, etc.
    lang: str | None = None  # ISO2 code
    run_id: str | None = None
    thread_id: str | None = None
    intent: IntentState | None = None

    def apply(self, message: BaseMessage,
              time_override: float | None = None,
              time_default: float | None = None,
              extra_tags: str | list[str] | None = None) -> BaseMessage:
        message.additional_kwargs.update(filter_none({
            "tags": self.tags,
            "lang": self.lang,
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "timestamp": self.timestamp,
            # this will be stored in serialized form, when deserialized, it will be a dictionary,
            # so we store it as dictionary from the beginning to have uniform read/write operations.
            "intent": None if self.intent is None else self.intent.model_dump()
        }))
        if time_override is not None:
            message.additional_kwargs["timestamp"] = time_override
        if "timestamp" not in message.additional_kwargs and time_default is not None:
            message.additional_kwargs["timestamp"] = time_default
        if extra_tags is not None:
            message.additional_kwargs["tags"] = self.__merge_tags(self.tags, extra_tags)
        return message

    def add_tags(self, tags: str | list[str]) -> 'MessageMetadata':
        self.tags = self.__merge_tags(self.tags, tags)
        return self

    @staticmethod
    def __merge_tags(existing_tags: list[str] | None, new_tags: str | list[str] | None) -> list[str] | None:
        if existing_tags is None and new_tags is None:
            return None
        res_tags = default_if_none(existing_tags, [])
        if isinstance(new_tags, str):
            return list({*res_tags, new_tags})
        elif isinstance(new_tags, list):
            return list({*res_tags, *new_tags})
        return res_tags

    @staticmethod
    def tag(message: BaseMessage, tags: str | list[str]):
        message.additional_kwargs["tags"] = MessageMetadata.__merge_tags(MessageMetadata.tags_of(message), tags)

    @staticmethod
    def set_time(message: BaseMessage, ts: float | None = None):
        message.additional_kwargs["timestamp"] = time.time() if ts is None else ts

    @staticmethod
    def from_state(state: 'ChatAgentState', config: RunnableConfig) -> 'MessageMetadata':
        return MessageMetadata(
            lang=state.lang,
            run_id=config["metadata"]["run_id"],
            thread_id=config["metadata"]["thread_id"],
            intent=state.intent
        )

    @staticmethod
    def of(message: BaseMessage) -> 'MessageMetadata':
        return MessageMetadata(
            tags=message.additional_kwargs.get("tags"),
            lang=message.additional_kwargs.get("lang"),
            run_id=message.additional_kwargs.get("run_id"),
            thread_id=message.additional_kwargs.get("thread_id"),
            timestamp=message.additional_kwargs.get("timestamp"),
            intent=None if message.additional_kwargs.get("intent") is None
            else IntentState(**message.additional_kwargs.get("intent"))
        )

    @staticmethod
    def tags_of(message: BaseMessage) -> list[str] | None:
        return message.additional_kwargs.get("tags")

    @staticmethod
    def time_of(message: BaseMessage) -> float | None:
        return message.additional_kwargs.get("timestamp")

    @staticmethod
    def ms_time_of(message: BaseMessage) -> float | None:
        sec = message.additional_kwargs.get("timestamp")
        return None if sec is None else sec * 1000

    @staticmethod
    def topic_of(message: BaseMessage) -> str | None:
        return none_if_absent(message.additional_kwargs.get("intent"), "topic")

    @staticmethod
    def is_follow_up_of(message: BaseMessage) -> bool | None:
        return none_if_absent(message.additional_kwargs.get("intent"), "is_follow_up")

    @staticmethod
    def run_id_of(message: BaseMessage) -> str | None:
        return message.additional_kwargs.get("run_id")


class ChatInputState(BaseModel):
    is_authenticated: bool = False
    input_message: BaseMessage
    session_id: str | None = None
    identity_ref_id: str | None = None
    verbose: bool = False
    stream_enabled: bool = False
    include_prompt: bool = False  # e.g. for evaluation purposes


class ChatOutputState(BaseModel):
    session_id: str
    output_messages: list[BaseMessage]
    prompt_message: SystemMessage | None = None
    log_messages: list[BaseMessage] | None = None
    identity_ref_id: str | None = None
    stream_done: bool = False  # used only for streaming responses to indicate the end of the stream


class ChatAgentState(BaseModel):
    """
    The state messages lifecycle is as follows:
    - input message always new
    - output messages always new
    - thread messages consolidated messages from previous runs - chat history
    - data messages collected from external knowledge bases and datasets, including tool calls
    - run messages always new messages generated during current run
    input message + run messages consolidated to thread messages after each run

    IMPORTANT: all attributes must have default values or be optional, otherwise the state update can be error-prone and hard to maintain.
    """

    # current run input/output messages
    input_message: BaseMessage | None = None

    # Output messages may include snippets, which won't be part of the historical messages because those won't have an impact on the conversation context.
    # The snippets are not LLM's outputs, though will be instantiated as AIMessages, from user's perspective those still come from AI agent.
    # The snippets mostly used for user's experience and give a user an impression of an intelligent agent, especially during streaming responses.
    # Actions will decide if a message should go to historical and output or just output messages.
    output_messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # same thread previous runs' messages
    thread_messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # external knowledge base, datasets or tool results messages, it may or may not be shared between runs, depending on the use case
    data_messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # session scope
    session_id: str | None = None
    identity_ref_id: str | None = None
    intent: IntentState | None = None

    # internal run scope
    is_blocked: bool = False  # guardrail block
    user_profile: UserProfile | None = None
    is_authenticated: bool = False  # this has run scope as it may change between runs
    lang: str | None = None
    is_error: bool = False  # agent stopped functioning correctly due runtime errors, not user input/llm errors
    error_message: str | None = None
    verbose: bool = False
    stream_enabled: bool = False
    stream_done: bool = False  # for state composition

    include_prompt: bool = False
    prompt_message: SystemMessage | None = None

    # messages generated during the current run, will be consolidated to thread_messages after each run and cleaned up for the next run
    # put RemoveMessage(id=REMOVE_ALL_MESSAGES) as the 1st message to clear persisted messages from the previous run when starting a new run
    run_messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # messages for logging and debugging purposes, always run scope, populated only in verbose mode
    log_messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # TODO: ACTIONS, PLAN SHOULD BE A DAG
    action_plan: dict[str, str] | None = Field(default_factory=dict)
    next_tool: str | None = None

    def history_messages(self) -> list[BaseMessage]:
        return self.lookback_messages(runs=int(Env.current().chat_history_runs))

    def lookback_messages(self, runs: int = 1, limit: int = 100) -> list[BaseMessage]:
        """
        It is assumed all historical messages are grouped by runs and ordered from oldest to newest
        Note: it doesn't include this run messages.
        """
        if limit < 1 or runs < 1 or safe_len(self.thread_messages) == 0:
            return []
        collected_runs = set()
        stack = deque()
        for i in range(safe_len(self.thread_messages) - 1, -1, -1):
            run_id = MessageMetadata.run_id_of(self.thread_messages[i])
            if run_id is None:
                continue  # ignore orphan messages
            collected_runs.add(run_id)
            if len(collected_runs) > runs:
                break
            stack.appendleft(self.thread_messages[i])
            if len(stack) >= limit:
                break
        return list(stack)

    def intent_messages(self, limit: int = 100) -> list[BaseMessage]:
        """
        If intent is not follow-up, then just current run messages.
        If intent is follow-up, then take all the messages until the most recent not follow-up + all the messages of that follow-up run.
        """
        if not self.has_intent() or self.intent.topic is None:
            return []
        stack = deque()
        topic_start_run_id = None
        for i in range(safe_len(self.thread_messages) - 1, -1, -1):
            if MessageMetadata.topic_of(self.thread_messages[i]) != self.intent.topic:
                continue  # ignore messages not related to the intent topic
            if topic_start_run_id is not None:
                run_id = MessageMetadata.run_id_of(self.thread_messages[i])
                if run_id is None:
                    continue  # ignore orphan messages
                if run_id != topic_start_run_id:
                    break
            else:
                is_follow_up = MessageMetadata.is_follow_up_of(self.thread_messages[i])
                if is_follow_up is None:
                    continue  # ignore orphan messages
                if not is_follow_up:
                    topic_start_run_id = MessageMetadata.run_id_of(self.thread_messages[i])
            stack.appendleft(self.thread_messages[i])
            if len(stack) >= limit:
                break
        return list(stack)

    def has_intent(self) -> bool:
        return self.intent is not None and self.intent.intent_type is not None

    def is_question_intent(self) -> bool:
        return self.has_intent() and self.intent.intent_type == "question"

    def is_action_intent(self) -> bool:
        return self.has_intent() and self.intent.intent_type == "action"

    def update_dict(self) -> dict[str, Any]:
        """
        Use this method to get a dictionary for state update expected from graph node action.
        This method helps to stay in an object-oriented space and avoid error-prone dictionaries referencing attributes of this class as string keys.

        IMPORTANT: we can't use pydantic model_dump as it will recursively convert everything to dict losing the type information
        and causing langchain validation utils to fail. At the same time the recursive serialization is not needed,
        all we need is to turn just top-level attributes to dict.

        :return: 'update dictionary' with explicitly set fields only (including None).
        """
        set_fields = self.model_fields_set  # fields explicitly set, including those set to None, this is what we need
        # log_messages will never be explicitly set, it's only populated through log_if_verbose method
        set_fields = [*set_fields, "log_messages"] if self.verbose and safe_len(self.log_messages) > 0 else set_fields
        computed_fields = self.model_computed_fields.keys()
        return {key: getattr(self, key) for key in set_fields if key not in computed_fields}

    def log_if_verbose(self, m: str | BaseMessage | list[str] | list[BaseMessage] | None) -> 'ChatAgentState':
        if m is None or not self.verbose:
            return self
        messages = [m] if isinstance(m, str) or isinstance(m, BaseMessage) else m
        if safe_len(messages) > 0:
            for it in messages:
                entity = it if isinstance(it, BaseMessage) else SystemMessage(content=it)
                self.log_messages.append(entity)
        return self
