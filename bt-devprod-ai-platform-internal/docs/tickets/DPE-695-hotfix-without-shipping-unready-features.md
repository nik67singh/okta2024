# DPE-695 — promoting a fix without shipping unready features

Analysis 22 Sep 2026. Ticket: [DPE-695](https://oktainc.atlassian.net/browse/DPE-695)
("Support hotfix releases without shipping unready or under testing feature
changes"), reported by Deepankar Chanda, assigned to Saravanan Paramasivan,
priority Highest.

Branching strategy of record:
[Developer Branching Strategy Options for CI/CD](https://oktainc.atlassian.net/wiki/spaces/tdieng/pages/738328928/Developer+Branching+Strategy+Options+for+CI+CD)
(page 738328928). Team decision March 2026: trunk-based development.

## Correction (22 Sep) — what is actually being asked

An earlier revision of this doc recommended `componentTags` (option C) as the
primary answer. **That was wrong**, and the reason is worth stating precisely
because it is the crux of the whole ticket.

The real ask, as restated by Andrew:

> A bunch of merges to main (dev) have accumulated, but they want to deploy only
> one or more of those to UAT — and they may be in **any commit order** on main.

That is **commit selection**, not service selection. `componentTags` filters
*which services* a tag deploys; it does nothing about *which commits* are in the
tree being built. A scoped tag still builds from one commit, and that commit's
tree contains every earlier merge on `main`.

Concretely, with the 18 commits currently sitting on `main` past `v1.0.59`: if the
one they want is `371dad01` (a model_node fix) and they tag `agent-v1.0.60-rc01`
at main's tip, the agent image is built from the **tip tree** — which includes
`e7298318`, `8d08b667`, `a7947139` and everything else merged before it. Scoping
to `agent` excludes *other services*; it does not exclude *other commits to the
same service*.

So on the real ask, C helps only in the narrow case where every unwanted commit
happens to live in a different service than the wanted one. Looking at the actual
list above, the unreleased commits are spread across `studio`, `agent`/reasoner,
`frontend`/storybook, docs and api — so some incidents would be covered by luck,
and the general case is not.

Worse, the "any commit order" part rules out the other easy answer: tagging an
older commit on `main`. If the wanted commit is `371dad01` but there are three
unwanted commits *below* it, no single point on main's history isolates it —
every commit's tree includes all its ancestors. Git has no "tag these three
commits" primitive; a deployable artefact is always built from one tree.

**Therefore the only mechanisms that can satisfy the literal ask are ones that
construct a new tree containing the prod/UAT baseline plus the selected commits.**
That means cherry-pick onto a short-lived branch, which is section 5 Path B's shape
applied to UAT — i.e. option B, with a cherry-pick step. See
"Revised recommendation" below.

## The ask, restated

> All work merges to main, which deploys to Dev. When unfinished features sit on
> `main` and a fix is urgently needed in UAT, there's no clean way to promote
> only that fix. Today we either wait or risk pushing unready features to UAT.

Note the mismatch between title and body. The **title** says "hotfix releases."
The **body** describes needing a fix in **UAT**, not prod. Those are different
problems with different answers, and the difference matters:

- **Prod hotfix, main has moved on** — already solved. The strategy doc section 5
  Path B covers it and the pipeline enforces it.
- **UAT fix, main has unready features on it** — genuinely not solved today.
  This is the real gap.

Worth confirming which one Deepankar hit, because if it is the first, the answer
is documentation and a walkthrough, not engineering.

## What already works (and is easy to miss)

### Prod tags may point off main's tip

`validate-tag-on-main` in
`k8s/charts/agents-platform-workflow-templates/templates/shared-workflow-templates.yaml`
accepts a **prod** tag whose commit is either:

1. main's current tip, or
2. an ancestor of main's tip (main has moved on since), or
3. reachable from any `hotfix/*` branch — the diverged-hotfix path.

So "cut a fix from the released prod commit and ship only that" is a supported,
tested path today. Path B in the doc spells out the exact commands, including the
non-obvious ordering constraint: **tag before merging the PR**, because the guard
resolves the commit via the still-existing `hotfix/*` branch.

### UAT RC tags are deliberately pinned to main's tip

Same guard, lines ~392-401:

```
if [[ "$TAG_NAME" =~ ^([a-zA-Z0-9_-]+-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$ ]]; then
  echo "ERROR: UAT RC tag '${TAG_NAME}' must point at the current origin/main tip."
```

**This is the constraint the ticket is actually hitting.** There is no ancestor
fallback and no `hotfix/*` fallback for RC tags. It was a deliberate choice —
UAT is supposed to validate exactly what prod will get — but it means a UAT-only
fix while main carries unready work has no clean path.

### Per-service release tracks already exist

`products.yaml` `componentTags` (DPE-567) lets a product ship a subset of its
services on an independent tag prefix. okta-one already uses it:

```yaml
componentTags:
  - prefix: ui-
    services: [frontend]
```

A `ui-v1.0.57` tag deploys **only** the frontend; api and agent stay pinned at
their last-deployed image. This is a real, working answer to "ship my fix
without shipping everything else" — as long as the fix and the unready work are
in **different services**.

### Feature flags are wired platform-side

AppConfig per-product flags (DPE-437 epic) are live in `products.yaml` for six
products including okta-one and okta-one-studio. The registry, fail-closed
schema validation and the promotion workflow all shipped (DPE-448/517).

Current state on the products: `appconfig.enabled: false` on Studio's services,
and no product has populated `config/feature-flags/<product>/<env>.json` yet. So
the mechanism exists and is unused.

## The uncomfortable part: is the premise true?

The ticket says features sit on `main` unready. The tag history says something
more specific. Measured on `atko-bt/okta-one`, 22 Sep:

**RC tags cut and never promoted to prod:**

| RC tag | Prod release? |
| --- | --- |
| `v1.0.54-rc01` | none |
| `v1.0.55-rc01` | none |
| `v1.0.56-rc01` | none |
| `v1.0.57-rc01` | none |

Four consecutive RCs in a single week (9-11 Sep) with no corresponding prod tag.

**Prod releases in September:** two, both on 17 Sep (`v1.0.58`, `v1.0.59`).
Nothing between 19 Aug and 17 Sep — a **29-day gap**.

**When a release does complete, it is same-day:** `v1.0.53`, `v1.0.58` and
`v1.0.59` each went rc → prod on the same date. So the promotion mechanism is
not slow. When the team decides to ship, it ships in hours.

**Unreleased commits on main right now:** 18, since `v1.0.59`.

That pattern does not read as "the pipeline blocks us." It reads as **UAT
validation starting and not finishing**. Four RCs were pushed to UAT and
abandoned. The batch then grew for four weeks until two releases went out
back-to-back on one day.

So the honest answer to "why are features sitting on main so long" is most
likely: **nobody is completing the UAT sign-off loop**, not that the tooling
prevents promotion. That is a process finding, and it should be said plainly —
politely, but plainly, because building a branching workaround on top of an
unfinished validation habit will make the next problem harder, not easier.

Caveat on this inference: abandoned RC tags are consistent with "validation
never finished" but also with "validation found a bug and the next RC superseded
it." `v1.0.54` through `v1.0.57` being superseded by `v1.0.58` on 17 Sep is a
plausible reading too. Worth asking rather than asserting — but either reading
points at the validation loop, not the promotion mechanism.

## Design constraint: any pipeline change is additive

**The current deployment process stays exactly as it is.** Everything on `main`
continues to ship to UAT via an RC tag and to prod via a version tag, with the
same guard semantics, the same env mapping, and the same SDET postsync. If we
touch the pipeline, it is an **extension of functionality, not a replacement** —
the normal path must not change behaviour, and no existing tag workflow may need
relearning.

This is not just a preference; it is checkable, and the guard's existing
structure makes it easy to honour. `validate-tag-on-main` evaluates in this
order:

1. `TAG_SHA == MAIN_SHA` → **pass** (tag is at main's tip)
2. tag matches the RC pattern → **fail** (RC must be at tip)
3. prod tag, ancestor of main → pass
4. prod tag, reachable from `hotfix/*` → pass
5. otherwise → fail

Step 1 comes **before** the RC rejection in step 2. So every RC cut from a fresh
`main` — which is every normal RC today — exits at step 1 and never reaches the
RC branch at all.

That gives a clean additivity test for any change here: **if the edit only adds a
new pass condition inside step 2, before its error, then every tag that passes
today still passes at the identical early exit.** The only tags whose outcome
changes are ones that fail today. Nothing that works can break.

Any option below that fails that test should be treated as a strategy change, not
an extension, and escalated accordingly.

## Options

Ordered by how much they cost us and how much they cost the strategy.

### A. Feature flags — ruled out by the dev team (22 Sep)

**Status: not pursuing.** The dev team has declined this on maintenance-overhead
grounds. Recorded here with its trade-offs because it is the mechanism the
strategy doc section 4 assumes, so anyone reading that doc will ask why it is not the
answer — and because if the team's situation changes, this is where to restart.

The objection is reasonable on its own terms. Flags are only cheap if someone
retires them; an accumulating set of stale, undocumented, default-off flags is
worse than no flags, because every one is a branch of untested behaviour that
nobody remembers owning. A team that is already struggling with release
discipline is unlikely to sustain flag hygiene, and DPE-663 (the undeclared-key
CI guard) is still open, so there is currently no automated backstop against a
typo'd key silently taking a default.

Consequence to be explicit about: **without flags, "unready work must not sit on
`main`" becomes a process requirement rather than something the tooling absorbs.**
The options below route around unready work on main; none of them makes it
harmless. That is the trade the team is choosing, and it should be stated out
loud rather than discovered later.

What it would have been: merge incomplete work behind a default-off flag, making
`main` always promotable so "unready features on main" stops being a category.
Platform side is already built (`appconfig.enabled` per service plus a per-product
flag JSON); the cost was never ours, it was the discipline of writing call sites
behind flags and treating flag-off as a tested path.

### B. Add a `hotfix/*` escape hatch for UAT RC tags (smallest real change, strictly additive)

Add **one** pass condition inside the RC branch of `validate-tag-on-main`: an RC
tag may also resolve if its commit is reachable from a `hotfix/*` branch —
reusing the same `for-each-ref` + `merge-base --is-ancestor` loop the prod path
already uses. Then the section 5 Path B flow works for UAT: cut from the last-known-good
commit, fix, tag `-rc`, validate in UAT with only that fix on it.

**Additivity.** This satisfies the test above. The new condition sits inside step
2, before its `exit 1`. RCs cut from a fresh `main` still exit at step 1 and never
evaluate it, so the normal path is bit-for-bit unchanged. The only RC tags whose
outcome changes are ones that fail today with
`UAT RC tag must point at the current origin/main tip`. Prod behaviour is not
touched at all.

Deliberately **not** included: a general ancestor fallback for RC tags. That
would let any older main commit be tagged as an RC, which is a real loosening
(silently validating stale code, easy to do by accident on a stale local `main`).
Requiring a `hotfix/*` branch keeps the exception explicit, intentional, and
greppable in the logs — the guard already prints which branch resolved it.

- **Cost to us:** small and contained — ~10 lines, mirroring proven prod logic.
  Add a `⚠` log line on this path as the prod one does, plus the same
  merge-back-to-main reminder.
- **Cost to the strategy:** narrow. UAT stops *always* meaning "main's tip," but
  only on a named, deliberate branch pattern. "UAT validates what prod will get"
  still holds for every normal release.
- **Why pair it with A rather than ship it alone:** on its own it makes the
  exception cheap, and cheap exceptions become habits. Paired with flags it is
  the pressure valve rather than the process.

### C. Lean harder on `componentTags` (works today, zero platform change)

This one needs stating precisely, because it solves a **different half** of the
problem than B and it is easy to oversell.

> **Read the Correction section at the top first.** `componentTags` filters
> *services*, not *commits*. It does **not** answer the actual ask ("deploy only
> some of the accumulated commits, in any order") — a scoped tag still builds from
> one tree containing every earlier merge. It is a useful reducer of how often the
> cherry-pick path is needed, not a substitute for it.

**What it does.** A tag matching `<prefix>v<sem>-rc<n>` builds and deploys **only
the services listed under that prefix**. Every other service stays pinned at its
last-deployed image. okta-one already has one scope:

```yaml
componentTags:
  - prefix: ui-
    services: [frontend]
```

So `ui-v1.0.60-rc01` ships the frontend to UAT and leaves api and agent exactly
as they are.

**How the dev team uses it for the UAT case.** Suppose the urgent fix is in `api`,
and the unready work sitting on main is in `agent`:

1. Add an `api-` scope to okta-one's `componentTags` in `products.yaml`
   (one-line-ish PR, platform side, no code change):
   ```yaml
   componentTags:
     - prefix: ui-
       services: [frontend]
     - prefix: api-          # new
       services: [api]
   ```
2. Merge the fix to `main` as normal — it deploys to dev.
3. Tag `api-v1.0.60-rc01` from main's tip and push.
4. UAT gets the **new api image only**. The agent keeps running its last released
   image, so the unready agent work on main never reaches UAT.
5. Validate, then `api-v1.0.60` for prod.

**The crucial limitation, which I understated in the first draft.** This works
because it freezes the *other services'* images — **not** because it lets you tag
an older commit. A scoped RC tag is still a `-rc` tag, and
`validate-tag-on-main`'s RC regex accepts an optional prefix:

```
^([a-zA-Z0-9_-]+-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$
```

Verified: `ui-v1.0.60-rc01` and `studio-v1.0.12-rc01` both match, so **scoped RC
tags are tip-pinned exactly like bare ones.** You must still tag main's tip.

That gives a clean split between the two options:

| Situation | Works? |
| --- | --- |
| Fix in service X, unready work in service Y | **C** — scope to X |
| Fix and unready work both in service X | **B** (or A) — C cannot help |
| Fix must be cut from an older commit, not main's tip | **B** — C cannot help |

So C is the answer when the blast radius is *per-service*, and B is the answer
when it is *per-commit within one service*. They are complements, not
alternatives.

**Two further caveats before recommending it.**

A scoped deploy deliberately **skips `update-ci-ref`**, which means it is
**image-only**. The pipeline comment is explicit: the `ciRef` pin is per-product,
so moving it to a scoped tag would make the appset-plugin regenerate *every*
service from `ci.yaml` at that commit and leak the other services' unreleased
config drift. Consequence: a fix that also needs a `ci.yaml` or env-var change
**cannot** ship on a scoped tag — it needs a full `v*` release. Scoped tags also
skip the SDET postsync suite, so they are eval-free.

`componentTags` is **single-repo only** — silently ignored on products using
`additionalRepos`. Fine for okta-one; worth knowing before offering it to another
product.

- **Cost to us:** a `products.yaml` PR per scope, plus the matching
  `image-updater-cr.yaml` `allowTags` update in `manages-{uat,prod}` so the
  scoped service accepts the prefix (`^(api-)?v…`). That second half is easy to
  forget and the symptom is a tag that builds but never deploys.
- **Cost to the strategy:** none. Explicitly additive by design — bare `v*` tags
  still deploy all services as a full release snapshot.

### D. Reintroduce a long-lived `release/*` or `develop` branch (not recommended)

This is what the ticket's framing implicitly asks for, and it is what the team
explicitly decided against in March 2026. It would restore GitFlow's
merge-back-synchronisation burden, the exact cost the decision cited avoiding.

**This is the one option that fails the additivity test.** It does not add a pass
condition — it changes what a ref *means*. A long-lived `release/*` deploying to
UAT displaces RC tags as the UAT trigger, so the existing promotion path is
replaced rather than extended: every developer relearns the flow, and the
Sensors' ref→env mapping changes for all products on the platform, not just
okta-one. That makes it a strategy change requiring the March decision to be
reopened, not a pipeline extension.

Worth naming explicitly so the trade-off is on the record rather than arrived at
by drift. If the team genuinely wants it, that should be a deliberate
conversation with the strategy doc open — not a side effect of one urgent fix.

### E. Revert-to-green on main (situational, keep in the toolbox)

If unready work is what blocks the promotion, revert those commits on main, cut
the RC, then re-land them. Keeps main promotable with no new mechanism.

- **Cost:** cheap occasionally, corrosive as a habit — churny history, and
  re-landing is where conflicts appear.
- **Use when:** the unready work is one or two commits and flags were not used.

## Options against the additivity test

| Option | Pipeline change? | Additive? | Normal `main` → UAT/prod path |
| --- | --- | --- | --- |
| A. Feature flags | none | n/a | unchanged — **declined by dev team** |
| B. `hotfix/*` RC escape hatch | one guard, ~10 lines | **yes** — new pass condition only | unchanged (exits at step 1) |
| C. `componentTags` | none (already built) | n/a — additive by design | unchanged |
| D. Long-lived `release/*` | Sensors + ref→env mapping | **no** — replaces the UAT trigger | **changed for every product** |
| E. Revert-to-green | none | n/a | unchanged |

Only D requires reopening the March decision. A, B, C and E all preserve the
current process exactly.

## Implementation (landed 22 Sep) — `release/*` + cherry-pick

**Decision: yes — cherry-pick onto a short-lived branch, tag that branch's head.**
Branch prefix is `release/*` for planned selective promotions, with `hotfix/*` also
accepted so the urgent-prod-fix path keeps working and the two intents stay
distinguishable in the logs.

### Exactly what changed — two symmetric edits

Both loops accept **both** prefixes. Stating this precisely because an earlier
revision of this doc described it as a `release/*`-only change, which was wrong:

```
RC path:    for pat in release hotfix; do   ← new block
Prod path:  for pat in hotfix release; do   ← was hotfix-only; added release
```

| Tag type | Before | After |
| --- | --- | --- |
| UAT RC (`v1.2.3-rc01`) | main tip **only** | main tip, `release/*`, **or** `hotfix/*` |
| Prod (`v1.2.3`) | main / ancestor / `hotfix/*` | main / ancestor / `hotfix/*`, **or** `release/*` |

**Why prod needs `release/*`:** without it the flow dead-ends after UAT. You could
tag `v1.4.0-rc01` on a `release/*` branch and deploy to UAT, then the prod tag on the
*same commit* would be rejected with "neither on main nor on any hotfix/* branch" —
on a commit that had just deployed successfully minutes earlier. The feature would
stage a release you could never ship.

**Why RC accepts `hotfix/*`:** it lets an urgent prod fix soak in UAT first. The old
docs said this was impossible and told people to route it through `main` instead.

**The two prefixes are interchangeable to the guard.** The distinction is semantic,
for humans reading logs and for the reminder message, which branches on which prefix
matched (the merge-back advice genuinely differs — see below). Do not document the
split as if it were enforced.

### The one code change

`validate-tag-on-main` in
`k8s/charts/agents-platform-workflow-templates/templates/shared-workflow-templates.yaml`.
Inside the existing RC branch, **before** its `exit 1`, added a resolution loop
over `release/*` then `hotfix/*` that passes when the tagged commit is reachable
from one of them. Mirrors the prod path's existing loop rather than inventing a
second mechanism.

Deliberately **not** a general ancestor fallback: an arbitrary older commit on
`main` must still be rejected, so a stale local `main` cannot silently promote old
code to UAT.

### Round-trip: selective → full → selective works seamlessly

Asked during review: after a selective release, does the next **full** deploy from
dev to UAT still work and include those commits? And does prod only ever ship what
UAT validated? Yes to all three — verified, and finding this is what caught a bug in
the first cut of this change (see below).

Why it round-trips naturally: **nothing about the selective path mutates `main`.**
The `release/*` branch is a throwaway tree built from already-merged commits. `main`
still holds everything, in order, so the next full RC from main's tip is an ordinary
tag — it includes the selectively-released commits because they never left `main`.

| Step | Tag | Resolves via | Result |
| --- | --- | --- | --- |
| Selective → UAT | `v1.0.1-rc01` on `release/*` head | `release/*` branch | ships only the picks |
| Selective → prod | `v1.0.1` on the same commit | `release/*` branch | same artifact UAT validated |
| Back to full → UAT | `v1.0.2-rc01` on main tip | main tip | **includes the earlier picks** + everything else |
| Full → prod | `v1.0.2` | main tip / ancestor | ships what UAT validated |

So developers can alternate freely: selective when they need it, normal tags
otherwise, no cleanup step or state to reset between them. The only thing to
remember is keeping the `release/*` branch until the matching prod **workflow**
has Succeeded — correctness, not hygiene. Tag pushes dispatch validation
asynchronously, and the guard resolves the SHA through the live branch when that
step runs. Deleting at push time can race the RC workflow or the later prod
promote.

**"Prod only deploys what's latest from UAT"** holds because prod tags are cut on the
*same commit* as the RC that was validated. `agents-pipeline-deploy` prefers
crane-copying the UAT image for api/agent (frontend always rebuilds, because Next.js
bakes `NEXT_PUBLIC_*` at build time). That is unchanged by this work.

### Bug found and fixed during this review

The first cut of this change added `release/*` resolution to the **RC** path only.
The **prod** path still checked `hotfix/*` exclusively — so step 2 above would have
**failed**: a selective RC could be validated in UAT and then never promoted, with a
confusing "not on main nor any hotfix/* branch" error on a tag that had just
deployed successfully to UAT.

Fixed by extending the prod path's loop to `hotfix` **and** `release`, matching the
RC path. The reminder message is now branch-aware: `hotfix/*` gets the
merge-back-or-it-regresses warning (the fix may be authored there), `release/*` gets
the no-merge-back-needed note (cherry-picks are already on main).

Worth recording how it was found: a scratch-repo round-trip test, after two earlier
attempts produced **false passes** — the first because an earlier merge-back
experiment had polluted the repo so the release head really was an ancestor of main,
the second because cherry-picking main's tip produced an identical tree. A genuinely
diverged case needs picking a *middle* commit and confirming
`merge-base --is-ancestor` returns false before the test means anything.

### Verified additive, not asserted

The rendered chart keeps the original evaluation order — tip check at line 7988,
new RC resolution at 8011, RC error at 8030, prod path untouched from 8052. Since
an RC at main's tip exits at 7988, it never reaches the new block.

Behaviour was then tested against a real git repo with a genuinely diverged
cherry-pick (release branch head is *not* an ancestor of main):

| Case | Expected | Result |
| --- | --- | --- |
| Normal RC at main's tip | PASS (unchanged) | PASS — via tip check |
| Selective RC on `release/*` | PASS (new) | PASS — via branch |
| Selective **prod** tag on same commit | PASS (new) | PASS — via branch |
| Next full RC from main tip | PASS (unchanged) | PASS — via tip check |
| Full prod tag after main moved on | PASS (unchanged) | PASS — prod ancestor |
| RC at an arbitrary older main commit | **FAIL** (must not loosen) | FAIL |
| Prefixed RC (`studio-v…-rc01`) at tip | PASS (unchanged) | PASS — via tip check |

The last-but-one case is the important guard rail: it confirms the change does not
become a general off-tip escape hatch — an arbitrary older commit on `main` is still
rejected, so a stale local checkout cannot ship.

### Dev-facing flow

The guard's failure message now prints both paths, so a developer who hits it gets
the recipe without needing the Confluence page:

```bash
# Option 1 — ship all of main (normal path, unchanged)
git checkout main && git pull --ff-only origin main
git tag v1.0.60-rc01 && git push origin v1.0.60-rc01

# Option 2 — ship only SOME accumulated commits (DPE-695)
git checkout -b release/DPE-695-uat v1.0.59      # last released tag
git cherry-pick 371dad01 ebf71974                # any commits, any order
git push -u origin release/DPE-695-uat
git tag v1.0.60-rc01 $(git rev-parse origin/release/DPE-695-uat)
git push origin v1.0.60-rc01                     # → UAT, only those commits
# validate, then tag v1.0.60 from the same commit → prod
# keep the branch until that prod workflow Succeeded — no merge-back needed (see below)
```

One ordering constraint, printed by the guard on failure: **keep the branch until
the matching prod workflow has Succeeded** — tag pushes are async, and the guard
resolves the commit via the live branch when validation runs. Deleting at push
time can race either workflow.

### Why this path needs NO merge-back (unlike the prod hotfix path)

Worth stating explicitly, because section 5 Path B *does* require a merge-back and it is
natural to assume this inherits that. It does not, and the reason is that the two
flows start from opposite places:

| | section 5 Path B (prod hotfix) | DPE-695 (selective UAT promotion) |
| --- | --- | --- |
| Where the fix is authored | **on the hotfix branch** — it exists nowhere else | **already merged to main** first |
| Is the change on main? | No, until you merge back | **Yes, before the branch is even created** |
| Merge-back required? | **Yes** — or the fix is lost | **No** — it would be an empty merge |

In the DPE-695 flow the developer has already merged their work to `main` (that is
the premise — commits have accumulated there). The `release/*` branch only
*re-applies* a subset of those commits onto the released baseline to get a
deployable tree. The content is never unique to the branch.

Verified rather than assumed, on a scratch repo:

```
$ git cherry -v main release/DPE-695-uat
- 53cb903 commit 3          # "-" = change already upstream in main

$ git merge --no-edit release/DPE-695-uat   # on main
Merge made by the 'ort' strategy.
$ git diff --stat HEAD~1 HEAD
                            # (empty — tree unchanged)
```

So merging back adds an empty merge commit and nothing else. Telling developers to
do it would be busywork that also pollutes main's history with merge commits that
carry no change — and cherry-picks leave the original commits with different SHAs,
so repeated merge-backs would accumulate noise for no benefit.

**Correct guidance: delete the branch once the prod tag has shipped.** The guard
now says exactly this instead of the inherited merge-back reminder.

One genuine caveat: if someone fixes something **on the `release/*` branch itself**
— e.g. resolving a cherry-pick conflict differently, or patching a bug found during
UAT validation — then *that* change is unique to the branch and does need carrying
back to `main`. Otherwise it ships to prod and then silently regresses on the next
full release. The rule is therefore "no merge-back for a pure cherry-pick; if you
edited anything on the branch, port that edit to main."

### Scope: which products get this

**All of them, automatically.** Verified by rendering the sensor chart against the
live `products.yaml` and tracing the call path — not assumed.

The guard has exactly **one** definition and **one** caller:

- Defined once in `shared-workflow-templates.yaml` → `validate-tag-on-main`.
- Called once from `agents-pipeline-deploy.yaml` (line ~190), which every product's
  Sensor dispatches via `workflowTemplateRef: {{ $workflowTemplate }}` —
  defaulting to `agents-pipeline-deploy` for all products.

So the change lands for every product on the platform with no per-product edit:

| Product | Repo | Tag pattern rendered | Selective UAT works? |
| --- | --- | --- | --- |
| `okta-one` | `atko-bt/okta-one` | `v*-rc*`, plus `ui-v*-rc*` scope | **Yes** |
| `okta-one-studio` | `atko-bt/okta-one` (shared, `tagPrefix: studio-`) | `studio-v*-rc*` | **Yes** |
| `udp-rag` | `atko-bt/rag-infra` (multi-repo) | `v*-rc*` | **Yes** |

Two reasons it generalises cleanly rather than by luck:

1. **The Sensor filters on the tag ref only** — `^refs/tags/<prefix>v…-rc[0-9]+$`
   plus a `body.repository.full_name` match. There is **no branch condition** in the
   dependency filter, so a tag pushed on a `release/*` or `hotfix/*` branch fires
   the Sensor exactly as a tag on `main` does. The branch only matters later, inside
   the guard.
2. **The guard's RC regex already carries an optional prefix** —
   `^([a-zA-Z0-9_-]+-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$` — so `studio-v1.0.12-rc01`
   and `ui-v1.4.0-rc01` are classified as RC tags identically to bare `v1.4.0-rc01`.
   Prefixed products needed no special-casing.

**Multi-repo (`udp-rag`) works too.** `componentTags` is silently ignored on
multi-repo products, but this change is not `componentTags` — it is in the tag guard,
which every deploy passes through regardless of repo topology.

Two product-specific notes worth knowing, neither caused by this change:

- **Studio prod tags are currently disabled** in the Sensor —
  `{{- if ne $product.slug "okta-one-studio" }}` gates the non-rc pattern, marked
  `TEMPORARY`. So Studio can do a selective **UAT** release today, but the prod
  promotion half will not fire until that gate is removed. Flag it rather than
  assume it is an oversight.
- **udp-rag ships from `rag-infra`**, so its "last released tag" baseline and
  cherry-pick sources are that repo's history, not okta-one's. The flow is
  identical; only the repo differs.

### Deployment

No chart-version bump needed. `k8s/base/argocd/applications/argo-workflows-templates.yaml`
sources the chart by **git path** (`path: k8s/charts/agents-platform-workflow-templates`
at `targetRevision: feature/okta-one-bootstrap`), not by a pinned version in
`helm-versions.yaml` — so the change ships on merge to that branch. Worth
confirming the `argo-workflows-templates` Application syncs cleanly afterwards,
since the ClusterWorkflowTemplate is replaced in place.

### Still to do

- Update Confluence section 5 to document the UAT selective-promotion path alongside
  Path A / Path B (the guard's failure message references it).
- Optional follow-on: `api-` / `agent-` `componentTags` scopes, framed as "use
  this when the split is per-service, cherry-pick when it isn't."

## Rationale for the approach (why cherry-pick is the only option that fits)

Given the ask is **commit selection in arbitrary order**, and flags are ruled out,
there is exactly one shape that works: build a tree that contains the last
released baseline plus only the wanted commits, and tag *that*.

> **Superseded sketch — do not follow the commands below.** This subsection is
> the 22 Sep Path B draft that used `hotfix/*` and a merge-back. The implemented
> procedure is `release/*` for a selective UAT (pure cherry-picks need no
> merge-back) and `hotfix/*` only for a fix authored off `main`. Prod tags also
> resolve on `release/*` so a selective RC can be promoted from the same commit.
> See "Dev-facing flow" above for the actual commands.

### The flow (historical Path B draft)

```bash
# 1. Start from what UAT/prod last validated, NOT from main
git fetch origin --tags
git checkout -b hotfix/DPE-695-uat-selective v1.0.59

# 2. Cherry-pick only the commits you want, in any order you like
git cherry-pick 371dad01            # the model_node fix
git cherry-pick ebf71974            # and the audit-log change, say
git push -u origin hotfix/DPE-695-uat-selective

# 3. Tag the branch head → deploys to UAT with ONLY those commits
git tag v1.0.60-rc01 $(git rev-parse origin/hotfix/DPE-695-uat-selective)
git push origin v1.0.60-rc01

# 4. Validate in UAT. If good, tag prod from the SAME commit
git tag v1.0.60 $(git rev-parse origin/hotfix/DPE-695-uat-selective)
git push origin v1.0.60

# 5. Merge the branch back to main so the picks aren't orphaned
#    (fast-forward-free; main already has these commits, so expect an empty
#     or trivially-conflicting merge — resolve in main's favour)
```

This is section 5 Path B generalised: same "cut from the released baseline, tag the
branch head, merge back after" shape the prod hotfix path already uses and the
pipeline already trusts. The only new thing is cherry-picking more than one commit
and doing it for a **UAT** tag.

### What has to change on our side — exactly one thing

Step 3 fails today. `validate-tag-on-main` rejects any `-rc` tag not at main's
tip, with no `hotfix/*` fallback — that is **option B**, ~10 lines, strictly
additive. Step 4 already works: prod tags accept `hotfix/*` commits today.

So: **implement B, and the flow above becomes available immediately.** No other
platform change is required. `componentTags` is not needed for this at all.

### Why this is the right answer despite the obvious objection

The objection is that cherry-picking is manual, error-prone, and this team is
disorganized — the same argument that killed flags. Three reasons it still wins:

1. **It is the only thing that satisfies the literal ask.** Selecting arbitrary
   commits requires constructing a tree. There is no configuration-only path to
   that, from us or anyone.
2. **The effort is per-incident, not ongoing.** Unlike flags, nothing accumulates.
   A cherry-pick branch is created, used, merged back, deleted. Nothing to
   maintain between incidents and nothing to retire later — which directly
   addresses the maintenance objection.
3. **It reuses a path that already exists and is already documented.** The team
   is not learning a new concept, they are applying section 5 Path B to UAT. The guard
   already prints which `hotfix/*` branch resolved a tag, so it is auditable.

### Honest risks, stated up front

- **Cherry-picks can conflict**, and resolving them mid-incident is where mistakes
  happen. Picking a commit whose parent is missing gives a compiling-but-wrong
  tree. Mitigation: keep the pick set as small as possible, and treat UAT
  validation as real rather than a formality — which is exactly the habit the
  cadence data says is weak.
- **Forgetting the merge-back (step 5) orphans the fix**, so the next full release
  silently drops it. The guard prints a `⚠` reminder on the prod path; we should
  print the same on the new RC path.
- **This does not make unready work on main safe.** It routes around it. Without
  flags, that remains a process rule the team holds themselves — worth saying once,
  plainly.

### Where `componentTags` still earns its place

Not as the answer to this ticket, but as a genuine reducer of how often the
cherry-pick path is needed: when the wanted fix and the unwanted work are in
different services, a scoped tag from main's tip is far simpler and has no
conflict risk. Given the change data (`Studio/` 317 files, `backend/` 106,
`frontend/` 49, `api/` 24), that case will come up.

Recommend adding `api-` and `agent-` scopes as a **cheap follow-on**, explicitly
framed as "use this when you can, cherry-pick when you can't" — not as the fix for
DPE-695.

## Superseded recommendation (kept for context — flags ruled out, C-primary was wrong)

With A off the table, the answer is **C + B together** — C as the everyday
mechanism, B as the escape hatch. Both are additive; neither needs the dev team
to maintain anything ongoing, which is the constraint that killed A.

### Why C carries most of the weight — the change data supports it

Between the last August prod release (`v1.0.53`) and the 17 Sep release
(`v1.0.58`) — the 29-day gap — the changes split across directories like this:

| Directory | Files changed | Maps to service |
| --- | --- | --- |
| `Studio/` | 317 | **separate product** (`okta-one-studio`, own tag track) |
| `backend/` | 106 | `agent` |
| `frontend/` | 49 | `frontend` |
| `api/` | 24 | `api` |
| `db/` | 5 | `migrations` |

Two things fall out of that, and they are the reason to lead with C:

1. **The bulk of the churn is `Studio/`**, which is already a separate product
   with its own `studio-v*` tag track. It does not gate okta-one releases at all.
   So the "everything is stuck behind everything" feeling is partly an artefact of
   one repo holding two products — and that half is already solved.
2. **The remaining okta-one churn is genuinely service-separated** — 106 files in
   `agent`, 49 in `frontend`, 24 in `api`. A fix in `api` and unready work in
   `agent` is not a hypothetical; it is the actual shape of the history. That is
   precisely the case `componentTags` handles.

So per-service scoping is not a partial answer here. On this repo's real change
pattern it is likely to cover most incidents, with no ongoing maintenance burden
— a `products.yaml` entry is set once and then forgotten, which is exactly what a
team with limited process bandwidth needs.

### Step 1 — add `api-` and `agent-` component scopes (do this first)

`products.yaml`, okta-one entry:

```yaml
componentTags:
  - prefix: ui-           # existing
    services: [frontend]
  - prefix: api-          # new
    services: [api]
  - prefix: agent-        # new
    services: [agent]
```

Plus the matching `allowTags` update in `manages-{uat,prod}/image-updater-cr.yaml`
so each scoped service accepts its prefix (`^(api-)?v…`, `^(agent-)?v…`). **Do not
skip that second half** — omitted, the tag builds and never deploys, which is a
confusing failure to debug.

Then the dev team's flow for the reported problem becomes: merge fix to `main`,
tag `api-v1.0.60-rc01`, UAT gets the new api image only, agent stays on its last
released image. Validate, tag `api-v1.0.60`, done. No branch juggling, nothing to
maintain between incidents.

**Limits to state plainly when handing this over:**

- **Image-only.** A fix needing a `ci.yaml`/env change cannot ship scoped; it
  needs a full `v*`. Also skips the SDET postsync suite.
- **Same-service case is not covered.** Fix and unready work both in `api` →
  falls through to B.
- Still tip-pinned: the tag must be cut from main's tip.

### Step 2 — land B as the escape hatch

Add the `hotfix/*` pass condition to the RC branch of `validate-tag-on-main`
(~10 lines, strictly additive, mirrors the proven prod path). This covers the two
cases C cannot: fix and unready work in the **same** service, and a fix that must
be cut from an **older commit** than main's tip.

Frame this to the dev team as the break-glass path, not the daily one — it
requires creating a `hotfix/*` branch and remembering to merge back, which is
exactly the kind of multi-step discipline that this team struggles with. C should
be the habit precisely because it has no steps to forget.

### Step 3 — raise the release-cadence observation separately

**Do not bundle this into DPE-695.** Fixing the promotion mechanism while the
validation loop stays broken means we will be back here. But it is a different
conversation with a different owner, and attaching it to a tooling ticket makes
the tooling fix look conditional on a process debate.

The data to bring: four RCs cut and never promoted (`v1.0.54`–`v1.0.57`, all
within 9–11 Sep), a 29-day prod gap, and same-day rc→prod whenever a release
actually completes. That last figure is the important one — **the pipeline is not
slow.** Ask rather than assert: were those four superseded by `v1.0.58`, or did
validation start and not finish? Both readings point at the sign-off loop, but
they call for different fixes.

Worth noting the honest risk of proceeding without A: C and B route *around*
unready work on main, they do not make it safe. Without flags, "don't leave
unfinished work on main for four weeks" stays a process rule the team has to hold
themselves. Our tooling can make the exception cheap; it cannot make the rule
unnecessary.

### Not doing

- **A (feature flags)** — declined by the dev team, 22 Sep.
- **D (long-lived `release/*`)** — only option that replaces rather than extends
  the current flow, and reverses the March decision. If anyone wants it, reopen
  that decision explicitly.
- **E (revert-to-green)** — keep in the toolbox for a one-commit case, but it is
  corrosive as a habit and this team will not reliably re-land reverted work.

## Provenance

- Guard logic: `shared-workflow-templates.yaml` → `validate-tag-on-main`, read
  22 Sep 2026. RC tip-pinning at lines ~392-401; prod ancestor + `hotfix/*`
  fallback at ~404-427.
- Evaluation order verified by reading the block directly: the
  `TAG_SHA = MAIN_SHA` check `exit 0`s at line ~388, five lines *before* the RC
  regex at ~392. This is what makes option B provably additive, so it is worth
  re-checking if that block is ever reordered.
- `componentTags` schema: `products.yaml` lines ~187-232; okta-one's `ui-` scope
  at ~316-318.
- Tag history and gap measurements: `git for-each-ref` / `git log` against
  `atko-bt/okta-one` `origin/main`, fetched 22 Sep 2026.
- Per-directory change counts: `git diff --name-only v1.0.53..v1.0.58` on
  `atko-bt/okta-one`, 22 Sep 2026. Directory→service mapping from
  `okta-one/cicd/ci.yaml` (`api`, `frontend`, `migrations` default to their own
  names; `agent` is explicitly `path: backend/agent`).
- Scoped-RC tip-pinning confirmed by testing the guard's own regex against
  `ui-v1.0.60-rc01` and `studio-v1.0.12-rc01` — both match the RC pattern, so
  both are tip-pinned.
- **Not verified:** whether the four abandoned RCs were abandoned or superseded.
  Needs the dev team, not the repo.
- **Not verified:** that `api` and `agent` changes were genuinely independent
  within any single incident. The 29-day aggregate shows they are separable in
  general, which is enough to justify C, but it does not prove C would have
  covered the specific incident Deepankar hit. That is worth one question before
  committing to C as the primary answer.
