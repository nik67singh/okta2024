import traceback
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Coroutine

from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph

from okta.tdi.external.backend.graph.actions.base_actions import setup, noop, consolidate, catch_error, summarize_data
from okta.tdi.external.backend.graph.actions.chat_actions import chat
from okta.tdi.external.backend.graph.actions.guard_actions import apply_input_guardrails
from okta.tdi.external.backend.graph.actions.intent_actions import detect_intent
from okta.tdi.external.backend.graph.actions.tools_actions import add_knowledge, personalize
from okta.tdi.external.common.agent.state import ChatAgentState
from okta.tdi.external.common.utils import not_none, logger

log = logger(__name__)


@dataclass(frozen=True)
class Node:
    name: str
    action: Callable[[ChatAgentState], Coroutine] | Callable[[ChatAgentState, RunnableConfig], Coroutine]


@dataclass(frozen=True)
class Transition:
    """
    Generalization of an edge, may have multiple target nodes with attached policy
    applied at runtime to resolve the target edge as function of source Node and current state.
    If there is only one target node, then the policy is ignored or can be seen as trivial
    and transition is reduced to an ordinary edge.
    """
    source: Node | CompiledStateGraph
    target: Node | list[Node] | CompiledStateGraph | list[CompiledStateGraph]
    policy: Callable[[ChatAgentState], Node | CompiledStateGraph] | None = None

    def __call__(self, state: ChatAgentState) -> str:
        if self.is_edge():
            return self.target.name
        if len(self.target) == 1:
            return self.target[0].name
        res = not_none(
            not_none(self.policy, f"Missing transition policy from {self.source.name}")(state),
            f"Transition policy from {self.source.name} returned invalid node: None"
        )
        log.info(f"Transition from {self.source.name} to {res.name}")
        return res.name

    def is_edge(self) -> bool:
        return not isinstance(self.target, list)

    def nodes(self) -> list[Node]:
        return [self.source, self.target] if self.is_edge() else [self.source, *self.target]

class Nodes(Enum):
    END = Node(name=END, action=noop)
    START = Node(name=START, action=noop)
    SETUP = Node(name="setup", action=setup)
    CHAT = Node(name="chat", action=chat)
    DETECT_INTENT = Node(name="detect_intent", action=detect_intent)
    ADD_KNOWLEDGE = Node(name="add_knowledge", action=add_knowledge)
    PERSONALIZE = Node(name="personalize", action=personalize)
    SUMMARIZE_DATA = Node(name="summarize_data", action=summarize_data)
    PLAN_TOOLS = Node(name="plan_tools", action=noop)
    DECIDE_NEXT_TOOL = Node(name="decide_next_tool", action=noop)
    CALL_TOOL = Node(name="call_tool", action=noop)
    CATCH_ERROR = Node(name="catch_error", action=catch_error)
    CONSOLIDATE = Node(name="consolidate", action=consolidate)
    # output guardrails applied on the fly, during buffered streaming
    APPLY_INPUT_GUARDRAILS = Node(name="apply_input_guardrails", action=apply_input_guardrails)

    def to(self, target: 'Nodes | CompiledStateGraph') -> Transition:
        return Transition(source=self.value, target=target.value if isinstance(target, Nodes) else target)

    def to_many(self, *targets: 'Nodes | CompiledStateGraph', policy: Callable[[ChatAgentState], Node | CompiledStateGraph]) -> Transition:
        return Transition(source=self.value, target=[t.value if isinstance(t, Nodes) else t for t in targets], policy=policy)


def build_graph(agent_state, input_state, output_state, transitions: list[Transition]) -> StateGraph:
    try:
        graph = StateGraph(
            state_schema=agent_state,
            input_schema=input_state,
            output_schema=output_state
        )

        nodes = {n.name: n for t in transitions for n in t.nodes()}
        for n in nodes.values():
            if n.name != START and n.name != END:
                # a node here is either instance of Node or a compiled subgraph
                graph.add_node(n.name, n.action if isinstance(n, Node) else n)

        for t in transitions:
            if t.is_edge():
                graph.add_edge(t.source.name, t.target.name)
            else:
                # it is a transition with multiple targets
                graph.add_conditional_edges(t.source.name, t, {n.name: n.name for n in t.target})

        return graph
    except Exception:
        log.error(traceback.format_exc())
        raise


def compile_graph(name: str, agent_state, input_state, output_state, transitions: list[Transition], **kwargs) -> CompiledStateGraph:
    return build_graph(
        agent_state=agent_state,
        input_state=input_state,
        output_state=output_state,
        transitions=transitions
    ).compile(name=name, **kwargs)
