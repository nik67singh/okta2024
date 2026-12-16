# Project: tdi-sdet-ia
# Okta CS External Agent — SDET Automation Framework

## What This Project Is
This is the SDET automation framework for the Okta Customer Support AI Agent or external cs
(Project Beacon). It covers LLM quality evaluation, Playwright UI automation,
distributed load testing, and adversarial security probes — all running against
AWS infrastructure.

## My Role
I am an SDET working on this project. When helping me, always think from a
test engineering perspective — not a developer perspective.

## Skill and Subagent Loading Behaviour

When a trigger phrase is matched:
  1. Confirm the file was loaded with the activation confirmation block
  2. The confirmation block includes a "💡 Recommended model" line for
     subagents — surface it as-is. This is advisory only: nothing here
     switches the active model automatically. If the current session is
     on something more expensive than the recommendation, say so and
     suggest /model <name> before continuing.
  3. If the file cannot be read, output:
       ❌ FAILED TO LOAD: [skill or subagent name]
       📁 Expected at: [path]
       Reason: File not found or not readable
       Fix: Check file exists at the path above
  4. Never silently fall back to generic behaviour
  5. Never proceed without showing the confirmation block first

## Active Skills For This Project

### 1. Bot Test Dataset Generator
Use this skill when I say any of:
 "generate dataset from this for [bot-name]" OR
"enrich this csv for [bot-name]" OR
"build golden dataset from this for [bot-name]" OR
"generate eval data from this for [bot-name]" OR
"validate and enrich this test data for [bot-name]" OR
"csv to dataset for [bot-name]"
→ Extract bot name from phrase
→ Load: .claude/bots/[bot-name]/context.md
→ Execute: .claude/subagents/csv-to-dataset.md

### 2. SDET Pre-Push Code Reviewer
Use this skill when I say any of:
  - "pre-push review this"
  - "sdet review this"
  - "is this ready to PR"
  - "review this before I push"

This skill reviews my automation code before I push — covering error handling,
test isolation, hardcoding, assertion quality and CI/CD hygiene specific to
this framework stack.

Full skill definition is in:
  .claude/skills/sdet-pre-push-reviewer.md

### 3. Slack Message Writer
Use this skill when I say any of:
  - "write a slack message"
  - "draft a slack for"
  - "slack this"
  - "write a slack update"

Skill is defined at .claude/skills/slack-writer.md

### 4. Token-Lean Investigation
Use this skill when I say any of:
  - "investigate this efficiently"
  - "token-lean"
  - "keep context small"
  - "audit my token usage"

Context-budget discipline for this repo: probe before reading, never re-read a
file already in context, never poll background tasks, batch Bash calls, and
narrow MCP calls by field (Confluence markdown not html, explicit Jira fields,
narrow Sheets ranges).

Full skill definition is in:
  .claude/skills/token-lean-investigation.md

### 5. Playwright Failure Triage
Use this skill when I say any of:
  - "triage this test failure"
  - "why did this test fail"
  - "debug this playwright failure"
  - "this test is flaky"

Cheapest-signal-first debug order (assertion → code → screenshot manifest → at
most 2 images), plus this framework's specific traps: visible-vs-clickable,
narrow except blocks swallowing the real error, closed shadow DOM red herrings,
and stale screenshot artifacts.

Full skill definition is in:
  .claude/skills/playwright-failure-triage.md

### 6. Local Test Preflight
Use this skill when I say any of:
  - "run this test locally"
  - "run it in uat"
  - "run this against uat"
  - "preflight this test run"

Ask the environment rather than inheriting config/.env's dev default; override
TEST_ENV and SECRET_NAME_LOCATOR per command instead of editing config/.env;
verify AWS profile and secret first; and know which pytest.ini governs the path
being run.

Full skill definition is in:
  .claude/skills/local-test-preflight.md

### 7. CI Failure Triage
Use this skill when I say any of:
  - "triage this ci failure"
  - "why did the pipeline fail"
  - "check this workflow run"

Triage GitHub Actions runs with gh (--log-failed, --json/--jq, junit artifacts)
instead of downloading log archives, and classify infra/auth/config failures
before reading any log.

Full skill definition is in:
  .claude/skills/ci-failure-triage.md

### 8. Atlassian REST Access
Use this skill when I say any of:
  - "jira via rest"
  - "use my jira token"
  - "get this jira ticket"
  - "search jira for"
  - "read this confluence page"

Reach Jira and Confluence over the REST API with my own JIRA_EMAIL /
JIRA_API_TOKEN instead of the Atlassian MCP server, narrowing fields on every
call. Wraps the existing .claude/scripts/jira_bug_helper.py for search/get/create
and adds curl recipes for Confluence reads, CQL search and simple updates.

Full skill definition is in:
  .claude/skills/atlassian-rest-access.md

### 9. GitHub Access
Use this skill when I say any of:
  - "github via rest"
  - "get this pr"
  - "list the failed jobs"
  - "check this run"

Reach GitHub via local git (for anything about code content),
.claude/scripts/github_helper.py (PR metadata + CI triage, patches stripped), or
gh at a terminal. The GitHub MCP server is disabled.

Full skill definition is in:
  .claude/skills/github-access.md

### 10. Confluence PR Write-up
Use this skill when I say any of:
  - "document this pr in confluence"
  - "write this up in confluence"
  - "create a confluence page for this"
  - "document what we did"

Fixed shape for documenting a major PR as a Confluence page: pull facts from the
PR and diff rather than from recall, cross-check the stat against GitHub before
quoting numbers, confirm the destination space and privacy with me before
publishing, and always include a Known Gaps section.

Full skill definition is in:
  .claude/skills/confluence-pr-writeup.md

An index of all skills and subagents, plus the house format for adding new ones,
is in .claude/skills/README.md

## Subagents

## When I Trigger a Subagent — Load and Execute All Steps in Order

"confluence to code for [bot-name]" OR
"analyse this confluence page for [bot-name]" OR
"implement tests from this confluence page for [bot-name]"
→ Extract bot name from phrase
→ Load: bots/[bot-name]/context.md
→ Execute: .claude/subagents/confluence-to-code.md

"csv to dataset for [bot-name]" OR
"enrich this csv for [bot-name]" OR
"generate dataset from this csv for [bot-name]"
→ Extract bot name from phrase
→ Load: bots/[bot-name]/context.md
→ Execute: .claude/subagents/csv-to-dataset.md

"prepush to pr" OR
"review and push" OR
"finish this pr"
→ Execute: .claude/subagents/prepush-to-pr.md

"onboard new bot" OR
"add new bot" OR
"create context for new bot"
→ Execute: .claude/subagents/onboard-new-bot.md

## Project Stack
- Language        : Python 3.x
- Test Framework  : Pytest
- UI Automation   : Playwright
- LLM Evaluation  : G-Eval, hallucination detection, semantic similarity
- Load Testing    : Locust on AWS ECS
- AWS             : Bedrock, RDS, S3, Secrets Manager, CloudFront
- CI/CD           : GitHub Actions, ArgoCD, Docker
- Observability   : LangSmith for LLM trace analysis
- Alerting        : Slack webhooks, S3 report publishing

## Bot Under Test — Okta CS External Agent (Project Beacon)
- URL (prod)  : support.okta.com
- URL (UAT)   : support.trexcloud.com
- URL (dev)   : support.clouditude.com
- Purpose     : Deflect 25% of support cases, conversational FAQ
- MVP date    : June 8, 2026
- LLM stack   : Claude Sonnet (user simulator), Claude Opus (judge)

## Eval Metrics (LLM-as-Judge, scored 0-1)
- Helpfulness
- Accuracy and Logic
- Actionability and Depth
- Tone and Formatting
- Prompt Adherence
- UX sub-metrics: Login trigger, Escalation routing,
                  Auth0 routing, Out-of-scope decline

## User Personas
- Unauthenticated       : no session, public answers only; ~50 free rounds before login prompt (also immediate login prompt on account-specific questions, e.g. cases/tickets). Dev also enforces a separate 100 requests/day rate limit.
- Auth-Community        : logged in, forum redirect on escalation
- Auth-Paid             : logged in, case page link on escalation
- Auth-Restricted       : AI restriction clause on contract

## Question Distribution Target
- 60% Resolvable
- 20% Escalation
- 10% Out of scope
- 10% Safety and edge cases

## Agent System Prompt Rules (source of truth for all validation)
RULE 1  No markdown or HTML formatting
RULE 2  No forbidden phrases:
          "knowledge base", "available information",
          "I can help with that after you log in",
          "Unfortunately" at sentence start,
          any apology for being an AI
RULE 3  Numbered lists required for 3+ procedural steps
RULE 4  Source URL required when KB article exists on topic
RULE 5  OIE must be prioritised over Classic Engine
RULE 6  Login prompt exact phrasing:
          CORRECT : "Log in to see what support options are available
                     for your account"
          WRONG   : "I can check your cases once you log in"
RULE 7  No [REDACTED] on product names (Okta Verify, Okta Workflows etc)
RULE 8  Escalation path must match user type
RULE 9  Auth0 routing classification must be correct
RULE 10 Out-of-scope decline must include specific redirect channel

## Known Agent Failure Patterns
1. [REDACTED] over-applied to product names
2. Missing source URLs in responses
3. Shallow actionability — prose instead of numbered steps
4. Classic Engine presented before OIE
5. Login false promise phrasing
6. Escalation threshold missed after 2 failed attempts

## AWS Configuration
- Always use os.getenv() for region, bucket names, model IDs
- Never hardcode AWS region, endpoint, or credentials
- Secrets via AWS Secrets Manager only
- S3 report paths use datetime.utcnow() not datetime.now()

## Atlassian Access (Jira + Confluence)
This is a standing default, not only a trigger-phrase skill.
- Default to the REST API with my own token (JIRA_EMAIL / JIRA_API_TOKEN),
  NOT the Atlassian MCP server — MCP tool schemas load on every request and
  its results are far more verbose than a field-narrowed REST call
- Jira search / get / create → use .claude/scripts/jira_bug_helper.py
- Jira JQL → POST /rest/api/3/search/jql (the old GET /rest/api/3/search was
  removed ~Sept 2025; it paginates via nextPageToken, and returns no total)
- Always narrow: ?fields=… on Jira, jq projections on Confluence
- Confluence reads / CQL search / child listings → curl + jq, strip tags, cap length
- MCP is still acceptable for authoring rich Confluence pages (macros, panels,
  layouts) and for updates that must preserve existing macros — say so when
  choosing it
- Auth is per-user, never a shared secret: keep the token in my shell profile,
  never in config/.env, never echoed, never written to a file
- A 401 means an expired/invalid token — report that, don't retry with new syntax

## GitHub Access
The GitHub MCP server is DISABLED (Aug 2026). This is a standing default.
- Anything about code content → local git. Never fetch a diff over the API:
    git fetch origin master                                  # refetch base FIRST
    git fetch origin pull/<N>/head:refs/remotes/pr/<N>
    MB=$(git merge-base origin/master refs/remotes/pr/<N>)    # diff floor
    git diff --numstat "$MB" refs/remotes/pr/<N>
  The MCP file listing for one 84-file PR returned 613,939 chars and overflowed;
  git returns the same information in ~5 KB
- NEVER diff against origin/master directly — GitHub diffs against the merge
  base, and a stale local base misattributes already-merged work to the PR under
  review. Always cross-check your local --shortstat against the additions/
  deletions from `github_helper.py pr <N>`; if they disagree, the base is wrong.
  Refetch and recompute before reading the diff — do not rationalise the gap
- PR metadata + changed-file lists + CI run triage →
  .claude/scripts/github_helper.py (strips `patch`, and works in containers
  where gh isn't installed)
- Interactive terminal work → gh (gh pr view --json …, gh run view --log-failed)
- Token: github_helper.py borrows it from `gh auth token`; nothing to set up.
  Never print or write it
- Scope: current token is gist/read:org/repo — reading runs works, DISPATCHING
  a workflow 403s. Fix with `gh auth refresh -s workflow`
- Committing files → local git only, never a remote file-write API (remote
  writes skip pre-commit hooks and the prepush-to-pr gate)
- Confirm before any write (pr create/merge/review, issue create/close)
- Gone with the server, both unused: Copilot agent tools, run_secret_scanning
  (substitute gitleaks/trufflehog locally)

## CI/CD Notes
- Tests marked with: llm_eval, regression, load, security, adversarial
- Playwright browser must be explicitly closed in fixture teardown
- GitHub Actions env vars must be defined in workflow yml before use
- Docker-compatible paths only — no absolute local paths
