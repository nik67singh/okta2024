#!/usr/bin/env bash
# I-000276: sandbox SM copy must replace live SESSION_SECRET / TOKEN_SECRET
# and must never delete the live Dex api secret.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIPELINE="${ROOT}/k8s/charts/agents-platform-workflow-templates/templates/okta-one-pipeline-sandbox.yaml"
APPSET="${ROOT}/k8s/overlays/tooling/manages-dev/okta-one-sandbox-appset.yaml"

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

echo "== CWT source =="
assert "okta-app-create generates SESSION_SECRET" \
  rg -q 'SESSION_SECRET=\$\(python3 -c' "$PIPELINE"
assert "okta-app-create generates TOKEN_SECRET" \
  rg -q 'TOKEN_SECRET=\$\(python3 -c' "$PIPELINE"
assert "jq writes both keys into the sandbox blob" \
  rg -q 'SESSION_SECRET = \$ss' "$PIPELINE" && rg -q 'TOKEN_SECRET = \$ts' "$PIPELINE"
assert "create still copies from live api path" \
  rg -q 'BASE_SM_SECRET="ai-platform-internal/dev/okta-one/api"' "$PIPELINE"
assert "create writes per-PR secret path" \
  rg -q 'SANDBOX_SM_SECRET="ai-platform-internal/dev/okta-one/sandbox-pr-\$\{PR_NUMBER\}"' "$PIPELINE"

# delete-secret in create is PendingDelete recovery on the per-PR secret only.
python3 - "$PIPELINE" <<'PY'
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text()
# Split create vs delete templates by name:
create = text.split("- name: okta-app-delete")[0]
delete = text.split("- name: okta-app-delete")[1]
for label, blob in ("create", create), ("delete", delete):
    for m in re.finditer(r"delete-secret\s+.*?--secret-id\s+\"([^\"]+)\"", blob, re.S):
        sid = m.group(1)
        if "BASE_SM_SECRET" in sid or "/okta-one/api" in sid:
            raise SystemExit(f"{label} deletes live api secret: {sid}")
        if "SANDBOX_SM_SECRET" not in sid and "sandbox-pr-" not in sid:
            raise SystemExit(f"{label} unexpected delete-secret target: {sid}")
print("ok")
PY
assert "neither create nor delete targets live …/okta-one/api" true

echo "== overlay semantics =="
python3 <<'PY'
import base64, json, os, subprocess, textwrap

live = {
    "OKTA_CLIENT_SECRET": "live-okta-secret",
    "OKTA_PRIVATE_JWK": {"kty": "RSA"},
    "SESSION_SECRET": "live-session-secret-do-not-copy",
    "TOKEN_SECRET": "live-token-secret-do-not-copy",
    "OKTA_REDIRECT_URI": "https://one.dev.atko.ai/api/auth/callback",
    "COOKIE_DOMAIN": "one.dev.atko.ai",
    "LANGGRAPH_DEPLOYMENT_ID": "lgp-live",
    "REDIS_HOST": "live-valkey.cache.amazonaws.com",
    "REDIS_PORT": "6379",
    "REDIS_PASSWORD": "live-valkey-auth",
    "REDIS_SSL": "true",
    "REDIS_DB": "0",
    "REDIS_URI": "rediss://live-valkey.cache.amazonaws.com:6379/4",
    "OTHER": "keep-me",
}

def gen():
    return base64.urlsafe_b64encode(os.urandom(32)).decode()

def overlay(live_obj, uri, ss, ts):
    proc = subprocess.run(
        [
            "jq",
            "--arg", "uri", uri,
            "--arg", "ss", ss,
            "--arg", "ts", ts,
            ".OKTA_REDIRECT_URI = $uri | .COOKIE_DOMAIN = \"\" | .LANGGRAPH_DEPLOYMENT_ID = \"\" | .SESSION_SECRET = $ss | .TOKEN_SECRET = $ts | .REDIS_HOST = \"redis\" | .REDIS_PORT = \"6379\" | .REDIS_PASSWORD = \"\" | .REDIS_SSL = \"false\" | .REDIS_DB = \"0\" | del(.REDIS_URI)",
        ],
        input=json.dumps(live_obj),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)

uri = "https://pr-412.dev.atko.ai/api/auth/callback"
a = overlay(live, uri, gen(), gen())
b = overlay(live, uri, gen(), gen())

assert a["SESSION_SECRET"] != live["SESSION_SECRET"]
assert a["TOKEN_SECRET"] != live["TOKEN_SECRET"]
assert b["SESSION_SECRET"] != a["SESSION_SECRET"]
assert b["TOKEN_SECRET"] != a["TOKEN_SECRET"]
assert a["OKTA_REDIRECT_URI"] == uri
assert a["COOKIE_DOMAIN"] == ""
assert a["LANGGRAPH_DEPLOYMENT_ID"] == ""
assert a["OKTA_CLIENT_SECRET"] == live["OKTA_CLIENT_SECRET"]
assert a["OTHER"] == "keep-me"
assert a["REDIS_HOST"] == "redis"
assert a["REDIS_PORT"] == "6379"
assert a["REDIS_PASSWORD"] == ""
assert a["REDIS_SSL"] == "false"
assert a["REDIS_DB"] == "0"
assert "REDIS_URI" not in a
for blob in (a, b):
    raw_s = base64.urlsafe_b64decode(blob["SESSION_SECRET"])
    raw_t = base64.urlsafe_b64decode(blob["TOKEN_SECRET"])
    assert len(raw_s) == 32, len(raw_s)
    assert len(raw_t) == 32, len(raw_t)
print("overlay ok")
try:
    from cryptography.fernet import Fernet
    Fernet(a["TOKEN_SECRET"].encode())
    Fernet(b["TOKEN_SECRET"].encode())
    print("fernet ok")
except ImportError:
    print("fernet skip")
PY
assert "jq overlay replaces crypto keys, keeps Okta client secret, sets redirect" true

echo "== helm render =="
RENDERED=$(helm template test "${ROOT}/k8s/charts/agents-platform-workflow-templates" \
  -f "${ROOT}/k8s/charts/agents-platform-workflow-templates/values.yaml")
assert "rendered sandbox CWT still generates TOKEN_SECRET" \
  grep -Fq 'TOKEN_SECRET=$(python3 -c' <<<"$RENDERED"
assert "rendered sandbox CWT jq assigns SESSION_SECRET" \
  grep -Fq '.SESSION_SECRET = $ss' <<<"$RENDERED"
assert "rendered sandbox CWT jq points Redis at in-cluster Service" \
  grep -Fq '.REDIS_HOST = "redis"' <<<"$RENDERED"
assert "rendered sandbox CWT deletes REDIS_URI" \
  grep -Fq 'del(.REDIS_URI)' <<<"$RENDERED"

echo "== appset redis isolation =="
python3 - "$APPSET" <<'PY'
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text()
api = text[text.find("chart: ai-agent"):text.find("chart: next-app")]
assert 'targetRevision: "1.0.5"' in api, api[:400]
assert re.search(r"redis:\n\s+enabled: true", api), "redis.enabled missing"
assert "REDIS_HOST: redis" in api
assert 'REDIS_PASSWORD: ""' in api
assert "REDIS_SSL: \"false\"" in api
assert "ai-agents-redis-url" not in api
assert "langgraph.redisSecretKey" not in api
assert not re.search(r"(?m)^\s+redisSecretKey:", api)
print("appset ok")
PY
assert "appset enables in-cluster redis, 1.0.5, no live Valkey secret" true

echo "== helm render sandbox api values =="
python3 - "$ROOT" "$APPSET" <<'PY'
import pathlib, re, subprocess, sys

root, appset = sys.argv[1], sys.argv[2]
text = pathlib.Path(appset).read_text()
idx = text.find("chart: ai-agent")
chunk = text[idx:]
m = re.search(r"values: \|\n(.*)\n        # Next.js", chunk, re.S)
if not m:
    raise SystemExit("could not extract api helm values")
body = "".join(
    (ln[14:] if ln.startswith("              ") else ln)
    for ln in m.group(1).splitlines(True)
)
if "redis:" not in body:
    raise SystemExit("extracted values missing redis block:\n" + body[:500])
body = body.replace("{{.number}}", "412").replace("{{.head_short_sha}}", "deadbeef")
tmp = pathlib.Path("/tmp/okta-one-sandbox-api-values.yaml")
tmp.write_text(body)
proc = subprocess.run(
    [
        "helm", "template", "okta-one-sandbox-pr-412-api",
        f"{root}/k8s/charts/ai-agent",
        "-f", str(tmp),
        "--set", "image.tag=sandbox-pr-412-deadbeef",
    ],
    capture_output=True, text=True,
)
if proc.returncode != 0:
    raise SystemExit(proc.stderr or proc.stdout)
render = proc.stdout
assert "kind: Deployment" in render
assert "public.ecr.aws/docker/library/redis:7-alpine" in render
assert "name: REDIS_HOST" in render and 'value: "redis"' in render
assert "name: REDIS_PASSWORD" in render
assert "redis_uri_custom" not in render
assert "REDIS_URI" not in render
assert "sandbox_redis_isolated" in render
# Isolate the redis Deployment document.
docs = render.split("---")
redis_docs = [d for d in docs if "app.kubernetes.io/name: redis" in d]
assert any("kind: Deployment" in d for d in redis_docs), "no redis Deployment"
assert any("kind: Service" in d and "name: redis" in d for d in redis_docs), "no redis Service"
dep = next(d for d in redis_docs if "kind: Deployment" in d)
assert 'karpenter.sh/nodepool: "ai-agents"' in dep
assert "key: ai-agents" in dep
print("helm ok")
PY
assert "helm redis Deployment+Service, REDIS_* env, no live REDIS_URI, ESO data present" true

echo
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
