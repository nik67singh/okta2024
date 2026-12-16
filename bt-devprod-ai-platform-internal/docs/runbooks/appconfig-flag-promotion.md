# Runbook — AppConfig feature-flag promotion (DPE-448)

Git-reviewed AWS AppConfig feature flags for the internal AI platform. Flag
*content* is owned by the product team in the product repo; DevProd owns the
*promotion pipeline*; SRE owns the *IAM*. Console/CLI is **break-glass only**.

## How a flag change flows

```
PR edits config/feature-flags/<product>/<env>.json  (product repo, e.g. atko-bt/okta-one)
      │  merge to main
      ▼
Sensor  <root>-flag-push        (argo-events; fires on push to the repo's primary branch)
      ▼
appconfig-flag-router           (GitHub Compare API net-diff → which <product>/<env>.json changed)
      ▼  one child per changed (product, env)
appconfig-flag-promotion        fetch file @SHA → validate (fail-closed)
                                → assume per-account operator role
                                → CreateHostedConfigurationVersion
                                → StartDeployment (AppConfig.AllAtOnce — instant)
                                → poll GetDeployment to COMPLETE
                                → commit status + Slack
```

No image build. **All envs promote automatically on merge — no manual approval gate.**
Target env = the **filename** (`dev.json`/`uat.json`/`prod.json`), not the git ref.

## Flag file convention (product repo)

- Path: `config/feature-flags/<product-slug>/<env>.json` — one file per env
  (`dev.json`, `uat.json`, `prod.json`). Override the base path per product via
  `products.yaml` `appconfig.flagPath` (e.g. a sub-product nested under `Studio/`).
- Format: AWS `AWS.AppConfig.FeatureFlags` JSON. Schema (enforced, fail-closed):
  `k8s/charts/agents-platform-workflow-templates/files/appconfig-feature-flags.schema.json`.
- Example `config/feature-flags/okta-one/dev.json`:

```json
{
  "version": "1",
  "flags": { "new_checkout": { "name": "new_checkout" } },
  "values": { "new_checkout": { "enabled": true } }
}
```

Independent per-env state is the point: enable in `dev.json` now, promote to
`prod.json` later in a separate PR. There is **no forced dev→uat→prod order** —
each `<env>.json` maps to its own AppConfig Environment, so you can disable a
flag in `prod.json` while leaving it enabled in `dev.json`/`uat.json`.

### Targeting attributes (must be declared, or AWS rejects the publish)

The read lib (`feature_flags` / `@okta-one/feature-flags`) evaluates optional
targeting attributes on a flag — `allowed_okta_groups`/`allowed_groups`,
`allowed_emails` (string lists), and `rollout_percent` (int 0–100). To use one,
you must **declare it under `flags.<key>.attributes`** and set its value under
`values.<key>`. AWS AppConfig validates the authoring doc against the flag's
declared attributes at `CreateHostedConfigurationVersion` time — a value for an
undeclared attribute makes the **publish fail** (surfaced as a failed workflow),
so it never reaches an environment. Example (`10%` rollout gated to a group):

```json
{
  "version": "1",
  "flags": {
    "new_checkout": {
      "name": "new_checkout",
      "attributes": {
        "allowed_okta_groups": {
          "constraints": { "type": "array", "required": false, "elements": { "type": "string" } }
        },
        "rollout_percent": {
          "constraints": { "type": "number", "required": false }
        }
      }
    }
  },
  "values": {
    "new_checkout": { "enabled": true, "allowed_okta_groups": ["eng"], "rollout_percent": 10 }
  }
}
```

Empty attribute decls (`"rollout_percent": {}`) are **rejected by AWS** at
`CreateHostedConfigurationVersion` (`InvalidConfiguration` /
`constraints.type`). Always set `constraints.type`.

A flag with no attributes is simply global on/off (`{"enabled": true|false}`).

## Changing a flag

1. Open a PR editing the target env file(s). Validation runs on the promotion
   (invalid JSON blocks the deploy — the workflow fails, nothing is published).
2. Merge to `main`. **Every env — dev, uat, and prod — promotes automatically**
   with the `AppConfig.AllAtOnce` strategy; the change is live within seconds (one
   AppConfig-Agent poll cycle). There is **no approval pause.**
   - The **only** human gate is the PR review/merge itself. Because a merge to
     `prod.json` goes live with no further stop, **enforce CODEOWNERS + branch
     protection on `config/feature-flags/**/{uat,prod}.json`** in the product repo
     so a designated approver signs off before prod flag changes merge.
   - To reintroduce a deploy-time hold later, add a `suspend` step gated on env in
     `appconfig-flag-promotion.yaml`; to make uat/prod bake, switch their
     `appconfig.deploymentStrategy` in `values.yaml` to a canary/linear strategy
     (and wire a CloudWatch alarm as an AppConfig Environment Monitor for
     auto-rollback — see the FAQ).

## Rollback

The prior hosted configuration version is retained; roll back by redeploying it.

```bash
# Resolve IDs (operator principal / break-glass):
APP_ID=$(aws appconfig list-applications --region us-west-2 --query "Items[?Name=='okta-one'].Id" --output text)
ENV_ID=$(aws appconfig list-environments --application-id "$APP_ID" --region us-west-2 --query "Items[?Name=='prod'].Id" --output text)
PROFILE_ID=$(aws appconfig list-configuration-profiles --application-id "$APP_ID" --region us-west-2 --query "Items[?Name=='okta-one-flags'].Id" --output text)

# Option A — cancel an in-flight deployment:
aws appconfig stop-deployment --application-id "$APP_ID" --environment-id "$ENV_ID" \
  --deployment-number <N> --region us-west-2

# Option B — redeploy the previous good version:
aws appconfig list-hosted-configuration-versions --application-id "$APP_ID" \
  --configuration-profile-id "$PROFILE_ID" --region us-west-2   # pick prior VersionNumber
aws appconfig start-deployment --application-id "$APP_ID" --environment-id "$ENV_ID" \
  --configuration-profile-id "$PROFILE_ID" --configuration-version <PRIOR> \
  --deployment-strategy-id AppConfig.AllAtOnce --region us-west-2
```

The cleanest rollback is still a **revert PR** (git history stays the source of truth) —
it re-promotes the previous file. Use the CLI above only for emergencies.

## Break-glass (console/CLI)

Direct console/CLI flag edits bypass git review. Allowed only for incident
mitigation; follow up with a PR that reconciles the repo file to the deployed
state so git remains authoritative. Requires human operator IAM (BTI-1770).

## Troubleshooting

- **Router fails "GitHub compare failed … fail-closed"** — the Compare API was
  unavailable; nothing was promoted (deliberate, to avoid an unintended prod
  promotion). Re-run the router workflow or re-push the flag change.
- **`FLAG VALIDATION FAILED`** — the JSON doesn't match the schema; fix the file.
- **`assume-role` / AccessDenied** — the SRE CI-role grant (BTI-1770 addendum) isn't
  in place, or the role name in `values.yaml` `appconfig.operatorRoleArn` doesn't match.
- **Deployment `ROLLED_BACK`** — only possible if a CloudWatch alarm is attached to
  the AppConfig Environment as a Monitor. With the current `AllAtOnce` strategy and no
  Monitors wired, this shouldn't occur; if it does, a Monitor exists — investigate the
  alarm, fix the flag, re-promote.

## FAQ (for flag authors)

- **How fast does a change reach prod?** Near-instant. On merge, the pipeline runs in
  seconds and deploys with `AppConfig.AllAtOnce`; pods pick up the new value within one
  AppConfig-Agent poll cycle (a few seconds). No bake, no approval wait.
- **Do I have to flip dev/uat before prod?** No. Each env is an independent file →
  independent AppConfig Environment. Edit only `prod.json` to change prod; dev/uat are
  untouched.
- **Is there an approval/pause step?** No — all envs auto-promote on merge. The PR
  review (enforce CODEOWNERS on `**/{uat,prod}.json`) is the only gate.
- **Can I get a gradual rollout with automatic rollback?** Not today. `AllAtOnce` is
  instant with no health gating. A gradual rollout needs two things: (1) switch the env's
  `appconfig.deploymentStrategy` to a canary/linear strategy (DevProd, one-line values
  change), **and** (2) attach a CloudWatch alarm as an AppConfig Environment *Monitor*
  (SRE — AppConfig auto-rollback watches CloudWatch alarms only, not Prometheus/Grafana).
  A canary strategy *without* a Monitor only staggers timing; it does not roll back on
  errors. Flags are default-safe and revert in seconds, so `AllAtOnce` is the honest
  default until a specific flag warrants the canary+alarm investment.
