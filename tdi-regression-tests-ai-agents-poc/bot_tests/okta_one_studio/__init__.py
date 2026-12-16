"""Okta One Studio — UI Tests

Playwright coverage for Okta One Studio (studio.one.{env}.atko.ai), the
agent-authoring surface of Okta One: Expert Agents, Tools, Data, Observability.

Kept separate from both sibling suites because the surface and the auth differ:

  • bot_tests/okta_one      — the LangGraph chat app (one.{env}.atko.ai),
                              ``okta1_session`` cookie, direct Okta SSO.
  • bot_tests/okta_one_udp  — Studio's FastAPI RAG *API*, browserless `requests`.
  • bot_tests/okta_one_studio (this suite) — Studio's *UI*, driven by Playwright.

Studio authenticates with Auth.js / NextAuth v5 over an Okta OIDC provider, so
the session cookie is ``__Secure-authjs.session-token`` — not ``okta1_session``.
That login is implemented in this suite's own ``auth.py`` (browserless, ``requests``
only), and ``conftest.py`` injects the resulting cookie into a Playwright context.

This folder is self-contained: it imports nothing from the sibling bot folders. The
login and the self-healing locators are local copies, and the reporting comes from the
installed ``tdi-ai-testing`` package — so a change in another bot's suite cannot break
this one. ``bot_tests/okta_one_udp/auth.py`` is a near-identical file targeting the same
Studio NextAuth endpoint; that duplication is the deliberate cost of the independence, so
a login fix in one should be checked against the other.
"""
