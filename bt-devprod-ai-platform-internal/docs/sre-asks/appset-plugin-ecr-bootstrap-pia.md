# SRE ask: cross-account ECR read for appset-plugin bootstrap

**Tracking:** BTI-1545 (SRE umbrella) → BTI-1790 (**closed** — delivered items 1 and 2 only)  
**Status:** PARTIALLY DELIVERED — item 3 below is outstanding and is the one that actually unblocks the feature  
**Severity:** Blocker for self-healing ApplicationSet bootstrap — without ECR read, brand-new Applications fall back to empty `image.tag` when `versions.yaml` has no override pin, and the `ai-agent` chart hard-fails the render (`image.tag must be set`).

## Delivery status

| # | Half of the grant | Owner | State |
|---|---|---|---|
| 1 | IAM role `ai-platform-internal-appset-plugin-tooling` + inline ECR policy | SRE, tooling `414348678967` | **Done** — created 2026-08-14, matches this doc verbatim |
| 2 | Pod Identity Association `appset-plugin/appset-plugin` → that role | SRE, tooling cluster | **Done** — `a-fbzsqem9fkvf3c7np` |
| 3 | Workload-account ECR **repository policies** granting that role `ecr:DescribeImages` | SRE, `bt-sre-platform-pipeline` | **MISSING** |

Why BTI-1790 closed with the feature still broken: item 3 appeared in the original
version of this doc only as a trailing "Cross-account note" under item 1, not as a
numbered action item, so it was never tracked. It has been promoted to item 3 below.
This is not an SRE miss — the ask under-specified it.

Cross-account ECR requires the **resource** policy as well as the identity policy.
Item 1 alone means `describe_images` returns `AccessDenied`, the plugin falls back to
an empty tag exactly as it does with the flag off, and the failure surfaces as an
apparent plugin bug rather than an IAM gap. So do **not** flip
`ECR_BOOTSTRAP_ENABLED` in `k8s/base/appset-plugin/deployment.yaml` until item 3
lands — verify with the check in the Verification section first.

Confirmed missing as of 2026-09-01: `okta-one/{agent,api,frontend,migrations}` in
`814562774165` have zero references to the appset-plugin role, and
`ecr:DescribeImages` is granted to no cross-account principal at all —
`ai-platform-internal-image-updater-tooling` holds only
`GetDownloadUrlForLayer` / `BatchGetImage` / `BatchCheckLayerAvailability`.

**External precedent:** Same cross-account ECR read pattern as `ai-platform-internal-image-updater-tooling` (`docs/sre-asks/image-updater-pia.md`).

## Background

The appset-plugin seeds `image.tag` on brand-new ApplicationSet-generated Argo CD Applications so helm template succeeds before Image Updater's first write. Static `versions.yaml` pins decay over time; the plugin now queries ECR for the newest tag matching Image Updater's `allowTags` regex when no pin is set.

Without ECR credentials the plugin logs warnings and emits an empty bootstrap tag — recreating the studio outage chicken-and-egg.

## Action requested

### 1. Create IAM role `ai-platform-internal-appset-plugin-tooling` in tooling account (`414348678967`)

Inline policy — cross-account ECR read (identical actions/resource ARNs to image-updater):

```json
{
  "Statement": [
    {
      "Sid": "ECRAuth",
      "Effect": "Allow",
      "Action": ["ecr:GetAuthorizationToken"],
      "Resource": "*"
    },
    {
      "Sid": "ECRReadWorkloadRepos",
      "Effect": "Allow",
      "Action": [
        "ecr:DescribeImages",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:ListImages"
      ],
      "Resource": [
        "arn:aws:ecr:us-west-2:814562774165:repository/*",
        "arn:aws:ecr:us-west-2:334360387253:repository/*"
      ]
    }
  ]
}
```

**Status: done** (2026-08-14). The identity policy alone is not sufficient — see item 3.

### 2. Create Pod Identity Association on tooling cluster

| Cluster | Namespace | Service Account | Role ARN |
|---------|-----------|-----------------|----------|
| `platform-pipeline-eks-cluster-tooling` | `appset-plugin` | `appset-plugin` | `arn:aws:iam::414348678967:role/ai-platform-internal-appset-plugin-tooling` |

Manifest: `k8s/base/appset-plugin/serviceaccount.yaml` + deployment `serviceAccountName: appset-plugin`.

**Status: done** — association `a-fbzsqem9fkvf3c7np`.

### 3. Add the tooling role to workload-account ECR repository policies — **OUTSTANDING**

Repo: `atko-bt/bt-sre-platform-pipeline`. This is the half that is missing, and
without it items 1 and 2 have no effect.

The plugin calls `describe_images` (paginated, `appset-plugin/main.py`
`_fetch_ecr_newest_tag_sync`). Cross-account ECR authorization is evaluated against
**both** the caller's identity policy and the repository's resource policy, so this
statement must be added to the repository policy of every product image repo in the
nonprod (`814562774165`) and prod (`334360387253`) workload accounts:

```json
{
  "Sid": "AllowAppsetPluginDescribeImages",
  "Effect": "Allow",
  "Principal": {
    "AWS": "arn:aws:iam::414348678967:role/ai-platform-internal-appset-plugin-tooling"
  },
  "Action": ["ecr:DescribeImages", "ecr:ListImages"]
}
```

Repos needing it today (fan out over `products.yaml`, not this list, if scripted):

| Account | Repositories |
|---|---|
| `814562774165` (dev + uat) | `okta-one/{api,agent,frontend,migrations}`, `okta-one-studio/{api,web}`, `okta-one/*` for any new service |
| `334360387253` (prod) | same set |

Note this is a *narrower* grant than image-updater's: `DescribeImages` + `ListImages`
only, no layer pulls — the plugin reads tag metadata and never fetches an image.

## Verification (DevProd, after SRE applies)

```bash
# 0. PRECONDITION — item 3 actually landed. Run this BEFORE flipping the flag;
#    if the role does not appear here, enabling ECR bootstrap will silently
#    no-op with AccessDenied.
for repo in okta-one/api okta-one/agent okta-one/frontend okta-one/migrations; do
  echo "--- $repo"
  aws ecr get-repository-policy --repository-name "$repo" \
    --region us-west-2 --profile DeveloperReadOnly-814562774165 \
    --query policyText --output text 2>/dev/null \
    | python3 -c 'import json,sys; p=json.load(sys.stdin); [print(s.get("Sid"), s.get("Action"), s.get("Principal")) for s in p["Statement"]]' \
    || echo "NO REPOSITORY POLICY SET"
done
# expect: a statement naming ai-platform-internal-appset-plugin-tooling with
#         ecr:DescribeImages on every repo

# Restart plugin after PIA is live
kubectl --context k-int-tooling -n appset-plugin rollout restart deployment/appset-plugin

# Plugin logs should show ECR bootstrap lookups on next AppSet reconcile
kubectl --context k-int-tooling -n appset-plugin logs -l app=appset-plugin --tail=50 | grep -i 'ECR bootstrap'

# Optional: integration test against live ECR (requires AWS creds)
python3 scripts/test-image-tag-bootstrap.py
```

Expected log line after fix:

```
ECR bootstrap tag for 814562774165/okta-one-studio/api (env='dev', chart='ai-agent'): 'ac151a68...'
```

## DevProd follow-up (after SRE applies)

1. Build + push appset-plugin image (`make build-appset-plugin`)
2. Restart deployment
3. Sync `manages-{dev,uat,prod}` ApplicationSets (existing apps safe — `ignoreApplicationDifferences`)
