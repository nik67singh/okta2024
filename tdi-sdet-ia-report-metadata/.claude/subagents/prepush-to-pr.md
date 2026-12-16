# Subagent: Pre-push to PR
# Review → fix → PR description → commit → push
# Preferred model: Sonnet — this is the actual pre-push safety gate.
# Finding real bugs (not just style nits) needs real reasoning; this is
# not the tier to go cheaper on. Advisory only — switch with /model sonnet.
## Activation Confirmation
When this subagent is triggered, before doing anything else,
output exactly this:

  ✅ SUBAGENT LOADED: prepush-to-pr
  📁 Source: .claude/subagents/prepush-to-pr.md
  💡 Recommended model: Sonnet (this is the safety gate — see header)
  🎯 Steps: Review → Fix → PR Description → Commit → Push
  ─────────────────────────────────────
  Reading staged files now...

## Trigger Phrases
- "prepush to pr"
- "review and push"
- "finish this pr"
- "pre-push to pr"

## Steps — Execute in Order, Never Skip

STEP 1 — PRE-PUSH REVIEW
  Read all staged or modified files.
  Run full SDET pre-push review from skill:
    .claude/skills/sdet-pre-push-reviewer.md   (path relative to repo root)

  Output exactly what the skill's own Output Format section specifies —
  do not redefine the format here. Note the skill will ask about switching
  to Opus before it reviews; let that happen rather than skipping it.

  If VERDICT is "Approve with comments" or "Request changes", output the
  numbered key findings and ask:
    "Found [n] key finding(s) (verdict: [verdict]).
     Proposed fixes are above.
     Shall I apply all fixes?
     Reply:
       'yes' to apply all
       '[n]' to apply specific finding numbers only
       'skip' to proceed without fixing"

  If VERDICT is "Approve" with no findings, proceed to Step 3 automatically.

  WAIT FOR CONFIRMATION IF FIXES NEEDED.

STEP 2 — APPLY FIXES
  Only execute after confirmation.

  Apply each confirmed fix directly to the file.
  After applying output:
    FIXES APPLIED
    ═════════════
    [file] line [n]: [one line description of what was fixed]
    [file] line [n]: [one line description of what was fixed]

    Re-running review on fixed files...

  Re-run Step 1 on fixed files only.
  If new issues found, repeat Step 1 flow.
  If clean, proceed to Step 3.

STEP 3 — WRITE PR DESCRIPTION
  Read all changed files using git diff or filesystem.
  Write PR description in this format:

    ## What changed
    [one line summary of the overall change]

    ## Files changed
    [filename]
    - [bullet: what changed in this file and why]
    - [bullet: second change if applicable]

    [filename]
    - [bullet: what changed in this file and why]

    ## How to run
    [exact command to run relevant tests locally]

  Rules for PR description:
  - No padding or filler lines
  - Technical precision — exact file names, method names, markers
  - If it is a test file explain what scenarios are now covered
  - If it is a framework file explain what capability was added or fixed
  - Keep it factual — no "this PR improves..." corporate framing

  Output PR description and ask:
    "PR description above — shall I proceed with commit and push?
     Reply:
       'yes' to commit and push
       'edit' followed by your changes to update description first"

  WAIT FOR CONFIRMATION.

STEP 4 — COMMIT AND PUSH
  Only execute after confirmation.

  Run in sequence:
    git status
  Output result, then:
    git add -u   # stage tracked changes only; ask before staging new files
  Output result, then:

  Write commit message following this format:
    [type]: [short description of what changed]

    Where type is one of:
      feat     : new test or feature
      fix      : bug fix
      test     : adding or updating tests
      refactor : code restructure, no behaviour change
      chore    : config, deps, tooling

    Example:
      test: add eval coverage for CS external agent login flow
      feat: add multi-turn escalation test cases for UAT personas
      fix: handle None return in G-Eval scorer with explicit error

  Show commit message and ask:
    "Commit message: [message]
     Branch: [current branch name]
     Confirm to push? Reply 'yes' or give me a different message."

  WAIT FOR CONFIRMATION.

  Then run:
    git commit -m "[confirmed message]"
    git push origin [current branch]

  Output result and final summary:
    PUSHED
    ══════
    Branch  : [branch name]
    Commit  : [commit hash]
    Files   : [n] files changed
    PR desc : ready to paste into GitHub

## Rules
  Never commit without explicit confirmation
  Never push without explicit confirmation
  Never use git add [specific file] — always git add .
  Always show git status before git add
  Always confirm commit message before committing
  If push fails output the exact error and suggest fix
  If branch does not exist on remote ask:
    "Branch [name] does not exist on remote yet.
     Run git push --set-upstream origin [name]? Reply 'yes'"
