---
name: release-review
description: Lists the changes between the latest release tag for an environment (UAT or PROD) and HEAD in okta-one, grouped by developer. Uses scripts/analyse-release-status.sh to select the tags and paths, then writes one bullet per commit (hash + one or two lines) for the developers to review.
argument-hint: "[db|ui|agent|api] [UAT|PROD]"
---

# Release Review Workflow

Use this skill to make a release review list that the user can forward to the
developers. The script `scripts/analyse-release-status.sh` selects the base
tags and the paths, so the comparison is the same every time. You only write
the descriptions.

## 1. Resolve the arguments

- **prefix**: `db`, `ui`, `agent`, `api`, or none. No prefix means the full
  release (`v*` tags, whole repo).
- **env**: `UAT` (tags that end in `-rcN`) or `PROD` (tags without `-rc`).
  Default: `UAT`.
- The arguments can be in any order and in any case.
- If the user did not give a prefix or env, and the request does not make it
  clear, ask with AskUserQuestion. Do not guess between UAT and PROD.

## 2. Prepare the repo

Run these from the repo root (`git rev-parse --show-toplevel`). Stop if
`scripts/analyse-release-status.sh` does not exist; this skill is for okta-one.

```bash
git fetch --tags --quiet origin
git branch --show-current
git rev-parse HEAD origin/main
```

The script compares against `HEAD`. If `HEAD` is not `origin/main`, tell the
user which branch and commit `HEAD` is on and ask whether to continue or to
update first. Do not pull, reset, or check out without approval.

## 3. Run the script

Always give all arguments, so the script never shows its interactive menu:

```bash
scripts/analyse-release-status.sh <prefix> 5 <UAT|PROD>
```

For the full release, leave out the prefix: `scripts/analyse-release-status.sh 5 PROD`.

From the output, record each `== ...` section and its base tag:

| Prefix | Sections | Base tag |
|---|---|---|
| none | whole repo | latest `v*` tag for the env |
| db / ui / agent / api | service path (`db/`, `frontend/`, `backend/agent/`, `api/`) | latest `<prefix>-v*` tag for the env |
| | shared dirs (`sharedDirs` in `cicd/ci.yaml`, usually `libs/`) | same service tag |
| | `cicd/ci.yaml` | latest full `v*` tag for the env |

The `cicd/ci.yaml` section can have a different base tag from the service
section. Keep each section's own base tag. If a section has no commits, say
so in the output.

If the script prints "No <ENV> tags found for '<prefix>-v*'", the service has
no tags of its own yet. Tell the user, then use the fallback: run the script
for the full release (`scripts/analyse-release-status.sh 5 <ENV>`) to get the
latest full `v*` tag, and use that tag as the base for the service path, the
shared dirs, and `cicd/ci.yaml`. Say in the output header that the service
section uses the full release tag.

If the script prints "Uncommitted changes", leave them out of the list and
mention them in one line at the end.

## 4. Collect the commits

For each section, list the commits with their authors. Use the section's
base tag and paths exactly as the script used them:

```bash
git log --no-merges --format='%h%x09%an%x09%ae%x09%ad%x09%s' --date=short <base_tag>..HEAD -- <paths>
```

- Use `--no-merges`. The commits that a merge brings in are in the list.
- A commit can be in more than one section, for example `backend/agent/` and
  `cicd/ci.yaml`. List it one time, and describe the change in all of its
  sections in the same bullet.
- If one person has two author names, put them in one group: use the same
  email, or names that are clearly the same person.

## 5. Read each change

Write each description from the diff in the section's paths, not only from
the commit subject. Subjects such as "Btgai 3447 akash" or "fix" do not say
what changed.

```bash
git show --stat --format='%B' <hash> -- <paths>
git show --format= <hash> -- <paths>
```

- For a large diff, read the stat, the commit body, and the main files only.
- For `cicd/ci.yaml`, give the keys, values, and environments that changed,
  for example "sets `ENABLE_REASONER_ASK_USER` to `true` on prod".
- Say clearly when a change affects prod: a model change, a flag that is now
  on, or a change to the allowlist, secrets, or replicas.
- Get the PR number (`#1234`) and the Jira key (`BTGAI-1234`) from the subject
  or the branch name in the merge commit, if they are there.
- If there are more than about 25 commits, you can send groups of commits to
  subagents. Give each one the hashes, the paths, and the description rules
  in this section.

## 6. Write the output

Make one block that the user can copy and forward. Do not add analysis,
recommendations, or a summary table, unless the user asks for it.

```markdown
**<Label> release review: <ENV>**
Compared with HEAD `<short hash>` (<branch>):
- `<service path>` and `<shared dirs>` since `<service tag>`
- `cicd/ci.yaml` since `<full tag>`

**<Developer name>**
- `<hash>` (#PR, TICKET): <What changed, in one or two lines.>
- `<hash>`, `<hash>` (TICKET): <One bullet for related commits that do the same change.>

**<Next developer>**
- ...

Not included: <uncommitted changes, or sections with no commits>.
```

Rules:

- Sort the developers by number of commits, most first. Inside a group, put
  the newest commit first.
- Use the short hash from `git log`.
- Use one bullet for each commit. Put commits in one bullet only when they
  are steps of the same change (for example, the same flag on UAT and then
  on PROD, or a fix and its follow-up fix).
- Each bullet is one or two lines. Start with a verb, use the present tense,
  and use the file, flag, and env names from the diff.
- If a later commit reverts an earlier one, say that in the later bullet.
- If a commit's author is not the person who merged it, give the merger in
  brackets after the developer name, for example `(merged by X in <hash>)`.
- Leave the "Not included" line out if there is nothing to put in it.
