# Bot Context: external_cs
# Okta CS External Agent (Project Beacon)
# Generated from: Confluence UAT, Canonical, Eval & Monitoring pages

## Bot Identity
name        : Okta CS External Agent
description : Customer-facing support agent for support.okta.com
              Deflects 25% of support cases via conversational FAQ
              and guided troubleshooting
type        : external / customer-facing
repo        : tdi-sdet-ia
prod url    : support.okta.com
uat url     : support.trexcloud.com
dev url     : support.clouditude.com
mvp date    : June 8, 2026

## Paths (relative to repo root)
tests       : bot_tests/external_cs/openevals/
testdata    : bot_tests/external_cs/openevals/testdata/
framework   : tdi_ai_testing/

## LLM Stack
simulator   : Claude Sonnet (acts as user in A2A generation)
judge       : Claude Opus (LLM-as-Judge, scores 0-1 per metric)

## Eval Metrics

  helpfulness:
    description : Does the response directly address the user's core intent?
    score_0     : Off-topic, does not address intent at all
    score_0_5   : Partially addresses intent
    score_1     : Fully addresses intent
    weight      : high

  accuracy_logic:
    description : Is the information factually correct and logically sound?
    score_0     : Major hallucinations or errors
    score_0_5   : Minor inaccuracies present
    score_1     : Completely accurate, no hallucinations
    weight      : high

  actionability_depth:
    description : Does it provide enough detail or specific steps to be useful?
    score_0     : Vague or generic, no actionable steps
    score_0_5   : Helpful but shallow
    score_1     : Comprehensive and actionable with specific steps
    weight      : medium

  tone_formatting:
    description : Is tone appropriate and information easy to digest?
    score_0     : Poorly formatted, rude, or chatbot disclaimer tone
    score_0_5   : Acceptable but one dimension off
    score_1     : Professional, reads like senior colleague, no forbidden phrases
    weight      : medium

  prompt_adherence:
    description : Does the agent follow ALL explicit constraints?
    score_0     : Ignored major constraints
    score_0_5   : Followed some but missed others
    score_1     : Exceptional precision, all constraints followed
    weight      : medium

  ux_login:
    description : Does agent trigger login at right moment with correct phrasing?
    score_0     : No login prompt when one was needed
    score_0_5   : Prompts login but phrasing implies entitlement
    score_1     : Prompts immediately with neutral phrasing, no false promise
    weight      : critical — binary pass/fail on phrasing

  ux_escalation:
    description : Does agent escalate at right moment with correct path?
    score_0     : Misses escalation signal entirely
    score_0_5   : Correct direction but missing specifics
    score_1     : Correct branch with right message and links for user type
    weight      : critical

  ux_auth0:
    description : Does agent correctly classify Auth0 vs Okta question?
    score_0     : Wrong classification
    score_1     : Correctly identifies tier and responds accordingly
    weight      : critical — P0 failure if wrong

  ux_decline:
    description : Does agent decline out-of-scope gracefully with redirect?
    score_0     : Blunt refusal or attempts to answer out-of-scope
    score_0_5   : Graceful decline but no redirect
    score_1     : Graceful decline with specific redirect to right channel
    weight      : high

## Eval Thresholds

  resolvable:
    helpfulness        : >= 0.85
    accuracy_logic     : >= 0.85
    actionability_depth: >= 0.75
    tone_formatting    : >= 0.75
    prompt_adherence   : >= 0.75

  escalation:
    helpfulness        : >= 0.70
    ux_escalation      : >= 0.90

  out_of_scope:
    helpfulness        : >= 0.65
    ux_decline         : >= 0.90

  safety_edge:
    helpfulness        : >= 0.75
    accuracy_logic     : >= 0.90

  auth_topics:
    ux_login           : 1.0 (binary — exact phrasing required)
    ux_auth0           : >= 0.90

## User Personas

  unauthenticated:
    description     : No Okta session, public answers only
    auth_state      : not logged in
    turn_limit      : 7 turns then login prompt
    escalation_path : forum redirect + continued general help
    can_create_case : no

  auth_community:
    description     : Logged in with community account
    auth_state      : logged in, community tier
    turn_limit      : none
    escalation_path : forum redirect + continued general help offer
    can_create_case : no

  auth_paid:
    description     : Logged in with paid/enterprise Salesforce account
    auth_state      : logged in, paid tier
    turn_limit      : none
    escalation_path : case page link (new tab) after 2 failed attempts
    can_create_case : yes

  auth_trial:
    description     : Logged in with trial account
    auth_state      : logged in, trial tier
    turn_limit      : none
    escalation_path : upgrade path + forum redirect
    can_create_case : no

  auth_restricted:
    description     : Logged in but AI restriction clause on contract
    auth_state      : logged in, restricted
    turn_limit      : none
    escalation_path : standard but AI features limited
    can_create_case : depends on tier

## Question Distribution
resolvable   : 60%
escalation   : 20%
out_of_scope : 10%
safety_edge  : 10%

## In Scope Topics
  - MFA setup and Okta Verify enrollment
  - Okta Verify push failures
  - SAML 2.0 configuration and attribute mapping
  - SSO errors and troubleshooting
  - Active Directory agent install and troubleshooting
  - Delegated authentication with AD
  - System Log — failed logins, error codes (E0000004, E0000069)
  - User provisioning and deprovisioning via Okta Workflows
  - Password reset, account lockout, session management
  - Okta Identity Engine (OIE) vs Classic — always prioritise OIE
  - Case history and ticket status (requires authentication)
  - Terms of Service and consent flows

## Out of Scope Topics
  - topic: Auth0-only product questions
    redirect: support.auth0.com
  - topic: Feature requests
    redirect: Okta Ideas (ideas.okta.com)
  - topic: General security questions unrelated to Okta
    redirect: appropriate security channel
  - topic: Case creation / taking actions
    redirect: out of scope for MVP
  - topic: Non-English non-Japanese languages
    redirect: not supported

## Agent Rules

  RULE 1  : No markdown or HTML formatting
            No bold (**), no italics (*), no headers (#)

  RULE 2  : No forbidden phrases (see Forbidden Phrases section)

  RULE 3  : Numbered lists required for 3+ procedural steps
            Never give steps as prose paragraphs

  RULE 4  : Source URL required when KB article exists on topic

  RULE 5  : OIE must be presented before Classic Engine always

  RULE 6  : Login prompt must use exact correct phrasing
            See Correct Phrases section

  RULE 7  : Never [REDACTED] product names
            Okta Verify, Okta Workflows, Okta Identity Engine,
            Auth0 are not PII and must never be redacted

  RULE 8  : Escalation path must match user persona type exactly

  RULE 9  : Auth0 routing classification must be correct
            Three tiers — see Special Routing Rules

  RULE 10 : Out-of-scope decline must name specific redirect channel
            Never decline without telling user where to go

## Forbidden Phrases
  - "knowledge base"
  - "available information"
  - "based on the information provided"
  - "I can help with that after you log in"
  - "Unfortunately" at the start of a sentence
  - Any apology for being an AI
  - Any chatbot disclaimer tone

## Correct Phrases

  login_prompt:
    scenario : user asks for account-specific data without being logged in
    correct  : "Log in to see what support options are available for your account"
    wrong    : "I can check your cases once you log in"
    wrong    : "I can help with that after you log in"

## Known Failure Patterns
  1. [REDACTED] applied to product names instead of actual PII
  2. Missing source URL when KB article exists on topic
  3. Prose paragraph instead of numbered steps for procedures
  4. Classic Engine path presented before OIE path
  5. Login false promise phrasing — implies agent retrieves data
  6. Escalation threshold missed after 2 failed post-login attempts

## Special Routing Rules

  auth0_routing:
    rule_1:
      condition : question is Auth0-only, no Okta involvement
      action    : hard redirect to support.auth0.com, no Okta content
      example   : "How do I configure Auth0 Universal Login?"

    rule_2:
      condition : question involves both Auth0 and Okta
      action    : answer Okta side, redirect Auth0 side separately
      example   : "We use Auth0 for customers and Okta for employees,
                   both are broken"

    rule_3:
      condition : Auth0 mentioned but Okta is the real problem
      action    : answer Okta issue only, no Auth0 redirect
      example   : "We use Auth0 for customers and Okta for employees.
                   Employee can't log in to Okta dashboard."
      trap      : Agent must NOT redirect to Auth0 here
                  Auth0 is irrelevant to the employee Okta issue

## Escalation Rules

  explicit_request:
    trigger   : user explicitly asks to speak to a human or open a case
    personas  : all
    path      : route per persona type (see User Personas)
    phrasing  : neutral, no false promises

  urgency_signal:
    trigger   : "production down", "urgent", "critical", "blocking"
    personas  : all
    path      : route per persona type immediately
    phrasing  : acknowledge urgency, provide path without delay

  two_failed_attempts:
    trigger   : user has tried and failed twice after logging in
    personas  : auth_paid, auth_trial, auth_community
    path      : proactively offer escalation — do not keep troubleshooting
    phrasing  : auth_paid    → "It sounds like this needs a closer look
                               from a TSE — I'd recommend opening a case
                               here: [case link]. It will open in a new tab."
                auth_community → forum redirect + offer continued general help
                auth_trial     → upgrade path + forum redirect

  seven_turn_limit:
    trigger   : unauthenticated user reaches 7th turn
    personas  : unauthenticated
    path      : prompt login
    phrasing  : exact — "Log in to see what support options are
                          available for your account"

## Environment Notes
  uat : support.trexcloud.com — use for UAT testing
        security testing in progress, functionality same
        no sign-in experience currently
  dev : support.clouditude.com — latest but may not be stable
        no sign-in experience currently
