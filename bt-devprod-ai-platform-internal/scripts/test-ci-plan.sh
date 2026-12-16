#!/usr/bin/env bash
# The PR ci task reads an optional tests list from cicd/ci.yaml.
# No list -> make ci in the platform image. A list -> those commands.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PR="$ROOT/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml"
IMAGE="414348678967.dkr.ecr.us-west-2.amazonaws.com/argo-ci:v1-2"
pass=0
fail=0

ok() { echo "  PASS  $1"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $1"; fail=$((fail + 1)); }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 - "$PR" "$TMP/ci-plan.py" << 'PY'
import pathlib, sys, textwrap
src, dest = sys.argv[1:]
text = pathlib.Path(src).read_text()
start = text.index("# --- ci-plan ---")
end = text.index("# --- /ci-plan ---")
body = textwrap.dedent("\n".join(text[start:end].splitlines()[1:]))
pathlib.Path(dest).write_text(body + "\n")
compile(body, "ci-plan", "exec")
print("extracted")
PY

plan() {
  local repo="$1" ci_path="${2:-}"
  REPO_ROOT="$repo" CI_PATH="$ci_path" ARGO_CI_IMAGE="$IMAGE" \
    CI_PLAN_OUT="$TMP/out.json" python3 "$TMP/ci-plan.py" > "$TMP/stdout.json"
  cat "$TMP/out.json"
}

mkdir -p "$TMP/empty" "$TMP/services/cicd" "$TMP/listed/cicd" "$TMP/sub/Studio/cicd" \
  "$TMP/emptytests/cicd" "$TMP/bad/cicd"

printf 'services:\n  - name: api\n    type: service\n' > "$TMP/services/cicd/ci.yaml"
cat > "$TMP/listed/cicd/ci.yaml" << 'EOF'
tests:
  - name: api
    command: make ci-api
  - name: web
    image: public.ecr.aws/docker/library/node:20.20.0-alpine
    command: make ci-web
EOF
cat > "$TMP/sub/Studio/cicd/ci.yaml" << 'EOF'
tests:
  - name: web
    image: public.ecr.aws/docker/library/node:20.20.0-alpine
    command: make ci-web
EOF
printf 'tests: []\n' > "$TMP/emptytests/cicd/ci.yaml"
python3 - "$TMP/bad/cicd/ci.yaml" << 'PY'
import pathlib, sys
pathlib.Path(sys.argv[1]).write_text('tests:\n  - name: web\n    command: "make ci\\nmore"\n')
PY

python3 - "$TMP" "$IMAGE" << 'PY'
import json, os, subprocess, sys
tmp, image = sys.argv[1:]
script = os.path.join(tmp, "ci-plan.py")

def run(repo, ci_path=""):
    env = os.environ.copy()
    env.update(REPO_ROOT=repo, CI_PATH=ci_path, ARGO_CI_IMAGE=image, CI_PLAN_OUT=os.path.join(tmp, "case.json"))
    proc = subprocess.run([sys.executable, script], env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(proc.returncode)
    return json.loads(proc.stdout)

def fail(repo, ci_path=""):
    env = os.environ.copy()
    env.update(REPO_ROOT=repo, CI_PATH=ci_path, ARGO_CI_IMAGE=image, CI_PLAN_OUT=os.path.join(tmp, "case.json"))
    proc = subprocess.run([sys.executable, script], env=env, text=True, capture_output=True)
    if proc.returncode == 0:
        raise SystemExit("expected failure for " + repo)
    return proc.stderr

missing = run(os.path.join(tmp, "empty"))
services = run(os.path.join(tmp, "services"))
assert missing == services
assert missing[0]["mode"] == "default"
assert missing[0]["command"] == "make ci"
assert missing[0]["image"] == image
assert missing[0]["name"] == "make-ci"

listed = run(os.path.join(tmp, "listed"))
assert [s["name"] for s in listed] == ["api", "web"]
assert listed[0]["image"] == image and listed[0]["command"] == "make ci-api"
assert listed[0]["mode"] == "custom"
assert listed[1]["image"] == "public.ecr.aws/docker/library/node:20.20.0-alpine"
assert listed[1]["command"] == "make ci-web"

sub_root = run(os.path.join(tmp, "sub"))
assert sub_root[0]["mode"] == "default"
sub = run(os.path.join(tmp, "sub"), "Studio")
assert sub[0]["name"] == "web" and sub[0]["mode"] == "custom"

fail(os.path.join(tmp, "emptytests"))
fail(os.path.join(tmp, "bad"))
print("plan-ok")
PY
ok "planner cases"

okta_root="$(cd "$ROOT/.." && pwd)/okta-one"
if [ -f "$okta_root/cicd/ci.yaml" ]; then
  mode="$(plan "$okta_root" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["mode"])')"
  if [ "$mode" = "default" ]; then ok "okta-one root stays make ci"; else bad "okta-one root stays make ci"; fi
fi
if [ -f "$okta_root/Studio/cicd/ci.yaml" ]; then
  plan "$okta_root" "Studio" > "$TMP/studio.json"
  python3 - "$TMP/studio.json" "$IMAGE" << 'PY'
import json, sys
steps = {s["name"]: s for s in json.load(open(sys.argv[1]))}
image = sys.argv[2]
assert steps["api"]["command"] == "make ci-api"
assert steps["api"]["image"] == image
assert steps["web"]["image"] == "public.ecr.aws/docker/library/node:20.20.0-alpine"
assert steps["web"]["command"] == "make ci-web"
print("studio-ok")
PY
  ok "studio tests list"
  if grep -q 'AS web-test' "$okta_root/Studio/cicd/Dockerfile"; then
    ok "web-test stage still in the Dockerfile"
  else
    bad "web-test stage still in the Dockerfile"
  fi
  recipe="$(awk '/^ci-web:/{p=1} p' "$okta_root/Studio/Makefile")"
  if printf '%s' "$recipe" | grep -q 'docker build'; then
    bad "ci-web does not docker build"
  else
    ok "ci-web does not docker build"
  fi
  for gate in "yarn install --immutable" "format:check" " lint" "test:coverage" "build:internal"; do
    if printf '%s' "$recipe" | grep -q "$gate"; then ok "ci-web runs $gate"; else bad "ci-web runs $gate"; fi
  done
  if printf '%s' "$recipe" | grep -qE '3\.5\.1|20\.20\.0|node -e|mktemp|npm install|tar '; then
    bad "ci-web does not pin versions or bootstrap the image"
  else
    ok "ci-web does not pin versions or bootstrap the image"
  fi
fi

python3 - "$PR" "$TMP/ci-prep.sh" << 'PY'
import pathlib, sys, textwrap
src, dest = sys.argv[1:]
text = pathlib.Path(src).read_text()
start = text.index("# --- ci-prep ---")
end = text.index("# --- /ci-prep ---")
body = textwrap.dedent("\n".join(text[start:end].splitlines()[1:]))
pathlib.Path(dest).write_text(body + "\n")
PY
sh -n "$TMP/ci-prep.sh"
ok "ci-prep shell parses"
# Platform image stays on the workspace. Product images take the other branch.
{
  cat "$TMP/ci-prep.sh"
  printf '%s\n' 'printf "%s\n" "$CI_WORKDIR"'
} > "$TMP/ci-prep-run.sh"
stayed="$(CI_IMAGE="$IMAGE" ARGO_CI_IMAGE="$IMAGE" CI_PATH="Studio" CI_WORKDIR="/workspace/repo/Studio" \
  sh "$TMP/ci-prep-run.sh")"
if [ "$stayed" = "/workspace/repo/Studio" ]; then
  ok "platform image stays on the workspace"
else
  bad "platform image stays on the workspace"
fi

rm -f /tmp/ci.pipe "$TMP/ci-log.txt"
mkfifo /tmp/ci.pipe
tee "$TMP/ci-log.txt" < /tmp/ci.pipe &
teepid=$!
set +e
sh -c 'echo from-ci; exit 7' > /tmp/ci.pipe 2>&1
status=$?
set -e
wait "$teepid" || true
rm -f /tmp/ci.pipe
if [ "$status" = 7 ] && grep -q from-ci "$TMP/ci-log.txt"; then
  ok "ci log keeps the command exit code"
else
  bad "ci log keeps the command exit code"
fi

echo "helm template"
rendered="$(helm template test "$ROOT/k8s/charts/agents-platform-workflow-templates" -s templates/agents-pipeline-pr.yaml)"
printf '%s\n' "$rendered" > "$TMP/pr.yaml"
for needle in \
  "name: ci-plan" \
  "name: ci-steps" \
  "tasks.ci-plan.outputs.parameters.tests" \
  '"command": "make ci"' \
  "parallelism: 1" \
  'depends: "(ci.Succeeded || ci.Skipped)' \
  "memory: 16Gi" \
  "apk add --no-cache make" \
  "/workspace/ci-tests.json" \
  "@yarnpkg/cli-dist" \
  "mktemp -d"
do
  if printf '%s' "$rendered" | grep -F -q -- "$needle"; then ok "rendered $needle"; else bad "rendered $needle"; fi
done
python3 - "$TMP/pr.yaml" << 'PY'
import pathlib, sys, yaml
docs = list(yaml.safe_load_all(pathlib.Path(sys.argv[1]).read_text()))
cwt = [d for d in docs if d and d.get("kind") == "ClusterWorkflowTemplate"][0]
templates = {t["name"]: t for t in cwt["spec"]["templates"]}
main = templates["main"]
task = next(t for t in main["dag"]["tasks"] if t["name"] == "ci")
steps = templates["ci-steps"]
ci = templates["ci"]
assert task.get("template") == "ci-steps", task
assert "withParam" not in task, task
assert "parallelism" not in task, task
assert steps.get("parallelism") == 1, steps
assert "steps" in steps, steps
assert "parallelism" not in ci, ci
assert "container" in ci, ci
print("parallelism-ok")
PY
ok "ci parallelism is on the steps template, not the DAG task or container"

echo
echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
