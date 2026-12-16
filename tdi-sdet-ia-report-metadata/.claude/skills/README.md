# `.claude/skills/` — Team Skills Index

Shared Claude Code skills for **tdi-sdet-ia**.
Team: Himanshu, Vi, Joseph, Nikhil.

A *skill* is a reusable instruction set Claude loads on a trigger phrase, so we
all get the same behaviour instead of re-explaining our conventions every session.

---

## What's here

### Skills (`.claude/skills/`)

| Skill | Triggers | What it does |
|---|---|---|
| `sdet-pre-push-reviewer` | "pre-push review this", "sdet review this", "is this ready to PR", "review this before I push" | Senior-SDET judgment pass (silent-failure risk, secrets, assertion quality, CI hygiene, duplication/fit) — asks about Opus first, ends in Approve / Approve with comments / Request changes |
| `slack-writer` | "write a slack message", "draft a slack for", "slack this", "write a slack update" | Team-style Slack messages across 5 message types |
| `token-lean-investigation` | "investigate this efficiently", "token-lean", "keep context small", "audit my token usage" | Context-budget discipline: probe-before-read, no re-reads, no polling, MCP field budgets |
| `playwright-failure-triage` | "triage this test failure", "why did this test fail", "debug this playwright failure", "this test is flaky" | Cheapest-signal-first debug order + this framework's specific traps |
| `local-test-preflight` | "run this test locally", "run it in uat", "run this against uat", "preflight this test run" | Env/secret/ini preflight so the first run is the correct run |
| `ci-failure-triage` | "triage this ci failure", "why did the pipeline fail", "check this workflow run" | `gh`-based triage without downloading log archives |
| `atlassian-rest-access` | "jira via rest", "use my jira token", "get this jira ticket", "search jira for", "read this confluence page" | Jira/Confluence over REST with a personal token instead of the MCP server |
| `github-access` | "github via rest", "get this pr", "list the failed jobs", "check this run" | GitHub via local git / `github_helper.py` / `gh` — MCP server disabled |
| `confluence-pr-writeup` | "document this pr in confluence", "write this up in confluence", "create a confluence page for this", "document what we did" | Fixed structure for documenting a landed PR; confirms destination before publishing |

### Subagents (`.claude/subagents/`)

| Subagent | Triggers |
|---|---|
| `confluence-to-code` | "confluence to code for [bot]", "analyse this confluence page for [bot]", "implement tests from this confluence page for [bot]" |
| `csv-to-dataset` | "csv to dataset for [bot]", "enrich this csv for [bot]", "generate dataset from this csv for [bot]" |
| `prepush-to-pr` | "prepush to pr", "review and push", "finish this pr" |
| `onboard-new-bot` | "onboard new bot", "add new bot", "create context for new bot" |

---

## The activation contract

Per `.claude/CLAUDE.md`, when a trigger phrase matches, Claude **must**:

1. Print the skill's activation confirmation block **before doing anything else**
2. Surface the `💡 Recommended model` line **for subagents** (advisory only — it
   does not switch models; if the session is on something pricier, Claude should
   say so and suggest `/model <name>`)
3. If the file can't be read, print:
   ```
   ❌ FAILED TO LOAD: [name]
   📁 Expected at: [path]
   Reason: File not found or not readable
   Fix: Check file exists at the path above
   ```
4. Never silently fall back to generic behaviour
5. Never proceed without showing the confirmation block first

If you ask for a skill and **don't** see its block, the skill didn't load — say so
rather than accepting a generic answer.

---

## Skill vs subagent

| | Skill | Subagent |
|---|---|---|
| Shape | Instructions applied **in the current session** | A **delegated multi-step task** |
| Model line | No `Recommended model` in the block | **Has** `💡 Recommended model` |
| Use when | You want Claude to *behave a certain way* | You want a *pipeline executed* |
| Example | "review this before I push" | "onboard new bot" |

Rule of thumb: if it ends with an opinion or a report → skill. If it ends with
generated files → subagent.

---

## Helper scripts

Two scripts in `.claude/scripts/` back the access skills. Both take auth from
your own credentials, never a shared secret, and both work in containers:

| Script | Covers | Auth |
|---|---|---|
| `jira_bug_helper.py` | Jira search / get / create (dedup + bug filing) | `JIRA_EMAIL` + `JIRA_API_TOKEN` |
| `github_helper.py` | PR metadata + file lists, CI run triage, raw API | borrows `gh auth token` |

## Adding a new skill

1. **Create** `.claude/skills/<kebab-case-name>.md` following the house format:
   ```markdown
   # Skill: <Title>
   # <one-line purpose>
   # Team: Himanshu, Vi, Joseph, Nikhil

   ## Activation Confirmation
   When this skill is triggered, before doing anything else,
   output exactly this:

     ✅ SKILL LOADED: <name>
     📁 Source: .claude/skills/<name>.md
     🎯 Mode: <Mode>
     ─────────────────────────────────────
     <one-line ready prompt>

   ## Purpose
   ## Trigger Phrases
   ## <content sections>
   ## OUTPUT FORMAT
   ```
2. **Register it** in `.claude/CLAUDE.md` under `## Active Skills For This
   Project`. **Skills that aren't registered there don't fire on trigger
   phrases** — the loading rules only match against that list.
3. **Check for trigger collisions** against every phrase in this README.
4. **Add a row** to the table above.

Keep trigger phrases in the natural words you'd actually type. `"run it in uat"`
is a trigger because that's what someone genuinely said.

---

## Why the token skills exist

Measured across 3 real sessions in this project — **919,622 tokens** of text tool
output:

| Tool | Tokens | Calls | Avg |
|---|---|---|---|
| Read | 318,600 | 131 | 2,432 |
| Bash | 221,600 | 543 | 408 |
| TaskOutput | 104,423 | 46 | 2,270 |
| Sheets / Confluence / Jira | 173,627 | 38 | 4,569 |

Avoidable waste, all of it real:
- `results.csv` read twice (15,451 each); `run_argo_pipeline_tests.py` read three times
- 168 of 543 Bash calls opened with a redundant `cd`; 60 were pure `echo "==="`
- The same Sheets range fetched twice, twice over
- Confluence read as `html` (11,010 tok) where `markdown` would do

One correction worth remembering: **base64 in a transcript is not token cost.**
Images are capped at 1568px, so a 1920×1080 screenshot is ~1,844 tokens — not the
77k its base64 suggests. Text is the thing to optimise. Screenshots still deserve
the ≤2 rule, but they were never the main cost.

---

## Quick reference

```
Investigating something big?   → "token-lean"
Test failed and you're unsure? → "triage this test failure"
About to run a test locally?   → "run this test locally"
Pipeline red?                  → "triage this ci failure"
Need a Jira ticket or page?    → "get this jira ticket" / "read this confluence page"
Need a PR or CI run?           → "get this pr" / "check this run"
About to push?                 → "pre-push review this"
Need to tell the team?         → "slack this"
Just landed a major PR?        → "document this pr in confluence"
```

## Standing defaults (no trigger needed)

Some practices are default behaviour via `.claude/CLAUDE.md`, not skills you
invoke — check there before assuming you need a trigger phrase:

- **Atlassian access** → REST with your own token, not MCP (`## Atlassian Access`)
- **GitHub access** → local git for diffs, `github_helper.py`, `gh`; MCP disabled (`## GitHub Access`)
- **AWS config** → `os.getenv()` for region/bucket/model, secrets via Secrets Manager
- **CI/CD** → explicit browser teardown, Docker-safe paths, `utcnow()` for S3 paths
