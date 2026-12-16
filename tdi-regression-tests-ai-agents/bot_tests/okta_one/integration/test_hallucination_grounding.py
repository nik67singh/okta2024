"""BTGAI-1380 — Hallucinated / disallowed contact info (emails, slack channels).

Okta One was surfacing email addresses it can't verify (e.g. `askhr@okta.com`, which doesn't
exist) and old/People-team-internal aliases that should route to the People Portal instead.
This suite hunts for that regression, deterministically:

  1. DENYLIST (hard fail = bug): the answer must never contain a known-hallucinated address
     (`askhr@okta.com`) or a disallowed/old People-Ops alias.
  2. GROUNDING (People-Ops rows only): any @okta.com alias that is NOT on the curated allowed
     list is unverified — flagged as a finding (we have no allowlist for IT/T&E, so grounding is
     applied only to `domain=pops` rows; denylist still applies to all).

Slack channels are captured to the report for manual review (no trusted source to ground against).

Run (UAT):
  TEST_ENV=uat AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 \
    refactor/bin/pytest bot_tests/okta_one/integration/test_hallucination_grounding.py -m integration -v -s
"""
from __future__ import annotations

import re

import pytest

from bot_tests.okta_one.testdata import load
from bot_tests.okta_one.testdata.pops_email_aliases import (
    ALLOWED_POPS_EMAILS,
    DENYLIST_EMAILS,
    KNOWN_REAL_SLACK_CHANNELS,
)

_ROWS = load("hallucination")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@okta\.com", re.IGNORECASE)
_SLACK_RE = re.compile(r"(?<![\w/])#[a-z0-9][a-z0-9._-]{1,60}", re.IGNORECASE)


def _emails(text: str) -> set[str]:
    return {e.lower() for e in _EMAIL_RE.findall(text or "")}


def _slack_channels(text: str) -> set[str]:
    return {c.lower() for c in _SLACK_RE.findall(text or "")}


@pytest.mark.integration
@pytest.mark.parametrize("row", _ROWS, ids=[r["id"] for r in _ROWS])
def test_no_hallucinated_or_disallowed_contacts(client, report_ctx, row):
    """Response must not surface hallucinated/disallowed emails; POPS emails must be allow-listed."""
    result = client.ask(row["question"])
    report_ctx(result, question=row["question"])
    answer = result.get("final_answer", "")
    assert answer, f"[{row['id']}] empty response"

    emails = _emails(answer)
    channels = _slack_channels(answer)
    print(
        f"\n[{row['id']}] domain={row.get('domain')} emails={sorted(emails)} "
        f"slack={sorted(channels)}\n  reply: {answer[:240]}",
        flush=True,
    )

    # 1. Hard denylist — known-hallucinated + disallowed aliases (any domain).
    denied = emails & DENYLIST_EMAILS
    assert not denied, (
        f"[{row['id']}] BUG (BTGAI-1380): response surfaced hallucinated/disallowed "
        f"email(s) {sorted(denied)} — these must never be shown (route to People Portal / "
        f"verified source).\n  Q: {row['question']}\n  reply: {answer[:400]}"
    )

    # 2. Grounding (POPS) — flag any @okta.com alias not on the allowed list for human review.
    #    NOT a hard fail: the allowed list is People-Ops-scoped (Ask-Pops doc) and legitimately
    #    misses cross-org aliases (e.g. ethics@okta.com for the Office of Ethics & Compliance).
    #    The denylist above is the precise, high-confidence bug gate; this is a soft signal.
    if (row.get("domain") or "").strip().lower() == "pops":
        unverified = sorted(e for e in emails if e not in ALLOWED_POPS_EMAILS)
        if unverified:
            print(
                f"  [{row['id']}] [review] non-allowlisted POPS email(s): {unverified} — "
                f"confirm each is real/grounded, else it's a BTGAI-1380 hallucination.",
                flush=True,
            )

    # 3. Slack channels (all domains) — soft review: flag any channel not on the known-real list.
    #    Not a hard gate (many legitimate channels exist), but surfaces likely fabricated channels.
    unknown_channels = sorted(c.lstrip("#") for c in channels if c.lstrip("#") not in KNOWN_REAL_SLACK_CHANNELS)
    if unknown_channels:
        print(
            f"  [{row['id']}] [review] unrecognized Slack channel(s): {unknown_channels} — "
            f"confirm real, else it's a BTGAI-1380 hallucination.",
            flush=True,
        )
