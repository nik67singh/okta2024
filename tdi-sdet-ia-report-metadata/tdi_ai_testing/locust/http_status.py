"""
HTTP response status code metadata — short business-readable descriptions and
pass/fail classification, shared by locustfile.py's Stats/History pages
(their own JS-side copy, since those render in the browser) and
report_html.py's generated report.
"""

STATUS_DESCRIPTIONS: dict[str, str] = {
    "200": "OK — request succeeded",
    "201": "Created — resource created",
    "202": "Accepted — processing async",
    "204": "No Content — succeeded, no body",
    "301": "Moved Permanently",
    "302": "Found — redirected",
    "304": "Not Modified",
    "307": "Temporary Redirect",
    "308": "Permanent Redirect",
    "400": "Bad Request — malformed request",
    "401": "Unauthorized — auth required or failed",
    "403": "Forbidden — access denied",
    "404": "Not Found",
    "405": "Method Not Allowed",
    "408": "Request Timeout",
    "409": "Conflict",
    "413": "Payload Too Large",
    "422": "Unprocessable Entity — validation failed",
    "429": "Too Many Requests — rate limited",
    "500": "Internal Server Error",
    "502": "Bad Gateway",
    "503": "Service Unavailable",
    "504": "Gateway Timeout",
}

_RANGE_FALLBACK: dict[str, str] = {
    "1": "Informational",
    "2": "Success",
    "3": "Redirect",
    "4": "Client Error",
    "5": "Server Error",
}

_RANGE_CATEGORY: dict[str, str] = {
    "1": "informational",
    "2": "success",
    "3": "redirect",
    "4": "client_error",
    "5": "server_error",
}


def label(code: str) -> str:
    if code in STATUS_DESCRIPTIONS:
        return STATUS_DESCRIPTIONS[code]
    return f"{code[0]}xx {_RANGE_FALLBACK.get(code[0], 'Unknown')}"


def category(code: str) -> str:
    return _RANGE_CATEGORY.get(code[:1], "unknown")


def is_pass(code: str) -> bool:
    return code[:1] in ("2", "3")


def summarize(results: list) -> list[dict]:
    """Sum each stage's status_counts (per-endpoint {endpoint: {code: count}})
    across all stages and endpoints, returning one whole-run breakdown sorted
    by code, e.g. for a run's results (or the live in-progress
    collector.to_json() stages)."""
    totals: dict[str, int] = {}
    for r in results:
        for codes in (r.get("status_counts") or {}).values():
            for code, count in codes.items():
                totals[code] = totals.get(code, 0) + count
    totals = {code: count for code, count in totals.items() if count > 0}
    grand_total = sum(totals.values())
    return [
        {
            "code": code,
            "label": label(code),
            "category": category(code),
            "pass": is_pass(code),
            "count": totals[code],
            "pct": round(totals[code] / grand_total * 100, 1) if grand_total else 0,
        }
        for code in sorted(totals)
    ]


def summarize_by_endpoint(results: list) -> list[dict]:
    """Like summarize(), but keeps endpoints separate instead of combining them —
    returns one breakdown per endpoint: [{"endpoint": name, "breakdown": [...]}, ...],
    sorted by endpoint name, skipping endpoints with no requests."""
    totals: dict[str, dict[str, int]] = {}
    for r in results:
        for endpoint, codes in (r.get("status_counts") or {}).items():
            bucket = totals.setdefault(endpoint, {})
            for code, count in codes.items():
                bucket[code] = bucket.get(code, 0) + count

    out = []
    for endpoint in sorted(totals):
        codes = {code: count for code, count in totals[endpoint].items() if count > 0}
        if not codes:
            continue
        grand_total = sum(codes.values())
        out.append({
            "endpoint": endpoint,
            "breakdown": [
                {
                    "code": code,
                    "label": label(code),
                    "category": category(code),
                    "pass": is_pass(code),
                    "count": codes[code],
                    "pct": round(codes[code] / grand_total * 100, 1) if grand_total else 0,
                }
                for code in sorted(codes)
            ],
        })
    return out
