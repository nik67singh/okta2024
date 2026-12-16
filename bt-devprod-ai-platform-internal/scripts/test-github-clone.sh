#!/usr/bin/env bash
# github-clone is the only git checkout for PR / deploy / storybook / sandbox.
# After fetch, chmod -R g+rX races with git packing loose objects on EFS.
# This guards the shared CWT and every pipeline that templateRefs it.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHART="$ROOT/k8s/charts/agents-platform-workflow-templates"
CLONE_SRC="$CHART/templates/git-clone-template.yaml"

pass=0
fail=0
ok()  { echo "  PASS  $*"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $*"; fail=$((fail + 1)); }

assert_match() {
  local name="$1" pattern="$2" value="$3"
  if grep -qF -- "$pattern" <<< "$value"; then ok "$name"; else bad "$name — missing [$pattern]"; fi
}

assert_nomatch() {
  local name="$1" pattern="$2" value="$3"
  if grep -qF -- "$pattern" <<< "$value"; then bad "$name — found [$pattern]"; else ok "$name"; fi
}

assert_count() {
  local name="$1" pattern="$2" file="$3" want="$4"
  local got
  got="$(grep -cF -- "$pattern" "$file" || true)"
  if [ "$got" -eq "$want" ]; then ok "$name ($got)"; else bad "$name — got $got want $want"; fi
}

echo "1. helm render (full chart + github-clone)"
if ! RENDER="$(helm template test "$CHART" 2>&1)"; then
  bad "helm template agents-platform-workflow-templates"
  echo "$RENDER" | tail -20
  echo "  $fail failed"
  exit 1
fi
ok "helm template agents-platform-workflow-templates"

CLONE="$(helm template test "$CHART" -s templates/git-clone-template.yaml 2>&1)" || {
  bad "helm template git-clone-template"
  echo "$CLONE" | tail -20
  echo "  $fail failed"
  exit 1
}
ok "helm template git-clone-template"

echo "2. every pipeline still uses the shared CWT"
for pair in \
  "agents-pipeline-pr.yaml:1" \
  "agents-pipeline-deploy.yaml:1" \
  "agents-pipeline-storybook.yaml:1" \
  "okta-one-pipeline-sandbox.yaml:2"
do
  file="${pair%%:*}"
  want="${pair##*:}"
  path="$CHART/templates/$file"
  got="$(awk '
    $0 ~ /templateRef:/ { ref=1; next }
    ref && $0 ~ /name: github-clone/ { n++; ref=0 }
    ref && $0 ~ /^[[:space:]]+- name:/ { ref=0 }
  END { print n+0 }
  ' "$path")"
  if [ "$got" -eq "$want" ]; then
    ok "$file templateRef github-clone x$want"
  else
    bad "$file templateRef github-clone — got $got want $want"
  fi
  if grep -q 'clusterScope: true' "$path"; then
    ok "$file clusterScope true"
  else
    bad "$file missing clusterScope true"
  fi
done

# Routers and flag workflows must not grow their own clone.
for file in agents-pipeline-pr-router.yaml agents-pipeline-push-router.yaml \
            appconfig-flag-router.yaml appconfig-flag-promotion.yaml
do
  if grep -q 'name: github-clone' "$CHART/templates/$file"; then
    bad "$file unexpectedly refs github-clone"
  else
    ok "$file does not clone"
  fi
done

echo "3. clone script keeps auth + fetch contract"
assert_match "set -e stays" "set -e" "$CLONE"
assert_match "scoped contents:read token" 'permissions:{contents:"read"}' "$CLONE"
assert_match "safe.directory before checkout" "safe.directory /workspace/repo" "$CLONE"
assert_match "depth-1 fetch" "fetch --depth=1 origin" "$CLONE"
assert_match "protocol v2 for SHA fetch" "protocol.version=2" "$CLONE"
assert_match "credentialed origin" "x-access-token:" "$CLONE"
assert_match "checkout FETCH_HEAD" "checkout FETCH_HEAD" "$CLONE"
assert_match "group_readable helper" "group_readable()" "$CLONE"
assert_match "group_readable on checkout" "group_readable /workspace/repo" "$CLONE"
assert_match "working-tree chmod" 'chmod -R g+rX "$root"' "$CLONE"

echo "4. gc disabled around fetch/checkout/chmod"
assert_match "local gc.auto 0" "git config --local gc.auto 0" "$CLONE"
# revision + default-branch paths each fetch and checkout with -c gc.auto=0
assert_count "gc.auto=0 on git -c fetch/checkout" "gc.auto=0" "$CLONE_SRC" 4
assert_nomatch "no gc --auto" "gc --auto" "$CLONE"

echo "5. chmod ENOENT is not a hard fail"
assert_match "captures chmod stderr" 'chmod -R g+rX "$root" 2>"$err"' "$CLONE"
assert_match "ENOENT filter" "No such file or directory" "$CLONE"
assert_match "non-ENOENT still fails" "chmod -R failed with non-ENOENT errors:" "$CLONE"
assert_match "empty diagnostic fails" "chmod -R failed with no diagnostic" "$CLONE"
assert_match "ENOENT tolerated when tree is readable" \
  "chmod reported missing paths (likely packed git objects); checkout is still accessible" "$CLONE"
assert_match "inaccessible tree still fails" \
  "is not group-accessible after chmod" "$CLONE"
assert_nomatch "no broad if ! chmod swallow" "if ! chmod -R g+rX" "$CLONE"
assert_nomatch "no inline CLONE_ROOT chmod block" "CLONE_ROOT=/workspace/repo" "$CLONE"

echo "6. later steps still see a git checkout"
SHARED="$(helm template test "$CHART" -s templates/shared-workflow-templates.yaml 2>/dev/null)"
assert_match "validate-tag-on-main still uses clone origin" \
  "github-clone having left a credentialed" "$SHARED"

echo "7. behavioral: git gc.auto 0 after init"
BEHAVE="$(mktemp -d)"
trap 'rm -rf "$BEHAVE"' EXIT
git init -q "$BEHAVE/repo"
git -C "$BEHAVE/repo" config --local gc.auto 0
got="$(git -C "$BEHAVE/repo" config --local --get gc.auto)"
if [ "$got" = "0" ]; then ok "git config gc.auto is 0"; else bad "gc.auto=$got"; fi
# Fetch/checkout with -c gc.auto=0 must not rewrite the local config.
git -C "$BEHAVE/repo" -c gc.auto=0 status -s >/dev/null
got="$(git -C "$BEHAVE/repo" config --local --get gc.auto)"
if [ "$got" = "0" ]; then ok "git -c gc.auto=0 leaves local config"; else bad "gc.auto mutated to $got"; fi

echo "8. extract production group_readable"
python3 - "$CLONE_SRC" "$BEHAVE/group_readable.sh" << 'PY'
import pathlib, sys, textwrap
src, dest = sys.argv[1:]
text = pathlib.Path(src).read_text()
start = text.index("# --- group_readable ---")
end = text.index("# --- /group_readable ---")
body = textwrap.dedent("\n".join(text[start:end].splitlines()[1:]))
pathlib.Path(dest).write_text(body + "\n")
print("extracted")
PY
ok "extracted group_readable"

write_chmod_stub() {
  local mode="$1"
  cat > "$BEHAVE/chmod" << EOF
#!/usr/bin/env bash
mode="$mode"
case "\$mode" in
  enoent)
    echo "chmod: \$2/.git/objects/99: No such file or directory" >&2
    echo "chmod: \$2/.git/objects/aa: No such file or directory" >&2
    ;;
  denied)
    echo "chmod: \$2/src/file: Permission denied" >&2
    ;;
  mixed)
    echo "chmod: \$2/.git/objects/99: No such file or directory" >&2
    echo "chmod: \$2/src/file: Permission denied" >&2
    ;;
  empty)
    ;;
esac
exit 1
EOF
  chmod +x "$BEHAVE/chmod"
}

run_guard() {
  local repo="$1"
  (
    PATH="$BEHAVE:$PATH"
    export PATH
    # shellcheck disable=SC1091
    . "$BEHAVE/group_readable.sh"
    group_readable "$repo"
  )
}

mkdir -p "$BEHAVE/workspace/repo/src"
echo ok > "$BEHAVE/workspace/repo/src/file"

echo "9. behavioral: chmod diagnostics"
write_chmod_stub enoent
if out="$(run_guard "$BEHAVE/workspace/repo" 2>&1)"; then
  if grep -q "checkout is still accessible" <<< "$out"; then
    ok "ENOENT-only + readable tree exits 0"
  else
    bad "ENOENT-only did not print the tolerated message"
  fi
else
  bad "ENOENT-only + readable tree exited nonzero: $out"
fi

write_chmod_stub denied
if out="$(run_guard "$BEHAVE/workspace/repo" 2>&1)"; then
  bad "Permission denied should fail"
else
  if grep -q "non-ENOENT" <<< "$out"; then
    ok "Permission denied + readable tree exits 1"
  else
    bad "Permission denied failed without non-ENOENT error: $out"
  fi
fi

write_chmod_stub mixed
if out="$(run_guard "$BEHAVE/workspace/repo" 2>&1)"; then
  bad "mixed ENOENT+denied should fail"
else
  if grep -q "non-ENOENT" <<< "$out"; then
    ok "mixed ENOENT + Permission denied exits 1"
  else
    bad "mixed failed without non-ENOENT error: $out"
  fi
fi

write_chmod_stub empty
if out="$(run_guard "$BEHAVE/workspace/repo" 2>&1)"; then
  bad "empty diagnostic should fail"
else
  if grep -q "no diagnostic" <<< "$out"; then
    ok "empty diagnostic exits 1"
  else
    bad "empty diagnostic failed without that error: $out"
  fi
fi

write_chmod_stub enoent
rm -rf "$BEHAVE/workspace/repo"
if out="$(run_guard "$BEHAVE/workspace/repo" 2>&1)"; then
  bad "ENOENT + missing tree should fail"
else
  if grep -q "not group-accessible" <<< "$out"; then
    ok "ENOENT + missing tree exits 1"
  else
    bad "missing tree failed without the error line: $out"
  fi
fi

echo "10. behavioral: real chmod -R on a checkout (both branch paths)"
# Tiny tree ≈ rag-embedding. Large-ish tree ≈ okta-one working copy.
for kind in tiny large; do
  r="$BEHAVE/$kind"
  git init -q "$r"
  git -C "$r" config --local gc.auto 0
  git -C "$r" config user.email t@t
  git -C "$r" config user.name t
  if [ "$kind" = tiny ]; then
    echo hi > "$r/README"
  else
    mkdir -p "$r/a/b/c"
    for i in $(seq 1 200); do printf 'x' > "$r/a/b/c/f$i"; done
  fi
  git -C "$r" add -A
  git -C "$r" -c gc.auto=0 commit -q -m init
  git -C "$r" -c gc.auto=0 checkout -q HEAD
  if chmod -R g+rX "$r" && [ -r "$r" ] && [ -x "$r" ]; then
    ok "real chmod -R $kind tree"
  else
    bad "real chmod -R $kind tree"
  fi
done

# Race: delete loose object dirs while chmod walks a wide tree (EFS analogue).
RACE="$BEHAVE/race"
git init -q "$RACE"
git -C "$RACE" config --local gc.auto 0
mkdir -p "$RACE/w"
for i in $(seq 1 400); do printf 'x' > "$RACE/w/$i"; done
mkdir -p "$RACE/.git/objects/99" "$RACE/.git/objects/aa"
printf 'o' > "$RACE/.git/objects/99/dead"
printf 'o' > "$RACE/.git/objects/aa/beef"
(
  sleep 0.05
  rm -rf "$RACE/.git/objects/99" "$RACE/.git/objects/aa"
) &
set +e
chmod -R g+rX "$RACE" 2>"$BEHAVE/race.err"
rc=$?
set -e
wait || true
if [ -d "$RACE" ] && [ -r "$RACE" ] && [ -x "$RACE" ]; then
  ok "race: working tree still accessible (chmod rc=$rc)"
else
  bad "race: working tree not accessible"
fi
# Real chmod may or may not lose the race. Only ENOENT diagnostics are ignorable.
if [ "$rc" -ne 0 ]; then
  if grep -q . "$BEHAVE/race.err" && ! grep -vE 'No such file or directory[[:space:]]*$' "$BEHAVE/race.err" | grep -q .; then
    ok "race: chmod stderr is ENOENT-only (guard would pass)"
  elif [ ! -s "$BEHAVE/race.err" ]; then
    ok "race: chmod nonzero with empty stderr (guard would fail closed)"
  else
    ok "race: chmod nonzero; guard would inspect: $(tr '\n' ' ' < "$BEHAVE/race.err")"
  fi
else
  ok "race: chmod finished before deletes (also a pass)"
fi

echo
if [ "$fail" -gt 0 ]; then
  echo "  $fail failed, $pass passed"
  exit 1
fi
echo "  $pass passed"
