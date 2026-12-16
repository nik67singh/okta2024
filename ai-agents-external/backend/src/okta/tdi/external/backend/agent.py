from langgraph.graph.state import CompiledStateGraph

from okta.tdi.external.backend.graph.graph import compile_graph, Nodes, Transition
from okta.tdi.external.common.agent.state import ChatAgentState, ChatInputState, ChatOutputState
from okta.tdi.external.common.utils import logger

log = logger(__name__)


def create_agent_graph() -> CompiledStateGraph:
    qa_graph = compile_graph(
        "question_graph", ChatAgentState, None, None,
        [
            Nodes.START.to(Nodes.ADD_KNOWLEDGE),
            Nodes.ADD_KNOWLEDGE.to(Nodes.CHAT),
            Nodes.CHAT.to(Nodes.END)
        ]
    )

    # action_graph = compile_graph(
    #     "action_graph", ChatAgentState, None, None,
    #     [
    #         Nodes.START.to(Nodes.PLAN_TOOLS),
    #         Nodes.PLAN_TOOLS.to(Nodes.DECIDE_NEXT_TOOL),
    #         Nodes.DECIDE_NEXT_TOOL.to_many(
    #             Nodes.CALL_TOOL, Nodes.END,
    #             policy=lambda state: (
    #                 Nodes.END.value if state.next_tool is None or state.next_tool == StateConstants.Unknown.value else
    #                 Nodes.CALL_TOOL.value
    #             )
    #         ),
    #         Nodes.CALL_TOOL.to(Nodes.DECIDE_NEXT_TOOL),
    #         Nodes.APPLY_GUARDRAILS.to(Nodes.END)
    #     ]
    # )

    return compile_graph(
        "agent_graph", ChatAgentState, ChatInputState, ChatOutputState,
        [
            Nodes.START.to(Nodes.SETUP),
            Nodes.SETUP.to(Nodes.PERSONALIZE),
            Nodes.PERSONALIZE.to(Nodes.APPLY_INPUT_GUARDRAILS),  # output guardrails applied on the fly, during buffered streaming
            Nodes.APPLY_INPUT_GUARDRAILS.to_many(
                Nodes.DETECT_INTENT, Nodes.CATCH_ERROR,
                policy=lambda state: (
                    Nodes.CATCH_ERROR.value if state.is_blocked else
                    Nodes.DETECT_INTENT.value
                )
            ),
            Nodes.DETECT_INTENT.to_many(
                qa_graph, Nodes.CONSOLIDATE, # action_graph,
                policy=lambda state: (
                    qa_graph if state.is_question_intent() else
                    # action_graph if state.is_action_intent() else
                    Nodes.CONSOLIDATE.value
                )
            ),
            Transition(source=qa_graph, target=Nodes.CONSOLIDATE.value),
            # Transition(source=action_graph, target=Nodes.CONSOLIDATE.value),
            Nodes.CONSOLIDATE.to(Nodes.CATCH_ERROR),
            Nodes.CATCH_ERROR.to(Nodes.END)
        ]
    )


agent_graph = create_agent_graph()
