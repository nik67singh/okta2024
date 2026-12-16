#!/usr/bin/env bash
# Argo rejects continueOn on a DAG task that also sets depends
# (agents-pipeline-storybook failed to apply after DPE-485).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

pass=0
fail=0
ok()  { echo "  PASS  $*"; pass=$((pass + 1)); }
bad() { echo "  FAIL  $*"; fail=$((fail + 1)); }

CHART="$ROOT/k8s/charts/agents-platform-workflow-templates"
RENDER=$(mktemp)
CWT=$(mktemp)
trap 'rm -f "$RENDER" "$CWT"' EXIT

if helm template test "$CHART" -s templates/agents-pipeline-storybook.yaml >"$RENDER" 2>/tmp/storybook-cwt-helm.err; then
  ok "helm template agents-pipeline-storybook"
else
  bad "helm template agents-pipeline-storybook"
  cat /tmp/storybook-cwt-helm.err
fi

eval "$(python3 - "$RENDER" <<'PY'
import sys, yaml

def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')

docs = list(yaml.safe_load_all(open(sys.argv[1])))
cwts = [d for d in docs if d and d.get("kind") == "ClusterWorkflowTemplate"]
story = next((d for d in cwts if d.get("metadata", {}).get("name") == "agents-pipeline-storybook"), None)

def emit(good, msg):
    kind = "ok" if good else "bad"
    print(f'{kind} "{esc(msg)}"')

if not story:
    emit(False, "rendered ClusterWorkflowTemplate/agents-pipeline-storybook")
    sys.exit(0)
emit(True, "rendered ClusterWorkflowTemplate/agents-pipeline-storybook")

templates = {t["name"]: t for t in story["spec"]["templates"]}
violations = []
for tmpl in story["spec"]["templates"]:
    for task in (tmpl.get("dag") or {}).get("tasks") or []:
        if task.get("depends") and task.get("continueOn"):
            violations.append(f"{tmpl['name']}/{task['name']}")
emit(not violations, "no DAG task combines depends + continueOn" + (f" ({violations})" if violations else ""))

deploy = {t["name"]: t for t in templates["deploy"]["dag"]["tasks"]}
destroy = {t["name"]: t for t in templates["destroy"]["dag"]["tasks"]}
emit(deploy["github-comment-ready"].get("template") == "github-comment-upsert-steps",
     "deploy github-comment-ready uses upsert-steps")
emit(deploy["github-comment-ready"].get("depends") == "helm-deploy.Succeeded",
     "deploy github-comment-ready depends on helm-deploy.Succeeded")
emit(deploy["github-comment-failure"].get("template") == "github-comment-upsert-steps",
     "deploy github-comment-failure uses upsert-steps")
emit("generate-github-token.Succeeded" in (deploy["github-comment-failure"].get("depends") or ""),
     "deploy github-comment-failure requires generate-github-token.Succeeded")
emit(destroy["github-comment-delete"].get("template") == "github-comment-delete-steps",
     "destroy github-comment-delete uses delete-steps")
emit("helm-destroy" in (destroy["github-comment-delete"].get("depends") or ""),
     "destroy github-comment-delete depends on helm-destroy")

for name in ("github-comment-upsert-steps", "github-comment-delete-steps"):
    emit(name in templates, f"template {name} exists")
    found = False
    for group in templates.get(name, {}).get("steps") or []:
        for step in group:
            co = step.get("continueOn") or {}
            if co.get("failed") and co.get("error"):
                found = True
    emit(found, f"{name} step has continueOn failed+error")

emit("github-comment-upsert" in templates, "inner github-comment-upsert still present")
emit("github-comment-delete-storybook" in templates, "inner github-comment-delete-storybook still present")
PY
)"

python3 - "$RENDER" "$CWT" <<'PY'
import sys, yaml
docs = list(yaml.safe_load_all(open(sys.argv[1])))
story = next(d for d in docs if d and d.get("kind") == "ClusterWorkflowTemplate"
             and d.get("metadata", {}).get("name") == "agents-pipeline-storybook")
yaml.safe_dump(story, open(sys.argv[2], "w"), sort_keys=False)
PY

if kubectl --context k-int-tooling apply --dry-run=server -f "$CWT" >/tmp/storybook-cwt-apply.out 2>/tmp/storybook-cwt-apply.err; then
  ok "kubectl apply --dry-run=server accepted agents-pipeline-storybook"
else
  bad "kubectl apply --dry-run=server rejected agents-pipeline-storybook"
  cat /tmp/storybook-cwt-apply.err
fi

echo
echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
