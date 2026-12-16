"""SOAP 1.1 envelope build / parse / fault detection."""

from __future__ import annotations

from lxml import etree
from lxml.builder import ElementMaker

from .namespaces import NS_ENV, NS_WD, NSMAP, env, wd

_E_ENV = ElementMaker(namespace=NS_ENV, nsmap=NSMAP)


class WorkdayFault(RuntimeError):
    """Raised when Workday returns a SOAP Fault element."""

    def __init__(self, code: str, message: str, detail: str | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.detail = detail


def build_envelope(body_element: etree._Element) -> bytes:
    """Wrap a body element in a SOAP 1.1 envelope and return serialized XML.

    Workday OAuth2 expects the bearer token in the HTTP Authorization
    header, so the SOAP <Header> stays empty.
    """
    envelope = _E_ENV.Envelope(
        _E_ENV.Header(),
        _E_ENV.Body(body_element),
    )
    return etree.tostring(
        envelope,
        xml_declaration=True,
        encoding="utf-8",
        standalone=False,
    )


def unwrap_body(response_xml: bytes) -> etree._Element:
    """Parse a Workday SOAP response. Raise WorkdayFault on env:Fault.

    Returns the first child element of <env:Body> — typically the
    operation-specific `<wd:..._Response>` element.
    """
    root = etree.fromstring(response_xml)
    body = root.find(env("Body"))
    if body is None:
        raise WorkdayFault(
            code="MalformedResponse",
            message="SOAP envelope has no Body",
            detail=response_xml[:500].decode("utf-8", errors="replace"),
        )

    fault = body.find(env("Fault"))
    if fault is not None:
        # SOAP 1.1 Fault: faultcode, faultstring, detail
        code = (fault.findtext("faultcode") or "Unknown").strip()
        message = (fault.findtext("faultstring") or "").strip()
        detail_el = fault.find("detail")
        detail = etree.tostring(detail_el, pretty_print=True).decode() if detail_el is not None else None
        raise WorkdayFault(code=code, message=message, detail=detail)

    children = list(body)
    if not children:
        raise WorkdayFault(
            code="EmptyResponse",
            message="SOAP Body has no child element",
        )
    return children[0]
