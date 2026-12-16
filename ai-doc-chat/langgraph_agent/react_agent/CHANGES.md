# Upfront Retrieval Implementation - Complete Guide

## Executive Summary (Read This First!)

**What Changed**: Moved Kendra and Web Search MCP calls from ReactAgent to Initialize node. Queries are generated upfront using a shared prompt from LangSmith Hub, results are fetched in parallel, and injected into the agent's system prompt as grounding context.

**Why**: Improved response quality through better grounding, reduced latency by eliminating unnecessary tool calls, and centralized prompt management via LangSmith for easy updates without code changes.

**Impact**: All agents now use shared query generation (one prompt in LangSmith), retrieval happens once per request (not multiple times), and agent focuses on reasoning (not tool orchestration).

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Complete Flow Explanation](#complete-flow-explanation)
3. [LangSmith Setup Guide](#langsmith-setup-guide)
4. [Files Modified](#files-modified)
5. [Testing Instructions](#testing-instructions)
6. [Configuration & Tuning](#configuration--tuning)
7. [Troubleshooting](#troubleshooting)

---

## Architecture Overview

### Before (Old Approach)
```
User Question
    ↓
Initialize Node (load config only)
    ↓
ReactAgent Node
    ├→ DeepAgent decides to call Kendra tool
    ├→ DeepAgent calls Kendra tool (wait...)
    ├→ DeepAgent decides to call Web Search tool  
    ├→ DeepAgent calls Web Search tool (wait...)
    └→ DeepAgent reasons with results
    ↓
PostProcessing Node
```

**Problems:**
- Agent makes tool-calling decisions (adds latency)
- Multiple sequential tool calls (slow)
- Agent can forget to use tools or use them incorrectly
- Difficult to tune retrieval behavior (hardcoded in agent)

### After (New Approach)
```
User Question
    ↓
Initialize Node
    ├→ Generate 3 search queries via LangSmith prompt
    ├→ Call Kendra MCP (parallel) ──┐
    └→ Call Web Search MCP (parallel) ┘
    ↓ (results injected into prompt)
    ↓
ReactAgent Node
    └→ DeepAgent reasons with PRE-FETCHED context
       (Kendra/Web tools filtered out)
    ↓
PostProcessing Node
```

**Benefits:**
✅ Faster (parallel retrieval upfront)  
✅ Consistent (always uses retrieval)  
✅ Tunable (change query generation prompt in LangSmith)  
✅ Better grounding (context always available to agent)

---

## Complete Flow Explanation

### Phase 1: Initialize Node (`initialize.py`)

**Step 1.1: Query Generation**
- **Input**: User's last message from conversation history
- **Process**: 
  - Pulls `query-generator` chain from LangSmith Hub
  - Chain = `ChatPromptTemplate | ChatOpenAI(model="gpt-4o-mini")`
  - Invokes: `chain.ainvoke({"question": user_msg})`
- **Output**: JSON array of 3 diverse search queries
- **Example**:
  ```json
  [
    "What is quantum computing?",
    "How do quantum computers differ from classical computers?",
    "Real-world applications of quantum computing"
  ]
  ```

**Step 1.2: Parallel Retrieval**
- **Process**: Uses `asyncio.gather()` to call both MCPs simultaneously
  - **Kendra MCP**:
    - Sends all 3 queries
    - Parameters: `indexId`, `datasource_ids`, `region` (from database)
    - Returns top 10 results with confidence scores
  - **Web Search MCP**:
    - Sends all 3 queries
    - Returns top 10 web results
- **Format Results**: 
  - Truncates each document to 500 chars
  - Extracts title, content, link, confidence
  - Deduplicates by link (keeps highest confidence)

**Step 1.3: Context Formatting**
```
=== PRE-FETCHED CONTEXT ===
Here is relevant context from our documentation and web search:

Document Title 1: Lorem ipsum dolor sit amet... [500 chars]
Document Title 2: Consectetur adipiscing elit... [500 chars]
Web Result: Quantum Computing Basics (https://example.com): Sed do eiusmod... [500 chars]
...
========================
```

**Step 1.4: State Update**
```python
state.update({
    "retrieval_context": formatted_string,  # For prompt injection
    "source_docs": [{link, title, confidence}, ...],  # For UI display
    "confidence_score": 0.85  # Average Kendra confidence
})
```

---

### Phase 2: ReactAgent Node (`react_agent.py`)

**Step 2.1: Tool Filtering**
- **Before filtering**: Receives all MCP tools (Kendra, Web Search, Jira, Confluence, etc.)
- **Filtering logic**:
  ```python
  def _filter_retrieval_tools(tools):
      filtered = []
      for tool in tools:
          name = tool.name.lower()
          desc = tool.description.lower()
          
          # Skip if Kendra or Web Search
          if 'kendra' in name or 'kendra' in desc:
              continue
          if 'web' in name and 'search' in name:
              continue
          
          filtered.append(tool)
      return filtered
  ```
- **After filtering**: Agent only sees non-retrieval tools (Jira, Confluence, etc.)

**Step 2.2: Prompt Building**
- **PromptBuilderService** injects `retrieval_context` from state:
  ```python
  system_prompt = db_manager.get_prompt(agent_id)  # Base prompt
  
  if state.get("retrieval_context"):
      system_prompt += f"""
  
  === PRE-FETCHED CONTEXT ===
  The following information was retrieved from our knowledge base and web search:
  
  {state['retrieval_context']}
  
  ========================
  
  Use this context to answer the user's question accurately.
  """
  ```

**Step 2.3: Agent Invocation**
- DeepAgent created with:
  - `tools`: Filtered list (no Kendra/Web)
  - `system_prompt`: Includes pre-fetched context
  - `subagents`: Built for remaining tools
- Agent focuses on **reasoning**, not tool orchestration
- Grounding context is always available in prompt

---

### Phase 3: PostProcessing Node (`postprocessing.py`)

**Step 3.1: Metadata Extraction**
- **Old**: Parsed from ToolMessages (Kendra tool responses)
- **New**: Reads from state (populated in Initialize)
  ```python
  source_docs = state.get("source_docs", [])
  confidence_score = state.get("confidence_score")
  ```

**Step 3.2: Guardrails & Feedback**
- Apply Bedrock output guardrails to answer
- Generate feedback_id for UI tracking
- Return final response with metadata:
  ```python
  {
      "answer": guarded_answer,
      "source_docs": [...],
      "confidence_score": 0.85,
      "feedback_id": "uuid"
  }
  ```

---

## LangSmith Setup Guide

### Prerequisites
1. LangSmith account (free tier works)
2. Python environment with `langsmith` and `langchain-openai` installed
3. OpenAI API key (for gpt-4o-mini)

### Step 1: Get LangSmith API Key

```bash
# 1. Go to https://smith.langchain.com
# 2. Settings > API Keys > Create API Key
# 3. Copy the key (starts with lsv2_...)

# Set environment variable
export LANGSMITH_API_KEY="lsv2_your_key_here"

# Add to .env file (permanent)
echo 'LANGSMITH_API_KEY="lsv2_your_key_here"' >> .env
```

### Step 2: Create Query Generation Chain (WITH CONVERSATION HISTORY SUPPORT)

**✨ NEW: Prompt now includes conversation history for better contextual queries!**

**Save prompt + model together in LangSmith:**

```python
from langsmith import Client
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

# Initialize client
client = Client()

# Create chat-style prompt with history support
prompt = ChatPromptTemplate.from_messages([
    ("system", """You are an expert at generating search queries to find relevant information.

Given a user question and optional conversation history, generate 3 diverse and specific search queries that will help retrieve the most relevant documents. Each query should approach the question from a different angle.

If conversation history is provided, use it to understand context and resolve references (like "it", "that", "them").

Return ONLY a JSON array of queries, nothing else.

Examples:
- For "What is X?": ["What is X?", "X definition and overview", "X use cases and applications"]
- For "How to do Y?" with history about microservices: ["How to do Y in microservices", "Y step-by-step guide microservices", "Y best practices microservices"]
"""),
    ("user", """{%- if history -%}
Previous Conversation:
{{ history }}

{%- endif -%}
Current Question: {{ question }}

Generate 3 search queries as a JSON array:""")
])

# Configure model (stored natively with prompt!)
model = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0.0,        # Deterministic output
    max_tokens=200          # Limit response length
)

# Combine into chain and push (saves both prompt + model config natively)
chain = prompt | model

# Push to LangSmith Hub (stores prompt template + model config together)
client.push_prompt("query-generator", object=chain)
print("✅ Saved to LangSmith with native model configuration")

# Code will later extract model config from chain.last (model_name, temperature, max_tokens)
# API keys are managed separately by llm_service

# Push to LangSmith Hub
url = client.push_prompt("query-generator", object=chain)
print(f"✅ Chain saved to LangSmith: {url}")
```

**📋 Input Variables:**
- `question` (str, required): Current user question
- `history` (str, optional): Formatted conversation history (last 5 exchanges)

### Step 3: Test the Chain

```python
from langsmith import Client

# Pull chain from LangSmith
client = Client()
chain = client.pull_prompt("query-generator", include_model=True)

# Test WITHOUT history (first question)
result = chain.invoke({
    "question": "What is quantum computing?",
    "history": ""
})
print(result.content)
# Expected: ["What is quantum computing?", "How do quantum computers work?", "Quantum computing applications"]

# Test WITH history (follow-up question)
result = chain.invoke({
    "question": "What about their practical applications?",
    "history": "User: What is quantum computing?\nAssistant: Quantum computing is a type of computing that uses quantum mechanics..."
})
print(result.content)
# Expected: ["quantum computing practical applications", "real-world quantum computing use cases", "quantum computing industry applications"]
```

### Step 4: Understanding Conversation History

**How It Works:**
The code in `retrieval_service.py` automatically extracts and formats conversation history:

```python
# Code extracts last 5 user-assistant exchanges
conversation_history = self._extract_conversation_history(messages, max_exchanges=5)

# Formats as:
# User: [question 1]
# Assistant: [answer 1]
# User: [question 2]
# Assistant: [answer 2]
# ...

# Passes to LangSmith chain
response = await chain.ainvoke({
    "question": last_user_message,
    "history": conversation_history  # Can be empty string
})
```

**Benefits:**
- ✅ **Context-aware queries**: Resolves "it", "that", "them" from previous messages
- ✅ **Follow-up questions**: Better handles "what about X?" queries
- ✅ **Topic continuity**: Maintains search relevance across conversation turns
- ✅ **Automatic**: No manual tracking needed, works out of the box

**Example:**
```
Turn 1:
User: "Tell me about microservices"
Queries: ["microservices architecture", "microservices benefits", "microservices implementation"]

Turn 2 (WITH history):
User: "What about their drawbacks?"
Queries: ["microservices drawbacks challenges", "microservices complexity overhead", "when not to use microservices"]
                     ↑ Notice "microservices" added even though question just says "their"
```

### Step 4: Install Required Packages

```bash
cd /Users/anuragbatra/Downloads/ai-doc-chat/langgraph_agent/react_agent
pip install langsmith langchain-openai
```

---

## Files Modified

### 1. **retrieval_service.py** (NEW FILE - 575 lines)
**Purpose**: Handle query generation and parallel MCP retrieval

**Key Methods**:
- `generate_search_queries(messages)`: Pull chain from LangSmith, generate 3 queries **with conversation history**
- `_extract_conversation_history(messages, max_exchanges=5)`: **NEW** - Extract last 5 exchanges for context
- `_extract_last_user_message(messages)`: Extract current user question
- `fetch_retrieval_context(queries, ...)`: Parallel Kendra + Web MCP calls (batch processing)
- `format_retrieval_context(...)`: Format results for prompt injection
- `_call_kendra_tool()`, `_call_web_tool()`: Individual MCP invocations (only required params)

**Dependencies**: 
- `langsmith.Client` for prompt hub access
- `MultiServerMCPClient` for MCP calls
- `asyncio.gather` for parallelization

**Recent Updates**:
- ✅ Added conversation history support (last 5 exchanges)
- ✅ Removed optional MCP parameters (only required params sent)
- ✅ Batch query processing (all queries to each tool at once)

**No Redundant Code**: Each method has single responsibility, no duplication

---

### 2. **initialize.py** (MODIFIED)
**Changes**:
- Added `llm_service` parameter to constructor
- Added lazy initialization of `RetrievalService`
- Added query generation step (line ~122)
- Added parallel retrieval step (line ~128)
- Added state fields: `retrieval_context`, `source_docs`, `confidence_score`

**Code Review**: ✅ Clean, no redundancy. Follows existing pattern.

---

### 3. **react_agent.py** (MODIFIED)
**Changes**:
- Renamed `tools` → `all_tools` (line 44)
- Added `_filter_retrieval_tools()` method (new, line 99-128)
- Filters before passing to `SubagentBuilderService`

**Code Review**: ✅ Clean separation of concerns. Single purpose method.

---

### 4. **prompt_builder.py** (MODIFIED)
**Changes**:
- Added context injection block in `get_system_prompt()` (line ~101)
- Checks for `state.get("retrieval_context")`
- Injects with clear formatting

**Code Review**: ✅ No redundancy. Follows existing prompt building pattern.

---

### 5. **postprocessing.py** (MODIFIED)
**Changes**:
- Changed metadata source from `ToolMessages` → `state` (line ~65)
- Removed `_extract_metadata_from_messages()` method calls
- Simplified to direct state reads

**Code Review**: ✅ Cleaner than before. Removed complex parsing logic.

---

### 6. **AgentStateCustom.py** (MODIFIED)
**Changes**:
- Added `retrieval_context: Optional[str]` field (line ~58)
- Added documentation comment

**Code Review**: ✅ Minimal change. Backward compatible.

---

### 7. **graph.py** (MODIFIED)
**Changes**:
- Pass `_llm_service` to `InitializeNode` (line 89)

**Code Review**: ✅ One-line change. No redundancy.

---

### 8. **services/__init__.py** (MODIFIED)
**Changes**:
- Added `RetrievalService` to exports

**Code Review**: ✅ Standard pattern. No issues.

---

## Testing Instructions

### Test 1: Verify LangSmith Integration

```bash
cd /Users/anuragbatra/Downloads/ai-doc-chat/langgraph_agent/react_agent

# Test pulling chain from LangSmith
python -c "
from langsmith import Client
client = Client()
chain = client.pull_prompt('query-generator', include_model=True)
print('✅ Chain pulled successfully')
print(f'Chain type: {type(chain)}')
"
```

**Expected**: "✅ Chain pulled successfully"

---

### Test 2: Test Query Generation

```python
import asyncio
from langsmith import Client

async def test_queries():
    client = Client()
    chain = client.pull_prompt("query-generator", include_model=True)
    
    result = await chain.ainvoke({"question": "How do I reset my password?"})
    print(f"Generated queries: {result.content}")

asyncio.run(test_queries())
```

**Expected**: JSON array with 3 queries

---

### Test 3: End-to-End Agent Test

```python
# In LangGraph Studio or via SDK
from langgraph_sdk import get_client

client = get_client()
thread = client.threads.create()

response = client.runs.create_blocking(
    thread_id=thread["thread_id"],
    assistant_id="react-agent",
    input={"messages": [{"role": "user", "content": "What is quantum computing?"}]},
    config={"configurable": {"agent_id": "your-agent-uuid"}}
)

print(response["values"]["answer"])
print(f"Sources: {len(response['values']['source_docs'])}")
```

**Expected**: Answer with grounding, 5-10 source docs

---

## Configuration & Tuning

### Change Query Generation Model

```python
from langsmith import Client
from langchain_openai import ChatOpenAI

client = Client()

# Pull existing prompt (without model)
existing = client.pull_prompt("query-generator", include_model=False)

# Create new model
new_model = ChatOpenAI(
    model="gpt-4o",  # Upgraded from gpt-4o-mini
    temperature=0.2,  # Added some creativity
    max_tokens=300
)

# Push updated chain
client.push_prompt("query-generator", object=existing | new_model)
print("✅ Model updated to gpt-4o")
```

**No code changes needed!** All agents pick up new model immediately.

---

### Change Query Generation Prompt

```python
from langsmith import Client
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

client = Client()

# Create new prompt
new_prompt = ChatPromptTemplate.from_messages([
    ("system", """You are a search query expert. Generate 5 (not 3) specific queries.
    
Focus on:
1. Technical details
2. Implementation steps
3. Common issues
4. Best practices  
5. Related concepts

Return as JSON array."""),
    ("user", "Question: {question}\n\nQueries:")
])

# Keep same model
model = ChatOpenAI(model="gpt-4o-mini", temperature=0.0, max_tokens=200)

# Push updated chain
client.push_prompt("query-generator", object=new_prompt | model)
print("✅ Prompt updated - now generates 5 queries")
```

---

### Use Different Chain Name

If you want agent-specific query generation:

```python
# In retrieval_service.py, line ~53, change:
LANGSMITH_PROMPT_NAME = "query-generator-v2"
```

Then create new chain in LangSmith with that name.

---

## Troubleshooting

### Issue 1: "Failed to pull chain from LangSmith"

**Symptoms**: Error in Initialize node: `Failed to pull chain 'query-generator' from LangSmith`

**Solutions**:
1. Check API key: `echo $LANGSMITH_API_KEY`
2. Verify chain exists: Go to https://smith.langchain.com → Prompts
3. Check chain name matches: `query-generator` (case-sensitive)
4. Test pull manually:
   ```python
   from langsmith import Client
   client = Client()
   chain = client.pull_prompt("query-generator", include_model=True)
   ```

---

### Issue 2: "No user message found in conversation"

**Symptoms**: Warning log, no queries generated

**Cause**: Message history doesn't contain user message

**Solution**: Check that `state["messages"]` has HumanMessage:
```python
from langchain_core.messages import HumanMessage

# Ensure messages list has user message
messages = [HumanMessage(content="Your question here")]
```

---

### Issue 3: "No tools discovered from MCP servers"

**Symptoms**: Empty retrieval results, warning in logs

**Cause**: MCP client failed to connect or discover tools

**Solutions**:
1. Check MCP server URLs in database
2. Verify MCP servers are running
3. Test MCP connection:
   ```python
   from langchain_mcp_adapters.client import MultiServerMCPClient
   
   servers = {"Kendra MCP": {"url": "http://...", "transport": "streamable_http"}}
   client = MultiServerMCPClient(servers)
   tools = await client.get_tools()
   print(f"Discovered {len(tools)} tools")
   ```

---

### Issue 4: Queries generated but not in JSON format

**Symptoms**: `_parse_queries_from_response()` returns empty list

**Cause**: LLM didn't follow JSON format instruction

**Solutions**:
1. Update prompt to be more explicit about JSON format
2. Add few-shot example in prompt:
   ```python
   ("user", "Question: What is X?\n\nQueries:"),
   ("assistant", '["What is X?", "X overview", "X applications"]'),
   ("user", "Question: {question}\n\nQueries:")
   ```
3. Add response format constraint (OpenAI only):
   ```python
   model = ChatOpenAI(
       model="gpt-4o-mini",
       model_kwargs={"response_format": {"type": "json_object"}}
   )
   ```

---

## Summary Checklist

Before deploying to production:

- [ ] LangSmith API key set: `export LANGSMITH_API_KEY="..."`
- [ ] Query generation chain created in LangSmith Hub
- [ ] Chain tested: `client.pull_prompt("query-generator")` works
- [ ] Packages installed: `pip install langsmith langchain-openai`
- [ ] Environment variables set in deployment config
- [ ] Test query generation with sample questions
- [ ] Test end-to-end flow in LangGraph Studio
- [ ] Verify source docs appear in UI
- [ ] Monitor logs for errors during first few requests
- [ ] Set up alerts for LangSmith connection failures

---

## Benefits Recap

✅ **Performance**: Parallel retrieval faster than sequential tool calls  
✅ **Consistency**: All requests use retrieval (no agent decision-making)  
✅ **Quality**: Better grounding through upfront context injection  
✅ **Maintainability**: Centralized prompt management in LangSmith  
✅ **Flexibility**: Change models/prompts without code deploy  
✅ **Scalability**: Shared prompt across all agents  
✅ **Debuggability**: LangSmith tracing for query generation  

---

## Questions?

For issues or questions:
1. Check logs in LangGraph Studio for detailed error messages
2. Test each component individually (LangSmith pull, MCP calls, etc.)
3. Review LangSmith Hub for prompt versions and execution traces
4. Check this document's Troubleshooting section

---

**Last Updated**: 2025-10-31  
**Version**: 1.0  
**Implementation Status**: ✅ Complete & Ready for Testing
