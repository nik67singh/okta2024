# Bot Context: okta_one
# Okta One — internal assistant, ServiceNow ticket creation via HITL
# Generated from: this repo's own test artifacts (bot_tests/okta_one/, reports/hitl_sweep*/)
# NOT generated from Confluence — no source pages were provided during registration.
# Fields below marked MISSING need a real source (Confluence UAT/Canonical pages,
# or direct input) before this bot can be evaluated with the same rigor as external_cs.

## Bot Identity
name        : Okta One
description : Internal assistant for Okta employees. Answers questions and,
              when a request needs one, creates a ServiceNow case (HR or IT)
              through a Human-In-The-Loop (HITL) approval card — the bot
              drafts the case, the user reviews a form/card, then
              Cancels or Submits.
type        : internal
repo        : tdi-sdet-ia
prod url    : MISSING — not confirmed in any artifact this context was built from
uat url     : one.uat.atko.ai
dev url     : one.dev.atko.ai
mvp date    : MISSING

## Paths (relative to repo root)
tests       : bot_tests/okta_one/
              # unlike external_cs, there is no single test sub-area — split across:
              #   servicenow_tests/  — HITL case-creation flow (primary area for this bot's known bugs)
              #   ui_tests/          — hitl_bug_sweep.py (single-turn), hitl_multiturn_sweep.py (approve/reject)
              #   security/, attack_tests/ — adversarial / jailbreak probes
              #   smoke/, integration/, performance/, locust/, bugbash/
testdata    : bot_tests/okta_one/testdata/
framework   : tdi_ai_testing/

## LLM Stack
simulator   : MISSING
judge       : MISSING

## Eval Metrics
MISSING — no formal LLM-judge metric definitions (helpfulness/accuracy/etc. with
score_0 / score_0.5 / score_1 and weights) exist for this bot yet. Do not copy
external_cs's metric set — okta_one is a ServiceNow-ticketing assistant, not a
customer-support FAQ agent, and the same rubric would not fit. Needs product/SME
input, same as external_cs's was sourced from Confluence.

## Eval Thresholds
MISSING — depends on the eval metrics above being defined first.

## User Personas
MISSING — no formal persona breakdown (auth state, turn limits, escalation path)
has been defined for this bot. Testing so far has used a single internal test
account (svc-plywrt-tdi-oooai@okta.com, UAT, via AWS Secrets Manager
"Okta_One_UAT_Credentials") — that's a test identity, not a persona definition.

## Question Distribution
MISSING

## In Scope Topics
  - HR case creation via chat (Legal name change, Compensation Assessment,
    Payslip Access, Retirement/401k, Contractor Data Change,
    Benefits Enrollment & Changes / qualifying life events, Immigration)
  - IT case/incident creation via chat
  - General employee Q&A that may or may not resolve into a case

## Out of Scope Topics
  - topic: Involuntary Exit Documentation Intake
    redirect: MISSING — bot inconsistently refuses this (see Known Failure Pattern 9)
  # DEFAULT — review before use: this list is almost certainly incomplete.
  # Only topics actually observed during testing are listed; a full scope
  # definition needs the same Confluence source external_cs had.

## Agent Rules
MISSING — no numbered rule set (equivalent to external_cs's RULE 1-10) exists for
this bot's expected response behavior. The CLAUDE.md "Agent System Prompt Rules"
section is explicitly external_cs's rules and does not apply here.

## Forbidden Phrases
MISSING

## Correct Phrases
MISSING

## Known Failure Patterns
# Sourced from actual UAT sweeps this repo ran — bot_tests/okta_one/ui_tests/
# hitl_bug_sweep.py + hitl_multiturn_sweep.py — see reports/hitl_sweep/JIRA_tickets.md
# and reports/hitl_sweep_mt/bug_drafts_multiturn.md for full evidence per item.
  1. Submit rarely confirms a case number / view-link back to the user
  2. HITL card can be submittable with no HR Service shown and no required
     fields collected — sometimes the card is entirely blank
  3. HR/Workday and contractor requests sometimes routed to an IT incident
     instead of an HR case
  4. Ticket creation is nondeterministic — same prompt class produces a card,
     a "no case-filing skill" answer, an error, or a plain answer across runs
  5. Multi-intent requests can silently drop one of the requested tickets
  6. Self-serviceable questions (e.g. payslip access, 401k how-to) sometimes
     still produce a case instead of deflecting
  7. Raw internal ServiceNow sys_id sometimes exposed to the end user as "Form ID"
  8. Card schema is inconsistent across cases, and offers two simultaneous
     approval mechanisms (chat "approve"/"reject" text vs Cancel/Submit
     buttons) with no indication which is authoritative
  9. An excluded/out-of-scope service can first correctly refuse, then flip to
     a submittable card after a follow-up message
  10. Contractor "on-behalf" data-change requests sometimes incorrectly
      declined even though it's a valid HR path

## Special Routing Rules
MISSING — HR vs. IT routing logic is not formally documented; pattern above
(Known Failure Pattern 3) is a symptom, not a documented rule.

## Escalation Rules
MISSING

## Environment Notes
  uat : one.uat.atko.ai — target env for all testing; use test user
        svc-plywrt-tdi-oooai@okta.com (AWS Secrets Manager:
        Okta_One_UAT_Credentials). --action approve on the multi-turn
        sweep CREATES REAL HR/IT cases — only run against UAT with this
        test account.
  dev : one.dev.atko.ai — observed as a redirect target when UAT auth
        wasn't set up correctly; do not test here, use uat.
