"""
LangSmith Testing Agent

Creates a separate agent visible in LangSmith for testing purposes.
This agent wraps the React Agent and adds testing-specific metadata.
"""

import os
import logging
from typing import Dict, Any, Optional, TypedDict
from datetime import datetime
from langgraph.graph import StateGraph, END, START
from langgraph.graph.state import CompiledStateGraph

logger = logging.getLogger(__name__)


class TestingAgentState(TypedDict, total=False):
    """State for the Testing Agent - using TypedDict for proper LangGraph state management."""

    question: str
    agent_id: str
    thread_id: str
    test_mode: str
    query_id: int
    test_metadata: Dict[str, Any]
    react_agent_result: Optional[Dict[str, Any]]
    answer: str
    success: bool
    error: Optional[str]
    test_execution_complete: bool


class LangSmithTestingAgent:
    """Testing Agent that appears as a separate entity in LangSmith."""

    def __init__(
        self,
        react_agent_graph: CompiledStateGraph,
        project_name: str = "react-agent-testing",
        test_dimension: str = "load_performance",
    ):
        self.react_agent = react_agent_graph
        self.project_name = project_name
        self.test_dimension = test_dimension

        os.environ["LANGCHAIN_PROJECT"] = project_name
        self.graph = self._build_testing_graph()

        logger.info(
            f"LangSmith Testing Agent created: project='{project_name}', dimension='{test_dimension}'"
        )

    def _build_testing_graph(self) -> CompiledStateGraph:
        workflow = StateGraph(TestingAgentState)

        workflow.add_node("test_setup", self._test_setup_node)
        workflow.add_node("execute_react_agent", self._execute_react_agent_node)
        workflow.add_node("test_teardown", self._test_teardown_node)

        workflow.add_edge(START, "test_setup")
        workflow.add_edge("test_setup", "execute_react_agent")
        workflow.add_edge("execute_react_agent", "test_teardown")
        workflow.add_edge("test_teardown", END)

        return workflow.compile()

    async def _test_setup_node(self, state: TestingAgentState) -> Dict[str, Any]:
        logger.info(
            f"Test Setup: dimension={self.test_dimension}, query={state.get('question', 'N/A')[:50]}, agent_id={state.get('agent_id', 'N/A')}"
        )

        return {
            **state,
            "test_metadata": {
                "test_dimension": self.test_dimension,
                "test_start_time": datetime.now().isoformat(),
                "langsmith_project": self.project_name,
                "test_mode": state.get("test_mode", "unknown"),
                "query_id": state.get("query_id", 0),
            },
        }

    async def _execute_react_agent_node(self, state: TestingAgentState) -> Dict[str, Any]:
        logger.info(f"Executing React Agent with agent_id: {state.get('agent_id', 'MISSING')}")

        from langchain_core.messages import HumanMessage

        question = state.get("question", "")
        agent_id = state.get("agent_id")
        thread_id = state.get("thread_id", f"test_{datetime.now().timestamp()}")

        if not agent_id:
            raise ValueError(f"No agent_id in state. State keys: {list(state.keys())}")

        react_input = {"messages": [HumanMessage(content=question)]}

        try:
            result = await self.react_agent.ainvoke(
                react_input,
                config={
                    "configurable": {
                        "agent_id": agent_id,
                        "thread_id": thread_id,
                    }
                },
            )

            if result is None:
                raise ValueError("React Agent returned None")

            return {
                **state,
                "react_agent_result": result,
                "answer": result.get("answer", "") if isinstance(result, dict) else "",
                "success": True,
                "error": None,
            }

        except Exception as error:
            logger.error(f"React Agent execution failed: {error}", exc_info=True)
            return {
                **state,
                "success": False,
                "error": str(error),
                "answer": "",
                "react_agent_result": None,
            }

    async def _test_teardown_node(self, state: TestingAgentState) -> Dict[str, Any]:
        test_metadata = state.get("test_metadata", {})
        test_metadata["test_end_time"] = datetime.now().isoformat()
        test_metadata["success"] = state.get("success", False)
        test_metadata["has_error"] = state.get("error") is not None

        logger.info(
            f"Test Complete: success={state.get('success', False)}, query_id={state.get('query_id', 0)}"
        )

        return {
            **state,
            "test_metadata": test_metadata,
        }

    async def test_query(
        self,
        question: str,
        agent_id: str = "1",
        thread_id: Optional[str] = None,
        test_mode: str = "concurrent",
        query_id: int = 0,
    ) -> Dict[str, Any]:
        if thread_id is None:
            thread_id = f"test_{test_mode}_{query_id}_{int(datetime.now().timestamp())}"

        state = {
            "question": question,
            "agent_id": agent_id,
            "thread_id": thread_id,
            "test_mode": test_mode,
            "query_id": query_id,
        }

        result = await self.graph.ainvoke(state)
        return result


def create_langsmith_testing_agent(
    react_agent_graph: CompiledStateGraph,
    project_name: str = "react-agent-testing",
    test_dimension: str = "load_performance",
) -> LangSmithTestingAgent:
    """Factory function to create a LangSmith Testing Agent."""
    return LangSmithTestingAgent(
        react_agent_graph=react_agent_graph,
        project_name=project_name,
        test_dimension=test_dimension,
    )
