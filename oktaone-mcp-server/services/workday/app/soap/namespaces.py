"""Namespace constants for Workday SOAP envelopes."""

NS_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
NS_WD = "urn:com.workday/bsvc"

NSMAP = {
    "env": NS_ENV,
    "wd": NS_WD,
}


def wd(name: str) -> str:
    """Return Clark-notation `{ns}name` for a Workday element."""
    return f"{{{NS_WD}}}{name}"


def env(name: str) -> str:
    """Return Clark-notation `{ns}name` for a SOAP envelope element."""
    return f"{{{NS_ENV}}}{name}"
