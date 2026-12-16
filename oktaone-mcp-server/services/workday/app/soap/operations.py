"""Workday SOAP operations.

Each operation is a small class derived from `SoapOperation`. It owns:
  • `service`       — Workday WSDL service name (path segment)
  • `operation`     — operation name, used for the request element tag
  • `soap_action`   — value for the SOAPAction HTTP header
  • `build_body()`  — produces the operation-specific request element
  • `parse_response()` — extracts a small dict from the response element

`WorkdayClient.execute(op)` wraps `build_body()` in an envelope, posts to
the right service URL with `soap_action`, and hands the response back to
`parse_response()`. Adding a new Workday operation = one new subclass.

NOTE on element shapes: the bodies below follow Workday's standard WSDL
conventions for these operations. Element names and version numbers may
need minor tuning to match the team's tenant WSDL — pin them via the
unit tests in `tests/test_soap_operations.py` once verified.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from lxml import etree
from lxml.builder import ElementMaker

from .elements import (
    expense_payee_reference,
    person_reference,
    reference,
    submit_business_process_parameters,
    typed_id,
    worker_reference,
)
from .namespaces import NS_WD, NSMAP, wd

_E = ElementMaker(namespace=NS_WD, nsmap=NSMAP)


# ── Base ──────────────────────────────────────────────────────────────────

class SoapOperation:
    """Base class for a Workday SOAP operation.

    Subclasses set the four class attributes and implement build_body /
    parse_response.
    """

    service: str = ""
    operation: str = ""
    soap_action: str = ""

    def build_body(self, wsdl_version: str) -> etree._Element:
        raise NotImplementedError

    def parse_response(self, response_element: etree._Element) -> dict:
        raise NotImplementedError

    # Helpers for subclasses

    @staticmethod
    def _request_element(tag: str, wsdl_version: str) -> etree._Element:
        el = _E(tag)
        # Workday accepts requests without `wd:version`; in that case the
        # tenant-active WSDL version is used (matches the omit-from-URL
        # behavior in ServerConfig.soap_endpoint).
        if wsdl_version:
            el.set(wd("version"), wsdl_version)
        return el

    @staticmethod
    def _find_first_id(reference_el: etree._Element | None, id_type: str | None = None) -> str | None:
        if reference_el is None:
            return None
        for id_el in reference_el.findall(wd("ID")):
            if id_type is None or id_el.get(wd("type")) == id_type:
                return (id_el.text or "").strip() or None
        return None


# ── Operation: Change_Business_Title ──────────────────────────────────────

class ChangeBusinessTitle(SoapOperation):
    """Human_Resources → Change_Business_Title.

    Body shape verified against the live tenant. Note that the request
    element is `Change_Business_Title_Request` (not the longer
    `..._Business_Process_Request`), and the proposed title is wrapped
    inside `Change_Business_Title_Data` alongside `Event_Effective_Date`.
    """

    service = "Human_Resources"
    operation = "Change_Business_Title"
    soap_action = "Change_Business_Title"

    def __init__(
        self,
        employee_id: str,
        proposed_title: str,
        event_effective_date: date,
        employee_id_type: str = "Employee_ID",
    ):
        if not proposed_title or not proposed_title.strip():
            raise ValueError("proposed_title must not be empty")

        self.employee_id = employee_id
        self.employee_id_type = employee_id_type
        self.proposed_title = proposed_title
        self.event_effective_date = event_effective_date

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element("Change_Business_Title_Request", wsdl_version)
        request.append(submit_business_process_parameters())

        bp_data = _E.Change_Business_Title_Business_Process_Data()
        bp_data.append(worker_reference(self.employee_id, self.employee_id_type))

        cbt_data = _E.Change_Business_Title_Data()
        eff = _E.Event_Effective_Date()
        eff.text = self.event_effective_date.isoformat()
        cbt_data.append(eff)

        title = _E.Proposed_Business_Title()
        title.text = self.proposed_title
        cbt_data.append(title)

        bp_data.append(cbt_data)
        request.append(bp_data)
        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        ref = response_element.find(wd("Business_Title_Change_Event_Reference"))
        return {
            "event_wid": self._find_first_id(ref, "WID"),
            "event_id": self._find_first_id(ref, "Business_Process_Event_ID"),
        }


# ── Operation: Change_Preferred_Name ──────────────────────────────────────

class ChangePreferredName(SoapOperation):
    """Human_Resources → Change_Preferred_Name.

    Replaces the worker's preferred name (first / middle / last). The
    `Country_Reference` controls which name format Workday validates the
    submission against (e.g. some locales require characters / lengths
    different from the default).

    Body shape mirrors the user-provided sample. Note that this operation
    does NOT take an Event_Effective_Date — the change applies immediately.
    """

    service = "Human_Resources"
    operation = "Change_Preferred_Name"
    soap_action = "Change_Preferred_Name"

    def __init__(
        self,
        employee_id: str,
        first_name: str,
        last_name: str,
        country_code: str,
        middle_name: str | None = None,
        employee_id_type: str = "Employee_ID",
    ):
        for name, value in [("first_name", first_name), ("last_name", last_name)]:
            if not value or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if not country_code or len(country_code.strip()) != 2:
            raise ValueError("country_code must be an ISO 3166-1 alpha-2 code")

        self.employee_id = employee_id
        self.employee_id_type = employee_id_type
        self.first_name = first_name.strip()
        self.last_name = last_name.strip()
        self.middle_name = middle_name.strip() if middle_name and middle_name.strip() else None
        self.country_code = country_code.strip().upper()

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element("Change_Preferred_Name_Request", wsdl_version)
        request.append(submit_business_process_parameters())

        data = _E.Change_Preferred_Name_Data()
        data.append(person_reference(self.employee_id, self.employee_id_type))

        name_data = _E.Name_Data()
        first = _E.First_Name()
        first.text = self.first_name
        name_data.append(first)

        if self.middle_name:
            middle = _E.Middle_Name()
            middle.text = self.middle_name
            name_data.append(middle)

        last = _E.Last_Name()
        last.text = self.last_name
        name_data.append(last)

        name_data.append(
            reference("Country_Reference", "ISO_3166-1_Alpha-2_Code", self.country_code)
        )

        data.append(name_data)
        request.append(data)
        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        ref = response_element.find(wd("Change_Preferred_Name_Event_Reference"))
        return {
            "event_wid": self._find_first_id(ref, "WID"),
            "event_id": self._find_first_id(ref, "Business_Process_Event_ID"),
        }


# ── Operation: Change_Home_Contact_Information ────────────────────────────

class ChangeHomeContactInformation(SoapOperation):
    """Human_Resources → Change_Home_Contact_Information.

    Replaces the worker's primary home address. Body shape verified
    against the live tenant.

    Region (state/province) is optional in this operation but required
    by Workday for some countries (US, India, Canada, etc.). When the
    target country requires it, pass `region` as a Country_Region_ID
    (e.g. "USA-CA", "USA-NY", "IND-KA"); otherwise Workday returns a
    validation error.
    """

    service = "Human_Resources"
    operation = "Change_Home_Contact_Information"
    soap_action = "Change_Home_Contact_Information"

    def __init__(
        self,
        employee_id: str,
        country_code: str,
        address_line_1: str,
        municipality: str,
        postal_code: str,
        event_effective_date: date,
        region: str | None = None,
        employee_id_type: str = "Employee_ID",
    ):
        if not country_code or len(country_code.strip()) != 2:
            raise ValueError("country_code must be an ISO 3166-1 alpha-2 code")
        for name, value in [
            ("address_line_1", address_line_1),
            ("municipality", municipality),
            ("postal_code", postal_code),
        ]:
            if not value or not value.strip():
                raise ValueError(f"{name} must not be empty")

        self.employee_id = employee_id
        self.employee_id_type = employee_id_type
        self.country_code = country_code.strip().upper()
        self.address_line_1 = address_line_1
        self.municipality = municipality
        self.postal_code = postal_code
        self.region = region.strip() if region else None
        self.event_effective_date = event_effective_date

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element(
            "Change_Home_Contact_Information_Request", wsdl_version
        )

        data = _E.Change_Home_Contact_Information_Data()
        data.append(person_reference(self.employee_id, self.employee_id_type))

        eff = _E.Event_Effective_Date()
        eff.text = self.event_effective_date.isoformat()
        data.append(eff)

        contact_info = _E.Person_Contact_Information_Data()
        addr_info = _E.Person_Address_Information_Data()
        addr_wrapper = _E.Address_Information_Data()

        # Address_Data with Formatted_Address + Default_Address attributes
        address_data = _E.Address_Data()
        address_data.set(wd("Formatted_Address"), "false")
        address_data.set(wd("Default_Address"), "true")
        address_data.append(
            reference("Country_Reference", "ISO_3166-1_Alpha-2_Code", self.country_code)
        )

        line1 = _E.Address_Line_Data(self.address_line_1)
        line1.set(wd("Type"), "ADDRESS_LINE_1")  # capital T — Workday convention for this attr
        address_data.append(line1)

        muni = _E.Municipality()
        muni.text = self.municipality
        address_data.append(muni)

        if self.region:
            address_data.append(
                reference("Country_Region_Reference", "Country_Region_ID", self.region)
            )

        postal = _E.Postal_Code()
        postal.text = self.postal_code
        address_data.append(postal)

        addr_wrapper.append(address_data)

        # Usage_Data with Public attribute, Type_Data with Primary attribute
        usage_data = _E.Usage_Data()
        usage_data.set(wd("Public"), "false")
        type_data = _E.Type_Data()
        type_data.set(wd("Primary"), "true")
        type_ref = _E.Type_Reference()
        type_ref.append(typed_id("Communication_Usage_Type_ID", "Home"))
        type_data.append(type_ref)
        usage_data.append(type_data)
        addr_wrapper.append(usage_data)

        addr_info.append(addr_wrapper)
        contact_info.append(addr_info)
        data.append(contact_info)

        request.append(data)
        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        ref = response_element.find(wd("Change_Home_Contact_Information_Event_Reference"))
        return {
            "event_wid": self._find_first_id(ref, "WID"),
            "event_id": self._find_first_id(ref, "Business_Process_Event_ID"),
        }


# ── Shared data class for time-off entries ───────────────────────────────

@dataclass
class TimeOffEntry:
    """One day's time-off entry — used by PutTimeOff."""

    date: date
    type_wid: str
    daily_quantity: float
    reason_wid: str | None = None


# ── Operation: Enter_Time_Off ────────────────────────────────────────────

class EnterTimeOff(SoapOperation):
    """Absence_Management → Enter_Time_Off.

    Body shape mirrors the verified Postman sample:
      Enter_Time_Off_Request > Enter_Time_Off_Data > Enter_Time_Off_Entry_Data
    Each entry has Date, Requested (hours), Time_Off_Reference (WID), and
    optional Comment + Time_Off_Reason_Reference.
    """

    service = "Absence_Management"
    operation = "Enter_Time_Off"
    soap_action = "Enter_Time_Off"

    def __init__(
        self,
        employee_id: str,
        entries: list[TimeOffEntry],
        comment: str | None = None,
        employee_id_type: str = "Employee_ID",
    ):
        if not entries:
            raise ValueError("entries must not be empty")

        self.employee_id = employee_id
        self.employee_id_type = employee_id_type
        self.entries = entries
        self.comment = comment

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element("Enter_Time_Off_Request", wsdl_version)
        request.append(submit_business_process_parameters())

        data = _E.Enter_Time_Off_Data()
        data.append(worker_reference(self.employee_id, self.employee_id_type))

        for entry in self.entries:
            entry_el = _E.Enter_Time_Off_Entry_Data()

            date_el = _E.Date()
            date_el.text = entry.date.isoformat()
            entry_el.append(date_el)

            req = _E.Requested()
            req.text = str(entry.daily_quantity)
            entry_el.append(req)

            type_ref = _E.Time_Off_Reference()
            type_ref.append(typed_id("WID", entry.type_wid))
            entry_el.append(type_ref)

            if entry.reason_wid:
                reason_ref = _E.Time_Off_Reason_Reference()
                reason_ref.append(typed_id("WID", entry.reason_wid))
                entry_el.append(reason_ref)

            if self.comment:
                comment_el = _E.Comment()
                comment_el.text = self.comment
                entry_el.append(comment_el)

            data.append(entry_el)

        request.append(data)
        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        # Try Enter_Time_Off_Event_Reference first, fall back to any reference.
        for tag in ("Enter_Time_Off_Event_Reference", "Time_Off_Event_Reference"):
            ref = response_element.find(wd(tag))
            if ref is not None:
                return {
                    "event_wid": self._find_first_id(ref, "WID"),
                    "event_id": self._find_first_id(ref, "Time_Off_Event_ID"),
                }
        return {"event_wid": None, "event_id": None}


# ── Operation: Get_Expense_Reports ────────────────────────────────────────

class GetExpenseReports(SoapOperation):
    """Resource_Management → Get_Expense_Reports.

    Read-only lookup for an employee's expense reports filed within a
    date range. Lives on the `Resource_Management` WSDL service.

    Body shape mirrors the user-provided sample. Request uses
    `Expense_Payee_Reference` (not Worker / Employee), wraps the date
    range in `Request_Criteria`, and asks for full report data via
    `Response_Group`.
    """

    service = "Resource_Management"
    operation = "Get_Expense_Reports"
    soap_action = "Get_Expense_Reports"

    def __init__(
        self,
        employee_id: str,
        from_date: date,
        to_date: date,
        employee_id_type: str = "Employee_ID",
    ):
        if not employee_id or not str(employee_id).strip():
            raise ValueError("employee_id must not be empty")
        if from_date > to_date:
            raise ValueError("from_date must not be after to_date")

        self.employee_id = employee_id
        self.employee_id_type = employee_id_type
        self.from_date = from_date
        self.to_date = to_date

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element(
            "Get_Expense_Reports_Request", wsdl_version
        )

        criteria = _E.Request_Criteria()
        criteria.append(
            expense_payee_reference(self.employee_id, self.employee_id_type)
        )
        from_el = _E.Expense_Report_From_Date()
        from_el.text = self.from_date.isoformat()
        criteria.append(from_el)
        to_el = _E.Expense_Report_To_Date()
        to_el.text = self.to_date.isoformat()
        criteria.append(to_el)
        request.append(criteria)

        response_group = _E.Response_Group()
        include_data = _E.Include_Expense_Report_Data()
        include_data.text = "true"
        response_group.append(include_data)
        request.append(response_group)

        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        reports: list[dict] = []

        response_data = response_element.find(wd("Response_Data"))
        if response_data is None:
            return {
                "from_date": self.from_date.isoformat(),
                "to_date": self.to_date.isoformat(),
                "expense_reports": reports,
            }

        for entry in response_data.iter(wd("Expense_Report_Data")):
            reports.append({
                "report_number": (
                    entry.findtext(wd("Expense_Report_Number")) or ""
                ).strip() or None,
                "memo": (entry.findtext(wd("Memo")) or "").strip() or None,
                "report_date": (
                    entry.findtext(wd("Expense_Report_Date")) or ""
                ).strip() or None,
                "amount": (
                    entry.findtext(wd("Expense_Report_Total_Reimbursement_Amount"))
                    or ""
                ).strip() or None,
                "status": (
                    entry.findtext(wd("Expense_Report_Status")) or ""
                ).strip() or None,
            })

        return {
            "from_date": self.from_date.isoformat(),
            "to_date": self.to_date.isoformat(),
            "expense_reports": reports,
        }


# ── Shared helpers ────────────────────────────────────────────────────────

def _text_or_none(parent: etree._Element, local_name: str) -> str | None:
    raw = parent.findtext(wd(local_name))
    if raw is None:
        return None
    stripped = raw.strip()
    return stripped or None


def _ref_descriptor(ref_el: etree._Element | None) -> str | None:
    """Return the wd:Descriptor attribute from a reference element,
    falling back to the first non-WID typed ID text."""
    if ref_el is None:
        return None
    descriptor = (ref_el.get(wd("Descriptor")) or "").strip()
    if descriptor:
        return descriptor
    # Skip WID — it's a GUID, not a human-readable value. Return the first
    # typed ID that has a meaningful name (e.g. Employee_Type_ID, Location_ID).
    for id_el in ref_el.findall(wd("ID")):
        if (id_el.get(wd("type")) or "").upper() == "WID":
            continue
        text = (id_el.text or "").strip()
        if text:
            return text
    return None


# ── Operation: Get_Workers ────────────────────────────────────────────────

class GetWorkers(SoapOperation):
    """Human_Resources → Get_Workers.

    Read-only. Pulls the fields needed for the employment-verification
    letter: legal name, hire date, business title, employment/time type,
    and business site location.
    """

    service = "Human_Resources"
    operation = "Get_Workers"
    soap_action = "Get_Workers"

    def __init__(self, employee_id: str, employee_id_type: str = "Employee_ID"):
        if not employee_id or not employee_id.strip():
            raise ValueError("employee_id must not be empty")
        self.employee_id = employee_id
        self.employee_id_type = employee_id_type

    def build_body(self, wsdl_version: str) -> etree._Element:
        request = self._request_element("Get_Workers_Request", wsdl_version)

        request_refs = _E.Request_References()
        request_refs.append(worker_reference(self.employee_id, self.employee_id_type))
        request.append(request_refs)

        response_group = _E.Response_Group()
        for tag in (
            "Include_Reference",
            "Include_Personal_Information",
            "Include_Employment_Information",
        ):
            el = _E(tag)
            el.text = "true"
            response_group.append(el)
        request.append(response_group)

        return request

    def parse_response(self, response_element: etree._Element) -> dict:
        response_data = response_element.find(wd("Response_Data"))
        worker = response_data.find(wd("Worker")) if response_data is not None else None
        if worker is None:
            return {}

        worker_data = worker.find(wd("Worker_Data"))
        if worker_data is None:
            return {}

        worker_id = _text_or_none(worker_data, "Worker_ID")

        # Legal name
        full_name: str | None = None
        personal_data = worker_data.find(wd("Personal_Data"))
        if personal_data is not None:
            name_data = personal_data.find(wd("Name_Data"))
            if name_data is not None:
                legal = name_data.find(wd("Legal_Name_Data"))
                if legal is not None:
                    detail = legal.find(wd("Name_Detail_Data"))
                    if detail is not None:
                        formatted = _text_or_none(detail, "Formatted_Name")
                        if not formatted:
                            first = _text_or_none(detail, "First_Name") or ""
                            last = _text_or_none(detail, "Last_Name") or ""
                            formatted = " ".join(p for p in (first, last) if p) or None
                        full_name = formatted

        # Employment
        hire_date = position_title = business_title = None
        employment_type = time_type = location = company = None

        employment_data = worker_data.find(wd("Employment_Data"))
        if employment_data is not None:
            worker_status = employment_data.find(wd("Worker_Status_Data"))
            if worker_status is not None:
                hire_date = _text_or_none(worker_status, "Hire_Date")

            for job in employment_data.findall(wd("Worker_Job_Data")):
                primary = (job.get(wd("Primary_Job")) or "").strip().lower()
                pos_data = job.find(wd("Position_Data"))
                if pos_data is None:
                    continue
                if position_title is None or primary in ("1", "true"):
                    position_title = _text_or_none(pos_data, "Position_Title")
                    business_title = _text_or_none(pos_data, "Business_Title")
                    # Real element name is Worker_Type_Reference (not Position_Worker_Type_Reference)
                    employment_type = _ref_descriptor(
                        pos_data.find(wd("Worker_Type_Reference"))
                    )
                    time_type = _ref_descriptor(
                        pos_data.find(wd("Position_Time_Type_Reference"))
                    )
                    # Location is nested: Business_Site_Summary_Data > Location_Reference
                    site_summary = pos_data.find(wd("Business_Site_Summary_Data"))
                    location = _ref_descriptor(
                        site_summary.find(wd("Location_Reference"))
                        if site_summary is not None else None
                    )
                    # Legal employing entity: Position_Organizations_Data >
                    # Position_Organization_Data (type=Company) > Organization_Data > Organization_Name
                    orgs_data = pos_data.find(wd("Position_Organizations_Data"))
                    if orgs_data is not None:
                        for org in orgs_data.findall(wd("Position_Organization_Data")):
                            org_type_ref = org.find(wd("Organization_Type_Reference"))
                            type_id = (
                                self._find_first_id(org_type_ref, "Organization_Type_ID")
                                or self._find_first_id(org_type_ref, None)
                            )
                            if type_id and type_id.lower() in ("company", "legal_entity", "legal entity"):
                                org_data = org.find(wd("Organization_Data"))
                                if org_data is not None:
                                    company = _text_or_none(org_data, "Organization_Name")
                                    break
                    if primary in ("1", "true"):
                        break

        def _clean(val: str | None) -> str | None:
            return val.replace("_", " ") if val else val

        return {
            "employee_id": worker_id,
            "full_name": full_name,
            "job_title": business_title or position_title,
            "hire_date": hire_date,
            "employment_type": _clean(employment_type),
            "time_type": _clean(time_type),
            "location": _clean(location),
            "company": company,
        }
