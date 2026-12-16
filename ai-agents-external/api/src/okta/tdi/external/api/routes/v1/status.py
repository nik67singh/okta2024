from typing import Annotated

from fastapi import APIRouter, status
from fastapi.params import Header
from fastapi.responses import JSONResponse

from okta.tdi.external.common.http import AgentHeaders

router = APIRouter()


@router.get("/ping", status_code=status.HTTP_200_OK)
async def ping():
    return {"status": "OK"}


@router.get("/authping", status_code=status.HTTP_200_OK)
async def authping(
    is_authenticated: Annotated[bool, Header(alias=AgentHeaders.IS_AUTHENTICATED.value)],
):
    if not is_authenticated:
        return JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"status": "unauthorized"})
    return {"status": "OK"}
