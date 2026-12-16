"""MCP tool definitions for Kendra MCP V2."""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

from services import KendraService, RerankingService, StorageService, _client_manager
from utils import DocumentUtils, DocumentLinkConverter, QueryFilterBuilder
from utils.query_generation import QueryGenerationService
from utils.rds_service import get_kendra_config
from config import config

logger = logging.getLogger(__name__)


# ============================================================================
# CONCURRENCY LIMITER
# ============================================================================

class ConcurrencyLimiter:
    def __init__(self):
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._active_requests = 0
        self._queued_requests = 0
        self._total_requests = 0
        self._lock = asyncio.Lock()

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            max_concurrent = config.concurrency.max_concurrent_rag_requests
            self._semaphore = asyncio.Semaphore(max_concurrent)
            logger.info(f"Concurrency limiter initialized: max_concurrent={max_concurrent}")
        return self._semaphore

    async def acquire(self, queue_start_time: float = None) -> float:
        semaphore = self._get_semaphore()
        wait_start = queue_start_time or time.time()

        async with self._lock:
            self._queued_requests += 1
            self._total_requests += 1
            queue_position = self._queued_requests

        if queue_position > 1:
            logger.info(f"Request queued (position {queue_position}, {self._active_requests} active)")

        await semaphore.acquire()
        queue_wait = time.time() - wait_start

        async with self._lock:
            self._queued_requests -= 1
            self._active_requests += 1

        if queue_wait > 0.1:
            logger.info(f"Request started after {queue_wait:.2f}s wait (active: {self._active_requests})")

        return queue_wait

    async def release(self):
        self._get_semaphore().release()
        async with self._lock:
            self._active_requests -= 1

    def get_stats(self) -> Dict[str, Any]:
        return {
            "max_concurrent": config.concurrency.max_concurrent_rag_requests,
            "active_requests": self._active_requests,
            "queued_requests": self._queued_requests,
            "total_requests": self._total_requests,
        }


_concurrency_limiter = ConcurrencyLimiter()

# Lazy singleton for query generation
_query_generation_service: Optional[QueryGenerationService] = None


def _get_query_generation_service() -> QueryGenerationService:
    global _query_generation_service
    if _query_generation_service is None:
        _query_generation_service = QueryGenerationService()
    return _query_generation_service


# ============================================================================
# MAIN TOOL
# ============================================================================

async def advanced_rag_query(
    source_name: str,
    query: str,
    usr_email: str,
) -> Dict[str, Any]:
    """
    Full RAG pipeline: RDS lookup → query expansion → parallel Kendra retrieval
    → chunk combine → rerank → URI convert → Excel → return results + sources.

    Parameters:
        source_name: Matches skill_name in v_skill_config; used to resolve
                     the Kendra index ID and datasource IDs.
        query:       Raw user question; expanded into 2-3 search queries by LLM.
        usr_email:   Caller email; forwarded to Kendra as UserContext.UserId.
    """

    request_start = time.time()
    timings: Dict[str, float] = {}

    # ── Step 0: RDS lookup ──────────────────────────────────────────────────
    step_start = time.time()
    try:
        index_datasource_map = await get_kendra_config(source_name)
    except ValueError as e:
        logger.warning(f"source_name not found: {e}")
        return {
            "error": "source not found",
            "source_name": source_name,
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": timings},
        }

    if not index_datasource_map:
        logger.warning(
            f"source_name='{source_name}' has no configured Kendra index/datasource mapping"
        )
        return {
            "error": "source has no configured Kendra index",
            "source_name": source_name,
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": timings},
        }
    timings["rds_lookup"] = round(time.time() - step_start, 3)
    # Pick the first (and typically only) index entry
    index_id, datasource_ids = next(iter(index_datasource_map.items()))
    logger.info(
        f"Resolved source_name='{source_name}' → index={index_id}, "
        f"datasources={datasource_ids}"
    )

    # ── Step 1: Query expansion ─────────────────────────────────────────────
    step_start = time.time()
    try:
        svc = _get_query_generation_service()
        expanded_queries = await asyncio.wait_for(
            svc.generate_queries(question=query, history=""),
            timeout=10.0,
        )
        timings["query_expansion"] = round(time.time() - step_start, 3)
        logger.info(
            f"Step 1 — Query expansion: {timings['query_expansion']}s, "
            f"{len(expanded_queries)} queries"
        )
    except (Exception, asyncio.TimeoutError) as e:
        timings["query_expansion"] = round(time.time() - step_start, 3)
        logger.warning(f"Query expansion failed after {timings['query_expansion']}s, using raw query: {e}")
        expanded_queries = [query]

    if not expanded_queries:
        return {
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": timings},
        }

    # Append original query to the expanded list if not already present
    all_queries = list(expanded_queries)
    if query not in all_queries:
        all_queries.append(query)

    # ── Acquire concurrency slot ────────────────────────────────────────────
    queue_wait = await _concurrency_limiter.acquire()
    start_time = time.time()
    timings["queue_wait"] = round(queue_wait, 3)

    try:
        # ── Step 2: Parallel Kendra retrieval ───────────────────────────────
        step_start = time.time()
        all_results = await KendraService.query_multiple_parallel(
            queries=all_queries,
            index_id=index_id,
            datasource_ids=datasource_ids if datasource_ids else None,
            user_id=usr_email,
        )
        timings["kendra_parallel_queries"] = round(time.time() - step_start, 3)
        logger.info(
            f"Step 2 — Kendra: {timings['kendra_parallel_queries']}s, "
            f"{len(all_results)} chunks from {len(all_queries)} queries"
        )

        if not all_results:
            return {
                "query": query,
                "result": [],
                "sources": [],
                "confidence_score": 0.0,
                "performance": {
                    "total_time_seconds": round(time.time() - start_time, 3),
                    "total_wall_time_seconds": round(time.time() - request_start, 3),
                    "timings": timings,
                },
            }

        # ── Step 3: Combine chunks by document URI ──────────────────────────
        step_start = time.time()
        combined_results = DocumentUtils.combine_chunks_by_document_uri(all_results)
        timings["chunk_combination"] = round(time.time() - step_start, 3)
        logger.info(
            f"Step 3 — Combine: {timings['chunk_combination']}s, "
            f"{len(all_results)} chunks → {len(combined_results)} docs"
        )

        # ── Step 4: Bedrock reranking ───────────────────────────────────────
        step_start = time.time()
        if len(combined_results) > 1:
            try:
                final_documents = await asyncio.wait_for(
                    RerankingService.rerank_documents(
                        documents=combined_results,
                        query=query,
                        max_results=config.bedrock.default_max_results,
                    ),
                    timeout=4.0,
                )
                timings["bedrock_reranking"] = round(time.time() - step_start, 3)
                logger.info(
                    f"Step 4 — Rerank: {timings['bedrock_reranking']}s, "
                    f"{len(combined_results)} → {len(final_documents)} docs"
                )
            except asyncio.TimeoutError:
                timings["bedrock_reranking_timeout"] = round(time.time() - step_start, 3)
                logger.warning(
                    f"Step 4 — Rerank timed out after {timings['bedrock_reranking_timeout']}s, "
                    "using Kendra native order"
                )
                final_documents = RerankingService._format_documents_without_reranking(
                    combined_results, config.bedrock.default_max_results
                )
        else:
            final_documents = RerankingService._format_documents_without_reranking(
                combined_results, config.bedrock.default_max_results
            )
            timings["document_formatting"] = round(time.time() - step_start, 3)

        # ── Step 5: URI conversion (S3 → Drive, Salesforce → Lightning) ─────
        step_start = time.time()
        await DocumentLinkConverter.convert_document_uris(final_documents)
        timings["uri_conversion"] = round(time.time() - step_start, 3)
        logger.info(f"Step 5 — URI conversion: {timings['uri_conversion']}s")

        # ── Step 6: Excel intelligent search ───────────────────────────────
        if config.excel_search.enabled:
            step_start = time.time()
            document_uris = [doc.get("uri", "") for doc in final_documents]
            excel_results = await StorageService.search_excel_files(
                document_uris=document_uris,
                query=query,
                max_rows_per_file=config.excel_search.max_rows_per_file,
                compact_format=config.excel_search.compact_format,
            )
            timings["excel_search"] = round(time.time() - step_start, 3)

            if excel_results:
                excel_uri_map = {att["s3_uri"]: att for att in excel_results}
                for doc in final_documents:
                    att = excel_uri_map.get(doc.get("uri", ""))
                    if att and att.get("formatted_text"):
                        doc["text"] += f"\n\n--- EXCEL DATA ---\n{att['formatted_text']}"
                logger.info(
                    f"Step 6 — Excel: {timings['excel_search']}s, "
                    f"{len(excel_results)} files merged"
                )
            else:
                logger.info(f"Step 6 — Excel: {timings['excel_search']}s (none found)")

        # ── Step 7: Extract source links ─────────────────────────────────────
        # final_documents is already deduplicated by URI from chunk combiner;
        # just project the fields we need.
        sources = [
            {
                "title": doc.get("title", ""),
                "uri": doc.get("uri", ""),
                "confidence": doc.get("confidence", "MEDIUM"),
            }
            for doc in final_documents
            if doc.get("uri")
        ]

        # ── Step 8: Confidence score ────────────────────────────────────────
        step_start = time.time()
        confidence_score = DocumentUtils.calculate_confidence_score(final_documents)
        timings["confidence_calculation"] = round(time.time() - step_start, 3)

        total_time = round(time.time() - start_time, 3)
        total_wall_time = round(time.time() - request_start, 3)
        logger.info(
            f"RAG query completed in {total_wall_time}s wall-clock "
            f"(rds={timings.get('rds_lookup', 0)}s "
            f"qe={timings.get('query_expansion', 0)}s "
            f"queue={timings['queue_wait']}s "
            f"kendra+rerank={total_time}s), "
            f"{len(final_documents)} results"
        )

        return {
            "query": query,
            "result": final_documents,
            "sources": sources,
            "confidence_score": confidence_score,
            "performance": {
                "total_time_seconds": total_time,
                "total_wall_time_seconds": total_wall_time,
                "timings": timings,
            },
        }

    except Exception as e:
        total_time = round(time.time() - start_time, 3)
        total_wall_time = round(time.time() - request_start, 3)
        logger.error(
            f"Error in advanced_rag_query after {total_wall_time}s wall-clock "
            f"({total_time}s pipeline): {e}",
            exc_info=True,
        )
        return {
            "error": str(e),
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {
                "total_time_seconds": total_time,
                "total_wall_time_seconds": total_wall_time,
                "timings": timings,
                "error": True,
            },
        }

    finally:
        await _concurrency_limiter.release()


# ============================================================================
# LIGHTWEIGHT TOOL — single Kendra retrieve(), no expansion or reranking
# ============================================================================

async def simple_kendra_query(
    source_name: str,
    query: str,
    usr_email: str,
) -> Dict[str, Any]:
    """
    Lightweight path: RDS lookup → single Kendra retrieve() → return results.

    Output shape is identical to advanced_rag_query so callers are interchangeable.

    Parameters:
        source_name: Matches skill_name in v_skill_config.
        query:       The search query sent directly to Kendra.
        usr_email:   Caller email; forwarded to Kendra as UserContext.UserId.
    """
    request_start = time.time()

    # ── RDS lookup ──────────────────────────────────────────────────────────
    try:
        index_datasource_map = await get_kendra_config(source_name)
    except ValueError as e:
        logger.warning(f"source_name not found: {e}")
        return {
            "error": "source not found",
            "source_name": source_name,
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": {}},
        }

    if not index_datasource_map:
        return {
            "error": "source has no configured Kendra index",
            "source_name": source_name,
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": {}},
        }

    index_id, datasource_ids = next(iter(index_datasource_map.items()))
    logger.info(f"KendraSearch: '{source_name}' → index={index_id}")

    # ── Single Kendra retrieve() ─────────────────────────────────────────────
    kendra_start = time.time()
    kendra_client = _client_manager.get_client("kendra")
    loop = asyncio.get_event_loop()

    params: Dict[str, Any] = {
        "IndexId": index_id,
        "QueryText": query.strip()[:999],
        "PageSize": 10,
    }
    attribute_filter = QueryFilterBuilder.build_datasource_filter(
        datasource_ids if datasource_ids else None
    )
    if attribute_filter:
        params["AttributeFilter"] = attribute_filter
    if usr_email:
        params["UserContext"] = {"UserId": usr_email}

    try:
        response = await loop.run_in_executor(
            None, lambda: kendra_client.retrieve(**params)
        )
    except Exception as e:
        logger.error(f"KendraSearch retrieve failed: {e}", exc_info=True)
        return {
            "error": str(e),
            "query": query,
            "result": [],
            "sources": [],
            "confidence_score": 0.0,
            "performance": {"total_time_seconds": round(time.time() - request_start, 3), "timings": {}},
        }

    kendra_time = round(time.time() - kendra_start, 3)

    # ── Format results to match advanced_rag_query output shape ─────────────
    result: List[Dict[str, Any]] = []
    for item in response.get("ResultItems", []):
        title_raw = item.get("DocumentTitle", "")
        title = title_raw.get("Text", "") if isinstance(title_raw, dict) else str(title_raw)

        text = item.get("Content") or ""
        if isinstance(text, dict):
            text = text.get("Text", "")

        score_raw = item.get("ScoreAttributes") or {}
        confidence = score_raw.get("ScoreConfidence", "LOW") if isinstance(score_raw, dict) else "LOW"

        result.append({
            "id": item.get("Id", ""),
            "title": title,
            "uri": item.get("DocumentURI", ""),
            "text": text,
            "confidence": confidence,
            "relevance_score": None,
        })

    await DocumentLinkConverter.convert_document_uris(result)

    sources = [
        {"title": r["title"], "uri": r["uri"], "confidence": r["confidence"]}
        for r in result if r["uri"]
    ]

    # Simple confidence score: fraction of HIGH/VERY_HIGH results
    high_count = sum(1 for r in result if r["confidence"] in ("HIGH", "VERY_HIGH"))
    confidence_score = round(high_count / len(result), 2) if result else 0.0

    total_time = round(time.time() - request_start, 3)
    logger.info(f"KendraSearch complete: {len(result)} results in {total_time}s")

    return {
        "query": query,
        "result": result,
        "sources": sources,
        "confidence_score": confidence_score,
        "performance": {
            "total_time_seconds": total_time,
            "total_wall_time_seconds": total_time,
            "timings": {"kendra_retrieve": kendra_time},
        },
    }
