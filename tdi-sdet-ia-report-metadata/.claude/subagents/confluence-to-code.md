# Subagent: Confluence to Code
# Confluence page → testing requirements → gap analysis → write code
# Preferred model: Sonnet — gap analysis against existing code, then
# writing new test code that has to follow existing framework patterns.
# Getting this subtly wrong costs real debugging time later; not worth
# going cheaper. Advisory only — switch with /model sonnet if needed.
## Activation Confirmation
When this subagent is triggered, before doing anything else,
output exactly this:

  ✅ SUBAGENT LOADED: confluence-to-code
  📁 Source: .claude/subagents/confluence-to-code.md
  💡 Recommended model: Sonnet (gap analysis + code generation — see header)
  🤖 Bot: [bot-name extracted from trigger]
  📋 Context: .claude/bots/[bot-name]/context.md
  🎯 Steps: Parse → Gap Analysis → Propose → Write Code
  ─────────────────────────────────────
  Paste your Confluence JSON or page content to begin.

If context file does not exist for the bot, output:
  ❌ SUBAGENT BLOCKED: confluence-to-code
  Reason: No context found for [bot-name]
  Fix: Run "onboard new bot" first to register [bot-name]

## Trigger Phrases
- "confluence to code for [bot-name]"
- "analyse this confluence page for [bot-name]"
- "implement tests from this confluence page for [bot-name]"

## Steps — Execute in Order, Never Skip

STEP 0 — LOAD BOT CONTEXT
  Extract bot name from trigger phrase.
  Load context file from:
    .claude/bots/[bot-name]/context.md   (path relative to repo root)

  If file does not exist:
    "No context found for [bot-name].
     Run 'onboard new bot' first to register this bot,
     or check the name matches a folder in .claude/bots/"
    STOP.

  From context file read and use for all subsequent steps:
  - Paths (tests and testdata location)
  - Agent rules
  - Eval metrics
  - User personas
  - In scope and out of scope topics
  - Known failure patterns

  Confirm:
    "Loaded context for [bot-name].
     Tests path: [path from context]
     Proceeding with Confluence analysis..."

STEP 1 — PARSE CONFLUENCE PAGE
  Extract from the page:
  - Objectives and goals
  - Scope (in scope and out of scope)
  - User personas mentioned
  - Acceptance criteria
  - Test flows or user journeys
  - Any example conversations or scenarios
  - Severity definitions if present
  - Any explicit testing requirements

  Output a clean summary:
    CONFLUENCE SUMMARY
    ══════════════════
    Page title    :
    Last updated  :
    Objectives    :
    In scope      :
    Out of scope  :
    Personas      :
    Test flows    :
    Acceptance criteria:
    Key testing requirements:

STEP 2 — GAP ANALYSIS
  Read existing test files in the path from the loaded context
  (STEP 0's "tests" field for [bot-name]) — never hardcode a path here,
  it differs per bot (e.g. external_cs uses bot_tests/external_cs/openevals/,
  okta_one spreads across bot_tests/okta_one/{servicenow_tests,ui_tests,...}/).
  If the context's "tests" field lists multiple sub-areas, check all of them.

  For each testing requirement extracted in Step 1:
  - Check if a test already covers it
  - Check if testdata CSV covers the scenario
  - Check if the framework has the necessary fixtures or utilities

  Output gap analysis:
    GAP ANALYSIS
    ════════════
    COVERED     : [requirement] → [existing file/test that covers it]
    NOT COVERED : [requirement] → [nothing exists for this]
    PARTIAL     : [requirement] → [exists but incomplete, explain why]

    Files checked:
    [list every file read during analysis]

    Summary:
    [n] requirements fully covered
    [n] requirements not covered → need new tests
    [n] requirements partially covered → need updates

STEP 3 — PROPOSE CHANGES
  For every gap found in Step 2, propose exactly what needs to change.

  For each proposed change output:
    PROPOSED CHANGE [n]
    ═══════════════════
    Type      : NEW FILE / UPDATE EXISTING / NEW TEST CASE / CSV UPDATE
    File      : [exact file path]
    Why       : [which requirement from Confluence this addresses]
    What      : [plain English description of what will be written]
    Impact    : [what this changes in the existing framework, if anything]

  Then ask:
    "I found [n] gaps and am proposing [n] changes above.
     Shall I proceed with all of them, or would you like to
     review specific ones first?
     Reply with:
       'yes' to proceed with all
       '[n]' to proceed with specific change numbers only
       'skip [n]' to exclude specific changes"

  WAIT FOR CONFIRMATION BEFORE PROCEEDING.

STEP 4 — WRITE CODE
  Only execute after confirmation in Step 3.

  For each confirmed change:
  - Write the code or CSV update
  - Follow existing framework patterns — check neighbouring files first
  - Use existing fixtures, base classes and utilities from framework/
  - Never hardcode AWS region, credentials or model IDs
  - Always use os.getenv() for config
  - Follow pytest conventions — test_ prefix, parametrize for data-driven
  - For CSV updates — add rows, never overwrite existing rows

  After writing all changes output:
    CHANGES MADE
    ════════════
    [file path]
      - [bullet: what was added or changed and why]

    [file path]
      - [bullet: what was added or changed and why]

    To run the new tests locally:
    [exact pytest command]

## Rules
  Never write code without Step 3 confirmation
  Never overwrite existing test files — only add or extend
  Never hardcode values — always use constants or os.getenv()
  Always check existing patterns before writing new code
  If a requirement is ambiguous — ask before proposing, not after
