# Runbook: AppConfig flag deploy & rollback (normal lifecycle)

**Status:** Active
**Applies to:** Internal only (AWS AppConfig feature flags; external platform has no AppConfig plane)
**Owner / Triage:** shared
**Severity:** P1
**Updated:** 2026-07-21
**Related code:** `products.yaml` (`appconfig.*`) · `docs/sre-asks/okta-one-appconfig-operator-iam.md` (operator IAM + App/Env/Profile IDs) · okta-one repo `config/feature-flags/` (git-reviewed path, DPE-448)
**Related PRs:** —

<!--
This is the DPE-450 normal-ops runbook: how to define, deploy, and roll back a
feature flag through AppConfig on the routine (non-incident) path. For the
emergency "kill it now" path see RB-32 (break-glass). For the plain-language
explainer of the resource model see docs/tickets/okta-one-appconfig-how-it-works.md.
-->

---

## Ownership & triage banner

> **Who does this:** the **operator** flipping the flag — an **AI product dev** or **DevProd** principal with AppConfig **write** IAM (console/CLI). Reading flags is the pods' job (workload IAM); *changing* them is a human/CI action (operator IAM). See the workload-vs-operator split in [`okta-one-appconfig-how-it-works.md`](../../tickets/okta-one-appconfig-how-it-works.md).
> **Triage rule:** routine flag change (feature gate on/off, tuning value) → follow this runbook. Flag change during a **live incident** that can't wait for a normal deploy → **RB-32 (break-glass)**. Bad state that came from a *code deploy* (not a flag) → this is the wrong runbook (see RB-07 / RB-19 for Rollouts).

---

## When to use this

Routine, non-emergency flag work:

- Turn a feature gate on/off, or change a tuning value, **without a code rebuild/redeploy**.
- Promote a flag change dev → uat → prod.
- Roll a flag change back after a bake window shows it's bad (non-incident).

> The **default** long-term path is a git-reviewed PR to the flag JSON that a CI workflow promotes (DPE-448, optional/future). Until that lands, operators make the two AWS API calls below directly. Either way the mechanics are identical — CI is just an automated caller.

---

## Key mental model

Per **product slug** there is one AppConfig **Application** (`okta-one`, `okta-one-studio`, `udp-rag`), each with `dev`/`uat`/`prod` **Environments** and a Feature-Flags **Configuration Profile** (`<slug>-flags`) holding immutable **hosted versions**. Pods never read git — they read whatever version was last **deployed to their Environment**, served by the AppConfig Agent sidecar on `localhost:2772`.

Changing a flag is always two API calls:

```
1. CreateHostedConfigurationVersion   → upload new flag JSON to the profile (defines it; changes nothing live)
2. StartDeployment                    → roll that version out to ONE Environment (dev|uat|prod)
```

**Flag definition ≠ flag deployment.** Creating (or console-editing) a version does nothing until you `StartDeployment` it. Full explainer: [`okta-one-appconfig-how-it-works.md`](../../tickets/okta-one-appconfig-how-it-works.md).

---

## Flag JSON schema + naming

The profile document is Feature-Flags-type JSON — a `flags` map (definitions) and a `values` map (per-flag state):

```json
{
  "version": "1",
  "flags":  { "new_checkout_flow": { "name": "new_checkout_flow" } },
  "values": { "new_checkout_flow": { "enabled": true } }
}
```

Conventions:

- **Flag key:** `snake_case`, behavior-named (`new_checkout_flow`, not `flag1`). Same key across envs.
- **Default-safe:** design so the **disabled** state is the safe one. The shared client returns the caller default when a flag is missing/unreachable, so "off" == "safe" makes disable a no-drama kill switch.
- **No secrets.** AppConfig is for non-secret toggles/tuning only. Secrets stay in Secrets Manager via ExternalSecrets.
- **Attributes** (optional): typed constraints/variants may be added under `flags.<key>` per the AWS feature-flag schema; keep them minimal and documented in the product's flag catalog.

---

## Operator access (who can deploy)

Flag writes require **operator IAM** (`CreateHostedConfigurationVersion`, `StartDeployment`, `StopDeployment`, `Get/List*`) — a human via SSO/console or a scoped CI role, **never** a workload pod role. Accounts / region:

| Env | AWS profile | Account | Region |
|-----|-------------|---------|--------|
| dev / uat | `okta-bt-bt-sre-platform-dev` | `814562774165` | `us-west-2` |
| prod | `okta-bt-bt-sre-platform-prod` | `334360387253` | `us-west-2` |

App/Env/Profile IDs per product+env live in [`docs/sre-asks/okta-one-appconfig-operator-iam.md`](../../sre-asks/okta-one-appconfig-operator-iam.md) (or resolve at runtime with the `list-*` commands below). Console path: **AWS Console → AppConfig → Applications → `<slug>` → Environments / Configuration profiles** (same account/region as above).

```bash
# resolve IDs (example: okta-one-studio, dev/uat account)
export AWS_PROFILE=okta-bt-bt-sre-platform-dev   # prod → okta-bt-bt-sre-platform-prod
aws appconfig list-applications --region us-west-2 \
  --query "Items[?Name=='okta-one-studio'].[Id,Name]" --output text                  # → <APP_ID>
aws appconfig list-environments --application-id <APP_ID> --region us-west-2 \
  --query "Items[].[Id,Name]" --output text                                          # → <ENV_ID> per env
aws appconfig list-configuration-profiles --application-id <APP_ID> --region us-west-2 \
  --query "Items[?Name=='okta-one-studio-flags'].[Id,Name]" --output text            # → <PROFILE_ID>
```

---

## Deploy a flag change (normal path)

Least-privilege reminder: run these under an **operator** principal, per-env account above. Prefer the **console feature-flags editor** for step 1 (it validates the schema); the CLI equivalents are shown for automation.

### 1. Publish a new hosted version (define the change)

```bash
export AWS_PROFILE=okta-bt-bt-sre-platform-dev
aws appconfig create-hosted-configuration-version \
  --application-id <APP_ID> --configuration-profile-id <PROFILE_ID> \
  --content '{"version":"1","flags":{"new_checkout_flow":{"name":"new_checkout_flow"}},"values":{"new_checkout_flow":{"enabled":true}}}' \
  --content-type application/json --region us-west-2 \
  --query VersionNumber --output text        # → <NEW_VERSION>
```

Nothing is live yet — this only stored a new immutable version.

### 2. Deploy the version to one Environment (make it live)

Deploy **dev first**, validate, then promote uat → prod. Deployment **strategy** governs bake time + rollout %; pick per env:

| Env | Strategy | Why |
|-----|----------|-----|
| dev | `AppConfig.AllAtOnce` (0-min bake) | fast iteration; low blast radius |
| uat | linear/canary **with bake** (e.g. `AppConfig.Linear50PercentEvery30Seconds` or a custom bake strategy) | catch regressions before prod |
| prod | canary/linear **with bake + CloudWatch-alarm auto-rollback** | if the flag deploy correlates with an alarm firing, AppConfig auto-rolls-back with no human |

```bash
aws appconfig start-deployment \
  --application-id <APP_ID> --environment-id <ENV_ID> --configuration-profile-id <PROFILE_ID> \
  --configuration-version <NEW_VERSION> \
  --deployment-strategy-id <STRATEGY_ID> --region us-west-2 \
  --query DeploymentNumber --output text     # → <N>
```

Within one agent poll cycle (seconds, bounded by the agent interval + the client's ~5s cache TTL) every pod's sidecar serves the new value and behavior changes **live** — no restart.

### 3. Promote across envs

Repeat step 2 against the next Environment's `<ENV_ID>` (switch `AWS_PROFILE` to the prod account for prod). The **same hosted version** can be deployed to each env — no need to re-create it, unless env-specific flag values differ (then publish a distinct version per env).

---

## Roll a flag change back (normal path)

> **In a live incident, do not read this — use RB-32 (break-glass).** This is the calm, post-bake rollback.

**In-flight deploy (bake window not finished)** — cancel it; AppConfig reverts to the previously-deployed version automatically:

```bash
aws appconfig stop-deployment \
  --application-id <APP_ID> --environment-id <ENV_ID> \
  --deployment-number <N> --region us-west-2
```

**Already fully deployed** — redeploy the prior good version (no new JSON needed):

```bash
aws appconfig list-hosted-configuration-versions \
  --application-id <APP_ID> --configuration-profile-id <PROFILE_ID> --region us-west-2   # find <GOOD_VERSION>

aws appconfig start-deployment \
  --application-id <APP_ID> --environment-id <ENV_ID> --configuration-profile-id <PROFILE_ID> \
  --configuration-version <GOOD_VERSION> \
  --deployment-strategy-id AppConfig.AllAtOnce --region us-west-2      # AllAtOnce = fastest revert
```

---

## AppConfig feature-disable vs emergency hard-stop

Know which tool the situation needs — they are not interchangeable (full detail: parent plan [§7](../../tickets/okta-one-appconfig-feature-flags.md)):

| | **AppConfig feature disable** (this runbook + RB-32) | **Emergency hard-stop** |
|---|---|---|
| Mechanism | Set flag `enabled:false` → `StartDeployment` | Argo Rollout abort/rollback (RB-07/RB-19), scale-to-zero, Istio/ALB routing, WAF, API Gateway |
| Speed | Seconds–one poll interval (cached/polled) | Immediate at the traffic/pod layer |
| Use when | A **feature behind a flag** is misbehaving | The **service/deploy itself** is bad, or you need a must-happen-now cutoff |
| Not for | Time-critical must-happen-now shutdowns (propagation is cached) | Routine feature toggling |

**AppConfig is not an instant kill switch** — propagation is bounded by the agent poll interval. Great for feature gates and graceful fallback; wrong tool for a hard, immediate shutdown.

---

## Frontend (Next.js) pattern

Evaluate flags **server-side only** — in Route Handlers / Server Components or a BFF endpoint. **Never** expose AppConfig config or the `localhost:2772` values to the browser via `NEXT_PUBLIC_*` (those are baked into the client bundle at build time and are public). The sidecar + client read happen in the server runtime; only the resulting rendered behavior reaches the client.

---

## Structured logging on flag-fetch failure (guidance for AI dev)

The shared client (`feature_flags` / `@okta-one/feature-flags`, DPE-440) never raises — it returns the caller default on any failure. So a flag fetch problem is **silent** unless the app logs it. Recommendation for product code: emit one structured log line on fallback so operators can see degraded flag resolution, e.g.

```json
{"event":"flag_fetch_fallback","flag":"new_checkout_flow","reason":"agent_unreachable","default_used":false}
```

This turns "the sidecar was down and everything silently used defaults" into a searchable signal (Loki) without changing behavior.

---

## Verification

- `aws appconfig get-deployment --application-id <APP_ID> --environment-id <ENV_ID> --deployment-number <N>` → `State: COMPLETE` (not `ROLLED_BACK`).
- App behavior reflects the intended flag state within one poll interval — confirm via the affected service's logs/metrics, not by re-reading the console.
- For promotions: each Environment shows the intended version as its latest completed deployment.
- No `NEXT_PUBLIC_*` flag values in the frontend bundle (grep the build if unsure).

---

## Escalation / handoff

- Page: the product's on-call for behavior questions; **SRE** if operator IAM is missing/denies the call (IAM gap, not a flag problem — see the operator-IAM ask), or if a CloudWatch-alarm auto-rollback fires unexpectedly.
- Attach: application-id / environment-id / configuration-profile-id, the version deployed, and the deployment-number.

---

## References

- Internal: [`okta-one-appconfig-how-it-works.md`](../../tickets/okta-one-appconfig-how-it-works.md) (explainer) · [`okta-one-appconfig-feature-flags.md`](../../tickets/okta-one-appconfig-feature-flags.md) (plan, §7 hard-stop) · `docs/sre-asks/okta-one-appconfig-operator-iam.md` (operator IAM + IDs) · `products.yaml` (`appconfig.*`)
- AWS: [Deploying a configuration](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-deploying.html) · [Deployment strategies](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-creating-deployment-strategy.html) · [AppConfig Agent](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-integration-containers-agent.html)
- Related tickets: DPE-450 (this runbook), DPE-440 (client), DPE-446/447/461 (threading/sidecar/pilot), DPE-448 (optional git-promotion CI)
- Related runbooks: **RB-32** (AppConfig break-glass / emergency flip) · [`../platform-parameters.md`](../platform-parameters.md)
