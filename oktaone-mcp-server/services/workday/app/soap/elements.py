"""Reusable Workday XML element builders.

Small factories shared across operations: typed IDs, `<wd:..._Reference>`
wrappers, and the `<wd:Business_Process_Parameters>` block used by Submit-
style operations. Operation-specific bodies in operations.py compose these.
"""

from __future__ import annotations

from lxml import etree
from lxml.builder import ElementMaker

from .namespaces import NS_WD, NSMAP, wd

_E = ElementMaker(namespace=NS_WD, nsmap=NSMAP)


def typed_id(id_type: str, value: str) -> etree._Element:
    """`<wd:ID wd:type="{id_type}">{value}</wd:ID>`."""
    el = _E.ID(value)
    el.set(wd("type"), id_type)
    return el


def reference(tag: str, id_type: str, value: str) -> etree._Element:
    """`<wd:{tag}><wd:ID wd:type="{id_type}">{value}</wd:ID></wd:{tag}>`."""
    parent = _E(tag)
    parent.append(typed_id(id_type, value))
    return parent


def worker_reference(employee_id: str, id_type: str = "Employee_ID") -> etree._Element:
    return reference("Worker_Reference", id_type, employee_id)


def person_reference(employee_id: str, id_type: str = "Employee_ID") -> etree._Element:
    """`<wd:Person_Reference>` — used by contact-info operations.
    Workers and persons share the Employee_ID namespace in most tenants.
    """
    return reference("Person_Reference", id_type, employee_id)


def expense_payee_reference(employee_id: str, id_type: str = "Employee_ID") -> etree._Element:
    """`<wd:Expense_Payee_Reference>` — used by Resource_Management
    operations (e.g. Get_Expense_Reports).
    """
    return reference("Expense_Payee_Reference", id_type, employee_id)


def submit_business_process_parameters(
    auto_complete: bool = False,
    run_now: bool = True,
    comment: str | None = None,
) -> etree._Element:
    """`<wd:Business_Process_Parameters>` for *Submit* operations."""
    el = _E.Business_Process_Parameters()
    ac = _E.Auto_Complete()
    ac.text = "true" if auto_complete else "false"
    el.append(ac)
    rn = _E.Run_Now()
    rn.text = "true" if run_now else "false"
    el.append(rn)
    if comment:
        comment_data = _E.Comment_Data()
        comment_el = _E.Comment()
        comment_el.text = comment
        comment_data.append(comment_el)
        el.append(comment_data)
    return el
