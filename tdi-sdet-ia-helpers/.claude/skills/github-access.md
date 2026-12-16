# Skill: GitHub Access
# Reach GitHub via local git, gh, or a token — the MCP server is disabled.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: github-access
  📁 Source: .claude/skills/github-access.md
  🎯 Mode: GitHub via git / gh / token REST
  ─────────────────────────────────────
  What do you need — a PR, a CI run, or something else?

## Purpose
The GitHub MCP server was **disabled in Aug 2026**: ~47 tool schemas loaded on
every request to service 4 calls in 3 sessions, while `gh` was already used 5×
more. Everything needed is covered by local git, `gh`, or
`.claude/scripts/github_helper.py`.

## Trigger Phrases
- "github via rest"
- "get this pr"
- "list the failed jobs"
- "check this run"

Repo: `atko-bt/tdi-sdet-ia` · default branch **`master`** · runner `bt-arc-runner-set`

---

## THE HIERARCHY — pick the cheapest tool that answers the question

### 1. Local git — for anything about code content
If the repo is cloned (it is), git is free, offline, and greppable. **Never fetch
a diff over the API.**

```bash
# 1. ALWAYS refetch the base first — a stale local base is the #1 way to get a
#    PR review wrong (see "Diff from the merge base" below)
git fetch origin master

# 2. Any PR becomes a local ref
git fetch origin pull/<N>/head:refs/remotes/pr/<N> --force

# 3. Diff from the MERGE BASE, never from origin/master directly
MB=$(git merge-base origin/master refs/remotes/pr/<N>)
git diff --numstat "$MB" refs/remotes/pr/<N>            # per-file +/-
git diff "$MB" refs/remotes/pr/<N> -- path/to/file.py   # the real diff
git log --oneline "$MB"..refs/remotes/pr/<N>            # commits
git show refs/remotes/pr/<N>:path/to/file.py            # file at PR head
```

Measured: the MCP file listing for one 84-file PR returned **613,939 chars and
overflowed**. `git diff --numstat` returns the same information in **~5 KB**.

### Diff from the merge base, and cross-check the stat

`git diff origin/master <pr-ref>` is **not** what GitHub shows you. GitHub diffs
against the **merge base** of head and base. Those differ whenever master has
moved on since the branch diverged — which is most of the time.

This is not theoretical. Reviewing PR 121 (`+20 −19`, one file) against a local
`origin/master` that was 1 commit stale produced a **141-insertion diff spanning
9 apparent changes** — cron restructuring, dev→uat default flips, a 30/day test
rotation, a `uv pip install` retry loop. None of it belonged to PR 121. It was
PR 120's work, which had merged into master in the meantime. Reporting that as
"undocumented changes in this PR" would have been a completely wrong review of
someone's one-line fix.

**Cheap tripwire — always run it.** Compare your local stat against GitHub's
reported numbers:

```bash
python .claude/scripts/github_helper.py pr <N> --json \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print('github:',d['additions'],'+/',d['deletions'],'-',d['changed_files'],'files')"
git diff --shortstat "$MB" refs/remotes/pr/<N>
```

If those two disagree, **your base is wrong** — refetch and recompute the merge
base before reading a single line of the diff. Do not rationalise the difference.

Related: when a long-lived branch's earlier PR has already merged, the branch can
look enormous against an old base while its actual contribution is tiny. Check
whether the previous PR landed:

```bash
git merge-base --is-ancestor refs/remotes/pr/<OLD-N> origin/master \
  && echo "PR <OLD-N> is already in master"
```

### 2. `github_helper.py` — for PR metadata and CI triage
```bash
# PR metadata — ~75 tokens
python .claude/scripts/github_helper.py pr 120

# + changed-file list, patches stripped  (~1.9k tok vs 613k chars via MCP)
python .claude/scripts/github_helper.py pr 120 --files

# Recent runs of one workflow
python .claude/scripts/github_helper.py run --workflow okta-one-ui-tests.yml --limit 8

# One run: failed jobs + which steps failed
python .claude/scripts/github_helper.py run 32222279622

# + the failure-signal lines from each failed job's log  (~780 tok)
python .claude/scripts/github_helper.py run 32222279622 --log --log-lines 40

# Any endpoint; pipe to jq yourself
python .claude/scripts/github_helper.py api repos/atko-bt/tdi-sdet-ia/labels --paginate
```

Flags work **after** the subcommand: `--repo`, `--token`, `--json`, plus
`--grep` on `run` to override the failure-signal regex.

Two things it does that plain `gh` doesn't:
- **Strips `patch`** from file listings — the reason the MCP call was unusable
- **Runs without `gh`** — our Docker/ECS containers don't have the CLI, they do
  have `requests` and a token

`--log` extracts lines matching failure signal (`##[error]`, `FAILED`,
`N failed`, `Traceback`), **not** a tail. A tail is useless here: the failing
step usually sits mid-run, so the last lines are post-job cleanup.

### 3. `gh` — for interactive work at a terminal
Shorter than the script when you're local and just looking:
```bash
gh pr view 120 --json number,title,state,additions,deletions,changedFiles
gh pr diff 120 --name-only
gh run view <id> --log-failed | tail -40
gh run list --workflow okta-one-ui-tests.yml --limit 8 \
  --json conclusion,createdAt,headBranch --jq '.[] | "\(.conclusion)\t\(.createdAt)\t\(.headBranch)"'
gh issue list --limit 20 --json number,title,state
gh search code --repo atko-bt/tdi-sdet-ia "asyncio_mode"
```

---

## AUTH

Nothing to set up if `gh auth login` has been run — `github_helper.py` calls
`gh auth token` to borrow the stored token. Resolution order:

1. `--token`
2. `GITHUB_TOKEN`
3. `GH_TOKEN`
4. `gh auth token` ← normal path
5. Hidden interactive prompt

Never print, echo, or write the token anywhere.

**Scope caveat:** the current token carries `gist, read:org, repo` — **no
`workflow`**. Reading runs, jobs and logs works. **Dispatching or re-running a
workflow will 403.** Fix with:
```bash
gh auth refresh -s workflow
```

---

## WHAT WENT AWAY WITH THE MCP SERVER

Be straight about this rather than pretending nothing was lost. Two capabilities
have no `gh` equivalent — both used **zero** times:

| Lost | Substitute |
|---|---|
| Copilot coding agent (`assign_copilot_to_issue`, `create_pull_request_with_copilot`, `request_copilot_review`) | none — we use Claude Code |
| `run_secret_scanning` (scan arbitrary content) | `gitleaks` or `trufflehog` locally |

If either is genuinely needed, say so rather than improvising — re-enabling the
server is a deliberate decision, not something to work around silently.

Also worth knowing: `list_workflows` existed in earlier sessions but had vanished
from the MCP toolset by August. MCP surfaces drift; `gh` is versioned.

---

## WRITES — always confirm first

Anything that creates or modifies something on GitHub is outward-facing and
visible to the team. Confirm before running, even when asked to "just do it":

- `gh pr create` / `gh pr merge` / `gh pr review`
- `gh issue create` / `gh issue close`
- any `POST`/`PATCH`/`PUT` through `api`

For committing files, use **local git** — never a remote file-write API. Remote
writes bypass pre-commit hooks, produce no local history to inspect, and skip the
`prepush-to-pr` flow entirely. In a test framework where the pre-push gate is the
whole point, that's a correctness problem, not just a style preference.

---

## OUTPUT FORMAT

```
GITHUB
──────
TARGET : [PR #N | run id | endpoint]
TOOL   : [local git | github_helper.py <cmd> | gh <cmd>]
RESULT : [the narrow answer]
COST   : ~[tokens]
```

On 401, report "token missing/expired — `gh auth status`" rather than retrying
with different syntax. On 403 with a workflow action, report the missing
`workflow` scope.
