# Eval Suite for `kendra-mcp-v2`

---

## Summary

`kendra-mcp-v2` is a multi-stage document retrieval pipeline backed by AWS Kendra. It accepts a `(source_name, query, usr_email)` input and returns a ranked list of document chunks — **it does not generate an answer**. It is a retrieval system, not a RAG system.

This eval suite provides deterministic, LLM-free evaluation to measure and gate the quality of that retrieval. It covers six dimensions: ranking quality (Precision@K, Recall@K, NDCG@K, MRR), chunk completeness (token-overlap coverage), confidence calibration, and pipeline latency. All metrics are computed from document URI matching against a hand-labeled golden dataset — no external evaluator needed.

**Goal:** Establish a baseline, integrate into CI, and catch retrieval regressions before they reach production.

---

## Scope

End-to-end retrieval evaluation. Given a `(source_name, query)` input, the suite assesses the quality of the ranked document chunks returned in `result`.

This is a **retrieval system**, not a RAG system — there is no LLM generating an answer from chunks. The evaluation framework is **information retrieval (IR) metrics**. The golden dataset labels relevant document URIs per query and includes short `reference_passages` for chunk coverage scoring.

---

## 1. Eval Dimensions

| Metric | Measures |
|---|---|
| **Precision@K** | Of the top K returned docs, what fraction are relevant? Penalises noise in results. |
| **Recall@K** | Of all known-relevant docs, what fraction appear in the top K? Penalises missed docs. |
| **NDCG@K** | Normalised Discounted Cumulative Gain — are the most relevant docs ranked highest? |
| **MRR** | Mean Reciprocal Rank — is the first relevant doc as high in the list as possible? |
| **Chunk Coverage** | Token-level recall of `reference_passages` against returned chunk text — are the right chunks complete, not just present? |
| **Confidence Calibration** | Spearman correlation between per-result `confidence` (mapped from Kendra `ScoreConfidence`) and actual relevance label. |
| **Latency** | P50/P95 wall-clock time across the full pipeline. |

K = 5 (pipeline returns up to 10 results; top 5 is where quality matters most).

---

## 2. Dataset Structure

Two dataset types, stored in `evals/datasets/`:

### A. Golden Dataset (curated, ground truth)

One JSON file per `source_name` in `datasets/golden/`. Each entry labels which document URIs are relevant to the query and includes `reference_passages` — short verbatim excerpts that appear in the returned chunks, used for chunk coverage scoring.

```json
{
  "source_name": "okta-policies",
  "query": "How do I reset my MFA device?",
  "usr_email": "test-eval@company.com",
  "relevant_document_uris": [
    "s3://bucket/okta-mfa-reset-guide.pdf",
    "s3://bucket/okta-account-security.pdf"
  ],
  "reference_passages": [
    "To reset your MFA device, navigate to Settings > Security > MFA and click Reset Device.",
    "Contact your administrator if self-service MFA reset is disabled for your account."
  ],
  "tags": ["simple", "factual"]
}
```

Entries are filtered at load time — any entry whose `relevant_document_uris` contains `REPLACE-WITH-REAL-BUCKET` is skipped.

**Labeling:** Run each query, review the returned docs, and record the `uri` values from the pipeline response as `relevant_document_uris`. Use the `_uri_debug.csv` output (see [Outputs](#outputs)) to identify the correct URIs.

### B. Edge Case Dataset

Pass/fail only — no relevance scoring needed.

| Case | Expected Behaviour |
|---|---|
| `source_name` not in RDS | Returns `{"error": "source not found"}`, no exception |
| Query with zero matching documents | Returns empty `result`, `confidence_score: 0.0` |
| Query targeting an Excel/CSV source | Returns chunks from Excel row-level search |
| Query with ACL-restricted docs | Only returns docs accessible to `usr_email` |
| Query string > 999 characters | Truncated correctly, no error |
| Same query submitted 3× concurrently | All 3 resolve correctly (semaphore + cache) |

---

## 3. Test Suite Structure

```
evals/
├── datasets/
│   ├── golden/
│   │   ├── pops.json
│   │   └── <source_name>.json
│   └── edge_cases.json
│
├── metrics/
│   └── ir_metrics.py          # Precision@K, Recall@K, NDCG@K, MRR, confidence calibration
│
├── baselines/
│   └── <YYYY-MM-DD>.json      # Stored metric scores from past runs
│
├── test_retrieval_quality.py  # IR metrics against golden dataset
├── test_edge_cases.py         # Pass/fail edge case assertions
├── test_latency.py            # P50/P95 timing benchmarks
└── conftest.py                # MCP client setup, dataset loading, baseline persistence
```

### `ir_metrics.py`

Takes the pipeline's `result` list and a golden entry's `relevant_document_uris` and computes:

```python
precision_at_k(results, relevant_uris, k=5)
recall_at_k(results, relevant_uris, k=5)
ndcg_at_k(results, relevant_uris, k=5)
mrr(results, relevant_uris)
chunk_coverage(results, reference_passages)
spearman_confidence_calibration(results, relevant_uris)
```

Relevance is determined by substring-matching each result's `uri` against `relevant_document_uris`. Chunk coverage uses token overlap against `reference_passages`. No LLM needed.

---

## 4. Tooling Stack

| Tool | Role |
|---|---|
| **custom** | IR metric implementation (`metrics/ir_metrics.py`) |
| **`nltk` / custom tokeniser** | Token overlap for chunk coverage |
| **`scipy`** | Spearman correlation for confidence calibration |
| **`fastmcp`** | HTTP client for calling the running MCP server |
| **pytest** | Test runner, parameterization, CI integration |
| **pytest-asyncio** | Async test support (`asyncio_mode = auto`) |

---

## 5. CI Thresholds

Fail gates (tune after additional baseline runs):

| Metric | Fail Threshold |
|---|---|
| Precision@5 | < 0.60 |
| Recall@5 | < 0.65 |
| NDCG@5 | < 0.65 |
| MRR | < 0.70 |
| Chunk Coverage | < 0.60 |
| P95 Latency | > 8s |
| Edge case failures | > 0 |

These are checked by `test_aggregate_thresholds()` in `test_retrieval_quality.py`, which runs after all per-entry tests complete.

---

## Running the Evals

### Prerequisites

1. Start the kendra-mcp-v2 server:
   ```bash
   cd okta_mcp_servers/kendra-mcp-v2
   python app/server.py
   ```
   The server must be running and reachable at `http://localhost:8000/kendra/v2/mcp`. Tests skip automatically if it is not.

2. Install eval dependencies:
   ```bash
   pip install pytest pytest-asyncio fastmcp scipy nltk
   ```

3. Ensure you have valid AWS credentials in your environment (the server reads them at startup).

### Override server URL

```bash
export MCP_SERVER_URL=http://localhost:8000/kendra/v2/mcp  # default
```

### Run all evals

```bash
# From the repo root or kendra-mcp-v2/
pytest evals/ -m integration
```

### Run individual test files

```bash
# Retrieval quality (IR metrics against golden dataset)
pytest evals/test_retrieval_quality.py -m integration

# Edge case pass/fail assertions
pytest evals/test_edge_cases.py -m integration

# Latency benchmarks
pytest evals/test_latency.py -m integration
```

### Run a single golden entry

```bash
pytest evals/test_retrieval_quality.py -m integration -k "reset MFA"
```

### Check regression against last baseline

```bash
python evals/check_regression.py
```
Fails if any metric dropped more than 5% relative to the most recent baseline JSON in `evals/baselines/`.

### Outputs

| File | Contents |
|---|---|
| `evals/baselines/YYYY-MM-DD.json` | Aggregate + per-entry IR metrics for the run |
| `evals/baselines/YYYY-MM-DD_uri_debug.csv` | Expected vs received URIs per entry, with `uri_match` column |

### Labeling / updating the golden dataset

After a run, open `_uri_debug.csv` to see the actual URIs Kendra returned. Copy the correct URI into `datasets/golden/<source_name>.json` under `relevant_document_uris`.

To inspect a single query's raw response:

```python
import asyncio
from fastmcp import Client

async def debug(query: str):
    async with Client("http://localhost:8000/kendra/v2/mcp") as client:
        result = await client.call_tool(
            "KendraAdvancedRAGQuery",
            {"source_name": "pops", "query": query, "usr_email": "you@company.com"},
        )
        for item in result.data.get("result", []):
            print(item.get("uri"), item.get("title"))

asyncio.run(debug("How do I request parental leave?"))
```
