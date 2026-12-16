# Subagent: Onboard New Bot
# Confluence pages → extract context → generate context.md
# Preferred model: Haiku — disciplined field extraction against a fixed
# template. This file's own rules already forbid the risky judgment calls
# (never guess agent rules or eval metrics — flag as MISSING instead), so
# what's left is structured extraction + confirmation gates, not hard
# reasoning. Advisory only — switch with /model haiku, this doesn't auto-switch.
## Activation Confirmation
When this subagent is triggered, before doing anything else,
output exactly this:

  ✅ SUBAGENT LOADED: onboard-new-bot
  📁 Source: .claude/subagents/onboard-new-bot.md
  💡 Recommended model: Haiku (structured extraction — see header for why)
  🎯 Steps: Name → Extract from Confluence → Generate context.md → Write
  ─────────────────────────────────────
  What is the short name for this bot?
  (e.g. external_cs, okta_one, hr_agent)

## Trigger Phrases
- "onboard new bot"
- "add new bot"
- "create context for new bot"

## Purpose
Read one or more Confluence pages for a new bot and generate a
context.md file in .claude/bots/[bot-name]/ that makes the bot immediately
usable with all skills and subagents.

## Steps — Execute in Order, Never Skip

STEP 1 — GET BOT NAME
  Ask:
    "What is the short name for this bot?
     This will be used as the folder name and trigger keyword —
     it must match the bot's package name under bot_tests/.
     Examples: external_cs, okta_one, hr_agent, it_helpdesk
     Reply with the bot name."

  WAIT FOR RESPONSE.

  Confirm:
    "Got it — bot will be registered as [name].
     Trigger syntax will be:
       'csv to dataset for [name]'
       'confluence to code for [name]'
     Paste your Confluence pages now — one or multiple."

  WAIT FOR CONFLUENCE PAGES.

STEP 2 — EXTRACT FROM CONFLUENCE PAGES
  Read all pasted Confluence pages.
  Extract every field required by the context template at:
    .claude/bots/_template/context.md   (path relative to repo root)

  For each field:
  - If found clearly → extract it
  - If partially found → extract what exists, flag as INCOMPLETE
  - If not found → leave blank, flag as MISSING

  Output extraction summary:
    EXTRACTION SUMMARY
    ══════════════════
    Bot name      : [name]
    Pages read    : [n]

    FOUND:
      [field] : [extracted value]

    INCOMPLETE:
      [field] : [what was found] — needs clarification

    MISSING:
      [field] : not found in any page — will need manual input

  If any MISSING or INCOMPLETE fields are critical
  (agent rules, paths, personas, eval metrics) ask:
    "The following critical fields are missing:
     [list]
     Can you provide these now, or shall I generate
     reasonable defaults based on what I know about
     this type of bot and mark them for review?"

  WAIT FOR RESPONSE on missing critical fields.

STEP 3 — GENERATE CONTEXT FILE
  Generate the complete context.md using:
  - Extracted values from Step 2
  - User-provided values for missing fields
  - Reasonable defaults for non-critical missing fields
    (mark all defaults with: # DEFAULT — review before use)

  Output full context.md preview and ask:
    "Context file generated for [bot-name].
     Review above — particularly fields marked DEFAULT.

     Shall I write this to:
       .claude/bots/[bot-name]/context.md

     Reply:
       'yes' to write as is
       'edit [field]: [new value]' to change specific fields first
       'no' to discard"

  WAIT FOR CONFIRMATION.

STEP 4 — WRITE AND REGISTER
  Only execute after confirmation.

  Create directory and write file:
    .claude/bots/[bot-name]/context.md

  Output:
    REGISTERED
    ══════════
    Bot       : [name]
    Context   : .claude/bots/[bot-name]/context.md
    Fields marked for review: [n]

    You can now use:
      "csv to dataset for [name]"
      "confluence to code for [name]"
      "enrich this csv for [name]"

    Fields marked DEFAULT — review before first eval run:
      [list each field marked as default]

## Rules
  Never write without Step 3 confirmation
  Never guess agent rules — flag as MISSING if not found
  Never guess eval metrics — flag as MISSING if not found
  Always mark generated defaults clearly
  Bot name must be lowercase, underscored (matching the bot_tests/<name>
    Python package — hyphens are not valid in Python import paths),
    no spaces
