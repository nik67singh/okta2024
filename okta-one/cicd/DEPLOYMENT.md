# Deploying okta-one (dev, uat, prod)

A quick, developer-facing guide to shipping okta-one. For the full CI/CD
contract and platform internals, see [`README.md`](./README.md) in this
directory.

okta-one deploys through the DevProd platform pipeline
(Argo Workflows → ArgoCD → EKS). You don't run deploy commands by hand —
**deploys are driven by git**.

| Target | Trigger | What ships | Commit must be |
|---|---|---|---|
| dev | merge to `main` | Only services whose files changed (`api`, `frontend`, `agent`) | — |
| uat | tag `vX.Y.Z-rcN` | **All** services (full snapshot of that commit) | `main` tip, **or** a commit on a `release/*` / `hotfix/*` branch that is **not** already on `main` |
| prod | tag `vX.Y.Z` | **All** services (full snapshot; prefers promoting the matching UAT RC) | On `main` (tip or ancestor), **or** a `release/*` / `hotfix/*` branch |
| uat / prod, **one service** | tag `<prefix>vX.Y.Z-rcN` / `<prefix>vX.Y.Z` | **Only that service.** Everything else stays on its last-deployed image. See [Per-service deploys](#per-service-deploys-ui-v-api-v-agent-v-db-v) | Same as uat / prod above |

| Prefix | Ships | Notes |
|---|---|---|
| `ui-` | `frontend` | No DB, so never schema-checked |
| `api-` | `api` | **Blocked** if the commit has `middleware` DB migrations not yet in that env. Ship `db-` first |
| `agent-` | `agent` (and its queue tier) | **Blocked** if the commit has `agent` DB migrations not yet in that env. Ship `db-` first |
| `db-` | **DB migrations only** (both DBs, including Studio's tables) | No app images. The only scoped tag that runs alembic |

`N` in `-rcN` is one or more digits (`-rc1` and `-rc01` both work). Prefer
`-rc01` style to match existing tags.

Studio (`studio-v*`) is a **different product** in this repo, not a Dex
frontend tag. Do not use `studio-v*` for okta-one UI. Studio's tables are
migrated by okta-one's `db/`, so a Studio release can be blocked until okta-one
ships `db-v*`. See [Studio releases and the shared DB](#studio-releases-and-the-shared-db).

**Migrations only run on a full `v*` tag or a `db-v*` tag.** A `ui-`, `api-` or
`agent-` tag never runs alembic. See [Database migrations](#database-migrations-db-v).

### Which section do I need?

| I want to… | Go to |
|---|---|
| Ship what's on `main` to dev | [Deploy to dev](#deploy-to-dev) |
| Ship all of `main` to uat, then prod | [Deploy to uat](#deploy-to-uat) → [Deploy to prod](#deploy-to-prod) |
| Ship **only some** of the changes on `main` to uat | [Selective UAT release](#selective-uat-release--shipping-only-some-of-main) |
| Ship **one service** (UI, api, or agent) without the others | [Per-service deploys](#per-service-deploys-ui-v-api-v-agent-v-db-v) |
| Ship **DB migrations** on their own, or an api/agent change that needs one | [Database migrations](#database-migrations-db-v) |
| Get past "contains migrations not yet deployed" | [If your tag is blocked](#if-your-api-or-agent-tag-is-blocked-by-the-schema-check) |
| Ship a Studio release that needs a new `studio_*` table | [Studio releases and the shared DB](#studio-releases-and-the-shared-db) |
| Fix prod urgently without taking everything on `main` | [Prod hotfix](#prod-hotfix-when-you-cannot-wait-for-main) |

---

## Deploy to dev

1. Open a PR against `main`. The PR pipeline runs lint + a dry build for each
   changed service.
2. Merge to `main`.
3. The pipeline automatically builds each **changed** service
   (`api`, `frontend`, `agent`), pushes the image to ECR, and ArgoCD syncs it
   to the **dev** cluster.
4. Rollout to dev is instant.

➡️ **Merge to `main` = live in dev.** Verify at <https://one.dev.atko.ai>.

---

## Deploy to uat

A UAT tag is a **full release snapshot**: the pipeline builds and deploys
`api`, `frontend`, and `agent` from that commit, even if only one of them
changed. The tagged commit **must be the current `origin/main` tip** — an
older commit on main is rejected (so a stale local checkout cannot ship, and
cannot rebuild an old SHA into shared ECR).

> **Only want *some* of what has accumulated on `main`?** There is a supported
> path — see [Selective UAT release](#selective-uat-release--shipping-only-some-of-main)
> below. Do **not** try to achieve it by tagging an older commit on `main`: that
> is rejected, and it would not work anyway, because every commit's tree contains
> all of its ancestors.

### Step 1 — Check the current tags FIRST (do not skip)

Before cutting a new tag, look at where the repo currently is so you pick the
**next** version and don't collide with or regress an existing tag:

- In the browser: <https://github.com/atko-bt/okta-one/tags>
- Or from your clone:

```bash
git fetch --tags
for p in '' ui- api- agent- db-; do
  echo "== ${p:-full }v*"; git tag --list "${p}v*" --sort=-v:refname | head -n 5
done
```

`'v*'` does **not** list `ui-v*`, `api-v*`, `agent-v*` or `db-v*` tags, so check
every prefix. Each prefix has its own version line.

Decide your new tag based on what's already there:

- Same release line, next candidate → bump the `-rcN`
  (e.g. latest is `v1.4.0-rc01` → cut `v1.4.0-rc02`).
- New release line → bump `MAJOR.MINOR.PATCH` and start at `-rc01`
  (e.g. latest is `v1.3.2` → cut `v1.4.0-rc01`).

> If you tag a version that already exists, or one lower than what's live,
> the promotion will be wrong. Always confirm the current tags before tagging.

### Step 2 — Confirm dev is healthy

Make sure the change you're promoting is already working in dev.

### Step 3 — Cut the release-candidate tag from current main

```bash
git fetch origin && git checkout main && git pull --ff-only origin main
git tag v1.4.0-rc01        # vX.Y.Z-rcN — use the next value from Step 1
git push origin v1.4.0-rc01
```

The pipeline builds all three services from that commit and promotes them to
the **uat** cluster via ArgoCD.

➡️ **Push a `vX.Y.Z-rcN` tag = promote all services to uat.** Verify at
<https://one.uat.atko.ai>.

---

## Selective UAT release — shipping only *some* of `main`

Use this when several changes have merged to `main` (so they are all live in dev)
but you only want **some** of them in uat — for example an urgent api fix, while
unfinished agent work also sits on `main`.

### Why a plain tag cannot do this

This is the part that trips people up, so it is worth being precise: **a git tag
selects a commit, and a commit's tree contains every one of its ancestors.**

```
main:  A ──> B ──> C ──> D ──> E        (last released = A)
                          ▲
                          └── the only commit you actually want
```

Tagging `D` does not ship "just D" — it ships `A+B+C+D`, because that is what `D`'s
tree *is*. There is no commit on `main` whose tree contains `A+D` but not `B+C`.
Tagging an older commit does not help either, and the pipeline rejects it.

So to ship a subset you have to **build a tree that does not exist yet**: start from
the last released commit and re-apply only the changes you want. That is a
cherry-pick onto a short-lived branch, and the pipeline supports tagging that
branch.

### The flow

```bash
git fetch origin --tags

# 1. Branch from the LAST RELEASED full v* tag — not from main.
#    A later full v* resets every service. If any service is ahead on a
#    per-service tag (ui-v*, api-v*, agent-v*), cherry-pick that commit onto
#    this branch (or accept rolling that service back to this v* snapshot). Do
#    not use a per-service tag as the branch point: its commit can include
#    changes to other services that never shipped.
git checkout -b release/DPE-1234-uat v1.3.2

# 1b. Keep every migration uat already has. A db-v* since v1.3.2 may have
#     applied revisions this branch doesn't contain, and alembic then fails.
#     See "Branching from an older tag" under Database migrations.
git checkout <last-migrated-tag> -- db/ && git commit -m "chore: keep applied migrations"

# 2. Cherry-pick only the commits you want, in the order they landed
#    (dependencies first). Which SHA to pass depends on how the PR landed — see below.
git cherry-pick <sha>            # squash, rebase commit, or one commit from a PR
git cherry-pick -m 1 <merge-sha> # whole PR, when <merge-sha> is a merge commit
git push -u origin release/DPE-1234-uat

# 3. Tag the BRANCH HEAD (not main) and push → deploys to uat
git tag v1.4.0-rc01 "$(git rev-parse origin/release/DPE-1234-uat)"
git push origin v1.4.0-rc01

# 4. Validate at https://one.uat.atko.ai

# 5. Promote the SAME commit to prod
git tag v1.4.0 "$(git rev-parse origin/release/DPE-1234-uat)"
git push origin v1.4.0

# 6. Keep the branch until the prod workflow has Succeeded, then delete it.
#    Tag pushes are async; deleting at push time can race the guard.
git push origin --delete release/DPE-1234-uat
```

### Which commit to cherry-pick

How the PR landed on `main` decides which SHA `git cherry-pick` will accept.

| How it landed | What to run |
|---|---|
| Squash | `git cherry-pick <squash-sha>`. That one commit is the whole PR. You cannot take part of it. |
| Rebase and merge | `git cherry-pick <sha> [<sha> ...]`. Each PR commit is its own SHA. Pick the ones you want, **in the order they landed** so dependencies apply. |
| Merge commit | `git cherry-pick -m 1 <merge-sha>` for the whole PR. To take only some of it, cherry-pick those individual commits and skip the merge SHA. |

`git cherry-pick <merge-sha>` with no `-m` fails before it creates a commit (`is a merge but no -m option was given`). `-m 1` means the diff against `main`, which is the PR. Nothing is tagged until that command has produced a commit on the `release/*` branch.

### Rules that matter

**Branch name must start with `release/` or `hotfix/`.** The pipeline resolves an
off-tip tag by looking for the commit on those two prefixes only — any other name
(`fix/*`, `releases/*`, `chore/*`, a bare name) is rejected.

The tagged commit has to be **on that branch and not already on `main`**. Tag the
branch head; that is the tree you just built. An earlier cherry-pick on the same
branch also resolves. The branch point itself does not: it is the last released
commit, which is on `main`, and an RC of an older `main` commit is still rejected.

The two prefixes have the **same acceptance rules**: both allow a UAT RC and a prod
tag. The workflow log is not the same. A `hotfix/*` match tells you to merge the
branch back to `main`. A `release/*` match tells you a pure cherry-pick needs no
merge-back. Pick the prefix that describes what you did, because that is the
reminder the next person will read.

| Prefix | Use it for | What the pipeline log says |
|---|---|---|
| `release/*` | a **planned** selective promotion — some of `main` to uat, then prod | cherry-picks already on `main` need no merge-back; port anything you authored on the branch |
| `hotfix/*` | an **urgent prod fix** authored on the branch, skipping what is sitting on `main` | merge the branch back to `main`, or the next full release regresses the fix |

**Do not delete the branch until the matching prod workflow has Succeeded.** The
guard finds the commit *via the branch* when validation **runs**, and tag pushes
are async. Deleting at push time can race the RC deploy or the later prod
promote.

**You do NOT need to merge a `release/*` cherry-pick branch back into `main`.** The commits you
cherry-picked are already on `main` — that is the premise of this section. The branch only
re-applies them onto the released baseline to produce a deployable tree. Merging it
back would be an empty merge that adds nothing but noise. A fix **authored on
`hotfix/*`** is the opposite case: that one does have to be merged back. See
[Prod hotfix](#prod-hotfix-when-you-cannot-wait-for-main).

> ⚠️ **One exception.** If you commit anything *new* on the branch — resolving a
> cherry-pick conflict differently, or fixing a bug found during UAT validation —
> that change exists **only** on the branch. Port it to `main` as well, or it ships
> to prod now and silently disappears at the next full release.

**Cherry-picks can conflict.** If a wanted commit depends on an earlier one you are
skipping, you may get a clean-looking build that behaves wrongly. Keep the picked
set as small as possible, and treat the UAT validation as real — this path removes
the safety of "everything was tested together on main".

**Version numbering is unchanged.** Check existing tags first (Step 1 of
[Deploy to uat](#deploy-to-uat)) and pick the next `vX.Y.Z-rcN`. A selective release
is a normal release as far as versions go.

### When to use something simpler instead

| Situation | Better option |
|---|---|
| Only **one service** needs to ship, **and** every change to that service at that commit is ready | [Per-service tag](#per-service-deploys-ui-v-api-v-agent-v-db-v) (`ui-` / `api-` / `agent-`) — no branch, no cherry-pick |
| Only **migrations** need to ship, and every pending migration is safe to run | [`db-v*` tag](#database-migrations-db-v) |
| Wanted and unwanted changes are **both** in the same service | Selective `release/*` — a per-service tag would ship both. Tag the branch head with the per-service prefix to ship just that service from it |
| Everything on `main` is fine to ship | Normal [UAT tag](#deploy-to-uat) from main tip |
| Fix is for **prod**, not uat | [Prod hotfix](#prod-hotfix-when-you-cannot-wait-for-main) |

Reach for a selective release only when the changes you want and the changes you
don't are in the **same service**, or interleaved on `main` such that no single
commit isolates them.

### Going back to normal releases afterwards

**Nothing to undo — it just works.** A selective release does not change `main` in
any way; the `release/*` branch is a throwaway tree built from commits that are
already on `main`.

So your next full release is an ordinary tag from main's tip, and it **includes the
commits you shipped selectively**, because they never left `main`:

```
main:  A ──> B ──> C ──> D          A = last full release
                                    C = shipped selectively as v1.4.0
       └─ next full RC from tip (v1.5.0-rc01) ships A+B+C+D — C included
```

You can alternate freely — selective when you need it, normal tags the rest of the
time. There is no state to reset and no cleanup beyond deleting the `release/*`
branch after the matching prod workflow has Succeeded.

**Prod uses the same source commit uat validated.** api and agent reuse the UAT
images when a matching RC exists. Frontend is always rebuilt for prod with that
env's `NEXT_PUBLIC_*` — see [Deploy to prod](#deploy-to-prod). The invariant is
the git SHA, not identical frontend bytes.

### Studio and other products on this pipeline

This is a **platform-wide** capability, not an okta-one feature — it lives in the
shared deploy pipeline every product goes through. Use your product's own tag
prefix and its own last-released tag as the baseline:

| Product | Tag to cut | Baseline to branch from |
|---|---|---|
| okta-one | `v1.4.0-rc01` | last `v*` tag |
| okta-one Studio | `studio-v1.0.12-rc01` | last `studio-v*` tag |
| UDP RAG (`rag-infra` repo) | `v1.2.0-rc01` | last `v*` tag in that repo |

Everything else is identical — `release/*` or `hotfix/*` branch, cherry-pick, tag
the branch head.

> **Studio note:** a Studio release is also checked against okta-one's
> migrations. See [Studio releases and the shared DB](#studio-releases-and-the-shared-db).
> If your selective Studio release needs a new `studio_*` migration, ship
> okta-one `db-v*` for that env first.

---

## Deploy to prod

A prod tag is also a **full snapshot** (`api` + `frontend` + `agent`). Unlike
UAT, the commit does **not** have to be the current `main` tip: it must be
reachable from `origin/main` (typical: the UAT RC SHA after main has moved)
**or** on an `origin/release/*` or `origin/hotfix/*` branch.

Prefer promoting a UAT RC that you have already verified, on the **same
commit**, rather than tagging a different SHA.

### Step 1 — Check the current tags FIRST (do not skip)

Same as UAT — list every prefix:

```bash
git fetch --tags
for p in '' ui- api- agent- db-; do
  echo "== ${p:-full }v*"; git tag --list "${p}v*" --sort=-v:refname | head -n 5
done
```

The prod tag is the same `MAJOR.MINOR.PATCH` as the UAT RC, **without**
`-rcN` (e.g. UAT `v1.4.0-rc02` → prod `v1.4.0`). Do not reuse a prod tag
that already exists.

### Step 2 — Confirm uat is healthy

The RC you are promoting should already be live and verified at
<https://one.uat.atko.ai>. Do not cut prod from a commit that never ran in
uat unless you are on the hotfix path below.

### Step 3 — Tag the same commit as the matching UAT RC (preferred)

This is the **hybrid promote** path, not a no-rebuild:

- **api + agent** — crane-copy the UAT image into the prod registry (same
  bytes that ran in uat).
- **frontend — always rebuilt for prod**, matching RC or not. Next.js bakes
  `NEXT_PUBLIC_*` (notably `NEXT_PUBLIC_BASE_URL`) into the client bundle at
  image build time (`cicd/ci.yaml` `envOverrides.<env>.buildArgs`). Copying
  the UAT image would leave `https://one.uat.atko.ai` in the prod bundle.

```bash
git fetch origin --tags
# Confirm the RC commit you verified in uat:
git rev-parse v1.4.0-rc02^{}
git tag v1.4.0 v1.4.0-rc02     # same SHA as the RC — not necessarily main tip
git push origin v1.4.0
```

If there is **no** matching `vX.Y.Z-rcN` on that commit, api and agent are
**also** rebuilt for prod (frontend was going to rebuild anyway). That still
works; it is slower and skips the "this exact api/agent artifact ran in uat"
guarantee. Prefer the matching-RC path.

### Step 4 — Verify prod

➡️ **Push a `vX.Y.Z` tag = promote all services to prod.** Verify at
<https://one.atko.ai>.

Prod canary is slower than uat (staged weight steps over hours). Watch Argo
Workflows (build/promote) and ArgoCD (sync/rollout) on the tooling cluster.

### Prod hotfix (when you cannot wait for main)

Use this when prod needs a fix that must not take whatever is currently on
`main` (for example main has unfinished agent work).

**First check whether prod and `main` are the same tree** — it decides which path you
need. Do **not** trust an empty `git log <prod-tag>..origin/main`: after an
off-main hotfix or selective prod tag, `main` can still be an ancestor of that
tag, so the log is empty even though the trees differ. Tagging main then would
regress the prod-only commits.

```bash
git fetch origin --tags
# v1.3.2 = the last full prod tag
if git diff --quiet v1.3.2 origin/main; then
  echo "main matches prod — land the fix on main and tag the tip"
else
  echo "prod and main differ — use the hotfix branch below"
fi
git log --oneline v1.3.2..origin/main    # commits on main not in that tag (informational)
```

- **Trees match** (`git diff --quiet` exit 0) → `main` is the prod release. Land
  the fix on `main` normally and cut a prod tag from the tip. No hotfix branch
  needed.
- **Trees differ** → use the branch flow below, even if the log range is empty.

```bash
git fetch origin --tags

# 1. Branch from the last FULL prod v* — not from main, and not from a
#    per-service tag (ui-v*, api-v*, agent-v*, db-v*). After a per-service
#    deploy there is no single "commit currently in prod": each service is on
#    its own last tag. Branching from a per-service tag can include other
#    services' changes that never shipped. Branching from the full v* rolls
#    back any service that is ahead on a per-service tag — cherry-pick that
#    commit onto this branch if you need to keep it.
git checkout -b hotfix/DPE-1234-prod-fix v1.3.2

# 1b. Keep every migration prod already has (same reason as the selective
#     release). See "Branching from an older tag" under Database migrations.
git checkout <last-migrated-tag> -- db/ && git commit -m "chore: keep applied migrations"

# 2. Make the smallest safe fix, or cherry-pick it from main (same SHA rules as
#    "Which commit to cherry-pick" above). Stage new files; git commit -am skips them.
git add -A
git commit -m "hotfix: <describe>"
git push -u origin hotfix/DPE-1234-prod-fix

# 3. Optional: soak the same commit in uat first
git tag v1.3.3-rc01 "$(git rev-parse origin/hotfix/DPE-1234-prod-fix)"
git push origin v1.3.3-rc01

# 4. Tag PROD on that same commit (no -rcN) and push
git tag v1.3.3 "$(git rev-parse origin/hotfix/DPE-1234-prod-fix)"
git push origin v1.3.3

# 5. Do not delete yet. Wait until the prod workflow has Succeeded. If you
#    authored the fix on this branch, wait until that PR has merged to main.
#    Skip the RC in step 3 when prod cannot wait.
#    Then: git push origin --delete hotfix/DPE-1234-prod-fix
```

**Carry the fix back to `main`.** This is where the prod hotfix differs from a
[selective UAT release](#selective-uat-release--shipping-only-some-of-main):

- If you **authored the fix on the hotfix branch** (step 2 above), it exists
  nowhere else — **merge a PR to `main`** (opening it is not enough) or the next
  full release silently regresses it.
- If you **cherry-picked a commit that was already on `main`**, there is nothing to
  carry back; the change is already there. Deleting the branch is then safe once
  the prod workflow has Succeeded.

**Soaking in uat is step 3 above**, not a separate path. RC tags resolve on
`hotfix/*` the same way they do on `release/*`. Validate at
<https://one.uat.atko.ai>, then cut the prod tag on that same commit. Skip the RC
only when prod cannot wait.

A prod tag that is on none of `main`'s history, a `release/*` branch, or a
`hotfix/*` branch is rejected. Keep the branch until every tag's deploy workflow
from it has Succeeded — the pipeline resolves off-tip tags *via the branch* when
validation runs. Deleting at push time can race the guard. If the fix existed
only on that branch, wait until it has merged to `main` as well, or the fix is
gone with the branch.

---

## Per-service deploys (`ui-v*`, `api-v*`, `agent-v*`, `db-v*`)

A per-service tag ships **one part** of okta-one to uat or prod. Every other
service stays on whatever image it last deployed. Use it when a change to one
service is ready but other work on `main` isn't, for example a UI fix while
unfinished agent work also sits on `main`.

| Prefix | Deploys | UAT tag | Prod tag |
|---|---|---|---|
| `ui-` | `frontend` | `ui-vX.Y.Z-rcN` | `ui-vX.Y.Z` |
| `api-` | `api` | `api-vX.Y.Z-rcN` | `api-vX.Y.Z` |
| `agent-` | `agent` (and its queue-worker tier) | `agent-vX.Y.Z-rcN` | `agent-vX.Y.Z` |
| `db-` | DB migrations only (`agent` + `middleware` DBs) | `db-vX.Y.Z-rcN` | `db-vX.Y.Z` |

This is **not** Studio. Studio uses `studio-v*` as its own product prefix.

### How they behave

- **Same commit rules as a full tag.** A UAT RC must be the `main` tip, or a
  `release/*` / `hotfix/*` commit that isn't already on `main`. A prod tag must
  be on `main` (tip or ancestor) or on a `release/*` / `hotfix/*` branch.
- **Each prefix has its own version line.** `api-v1.2.0` and `ui-v1.2.0` are
  unrelated. Check the latest tag for that prefix before cutting a new one.
- **Prod prefers promoting the matching RC.** Tag prod on the same commit as the
  RC you verified (`git tag api-v1.4.0 api-v1.4.0-rc01`). As with a full release,
  `api`, `agent` and migrations are crane-copied from UAT, and `frontend` is always
  rebuilt for prod (it bakes `NEXT_PUBLIC_*` at build time).
- **Image only, no config.** A per-service tag moves the service's **image**. It
  does **not** move okta-one's pinned `cicd/ci.yaml` ref, so a `ci.yaml` change
  (env vars, compute, Helm values, a new DB) still needs a **full `v*` tag**.
- **No SDET / postsync suite.** Only full `v*` tags run it. That's the point:
  a small change can ship without dragging everything else through evals.
- **A later full `v*` resets everything.** It rebuilds every service from its
  commit, including any service that was ahead on a per-service tag.
- **Migrations only run on `db-v*` or a full `v*`.** `ui-`, `api-` and `agent-`
  tags never run alembic. `api-` and `agent-` are checked first instead (below).

```bash
# UAT — one service, from current main tip
git fetch origin --tags && git checkout main && git pull --ff-only origin main
git tag api-v1.4.0-rc01            # or ui-v… / agent-v… / db-v…
git push origin api-v1.4.0-rc01

# Prod — same commit as the RC you verified
git tag api-v1.4.0 api-v1.4.0-rc01
git push origin api-v1.4.0
```

Verify at <https://one.uat.atko.ai> or <https://one.atko.ai>. The other services'
versions in that environment don't change.

To ship one service from a **subset** of `main`, combine this with a
[selective release](#selective-uat-release--shipping-only-some-of-main): cherry-pick
onto a `release/*` branch and tag the branch head with the per-service prefix.

---

## Database migrations (`db-v*`)

okta-one has one migrations job (`db/`, `type: job` in `cicd/ci.yaml`) that runs
`alembic --name <db> upgrade head` for each DB:

| DB | Revisions live in | Used by |
|---|---|---|
| `agent` | `db/migrations/versions/` | `agent`, and Studio's `api` (`studio_*` tables) |
| `middleware` | `db/migrations/middleware/` | `api` |

Migrations run on:

| Trigger | Runs migrations? |
|---|---|
| Merge to `main` (dev) | Yes, whenever `db/` changed |
| Full `vX.Y.Z-rcN` / `vX.Y.Z` | Yes, **before** any app image is built |
| `db-vX.Y.Z-rcN` / `db-vX.Y.Z` | Yes. **Nothing else ships** |
| `ui-v*`, `api-v*`, `agent-v*` | **No** |
| `studio-v*` (Studio) | **No.** Studio never runs migrations. See [Studio](#studio-releases-and-the-shared-db) |

A migration Job that fails stops the release before any app image is built.

### Shipping a schema change with an api / agent change

1. Merge the migration and the code to `main` (same PR is fine). Both deploy to
   dev.
2. **Ship the schema first:** tag `db-vX.Y.Z-rc01`, verify in UAT, then tag
   `db-vX.Y.Z` on the same commit for prod.
3. **Then ship the service:** tag `api-v…` / `agent-v…` as usual.

Step 3 run before step 2 is blocked by the schema check (below), so you can't
get the order wrong silently.

### Write migrations so they're safe to run before the code (expand/contract)

`db-v*` runs **before** the new code ships, and during any rollout old pods keep
serving next to new ones. So every migration has to work with the code that's
already running:

- **Expand first:** add nullable columns, new tables, new indexes. Old code
  ignores them.
- **Contract later:** drop or rename columns/tables only in a **later** release,
  once no running code reads the old shape.
- **Backfills:** make them idempotent. They may run before the code that writes
  the new shape.

### `db-v*` ships *everything* pending under `db/`

Alembic runs to `head`. A `db-v*` tag from `main` runs **every** migration on
`main` that the env doesn't have yet, including ones for features that aren't
ready. You **don't** need migration-only commits, because the migrations image
is built from `db/` alone and code elsewhere in the same commit never ships with
it. But if `main` has migration A (wanted) and B (not ready), any `db-v*` from
`main` ships both. Options:

- Write B to be additive and harmless (expand/contract makes this the norm).
- Don't merge B until its feature is ready to ship schema-first.
- Cherry-pick A onto a `release/*` branch and tag `db-v*` there. Start that
  branch from the env's [last migrated tag](#branching-from-an-older-tag-keep-applied-migrations),
  not the last full `v*`. **Only works if A doesn't build on B**: if A's
  `down_revision` is B (or anything after it), B has to ship too.

### Branching from an older tag: keep applied migrations

A database can only move forward. Alembic needs every revision the env has
already applied to still exist in `db/` (at least the current one, and the
chain leading to it). Since `db-v*` exists, the env's schema can be **newer than
the last full `v*`**. So a branch cut from that `v*` (selective release, prod
hotfix) may be missing revisions the env already has. Its migrations Job then
would fail with `Can't locate revision ...`. The pipeline catches this in its
first step, before anything is built:

```
ERROR: v1.3.3-rc01 does not contain migrations uat's database has already applied:
  [agent]
    - 202610140000 (db/migrations/versions/202610140000_ddl_new_migration.py)
```

Nothing deploys, so it's safe, but the release is stuck until you fix the branch.

Rolling an app back never rolls the schema back. So before cherry-picking, put
`db/` back to what the env has already applied:

```bash
git checkout <last-migrated-tag> -- db/
git commit -m "chore: keep migrations already applied in <env>"
```

`<last-migrated-tag>` is the newest `db-v*` **or** full `v*` whose migrations
**succeeded** in that env. Check the `okta-one-db-migrations` Application's
**History** in ArgoCD (the latest entry's `image.tag`), or the Slack deploy
messages. A failed `db-v*` doesn't count. Applied revisions re-run as no-ops.

If one branch goes to both uat and prod, use **uat's** tag (uat is normally
ahead). Prod then also gets those migrations, as it would from `main`.

### If your api or agent tag is blocked by the schema check

An `api-v*` or `agent-v*` release **fails at its first step**, before anything is
built or deployed, if the tagged commit contains migrations for **that
service's DB** that haven't been applied in that env yet. The workflow log says:

```
ERROR: api-v1.4.0-rc01 contains migrations not yet deployed to uat:
  [middleware]
    - db/migrations/middleware/202610200000_ddl_add_foo.py
Cut a db-vX.Y.Z-rcNN tag first, or re-run with allow-schema-drift=true if this
release does not depend on them:
  argo resubmit <this-workflow> -n argo-workflows -p allow-schema-drift=true
```

What's checked:

- **Only the service's own DB.** `api` → `middleware`, `agent` → `agent`. A
  pending `agent` migration doesn't block `api-v*`, and a pending `middleware`
  migration doesn't block `agent-v*`. `ui-v*` is never checked.
- **Per env.** UAT is compared to what UAT has applied, prod to what prod has.
  `db-v1.4.0-rc01` in UAT doesn't unblock a prod `api-v*`. Prod needs
  `db-v1.4.0`.
- **Only revisions that are actually missing.** If the env's schema is *ahead* of
  your commit (`db-v*` was cut from a newer `main`), it passes.
- **Against the last *successful* migration run.** A failed migration Job doesn't
  count as applied.

How to unblock:

1. **Normal fix:** cut `db-v*` for that env (`-rcN` for UAT), wait for its
   workflow to succeed, then re-run the app release. Nothing was built by the
   blocked run, so either way is safe:
   - **`main` hasn't moved** (or this is a prod tag, or a `release/*` commit):
     resubmit the blocked workflow.

     ```bash
     argo resubmit <failed-workflow> -n argo-workflows
     ```
   - **`main` has moved** (UAT): cut the **next** RC (`api-v1.4.0-rc02`) from the
     current tip. A UAT RC must be the `main` tip every time it's validated,
     resubmits included, so the old RC is now rejected. The new tip may carry
     more migrations, so the check runs again.
2. **The pending migration is unrelated to your release** (for example an
   unfinished feature's table): a person can override it. Resubmit the failed
   workflow with the override:

   ```bash
   argo resubmit <failed-workflow> -n argo-workflows -p allow-schema-drift=true
   ```

   This is the same resubmit as above, so for a UAT RC it only works while
   `main` hasn't moved. The override is recorded on the workflow, and the Slack deploy message says
   `Released with allow-schema-drift=true`. Only use it when you're sure the
   code doesn't read the new schema.

If the log instead says the guard **cannot evaluate** the release (for example
"no migrations baseline" or "does not resolve to a git commit"), that env has
never run migrations from a tag in this repo. Cut a `db-v*` (or a full `v*`) to
establish one, then retry. Ask DevProd if that doesn't clear it.

---

## Studio releases and the shared DB

Studio (`okta-one-studio`, under `Studio/`) has **no migrations of its own**.
`studio-api` uses okta-one's `agent` database, and Studio's tables
(`studio_rbac_*`, `studio_feedback`, `studio_role_*`, ...) are created by
okta-one's migrations in `db/migrations/versions/`. So:

- **Studio migrations go in okta-one's `db/`**, like any other `agent`-DB
  migration. See `Studio/AGENTS.md`, *Database Schema Changes*.
- **They reach uat/prod only on an okta-one `db-v*` or full `v*` tag.** A
  `studio-v*` release never runs them, and neither do `ui-`, `api-` or `agent-`
  tags.
- **Every uat/prod `studio-v*` release is checked first**, full releases
  included. If the tagged commit has `agent`-DB migrations that the env hasn't
  applied yet, the release fails at its first step, before anything is built.
  Pending `middleware` migrations don't block Studio, because `studio-api`
  doesn't use that DB.

### Shipping a Studio change that needs a new table

1. Merge the migration (in `db/migrations/versions/`) and the Studio code to
   `main`. Both deploy to dev.
2. Ship the schema: tag okta-one `db-vX.Y.Z-rc01`, verify it succeeds, and later
   `db-vX.Y.Z` on the same commit for prod.
3. Ship Studio: tag `studio-vX.Y.Z-rc01`, then `studio-vX.Y.Z`.

Step 3 before step 2 is blocked, with a message naming the okta-one tag to cut:

```
ERROR: studio-v1.2.0-rc01 contains migrations not yet deployed to uat:
  [agent]
    - db/migrations/versions/202610200000_ddl_studio_new_table.py
Cut a okta-one db-vX.Y.Z-rcNN tag first, or re-run with allow-schema-drift=true
if this release does not depend on them:
```

Unblocking works exactly like an okta-one [api or agent tag](#if-your-api-or-agent-tag-is-blocked-by-the-schema-check):
cut okta-one `db-v*` and re-run, or override with `allow-schema-drift=true` if
the pending migration is unrelated to Studio. Because Studio shares the
`agent` DB with okta-one's agent, a pending okta-one agent migration blocks a
Studio release too. That's deliberate, since the check can't tell which tables
Studio reads.

---

## Good to know

- **Dev vs uat/prod:** merge to `main` rebuilds only changed services. A
  full `v*` / `v*-rcN` tag always snapshots **all three** services plus
  migrations. A per-service tag (`ui-` / `api-` / `agent-` / `db-`) ships only
  that one.
- **Migrations:** only on a full `v*` or a `db-v*` tag. Ship `db-v*` before an
  `api-` / `agent-` / `studio-` tag that needs the new schema, or that tag is
  blocked.
- **No kubectl, no manual Helm.** ArgoCD owns the clusters; pushing git refs is
  the only trigger.
- **Secrets/config are not in git.** Runtime config comes from AWS Secrets
  Manager (`ai-platform-internal/<env>/okta-one/<service>`). Changing a secret
  is an SM edit, not a deploy.
- **Watch a deploy**: Argo Workflows UI (build) + ArgoCD UI (sync/rollout) on
  the tooling cluster.
- **Only `release/*` and `hotfix/*` work for off-tip tags.** `fix/*`, `releases/*`,
  `chore/*`, and a bare name are rejected — the tag push fails validation rather
  than deploying. Both prefixes accept a UAT RC and a prod tag. The log reminder
  differs: `hotfix/*` says merge back to `main`, `release/*` says a pure cherry-pick
  needs no merge-back.
- **If a tag is rejected, read the workflow log.** The `validate-tag-on-main` step
  prints exactly why, plus the commands for both the normal and the selective path.
  That message is the fastest answer when a tag will not deploy.
- **Prefer the simplest path that works.** Full `v*` from main tip → a
  per-service tag for one service (`db-v*` first if it needs a migration) →
  selective `release/*` last. Each step adds a way to get it wrong; the
  selective path in particular gives up "everything was tested together on main".
