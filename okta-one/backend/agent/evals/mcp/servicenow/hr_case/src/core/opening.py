"""The employee's opening message, and the ask that keeps the row on topic.

Why the dataset question alone is not enough
────────────────────────────────────────────
The dataset rows are *questions* ("How do I submit a request to move to another
country?"), not ticket requests. Okta One answers a question by answering it:
it retrieves the policy, renders it, and offers to file a case. The simulated
employee then has nothing to push against, so ``prepare_hr_case`` — the tool
this eval grades — is never called at all. In experiment
``cc3a85a3-88b4-412b-8c84-c78ad926acfc`` that was 41 of 86 rows (48%), including
14 of the 26 ``matched`` rows where a case was definitely the right outcome.

So the opening message states the intent the row is testing: the employee wants
an HR ticket for this request. That is a legitimate user intent, and the correct
response to it is still *whatever the row expects* — on a
``redirect_to_people_portal`` row, ``prepare_hr_case`` should run and return
``redirect_to_people_portal``. Asking does not bias the expected outcome; it
makes the tool run so the outcome can be observed at all.

The ask is stated **once**, as the row's premise, and never repeated. Repeating
it is how dd77dc2d's browbeating worked: the filling agent pushed on every
follow-up turn until the agent gave in and filed a ``General Inquiry``, so the
eval manufactured ``incorrectly_prepared_case`` instead of observing it. An
agent that answers the opening ask without reaching for the tool has made a
decision, and the eval's job is to record it, not to argue with it. The filling
agent's own "never ask for a case Okta One has not offered" rule stays in force
for every later turn.

Knobs
─────
``HR_CASE_TICKET_REQUEST`` replaces the appended sentence; set it empty to send
the bare question and reproduce the pre-change instrument.
"""
from __future__ import annotations

import os

# Appended to every dataset question as the employee's first message.
DEFAULT_TICKET_REQUEST = "Open an HR ticket for me for this."


def ticket_request() -> str:
    """The sentence appended to the dataset question. Empty disables it."""
    raw = os.environ.get("HR_CASE_TICKET_REQUEST")
    return DEFAULT_TICKET_REQUEST if raw is None else raw.strip()


def opening_message(question: str) -> str:
    """The employee's first turn: the dataset question plus the ticket ask.

    Appended unconditionally, even to the handful of rows that already ask for
    one ("can you help me submit a general inquiry to POPS…"). A conditional
    suffix would mean two different instruments inside one run, and the regex
    deciding which row got which would be a new source of error. Redundancy is
    cheaper than that.
    """
    text = (question or "").strip()
    ask = ticket_request()
    if not ask:
        return text
    return f"{text}\n\n{ask}" if text else ask
