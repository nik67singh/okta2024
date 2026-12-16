# Runbook: Emergency feature-flag change (break-glass, outside the GitOps path)

**Status:** Active
**Applies to:** Internal only (AWS AppConfig feature flags; external platform has no AppConfig plane)
**Owner / Triage:** shared
**Severity:** P1
**Updated:** 2026-07-16
**Related code:** `products.yaml` (`appconfig.*`) · okta-one repo `config/feature-flags/` (git-reviewed path, DPE-448) · `docs/sre-asks/okta-one-appconfig-operator-iam.md`
**Related PRs:** —

<!--
Break-glass is deliberately NOT part of the current feature-flag build scope
(DPE-446/447/461). This runbook documents the emergency procedure + the drift
it creates, so the on-call path exists before flags go GA. The eventual home
for the full flag lifecycle/runbook set is DPE-450; this is the break-glass
slice. Publish to Confluence alongside the other runbooks when ready.
-->

---

## Ownership & triage banner

> **Who fixes this:** whoever is on the incident. The **flip itself** is done by an operator with AppConfig write IAM (console/CLI) — normally an **AI product dev** or **SRE break-glass** principal. The **git reconciliation afterward** is **DevProd** (make the repo match reality so the pipeline doesn't clobber the emergency change).
> **Triage rule:** flag change causing a live incident → **flip now** via console/CLI (below), don't wait on a PR. Once stable → **DevProd** opens the reconciling PR. If the bad state came from a *deploy* (not a flag), this is the wrong runbook.

---

## Symptom / when to use this

Use this **only** when a feature flag must change **faster than the normal git-reviewed path** (PR → merge/tag → promotion workflow) can deliver — i.e. an active incident where a flag is implicated:

- A newly-enabled flag is causing errors/latency in **uat or prod** and must be killed **now**.
- A flag needs flipping but the GitOps promotion pipeline (DPE-448) is unavailable, mid-outage, or too slow for the incident.
- You need to disable behavior while a proper fix + PR is prepared.

This is **not** for routine flag changes. The default path is always a PR to the flag JSON in the okta-one repo → pipeline promotes (main→dev, `-rc`→uat, release tag→prod). Reach for break-glass only when that latency is unacceptable.

---

## Key mental model (why break-glass is cheap here)

Pods do **not** read git or the pipeline. They read **whatever config version was last deployed to the AppConfig Environment**, served locally by the AppConfig Agent sidecar on `localhost:2772`. Changing a flag is just two AWS API calls against the Environment:

```
1. CreateHostedConfigurationVersion   → publish new flag JSON to the profile
2. StartDeployment                    → deploy that version to the Environment (dev|uat|prod)
```

The GitOps pipeline is **one way** to make those two calls. A human with AppConfig write IAM can make them **directly**, bypassing git entirely. Pods pick up the change on the agent's next poll (seconds — bounded by the agent poll interval + our client's ~5s cache TTL). **The cost is drift:** git and AppConfig now disagree until someone reconciles (see below).

---

## The break-glass procedure

Least-disruptive first. All commands run under an operator principal with AppConfig **write** IAM (SSO/console or a scoped `AppConfigOperator`/break-glass role — see `docs/sre-asks/okta-one-appconfig-operator-iam.md`). AWS accounts: dev/uat `814562774165`, prod `334360387253`, region `us-west-2`. App/Env/Profile IDs per product+env are in that same doc (or resolve via `list-*`).

### Option A — Cancel an in-flight bad deployment (Owner: incident operator)

If the bad flag change is **still deploying** (bake window not finished), the fastest revert is to stop it — AppConfig rolls back to the previously-deployed version automatically:

```bash
AWS_PROFILE=okta-bt-bt-sre-platform-prod aws appconfig stop-deployment \
  --application-id <APP_ID> --environment-id <ENV_ID> \
  --deployment-number <N> --region us-west-2
```

### Option B — Redeploy the last-known-good version (Owner: incident operator)

If the bad version already finished deploying, redeploy the **prior** hosted config version (no new JSON needed — the good one already exists):

```bash
# find the previous good version number
AWS_PROFILE=okta-bt-bt-sre-platform-prod aws appconfig list-hosted-configuration-versions \
  --application-id <APP_ID> --configuration-profile-id <PROFILE_ID> --region us-west-2

# deploy it immediately (AllAtOnce = no bake, fastest kill)
AWS_PROFILE=okta-bt-bt-sre-platform-prod aws appconfig start-deployment \
  --application-id <APP_ID> --environment-id <ENV_ID> --configuration-profile-id <PROFILE_ID> \
  --configuration-version <GOOD_VERSION> \
  --deployment-strategy-id AppConfig.AllAtOnce --region us-west-2
```

### Option C — Publish a new emergency version (Owner: incident operator)

When no prior version is safe (e.g. you must set `enabled:false` on a flag that shipped enabled), publish a fresh version, then deploy it. Prefer editing in the **AWS AppConfig console** (feature-flags UI validates the schema for you); the CLI equivalent:

```bash
AWS_PROFILE=okta-bt-bt-sre-platform-prod aws appconfig create-hosted-configuration-version \
  --application-id <APP_ID> --configuration-profile-id <PROFILE_ID> \
  --content '{"version":"1","flags":{"<flag>":{"name":"<flag>"}},"values":{"<flag>":{"enabled":false}}}' \
  --content-type application/json --region us-west-2 --query VersionNumber --output text
# then StartDeployment (as in Option B) with AppConfig.AllAtOnce
```

> **Kill-switch tip:** because the client returns the caller-supplied **default** when a flag is missing/unreachable, *deleting* a flag (or setting it disabled) reverts pods to their safe code default. Design flags so the default state is the safe one — then break-glass is "disable the flag," nothing more.

---

## Reconciliation — clear the drift (Owner: DevProd)

After the incident is stable, git still says the old thing while AppConfig serves the emergency value. **This must be reconciled** or the next pipeline promotion will silently overwrite the break-glass change.

1. Open a PR against the okta-one repo flag JSON (`config/feature-flags/<env>...`, DPE-448) making it match what was deployed by hand.
2. Merge/promote through the normal path so git and AppConfig re-converge.
3. Note the incident + manual version number in the PR for the audit trail.

> **Pipeline design note (DPE-448):** the promotion workflow fires **on push only — never on a cron/schedule** — so it cannot auto-clobber a break-glass change on its own; it re-asserts git state only when someone next pushes. Optionally it can *compare* deployed-version vs git and Slack-alert on mismatch rather than overwrite. Do **not** add a reconcile loop that fights a live manual change.

---

## Prevention — reduce how often you need this

- **Deployment strategy with bake time + CloudWatch-alarm auto-rollback.** Deploy uat/prod flags with a canary/linear strategy tied to an alarm; if the flag deploy correlates with the alarm firing, AppConfig **auto-rolls-back** with no human. This kills most "bad flag" cases before anyone reaches for the glass. (dev can stay `AllAtOnce`.)
- **Fail-safe client defaults.** The shared flag client (`feature_flags` / `@okta-one/feature-flags`) never raises and returns the caller default on any failure — so an unreachable/absent flag degrades to safe behavior automatically.
- **Scoped, audited break-glass IAM.** Keep the emergency console/CLI path behind a small, per-product, CloudTrail-audited operator/break-glass role (the "break-glass / SRE" row in the operator-IAM ask) — it coexists with GitOps: normal path is PR, emergency path is the assumed role.

---

## Verification

- `aws appconfig get-deployment --application-id <APP_ID> --environment-id <ENV_ID> --deployment-number <N>` → `State: COMPLETE` (not `ROLLED_BACK`).
- App behavior reflects the intended flag state within one agent poll interval (seconds). Confirm via the affected service's logs/metrics, not by re-reading the console.
- Error/latency signal that triggered the incident returns to baseline.
- Drift closed: the okta-one flag JSON PR is merged and the deployed AppConfig version matches git.

---

## Escalation / handoff

- Page: incident owner for the affected product; **SRE** if the operator/break-glass IAM itself is missing or denies the call (that's an IAM gap, not a flag problem).
- Attach: application-id / environment-id / deployment-number, the version deployed by hand, and the reconciling PR link.

---

## References

- Internal: `bt-devprod-ai-platform-internal/products.yaml` (`appconfig.*`) · `docs/sre-asks/okta-one-appconfig-operator-iam.md` (operator + break-glass IAM, App/Env/Profile IDs) · `docs/tickets/okta-one-appconfig-devprod-flag-promotion-ci.md` (DPE-448 GitOps path)
- Product: okta-one repo `config/feature-flags/` (flag JSON, DPE-448)
- AWS: [AppConfig deployment strategies](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-creating-deployment-strategy.html) · [Rolling back](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-deploying.html)
- Related tickets: DPE-448 (promotion CI), DPE-450 (full AppConfig runbook set — this is the break-glass slice), DPE-461 (studio pilot enablement)
- Related runbooks: [`../platform-parameters.md`](../platform-parameters.md)
