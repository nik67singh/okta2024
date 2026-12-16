#!/usr/bin/env bash
# One-heavy-build-per-node memory reservation.
# Compressed-layer caching stays at Kaniko's default: turning it off
# recompresses every cached layer and lengthens Studio CI.
# Guards docker/docker-shim.sh and every direct kaniko invocation in the
# agents-platform workflow chart.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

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

# ── docker-shim argument construction ────────────────────────────────────────
STUB="$(mktemp)"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$STUB" "$WORKDIR"' EXIT
cat > "$STUB" << 'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@"
EOF
chmod +x "$STUB"

run_shim() {
  KANIKO_PATH="$STUB" bash "$ROOT/docker/docker-shim.sh" "$@"
}

echo "1. docker-shim kaniko args"
# Drop a caller-exported registry so the cold path stays cache-off.
cold="$(CACHE_ECR_REGISTRY= run_shim build -f Dockerfile --target web-test --build-arg FOO=bar "$WORKDIR")"
assert_nomatch "shim keeps default full snapshot" '--snapshot-mode=redo' "$cold"
assert_nomatch "shim keeps compressed layer caching" '--compressed-caching=false' "$cold"
assert_match "shim keeps --no-push" '--no-push' "$cold"
assert_match "shim keeps --target" '--target=web-test' "$cold"
assert_match "shim keeps --build-arg" '--build-arg=FOO=bar' "$cold"
assert_nomatch "shim does not enable cache without CACHE_ECR_REGISTRY" '--cache=true' "$cold"

cached="$(CACHE_ECR_REGISTRY=111.dkr.ecr.us-west-2.amazonaws.com run_shim build -f Dockerfile "$WORKDIR")"
assert_nomatch "shim does not set snapshot-mode when cache is on" '--snapshot-mode=redo' "$cached"
assert_nomatch "shim keeps compressed caching when cache is on" '--compressed-caching=false' "$cached"
assert_match "shim cache repo unchanged" '--cache-repo=111.dkr.ecr.us-west-2.amazonaws.com/kaniko-cache' "$cached"

# Non-build commands must not be rewritten into kaniko.
if KANIKO_PATH="$STUB" bash "$ROOT/docker/docker-shim.sh" version >/dev/null 2>&1; then
  bad "shim fell through to docker-real (docker-real is not this stub)"
else
  # docker-real is absent in this unit test; fallthrough is the success path
  # as long as kaniko flags were not what ran. The stub prints args only when
  # exec'd for `build`. `version` execs docker-real and fails closed.
  ok "shim version does not exec the kaniko stub"
fi

# ── direct kaniko invocations keep default snapshot and compression ────────
echo "2. workflow kaniko invocations"
CHART="$ROOT/k8s/charts/agents-platform-workflow-templates/templates"
KANIKO_FILES="$(grep -lE '/usr/local/bin/kaniko|kaniko\.embeddedBinaryPath' "$CHART"/*.yaml)"
KANIKO_COUNT="$(printf '%s\n' "$KANIKO_FILES" | grep -c .)"
if [ "$KANIKO_COUNT" -lt 4 ]; then
  bad "expected at least 4 templates with kaniko, found $KANIKO_COUNT"
else
  ok "found $KANIKO_COUNT templates with kaniko"
fi

for f in $KANIKO_FILES; do
  base="$(basename "$f")"
  # Each invocation must keep cache flags and must not opt into
  # snapshot redo or compressed-caching=false.
  python3 - "$f" << 'PY' || fail=$((fail + 1))
import pathlib, sys
text = pathlib.Path(sys.argv[1]).read_text()
name = pathlib.Path(sys.argv[1]).name
needles = ("--cache=true", "--cache-ttl=24h")
forbidden = ("--snapshot-mode=redo", "--compressed-caching=false")
starts = []
for i, line in enumerate(text.splitlines(), 1):
    stripped = line.strip()
    if stripped.startswith("#"):
        continue
    if "/usr/local/bin/kaniko" in line or "kaniko.embeddedBinaryPath" in line:
        starts.append(i)
if not starts:
    print(f"  FAIL  {name} has no kaniko invocation")
    sys.exit(1)
lines = text.splitlines()
ok = True
for start in starts:
    window = "\n".join(lines[start - 1:start + 12])
    for needle in needles:
        if needle not in window:
            print(f"  FAIL  {name}:{start} missing {needle}")
            ok = False
    for flag in forbidden:
        if flag in window:
            print(f"  FAIL  {name}:{start} sets {flag}")
            ok = False
if ok:
    print(f"  PASS  {name} kaniko flags on {len(starts)} invocation(s)")
sys.exit(0 if ok else 1)
PY
done

# ── heavy build pods: request equals limit so the kubelet does not evict ───
echo "3. heavy-build memory request equals the limit"
python3 - << 'PY'
import pathlib, re, sys
root = pathlib.Path("k8s/charts/agents-platform-workflow-templates/templates")
# template name -> request and limit must both be this size. We scan from
# the template name to the next "- name:" at the same indent.
expected = {
    "agents-pipeline-pr.yaml": {
        "ci": "16Gi",
        "docker-build-validate": "16Gi",
    },
    "agents-pipeline-deploy.yaml": {
        "docker-build-and-push-service": "16Gi",
    },
    "agents-pipeline-storybook.yaml": {
        "kaniko-build-storybook": "16Gi",
    },
    "okta-one-pipeline-sandbox.yaml": {
        "kaniko-build-or-retag": "16Gi",
    },
}
fail = 0
for filename, templates in expected.items():
    text = (root / filename).read_text()
    for tmpl, size in templates.items():
        m = re.search(rf"(?m)^    - name: {re.escape(tmpl)}\n(.*?)(?=^    - name: |\Z)", text, re.S)
        if not m:
            print(f"  FAIL  {filename} missing template {tmpl}")
            fail += 1
            continue
        body = m.group(1)
        n = len(re.findall(rf"memory:\s*{re.escape(size)}", body))
        short = re.findall(r"memory:\s*(?:1Gi|2Gi|4Gi)", body)
        if n < 2 or short:
            print(f"  FAIL  {filename} {tmpl}: {size} count={n} short={short}")
            fail += 1
        else:
            print(f"  PASS  {filename} {tmpl} memory request and limit are {size}")
sys.exit(fail)
PY

# ── helm renders, and the rendered manifests still carry the flags ──────────
echo "4. helm template"
for tmpl in agents-pipeline-pr.yaml agents-pipeline-deploy.yaml agents-pipeline-storybook.yaml okta-one-pipeline-sandbox.yaml; do
  rendered="$(helm template test k8s/charts/agents-platform-workflow-templates -s "templates/$tmpl" 2>&1)" || {
    bad "helm template $tmpl"
    echo "$rendered" | tail -20
    continue
  }
  assert_nomatch "helm $tmpl keeps full snapshot" '--snapshot-mode=redo' "$rendered"
  assert_nomatch "helm $tmpl keeps compressed layer caching" '--compressed-caching=false' "$rendered"
  assert_match "helm $tmpl reserves memory 16Gi" 'memory: 16Gi' "$rendered"
done

deploy_rendered="$(helm template test k8s/charts/agents-platform-workflow-templates -s templates/agents-pipeline-deploy.yaml 2>/dev/null)"
deploy_kaniko="$(awk '/name: docker-build-and-push-service/,/^    - name: tag-service/' <<< "$deploy_rendered")"
assert_match "deploy kaniko still pushes to ECR" 'destination="$ECR_REGISTRY/$ECR_REPO:$PUSH_TAG"' "$deploy_kaniko"
assert_nomatch "deploy kaniko does not --no-push" '--no-push' "$deploy_kaniko"
pr_rendered="$(helm template test k8s/charts/agents-platform-workflow-templates -s templates/agents-pipeline-pr.yaml 2>/dev/null)"
assert_match "PR validate still --no-push" '--no-push' "$pr_rendered"

echo
echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
