"""LangGraph deployment listing and the generic proxy to upstream LangGraph deployments.

Forwards the allowlisted /api/langgraph/* operations (threads, runs, assistants — see
langgraph_proxy.ALLOWED_OPERATIONS) to the deployment identified by the x-deployment-id request
header and refuses the rest with 403; the actual proxy logic lives in langgraph_proxy.py.

Both routes require an authenticated caller. Without that floor, an anonymous caller could
enumerate deployment ids here and then drive langgraph_proxy against them — which attaches
the platform's own LANGCHAIN_API_KEY on the caller's behalf (see build_upstream_headers) —
letting an unauthenticated request run against a production LangGraph deployment under the
platform's trusted credential rather than its own. Identity, not ownership: neither route
names a per-user entity, so require_authenticated is the right floor, same as tools.py's reads.
"""
from fastapi import APIRouter, Depends, Request

from config import LANGGRAPH_DEPLOYMENTS
from langgraph_proxy import proxy_langgraph_request
from middleware.rbac import require_authenticated

router = APIRouter(dependencies=[Depends(require_authenticated())])


@router.get("/api/config/deployments", tags=["config"])
async def list_deployments():
    return [
        {"id": d["id"], "name": d.get("name", d["id"]), "graphId": d.get("graphId")}
        for d in LANGGRAPH_DEPLOYMENTS
    ]


@router.api_route("/api/langgraph/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], tags=["langgraph-proxy"])
async def langgraph_proxy(path: str, request: Request):
    return await proxy_langgraph_request(path, request)
