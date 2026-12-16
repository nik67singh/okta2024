#!/usr/bin/env bash
# Thorough tests for validate-tag-on-main:
#   - UAT (-rc) tags must equal origin/main tip, OR sit on release/* or
#     hotfix/* and NOT already be on main (DPE-695). Ancestors of main stay
#     rejected even when a release/hotfix branch contains them.
#   - Prod (non-rc) tags may be ancestors of main, or on hotfix/* or release/*.
#
# Layers:
#   1) Decision-matrix unit tests (pure bash, no git)
#   2) Helm render + YAML structure guards
#   3) Integration: extract rendered script, run against fixture git repos
#
# Mirrors k8s/charts/agents-platform-workflow-templates/templates/shared-workflow-templates.yaml
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHART="$ROOT/k8s/charts/agents-platform-workflow-templates"
TEMPLATE="$CHART/templates/shared-workflow-templates.yaml"
DEPLOY_TMPL="$CHART/templates/agents-pipeline-deploy.yaml"

pass=0
fail=0

ok()  { echo "  PASS  $*"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $*"; fail=$((fail + 1)); }

assert_eq() {
  local name="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then ok "$name"; else bad "$name — expected='$expected' actual='$actual'"; fi
}

assert_match() {
  local name="$1" pattern="$2" file="$3"
  if grep -qE "$pattern" "$file"; then ok "$name"; else bad "$name — pattern !~ $pattern in $file"; fi
}

assert_exit() {
  local name="$1" expected_rc="$2"
  shift 2
  local rc=0
  "$@" >/tmp/validate-tag-on-main-out.txt 2>&1 || rc=$?
  if [ "$rc" -eq "$expected_rc" ]; then
    ok "$name (exit $rc)"
  else
    bad "$name — expected exit $expected_rc got $rc"
    echo "    ---- output ----"
    sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
  fi
}

# ── 1. Decision logic (unit) ────────────────────────────────────────────────

is_rc_tag() {
  [[ "$1" =~ ^([a-zA-Z0-9_-]+-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$ ]]
}

classify_tag_deploy() {
  local tag_name="$1" tag_sha="$2" main_sha="$3" on_main_ancestor="$4" on_hotfix="$5"
  local on_release="${6:-false}"

  if [ "$tag_sha" = "$main_sha" ]; then
    echo tip
    return
  fi
  if is_rc_tag "$tag_name"; then
    # Branch ancestry is not enough: release/* and hotfix/* contain main.
    if [ "$on_main_ancestor" = "true" ]; then
      echo reject-rc-stale
      return
    fi
    if [ "$on_release" = "true" ] || [ "$on_hotfix" = "true" ]; then
      echo accept-rc-branch
      return
    fi
    echo reject-rc-stale
    return
  fi
  if [ "$on_main_ancestor" = "true" ]; then
    echo accept-prod-ancestor
    return
  fi
  if [ "$on_hotfix" = "true" ]; then
    echo accept-hotfix
    return
  fi
  if [ "$on_release" = "true" ]; then
    echo accept-release
    return
  fi
  echo reject
}

echo "== 1a. RC / prod tag classification =="
is_rc_tag "v1.0.38-rc01" && ok "v1.0.38-rc01 is RC" || bad "v1.0.38-rc01 is RC"
is_rc_tag "studio-v1.0.1-rc01" && ok "studio-v1.0.1-rc01 is RC" || bad "studio-v1.0.1-rc01 is RC"
is_rc_tag "udp-rag-v1.0.1-rc02" && ok "udp-rag-v1.0.1-rc02 is RC" || bad "udp-rag-v1.0.1-rc02 is RC"
is_rc_tag "v1.0.38" && bad "v1.0.38 should not be RC" || ok "v1.0.38 is prod"
is_rc_tag "studio-v1.0.1" && bad "studio-v1.0.1 should not be RC" || ok "studio-v1.0.1 is prod"
is_rc_tag "v1.0.38-rc01-extra" && bad "suffix after -rcN should not be RC" || ok "v1.0.38-rc01-extra not RC"
is_rc_tag "my-rc-branch" && bad "my-rc-branch should not be RC" || ok "my-rc-branch not RC"
is_rc_tag "v1.0.38-RC01" && bad "uppercase RC should not match" || ok "v1.0.38-RC01 not matched (case-sensitive)"
is_rc_tag "ui-v1.4.0-rc01" && ok "ui-v1.4.0-rc01 is RC" || bad "ui-v1.4.0-rc01 is RC"
is_rc_tag "ui-v1.4.0" && bad "ui-v1.4.0 should not be RC" || ok "ui-v1.4.0 is prod"
is_rc_tag "v1.4.0-rc1" && ok "v1.4.0-rc1 is RC" || bad "v1.4.0-rc1 is RC"
is_rc_tag "v1.4.0-rc" && bad "v1.4.0-rc without digits should not be RC" || ok "v1.4.0-rc is not RC"
# Sensor ref filters and the guard must agree on what an RC tag is.
SENSOR="$ROOT/k8s/charts/agents-platform-sensor/templates/sensor-push.yaml"
assert_match "sensor rc filter uses the same semver as the guard" \
  'sv\[0-9\]\+\\+\.\[0-9\]\+\\+\.\[0-9\]\+-rc\[0-9\]\+' "$SENSOR"

echo "== 1b. Decision matrix =="
assert_eq "incident: RC stale ancestor rejected" "reject-rc-stale" \
  "$(classify_tag_deploy v1.0.37-rc01 9e85399 45eaeff true false)"
assert_eq "RC at tip accepted" "tip" \
  "$(classify_tag_deploy v1.0.38-rc01 45eaeff 45eaeff true false)"
assert_eq "prefixed RC stale rejected" "reject-rc-stale" \
  "$(classify_tag_deploy studio-v1.0.1-rc01 aaa bbb true false)"
assert_eq "prefixed RC at tip accepted" "tip" \
  "$(classify_tag_deploy studio-v1.0.1-rc01 abc abc true false)"
assert_eq "prod ancestor of tip accepted" "accept-prod-ancestor" \
  "$(classify_tag_deploy v1.0.37 9e85399 45eaeff true false)"
assert_eq "prod at tip accepted" "tip" \
  "$(classify_tag_deploy v1.0.38 45eaeff 45eaeff true false)"
assert_eq "prod hotfix path accepted" "accept-hotfix" \
  "$(classify_tag_deploy v1.0.39 deadbeef 45eaeff false true)"
assert_eq "prod feature-branch rejected" "reject" \
  "$(classify_tag_deploy v1.0.39 deadbeef 45eaeff false false)"
# Non-RC tag that looks vaguely rc-ish still uses prod rules
assert_eq "non-semver tag uses prod rules (ancestor)" "accept-prod-ancestor" \
  "$(classify_tag_deploy weird-tag 9e85399 45eaeff true false)"
assert_eq "RC stale rejected even when release and hotfix contain it" "reject-rc-stale" \
  "$(classify_tag_deploy v1.0.37-rc01 old tip true true true)"
assert_eq "RC diverged on release accepted" "accept-rc-branch" \
  "$(classify_tag_deploy v1.0.60-rc01 pick tip false false true)"
assert_eq "RC diverged on hotfix accepted" "accept-rc-branch" \
  "$(classify_tag_deploy v1.0.60-rc01 fix tip false true false)"
assert_eq "RC on feature branch rejected" "reject-rc-stale" \
  "$(classify_tag_deploy v1.0.60-rc01 feat tip false false false)"
assert_eq "prod on release accepted" "accept-release" \
  "$(classify_tag_deploy v1.0.60 pick tip false false true)"

# ── 2. Helm render + structure ──────────────────────────────────────────────

echo "== 2. Helm render + YAML structure =="
RENDER=$(mktemp -d)
trap 'rm -rf "$RENDER"' EXIT

if ! helm template validate-tag-test "$CHART" >"$RENDER/all.yaml" 2>"$RENDER/helm.err"; then
  bad "helm template failed"
  cat "$RENDER/helm.err"
else
  ok "helm template succeeds"
fi

# Split CWT documents
python3 - <<'PY' "$RENDER/all.yaml" "$RENDER"
import re, sys, pathlib
src, outdir = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
# Document separators are a line that is only "---". A bash comment of
# dashes ("# ---- ... ----") also contains the substring "---\n" and must
# not split the ClusterWorkflowTemplate in half.
docs = re.split(r"(?m)^---[ \t]*\n", src.read_text())
for doc in docs:
    if "kind: ClusterWorkflowTemplate" in doc and re.search(r"(?m)^  name: workflow-shared-utilities$", doc):
        (outdir / "workflow-shared-utilities.yaml").write_text("---\n" + doc)
    if "kind: ClusterWorkflowTemplate" in doc and re.search(r"(?m)^  name: agents-pipeline-deploy$", doc):
        (outdir / "agents-pipeline-deploy.yaml").write_text("---\n" + doc)
PY

SHARED="$RENDER/workflow-shared-utilities.yaml"
DEPLOY_RENDERED="$RENDER/agents-pipeline-deploy.yaml"

[ -f "$SHARED" ] && ok "rendered workflow-shared-utilities CWT" || bad "missing workflow-shared-utilities CWT"
[ -f "$DEPLOY_RENDERED" ] && ok "rendered agents-pipeline-deploy CWT" || bad "missing agents-pipeline-deploy CWT"

# Extract validate-tag-on-main template block via yq/python
python3 - <<'PY' "$SHARED" "$RENDER/validate-template.yaml" "$RENDER/validate-script.sh"
import sys, yaml, pathlib
shared = pathlib.Path(sys.argv[1]).read_text()
# Helm may emit multiple docs; load all
docs = list(yaml.safe_load_all(shared))
cwt = next(d for d in docs if d and d.get("kind") == "ClusterWorkflowTemplate")
tmpl = next(t for t in cwt["spec"]["templates"] if t["name"] == "validate-tag-on-main")
pathlib.Path(sys.argv[2]).write_text(yaml.dump(tmpl))
script = tmpl["container"]["args"][0]
# Leave {{inputs.parameters.branch}} for sed substitution in runner
pathlib.Path(sys.argv[3]).write_text(script)
# Structural asserts printed for the shell harness via sidecar files
checks = []
rs = tmpl.get("retryStrategy") or {}
checks.append(("retry_limit", str(rs.get("limit"))))
checks.append(("retry_policy", str(rs.get("retryPolicy"))))
params = [p["name"] for p in (tmpl.get("inputs") or {}).get("parameters") or []]
checks.append(("inputs", ",".join(params)))
checks.append(("has_git_fetch_retry", "yes" if "git_fetch_retry()" in script else "no"))
checks.append(("has_rc_tip_error", "yes" if "UAT RC tag" in script and "must point at the current origin/main tip" in script else "no"))
checks.append(("has_prod_ancestor_msg", "yes" if "Prod tag commit verified on main" in script else "no"))
checks.append(("has_hotfix_path", "yes" if "diverged release/hotfix path" in script else "no"))
checks.append(("argo_inputs_literal", "yes" if "{{inputs.parameters.branch}}" in script else "no"))
pathlib.Path(sys.argv[1]).parent.joinpath("struct-checks.txt").write_text("\n".join(f"{k}={v}" for k,v in checks))
PY

# python wrote struct-checks next to SHARED which is in RENDER
STRUCT="$RENDER/struct-checks.txt"
# The script above wrote to SHARED.parent - fix path
if [ ! -f "$STRUCT" ]; then
  # rewrite checks from validate-template
  python3 - <<'PY' "$RENDER/validate-template.yaml" "$RENDER/struct-checks.txt" "$RENDER/validate-script.sh"
import sys, yaml, pathlib
tmpl = yaml.safe_load(pathlib.Path(sys.argv[1]).read_text())
script = pathlib.Path(sys.argv[3]).read_text()
rs = tmpl.get("retryStrategy") or {}
params = [p["name"] for p in (tmpl.get("inputs") or {}).get("parameters") or []]
lines = [
  f"retry_limit={rs.get('limit')}",
  f"retry_policy={rs.get('retryPolicy')}",
  f"inputs={','.join(params)}",
  f"has_git_fetch_retry={'yes' if 'git_fetch_retry()' in script else 'no'}",
  f"has_rc_tip_error={'yes' if 'UAT RC tag' in script and 'must point at the current origin/main tip' in script else 'no'}",
  f"has_prod_ancestor_msg={'yes' if 'Prod tag commit verified on main' in script else 'no'}",
  f"has_hotfix_path={'yes' if 'diverged release/hotfix path' in script else 'no'}",
  f"argo_inputs_literal={'yes' if '{{inputs.parameters.branch}}' in script else 'no'}",
]
pathlib.Path(sys.argv[2]).write_text("\n".join(lines))
PY
fi

assert_eq "retryStrategy.limit=2" "2" "$(grep '^retry_limit=' "$STRUCT" | cut -d= -f2)"
assert_eq "retryStrategy.policy=OnError" "OnError" "$(grep '^retry_policy=' "$STRUCT" | cut -d= -f2)"
assert_eq "inputs only branch" "branch" "$(grep '^inputs=' "$STRUCT" | cut -d= -f2)"
assert_eq "git_fetch_retry present" "yes" "$(grep '^has_git_fetch_retry=' "$STRUCT" | cut -d= -f2)"
assert_eq "RC tip error present" "yes" "$(grep '^has_rc_tip_error=' "$STRUCT" | cut -d= -f2)"
assert_eq "prod ancestor path present" "yes" "$(grep '^has_prod_ancestor_msg=' "$STRUCT" | cut -d= -f2)"
assert_eq "hotfix path present" "yes" "$(grep '^has_hotfix_path=' "$STRUCT" | cut -d= -f2)"
assert_eq "Argo input placeholder preserved" "yes" "$(grep '^argo_inputs_literal=' "$STRUCT" | cut -d= -f2)"

# Caller wiring unchanged: only passes branch; setup depends on Succeeded|Skipped
assert_match "deploy still templateRefs validate-tag-on-main" \
  "template: validate-tag-on-main" "$DEPLOY_TMPL"
assert_match "setup depends Succeeded or Skipped" \
  'depends: "validate-tag-on-main.Succeeded \|\| validate-tag-on-main.Skipped"' "$DEPLOY_TMPL"
assert_match "caller passes branch only" \
  "name: branch" "$DEPLOY_TMPL"

# Source guards on unrendered template
assert_match "source RC tip-enforcement" \
  "UAT RC tag .* must point at the current origin/main tip" "$TEMPLATE"
assert_match "source rejects RC that is only an older main commit" \
  "An older commit on main is rejected even when a release/\\* or hotfix/\\* branch" "$TEMPLATE"
assert_match "unshallow fetch is retried" \
  "git_fetch_retry --quiet fetch --unshallow" "$TEMPLATE"
assert_match "unshallow failure is fail-closed" \
  "could not unshallow origin/main" "$TEMPLATE"
if grep -q "fetching main at depth 1000" "$TEMPLATE"; then
  bad "main history must not fall back to depth=1000"
else
  ok "unshallow failure does not fall back to truncated main"
fi
assert_match "branch prefix lookup is retried" \
  "git ls-remote .* attempt" "$TEMPLATE"
assert_match "branch kept until prod workflow succeeds" \
  "Keep the branch until that prod workflow has Succeeded" "$TEMPLATE"

# ── 3. Integration against fixture git repos ────────────────────────────────

echo "== 3. Integration (rendered script + git fixtures) =="

run_validate() {
  local branch="$1" repo_dir="$2"
  local script_inst rc=0
  script_inst=$(mktemp)
  # Substitute Argo input + rewrite hardcoded /workspace/repo for the harness.
  sed -e "s|{{inputs.parameters.branch}}|${branch}|g" \
      -e "s|/workspace/repo|${repo_dir}|g" \
      "$RENDER/validate-script.sh" >"$script_inst"
  # Keep -e off through return: a non-zero `return` under `set -e`
  # aborts the whole test script in bash.
  set +e
  bash "$script_inst" >"/tmp/validate-tag-on-main-out.txt" 2>&1
  rc=$?
  rm -f "$script_inst"
  return "$rc"
}

# Build a fixture origin with known history
FIXTURE=$(mktemp -d)
ORIGIN="$FIXTURE/origin.git"
WORK="$FIXTURE/work"
git init -b main --bare "$ORIGIN" >/dev/null
git clone "$ORIGIN" "$WORK" >/dev/null 2>&1
(
  cd "$WORK"
  git config user.email "test@example.com"
  git config user.name "validate-tag-test"
  echo c0 >f && git add f && git commit -m c0 >/dev/null
  OLD=$(git rev-parse HEAD)
  echo c1 >>f && git commit -am c1 >/dev/null
  echo c2 >>f && git commit -am c2 >/dev/null
  TIP=$(git rev-parse HEAD)
  git branch -M main
  git push -u origin main >/dev/null
  # feature-only commit not on main
  git checkout -b feature/x >/dev/null
  echo feat >>f && git commit -am feat >/dev/null
  FEAT=$(git rev-parse HEAD)
  git push origin feature/x >/dev/null
  # hotfix branch diverged from OLD
  git checkout -b hotfix/sec "$OLD" >/dev/null
  echo fix >>f && git commit -am fix >/dev/null
  HOTFIX=$(git rev-parse HEAD)
  git push origin hotfix/sec >/dev/null
  # selective release cut from OLD (which is ON main). Two new commits so the
  # first is an intermediate on the branch, not the tip, and neither is on main.
  git checkout -b release/sel "$OLD" >/dev/null
  echo picked >picked.txt && git add picked.txt && git commit -m picked >/dev/null
  REL_MID=$(git rev-parse HEAD)
  echo picked2 >picked2.txt && git add picked2.txt && git commit -m picked2 >/dev/null
  REL=$(git rev-parse HEAD)
  git push origin release/sel >/dev/null
  git checkout main >/dev/null
  # export SHAs
  echo "$OLD" >"$FIXTURE/old.sha"
  echo "$TIP" >"$FIXTURE/tip.sha"
  echo "$FEAT" >"$FIXTURE/feat.sha"
  echo "$HOTFIX" >"$FIXTURE/hotfix.sha"
  echo "$REL_MID" >"$FIXTURE/rel-mid.sha"
  echo "$REL" >"$FIXTURE/rel.sha"
)

OLD=$(cat "$FIXTURE/old.sha")
TIP=$(cat "$FIXTURE/tip.sha")
FEAT=$(cat "$FIXTURE/feat.sha")
HOTFIX=$(cat "$FIXTURE/hotfix.sha")
REL_MID=$(cat "$FIXTURE/rel-mid.sha")
REL=$(cat "$FIXTURE/rel.sha")

# Helper: workspace checkout at a given SHA with origin → bare fixture.
# Mirrors post-github-clone state (detached HEAD at tagged revision).
prep_repo_at() {
  local sha="$1" dest="$2"
  rm -rf "$dest"
  git clone "$ORIGIN" "$dest" >/dev/null 2>&1
  git -C "$dest" checkout --detach "$sha" >/dev/null 2>&1
  git -C "$dest" remote set-url origin "$ORIGIN"
  # Match pipeline clone shape: drop remote-tracking noise except origin URL.
  # validate-tag-on-main always re-fetches origin/main itself.
}

# github-clone shape: depth=1 of the tagged SHA, origin/main not present yet.
prep_shallow_at() {
  local sha="$1" dest="$2"
  rm -rf "$dest"
  mkdir -p "$dest"
  git -C "$dest" init -q -b main
  git -C "$dest" remote add origin "$ORIGIN"
  git -C "$dest" fetch --depth=1 -q origin "$sha"
  git -C "$dest" checkout -q FETCH_HEAD
}

REPO_A="$FIXTURE/repo-a"

# assert_exit wrapper that invokes run_validate and checks /tmp output
assert_validate() {
  local name="$1" expected_rc="$2" branch="$3" repo="$4"
  local rc=0
  set +e
  run_validate "$branch" "$repo"
  rc=$?
  set -e
  if [ "$rc" -eq "$expected_rc" ]; then
    ok "$name (exit $rc)"
  else
    bad "$name — expected exit $expected_rc got $rc"
    echo "    ---- output ----"
    sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -25
  fi
}

# 3a. Non-tag ref skips
prep_repo_at "$TIP" "$REPO_A"
assert_validate "non-tag ref skips (exit 0)" 0 refs/heads/main "$REPO_A"

# 3b. RC at tip
prep_repo_at "$TIP" "$REPO_A"
assert_validate "RC at tip passes" 0 refs/tags/v1.0.40-rc01 "$REPO_A"

# 3c. Incident: RC at older main ancestor
prep_repo_at "$OLD" "$REPO_A"
assert_validate "RC at older main ancestor fails (incident)" 1 refs/tags/v1.0.37-rc01 "$REPO_A"
if grep -q "must point at the current origin/main tip" /tmp/validate-tag-on-main-out.txt \
    && grep -q "An older commit on main is rejected" /tmp/validate-tag-on-main-out.txt; then
  ok "RC failure message mentions tip requirement and the stale-main rule"
else
  bad "RC failure message missing tip requirement or stale-main rule"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -15
fi

# 3d. Prefixed RC stale
prep_repo_at "$OLD" "$REPO_A"
assert_validate "studio RC at older ancestor fails" 1 refs/tags/studio-v1.0.2-rc01 "$REPO_A"

# 3e. Prefixed RC tip
prep_repo_at "$TIP" "$REPO_A"
assert_validate "studio RC at tip passes" 0 refs/tags/studio-v1.0.2-rc01 "$REPO_A"

# 3f. Prod at tip
prep_repo_at "$TIP" "$REPO_A"
assert_validate "prod tag at tip passes" 0 refs/tags/v1.0.40 "$REPO_A"

# 3g. Prod at ancestor (main moved on) — must still pass
prep_repo_at "$OLD" "$REPO_A"
assert_validate "prod tag at ancestor passes" 0 refs/tags/v1.0.37 "$REPO_A"
if grep -q "ancestor of tip" /tmp/validate-tag-on-main-out.txt; then
  ok "prod ancestor success path logged"
else
  bad "prod ancestor success path not logged"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -15
fi

# 3h. Prod on feature branch only — reject. The commit is on neither
# hotfix/* nor release/*. A prefix with no matching commit must not be
# logged as a fetch failure.
prep_repo_at "$FEAT" "$REPO_A"
assert_validate "prod tag on feature-only commit fails" 1 refs/tags/v1.0.99 "$REPO_A"
if grep -q "ERROR: git ls-remote" /tmp/validate-tag-on-main-out.txt \
    || grep -q "ERROR: git fetch failed" /tmp/validate-tag-on-main-out.txt; then
  bad "missing branch prefix logged as a fetch error"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -15
else
  ok "absent branch prefix is not a fetch error"
fi

# 3i. Hotfix diverged path — accept, and the reminder is merge-back
prep_repo_at "$HOTFIX" "$REPO_A"
assert_validate "prod tag on hotfix/* passes" 0 refs/tags/v1.0.41 "$REPO_A"
if grep -q "diverged release/hotfix path" /tmp/validate-tag-on-main-out.txt \
    && grep -q "If the fix was AUTHORED" /tmp/validate-tag-on-main-out.txt \
    && ! grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt; then
  ok "hotfix success path asks for merge-back"
else
  bad "hotfix success path reminder wrong"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

# 3j. RC on a hotfix commit soaks in UAT. Same merge-back reminder — the fix
# was authored on the branch, so the release/* "no merge-back" text is wrong here.
prep_repo_at "$HOTFIX" "$REPO_A"
assert_validate "RC on hotfix/* passes" 0 refs/tags/v1.0.41-rc01 "$REPO_A"
if grep -q "selective-promotion path" /tmp/validate-tag-on-main-out.txt \
    && grep -q "If the fix was AUTHORED" /tmp/validate-tag-on-main-out.txt \
    && ! grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt; then
  ok "hotfix RC reminder asks for merge-back"
else
  bad "hotfix RC reminder wrong"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

# 3l. Selective release: cherry-pick SHAs are not on main.
prep_repo_at "$REL" "$REPO_A"
assert_validate "RC on release/* head passes" 0 refs/tags/v1.0.60-rc01 "$REPO_A"
if grep -q "origin/release/sel" /tmp/validate-tag-on-main-out.txt \
    && grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt \
    && ! grep -q "If the fix was AUTHORED" /tmp/validate-tag-on-main-out.txt; then
  ok "release RC reminder skips merge-back"
else
  bad "release RC reminder wrong"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

prep_repo_at "$REL" "$REPO_A"
assert_validate "prod tag on release/* head passes" 0 refs/tags/v1.0.60 "$REPO_A"
if grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt; then
  ok "release prod reminder skips merge-back"
else
  bad "release prod reminder wrong"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

# Intermediate commit on the release branch (not the tip, not on main).
prep_repo_at "$REL_MID" "$REPO_A"
assert_validate "RC on intermediate release commit passes" 0 refs/tags/v1.0.60-rc02 "$REPO_A"

prep_repo_at "$REL" "$REPO_A"
assert_validate "prefixed RC on release/* passes" 0 refs/tags/studio-v1.0.2-rc03 "$REPO_A"

# 3m. Shallow clone, same shape as github-clone. This is the case the
# depth=1 main fetch gets wrong if we match the branch before proving the
# commit is not on main: OLD is an ancestor of both hotfix/sec and release/sel.
prep_shallow_at "$OLD" "$REPO_A"
assert_validate "shallow RC at main ancestor fails despite release/*" 1 refs/tags/v1.0.37-rc02 "$REPO_A"

prep_shallow_at "$REL" "$REPO_A"
assert_validate "shallow RC on release/* passes" 0 refs/tags/v1.0.60-rc04 "$REPO_A"

prep_shallow_at "$REL" "$REPO_A"
assert_validate "shallow prod tag on release/* passes" 0 refs/tags/v1.0.60 "$REPO_A"

prep_shallow_at "$FEAT" "$REPO_A"
assert_validate "shallow RC on feature commit fails" 1 refs/tags/v1.0.99-rc01 "$REPO_A"

# 3n. No release/* or hotfix/* on the remote at all. A diverged tag must fail
# cleanly — ls-remote of a missing prefix is not a fetch error.
EMPTY=$(mktemp -d)
git init -b main --bare "$EMPTY/origin.git" >/dev/null
git clone -q "$EMPTY/origin.git" "$EMPTY/work"
(
  cd "$EMPTY/work"
  git config user.email "test@example.com"
  git config user.name "validate-tag-test"
  echo a >a && git add a && git commit -q -m a
  echo b >b && git add b && git commit -q -m b
  git push -q -u origin main
  git checkout -q -b feature/only
  echo c >c && git add c && git commit -q -m c
  git push -q origin feature/only
  git rev-parse HEAD >"$EMPTY/feat.sha"
)
ORIGIN_SAVED="$ORIGIN"
ORIGIN="$EMPTY/origin.git"
prep_shallow_at "$(cat "$EMPTY/feat.sha")" "$REPO_A"
assert_validate "diverged prod tag with no release or hotfix branches fails" 1 refs/tags/v9.9.9 "$REPO_A"
if grep -q "ERROR: git ls-remote" /tmp/validate-tag-on-main-out.txt \
    || grep -q "ERROR: git fetch failed" /tmp/validate-tag-on-main-out.txt; then
  bad "missing release/hotfix prefix logged as a fetch error"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -15
else
  ok "repo with no release or hotfix branches does not log a fetch error"
fi
ORIGIN="$ORIGIN_SAVED"

# 3o. ui-v* uses the same guard as a full v* tag. Stale main is rejected;
# a release/* cherry-pick is accepted for both the RC and the prod tag.
prep_shallow_at "$OLD" "$REPO_A"
assert_validate "ui-v RC at main ancestor fails" 1 refs/tags/ui-v1.4.0-rc01 "$REPO_A"
prep_shallow_at "$REL" "$REPO_A"
assert_validate "ui-v RC on release/* passes" 0 refs/tags/ui-v1.4.0-rc01 "$REPO_A"
prep_shallow_at "$REL" "$REPO_A"
assert_validate "ui-v prod tag on release/* passes" 0 refs/tags/ui-v1.4.0 "$REPO_A"
prep_shallow_at "$TIP" "$REPO_A"
assert_validate "single-digit rcN at tip passes" 0 refs/tags/v1.0.40-rc1 "$REPO_A"

# 3p. Shallow prod tag of an older main commit must take the ancestor path,
# even though release/* and hotfix/* contain that commit.
prep_shallow_at "$OLD" "$REPO_A"
assert_validate "shallow prod ancestor passes" 0 refs/tags/v1.0.37 "$REPO_A"
if grep -q "ancestor of tip" /tmp/validate-tag-on-main-out.txt \
    && ! grep -q "diverged release/hotfix path" /tmp/validate-tag-on-main-out.txt; then
  ok "shallow prod ancestor did not fall through to the branch path"
else
  bad "shallow prod ancestor took the wrong path"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

# A tag that looks rc-ish but is not (no digits) stays on the prod rules.
prep_shallow_at "$OLD" "$REPO_A"
assert_validate "vX.Y.Z-rc with no digits is a prod ancestor" 0 refs/tags/v1.0.37-rc "$REPO_A"

# 3q. Nearby branch names do not count. Only release/* and hotfix/*.
(
  cd "$WORK"
  git checkout -q main
  git checkout -q -b fix/nope "$OLD"
  echo nope >nope.txt && git add nope.txt && git commit -q -m nope
  git rev-parse HEAD >"$FIXTURE/fixnope.sha"
  git push -q origin fix/nope
  git checkout -q -b releases/nope "$OLD"
  echo nope2 >nope2.txt && git add nope2.txt && git commit -q -m nope2
  git rev-parse HEAD >"$FIXTURE/relnope.sha"
  git push -q origin releases/nope
  git checkout -q main
)
prep_shallow_at "$(cat "$FIXTURE/fixnope.sha")" "$REPO_A"
assert_validate "RC on fix/* fails" 1 refs/tags/v1.0.70-rc01 "$REPO_A"
assert_validate "prod tag on fix/* fails" 1 refs/tags/v1.0.70 "$REPO_A"
prep_shallow_at "$(cat "$FIXTURE/relnope.sha")" "$REPO_A"
assert_validate "RC on releases/* (extra s) fails" 1 refs/tags/v1.0.71-rc01 "$REPO_A"
assert_validate "prod tag on releases/* fails" 1 refs/tags/v1.0.71 "$REPO_A"

# 3r. A commit on both prefixes: RC reports release/* (checked first),
# prod reports hotfix/* (checked first). Reminders must follow that choice.
git -C "$WORK" push -q origin "$REL:refs/heads/hotfix/also"
prep_shallow_at "$REL" "$REPO_A"
assert_validate "RC prefers release/* when both contain the commit" 0 refs/tags/v1.0.60-rc05 "$REPO_A"
if grep -q "origin/release/sel" /tmp/validate-tag-on-main-out.txt \
    && grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt; then
  ok "dual-branch RC logged release/*"
else
  bad "dual-branch RC logged the wrong prefix"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi
prep_shallow_at "$REL" "$REPO_A"
assert_validate "prod prefers hotfix/* when both contain the commit" 0 refs/tags/v1.0.61 "$REPO_A"
if grep -q "origin/hotfix/also" /tmp/validate-tag-on-main-out.txt \
    && grep -q "If the fix was AUTHORED" /tmp/validate-tag-on-main-out.txt \
    && ! grep -q "need no merge-back" /tmp/validate-tag-on-main-out.txt; then
  ok "dual-branch prod logged hotfix/*"
else
  bad "dual-branch prod logged the wrong prefix"
  sed 's/^/    /' /tmp/validate-tag-on-main-out.txt | tail -20
fi

# 3s. Deleting the branch removes the only resolution path for that SHA.
git -C "$WORK" push -q origin --delete hotfix/also release/sel
prep_shallow_at "$REL" "$REPO_A"
assert_validate "RC fails after release/* is deleted" 1 refs/tags/v1.0.60-rc06 "$REPO_A"
prep_shallow_at "$REL" "$REPO_A"
assert_validate "prod tag fails after release/* is deleted" 1 refs/tags/v1.0.60 "$REPO_A"
# The normal paths are unaffected by that deletion.
prep_shallow_at "$TIP" "$REPO_A"
assert_validate "RC at main tip still passes after release branch deleted" 0 refs/tags/v1.0.62-rc01 "$REPO_A"
prep_shallow_at "$OLD" "$REPO_A"
assert_validate "prod ancestor still passes after release branch deleted" 0 refs/tags/v1.0.36 "$REPO_A"
prep_shallow_at "$HOTFIX" "$REPO_A"
assert_validate "hotfix/* still passes after release branch deleted" 0 refs/tags/v1.0.63 "$REPO_A"

# 3k. Regression: setup gate still allows Skipped for non-tags (script exit 0)
prep_repo_at "$TIP" "$REPO_A"
assert_validate "PR/dev branch ref is no-op success (Skipped-equivalent)" 0 refs/heads/feature/foo "$REPO_A"
echo
echo "Results: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
