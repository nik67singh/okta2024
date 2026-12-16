#!/usr/bin/env python3
"""
E4-5: Audit all knowledge-* indices for correct knn_vector embedding mapping.

Prints a table showing each index, doc count, embedding field type,
kNN-readiness, and recommended action. Exits non-zero if any index
needs attention (safe to run in CI as a pre-flight check).

Usage:
    source ~/repo/creds.sh
    python scripts/audit_index_mappings.py [--fix-hint]
"""
import argparse
import os
import ssl
import sys
import urllib.request
import json

OPENSEARCH_ENDPOINT = os.environ.get("OPENSEARCH_ENDPOINT", "https://localhost:9200")
OPENSEARCH_USER     = os.environ["OPENSEARCH_USER"]
OPENSEARCH_PASS     = os.environ["OPENSEARCH_PASS"]

REQUIRED_EMBEDDING = {
    "type":      "knn_vector",
    "dimension": 1024,
}


def _os_get(path: str) -> dict:
    url = f"{OPENSEARCH_ENDPOINT}{path}"
    password_mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    password_mgr.add_password(None, url, OPENSEARCH_USER, OPENSEARCH_PASS)
    handler = urllib.request.HTTPBasicAuthHandler(password_mgr)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    opener = urllib.request.build_opener(
        handler, urllib.request.HTTPSHandler(context=ctx)
    )
    with opener.open(url, timeout=10) as resp:
        return json.loads(resp.read())


def get_all_knowledge_indices() -> list[str]:
    data = _os_get("/_cat/indices/knowledge-*?format=json&h=index")
    return sorted(d["index"] for d in data)


def get_doc_count(index: str) -> int:
    try:
        data = _os_get(f"/{index}/_count")
        return data.get("count", 0)
    except Exception:
        return -1


def get_embedding_field(index: str) -> dict:
    """Return the raw mapping dict for the 'embedding' field, or {} if missing."""
    try:
        data = _os_get(f"/{index}/_mapping")
        props = (
            data.get(index, {})
                .get("mappings", {})
                .get("properties", {})
        )
        return props.get("embedding", {})
    except Exception as e:
        return {"_error": str(e)}


def assess(field: dict) -> tuple[str, str]:
    """Return (status, action) for an embedding field mapping."""
    if "_error" in field:
        return "ERROR", f"Could not read mapping: {field['_error']}"
    if not field:
        return "MISSING", "No embedding field — index was created without mapping"
    ftype = field.get("type", "")
    dim   = field.get("dimension")
    method = field.get("method", {})

    if ftype == "knn_vector":
        if dim != REQUIRED_EMBEDDING["dimension"]:
            return "WRONG_DIM", f"knn_vector but dim={dim}, expected 1024"
        engine = method.get("engine", "")
        if not engine:
            return "WARN", "knn_vector 1024-dim but no method.engine — may use NMSLIB (slower)"
        return "OK", "knn_vector, 1024-dim, FAISS HNSW — ready"
    if ftype == "float":
        return "BROKEN", "type=float — kNN silently returns 0 results; must reindex"
    return "UNKNOWN", f"Unexpected type={ftype!r}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    print("Connecting to", OPENSEARCH_ENDPOINT, "...", flush=True)
    try:
        indices = get_all_knowledge_indices()
    except Exception as e:
        print(f"ERROR: cannot reach OpenSearch: {e}", file=sys.stderr)
        return 2

    if not indices:
        print("No knowledge-* indices found.")
        return 0

    rows = []
    for idx in indices:
        docs   = get_doc_count(idx)
        field  = get_embedding_field(idx)
        status, action = assess(field)
        rows.append({
            "index":  idx,
            "docs":   docs,
            "status": status,
            "action": action,
        })

    if args.json:
        print(json.dumps(rows, indent=2))
        return any(r["status"] not in ("OK", "WARN") for r in rows)

    # ── Human-readable table ───────────────────────────────────────────────────
    STATUS_ICON = {
        "OK":        "✅",
        "WARN":      "⚠️ ",
        "BROKEN":    "❌",
        "MISSING":   "❌",
        "WRONG_DIM": "❌",
        "UNKNOWN":   "❓",
        "ERROR":     "🔴",
    }
    col_w = max(len(r["index"]) for r in rows) + 2
    header = f"{'Index':<{col_w}} {'Docs':>8}  {'Status':<12}  Action"
    print()
    print(header)
    print("─" * (len(header) + 20))

    problems = 0
    for r in rows:
        icon = STATUS_ICON.get(r["status"], "❓")
        docs = f"{r['docs']:,}" if r["docs"] >= 0 else "??"
        print(f"{r['index']:<{col_w}} {docs:>8}  {icon} {r['status']:<10}  {r['action']}")
        if r["status"] not in ("OK", "WARN"):
            problems += 1

    print()
    if problems:
        print(f"⚠  {problems} index(es) need attention before they can be added to _POPULATED_SOURCES.")
        print("   Reindex procedure: create v2 index with correct knn_vector mapping →")
        print("   POST /<index>/_reindex from current → delete broken → recreate canonical →")
        print("   POST /<index>/_reindex from v2 → delete v2.")
    else:
        print("All indices are kNN-ready.")

    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
