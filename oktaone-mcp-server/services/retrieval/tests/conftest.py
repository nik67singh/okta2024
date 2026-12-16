"""Test-time env defaults so importing src.mcp_server.server doesn't try to
connect to RDS / OpenSearch / Bedrock at module load.

These don't need to be valid — they only need to be present, because the
module-level globals (FastMCP instance, QueryHandler) read them lazily.
"""
import os

os.environ.setdefault("PG_CONN", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENSEARCH_ENDPOINT", "https://localhost:9200")
os.environ.setdefault("OPENSEARCH_USER", "test")
os.environ.setdefault("OPENSEARCH_PASS", "test")
os.environ.setdefault("OPENSEARCH_INDEX", "knowledge-en")
os.environ.setdefault("AWS_REGION", "us-west-2")
os.environ.setdefault("AUTH0_FGA_STORE_ID", "test")
os.environ.setdefault("AUTH0_FGA_MODEL_ID", "test")
os.environ.setdefault("DEV_USER_ID", "")
