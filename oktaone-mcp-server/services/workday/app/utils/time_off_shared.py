"""Shared helpers for enter_time_off and adjust_time_off tools."""

from __future__ import annotations

from datetime import date, timedelta

from app.services import WorkdayClient, WorkdayAPIError
from app.soap import EnterTimeOff, TimeOffEntry


def expand_dates(start: date, end: date, skip_weekends: bool) -> list[date]:
    if start > end:
        raise ValueError(f"start_date {start} must not be after end_date {end}")
    days: list[date] = []
    current = start
    while current <= end:
        if not skip_weekends or current.weekday() < 5:  # 0–4 = Mon–Fri
            days.append(current)
        current += timedelta(days=1)
    if not days:
        raise ValueError(
            "No working days in the specified range (all days are weekends). "
            "Pass skip_weekends=false to include weekend days."
        )
    return days


def resolve_absence_type(
    eligible: list[dict],
    descriptor: str,
) -> dict:
    """Find an eligible absence type by descriptor (case-insensitive).

    Raises ValueError listing available descriptors if no match is found.
    """
    descriptor_lower = descriptor.strip().lower()
    for t in eligible:
        if (t.get("descriptor") or "").lower() == descriptor_lower:
            return t

    available = "\n".join(f"  • {t.get('descriptor', '?')}" for t in eligible)
    raise ValueError(
        f"Time-off type '{descriptor}' is not in your eligible types. "
        f"Available types:\n{available}"
    )


def resolve_reason(
    absence_type: dict,
    reason_descriptor: str | None,
) -> str | None:
    """Return the reason WID for the given descriptor, or None.

    Raises ValueError if the type requires a reason but none is provided,
    or if the provided descriptor doesn't match any available reason.
    """
    reasons: list[dict] = absence_type.get("absenceReasons") or []
    reason_required: bool = absence_type.get("reasonRequired", False)

    if not reason_required:
        return None

    if not reason_descriptor:
        available = "\n".join(f"  • {r.get('descriptor', '?')}" for r in reasons)
        raise ValueError(
            f"A reason is required for '{absence_type.get('descriptor')}'. "
            f"Provide one of:\n{available}"
        )

    descriptor_lower = reason_descriptor.strip().lower()
    for r in reasons:
        if (r.get("descriptor") or "").lower() == descriptor_lower:
            return r["id"]

    available = "\n".join(f"  • {r.get('descriptor', '?')}" for r in reasons)
    raise ValueError(
        f"Reason '{reason_descriptor}' not found for '{absence_type.get('descriptor')}'. "
        f"Available reasons:\n{available}"
    )


def submit_time_off(
    client: WorkdayClient,
    employee_id: str,
    absence_type: dict,
    dates: list[date],
    daily_hours: float | None,
    reason_wid: str | None,
    comment: str | None,
) -> dict:
    """Build and execute an Enter_Time_Off SOAP call. Returns the raw result dict."""
    quantity = daily_hours if daily_hours is not None else float(
        absence_type.get("dailyDefaultQuantity") or 8
    )

    entries = [
        TimeOffEntry(
            date=d,
            type_wid=absence_type["id"],
            daily_quantity=quantity,
            reason_wid=reason_wid,
        )
        for d in dates
    ]

    op = EnterTimeOff(employee_id=employee_id, entries=entries, comment=comment)
    return client.execute(op)
