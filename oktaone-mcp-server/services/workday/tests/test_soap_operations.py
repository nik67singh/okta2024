"""Pin the XML shape produced by each SoapOperation.

If a Workday WSDL upgrade or tenant-specific tuning changes the body
shape, these tests must be updated intentionally — that's the point.
"""

from datetime import date

from lxml import etree

from app.soap import (
    ChangeBusinessTitle,
    ChangeHomeContactInformation,
    ChangePreferredName,
    EnterTimeOff,
    GetExpenseReports,
    GetWorkers,
    TimeOffEntry,
    build_envelope,
    unwrap_body,
)
from app.soap.namespaces import NS_ENV, NS_WD, wd


def _build_body_str(op, wsdl_version: str = "v44.0") -> str:
    body = op.build_body(wsdl_version)
    return etree.tostring(body, pretty_print=True).decode()


# ── Change_Business_Title ─────────────────────────────────────────────────
# Body shape verified against the live tenant.

def test_change_business_title_xml_shape():
    op = ChangeBusinessTitle(
        employee_id="21001",
        proposed_title="Senior Software Engineer",
        event_effective_date=date(2026, 7, 1),
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    # Request element name (NOT _Business_Process_Request)
    assert "<wd:Change_Business_Title_Request" in xml
    assert 'version="v46.1"' in xml

    # Worker reference
    assert 'type="Employee_ID">21001' in xml

    # Inner data wrapper
    assert "<wd:Change_Business_Title_Data>" in xml
    assert "<wd:Event_Effective_Date>2026-07-01</wd:Event_Effective_Date>" in xml
    assert "<wd:Proposed_Business_Title>Senior Software Engineer</wd:Proposed_Business_Title>" in xml

    # Submit-style BP parameters
    assert "<wd:Auto_Complete>false</wd:Auto_Complete>" in xml
    assert "<wd:Run_Now>true</wd:Run_Now>" in xml

    # Position_Reference is intentionally NOT present in the verified shape
    assert "Position_Reference" not in xml


def test_change_business_title_structure_matches_postman_sample():
    """The proposed title must be inside <Change_Business_Title_Data>, not at the BP-data level."""
    op = ChangeBusinessTitle(
        employee_id="21001",
        proposed_title="Staff Engineer",
        event_effective_date=date(2026, 7, 1),
    )
    body = op.build_body("v46.1")
    bp_data = body.find(wd("Change_Business_Title_Business_Process_Data"))
    assert bp_data is not None
    cbt_data = bp_data.find(wd("Change_Business_Title_Data"))
    assert cbt_data is not None
    assert cbt_data.find(wd("Event_Effective_Date")).text == "2026-07-01"
    assert cbt_data.find(wd("Proposed_Business_Title")).text == "Staff Engineer"


def test_change_business_title_validates_proposed_title():
    import pytest
    with pytest.raises(ValueError, match="proposed_title must not be empty"):
        ChangeBusinessTitle(
            employee_id="21001",
            proposed_title="   ",
            event_effective_date=date(2026, 7, 1),
        )


def test_change_business_title_parses_response():
    op = ChangeBusinessTitle(
        employee_id="21001",
        proposed_title="Staff Engineer",
        event_effective_date=date(2026, 7, 1),
    )
    # Real shape captured from the live tenant: the wrapper is
    # <Business_Title_Change_Event_Reference> (not <Event_Reference>) and
    # only <ID type="WID"> is returned — no Business_Process_Event_ID.
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Change_Business_Title_Response wd:version="v46.1">
          <wd:Business_Title_Change_Event_Reference>
            <wd:ID wd:type="WID">event-wid-456</wd:ID>
          </wd:Business_Title_Change_Event_Reference>
        </wd:Change_Business_Title_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"event_wid": "event-wid-456", "event_id": None}


# ── Change_Preferred_Name ─────────────────────────────────────────────────
# Body shape mirrors the user-provided sample.

def test_change_preferred_name_xml_shape():
    op = ChangePreferredName(
        employee_id="D27113030",
        first_name="Vanihba",
        last_name="Ramuk",
        country_code="PL",
        middle_name="Anne",
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    assert "<wd:Change_Preferred_Name_Request" in xml
    assert 'version="v46.1"' in xml

    # Submit-style BP parameters
    assert "<wd:Auto_Complete>false</wd:Auto_Complete>" in xml
    assert "<wd:Run_Now>true</wd:Run_Now>" in xml

    # Person reference (Employee_ID)
    assert "<wd:Person_Reference>" in xml
    assert 'type="Employee_ID">D27113030' in xml

    # Name data
    assert "<wd:First_Name>Vanihba</wd:First_Name>" in xml
    assert "<wd:Middle_Name>Anne</wd:Middle_Name>" in xml
    assert "<wd:Last_Name>Ramuk</wd:Last_Name>" in xml
    assert 'type="ISO_3166-1_Alpha-2_Code">PL' in xml

    # No effective date for this op
    assert "Event_Effective_Date" not in xml


def test_change_preferred_name_omits_middle_when_unset():
    op = ChangePreferredName(
        employee_id="D27113030",
        first_name="Alice",
        last_name="Smith",
        country_code="US",
    )
    xml = _build_body_str(op, wsdl_version="v46.1")
    assert "Middle_Name" not in xml


def test_change_preferred_name_uppercases_country_code():
    op = ChangePreferredName(
        employee_id="D27113030",
        first_name="Alice",
        last_name="Smith",
        country_code="us",
    )
    assert op.country_code == "US"


def test_change_preferred_name_validates_empty_first_name():
    import pytest
    with pytest.raises(ValueError, match="first_name must not be empty"):
        ChangePreferredName(
            employee_id="D27113030",
            first_name="   ",
            last_name="Smith",
            country_code="US",
        )


def test_change_preferred_name_parses_response():
    op = ChangePreferredName(
        employee_id="D27113030",
        first_name="Alice",
        last_name="Smith",
        country_code="US",
    )
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Change_Preferred_Name_Response wd:version="v46.1">
          <wd:Change_Preferred_Name_Event_Reference>
            <wd:ID wd:type="WID">event-wid-789</wd:ID>
          </wd:Change_Preferred_Name_Event_Reference>
        </wd:Change_Preferred_Name_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"event_wid": "event-wid-789", "event_id": None}


# ── Change_Home_Contact_Information ───────────────────────────────────────
# Body shape verified against the live tenant.

def test_change_home_contact_information_xml_shape():
    op = ChangeHomeContactInformation(
        employee_id="21001",
        country_code="PL",
        address_line_1="ul. Marszalkowska 1",
        municipality="Warsaw",
        postal_code="00-001",
        event_effective_date=date(2026, 6, 1),
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    assert "<wd:Change_Home_Contact_Information_Request" in xml
    assert 'version="v46.1"' in xml

    # Person reference (Employee_ID)
    assert "<wd:Person_Reference>" in xml
    assert 'type="Employee_ID">21001' in xml

    # Event effective date
    assert "<wd:Event_Effective_Date>2026-06-01</wd:Event_Effective_Date>" in xml

    # Address payload
    assert 'type="ISO_3166-1_Alpha-2_Code">PL' in xml
    assert "<wd:Municipality>Warsaw</wd:Municipality>" in xml
    assert "<wd:Postal_Code>00-001</wd:Postal_Code>" in xml
    assert 'Type="ADDRESS_LINE_1">ul. Marszalkowska 1' in xml

    # Communication usage marks Home / Default / Primary
    assert 'Default_Address="true"' in xml
    assert 'Formatted_Address="false"' in xml
    assert 'Primary="true"' in xml
    assert 'Public="false"' in xml
    assert 'type="Communication_Usage_Type_ID">Home' in xml


def test_change_home_contact_information_uppercases_country_code():
    op = ChangeHomeContactInformation(
        employee_id="21001",
        country_code="us",
        address_line_1="1 Main St",
        municipality="San Francisco",
        postal_code="94105",
        event_effective_date=date(2026, 6, 1),
    )
    xml = _build_body_str(op)
    assert 'type="ISO_3166-1_Alpha-2_Code">US' in xml


def test_change_home_contact_information_validates_country_code():
    import pytest
    with pytest.raises(ValueError, match="ISO 3166-1 alpha-2"):
        ChangeHomeContactInformation(
            employee_id="21001",
            country_code="USA",  # 3 chars — wrong
            address_line_1="x",
            municipality="x",
            postal_code="x",
            event_effective_date=date(2026, 6, 1),
        )


def test_change_home_contact_information_validates_address_line_1():
    import pytest
    with pytest.raises(ValueError, match="address_line_1 must not be empty"):
        ChangeHomeContactInformation(
            employee_id="21001",
            country_code="US",
            address_line_1="   ",
            municipality="x",
            postal_code="x",
            event_effective_date=date(2026, 6, 1),
        )


def test_change_home_contact_information_parses_response():
    op = ChangeHomeContactInformation(
        employee_id="21001",
        country_code="US",
        address_line_1="1 Main St",
        municipality="San Francisco",
        postal_code="94105",
        event_effective_date=date(2026, 6, 1),
    )
    # Real shape captured from the live tenant: wrapper is
    # <Change_Home_Contact_Information_Event_Reference> (not <Event_Reference>)
    # and only <ID type="WID"> is returned.
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Change_Home_Contact_Information_Response wd:version="v46.1">
          <wd:Change_Home_Contact_Information_Event_Reference>
            <wd:ID wd:type="WID">addr-wid-001</wd:ID>
          </wd:Change_Home_Contact_Information_Event_Reference>
        </wd:Change_Home_Contact_Information_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"event_wid": "addr-wid-001", "event_id": None}


# ── Envelope ──────────────────────────────────────────────────────────────

def test_envelope_wraps_body():
    op = ChangeBusinessTitle(
        employee_id="21001",
        proposed_title="Staff Engineer",
        event_effective_date=date(2026, 7, 1),
    )
    body = op.build_body("v46.1")
    envelope_bytes = build_envelope(body)
    parsed = etree.fromstring(envelope_bytes)
    assert parsed.tag == f"{{{NS_ENV}}}Envelope"
    body_el = parsed.find(f"{{{NS_ENV}}}Body")
    assert body_el is not None
    assert body_el[0].tag == f"{{{NS_WD}}}Change_Business_Title_Request"


def test_unwrap_body_raises_on_fault():
    import pytest

    from app.soap import WorkdayFault

    fault_xml = b"""<?xml version="1.0"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/">
      <env:Body>
        <env:Fault>
          <faultcode>SOAP-ENV:Client</faultcode>
          <faultstring>Invalid worker reference</faultstring>
        </env:Fault>
      </env:Body>
    </env:Envelope>"""
    with pytest.raises(WorkdayFault) as exc:
        unwrap_body(fault_xml)
    assert "Invalid worker reference" in str(exc.value)


# ── EnterTimeOff (Enter_Time_Off) ────────────────────────────────────────
# Body shape verified against the working Postman sample.

def _make_entry(d: date, type_wid: str = "type-wid-1", qty: float = 8.0) -> TimeOffEntry:
    return TimeOffEntry(date=d, type_wid=type_wid, daily_quantity=qty)


def test_enter_time_off_xml_shape_single_entry():
    op = EnterTimeOff(
        employee_id="21001",
        entries=[_make_entry(date(2026, 7, 1))],
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    assert "<wd:Enter_Time_Off_Request" in xml
    assert 'version="v46.1"' in xml

    # Worker reference
    assert "<wd:Worker_Reference>" in xml
    assert 'type="Employee_ID">21001' in xml

    # BP parameters
    assert "<wd:Auto_Complete>false</wd:Auto_Complete>" in xml
    assert "<wd:Run_Now>true</wd:Run_Now>" in xml

    # Entry payload — new element names
    assert "<wd:Enter_Time_Off_Data>" in xml
    assert "<wd:Enter_Time_Off_Entry_Data>" in xml
    assert "<wd:Date>2026-07-01</wd:Date>" in xml
    assert "<wd:Time_Off_Reference>" in xml
    assert 'type="WID">type-wid-1' in xml
    assert "<wd:Requested>8.0</wd:Requested>" in xml

    # No reason element when reason_wid is None
    assert "Time_Off_Reason_Reference" not in xml
    # Old element names must NOT appear
    assert "Put_Time_Off_Request" not in xml
    assert "Time_Off_Type_Reference" not in xml
    assert "Daily_Quantity" not in xml


def test_enter_time_off_xml_shape_with_reason_and_comment():
    op = EnterTimeOff(
        employee_id="21001",
        entries=[TimeOffEntry(date=date(2026, 7, 2), type_wid="type-wid-2", daily_quantity=4.0, reason_wid="reason-wid-1")],
        comment="Bereavement leave",
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    assert "<wd:Time_Off_Reason_Reference>" in xml
    assert 'type="WID">reason-wid-1' in xml
    assert "<wd:Requested>4.0</wd:Requested>" in xml
    # Comment lives inside the entry (not in BP params)
    assert "<wd:Comment>Bereavement leave</wd:Comment>" in xml
    assert "<wd:Enter_Time_Off_Entry_Data>" in xml


def test_enter_time_off_xml_shape_multiple_entries():
    entries = [_make_entry(date(2026, 7, d)) for d in (1, 2, 3)]
    op = EnterTimeOff(employee_id="21001", entries=entries)
    xml = _build_body_str(op)
    assert xml.count("<wd:Enter_Time_Off_Entry_Data>") == 3
    assert "<wd:Date>2026-07-01</wd:Date>" in xml
    assert "<wd:Date>2026-07-02</wd:Date>" in xml
    assert "<wd:Date>2026-07-03</wd:Date>" in xml


def test_enter_time_off_targets_absence_management_service():
    op = EnterTimeOff(employee_id="21001", entries=[_make_entry(date(2026, 7, 1))])
    assert op.service == "Absence_Management"
    assert op.operation == "Enter_Time_Off"
    assert op.soap_action == "Enter_Time_Off"


def test_enter_time_off_raises_on_empty_entries():
    import pytest
    with pytest.raises(ValueError, match="entries must not be empty"):
        EnterTimeOff(employee_id="21001", entries=[])


def test_enter_time_off_parses_response():
    op = EnterTimeOff(employee_id="21001", entries=[_make_entry(date(2026, 7, 1))])
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Enter_Time_Off_Response wd:version="v46.1">
          <wd:Enter_Time_Off_Event_Reference>
            <wd:ID wd:type="WID">toff-wid-999</wd:ID>
            <wd:ID wd:type="Time_Off_Event_ID">EVT-001</wd:ID>
          </wd:Enter_Time_Off_Event_Reference>
        </wd:Enter_Time_Off_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"event_wid": "toff-wid-999", "event_id": "EVT-001"}


def test_enter_time_off_parses_response_missing_reference():
    op = EnterTimeOff(employee_id="21001", entries=[_make_entry(date(2026, 7, 1))])
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Enter_Time_Off_Response wd:version="v46.1"/>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"event_wid": None, "event_id": None}


# ── Get_Expense_Reports ───────────────────────────────────────────────────
# Body shape mirrors the user-provided sample.

def test_get_expense_reports_xml_shape():
    op = GetExpenseReports(
        employee_id="D27113030",
        from_date=date(2026, 3, 1),
        to_date=date(2026, 6, 1),
    )
    xml = _build_body_str(op, wsdl_version="v46.1")

    assert "<wd:Get_Expense_Reports_Request" in xml
    assert 'version="v46.1"' in xml
    assert "<wd:Expense_Payee_Reference>" in xml
    assert 'type="Employee_ID">D27113030' in xml
    assert "<wd:Request_Criteria>" in xml
    assert "<wd:Expense_Report_From_Date>2026-03-01</wd:Expense_Report_From_Date>" in xml
    assert "<wd:Expense_Report_To_Date>2026-06-01</wd:Expense_Report_To_Date>" in xml
    assert "<wd:Include_Expense_Report_Data>true</wd:Include_Expense_Report_Data>" in xml
    assert "Auto_Complete" not in xml


def test_get_expense_reports_targets_resource_management_service():
    op = GetExpenseReports(
        employee_id="D27113030",
        from_date=date(2026, 3, 1),
        to_date=date(2026, 6, 1),
    )
    assert op.service == "Resource_Management"
    assert op.operation == "Get_Expense_Reports"
    assert op.soap_action == "Get_Expense_Reports"


def test_get_expense_reports_validates_employee_id():
    import pytest
    with pytest.raises(ValueError, match="employee_id must not be empty"):
        GetExpenseReports(employee_id="   ", from_date=date(2026, 3, 1), to_date=date(2026, 6, 1))


def test_get_expense_reports_validates_date_range():
    import pytest
    with pytest.raises(ValueError, match="from_date must not be after to_date"):
        GetExpenseReports(employee_id="D27113030", from_date=date(2026, 6, 1), to_date=date(2026, 3, 1))


def test_get_expense_reports_parses_response():
    op = GetExpenseReports(
        employee_id="D27113030",
        from_date=date(2026, 3, 1),
        to_date=date(2026, 6, 1),
    )
    response_xml = b"""<?xml version='1.0' encoding='UTF-8'?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/">
      <env:Body>
        <wd:Get_Expense_Reports_Response xmlns:wd="urn:com.workday/bsvc" wd:version="v46.1">
          <wd:Response_Data>
            <wd:Expense_Report>
              <wd:Expense_Report_Data>
                <wd:Expense_Report_Number>EX-00548598</wd:Expense_Report_Number>
                <wd:Expense_Report_Date>2026-03-23</wd:Expense_Report_Date>
                <wd:Expense_Report_Status>In Progress</wd:Expense_Report_Status>
                <wd:Expense_Report_Total_Reimbursement_Amount>736.77</wd:Expense_Report_Total_Reimbursement_Amount>
                <wd:Memo>Polish DREAMIN Event 26</wd:Memo>
              </wd:Expense_Report_Data>
            </wd:Expense_Report>
            <wd:Expense_Report>
              <wd:Expense_Report_Data>
                <wd:Expense_Report_Number>EX-00548606</wd:Expense_Report_Number>
                <wd:Expense_Report_Date>2026-03-23</wd:Expense_Report_Date>
                <wd:Expense_Report_Status>Approved</wd:Expense_Report_Status>
                <wd:Expense_Report_Total_Reimbursement_Amount>711.18</wd:Expense_Report_Total_Reimbursement_Amount>
                <wd:Memo>Hotel Expense</wd:Memo>
              </wd:Expense_Report_Data>
            </wd:Expense_Report>
          </wd:Response_Data>
        </wd:Get_Expense_Reports_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)

    assert parsed["from_date"] == "2026-03-01"
    assert parsed["to_date"] == "2026-06-01"
    assert len(parsed["expense_reports"]) == 2

    first = parsed["expense_reports"][0]
    assert first["report_number"] == "EX-00548598"
    assert first["memo"] == "Polish DREAMIN Event 26"
    assert first["report_date"] == "2026-03-23"
    assert first["amount"] == "736.77"
    assert first["status"] == "In Progress"

    second = parsed["expense_reports"][1]
    assert second["report_number"] == "EX-00548606"
    assert second["status"] == "Approved"
    assert second["amount"] == "711.18"


def test_get_expense_reports_parses_empty_response():
    op = GetExpenseReports(
        employee_id="D27113030",
        from_date=date(2026, 3, 1),
        to_date=date(2026, 6, 1),
    )
    response_xml = b"""<?xml version='1.0' encoding='UTF-8'?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/">
      <env:Body>
        <wd:Get_Expense_Reports_Response xmlns:wd="urn:com.workday/bsvc" wd:version="v46.1">
        </wd:Get_Expense_Reports_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed == {"from_date": "2026-03-01", "to_date": "2026-06-01", "expense_reports": []}


# ── Get_Workers ───────────────────────────────────────────────────────────

def test_get_workers_parses_company_from_position_organizations():
    op = GetWorkers(employee_id="E100234")
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Get_Workers_Response wd:version="v44.0">
          <wd:Response_Data>
            <wd:Worker>
              <wd:Worker_Data>
                <wd:Worker_ID>E100234</wd:Worker_ID>
                <wd:Employment_Data>
                  <wd:Worker_Status_Data>
                    <wd:Hire_Date>2022-03-15</wd:Hire_Date>
                  </wd:Worker_Status_Data>
                  <wd:Worker_Job_Data wd:Primary_Job="1">
                    <wd:Position_Data>
                      <wd:Business_Title>Software Engineer</wd:Business_Title>
                      <wd:Position_Organizations_Data>
                        <wd:Position_Organization_Data>
                          <wd:Organization_Type_Reference>
                            <wd:ID wd:type="Organization_Type_ID">Company</wd:ID>
                          </wd:Organization_Type_Reference>
                          <wd:Organization_Data>
                            <wd:Organization_Name>Okta Poland sp. z o.o.</wd:Organization_Name>
                          </wd:Organization_Data>
                        </wd:Position_Organization_Data>
                        <wd:Position_Organization_Data>
                          <wd:Organization_Type_Reference>
                            <wd:ID wd:type="Organization_Type_ID">Cost_Center</wd:ID>
                          </wd:Organization_Type_Reference>
                          <wd:Organization_Data>
                            <wd:Organization_Name>Engineering</wd:Organization_Name>
                          </wd:Organization_Data>
                        </wd:Position_Organization_Data>
                      </wd:Position_Organizations_Data>
                    </wd:Position_Data>
                  </wd:Worker_Job_Data>
                </wd:Employment_Data>
              </wd:Worker_Data>
            </wd:Worker>
          </wd:Response_Data>
        </wd:Get_Workers_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed["company"] == "Okta Poland sp. z o.o."
    assert parsed["job_title"] == "Software Engineer"
    assert parsed["hire_date"] == "2022-03-15"


def test_get_workers_company_none_when_no_company_org():
    op = GetWorkers(employee_id="E100234")
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Get_Workers_Response wd:version="v44.0">
          <wd:Response_Data>
            <wd:Worker>
              <wd:Worker_Data>
                <wd:Worker_ID>E100234</wd:Worker_ID>
                <wd:Employment_Data>
                  <wd:Worker_Job_Data wd:Primary_Job="1">
                    <wd:Position_Data>
                      <wd:Business_Title>Software Engineer</wd:Business_Title>
                    </wd:Position_Data>
                  </wd:Worker_Job_Data>
                </wd:Employment_Data>
              </wd:Worker_Data>
            </wd:Worker>
          </wd:Response_Data>
        </wd:Get_Workers_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    parsed = op.parse_response(response_el)
    assert parsed["company"] is None


def test_get_workers_returns_empty_dict_when_no_worker():
    op = GetWorkers(employee_id="E100234")
    response_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <env:Envelope xmlns:env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:wd="urn:com.workday/bsvc">
      <env:Body>
        <wd:Get_Workers_Response wd:version="v44.0">
          <wd:Response_Data/>
        </wd:Get_Workers_Response>
      </env:Body>
    </env:Envelope>"""
    response_el = unwrap_body(response_xml)
    assert op.parse_response(response_el) == {}
