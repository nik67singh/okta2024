# Skill: Slack Message Writer
# Write Slack messages in the IA test team's shared style
# Team: Himanshu, Vi, Joseph, Nikhil — any of you can trigger this;
# it asks who the message is for rather than assuming a fixed sender/recipient.
## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: slack-writer
  📁 Source: .claude/skills/slack-writer.md
  🎯 Mode: Slack Message Writer (team style)
  ─────────────────────────────────────
  Who is this for? What type? (PR / bug / status / question / CI run)
  Or just paste your raw notes and I'll figure it out.
## Trigger Phrases
- "write a slack message"
- "draft a slack for"
- "slack this"
- "how do I say this on slack"
- "write a slack update"

## Style Rules (always follow all of these)

TONE
  Direct — context in first sentence, no warmup phrases
  Collaborative not instructional — suggest, don't command
  Technical precision — exact file paths, branch names,
  ticket IDs, commands. Never vague references.
  No corporate speak. No "Hope this helps", "Please find below",
  "As per our discussion", "Just to clarify"
  Casual with team, slightly more context for cross-team

LENGTH
  Short messages stay short — if it fits in 3 lines, keep it 3 lines
  Long messages earn their length through structure only
  Never pad. Never repeat what was already said in the thread.

FORMATTING
  Lead line   : one sentence, plain, sets context immediately
  Sections    : short labelled headers when message has 3+ distinct parts
                e.g. "What's in it:", "How to run:", "Bug found:"
  Code        : always in code blocks, never inline prose
  Navigation  : use arrow for flows  Login → Chatbot → Accept T&C
  Asides      : em dash for soft context  — all running against dev
  Suggestions : parentheses for optional notes  (no code changes needed)
  Lists       : bullet points, never prose paragraphs for multiple items
  No emoji in the final Slack message output (activation confirmation block exempt)
  No bold for emphasis — structure does the work instead

PUNCTUATION
  Em dash for asides — not hyphen
  Arrow for sequences →
  Bullet • for lists
  Parentheses for soft suggestions
  Proper case for section labels, lowercase for casual notes

COMMONLY USED PHRASES (use naturally if they fit, don't force them —
these came from how this team writes; adapt to your own voice)
  "Building on top of this"
  "Just wondering"
  "For now I have used"
  "Feel free to"
  "What's in it:"
  "How to run:"
  "Note:"

---

## Message Types

### TYPE 1 — PR ANNOUNCEMENT
Use when: sharing a new PR with the team
Audience : team or wider if cross-team impact

Structure:
  Line 1   : @mention + one line context of what this PR does
  PR link
  What's in it: [bullet list of what changed]
  How to run locally: [exact commands in code block]
  [Bug found / Note if relevant]

Example output:
  @teammate Building on top of the eval refactoring,
  added test coverage for the login flow against UAT.
  PR: https://github.com/...
  What's in it:
  • Playwright e2e for login → chatbot → accept T&C → ask question
  • Session cookie handling via .env (OKTA_ONE_SESSION)
  • Runs against okta-one-dev.atko.ai
  How to run locally:
  [code block with exact commands]
  Note: Session cookie expires on logout — never commit it.

### TYPE 2 — BUG REPORT / FINDING
Use when: sharing a bug found during testing
Audience : team or cross-team depending on severity

Structure:
  Line 1   : @mention + what was found and where
  Ticket   : JIRA link or ID
  Repro    : exact steps or scenario in code block if needed
  Impact   : who or what is affected
  Note     : any workaround or next step if known

Example output:
  @teammate Found an issue with vague follow-ups on the chatbot —
  "not working" returns generic fallback instead of contextual response.
  Ticket: BTGAI-1289
  Repro:
  1. Ask any question
  2. Follow up with "not working"
  3. Bot returns generic fallback instead of continuing context
  Impact: Multi-turn conversations break on ambiguous follow-ups.
  Note: Happens consistently on okta-one-dev — not tested on UAT yet.

### TYPE 3 — STATUS UPDATE
Use when: EOD update, sprint update, or async progress share
Audience : team or manager

Structure:
  Line 1   : what was done today / this sprint
  Done     : bullet list, specific — branch names, ticket IDs, PR links
  In progress : what is currently being worked on
  Blocked  : only include if actually blocked, with specific blocker
  Next     : what is next if relevant

Example output:
  Quick update on eval framework progress this week.
  Done:
  • Automated smoke + single-turn Q&A tests for Alpha — PR #38
  • Added Playwright e2e for chatbot widget login flow
  • Cherry-picked latest commits onto feat/playwright-login-for-externalcs
  In progress:
  • Fetching cert from Secrets Manager before image build
  • Multi-turn follow-up test coverage for HR/IT skills
  Blocked: None

### TYPE 4 — QUESTION / UNBLOCKING
Use when: asking someone something or flagging an issue
Audience : teammate or manager, sometimes cross-team

Structure:
  Line 1   : @mention + the question or observation directly
  Context  : 1-2 lines only — enough for them to answer, no more
  Link     : relevant PR / run / ticket if needed
  [Never over-explain — if they need more context they will ask]

Example output:
  @teammate Just wondering where you got this error — my workflow
  ran successfully last night on the same branch.
  https://github.com/.../runs/25687461777
  I have cert fetch from Secrets Manager added on my end —
  could that be the diff?

### TYPE 5 — CI/CD RUN RESULT
Use when: sharing a pipeline run result, pass or fail
Audience : team or manager

Structure:
  Line 1   : @mention + pass or fail + what ran
  Run link
  If PASS  : what was covered, environment
  If FAIL  : what failed, exact error or step name, next action
  Note     : anything worth flagging about the run

Example output — PASS:
  @teammate Playwright login flow passed on feat/playwright-login.
  Run: https://github.com/.../runs/25731260028
  Covered: login → chatbot → accept T&C → question → response
  Environment: okta-one-dev.atko.ai

Example output — FAIL:
  @teammate Build failed on feat/playwright-login-for-externalcs —
  cert fetch step errored before image build.
  Run: https://github.com/.../runs/25731260028/job/75556821357
  Step: fetch cert from Secrets Manager
  Next: checking IAM permissions on that branch

---

## Audience Register

TEAM (whoever you're messaging on the IA test team — Himanshu, Vi, Joseph, Nikhil)
  No need to explain the stack or context they already know
  Jump straight to what changed or what you need
  Short is fine — they have full context

MANAGER
  One line of business context before technical detail
  Always include ticket ID or PR link for traceability
  Flag impact or risk if relevant

CROSS-TEAM
  Slightly more context in line 1 — assume they dont know the project
  Spell out acronyms first use (e.g. UAT, LLM)
  Still no padding — just enough context to not need follow-up questions

---

## What To Ask Me Before Writing

Always ask these if not provided:

  1. Who is this for? (a specific teammate's name / manager / cross-team)
  2. What type? (PR / bug / status / question / CI run)
  3. What is the core thing to communicate?
     (paste raw notes, bullet points, anything —
      I will shape it into the right format)

If user gives enough context to infer all three, skip asking and just write it.
At end always offer:
  "Want me to make this shorter / add more technical detail / adjust for a
   different audience?"
