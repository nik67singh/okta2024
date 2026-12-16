import re
from collections.abc import Callable
from typing import Any, Literal

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.auth.config import CatalogConfig, ValkeyConfig
from app.cache import ValkeyStore
from app.schema import FormSchema, FormSchemaCache, validate_fields

logger = structlog.get_logger(__name__)


# ── Models (LLM-facing) ───────────────────────────────────────────────────────

class FieldError(BaseModel):
    field: str = Field(description="Name of the field that failed validation")
    message: str = Field(description="Human-readable reason the field is invalid")


class SubmitResult(BaseModel):
    """Single status-discriminated result for submit_hr_case.

    The `status` field selects which of the three RFC shapes applies:
    - "submitted"        → case_number / case_id / form_name / message / ticket_url are set
    - "validation_error" → errors holds the per-field problems (nothing was submitted)
    - "error"            → error_code / details describe a ServiceNow failure
    """

    status: Literal["submitted", "validation_error", "error"]
    # status == "submitted"
    case_number: str | None = Field(default=None, description="Created case number e.g. HRC0001234")
    case_id: str | None = Field(default=None, description="sys_id of the created record")
    form_name: str | None = Field(default=None, description="Human name of the submitted form")
    message: str | None = Field(default=None, description="User-facing confirmation or error summary")
    ticket_url: str | None = Field(default=None, description="Direct link to the created HR ticket in the ServiceNow portal")
    # status == "validation_error"
    errors: list[FieldError] = Field(default_factory=list, description="Per-field validation errors")
    # status == "error"
    error_code: str | None = Field(default=None, description="ServiceNow error code e.g. SN_500")
    details: str | None = Field(default=None, description="Raw error details from ServiceNow")


# ── Validation guard ──────────────────────────────────────────────────────────

def validate_submission(
    schema: FormSchema, collected_data: dict[str, Any]
) -> tuple[list[FieldError], dict]:
    """Re-validate collected_data against the form schema (server-side guard).

    Returns (errors, normalized). Reuses schema.validate_fields for type coercion, then
    adds missing-required detection. An empty errors list means the submission is valid and
    `normalized` is what should be POSTed.
    """
    normalized, invalid = validate_fields(schema.fields, collected_data)
    field_by_name = {field.name: field for field in schema.fields}

    errors: list[FieldError] = []
    for name in invalid:
        field = field_by_name.get(name)
        label = (field.label or name) if field else name
        type_name = field.type if field else "value"
        errors.append(FieldError(field=name, message=f"{label} must be a valid {type_name}."))

    for field in schema.fields:
        if field.mandatory and field.name not in normalized and field.name not in invalid:
            label = field.label or field.name
            errors.append(FieldError(field=field.name, message=f"{label} is required."))

    return errors, normalized


# ── Response mappers ──────────────────────────────────────────────────────────

_SN_STATUS = re.compile(r"ServiceNow API error:\s*(\d+)")


def _to_success(form_name: str, result: dict, ticket_url: str | None = None) -> SubmitResult:
    return SubmitResult(
        status="submitted",
        case_number=result.get("number") or "",
        case_id=result.get("sys_id") or "",
        form_name=form_name,
        message=f"Your {form_name} has been submitted successfully.",
        ticket_url=ticket_url,
    )


def _to_error(exc: Exception) -> SubmitResult:
    text = str(exc)
    match = _SN_STATUS.search(text)
    return SubmitResult(
        status="error",
        message="ServiceNow returned an error during submission.",
        error_code=f"SN_{match.group(1)}" if match else "SN_ERROR",
        details=text[:500],
    )


# ── Tool ──────────────────────────────────────────────────────────────────────

class HrFormTools:
    def __init__(
        self,
        client,
        schema_cache,
        ticket_url_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.client = client
        self._schema_cache = schema_cache
        self._ticket_url_fn = ticket_url_fn

    @classmethod
    def from_config(
        cls, client, catalog: CatalogConfig, valkey: ValkeyConfig | None = None,
        ticket_url_fn: Callable[[str], str] | None = None,
    ) -> "HrFormTools":
        """Build the tool with a per-form schema cache (in-memory L1 + optional Valkey L2).

        Mirrors PrepareCaseTools.from_config so server wiring stays a single line. The bare
        __init__(client, schema_cache) is kept for tests, which inject a fake cache directly.
        """
        store = ValkeyStore(valkey) if valkey is not None else None
        schema_cache = FormSchemaCache(catalog, l2_store=store)
        return cls(client=client, schema_cache=schema_cache, ticket_url_fn=ticket_url_fn)

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.submit_hr_case)

    def submit_hr_case(
        self, form_id: str, collected_data: dict[str, Any]
    ) -> SubmitResult:
        """Submits an HR case from a prepared form. Call ONLY after prepare_hr_case
        returned `ready_to_submit` and the user confirmed the summary.

        Re-validates collected_data against the form schema (server-side guard); on any
        validation failure returns status `validation_error` without contacting ServiceNow.
        On success POSTs the record producer and returns status `submitted` with the case
        number. ServiceNow failures return status `error`.
        """
        if not form_id or not form_id.strip():
            raise ValueError("form_id is required to submit an HR case")

        schema = self._schema_cache.get(form_id)
        errors, normalized = validate_submission(schema, collected_data)
        if errors:
            logger.info("submit_validation_error", form_id=form_id, error_count=len(errors))
            return SubmitResult(status="validation_error", errors=errors)

        logger.info("submit_hr_case", form_id=form_id, field_count=len(normalized))
        try:
            result = self.client.submit_record_producer(form_id, normalized).get("result", {})
        except Exception as exc:
            logger.error("submit_failed", form_id=form_id, error=str(exc))
            return _to_error(exc)

        sys_id = result.get("sys_id") or ""
        ticket_url = self._ticket_url_fn(sys_id) if self._ticket_url_fn and sys_id else None
        logger.info("submit_hr_case ok", number=result.get("number"), ticket_url=ticket_url)
        return _to_success(schema.name or form_id, result, ticket_url=ticket_url)
