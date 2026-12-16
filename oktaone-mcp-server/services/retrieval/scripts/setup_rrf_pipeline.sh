#!/usr/bin/env bash
# setup_rrf_pipeline.sh — one-time OpenSearch 3.x setup for native RRF hybrid search.
#
# Run once after upgrading to OpenSearch 3.x:
#   bash rag-retrieval/scripts/setup_rrf_pipeline.sh
#
# Idempotent — safe to re-run (PUT overwrites existing pipeline/settings).
#
# What this does:
#   1. Creates the rrf-pipeline normalization-processor with rank_constant=60
#   2. Attaches it as the default search pipeline on every knowledge-* index
#      so no ?search_pipeline= param is needed on queries.
#
# Env vars (falls back to local dev defaults):
#   OPENSEARCH_ENDPOINT  — base URL (default: https://localhost:9200)
#   OPENSEARCH_USER      — username (default: admin)
#   OPENSEARCH_PASS      — password (default: RagAdmin2024!)

set -euo pipefail

BASE="${OPENSEARCH_ENDPOINT:-https://localhost:9200}"
USER="${OPENSEARCH_USER:?OPENSEARCH_USER must be set}"
PASS="${OPENSEARCH_PASS:?OPENSEARCH_PASS must be set}"
PIPELINE="${SEARCH_PIPELINE:-rrf-pipeline}"

AUTH="-u ${USER}:${PASS}"
CURL="curl -s ${AUTH} --insecure -H 'Content-Type: application/json'"

echo "OpenSearch endpoint : ${BASE}"
echo "Pipeline name       : ${PIPELINE}"
echo ""

# ── 1. Create / update the RRF search pipeline ──────────────────────────────
echo "→ Creating search pipeline '${PIPELINE}'..."
curl -s $AUTH --insecure \
  -X PUT "${BASE}/_search/pipeline/${PIPELINE}" \
  -H "Content-Type: application/json" \
  -d "{
    \"description\": \"BM25 + kNN hybrid with server-side RRF (rank_constant=60)\",
    \"phase_results_processors\": [{
      \"normalization-processor\": {
        \"normalization\": {
          \"technique\":  \"rrf\",
          \"parameters\": { \"rank_constant\": 60 }
        },
        \"combination\": { \"technique\": \"arithmetic_mean\" }
      }
    }]
  }" | python3 -c "import sys,json; d=json.load(sys.stdin); print('  ack:', d.get('acknowledged', d))"

echo ""

# ── 2. Set as default pipeline on every knowledge-* index ───────────────────
# This means no ?search_pipeline= param needed on queries — cleaner code.
INDICES=$(curl -s $AUTH --insecure "${BASE}/_cat/indices/knowledge-*?h=index" 2>/dev/null | tr -d ' ')

if [ -z "$INDICES" ]; then
  echo "⚠  No knowledge-* indices found. Create indices first, then re-run."
  exit 0
fi

for INDEX in $INDICES; do
  echo "→ Attaching '${PIPELINE}' as default pipeline on ${INDEX}..."
  curl -s $AUTH --insecure \
    -X PUT "${BASE}/${INDEX}/_settings" \
    -H "Content-Type: application/json" \
    -d "{\"index\": {\"search\": {\"default_pipeline\": \"${PIPELINE}\"}}}" \
    | python3 -c "import sys,json; d=json.load(sys.stdin); print('  ack:', d.get('acknowledged', d))"
done

echo ""
echo "✓ Done. Verify pipeline:"
echo "  curl -s ${AUTH} --insecure '${BASE}/_search/pipeline/${PIPELINE}' | python3 -m json.tool"
echo ""
echo "✓ Verify default on index:"
echo "  curl -s ${AUTH} --insecure '${BASE}/knowledge-en/_settings' | python3 -c \\"
echo "    \"import sys,json; s=json.load(sys.stdin); print(s.get('knowledge-en',{}).get('settings',{}).get('index',{}).get('search',{}))\""
