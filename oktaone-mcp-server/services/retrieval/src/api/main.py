"""FastAPI REST API for RAG queries."""
import contextlib
import os
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()


from ..query.query_handler import QueryHandler
from ..db import get_conn
from .page_chat import PageChatRequest, run_page_chat
from ..mcp_server.server import mcp

# 2. Define the asynchronous lifespan context manager
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # This explicitly initializes the FastMCP async background task workers
    async with contextlib.AsyncExitStack() as stack:
        await stack.enter_async_context(mcp.session_manager.run())
        yield  # The web server runs here while keeping the workers active

app     = FastAPI(title="RAG Retrieval API", lifespan=lifespan)
handler = QueryHandler()

app.mount("/udp/rag", mcp.streamable_http_app())

class QueryRequest(BaseModel):
    user_id:    str
    query_text: str
    k:          int = 5


@app.get("/health")
def health():
    return {"status": "ok", "index": os.environ.get("OPENSEARCH_INDEX", "knowledge-en")}


@app.post("/query")
def query(req: QueryRequest, request: Request):
    if os.environ.get("OKTA_ENABLED", "false").lower() == "true":
        header_uid = request.headers.get("x-user-id")
        if not header_uid:
            raise HTTPException(status_code=401, detail="x-user-id header required")
        user_id = header_uid
    else:
        user_id = req.user_id
    try:
        resp = handler.run(user_id, req.query_text, req.k)
        return {
            "query_id":           resp.query_id,
            "query":              resp.query_text,
            "user_id":            resp.user_id,
            "total_retrieved":    resp.total_retrieved,
            "total_permitted":    resp.total_permitted,
            "fga_filtered_count": resp.fga_filtered_count,
            "latency": {
                "retrieval_ms": resp.retrieval_ms,
                "fga_ms":       resp.fga_ms,
                "total_ms":     resp.total_ms,
            },
            "results": [
                {
                    "rank":           r.rank,
                    "title":          r.title,
                    "content_url":    r.content_url,
                    "excerpt":        r.chunk_text[:300],
                    "space_key":      r.space_key,
                    "version":        r.version_number,
                    "author":         r.author_email,
                    "scores": {
                        "bm25":     r.bm25_score,
                        "ann":      r.ann_score,
                        "combined": r.combined_score,
                    },
                    "fga_permitted":  r.fga_permitted,
                    "s3_key":         r.s3_key,
                }
                for r in resp.results
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/page")
async def chat_page(req: PageChatRequest, request: Request):
    """Two-stage page chat: embed page → hybrid search → stream synthesis."""
    if os.environ.get("OKTA_ENABLED", "false").lower() == "true":
        header_uid = request.headers.get("x-user-id")
        if not header_uid:
            raise HTTPException(status_code=401, detail="x-user-id header required")
        req = req.model_copy(update={"user_id": header_uid})
    return await run_page_chat(req)


@app.get("/query/{query_id}/sources")
def query_sources(query_id: str):
    """Return exact chunks + scores used for a past query (time travel)."""
    import psycopg2.extras
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT * FROM rag_query_sources WHERE query_id=%s ORDER BY rank", (query_id,))
                rows = cur.fetchall()
        return {"query_id": query_id, "sources": [dict(r) for r in rows]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
