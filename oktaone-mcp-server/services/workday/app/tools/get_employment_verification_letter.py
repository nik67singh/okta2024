from __future__ import annotations

import base64
from datetime import date
from io import BytesIO

import structlog
from fastmcp import FastMCP
from pydantic import BaseModel, Field
from reportlab.lib.colors import black
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.auth.context import resolve_caller
from app.services import WorkdayClient
from app.soap import GetWorkers
from app.tools._errors import ToolErrorResponse, handle_tool_errors

logger = structlog.get_logger(__name__)


# ── Pydantic models ───────────────────────────────────────────────────────

class GetEmploymentVerificationLetterParams(BaseModel):
    """Inputs for `get_employment_verification_letter`.

    The letter is always generated for the authenticated caller — there
    are no parameters the agent needs to pass. The empty model is kept
    explicit so the tool's JSON Schema stays well-formed.
    """

    pass


class EmploymentVerificationFields(BaseModel):
    """Structured employment fields surfaced alongside the rendered PDF."""

    employee_id: str | None = Field(
        default=None,
        description="Workday Employee_ID for the worker.",
        examples=["D27113030"],
    )
    full_name: str | None = Field(
        default=None,
        description="Worker's legal name as returned by Workday.",
        examples=["Abhinav Kumar"],
    )
    job_title: str | None = Field(
        default=None,
        description="Last-held job title (Business_Title preferred, Position_Title fallback).",
        examples=["Senior Software Engineer"],
    )
    hire_date: str | None = Field(
        default=None,
        description="Employment start date (Hire_Date) in YYYY-MM-DD.",
        examples=["2024-10-21"],
    )
    employment_type: str | None = Field(
        default=None,
        description="Position_Worker_Type descriptor (e.g. \"Regular\", \"Fixed Term\").",
        examples=["Regular"],
    )
    time_type: str | None = Field(
        default=None,
        description="Position_Time_Type descriptor (e.g. \"Full time\", \"Part time\").",
        examples=["Full time"],
    )
    location: str | None = Field(
        default=None,
        description="Business_Site descriptor (e.g. \"Poland\", \"San Francisco\").",
        examples=["Poland"],
    )
    company: str | None = Field(
        default=None,
        description="Legal employing entity name from Workday (e.g. \"Okta Poland sp. z o.o.\").",
        examples=["Okta Poland sp. z o.o."],
    )


class GetEmploymentVerificationLetterResponse(BaseModel):
    """Result of `get_employment_verification_letter`."""

    status: str = Field(
        default="success",
        description="Always 'success' — discriminator distinguishing this from a ToolErrorResponse.",
    )
    fields: EmploymentVerificationFields = Field(
        description="The employment fields rendered into the PDF.",
    )
    queried_for_email: str = Field(
        description="Email of the worker the letter was generated for (the authenticated caller).",
        examples=["alice@example.com"],
    )
    pdf_filename: str = Field(
        description="Suggested filename for the generated PDF.",
        examples=["employment_verification_Abhinav_Kumar.pdf"],
    )
    pdf_base64: str = Field(
        description=(
            "Base64-encoded PDF bytes. Decode with standard base64 to get "
            "the binary PDF; do not URL-decode."
        ),
    )


# ── PDF rendering ─────────────────────────────────────────────────────────

def _render_letter_pdf(fields: EmploymentVerificationFields) -> bytes:
    """Render the verification letter PDF, matching the Okta template."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.9 * inch,
        rightMargin=0.9 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title="Employment Verification Letter",
        author="Okta",
    )

    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        textColor=black,
    )
    bold = ParagraphStyle(
        "Bold",
        parent=body,
        fontName="Helvetica-Bold",
    )
    signature = ParagraphStyle(
        "Signature",
        parent=body,
        fontName="Helvetica-Oblique",
        fontSize=18,
        leading=22,
    )

    name = fields.full_name or "Worker"
    today = date.today().strftime("%d/%m/%Y")

    # Header — Okta wordmark on the right using bold text.
    header_left = Paragraph("", body)
    header_right = Paragraph(
        '<font name="Helvetica-Bold" size="28">okta</font>',
        body,
    )
    header_table = Table(
        [[header_left, header_right]],
        colWidths=[3.4 * inch, 3.4 * inch],
    )
    header_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (1, 0), (1, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ])
    )

    flow = [
        header_table,
        Spacer(1, 0.45 * inch),
        Paragraph(f"DATE: {today}", body),
        Spacer(1, 0.18 * inch),
        Paragraph("To Whom It May Concern:", body),
        Spacer(1, 0.18 * inch),
        Paragraph(
            f'<u><b>RE: Verification of Employment for {name}</b></u>',
            bold,
        ),
        Spacer(1, 0.18 * inch),
        Paragraph(
            "Please find the following employment information regarding the last "
            "held position of the above-mentioned individual&#8217;s employment "
            f"with {fields.company or 'Okta'} :",
            body,
        ),
        Spacer(1, 0.22 * inch),
    ]

    def _row(label: str, value: str | None) -> Paragraph:
        v = value if (value and value.strip()) else "—"
        return Paragraph(f"<b>{label}:</b> {v}", body)

    flow.extend([
        _row("Last Held Job Title", fields.job_title),
        Spacer(1, 0.14 * inch),
        _row("Employment Start Date", _format_date(fields.hire_date)),
        Spacer(1, 0.14 * inch),
        _row("Employment Type", fields.employment_type),
        Spacer(1, 0.14 * inch),
        _row("Employment Time Type", fields.time_type),
        Spacer(1, 0.14 * inch),
        _row("Employment Location", fields.location),
        Spacer(1, 0.28 * inch),
        Paragraph(
            "This employment verification is given to the recipient in confidence "
            "and only for the purpose for which it was requested. Please note it is "
            "company policy to only provide the above information to reference "
            "requests.",
            body,
        ),
        Spacer(1, 0.18 * inch),
        Paragraph(
            "Please contact pops@okta.com should you have any questions.",
            body,
        ),
        Spacer(1, 0.22 * inch),
        Paragraph("Kind Regards,", body),
        Spacer(1, 0.18 * inch),
        Paragraph("Jeff Douglass", signature),
        Spacer(1, 0.06 * inch),
        Paragraph("Jeff Douglass", body),
        Paragraph(
            "Vice President, Global People Operations and Service Delivery",
            body,
        ),
    ])

    doc.build(flow)
    return buffer.getvalue()


def _format_date(iso: str | None) -> str | None:
    """Render YYYY-MM-DD as DD/MM/YYYY for the letter; pass through other inputs."""
    if not iso:
        return None
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return d.strftime("%d/%m/%Y")


def _safe_filename_part(name: str) -> str:
    keep = []
    for ch in name:
        if ch.isalnum():
            keep.append(ch)
        elif ch in (" ", "-", "_"):
            keep.append("_")
    return "".join(keep).strip("_") or "Worker"


# ── Tool class ────────────────────────────────────────────────────────────

class GetEmploymentVerificationLetterTool:
    def __init__(self, client: WorkdayClient) -> None:
        self.client = client

    def register(self, mcp: FastMCP) -> None:
        mcp.tool(self.get_employment_verification_letter)

    @handle_tool_errors
    def get_employment_verification_letter(
        self, params: GetEmploymentVerificationLetterParams
    ) -> GetEmploymentVerificationLetterResponse | ToolErrorResponse:
        """Generate an Okta employment-verification letter (PDF) for the caller.

        READ-ONLY. Calls Human_Resources/Get_Workers with Reference,
        Personal_Information, and Employment_Information toggled on,
        extracts the fields needed for the letter (legal name, last-held
        job title, hire date, employment type / time type, location), and
        renders them into the standard Okta verification-letter template.

        WHEN TO USE
            - "Generate my employment verification letter."
            - "I need a proof-of-employment letter."

        AUTHENTICATION
            The worker is always the authenticated caller, derived from
            the inbound Okta JWT. The agent CANNOT generate a letter for
            another user.

        RETURNS
            GetEmploymentVerificationLetterResponse: { fields, queried_for_email,
                pdf_filename, pdf_base64 }
            The PDF is base64-encoded — decode with standard base64 to
            recover the binary PDF bytes.
        """
        employee_id, user_email = resolve_caller(self.client)

        logger.info(
            "get_employment_verification_letter",
            email=user_email,
            employee_id=employee_id,
        )

        op = GetWorkers(employee_id=employee_id)
        result = self.client.execute(op)

        fields = EmploymentVerificationFields(
            employee_id=result.get("employee_id") or employee_id,
            full_name=result.get("full_name"),
            job_title=result.get("job_title"),
            hire_date=result.get("hire_date"),
            employment_type=result.get("employment_type"),
            time_type=result.get("time_type"),
            location=result.get("location"),
            company=result.get("company"),
        )

        pdf_bytes = _render_letter_pdf(fields)
        pdf_b64 = base64.b64encode(pdf_bytes).decode("ascii")
        filename = f"employment_verification_{_safe_filename_part(fields.full_name or employee_id)}.pdf"

        return GetEmploymentVerificationLetterResponse(
            fields=fields,
            queried_for_email=user_email,
            pdf_filename=filename,
            pdf_base64=pdf_b64,
        )
