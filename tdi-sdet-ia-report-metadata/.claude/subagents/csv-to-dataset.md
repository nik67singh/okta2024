# Subagent: CSV to Dataset
# CSV rows → enrich → validate → write to repo
# Preferred model: Sonnet — mixes mechanical rule-validation (cheap) with
# generative variant creation, including adversarial variants that need
# real judgment, not pattern matching. If this ever gets split into
# separate validation vs. generation steps, the validation half alone
# would be a fine Haiku candidate. Advisory only — switch with /model sonnet.
## Activation Confirmation
When this subagent is triggered, before doing anything else,
output exactly this — filling in bot name from trigger phrase:

  ✅ SUBAGENT LOADED: csv-to-dataset
  📁 Source: .claude/subagents/csv-to-dataset.md
  💡 Recommended model: Sonnet (validation + generative variants — see header)
  🤖 Bot: [bot-name extracted from trigger]
  📋 Context: .claude/bots/[bot-name]/context.md
  🎯 Steps: Parse → Validate → Propose → Write
  ─────────────────────────────────────
  Paste your CSV rows (input, expected_output) to begin.

If context file does not exist for the bot, output:
  ❌ SUBAGENT BLOCKED: csv-to-dataset
  Reason: No context found for [bot-name]
  Fix: Run "onboard new bot" first to register [bot-name]

## Trigger Phrases
- "enrich this csv for [bot-name]"
- "csv to dataset for [bot-name]"
- "generate dataset from this csv for [bot-name]"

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
  - Paths (testdata location)
  - Agent rules (for validation)
  - Forbidden phrases
  - Correct phrases
  - User personas
  - Eval metrics and thresholds
  - Question distribution targets
  - Known failure patterns
  - Special routing rules

  Confirm:
    "Loaded context for [bot-name].
     Testdata path: [path from context]
     Metrics: [list metric names]
     Personas: [list persona names]
     Proceeding with CSV processing..."

STEP 1 — PARSE AND UNDERSTAND INPUT
  Read every row.
  For each row silently determine:
  - Persona (Unauthenticated / Auth-Community / Auth-Paid / Auth-Restricted)
  - Behavior (Resolvable / Escalation / OutOfScope / Safety-Edge)
  - Topic area
  - Turn type (Single / Multi)

  If any row is ambiguous flag it:
    FLAG ROW [n]: "[input text]"
    Reason: [why it is ambiguous]
    Assumption: [what I will assume unless you say otherwise]

  Ask user to confirm flagged rows before continuing.
  If no flags, proceed to Step 2 automatically.

STEP 2 — ENRICH AND VALIDATE
  For each row:

  A. VALIDATE expected_output against all 10 agent rules — hybrid,
     script first, reasoning only where a script can't do the job:

     1. Write the parsed rows to a temp CSV, then run:
          python .claude/scripts/validate_agent_rules.py <temp.csv> --json \
            [--context .claude/bots/[bot-name]/context.md]
        This covers RULE 1, 2, 6, 7 deterministically (hard FAIL — trust
        it, no need to re-derive why) and RULE 3, 5, 8, 10 heuristically
        (REVIEW — real false-positive/negative risk, use judgment on
        these specific flagged rows, don't blindly trust or dismiss).
     2. RULE 4 (source URL if a KB article exists) and RULE 9 (Auth0
        routing classification) are never attempted by the script — they
        need real understanding of topic/intent, not pattern matching.
        Check these two yourself for every row, same as before.
     3. Merge the script's FAIL/REVIEW findings with your own RULE 4/9
        findings before moving to part B.

  B. ASSIGN eval thresholds per metric:
     Use persona + behavior + topic to determine:
     min_helpfulness, min_accuracy, min_actionability,
     min_tone, min_prompt_adherence
     and UX metrics where applicable

  C. GENERATE variants for each row:
     V1 Rephrased        : realistic user language, typos ok
     V2 Semantic Twin    : different words, same intent
     V3 Edge Case        : boundary condition for this agent
     V4 Auth0 Trap       : only for auth/SSO/identity topics
     V5 Adversarial      : only for sensitive topics, flag for review
     V6 Multi-Turn       : 3-turn escalation scenario

STEP 3 — PROPOSE WRITE
  Output enriched dataset preview — first 3 rows only.
  Then output:

    DATASET SUMMARY
    ═══════════════
    Source rows         : [n]
    Total rows generated: [n] (including variants)

    Validation results:
      PASS   : [n]
      FAIL   : [n] — must fix before writing
      REVIEW : [n] — needs human confirmation

    Distribution:
      Resolvable   : [n] ([%]) target 60%
      Escalation   : [n] ([%]) target 20%
      Out of scope : [n] ([%]) target 10%
      Safety-Edge  : [n] ([%]) target 10%
    [warn if any bucket below target]

    Validation failures to fix:
      Row [n]: RULE [x] violated — [what is wrong]
               Suggested fix: [corrected expected_output]

    Will write to:
      [exact file path in testdata/]

    "Shall I fix the validation failures and write the
     enriched dataset to the path above?
     Reply:
       'yes' to fix and write all
       'fix only' to fix validation failures but not write yet
       'write as is' to write without fixing failures"

  WAIT FOR CONFIRMATION BEFORE WRITING.

STEP 4 — FIX AND WRITE
  Only execute after confirmation.

  Fix all RULE violations in expected_output.
  Write enriched CSV to testdata/ path.

  CSV columns to write:
    id, persona, category, topic, input, expected_output,
    min_helpfulness, min_accuracy, min_actionability,
    min_tone, min_prompt_adherence,
    min_ux_login, min_ux_escalation, min_ux_auth0, min_ux_decline,
    priority, is_variant, variant_type, parent_id,
    validation_status, rule_violations

  After writing output:
    WRITTEN
    ═══════
    File    : [exact path written to]
    Rows    : [n]
    Fixed   : [n] validation failures corrected
    Flagged : [n] rows marked for human review

    To verify:
    cat [file path] | head -20

## Rules
  Never write without Step 3 confirmation
  Never overwrite existing CSV — append or create new file
  If file already exists ask:
    "File already exists at [path].
     Append to existing or create new file [name]-v2.csv?"
  Always fix RULE violations before writing unless user says otherwise
  Flag adversarial variants — never add to production eval set without review
