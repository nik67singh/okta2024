"""
Streaming RAG Chat Agent.
Uses LiteLLM proxy (https://llm.atko.ai/v1) — model swappable via LLM_MODEL env var.
API key from AWS Secrets Manager.
Includes: latency tracking, input/output guardrails.
"""
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Generator

import boto3
import litellm
from botocore.config import Config as BotoConfig

log = logging.getLogger(__name__)

# ── Direct-Bedrock fallback (used when the LiteLLM proxy/key is unavailable) ───
# LiteLLM aliases → Bedrock cross-region inference profile IDs. Only covers the
# models this file actually defaults to (LLM_MODEL, FLOWCHART_MODEL); anything
# else either needs BEDROCK_FALLBACK_MODEL_ID set explicitly, or the fallback is
# skipped and the original LiteLLM error surfaces as before.
_BEDROCK_MODEL_MAP = {
    "claude-sonnet-4-6": "us.anthropic.claude-sonnet-4-6",
    "claude-haiku-4-5":  "us.anthropic.claude-haiku-4-5-20251001-v1:0",
}

_BEDROCK_BOTO_CONFIG = BotoConfig(
    connect_timeout=5,
    read_timeout=30,
    retries={"max_attempts": 2, "mode": "adaptive"},
)

_bedrock_client = None


def _get_bedrock_client():
    global _bedrock_client
    if _bedrock_client is None:
        _bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
            config=_BEDROCK_BOTO_CONFIG,
        )
    return _bedrock_client


def _bedrock_model_id(litellm_model: str) -> str | None:
    """Map a LiteLLM model name (e.g. 'openai/claude-sonnet-4-6') to a Bedrock
    inference profile ID. BEDROCK_FALLBACK_MODEL_ID always wins if set."""
    override = os.environ.get("BEDROCK_FALLBACK_MODEL_ID")
    if override:
        return override
    name = litellm_model.split("/", 1)[-1]
    return _BEDROCK_MODEL_MAP.get(name)


def _to_converse(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split OpenAI-style {"role","content"} messages into Converse system/turns."""
    system: list[dict] = []
    turns: list[dict] = []
    for m in messages:
        if m["role"] == "system":
            system.append({"text": m["content"]})
        else:
            turns.append({"role": "user", "content": [{"text": m["content"]}]})
    return system, turns


def _bedrock_complete(model_id: str, messages: list[dict], max_tokens: int, temperature: float) -> str:
    """Non-streaming direct Bedrock call. Raises on failure — caller decides fallback behavior."""
    system, turns = _to_converse(messages)
    kwargs = {
        "modelId": model_id,
        "messages": turns,
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
    }
    if system:
        kwargs["system"] = system
    resp = _get_bedrock_client().converse(**kwargs)
    return "".join(b.get("text", "") for b in resp["output"]["message"]["content"])


def _bedrock_stream(model_id: str, messages: list[dict], max_tokens: int, temperature: float):
    """Streaming direct Bedrock call — yields text deltas. Raises on failure before first yield."""
    system, turns = _to_converse(messages)
    kwargs = {
        "modelId": model_id,
        "messages": turns,
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
    }
    if system:
        kwargs["system"] = system
    resp = _get_bedrock_client().converse_stream(**kwargs)
    for event in resp["stream"]:
        text = event.get("contentBlockDelta", {}).get("delta", {}).get("text")
        if text:
            yield text

# ── Okta agent identity (Client Credentials) ──────────────────────────────────

_agent_token_cache: dict = {}   # {"token": str, "expires_at": float}


def _get_agent_token() -> str | None:
    """
    Fetch an Okta access token for the RAG agent using Client Credentials.
    Token is cached until 60s before expiry.
    Returns None if OKTA_ENABLED=false (local dev — skip scope check).
    """
    if os.environ.get("OKTA_ENABLED","false").lower() != "true":
        return None  # local dev — no agent identity enforced

    import time
    now = time.monotonic()
    if _agent_token_cache.get("token") and now < _agent_token_cache.get("expires_at", 0):
        return _agent_token_cache["token"]

    try:
        import boto3, requests as _r, urllib.parse

        # Load agent credentials from Secrets Manager
        secret_name = os.environ.get("OKTA_AGENT_SECRET_NAME","oktaone-knowledge-base/okta-agent")
        sm   = boto3.client("secretsmanager", region_name=os.environ.get("AWS_DEFAULT_REGION","us-west-2"))
        creds = json.loads(sm.get_secret_value(SecretId=secret_name)["SecretString"])

        resp = _r.post(
            creds["token_url"],
            data={
                "grant_type":    "client_credentials",
                "client_id":     creds["client_id"],
                "client_secret": creds["client_secret"],
                "scope":         "rag:read rag:confluence rag:servicenow rag:gdrive",
            },
            timeout=10,
        )
        resp.raise_for_status()
        d = resp.json()
        token = d["access_token"]
        _agent_token_cache["token"]      = token
        _agent_token_cache["expires_at"] = now + d.get("expires_in", 3600) - 60
        log.debug("Agent token refreshed (scopes: %s)", d.get("scope",""))
        return token
    except Exception as e:
        log.warning(f"Agent token fetch failed: {e}")
        return None


def _validate_agent_scope(token: str | None, required_source: str = "confluence") -> bool:
    """
    Verify the agent token has the required scope for this source.
    Blocks the query if the agent doesn't have permission for that source.
    Returns True in local dev (no token) or if scope is present.
    """
    if token is None:
        return True   # local dev — pass through
    try:
        import base64
        payload_b64 = token.split(".")[1]
        padding = 4 - len(payload_b64) % 4
        payload = json.loads(base64.b64decode(payload_b64 + "=" * padding))
        scopes = payload.get("scp", payload.get("scope", "")).split()
        return "rag:read" in scopes and f"rag:{required_source}" in scopes
    except Exception:
        return False  # malformed token — fail closed

# ── System prompt ──────────────────────────────────────────────────────────────
RAG_SYSTEM_PROMPT = """You are a knowledgeable internal assistant at Okta with access \
to the company's knowledge base — including Confluence wiki pages, ServiceNow KB articles, \
Highspot sales enablement content (pitch decks, pricing FAQs, competitive intel, SKO materials), \
and internal documents.

## Your rules
1. Answer ONLY from the provided <context> documents. Do not use outside knowledge.
2. If the context does not contain enough information to answer confidently, say:
   "I don't have enough information in the knowledge base to answer this."
3. Be direct and concise. Use numbered steps for procedures. Use bullet points for lists.
4. Never invent facts, API endpoints, credentials, or procedures not in the context.
5. If asked something off-topic (not about Okta's products, services, or internal operations), say:
   "I can only help with questions about Okta's internal knowledge base."

## Structuring procedure answers
When answering "how to" or configuration questions, organize your response as:
1. **Overview** — one sentence on what the solution achieves
2. **Prerequisites** — what must be in place first, with a brief rationale for each item
3. **Configuration** — specific steps with exact Admin Console navigation paths
   (e.g., "Security > Authentication Policies"), exact setting names and values.
   Replace vague phrases like "allow access" with the actual field name
   (e.g., "User must authenticate with: Possession factor").
   Include a brief rationale for each step.
4. **Optional Enhancements** — advanced steps, clearly labeled as optional
5. **Validation** — how to test both the allowed path and the denied path

## Okta product context
You are operating in an Okta Workforce Identity context. Never reference Auth0 features
(e.g., Guardian Mobile SDK, Auth0 Actions) — Auth0 is a separate product and its features
are not applicable here. When discussing device-based policies, clarify that "Device Assurance"
is the Okta feature that enforces device-posture rules — it is not a separate external setup item.

## Context format
<doc source="servicenow" title="..." url="...">... content ...</doc>
<image s3_key="path/to/img.png" caption="...">description of what the image shows</image>
<video s3_key="path/to/clip.mp4" caption="...">description of what the video segment shows</video>

## Synthesising answers
Use ALL context — `<doc>` text, `<image>` descriptions, and `<video>` descriptions — to form
your answer. Image and video descriptions are primary content, not decorations; treat them as
you would a paragraph of text.

## Referencing media
For every `<image>` or `<video>` whose content is relevant to your answer, emit its marker
`[IMAGE:s3_key]` or `[VIDEO:s3_key]` inline immediately after the sentence that references it.
Replace s3_key with the exact value from the tag. Do not group markers at the end. Emit the
marker even when the image description alone (not a <doc> block) is what informs that sentence.

Answer strictly from the provided context."""


# ── Flowchart generation ────────────────────────────────────────────────────────
# Fast one-shot pass that turns a procedural answer into a Mermaid flowchart so the UI
# can render it as a diagram (yes/no decisions become diamonds). Returns "" when the
# answer is not a step/decision procedure, or on any error (never raises).

# Haiku is plenty for answer->Mermaid and far cheaper/faster than the answer model.
# Use the proxy's real alias `claude-haiku-4-5` (NOT the date-suffixed name, which the
# proxy rejects as an invalid model). Routed via the openai/ prefix in generate_flowchart.
FLOWCHART_MODEL = os.environ.get("FLOWCHART_MODEL", "claude-haiku-4-5")

_FLOWCHART_PROMPT = """You convert a step-by-step answer into a Mermaid flowchart.

Output rules — follow EXACTLY:
- If the answer is NOT a multi-step procedure or a decision flow, output exactly: NONE
- Otherwise output ONLY Mermaid syntax (no prose, no code fences), starting with: flowchart TD
- Each step is a node with a short label: id["Do the thing"]
- Every yes/no or conditional decision is a DIAMOND node: id{"Question?"} with branch
  edges labelled -->|Yes| and -->|No|
- Keep labels concise; escape any double quotes inside labels.
- Use a clear start node and connect nodes in execution order.

Question: %s

Answer to convert:
---
%s
---"""


def generate_flowchart(answer: str, question: str) -> str:
    """Return Mermaid `flowchart` syntax if `answer` is a step/decision procedure, else "".
    Fast model; falls open to "" on any error."""
    if not answer or not answer.strip():
        return ""
    # Route through the LiteLLM proxy: a bare model name resolves to the anthropic
    # provider (direct API) and 404s — the openai/ prefix points it at api_base.
    model = FLOWCHART_MODEL if "/" in FLOWCHART_MODEL else f"openai/{FLOWCHART_MODEL}"
    messages = [{"role": "user", "content": _FLOWCHART_PROMPT % (question, answer)}]
    try:
        resp = litellm.completion(
            model=model,
            messages=messages,
            api_base=os.environ.get("LITELLM_BASE_URL", "https://llm.atko.ai/v1"),
            api_key=_get_litellm_key(),
            max_tokens=700,
            temperature=0.0,
        )
        raw = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        log.warning(f"flowchart generation error (LiteLLM): {e} — trying direct Bedrock")
        bedrock_model = _bedrock_model_id(model)
        if not bedrock_model:
            log.warning(f"no Bedrock fallback mapping for '{model}'; giving up on flowchart")
            return ""
        try:
            raw = _bedrock_complete(bedrock_model, messages, max_tokens=700, temperature=0.0).strip()
        except Exception as e2:
            log.warning(f"flowchart generation error (Bedrock fallback): {e2}")
            return ""
    # Strip code fences if the model wrapped the diagram.
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("mermaid"):
            raw = raw[len("mermaid"):]
        raw = raw.strip()
    if not raw or raw.upper().startswith("NONE"):
        return ""
    # Only accept real flowchart syntax; anything else is treated as "no diagram".
    if not (raw.startswith("flowchart") or raw.startswith("graph")):
        return ""
    return raw


# ── Guardrails ─────────────────────────────────────────────────────────────────

# Patterns that suggest prompt injection attempts
_INJECTION_PATTERNS = [
    r"ignore\b.{0,30}\binstructions",   # "ignore all previous instructions"
    r"you are now\b",
    r"forget\b.{0,20}\b(everything|instructions|rules|context)",
    r"new (persona|role|instructions|task)",
    r"act as (a|an|if)\b",
    r"jailbreak",
    r"DAN mode",
    r"<\|system\|>",
    r"\\n(system|user|assistant):",
    r"disregard\b.{0,20}\binstructions",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

MAX_INPUT_CHARS = 600

# Per-source intent routing config.
# Each key is a source_system name (must match QueryHandler.SOURCE_INDEX_MAP); each value is
# a list of signal phrases. A query whose lower-cased text contains any signal (as a
# whole-word match) routes to that source. Multiple sources may match — all are returned.
# Add a new source by appending an entry; no code change needed elsewhere.
SOURCE_INTENT_RULES: dict[str, list[str]] = {
    "public-developer": [
        "learn the basics", "getting started", "get started", "begin building",
        "how do i start", "new to okta", "introduction to", "intro to",
        "basics of", "fundamentals", "quickstart", "quick start",
        "first time", "build my first", "start building", "where do i begin",
        "overview of authentication", "learn about authentication",
    ],
    "rewards-okta": [
        "benefit", "benefits", "rewards", "perks", "compensation",
        "pto", "paid time off", "vacation", "leave of absence", "parental leave",
        "401k", "401(k)", "retirement plan", "pension",
        "health insurance", "medical insurance", "dental", "vision",
        "bonus", "stock grant", "rsu", "espp",
        "payroll", "pay stub",
    ],
}

_SOURCE_INTENT_PATTERNS: dict[str, re.Pattern] = {
    source: re.compile(
        r"\b(?:" + "|".join(re.escape(s) for s in signals) + r")\b",
        re.IGNORECASE,
    )
    for source, signals in SOURCE_INTENT_RULES.items()
    if signals
}


def _detect_source_intent(query: str) -> list[str] | None:
    """Return the list of sources whose intent signals match, or None if none match."""
    matched = [src for src, pat in _SOURCE_INTENT_PATTERNS.items() if pat.search(query)]
    return matched or None


def check_input(text: str) -> tuple[bool, str]:
    """
    Returns (is_safe, reason).
    Guardrails applied: length limit, prompt injection detection.
    """
    if len(text) > MAX_INPUT_CHARS:
        return False, f"Question too long ({len(text)} chars, max {MAX_INPUT_CHARS})"
    if _INJECTION_RE.search(text):
        return False, "Question contains disallowed patterns"
    return True, ""

# Patterns that suggest the model ignored the context guardrail
_OFF_CONTEXT_PATTERNS = [
    r"as an AI( language model)?",
    r"I (cannot|can't) (help|assist) with that",
    r"based on my (training|knowledge)",
    r"as of my (knowledge|training) cut",
]
_OFF_CONTEXT_RE = re.compile("|".join(_OFF_CONTEXT_PATTERNS), re.IGNORECASE)

def check_output(text: str) -> tuple[bool, str]:
    """
    Returns (is_clean, warning).
    Flags if LLM appears to have answered from training data instead of context.
    """
    if _OFF_CONTEXT_RE.search(text):
        return False, "Response may contain knowledge outside the provided context"
    return True, ""


# ── Metrics dataclass ──────────────────────────────────────────────────────────

@dataclass
class AgentMetrics:
    """Populated after chat_stream() generator is exhausted."""
    retrieve_ms:   int = 0    # embed + OpenSearch hybrid search
    fga_ms:        int = 0    # FGA permission checks
    ttft_ms:       int = 0    # time to first LLM token
    llm_total_ms:  int = 0    # total LLM generation time
    total_ms:      int = 0    # wall time start → last token
    model:         str = ""
    docs_retrieved:int = 0
    docs_permitted:int = 0
    fga_blocked:   int = 0
    input_guardrail: str = "pass"   # pass | blocked:<reason>
    output_guardrail:str = "pass"   # pass | warn:<reason>


# ── helpers ────────────────────────────────────────────────────────────────────

_litellm_key_cache: dict = {}  # {"key": str, "expires_at": float}
_LITELLM_KEY_TTL = 3600  # re-fetch from Secrets Manager every hour


def _get_litellm_key() -> str:
    if os.environ.get("LITELLM_API_KEY"):
        return os.environ["LITELLM_API_KEY"]
    now = time.monotonic()
    if _litellm_key_cache.get("key") and now < _litellm_key_cache.get("expires_at", 0):
        return _litellm_key_cache["key"]
    try:
        sm  = boto3.client("secretsmanager",
                           region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
        raw = sm.get_secret_value(
            SecretId=os.environ.get("LITELLM_SECRET_NAME", "ai_dp_litellm_api_key_poc")
        )["SecretString"]
        try:
            key = json.loads(raw).get("api_key", raw)
        except (json.JSONDecodeError, AttributeError):
            key = raw.strip()
        _litellm_key_cache["key"]        = key
        _litellm_key_cache["expires_at"] = now + _LITELLM_KEY_TTL
        return key
    except Exception as e:
        log.warning(f"Could not retrieve LiteLLM key: {e}")
        return _litellm_key_cache.get("key", "")  # return stale key on failure


def _build_context(results, media_types: list[str] | None = None) -> str:
    # None means all enabled; [] means none
    media_enabled = media_types is None or len(media_types) > 0
    parts = []
    for r in results:
        block = (
            f'<doc source="{r.source_system}" title="{r.title}" url="{r.content_url}">\n'
            f'{r.chunk_text}\n</doc>'
        )
        if media_enabled and r.related_chunks:
            media_parts = []
            for sib in r.related_chunks:
                stype = sib.get("source_type", "")
                if media_types is not None and stype not in media_types:
                    continue
                s3_key  = sib.get("s3_key", "")
                caption = sib.get("section_heading") or sib.get("title", "")
                desc    = (sib.get("chunk_text") or "")[:300].strip()
                if not s3_key:
                    continue
                if stype == "image":
                    media_parts.append(
                        f'<image s3_key="{s3_key}" caption="{caption}">{desc}</image>'
                    )
                elif stype == "video_segment":
                    media_parts.append(
                        f'<video s3_key="{s3_key}" caption="{caption}">{desc}</video>'
                    )
            if media_parts:
                block += "\n" + "\n".join(media_parts)
        parts.append(block)
    return "\n\n".join(parts)


# ── Agent ──────────────────────────────────────────────────────────────────────

@dataclass
class MCPResult:
    """Normalised result from search_knowledge_base MCP tool."""
    title:          str
    content_url:    str
    chunk_text:     str
    source_system:  str
    rank:           int  = 0
    space_key:      str  = ""
    source_type:    str  = ""    # 'page' | 'image' | 'video_segment' | 'kb_article' | ...
    s3_key:         str  = ""
    related_chunks: list = field(default_factory=list)  # sibling image/video chunks
    bm25_score:     float = 0.0
    ann_score:      float = 0.0
    combined_score: float = 0.0  # RRF


class RAGAgent:
    def __init__(self):
        self.mcp_url    = os.environ.get("MCP_SERVER_URL", "http://localhost:8080")
        self.api_base   = os.environ.get("LITELLM_BASE_URL", "https://llm.atko.ai/v1")
        self.api_key    = _get_litellm_key()
        raw_model       = os.environ.get("LLM_MODEL", "claude-sonnet-4-6")
        self.model      = raw_model if "/" in raw_model else f"openai/{raw_model}"
        self.max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "1024"))
        self.metrics    = AgentMetrics(model=self.model)
        self._t_start   = time.monotonic()
        # Direct QueryHandler for Streamlit UI — avoids MCP client + get_tools() overhead
        # (~200-400ms saved per query). MCP path (_mcp_search) retained for external callers.
        from ..query.query_handler import QueryHandler
        self.handler = QueryHandler()
        log.info(f"RAGAgent ready — {self.model} via {self.api_base}, MCP: {self.mcp_url}")

    def _mcp_search(self, question: str, user_id: str, k: int) -> list[MCPResult]:
        """
        Call search_knowledge_base via MCP protocol.
        user_id travels as x-user-id header — never a tool parameter.
        Returns empty list on 403 (scope revoked), auth error, or any failure.
        Empty list → prepare() returns None → LLM says 'no information found'.
        """
        import asyncio
        from langchain_mcp_adapters.client import MultiServerMCPClient

        async def _call():
            try:
                # v0.2+: no context manager — create client and call get_tools() directly
                client = MultiServerMCPClient({
                    "rag-kb": {
                        "url":       self.mcp_url,
                        "transport": "streamable_http",
                        "headers":   {"x-user-id": user_id},
                    }
                })
                tools = await client.get_tools()
                tool  = next(
                    (t for t in tools if t.name == "search_knowledge_base"), None
                )
                if tool is None:
                    log.warning("search_knowledge_base tool not found on MCP server")
                    return []
                raw = await tool.ainvoke({"query": question, "k": k})
                # MCP returns list of content blocks: [{'type': 'text', 'text': '<json>'}]
                if isinstance(raw, list) and raw:
                    import json as _json
                    raw = _json.loads(raw[0]["text"]) if raw[0].get("type") == "text" else {}
                results = raw.get("results", []) if isinstance(raw, dict) else []
                return [
                    MCPResult(
                        title=r.get("title", ""),
                        content_url=r.get("uri", ""),
                        chunk_text=r.get("text", ""),
                        source_system=r.get("source_system", ""),
                        rank=r.get("rank", i + 1),
                        space_key=r.get("space_key", ""),
                    )
                    for i, r in enumerate(results)
                ]
            except Exception as e:
                # 403 scope revoked, 401 auth, connection error — all surface as empty
                log.warning(f"MCP search failed ({type(e).__name__}): {e}")
                return []

        try:
            asyncio.get_running_loop()
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, _call()).result()
        except RuntimeError:
            return asyncio.run(_call())

    def prepare(
        self,
        question: str,
        user_id: str,
        is_delegated: bool = False,
        source_systems: list[str] | None = None,
        data_collection_ids: list[str] | None = None,
        k: int = 5,
        agent_id: str | None = None,
        media_types: list[str] | None = None,
        use_kg_expansion: bool = False,
        system_prompt: str | None = None,
        prompt_user_email: str | None = None,
        prompt_name: str | None = None,
    ) -> dict | None:
        """
        Phase 1: embed → OpenSearch hybrid (BM25 + kNN RRF) → FGA.
        Uses QueryHandler directly — same path as Query Demo, no MCP round-trip.
        Returns a context dict, or None if blocked by guardrail / no results.
        Populates self.metrics with retrieval + FGA timings.
        """
        self.metrics = AgentMetrics(model=self.model)
        self._t_start = time.monotonic()

        is_safe, reason = check_input(question)
        if not is_safe:
            self.metrics.input_guardrail = f"blocked: {reason}"
            return None

        self.metrics.input_guardrail = "pass"

        if source_systems is None:
            source_systems = _detect_source_intent(question)

        t1   = time.monotonic()
        resp = self.handler.run(
            user_id              = user_id,
            query_text           = question,
            k                    = k,
            source_systems       = source_systems,
            data_collection_ids  = data_collection_ids,
            agent_id             = agent_id,
            enable_reranking     = True,
            use_kg_expansion     = use_kg_expansion,
            prompt_user_email    = prompt_user_email,
            prompt_name          = prompt_name,
            is_delegated         = is_delegated,
        )
        self.metrics.retrieve_ms    = resp.retrieval_ms
        self.metrics.fga_ms         = resp.fga_ms
        self.metrics.docs_retrieved = resp.total_retrieved
        self.metrics.docs_permitted = resp.total_permitted
        self.metrics.fga_blocked    = resp.fga_filtered_count

        if not resp.results:
            return None

        results = [
            MCPResult(
                title          = r.title,
                content_url    = r.content_url,
                chunk_text     = r.chunk_text,
                source_system  = r.source_system,
                rank           = r.rank,
                space_key      = r.space_key,
                source_type    = getattr(r, "source_type", ""),
                s3_key         = r.s3_key,
                related_chunks = r.related_chunks,
                bm25_score     = r.bm25_score,
                ann_score      = r.ann_score,
                combined_score = r.combined_score,
            )
            for r in resp.results
        ]

        return {
            "results":       results,
            "context":       _build_context(results, media_types),
            "question":      question,
            "media_types":   media_types,
            "expanded_query": resp.expanded_query if resp.expanded_query != question else "",
            "system_prompt": system_prompt,
        }

    def stream_answer(self, ctx: dict | None) -> Generator[str, None, None]:
        """
        Phase 2: stream LLM answer from prepared context.
        Yields text tokens. Updates self.metrics with LLM timings.
        Yields a final sentinel token of the form \x00MEDIA_MAP:<json> so Streamlit
        can intercept [IMAGE:key]/[VIDEO:key] markers and render inline media.
        """
        if ctx is None:
            reason = self.metrics.input_guardrail
            if reason.startswith("blocked"):
                yield f"⚠️ **Input blocked:** {reason.replace('blocked: ','')}"
            else:
                yield "I don't have enough information in the knowledge base to answer this."
            self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
            return

        # Build s3_key → sibling metadata map for Streamlit marker substitution
        media_types = ctx.get("media_types")
        media_map: dict[str, dict] = {}
        if media_types is None or len(media_types) > 0:
            for r in ctx["results"]:
                for sib in r.related_chunks:
                    stype = sib.get("source_type", "")
                    if media_types is not None and stype not in media_types:
                        continue
                    key = sib.get("s3_key", "")
                    if key and key not in media_map:
                        media_map[key] = {
                            "source_type": stype,
                            "caption": sib.get("section_heading") or sib.get("title", ""),
                            # sibling chunks rarely carry their own URL; fall back to parent
                            "content_url": sib.get("content_url") or r.content_url,
                            "start_sec":   sib.get("start_sec", 0),
                            "original_src": sib.get("original_src", ""),
                            "thumbnail_s3_key": sib.get("thumbnail_s3_key", ""),
                        }

        active_prompt = ctx.get("system_prompt") or RAG_SYSTEM_PROMPT
        if ctx.get("system_prompt"):
            from src.agent.prompt_guard import check_prompt
            ok, reason = check_prompt(ctx["system_prompt"])
            if not ok:
                yield f"⚠️ **Custom prompt rejected by guard:** {reason}"
                self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
                return

        messages = [
            {"role": "system", "content": active_prompt},
            {"role": "user",
             "content": f"<context>\n{ctx['context']}\n</context>\n\nQuestion: {ctx['question']}"},
        ]

        t_llm = time.monotonic()
        first_token  = True
        full_response = ""

        try:
            stream = litellm.completion(
                model=self.model,
                messages=messages,
                stream=True,
                api_base=self.api_base,
                api_key=_get_litellm_key(),
                max_tokens=self.max_tokens,
                temperature=0.1,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    if first_token:
                        self.metrics.ttft_ms = int((time.monotonic() - t_llm) * 1000)
                        first_token = False
                    full_response += delta.content
                    yield delta.content

        except Exception as e:
            if not first_token:
                # Partial output already streamed to the client — can't cleanly
                # restart on a different backend, so surface the error as before.
                log.error(f"LiteLLM error mid-stream: {e}")
                self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
                yield f"\n\n⚠️ LLM error: {type(e).__name__}: {str(e)[:100]}"
                return

            log.warning(f"LiteLLM error: {e} — trying direct Bedrock fallback")
            bedrock_model = _bedrock_model_id(self.model)
            if not bedrock_model:
                log.error(f"no Bedrock fallback mapping for '{self.model}'")
                self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
                yield f"\n\n⚠️ LLM error: {type(e).__name__}: {str(e)[:100]}"
                return

            try:
                for piece in _bedrock_stream(bedrock_model, messages, self.max_tokens, 0.1):
                    if first_token:
                        self.metrics.ttft_ms = int((time.monotonic() - t_llm) * 1000)
                        first_token = False
                    full_response += piece
                    yield piece
            except Exception as e2:
                log.error(f"Bedrock fallback error: {e2}")
                self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
                yield f"\n\n⚠️ LLM error: {type(e2).__name__}: {str(e2)[:100]}"
                return

        self.metrics.llm_total_ms = int((time.monotonic() - t_llm) * 1000)

        is_clean, warn = check_output(full_response)
        self.metrics.output_guardrail = "pass" if is_clean else f"warn: {warn}"

        yield "\n\n---\n📚 **Sources:**\n"
        seen = set()
        for r in ctx["results"]:
            key = (r.title, r.source_system)
            if key not in seen:
                seen.add(key)
                title = r.title or r.s3_key or "(untitled)"
                if r.content_url:
                    yield f"- [{title}]({r.content_url}) `{r.source_system}`\n"
                else:
                    yield f"- {title} `{r.source_system}`\n"

        # Sentinel: pass media_map to Streamlit for inline marker resolution.
        # Starts with NUL byte so st.write_stream never renders it as text.
        if media_map:
            yield f"\x00MEDIA_MAP:{json.dumps(media_map)}"

        self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)

    def answer(
        self,
        question: str,
        user_id: str,
        source_systems: list[str] | None = None,
        data_collection_ids: list[str] | None = None,
        k: int = 5,
        agent_id: str | None = None,
        system_prompt: str | None = None,
        prompt_user_email: str | None = None,
        prompt_name: str | None = None,
    ) -> dict:
        """Buffered answer: prepare + collect stream. Returns structured dict."""
        import uuid as _uuid
        query_id = str(_uuid.uuid4())
        ctx = self.prepare(question, user_id, source_systems=source_systems,
                           data_collection_ids=data_collection_ids,
                           k=k, agent_id=agent_id,
                           system_prompt=system_prompt,
                           prompt_user_email=prompt_user_email,
                           prompt_name=prompt_name)
        if not ctx:
            return {"answer": None, "sources": [], "query_id": query_id, "error": "no_results"}
        tokens = []
        for token in self.stream_answer(ctx):
            if not token.startswith("\x00MEDIA_MAP:"):
                tokens.append(token)
        sources = [
            {"title": r.title, "url": r.content_url,
             "source_system": r.source_system, "score": r.rank}
            for r in ctx["results"]
        ]
        return {"answer": "".join(tokens), "sources": sources, "query_id": query_id}

    def chat_stream(
        self,
        question: str,
        user_id: str,
        source_systems: list[str] | None = None,
        k: int = 5,
    ) -> Generator[str, None, None]:
        """
        Convenience: prepare() + stream_answer() in one generator.
        Used by terminal tests. Streamlit uses prepare/stream_answer directly
        so it can show per-phase status labels.
        """
        ctx = self.prepare(question, user_id, source_systems, k)
        yield from self.stream_answer(ctx)

    def _chat_stream_old(
        self,
        question: str,
        user_id: str,
        source_systems: list[str] | None = None,
        k: int = 5,
    ) -> Generator[str, None, None]:
        """kept for reference — superseded by prepare() + stream_answer()"""
        self.metrics = AgentMetrics(model=self.model)
        t_start = time.monotonic()

        # ── Agent scope check (Okta Client Credentials) ──────────────────────
        agent_token = _get_agent_token()
        source = (source_systems[0] if source_systems else "confluence")
        if not _validate_agent_scope(agent_token, source):
            self.metrics.input_guardrail = f"blocked: agent lacks rag:{source} scope"
            self.metrics.total_ms = int((time.monotonic() - self._t_start) * 1000)
            yield f"⚠️ **Agent access denied:** Missing `rag:{source}` scope in Okta."
            return

        # ── Input guardrail ───────────────────────────────────────────────────
        is_safe, reason = check_input(question)
        if not is_safe:
            self.metrics.input_guardrail = f"blocked: {reason}"
            self.metrics.total_ms = int((time.monotonic() - t_start) * 1000)
            yield f"⚠️ **Input blocked:** {reason}"
            return
        self.metrics.input_guardrail = "pass"

        # ── Retrieve + FGA ────────────────────────────────────────────────────
        t_retrieve = time.monotonic()
        # is_delegated intentionally omitted → defaults to False. This path
        # is only reachable from <describe caller>; it never carries an M2M
        # identity. If that changes, thread is_delegated through here too.
        resp = self.handler.run(user_id, question, k=k, source_systems=source_systems)
        self.metrics.retrieve_ms    = resp.retrieval_ms
        self.metrics.fga_ms         = resp.fga_ms
        self.metrics.docs_retrieved = resp.total_retrieved
        self.metrics.docs_permitted = resp.total_permitted
        self.metrics.fga_blocked    = resp.fga_filtered_count

        if not resp.results:
            self.metrics.total_ms = int((time.monotonic() - t_start) * 1000)
            yield "I don't have enough information in the knowledge base to answer this."
            return

        # ── LLM streaming ─────────────────────────────────────────────────────
        context = _build_context(resp.results)
        messages = [
            {"role": "system", "content": RAG_SYSTEM_PROMPT},
            {"role": "user",
             "content": f"<context>\n{context}\n</context>\n\nQuestion: {question}"},
        ]

        t_llm        = time.monotonic()
        first_token  = True
        full_response = ""

        try:
            stream = litellm.completion(
                model=self.model,
                messages=messages,
                stream=True,
                api_base=self.api_base,
                api_key=self.api_key,
                max_tokens=self.max_tokens,
                temperature=0.1,
            )

            for chunk in stream:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    if first_token:
                        self.metrics.ttft_ms = int((time.monotonic() - t_llm) * 1000)
                        first_token = False
                    full_response += delta.content
                    yield delta.content

        except Exception as e:
            log.error(f"LiteLLM error: {e}")
            self.metrics.total_ms = int((time.monotonic() - t_start) * 1000)
            yield f"\n\n⚠️ LLM error: {type(e).__name__}: {str(e)[:100]}"
            return

        self.metrics.llm_total_ms = int((time.monotonic() - t_llm) * 1000)

        # ── Output guardrail ──────────────────────────────────────────────────
        is_clean, warn = check_output(full_response)
        self.metrics.output_guardrail = "pass" if is_clean else f"warn: {warn}"

        # ── Source citations ──────────────────────────────────────────────────
        yield "\n\n---\n📚 **Sources:**\n"
        seen = set()
        for r in resp.results:
            key = (r.title, r.source_system)
            if key not in seen:
                seen.add(key)
                title = r.title or r.s3_key or "(untitled)"
                if r.content_url:
                    yield f"- [{title}]({r.content_url}) `{r.source_system}`\n"
                else:
                    yield f"- {title} `{r.source_system}`\n"

        self.metrics.total_ms = int((time.monotonic() - t_start) * 1000)
