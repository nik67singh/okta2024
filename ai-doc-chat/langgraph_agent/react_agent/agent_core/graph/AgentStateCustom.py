"""
Custom state schema for ReAct agent based on working Jupyter notebook.

This state schema matches the tested implementation and includes required
fields for MCP tool calls (region). Kendra configuration (indexId, datasource_ids)
is read directly from database in initialize node and not stored in state.
"""
from typing import TypedDict, List, Optional, Annotated, Dict, Any
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage


class AgentStateCustom(TypedDict):
    """
    Custom state schema for ReAct agent workflow.

    Based on working Jupyter notebook from Staff SWE.
    Includes all fields required for MCP integration and metadata tracking.
    """
    # Core message handling
    messages: Annotated[List[AnyMessage], add_messages]

    # Agent control
    remaining_steps: int

    # Query tracking
    question: str
    agent_id: str

    # agent name for reporting
    agent_name: Optional[str]
    
    run_tool_call_count: int

    # User context
    user: Optional[str]
    group: Optional[List[str]]

    # Task planning
    task_list: List[str]

    # AWS/Kendra configuration - CRITICAL for MCP calls
    region: str                      # AWS region for Kendra

    # Prompt configuration - loaded from database
    answer_prompt: Optional[str]     # Answer prompt from get_llm_configs['answer']['prompt']

    # Response tracking
    answer: str

    # Metadata for UI display - populated from MCP responses
    source_docs: List[Dict[str, Any]]       # From MCP response["results"]
    confidence_score: Optional[float]       # From MCP response["confidence_score"]

    # Pre-fetched retrieval context - NEW: Added for upfront Kendra/Web retrieval
    retrieval_context: Optional[str]        # Formatted context from Kendra+Web calls in Initialize node
    
    kendra_results: Optional[List[Dict[str, Any]]]  # Raw Kendra results for UI display

    # Additional fields for chat UI
    feedback_id: Optional[str]
    thread_id: Optional[str]
    query_id: Optional[str]              # Query ID from tool response (for feedback tracking)
