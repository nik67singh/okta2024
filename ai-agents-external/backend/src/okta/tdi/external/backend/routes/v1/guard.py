from dataclasses import dataclass

from fastapi import APIRouter, status

from okta.tdi.external.backend.data.guard import apply_sanitized_guardrail, mask_pii
from okta.tdi.external.common.utils import logger


log = logger(__name__)


router = APIRouter()


@dataclass
class GuardRequest:
    text: str


@dataclass
class GuardResponse:
    input_masked: str
    output_masked: str
    is_input_blocked: bool
    is_output_blocked: bool


@router.post("/mask", status_code=status.HTTP_200_OK)
async def post_guard_mask(request: GuardRequest) -> GuardResponse:
    in_guarded = await apply_sanitized_guardrail(request.text, is_input=True)
    in_masked = "" if in_guarded["is_blocked"] else await mask_pii(in_guarded["text"], direction="in")
    out_guarded = await apply_sanitized_guardrail(request.text, is_input=False)
    out_masked = "" if out_guarded["is_blocked"] else await mask_pii(out_guarded["text"], direction="out")
    return GuardResponse(
        input_masked=in_masked,
        output_masked=out_masked,
        is_input_blocked=in_guarded["is_blocked"],
        is_output_blocked=out_guarded["is_blocked"]
    )
