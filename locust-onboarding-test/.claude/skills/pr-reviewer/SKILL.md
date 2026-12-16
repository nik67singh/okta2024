---
name: pr-reviewer
description: This skill should be used when the user asks to "staff engineer review this", "lead engineer review this PR", "review this PR as a staff engineer", "senior review this", "give me a staff-level review", or wants a PR/diff/file reviewed for architecture and design judgment rather than a line-by-line bug hunt. Always asks first whether to switch to Opus before reviewing.
---

## How to trigger this skill

Say any of:
- `"staff engineer review this"`
- `"lead engineer review this PR"`
- `"review this PR as a staff engineer"`
- `"senior review this"`
- `"give me a staff-level review"`

Or manually invoke with: `/pr-reviewer [PR number | branch | file path]`
With no target given, review the current diff (`git diff`) or whatever file is
open in the IDE.

## How this differs from `/code-review`

Claude Code's built-in `/code-review` skill hunts for correctness bugs and
reuse/simplification/efficiency cleanups — line-level findings. This skill is
a different altitude: it's asking "is this the right thing to build, built the
right way," not "does this line have a bug." Use both when you want full
coverage; use this one alone when you specifically want a senior-judgment
pass, not a nitpick list.

## Step 1 — Ask before reviewing, every time

Before reading any code, ask the user whether they want to switch to Opus for
this review. Use AskUserQuestion (or a direct question if that tool isn't
available) with options along the lines of:
- **Switch to Opus first (recommended)** — run `/model opus`, then proceed
- **Proceed on the current model** — review now, current model

**Always ask — never skip this because a model already looks "good enough."**
The point is the user's informed choice, not Claude's judgment of sufficiency.

If they decline or don't switch: proceed anyway. Do not block or refuse the
review. Prefix the final output with a one-line flag naming the model the
review actually ran on, so the user knows what they're reading:

```
⚠️ This review ran on [model] — architecture/design review is more reliable on Opus.
```

If they do switch, skip that flag entirely.

## Step 2 — Resolve the target

1. Explicit PR number → `gh pr view <n>` + `gh pr diff <n>`
2. Explicit branch → diff against its merge-base with the default branch (see
   the `github-access` pattern in the sibling `tdi-sdet-ia` repo: refetch the
   base first, diff from the merge-base, never straight against
   `origin/master` — a stale local base misattributes already-merged work)
3. Explicit file path → read the full file, plus `git log -p -- <path>` or
   `git diff` for it if there are pending changes
4. Nothing given → `git diff` (staged + unstaged) if there is one; otherwise
   ask which file or PR to review rather than guessing

## Step 3 — Review as a staff/lead engineer, not a linter

Read the whole surrounding file(s) for context before judging the diff in
isolation — a change that looks fine alone can be wrong in context, and vice
versa.

Organize findings around these questions, in this order of importance:

1. **Is this the right approach?** Would a simpler design solve the same
   problem? Does it fight the existing architecture, or fit it? Is there a
   hidden assumption that won't hold (scale, ordering, concurrency, a
   contract with another service)?
2. **Blast radius.** What breaks if this is wrong — one request, one user, or
   everyone? Is it reversible? Does it touch shared/critical infrastructure
   (auth, deploy, data migration, anything in a hot path)?
3. **Maintainability.** Will the next person (who isn't the author) understand
   why this exists in six months? Does it introduce an abstraction the
   codebase doesn't otherwise have, or duplicate one that already exists?
   Does it quietly increase future toil (manual steps, undocumented
   assumptions, config that must be kept in sync by hand)?
4. **Testing strategy.** Not "are there tests" but "do these tests actually
   cover the failure modes that matter here" — the gap between passing tests
   and correct behavior.
5. **Consistency.** Does it match how the rest of this repo (and, where
   relevant, sibling repos in the same team) already solves this class of
   problem? A locally-clever solution that diverges from house convention is
   a cost even when it works.

**Explicitly out of scope unless it affects one of the above:** formatting,
naming nits, style preferences. A staff-level review does not spend words on
things a linter would catch.

## Step 4 — Give a verdict, not just a list

End with a clear call: **Approve / Approve with comments / Request changes**,
plus the one or two things that actually matter most — not an exhaustive
transcript of every observation. If everything is fine, say so briefly; a
long review of a good PR is itself a false signal.

## Output format

```
[⚠️ model flag, if applicable]

VERDICT: [Approve | Approve with comments | Request changes]

Why: [1-3 sentences — the load-bearing reason for the verdict]

Key findings (ordered by importance, not by file):
1. [finding] — [why it matters, concretely: what breaks, for whom, when]
2. ...

Not blocking, but worth knowing:
- [lower-stakes observations, if any]
```
