---
name: studio-release-review
description: Lists the Studio changes between a studio-v* release tag (the latest UAT or PROD tag, or a tag you give) and origin/main in okta-one, grouped by developer. Writes one bullet per commit (hash + one or two lines) for the developers to review.
argument-hint: "[UAT|PROD|studio-vX.Y.Z]"
---

# Studio Release Review Workflow

Use this skill to make a Studio release review list that the user can forward
to the developers. It works like `release-review`, but for Studio:

- Studio has its own tags: `studio-vX.Y.Z` (PROD) and `studio-vX.Y.Z-rcNN` (UAT).
- Studio has its own pipeline file, `Studio/cicd/ci.yaml`. The repo-root
  `cicd/ci.yaml` and `libs/` are not part of the Studio release.
- `scripts/analyse-release-status.sh` does not know these tags, so this skill
  selects the base tag with `git` directly.

## 1. Resolve the argument

- A tag name (for example `studio-v1.0.22`): use it as the base tag.
- `UAT`: the base tag is the latest `studio-v*-rc*` tag.
- `PROD`: the base tag is the latest `studio-v*` tag without `-rc`.
- The argument can be in any case. If the user gave nothing and the request
  does not make it clear, ask with AskUserQuestion. Do not guess between UAT
  and PROD.

## 2. Prepare the repo

Run these from the repo root (`git rev-parse --show-toplevel`). Stop if
`Studio/cicd/ci.yaml` does not exist; this skill is for okta-one.

```bash
git fetch --tags origin
git ls-remote origin refs/heads/main
git rev-parse --short origin/main
git tag -l 'studio-v*' --sort=-v:refname | head -10
```

- `git fetch --tags` can fail on one tag with "would clobber existing tag".
  The other refs are still updated. Check that `origin/main` matches the
  `ls-remote` hash, then continue and mention the failed tag in one line at
  the end. Do not delete or force-update local tags without approval.
- Compare against `origin/main`, not `HEAD`. The user does not need to check
  out main. If they ask for `HEAD` instead, use `HEAD` and name its branch in
  the header.
- Pick the base tag from the tag list (step 1). Run
  `git log -1 --format='%h %ad %s' --date=short <base_tag>` to get its commit
  and date for the header. If the tag does not exist, stop and show the list.

## 3. Collect the commits

```bash
git log --no-merges --format='%h%x09%an%x09%ae%x09%ad%x09%s' --date=short <base_tag>..origin/main -- Studio/
git log --no-merges --format='%h %an %s' <base_tag>..origin/main -- Studio/cicd/ci.yaml
git diff <base_tag> origin/main -- Studio/cicd/ci.yaml
```

- Use `--no-merges`. Squash merges are normal commits, so they are in the list.
- If one person has two author names, put them in one group: use the same
  email, or names that are clearly the same person.
- If the list is empty, say so and stop.

## 4. Read each change

Write each description from the diff, not only from the commit subject.
Subjects such as "Btgai 4046: ..." or "fix" do not say what changed, and some
commit bodies are copied from another PR and do not match the diff.

```bash
git show --stat=150 --format='%B' <hash> -- Studio/
git show --format= <hash> -- <main files>
```

- For a large diff, read the stat, the commit body, and the main files only.
- For `Studio/cicd/ci.yaml`, give the keys, values, and environments that
  changed, for example "sets `SSRF_ALLOWLISTED_HOST_PORTS` on dev, uat and
  prod".
- Studio commits can also change files outside `Studio/`, and these ship
  through other pipelines. For each commit, check:

  ```bash
  git show --stat=150 --format= <hash> | grep -v ' Studio/'
  ```

  Call out in bold any `db/migrations/versions/*`, `backend/agent/*`, `api/*`
  or repo-root `cicd/ci.yaml` change, with the file name.
- Say clearly when a change affects prod or needs a deploy step: a new
  migration, a new secret or env var (for example a new `*_KEY`), a model
  change, a flag that is now on, a new admin-only API, or a change to the
  allowlist, RBAC, or replicas.
- Get the PR number (`#1234`) and the Jira keys (`BTGAI-1234`, `DPE-123`)
  from the subject or the body.
- If there are more than about 25 commits, you can send groups of commits to
  subagents. Give each one the hashes and the rules in this section.

## 5. Write the output

Make one block that the user can copy and forward. Do not add analysis,
recommendations, or a summary table, unless the user asks for it.

```markdown
**Studio release review: <base_tag> → main**
Compared with `origin/main` `<short hash>`:
- `Studio/` (including `Studio/cicd/ci.yaml`) since `<base_tag>` (`<tag hash>`, <date>). <N> commits.

**<Developer name>**
- `<hash>` (#PR, TICKET): <What changed, in one or two lines.>
- `<hash>`, `<hash>` (TICKET): <One bullet for related commits that do the same change.>

**<Next developer>**
- ...

Not included: <failed tag fetch, or anything you did not check>.
```

Rules:

- Sort the developers by number of commits, most first. Inside a group, put
  the newest commit first.
- Use the short hash from `git log`.
- Use one bullet for each commit. Put commits in one bullet only when they
  are steps of the same change (for example, a fix and its follow-up fix).
- Each bullet is one or two lines. Start with a verb, use the present tense,
  and use the file, flag, endpoint, and env names from the diff.
- If a later commit reverts an earlier one, say that in the later bullet.
- After the block, list in one or two lines the deploy-time items: migrations
  and agent/api changes outside `Studio/`, and new secrets or env vars.
- Leave the "Not included" line out if there is nothing to put in it.
