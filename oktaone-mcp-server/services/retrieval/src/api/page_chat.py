"""Page chat pipeline: embed page → hybrid search with date filter → stream synthesis.

Two-stage flow:
  1. Embed the current page text with Bedrock Titan → use as kNN query vector.
  2. Run hybrid BM25 + kNN (RRF) search against knowledge-en, optionally filtered
     by source system and last_modified date range.
  3. Build a synthesis prompt (page content + retrieved chunks) and stream the
     Claude response via LiteLLM as SSE.
"""
from __future__ import annotations

import json
import logging
import os
import time

import boto3
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel

from ..query.query_handler import (
    _apply_filter,
    _embed,
    _is_local,
    _resolve_index,
    _space_filter,
)
from ..cache.space_cache import SpaceCache

_space_cache = SpaceCache()


def _rrf_merge(bm25_hits: list[dict], knn_hits: list[dict], size: int = 5, k: int = 60) -> list[dict]:
    scores: dict[str, float] = {}
    docs: dict[str, dict] = {}
    for rank, hit in enumerate(bm25_hits, 1):
        doc_id = hit["_id"]
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rank + k)
        docs[doc_id] = hit
    for rank, hit in enumerate(knn_hits, 1):
        doc_id = hit["_id"]
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rank + k)
        docs[doc_id] = hit
    ranked = sorted(scores.keys(), key=lambda d: scores[d], reverse=True)
    result = []
    for doc_id in ranked[:size]:
        hit = dict(docs[doc_id])
        hit["_score"] = scores[doc_id]
        result.append(hit)
    return result

_litellm_key_cache: dict = {}
_LITELLM_KEY_TTL = 3600

def _get_litellm_key() -> str:
    if os.environ.get("LITELLM_API_KEY"):
        return os.environ["LITELLM_API_KEY"]
    now = time.time()
    if _litellm_key_cache.get("key") and now < _litellm_key_cache.get("expires_at", 0):
        return _litellm_key_cache["key"]
    try:
        sm = boto3.client("secretsmanager", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
        key = sm.get_secret_value(
            SecretId=os.environ.get("LITELLM_SECRET_NAME", "ai_dp_litellm_api_key_poc")
        )["SecretString"].strip()
        _litellm_key_cache["key"] = key
        _litellm_key_cache["expires_at"] = now + _LITELLM_KEY_TTL
        return key
    except Exception:
        logging.warning("Failed to fetch LiteLLM key from Secrets Manager")
        return _litellm_key_cache.get("key", "")


# ── Time range → OpenSearch date math ─────────────────────────────────────────

TIME_FILTER_MAP: dict[str, str | None] = {
    "7d":  "now-7d/d",
    "1m":  "now-1M/d",
    "6m":  "now-6M/d",
    "1yr": "now-1y/d",
    "all": None,
}


# ── Request model ─────────────────────────────────────────────────────────────

class PageChatRequest(BaseModel):
    page_text:     str
    page_title:    str
    page_url:      str
    question:      str
    user_id:       str
    source_system: str | None = None   # e.g. "confluence" — None = search all
    time_range:    str        = "all"  # "7d" | "1m" | "6m" | "1yr" | "all"
    k:             int        = 5


# ── Filter helpers ─────────────────────────────────────────────────────────────

def _build_filters(allowed_spaces: list[str], date_from: str | None) -> dict | None:
    """Combine space pre-filter and date range into a single OpenSearch filter."""
    clauses: list[dict] = []
    if allowed_spaces:
        clauses.append({"terms": {"space_id": allowed_spaces}})
    if date_from:
        clauses.append({"range": {"last_modified": {"gte": date_from}}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"bool": {"must": clauses}}


# ── Search ─────────────────────────────────────────────────────────────────────

def _search_local(
    query_text: str,
    embedding: list[float],
    k: int,
    source_systems: list[str] | None,
    allowed_spaces: list[str],
    date_from: str | None,
) -> list[dict]:
    """Hybrid RRF search for local dev (SSM tunnel path)."""
    import concurrent.futures
    import warnings

    import requests as req_lib

    warnings.filterwarnings("ignore")
    index = _resolve_index(source_systems)
    auth  = (os.environ["OPENSEARCH_USER"], os.environ["OPENSEARCH_PASS"])
    base  = os.environ.get("OPENSEARCH_ENDPOINT", "https://localhost:9200").rstrip("/")
    flt   = _build_filters(allowed_spaces, date_from)

    def _post(path: str, body: dict) -> dict:
        return req_lib.post(
            f"{base}/{path}", auth=auth, json=body,
            headers={"Content-Type": "application/json"}, verify=False,
        ).json()

    bm25_body = {"size": k, "query": _apply_filter({"match": {"chunk_text": {"query": query_text}}}, flt)}
    knn_body  = {"size": k, "query": _apply_filter({"knn":   {"embedding":  {"vector": embedding, "k": k}}}, flt)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_bm25 = pool.submit(_post, f"{index}/_search", bm25_body)
        f_knn  = pool.submit(_post, f"{index}/_search", knn_body)

    bm25_hits = f_bm25.result().get("hits", {}).get("hits", [])
    knn_hits  = f_knn.result().get("hits",  {}).get("hits", [])
    return _rrf_merge(bm25_hits, knn_hits, size=k)


# ── Prompt ─────────────────────────────────────────────────────────────────────

def _build_system_prompt(
    page_title: str,
    page_url: str,
    page_text: str,
    related_chunks: list[dict],
) -> str:
    chunks_md = ""
    for i, hit in enumerate(related_chunks, 1):
        src = hit.get("_source", {})
        chunks_md += (
            f"\n[{i}] **{src.get('title', 'Unknown')}**"
            f" · {src.get('source_system', '')} · {src.get('space_key', '')}\n"
            f"URL: {src.get('content_url', '')}\n"
            f"{src.get('chunk_text', '')[:600]}\n"
        )

    return f"""You are answering questions about a page the user is currently viewing.

=== CURRENT PAGE ===
Title: {page_title}
URL:   {page_url}

{page_text[:100_000]}

=== RELATED INTERNAL KNOWLEDGE ===
{chunks_md.strip() if chunks_md.strip() else "No related documents found."}

Instructions:
- Answer using both the current page and related knowledge.
- Cite the current page as [Page] with a section hint when possible.
- Cite related docs as [1], [2], etc.
- If related docs add context beyond the page, explicitly highlight it.
- If sources conflict, flag the discrepancy.
- Be concise and direct."""


# ── Pipeline ──────────────────────────────────────────────────────────────────

async def run_page_chat(req: PageChatRequest) -> StreamingResponse:
    """
    Entry point called by the FastAPI route.
    Returns a StreamingResponse that emits SSE events:
      data: {"type": "sources", "sources": [...]}
      data: {"type": "chunk",   "text": "..."}
      data: {"type": "done"}
    """
    # Stage 1 — embed page text (prepend title for better semantic signal)
    embed_input = f"{req.page_title}\n\n{req.page_text}"
    try:
        embedding = _embed(embed_input)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Embedding failed: {e}")

    # Stage 2 — hybrid search with optional date filter
    date_from      = TIME_FILTER_MAP.get(req.time_range)
    source_systems = [req.source_system] if req.source_system else None
    search_query   = f"{req.page_title} {req.question}"

    try:
        hits = _search_local(
            query_text=search_query,
            embedding=embedding,
            k=req.k,
            source_systems=source_systems,
            allowed_spaces=_space_cache.get_allowed_spaces(req.user_id),
            date_from=date_from,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Search failed: {e}")

    # Stage 3 — stream synthesis
    sources = [
        {
            "index":         i + 1,
            "title":         hit.get("_source", {}).get("title", ""),
            "url":           hit.get("_source", {}).get("content_url", ""),
            "source_system": hit.get("_source", {}).get("source_system", ""),
            "space_key":     hit.get("_source", {}).get("space_key", ""),
            "score":         round(hit.get("_score", 0.0), 4),
        }
        for i, hit in enumerate(hits)
    ]

    system_prompt = _build_system_prompt(req.page_title, req.page_url, req.page_text, hits)
    llm_client    = OpenAI(
        base_url=os.environ.get("LITELLM_BASE_URL", "https://llm.atko.ai/v1"),
        api_key=_get_litellm_key(),
    )

    def generate():
        yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"

        stream = llm_client.chat.completions.create(
            model=os.environ.get("LLM_MODEL", "claude-sonnet-4-6"),
            messages=[
                {"role": "system",  "content": system_prompt},
                {"role": "user",    "content": req.question},
            ],
            stream=True,
            max_tokens=2048,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield f"data: {json.dumps({'type': 'chunk', 'text': delta})}\n\n"

        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
