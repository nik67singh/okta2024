#!/usr/bin/env bash
# I-000278: PR ServiceAccount exists and is bound only to workflow self/submit.
# Does not retarget PR sensors (that waits on the SRE PIA).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RBAC="${ROOT}/k8s/base/argo-workflows/rbac-ci.yaml"
PLUGIN_RBAC="${ROOT}/k8s/base/appset-plugin/rbac.yaml"
SENSOR_VALUES="${ROOT}/k8s/charts/agents-platform-sensor/values.yaml"
SENSOR_PR="${ROOT}/k8s/charts/agents-platform-sensor/templates/sensor-pr.yaml"
PR_CWT="${ROOT}/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml"
PR_ROUTER="${ROOT}/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr-router.yaml"

pass=0
fail=0

assert() {
  local desc="$1"
  shift
  if "$@"; then
    echo "PASS: $desc"
    pass=$((pass + 1))
  else
    echo "FAIL: $desc"
    fail=$((fail + 1))
  fi
}

echo "== kustomize =="
KUST=$(kubectl kustomize "${ROOT}/k8s/base/argo-workflows")
assert "kustomize emits ServiceAccount/argo-workflows-pr-sa" \
  grep -Fq "name: argo-workflows-pr-sa" <<<"$KUST"

echo "$KUST" | python3 -c '
import sys, yaml
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
sa = [d for d in docs if d.get("kind") == "ServiceAccount" and d["metadata"]["name"] == "argo-workflows-pr-sa"]
assert len(sa) == 1, sa
assert sa[0]["metadata"]["namespace"] == "argo-workflows"
print("PASS: SA namespace is argo-workflows")
'
pass=$((pass + 1))

echo "== RBAC allow (self / submit) =="
for binding in argo-workflows-ci-self argo-workflows-ci-submit; do
  python3 - "$RBAC" "$binding" <<'PY'
import sys, yaml
want = sys.argv[2]
found = False
for d in yaml.safe_load_all(open(sys.argv[1])):
    if not d or d.get("kind") != "RoleBinding":
        continue
    if d["metadata"]["name"] != want or d["metadata"]["namespace"] != "argo-workflows":
        continue
    names = {s["name"] for s in d.get("subjects", [])}
    assert "argo-workflows-sa" in names, names
    assert "argo-workflows-pr-sa" in names, names
    found = True
assert found, want
print("ok")
PY
  assert "RoleBinding/${binding} includes pr-sa and cd-sa" true
done

echo "== RBAC deny (Argo CD + ci-refs) =="
assert "pr-sa is not in argocd-* RoleBindings" \
  python3 - "$RBAC" <<'PY'
import sys, yaml
for d in yaml.safe_load_all(open(sys.argv[1])):
    if not d or d.get("kind") != "RoleBinding":
        continue
    ns = d["metadata"].get("namespace", "")
    if not ns.startswith("argocd"):
        continue
    names = {s["name"] for s in d.get("subjects", [])}
    if "argo-workflows-pr-sa" in names:
        raise SystemExit("pr-sa bound in " + ns)
PY

assert "pr-sa is not on products-ci-refs patch" \
  python3 - "$PLUGIN_RBAC" <<'PY'
import sys, yaml
for d in yaml.safe_load_all(open(sys.argv[1])):
    if not d or d.get("kind") != "RoleBinding":
        continue
    names = {s["name"] for s in d.get("subjects", [])}
    if "argo-workflows-pr-sa" in names:
        raise SystemExit("pr-sa on appset-plugin rbac")
PY

echo "== PR pipeline still uses CD SA until PIA =="
assert "sensor values workflowServiceAccount is still argo-workflows-sa" \
  grep -Fq "workflowServiceAccount: argo-workflows-sa" "$SENSOR_VALUES"
assert "sensor-pr still templates workflowServiceAccount" \
  grep -Fq "serviceAccountName: {{ $.Values.workflowServiceAccount }}" "$SENSOR_PR"
assert "agents-pipeline-pr CWT still argo-workflows-sa" \
  grep -Fq "serviceAccountName: argo-workflows-sa" "$PR_CWT"
assert "agents-pipeline-pr-router CWT still argo-workflows-sa" \
  grep -Fq "serviceAccountName: argo-workflows-sa" "$PR_ROUTER"
assert "prServiceAccount is declared for the later flip" \
  grep -Fq "prServiceAccount: argo-workflows-pr-sa" "$SENSOR_VALUES"

echo
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
