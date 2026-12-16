{{/*
Per-product label set. Pass `dict "Values" .Values "product" $product` as
the context.
*/}}
{{- define "agents-platform-sensor.productLabels" -}}
product: {{ .product.slug | quote }}
repository: {{ .product.slug | quote }}
{{- range $k, $v := .Values.commonLabels }}
{{ $k }}: {{ $v | quote }}
{{- end -}}
{{- end -}}

{{/*
Resolve the product's primary (dev-deploying) branch. Falls back to the
chart-level default when the products.yaml entry doesn't override.
Usage: {{ include "agents-platform-sensor.primaryBranch" (dict "Values" $.Values "product" $product) }}
*/}}
{{- define "agents-platform-sensor.primaryBranch" -}}
{{- .product.primaryBranch | default .Values.defaultPrimaryBranch -}}
{{- end -}}

{{/*
Slack webhook SM/K8s Secret slug for this product. Defaults to slug; override
via products.yaml `slack.webhookSlug` when sharing a channel with another
product. Threaded into deploy workflows as `slack-webhook-slug`.
Usage: {{ include "agents-platform-sensor.slackWebhookSlug" $product }}
*/}}
{{- define "agents-platform-sensor.slackWebhookSlug" -}}
{{- $slack := default dict .slack -}}
{{- $slug := required (printf "products.yaml entry %q is missing required `slug:` field" .slug) .slug -}}
{{- $slack.webhookSlug | default $slug -}}
{{- end -}}

{{/*
Resolve the workflow template name for this product. Falls back to the
chart-level default.
*/}}
{{- define "agents-platform-sensor.workflowTemplate" -}}
{{- (default dict .product.sensor).workflowTemplate | default .Values.defaultWorkflowTemplate -}}
{{- end -}}

{{/*
Whether the product opts in to Sensor generation. Default true; override
to false in products.yaml during onboarding when the repo's GitHub App
install isn't ready yet.
*/}}
{{- define "agents-platform-sensor.enabled" -}}
{{- $sensor := default dict .product.sensor -}}
{{- $enabled := $sensor.enabled -}}
{{- if eq (typeOf $enabled) "bool" -}}
{{- ternary "true" "" $enabled -}}
{{- else -}}
true
{{- end -}}
{{- end -}}

{{/*
Per-product tag namespace prefix. Empty by default (plain semver
`v<sem>` / `v<sem>-rc<n>`); products sharing a repo set `tagPrefix:` in
products.yaml to avoid cross-product UAT/prod collisions on tag pushes
(e.g. okta-one-studio sets `tagPrefix: studio-`).
Usage: {{ include "agents-platform-sensor.tagPrefix" $product }}
*/}}
{{- define "agents-platform-sensor.tagPrefix" -}}
{{- .tagPrefix | default "" -}}
{{- end -}}

{{/*
DNS-safe id for a componentTags scope, derived from its `prefix:` (products.yaml,
DPE-567). Used to name the per-scope push dependency/trigger (<slug>-push-<id> /
<slug>-cd-push-<id>). First REJECTS any prefix that isn't regex-safe
(`^[A-Za-z0-9_-]+$`) — the raw prefix is also interpolated unescaped into the
Sensor's `body.ref` regex, so a metacharacter (e.g. `ui.*-`) would silently
widen tag matching. Then lowercases, maps `_`→`-`, replaces any other
non-[a-z0-9-] char with `-`, and trims leading/trailing `-`, yielding a valid
DNS-1123 label segment; fails render if nothing alphanumeric remains.
Usage: {{ include "agents-platform-sensor.componentScopeId" $ct.prefix }}  (ui- → ui)

NOTE: regexReplaceAll takes (pattern, source, replacement) — pass the source as
the explicit 2nd arg; a piped form would misread the literal replacement as the
source. Assign `required` to `$_` so the id is emitted exactly once (not twice).
*/}}
{{- define "agents-platform-sensor.componentScopeId" -}}
{{- $raw := . | toString -}}
{{- if not (regexMatch "^[A-Za-z0-9_-]+$" $raw) -}}
{{- fail (printf "componentTags.prefix %q must match ^[A-Za-z0-9_-]+$ (regex-safe: alphanumerics, '-', '_')" $raw) -}}
{{- end -}}
{{- $id := regexReplaceAll "[^a-z0-9-]" ($raw | lower | replace "_" "-") "-" | trimAll "-" -}}
{{- $_ := required (printf "componentTags.prefix %q normalizes to an empty id" $raw) $id -}}
{{- $id -}}
{{- end -}}

{{/*
ROOT-product changed-file count, computed from body.head_commit — the push's
NET change (the merge/squash commit's diff vs its first parent) — NOT the
body.commits[] union.

WHY head_commit and not commits[]: when a PR branch contains an in-branch
`Merge branch 'main'` commit, GitHub computes THAT commit's per-commit file
list as its diff vs first parent — i.e. ALL of main's merged-in files. okta-one
PR #397 carried such a merge commit, injecting 109 non-Studio paths into
commits[]. A commits[]-union filter then sees non-Studio paths and fires the
root product's pipeline even though the NET change to main was entirely under a
sub-product tree (Studio/). head_commit reflects only what actually landed on
main, so the root product fires only when the net change touches its own tree.

Safe-by-construction: if head_commit is absent/empty (e.g. odd force-push),
this returns 0 and the root filter's `allCount == 0` clause fires anyway
(over-fire = today's behavior, never worse). It can never suppress a SUB-product
deploy — sub-products keep the commits[]-based count below.

Caveat: under rebase-merge, head_commit is just the last replayed commit, so a
root-tree change in an earlier commit of the same push could be missed. Affects
the dev push-deploy only (UAT/prod tags bypass the path filter); self-corrects
on the next push. Prefer squash/merge-commit on shared repos.

head_commit.{modified,added,removed} are already flat arrays → single @flatten.
`#(%"?*")#|#` counts only non-empty strings. Verified against tidwall/gjson on
the real #397 webhook payload (head_commit = 31 Studio files → okta-one no-fire).
See https://github.com/argoproj/argo-events/issues/3525
*/}}
{{- define "agents-platform-sensor.allFilesCountGjsonPath" -}}
[body.head_commit.modified,body.head_commit.added,body.head_commit.removed].@flatten.#(%"?*")#|#
{{- end -}}

{{/*
head_commit-scoped count of changed paths under a sibling sub-product tree
prefix. Used for the ROOT product's sibling counts so the
`allCount > <sibling>PathCount` comparison is apples-to-apples — both sides
from head_commit (the net change). `path` from products.yaml (e.g. Studio).
*/}}
{{- define "agents-platform-sensor.pathScopedFilesCountGjsonPathHead" -}}
{{- $path := . -}}
[body.head_commit.modified,body.head_commit.added,body.head_commit.removed].@flatten.#(%"{{ $path }}/**")#|#
{{- end -}}

{{/*
commits[]-union count of changed paths under a product tree prefix. Used by a
SUB-product's OWN filter (`<slug>PathCount > 0`): a sub-product should deploy if
its tree was touched ANYWHERE in the push (over-fire is safe — the deploy
pipeline re-checks the net diff via `git diff before..after`). Keeping this on
commits[] means a sub-product never under-fires regardless of merge strategy.
`path` comes from products.yaml (e.g. path: Studio → #(%"Studio/**")#).
*/}}
{{- define "agents-platform-sensor.pathScopedFilesCountGjsonPath" -}}
{{- $path := . -}}
[body.commits.#.modified.#(%"{{ $path }}/**")#,body.commits.#.added.#(%"{{ $path }}/**")#,body.commits.#.removed.#(%"{{ $path }}/**")#].@flatten.@flatten.#
{{- end -}}

{{/*
Govaluate-safe field name for a per-product path file count. Derived from
products.yaml `slug` (NOT from the tree `path:`) so rendered Sensors
never look hardcoded — e.g. slug okta-one-studio → okta_one_studioPathCount.
*/}}
{{- define "agents-platform-sensor.productCountFieldName" -}}
{{- printf "%sPathCount" (. | replace "-" "_") -}}
{{- end -}}

{{/*
Path-based event filter expression for the push Sensor. Returns a
govaluate expression (Argo Events expr filters use govaluate; regex =~ is
Go RE2 — no lookahead/lookbehind — and collection lambdas `{ ... }` are
invalid).

Evaluated against fields wired in sensor-push.yaml:
  ref                    → body.ref
  allCount               → allFilesCountGjsonPath (integer; root products only)
  <slug>PathCount        → pathScopedFilesCountGjsonPath for that product's
                           products.yaml `path:` (one field per repo sibling)

Three cases — driven entirely by products.yaml shape:

  Sub-product (entry has `path:` set)
    ref =~ "^refs/tags/" || (<slug>PathCount > 0)

  Root product whose repo is shared with sub-products
    ref =~ "^refs/tags/" || (ref =~ "^refs/heads/" && allCount == 0)
      || (allCount > sum of each sibling's <slug>PathCount)

  Root product, repo not shared
    No filter — returns empty string; caller skips the exprs block.

Tag pushes always bypass (empty commits[]; tagPrefix scopes tags).
Root-only empty-commits bypass covers force-pushes with no file list.

Usage:
  {{ include "agents-platform-sensor.pathFilterExpr" (dict "Values" $.Values "product" $product) }}
*/}}
{{- define "agents-platform-sensor.pathFilterExpr" -}}
{{- $product := .product -}}
{{- $values := .Values -}}
{{- $productPath := $product.path | default "" -}}
{{- $tagBypass := `ref =~ "^refs/tags/"` -}}
{{- if ne $productPath "" -}}
{{- $fn := include "agents-platform-sensor.productCountFieldName" $product.slug -}}
{{- printf "%s || (%s > 0)" $tagBypass $fn -}}
{{- else -}}
{{- $sum := "" -}}
{{- $hasSiblings := false -}}
{{- range $sibling := $values.products -}}
{{- if and (eq $sibling.repo $product.repo) (ne $sibling.slug $product.slug) ($sibling.path | default "") -}}
{{- $hasSiblings = true -}}
{{- $fn := include "agents-platform-sensor.productCountFieldName" $sibling.slug -}}
{{- if eq $sum "" -}}
{{- $sum = $fn -}}
{{- else -}}
{{- $sum = printf "%s + %s" $sum $fn -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if $hasSiblings -}}
{{- printf "%s || (ref =~ \"^refs/heads/\" && allCount == 0) || (allCount > %s)" $tagBypass $sum -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
Comma-separated list of sibling sub-product paths sharing this product's
repo. Used by the PR pipeline's setup step to compute "did this PR touch
the product's own tree" for gating the per-product `ci` step (which
otherwise runs unconditionally and wastes compute on PRs whose changes
are entirely under a sibling sub-product's subtree).

Returns:
  - For sub-products (entry has `path:` set): empty — the sub-product's
    own path is what setup uses; siblings are irrelevant.
  - For root products with sub-product siblings: comma-joined sibling
    paths (no trailing slash). E.g. okta-one → "Studio".
  - For products whose repo is not shared: empty.

Mirrors `agents-platform-sensor.pathFilterExpr` in semantics — same
products-driven predicate, just delivered to the PR workflow as data
(GitHub `pull_request` webhooks don't carry the changed-file list, so
filtering happens inside setup off `git diff base..head` rather than at
the sensor).

Usage:
  {{ include "agents-platform-sensor.siblingPaths" (dict "Values" $.Values "product" $product) }}
*/}}
{{- define "agents-platform-sensor.siblingPaths" -}}
{{- $product := .product -}}
{{- $values := .Values -}}
{{- if not ($product.path | default "") -}}
{{- $paths := list -}}
{{- range $sibling := $values.products -}}
{{- if and (eq $sibling.repo $product.repo) (ne $sibling.slug $product.slug) ($sibling.path | default "") -}}
{{- $paths = append $paths $sibling.path -}}
{{- end -}}
{{- end -}}
{{- join "," $paths -}}
{{- end -}}
{{- end -}}

{{/*
Stable sensor / workflow name suffix from a GitHub repo coordinate.
Usage: {{ include "agents-platform-sensor.repoSlug" "atko-bt/okta-one" }}
*/}}
{{- define "agents-platform-sensor.repoSlug" -}}
{{- . | replace "/" "-" -}}
{{- end -}}

{{/*
Root product slug for a shared GitHub repo — the enabled products.yaml entry
with no `path:` (sub-product tree). Used to name the repo-scoped PR Sensor and
dispatch workflow so they match other workflows (<slug>-pr-dispatch-*), not the
GitHub coordinate (atko-bt-okta-one-pr-dispatch-*).

Fails template render if no root entry exists — every shared repo must have
exactly one root product registered.

Usage: {{ include "agents-platform-sensor.repoRootProductSlug" (dict "Values" $.Values "repo" $repo) }}
*/}}
{{- define "agents-platform-sensor.repoRootProductSlug" -}}
{{- $repo := .repo -}}
{{- $values := .Values -}}
{{- $slug := "" -}}
{{- range $product := $values.products -}}
{{- $enabled := include "agents-platform-sensor.enabled" (dict "Values" $values "product" $product) -}}
{{- if and (eq $product.repo $repo) (eq $enabled "true") (not ($product.path | default "")) -}}
{{- $slug = $product.slug -}}
{{- end -}}
{{- end -}}
{{- if not $slug -}}
{{- fail (printf "shared repo %q has no enabled root product (path omitted) — cannot name PR sensor/dispatch workflow" $repo) -}}
{{- end -}}
{{- $slug -}}
{{- end -}}

{{/*
JSON array of primary branches for enabled products on a repo (deduplicated).
Used by the shared-repo PR Sensor's base.ref filter when multiple products
on the same repo declare different primaryBranch overrides (rare).
Usage: {{ include "agents-platform-sensor.repoPrimaryBranchesJson" (dict "Values" $.Values "repo" $repo) }}
*/}}
{{- define "agents-platform-sensor.repoPrimaryBranchesJson" -}}
{{- $repo := .repo -}}
{{- $values := .Values -}}
{{- $branches := list -}}
{{- range $product := $values.products -}}
{{- $enabled := include "agents-platform-sensor.enabled" (dict "Values" $values "product" $product) -}}
{{- if and (eq $product.repo $repo) (eq $enabled "true") -}}
{{- $branch := include "agents-platform-sensor.primaryBranch" (dict "Values" $values "product" $product) -}}
{{- if not (has $branch $branches) -}}
{{- $branches = append $branches $branch -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- $branches | toJson -}}
{{- end -}}

{{/*
JSON array of enabled products on a repo for the PR router workflow.
Each element: {slug, ciPath, siblingPaths, repo}.
Usage: {{ include "agents-platform-sensor.repoProductsJson" (dict "Values" $.Values "repo" $repo) }}
*/}}
{{- define "agents-platform-sensor.repoProductsJson" -}}
{{- $repo := .repo -}}
{{- $values := .Values -}}
{{- $entries := list -}}
{{- range $product := $values.products -}}
{{- $enabled := include "agents-platform-sensor.enabled" (dict "Values" $values "product" $product) -}}
{{- if and (eq $product.repo $repo) (eq $enabled "true") -}}
{{- $entry := dict "slug" $product.slug "ciPath" ($product.path | default "") "siblingPaths" (include "agents-platform-sensor.siblingPaths" (dict "Values" $values "product" $product)) "repo" $repo -}}
{{- $entries = append $entries $entry -}}
{{- end -}}
{{- end -}}
{{- $entries | toJson -}}
{{- end -}}

{{/*
JSON array of enabled products on a repo for the PUSH router workflow
(agents-pipeline-push-router). Push analogue of repoProductsJson — carries the
extra fields the push router needs that the PR router does not: tagPrefix (tag
routing), primaryBranch (branch→dev env detection), slackWebhookSlug (deploy
notification webhook). Each element:
  {slug, repo, ciPath, siblingPaths, tagPrefix, primaryBranch, slackWebhookSlug}

Multi-repo products (those with `additionalRepos:`) are EXCLUDED — they deploy
off their image repos via their own per-product Sensor, never off a shared
chart repo's push, so they must not appear in a shared repo's router fan-out.
Usage: {{ include "agents-platform-sensor.repoProductsPushJson" (dict "Values" $.Values "repo" $repo) }}
*/}}
{{- define "agents-platform-sensor.repoProductsPushJson" -}}
{{- $repo := .repo -}}
{{- $values := .Values -}}
{{- $entries := list -}}
{{- range $product := $values.products -}}
{{- $enabled := include "agents-platform-sensor.enabled" (dict "Values" $values "product" $product) -}}
{{- $isMultiRepo := gt (len ($product.additionalRepos | default list)) 0 -}}
{{- if and (eq $product.repo $repo) (eq $enabled "true") (not $isMultiRepo) -}}
{{- $entry := dict "slug" $product.slug "ciPath" ($product.path | default "") "siblingPaths" (include "agents-platform-sensor.siblingPaths" (dict "Values" $values "product" $product)) "repo" $repo "tagPrefix" (include "agents-platform-sensor.tagPrefix" $product) "primaryBranch" (include "agents-platform-sensor.primaryBranch" (dict "Values" $values "product" $product)) "slackWebhookSlug" (include "agents-platform-sensor.slackWebhookSlug" $product) -}}
{{- $entries = append $entries $entry -}}
{{- end -}}
{{- end -}}
{{- $entries | toJson -}}
{{- end -}}

{{/*
JSON array of enabled products on a repo that carry an AppConfig feature-flag
block (products.yaml `appconfig.application` + `appconfig.profiles.flags`), for
the AppConfig flag-promotion router (appconfig-flag-router, DPE-448). Each
element:
  {slug, repo, primaryBranch, flagBasePath, appconfigApplication,
   appconfigFlagsProfile, slackWebhookSlug}

flagBasePath defaults to `config/feature-flags/<slug>`; override per product via
products.yaml `appconfig.flagPath` (e.g. a sub-product nested under `Studio/`).
Products without an `appconfig` block are omitted (they have no flags to
promote). Empty result ("[]") means the repo has no flag-managed products →
the sensor template skips emitting a Sensor for it.
Usage: {{ include "agents-platform-sensor.repoProductsFlagJson" (dict "Values" $.Values "repo" $repo) }}
*/}}
{{- define "agents-platform-sensor.repoProductsFlagJson" -}}
{{- $repo := .repo -}}
{{- $values := .Values -}}
{{- $entries := list -}}
{{- range $product := $values.products -}}
{{- $enabled := include "agents-platform-sensor.enabled" (dict "Values" $values "product" $product) -}}
{{- $ac := $product.appconfig | default dict -}}
{{- $profiles := $ac.profiles | default dict -}}
{{- if and (eq $product.repo $repo) (eq $enabled "true") $ac.application $profiles.flags -}}
{{- $flagBase := $ac.flagPath | default (printf "config/feature-flags/%s" $product.slug) -}}
{{- $entry := dict "slug" $product.slug "repo" $repo "primaryBranch" (include "agents-platform-sensor.primaryBranch" (dict "Values" $values "product" $product)) "flagBasePath" $flagBase "appconfigApplication" $ac.application "appconfigFlagsProfile" $profiles.flags "slackWebhookSlug" (include "agents-platform-sensor.slackWebhookSlug" $product) -}}
{{- $entries = append $entries $entry -}}
{{- end -}}
{{- end -}}
{{- $entries | toJson -}}
{{- end -}}
