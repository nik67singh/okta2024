---
name: create-mcp-server
description: Scaffold a brand new Python FastAPI + FastMCP server, optionally with Okta auth, then register it in oktaone-mcp-server's cicd/ci.yaml. Use when building a net-new MCP service (vs add-mcp-service which brings existing code). Does not touch deploy/infra — that's a separate bt-devprod-ai-platform-internal change.
allowed-tools: Bash(mkdir *) Bash(cp *) Bash(ls *) Bash(find *) Bash(git *) Read Write Edit
---

Scaffold a new Python FastAPI + FastMCP server from scratch and add it to `~/repo/oktaone-mcp-server`.

This repo owns service source + `cicd/ci.yaml` only — there is no local Helm chart,
Makefile, or GH Actions build workflow here (build is handled by the platform pipeline in
`bt-devprod-ai-platform-internal`, which reads `cicd/ci.yaml`). This skill does NOT create
the ArgoCD Application, Pod Identity Association, or Secrets Manager entry.

## What this skill does

1. Gathers requirements from the user
2. Creates a full service scaffold based on `services/_template/`
3. Wires in Okta Bearer auth (copied from retrieval's auth layer) — **only if the service
   actually needs to resolve caller identity**. Skip entirely for a stateless/rule-based
   tool with no sensitive data; the platform mesh (Istio mTLS + `additionalAllowedNamespaces`)
   already restricts which namespaces can call the service at all.
4. Writes tool stubs based on the user's description
5. Registers the service in `cicd/ci.yaml`

## Step-by-step

### 1. Gather inputs

Ask the user:
- **Service name** (e.g. `kendra`, `extension`, `simpplr`)
- **What tools should this MCP expose?** (plain English — e.g. "search Kendra index, get document by ID")
- **Any external APIs or env vars needed?** (e.g. `KENDRA_INDEX_ID`, `AWS_REGION`)
- **ECR repo name** (default: `udp-rag/<name>`)
- **Does it need to resolve caller identity / gate access per-user?** (yes/no — no for a
  stateless or rule-based tool)

### 2. Scaffold from template

```bash
REPO=~/repo/oktaone-mcp-server
SERVICE=<name>

cp -r $REPO/services/_template $REPO/services/$SERVICE
find $REPO/services/$SERVICE -type f | xargs sed -i '' "s/__SERVICE__/$SERVICE/g"
```

### 3. Wire in Okta auth (only if the service needs caller identity)

Copy auth helpers from retrieval (they are standalone, no retrieval-specific imports):
```bash
cp $REPO/services/retrieval/src/mcp_server/bearer.py \
   $REPO/services/$SERVICE/src/mcp_server/
cp $REPO/services/retrieval/src/mcp_server/access.py \
   $REPO/services/$SERVICE/src/mcp_server/
cp $REPO/services/retrieval/src/mcp_server/email_resolver.py \
   $REPO/services/$SERVICE/src/mcp_server/
```

Then update `src/mcp_server/server.py` to import and use them:
```python
from .bearer import extract_claims
from .access import enforce_access
```

If the service doesn't need caller identity at all (e.g. a stateless rule-based tool),
skip this step entirely — don't wire in auth machinery it will never use.

### 4. Write tool stubs

Edit `services/<name>/src/mcp_server/server.py` to replace the example `hello` tool with real stubs based on the user's description. Each tool should:
- Extract user identity via `_user_id(ctx)`
- Have a clear docstring (this becomes the tool description in LiteLLM)
- Return typed output

Example pattern for a search tool:
```python
@mcp.tool()
async def search(query: str, ctx: Context) -> list[dict]:
    """Search <service> for documents matching the query."""
    user = _user_id(ctx)
    # TODO: implement
    return []
```

### 5. Update .env.example

Add the service-specific env vars the user mentioned.

### 6. Register in cicd/ci.yaml

Add an entry:
```yaml
  - name: <name>
    path: services/<name>
    type: service
    ecr: udp-rag/<ecr-repo-name>
```

### 7. Update README services table

Add a row, status `pending` until the platform-repo Application is added and uncommented.

## After completion

Tell the user:
- Files created and what to fill in next
- Which tool stubs need real implementation
- That deploy still needs a separate PR in `bt-devprod-ai-platform-internal` following
  `docs/playbooks/udp-rag-new-service-onboarding.md` (Path B) — this skill does not do that
- LiteLLM config entry to add once the service is live
