"""SOAP layer for Workday MCP."""

from .envelope import WorkdayFault, build_envelope, unwrap_body
from .namespaces import NS_ENV, NS_WD, NSMAP, env, wd
from .operations import (
    ChangeBusinessTitle,
    ChangeHomeContactInformation,
    ChangePreferredName,
    EnterTimeOff,
    GetExpenseReports,
    GetWorkers,
    SoapOperation,
    TimeOffEntry,
)

__all__ = [
    "ChangeBusinessTitle",
    "ChangeHomeContactInformation",
    "ChangePreferredName",
    "EnterTimeOff",
    "GetExpenseReports",
    "GetWorkers",
    "NS_ENV",
    "NS_WD",
    "NSMAP",
    "SoapOperation",
    "TimeOffEntry",
    "WorkdayFault",
    "build_envelope",
    "env",
    "unwrap_body",
    "wd",
]
