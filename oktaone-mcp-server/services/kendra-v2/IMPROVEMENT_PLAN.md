# Kendra MCP V2 — Improvement Plan

## Current State Analysis

### kendra-mcp (v1)
- Tool: `KendraAdvancedRAGQuery(queries: list, indexId: str, original_query, datasource_ids, ...)`
- Caller must supply pre-expanded queries, the Kendra index ID, and datasource IDs
- No RDS lookup, no query expansion, no URI conversion
- Stable and working

### kendra-mcp-v2 (current)
**What's good:**
- `QueryGenerationService` in `utils/query_generation.py` — LLM-based query expansion (Claude Sonnet via Bedrock)
- `DocumentLinkConverter` in `utils/document_link_converter.py` — converts S3/Salesforce URIs to public links
- All v1 pipeline pieces: parallel Kendra queries, chunk combination, Bedrock reranking, Excel search

**What's broken / missing:**
- `server.py` tool registration is broken: function signature is `(collection_id: str, query: str)` but the body references undefined local variables (`indexId`, `queries`, `question`, `history`, `original_query`, `datasource_ids`)
- No RDS integration — `collection_id` is passed through but never looked up against the database
- Caller still needs to know internal index/datasource IDs; the abstraction is incomplete
- `usr_email` not surfaced anywhere (audit trail missing)

---

## Target Design

### New MCP Tool Signature
```
KendraAdvancedRAGQuery(source_name: str, query: str, usr_email: str)
```

| Parameter | Description |
|---|---|
| `source_name` | Matches `skill_name` in `v_skill_config`; used to look up Kendra index/datasource IDs |
| `query` | The user's raw question; server expands this into 2-3 search queries |
| `usr_email` | Caller's email; logged for audit trail |

### Full Pipeline (server does all heavy lifting)
```
[MCP Tool Call]
  source_name, query, usr_email
        │
        ▼
[Step 0] RDS Lookup
  SELECT kendra_config FROM v_skill_config
  WHERE skill_name = source_name AND status = 'active'
  Returns: { kendra_index_datasource_map: { "index_id": "ds1,ds2,..." } }
        │
        ▼
[Step 1] Query Expansion (existing QueryGenerationService)
  query → [expanded_q1, expanded_q2, expanded_q3]
        │
        ▼
[Step 2] Parallel Kendra Retrieval (existing)
  For each (kendra_index_id → datasource_ids) in kendra_index_datasource_map:
    asyncio.gather: run all expanded queries against this index, filtered by datasource_ids
  Merge results across all index/datasource pairs
        │
        ▼
[Step 3] Chunk Combination (existing)
  Deduplicate chunks from same document URI
        │
        ▼
[Step 4] Bedrock Reranking (existing)
  Rerank combined docs using Cohere Rerank v3.5
        │
        ▼
[Step 5] URI Conversion (existing DocumentLinkConverter)
  S3 URIs → Google Drive links (DynamoDB lookup)
  Salesforce case IDs → Lightning URLs
        │
        ▼
[Step 6] Excel Processing (existing)
  Detect Excel/CSV in result URIs, do intelligent search, merge content into docs
        │
        ▼
[Step 7] Source Link Extraction (new — from _merge_sources pattern)
  Collect {title, uri, confidence} for all result docs
  Deduplicate by URI
  Return top 10 unique sources
        │
        ▼
[Response]
  {
    original_query, expanded_queries, results,
    sources: [{title, uri, confidence}, ...],
    confidence_score, performance, ...
  }
```

---

## Files to Change / Create

### 1. `app/utils/rds_service.py` — NEW
New service responsible for:
- Connecting to PostgreSQL RDS (credentials from AWS Secrets Manager or env vars)
- Querying `v_skill_config` by `skill_name`
- Parsing `kendra_config` → `{ kendra_index_id: [datasource_id, ...] }` dict
- In-memory TTL cache (5 min) to avoid per-request DB round-trips
- Sync `psycopg2` wrapped in `asyncio.to_thread`

Environment variables needed:
```
RDS_SECRET_NAME   # AWS Secrets Manager secret (preferred)
  OR
RDS_HOST, RDS_PORT, RDS_DB, RDS_USER, RDS_PASSWORD
```

Secret structure (Secrets Manager):
```json
{ "host": "...", "port": 5432, "dbname": "...", "username": "...", "password": "..." }
```

Key method:
```python
async def get_kendra_config(source_name: str) -> dict:
    # Returns { "kendra_index_id": ["datasource_id1", "datasource_id2"] }
    # Raises ValueError if source_name not found
```

SQL:
```sql
SELECT kendra_config
FROM v_skill_config
WHERE skill_name = %s
LIMIT 1
```

Then parse `kendra_config['kendra_index_datasource_map']`:
```python
# kendra_index_datasource_map = { "index-abc": "ds-1,ds-2", "index-xyz": "ds-3" }
# Convert to: { "index-abc": ["ds-1", "ds-2"], "index-xyz": ["ds-3"] }
```

### 2. `app/config.py` — ADD `RDSConfig`
```python
@dataclass
class RDSConfig:
    secret_name: str        # Secrets Manager secret (preferred path)
    host: str               # Fallback direct connection
    port: int
    dbname: str
    user: str
    password: str
    pool_min: int = 1
    pool_max: int = 5

    @classmethod
    def from_env(cls) -> 'RDSConfig': ...
```
Add to `Config.__init__`: `self.rds = RDSConfig.from_env()`

### 3. `app/tools.py` — REWRITE `advanced_rag_query`

New signature:
```python
async def advanced_rag_query(
    source_name: str,
    query: str,
    usr_email: str,
) -> Dict[str, Any]:
```

Steps inside:
- Step 0: Call `RDSService.get_kendra_config(source_name)` → `index_datasource_map`
- Step 1: Call `QueryGenerationService.generate_queries(question=query)` → `expanded_queries`
- Step 2: `asyncio.gather` over all `(index_id, datasource_ids)` pairs, each calling `KendraService.query_multiple_parallel(expanded_queries, index_id, datasource_ids)`; flatten all results
- Steps 3-6: unchanged from current v2 (chunk combine, rerank, URI convert, Excel)
- Step 7: extract `sources` from `final_documents` — `[{title, uri, confidence}]` deduplicated by URI, top 10
- Return: add `sources` field to response, add `usr_email` to response for audit

### 4. `app/server.py` — FIX tool registration

Replace broken tool signature with:
```python
@mcp.tool(name='KendraAdvancedRAGQuery')
async def kendra_advanced_rag_query_tool(
    source_name: str,
    query: str,
    usr_email: str,
) -> Dict[str, Any]:
    return await tools.advanced_rag_query(
        source_name=source_name,
        query=query,
        usr_email=usr_email,
    )
```

### 5. `requirements.txt` — ADD
```
psycopg2-binary==2.9.10
```

---

## Response Shape (new)

```json
{
  "original_query": "...",
  "expanded_queries": ["q1", "q2", "q3"],
  "source_name": "...",
  "usr_email": "...",
  "total_raw_results": 42,
  "combined_documents": 12,
  "final_results_count": 5,
  "results": [
    { "title": "...", "text": "...", "uri": "https://...", "confidence": "HIGH", ... }
  ],
  "sources": [
    { "title": "...", "uri": "https://...", "confidence": "HIGH" },
    ...
  ],
  "confidence_score": 0.87,
  "features_used": { "reranking": true, "excel_processing": false },
  "performance": { "total_time_seconds": 2.3, "timings": { ... } }
}
```

---

## What Does NOT Change
- `ConcurrencyLimiter` in `tools.py` — keep as-is
- `QueryGenerationService` + `query_generator.txt` prompt — keep as-is
- `KendraService.query_multiple_parallel` — keep as-is
- `RerankingService` — keep as-is
- `DocumentLinkConverter` — keep as-is
- Excel processing (`StorageService.search_excel_files`) — keep as-is
- Auth middleware in `server.py` — keep as-is
- Health check endpoints — keep as-is

---

## Decisions (Resolved)

| Question | Decision |
|---|---|
| RDS Secrets Manager ARN | Stored in env var `RDS_SECRET_ARN` at runtime; not hardcoded |
| Multi-index handling | Always pick the **first** entry in `kendra_index_datasource_map` (multiple indices won't occur in practice) |
| `usr_email` → Kendra | Pass as `UserContext.UserId` in every Kendra `Query` call — if the index has access control configured it filters; otherwise it's a no-op |
| Unknown `source_name` | Return immediately: `{ "error": "source not found", "source_name": "...", "results": [], "sources": [] }` |
