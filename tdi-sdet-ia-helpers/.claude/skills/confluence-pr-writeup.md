# Skill: Confluence PR Write-up
# Document what a major PR actually changed, as a Confluence page.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: confluence-pr-writeup
  📁 Source: .claude/skills/confluence-pr-writeup.md
  🎯 Mode: Confluence PR Write-up
  ─────────────────────────────────────
  Which PR, and who is the audience — the test team or wider?

## Purpose
After a major PR lands, someone has to explain it to people who will never read
the diff. That write-up happens often enough to be worth a fixed shape: pull the
facts from the PR and the code, not from memory, and publish it the same way
every time.

## Trigger Phrases
- "document this pr in confluence"
- "write this up in confluence"
- "create a confluence page for this"
- "document what we did"

---

## RULE 1 — Gather facts from the PR, never from recall

Start from the actual change. A write-up built from conversation memory drifts.

```bash
# metadata + changed files (patches stripped)
python .claude/scripts/github_helper.py pr <N> --files

# and the real diff, from the merge base — never from origin/master
git fetch origin master
git fetch origin pull/<N>/head:refs/remotes/pr/<N> --force
MB=$(git merge-base origin/master refs/remotes/pr/<N>)
git diff --stat "$MB" refs/remotes/pr/<N>
```

Cross-check your local `--shortstat` against GitHub's reported additions/
deletions before writing a single line. If they disagree the base is stale —
see `github-access.md`. Publishing numbers from a stale base means publishing
someone else's merged work as your own.

## RULE 2 — Confirm the destination before publishing

Publishing is outward-facing and effectively irreversible: it notifies watchers
and gets indexed. **Always ask before creating a page in a team space**, even
when told to "just publish it".

| Audience | Destination |
|---|---|
| Personal draft / notes / not-yet-shared | Nikhil's personal space, `isPrivate=true` |
| Team-facing standard or announcement | the relevant team space — **ask which** |

Default to the private personal space when the intent is ambiguous. Moving a
private draft into a team space later is trivial; un-announcing a page is not.

State honestly that Confluence/org admins retain platform-level access to
private pages regardless.

## RULE 3 — REST for reads, MCP for authoring

Per `## Atlassian Access` in CLAUDE.md: reads, CQL searches and simple text
updates go over REST with a personal token. **Authoring a rich page is the
documented exception** — panels, tables, status lozenges and layouts are easy to
corrupt by hand, and version-bumping on update has to be exact.

Say which you are using and why. If the person you are working with has asked to
avoid MCP entirely, then REST is the constraint — build the body as `storage`
format and accept that macros need more care:

```bash
# create (v2)
curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -X POST \
  -H "Content-Type: application/json" \
  "$JIRA_BASE_URL/wiki/api/v2/pages" \
  -d @/tmp/page.json

# update — version.number must be CURRENT + 1
CUR=$(curl -sS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" \
  "$JIRA_BASE_URL/wiki/api/v2/pages/<ID>" | jq -r '.version.number')
```

One-time setup if `JIRA_API_TOKEN` is unset: see `atlassian-rest-access.md`.
Never ask anyone to paste a token into chat — have them export it themselves.

---

## PAGE STRUCTURE — follow this order

```
Title:  <Area>: <what changed>          e.g. ".claude/ tooling: skills for token-lean work"

1. Why this exists            2-4 sentences. The problem, in the reader's terms.
                              No "this PR improves..." framing.

2. What changed               A table. One row per component, not per file.
                              Files belong in the PR, not here.

3. What it does for you       The adoption section — the reason anyone reads on.
                              Concrete: "type this, get that." Per-role if the
                              audience is mixed.

4. Measured impact            Only numbers you actually measured. If a figure is
                              an estimate, label it. Never invent a percentage.

5. How to start               Copy-pasteable. Setup steps that a teammate can
                              run without asking a follow-up question.

6. Known gaps / follow-ups    Real limitations, carried over from the PR review.
                              A page with no gaps section reads as marketing.

7. Links                      PR, source files, related pages. Link, don't
                              duplicate — the diff is the source of truth.
```

## STYLE — same register as `slack-writer`

- Technical precision: exact file paths, command names, trigger phrases
- No padding, no "leveraging", no "seamlessly", no corporate framing
- Tables over prose for anything enumerable
- Active voice, present tense
- If the reader has to act, put the exact command in a code block
- Quantify or drop it — "significantly faster" says nothing
- Credit the team by name where work was shared

## CONTINUITY — connect to what the team already heard

Check whether this topic was already presented (offsite decks, prior pages, a
Slack thread). If so, **frame the write-up as continuation, not novelty** —
reuse the existing vocabulary and structure so it reads as the next chapter
rather than a competing framework. Adoption follows familiarity.

---

## BEFORE PUBLISHING — checklist

```
[ ] Facts pulled from the PR/diff, not from memory
[ ] Local stat cross-checked against GitHub's numbers
[ ] Destination space + privacy confirmed by a human
[ ] Every number either measured or explicitly labelled an estimate
[ ] Setup commands actually run at least once
[ ] Known gaps section present and honest
[ ] PR linked
```

## AFTER PUBLISHING

Report:

```
PUBLISHED
─────────
Page   : [title]
Space  : [space]  ·  private: [yes/no]
URL    : [url]
Source : PR #[n]
```

Then offer — do not do unprompted — a Slack announcement via `slack-writer`,
and ask whether to move a private draft into a team space.
