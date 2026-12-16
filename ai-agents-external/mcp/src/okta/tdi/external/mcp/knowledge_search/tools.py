"""
Tool implementations for Knowledge Search MCP server.

Business logic for:
- query_support_kb: Hybrid search over Bedrock Knowledge Base
- system_health: Connectivity and sync state checks
"""

import asyncio
import time
import uuid
from typing import Any, Dict, List

from okta.tdi.external.common.utils import logger
from okta.tdi.external.mcp.common.aws.client import get_aws_client
from .config import KnowledgeSearchConfig
from .mock_data import get_mock_results
from .utils import extract_parent_text, extract_source_url, format_boto_error

log = logger(__name__)


# Constants
MAX_RESULTS = 8
MAX_TOP_K = 25
MIN_TOP_K = 1
MAX_QUERY_LENGTH = 1000
LATENCY_TARGET_MS = 1000


def _retrieve(query: str, search_type: str, number_of_results: int, cfg: KnowledgeSearchConfig) -> List[Dict[str, Any]]:
    """
    Call the Bedrock Retrieve API with optional cross-encoder re-ranking.

    When re-ranking is enabled, over-fetches candidates via HYBRID search,
    then uses a cross-encoder model to re-score and return the top results.

    Args:
        query: Search query text
        search_type: "HYBRID", "SEMANTIC", or "KEYWORD"
        number_of_results: Number of results to retrieve
        cfg: Configuration with KB ID and region

    Returns:
        List of retrieval results
    """
    client = get_aws_client("bedrock-agent-runtime", cfg.aws_region)

    # Build retrieval configuration
    vector_config: Dict[str, Any] = {
        "overrideSearchType": search_type,
    }

    retrieval_config: Dict[str, Any] = {"vectorSearchConfiguration": vector_config}

    if cfg.rerank_enabled and cfg.rerank_model_id:
        # Re-ranking: over-fetch candidates, let cross-encoder pick the best
        rerank_model_arn = f"arn:aws:bedrock:{cfg.aws_region}::foundation-model/{cfg.rerank_model_id}"
        vector_config["numberOfResults"] = max(number_of_results * 5, 25)
        vector_config["rerankingConfiguration"] = {
            "type": "BEDROCK_RERANKING_MODEL",
            "bedrockRerankingConfiguration": {
                "modelConfiguration": {
                    "modelArn": rerank_model_arn,
                },
                "numberOfRerankedResults": number_of_results,
            },
        }
        log.debug(f"Re-ranking enabled  model={cfg.rerank_model_id}  candidates={vector_config['numberOfResults']}  final={number_of_results}")
    else:
        vector_config["numberOfResults"] = number_of_results

    response = client.retrieve(
        knowledgeBaseId=cfg.knowledge_base_id,
        retrievalQuery={"text": query},
        retrievalConfiguration=retrieval_config,
    )
    return response.get("retrievalResults", [])


async def query_support_kb_impl(
        query: str,
        threshold: float,
        top_k: int,
        cfg: KnowledgeSearchConfig,
) -> Dict[str, Any]:
    """
    Search the Okta Knowledge Base with hybrid retrieval.

    Args:
        query: Search query string
        top_k: Number of top results to return (default: 8, max: 25)
        cfg: Knowledge Search configuration

    Returns:
        Dict with status, results, latency, query_id
    """
    query_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()

    # --- Input validation ---
    query = query.strip()
    if not query:
        return {
            "status": "error",
            "error_code": "INVALID_INPUT",
            "message": "Query must not be empty.",
            "query_id": query_id,
        }

    if len(query) > MAX_QUERY_LENGTH:
        return {
            "status": "error",
            "error_code": "INVALID_INPUT",
            "message": f"Query exceeds maximum length of {MAX_QUERY_LENGTH} characters.",
            "query_id": query_id,
        }

    top_k = max(MIN_TOP_K, min(top_k, MAX_TOP_K))

    # --- Mock mode: return hardcoded results (no AWS needed) ---
    if cfg.mock_mode:
        results = get_mock_results(query, top_k)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.info(f"Mock query  query_id={query_id}  results={len(results)}  query={query[:80]}")
        return {
            "status": "success",
            "query": query,
            "knowledge_base_id": cfg.knowledge_base_id,
            "strategy": {"search": "MOCK", "ranking": "RANDOM"},
            "latency_ms": elapsed_ms,
            "latency_target_ms": LATENCY_TARGET_MS,
            "latency_target_met": True,
            "result_count": len(results),
            "results": results,
            "query_id": query_id,
            "cache_hit": False,
            "mock": True,
        }

    # --- Bedrock call ---
    try:
        if cfg.rerank_enabled:
            # Re-ranking handles over-fetch + selection internally
            raw_results = await asyncio.to_thread(_retrieve, query, "HYBRID", top_k, cfg)
        else:
            # Without re-ranking, over-fetch 2x and truncate
            fetch_count = max(top_k * 2, 10)
            raw_results = await asyncio.to_thread(_retrieve, query, "HYBRID", fetch_count, cfg)
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.error(f"Bedrock error  query_id={query_id}  error={exc}")
        return {
            "status": "error",
            "error_code": "AWS_ERROR",
            "message": str(exc),
            "knowledge_base_id": cfg.knowledge_base_id,
            "query_id": query_id,
            "result_count": 0,
            "results": [],  # still have to return results, retriever's error does not transform into client's error, client may continue functioning
            "latency_ms": elapsed_ms,
        }

    results: List[Dict[str, Any]] = []
    for rank, raw in enumerate(raw_results[:top_k], start=1):
        score = raw.get("score", 0)
        if score >= threshold:
            results.append({
                "rank": rank,
                "score": raw.get("score"),
                "source_url": extract_source_url(raw, cfg.preferred_domains),
                "content": extract_parent_text(raw),
                "metadata": raw.get("metadata") or {},
            })
    log.info(f"Retrieved {len(results)} above threshold {threshold}, filtered {min(len(raw_results), top_k) - len(results)}")

    elapsed_ms = int((time.perf_counter() - started) * 1000)

    # TODO: A DATACLASS
    return {
        "status": "success",
        "query": query,
        "knowledge_base_id": cfg.knowledge_base_id,
        "strategy": {
            "search": "HYBRID (BM25 + Vector)",
            "ranking": f"RERANK ({cfg.rerank_model_id})" if cfg.rerank_enabled else "BEDROCK_DEFAULT",
        },
        "latency_ms": elapsed_ms,
        "latency_target_ms": LATENCY_TARGET_MS,
        "latency_target_met": elapsed_ms < LATENCY_TARGET_MS,
        "result_count": len(results),
        "results": results,
        "query_id": query_id,
        "cache_hit": False,
    }


async def system_health_impl(cfg: KnowledgeSearchConfig) -> Dict[str, Any]:
    """
    Check AWS connectivity and Knowledge Base sync state.

    Args:
        cfg: Knowledge Search configuration

    Returns:
        Dict with healthy status, connectivity, KB state, latency
    """
    started = time.perf_counter()

    # --- Mock mode: return healthy status immediately ---
    if cfg.mock_mode:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "healthy": True,
            "aws_region": cfg.aws_region,
            "transport": cfg.transport,
            "mock": True,
            "connectivity": {
                "ok": True,
                "identity": {
                    "account": "000000000000",
                    "arn": "arn:aws:iam::000000000000:user/mock",
                }
            },
            "kb_sync_state": {
                "knowledge_base_id": cfg.knowledge_base_id,
                "exists": True,
                "status": "ACTIVE",
                "data_sources": [
                    {
                        "data_source_id": "MOCK_DS_1",
                        "name": "mock-web-crawler",
                        "status": "AVAILABLE",
                    }
                ],
                "latest_ingestion_jobs": [],
            },
            "latency_ms": elapsed_ms,
        }

    # --- Production: check real AWS connectivity ---
    connectivity: Dict[str, Any] = {"ok": False, "identity": None, "error": None}
    kb_state: Dict[str, Any] = {
        "knowledge_base_id": cfg.knowledge_base_id,
        "exists": False,
        "status": None,
        "data_sources": [],
        "latest_ingestion_jobs": [],
    }

    try:
        sts_client = get_aws_client("sts", cfg.aws_region)
        caller = await asyncio.to_thread(sts_client.get_caller_identity)
        connectivity["ok"] = True
        connectivity["identity"] = {
            "account": caller.get("Account"),
            "arn": caller.get("Arn"),
            "user_id": caller.get("UserId"),
        }
    except Exception as exc:
        connectivity["error"] = format_boto_error(exc)

    try:
        ba = get_aws_client("bedrock-agent", cfg.aws_region)
        kb = await asyncio.to_thread(ba.get_knowledge_base, knowledgeBaseId=cfg.knowledge_base_id)
        kb_info = kb.get("knowledgeBase") or {}
        kb_state["exists"] = True
        kb_state["status"] = kb_info.get("status")

        ds_resp = await asyncio.to_thread(ba.list_data_sources, knowledgeBaseId=cfg.knowledge_base_id, maxResults=25)
        data_sources = ds_resp.get("dataSourceSummaries", [])

        for ds in data_sources:
            ds_id = ds.get("dataSourceId")
            ds_entry = {
                "data_source_id": ds_id,
                "name": ds.get("name"),
                "status": ds.get("status"),
            }
            kb_state["data_sources"].append(ds_entry)

            if ds_id:
                jobs_resp = await asyncio.to_thread(
                    ba.list_ingestion_jobs,
                    knowledgeBaseId=cfg.knowledge_base_id,
                    dataSourceId=ds_id,
                    maxResults=1,
                    sortBy={"attribute": "STARTED_AT", "order": "DESCENDING"},
                )
                jobs = jobs_resp.get("ingestionJobSummaries", [])
                if jobs:
                    j = jobs[0]
                    kb_state["latest_ingestion_jobs"].append({
                        "data_source_id": ds_id,
                        "ingestion_job_id": j.get("ingestionJobId"),
                        "status": j.get("status"),
                        "started_at": str(j.get("startedAt")) if j.get("startedAt") else None,
                        "updated_at": str(j.get("updatedAt")) if j.get("updatedAt") else None,
                        "statistics": j.get("statistics") or {},
                        "failure_reasons": j.get("failureReasons") or [],
                    })

    except Exception as exc:
        kb_state["error"] = format_boto_error(exc)

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    healthy = connectivity["ok"] and kb_state.get("exists", False)

    return {
        "healthy": healthy,
        "aws_region": cfg.aws_region,
        "transport": cfg.transport,
        "connectivity": connectivity,
        "kb_sync_state": kb_state,
        "latency_ms": elapsed_ms,
    }
