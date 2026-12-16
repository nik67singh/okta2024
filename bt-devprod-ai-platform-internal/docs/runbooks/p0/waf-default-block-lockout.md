# Runbook: WAF default-block lockout

**Status:** Active
**Applies to:** **External only** (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `litellm-infra-external/infra/stacks/litellm/waf.tf`, `lambda-prefix-sync.tf`

---

## Ownership & triage banner

> **Who fixes this:** external ALBs front a WAFv2 ACL in **default-block** mode — all traffic is
> denied unless it matches an explicit allow rule (corp VPN, Okta IPs + `/scim/v2`, custom IP
> allowlist). IP sets for corp VPN / Okta are populated by the `prefix-sync` Lambda.
> **Triage rule:** if a legit source IP/CIDR just needs allowlisting or the Lambda sync is stale →
> **shared** (SRE owns IP-sets/Lambda, DevProd owns `custom_allowed_ip_cidrs`). If a managed rule
> is false-positiving on LLM payloads → **shared** (rule tuning).
>
> **Internal:** N/A — internal ALBs have **no** WAF; access issues there are DNS/VPN/ALB. See RB‑27 (backlog) / ingress guidance.

---

## Symptom

A user (or integration) gets **HTTP 403 from AWS WAF** before reaching the ALB/Istio. It works
on corp VPN but fails off-VPN, or fails for a specific SaaS integration source:

```
403 Forbidden
<RequestId from AWS WAF, not the app>
```

---

## Quick triage

1. **Is it WAF or app?** A WAF block returns 403 with an AWS request id and no app headers; confirm in ALB/WAF logs.
2. **On VPN vs off:** if it works on corp VPN, it's an allowlist gap for the user's source IP.
3. **Which rule:** check WAF sampled requests / logs for the matching rule (managed rule vs default block).

---

## Root-cause classes

1. **Default-block + allow-rule ordering** — `waf.tf` `default_action { block {} }`; allow rules (priority order): Okta IPs + `/scim/v2`, corp VPN + platform hosts, custom IPs, then managed rule groups.
2. **Corp VPN / Okta IP set stale after Lambda failure** — `waf.tf` IP sets seeded with placeholder `0.0.0.0/32` and `lifecycle { ignore_changes = [addresses] }`; populated by `lambda-prefix-sync.tf` (and `okta-ip-ranges.tf`). If the Lambda fails, mass 403 for corp users.
3. **Legit integration IP not in custom allowlist** — `aws_wafv2_ip_set.allowed_ips` ← `var.custom_allowed_ip_cidrs` (Vercel/Tines/Thoth/etc.). Set in `infra/environments/<env>/terraform.tfvars`.
4. **Okta SCIM blocked** — only Okta cell IPs + exact host + `/scim/v2` prefix are allowed (`AllowSCIMEndpoints` rule).
5. **Managed rule false positive on LLM payloads** — `KnownBadInputs` / `SQLi` rules in BLOCK can trip on large prompts/code/JSON.

---

## Diagnosis

### 1. Confirm it's a WAF block and find the rule
Inspect WAF logs / sampled requests for the ALB's Web ACL; identify the terminating rule (default block vs a managed rule) and the client source IP.

### 2. Check the IP sets
```bash
aws --profile okta-bt-genai-external-<env> wafv2 get-ip-set \
  --scope REGIONAL --name <corp-vpn-ip-set> --id <id> --query 'IPSet.Addresses'
```
Still `0.0.0.0/32` or missing the expected ranges ⇒ Lambda sync stale (root cause 2).

### 3. Check the prefix-sync Lambda
Confirm the `prefix-sync` Lambda's last run succeeded (CloudWatch logs/metrics).

---

## Fix options

### Option 1 — Allowlist the source CIDR (Owner: DevProd)
Add the integration's CIDR to `var.custom_allowed_ip_cidrs` in `infra/environments/<env>/terraform.tfvars`; `tofu apply`.

### Option 2 — Repair the prefix-sync Lambda / re-run (Owner: SRE)
Fix and re-invoke the Lambda so corp VPN / Okta IP sets repopulate. (Terraform won't manage addresses due to `ignore_changes`.)

### Option 3 — Tune the managed rule (Owner: shared)
If `KnownBadInputs`/`SQLi` false-positives on legitimate LLM payloads, scope-down or move the rule to count for the affected path (deliberate change — security review).

---

## Verification

- The previously-403 request now reaches the app (200/expected) from the intended source.
- WAF IP sets contain the expected corp VPN / Okta ranges.

---

## Escalation / handoff

- Page: DevProd for allowlist vars; SRE for Lambda/IP-set sync; security for managed-rule changes.
- Attach: WAF sampled request (rule + source IP), IP-set contents, Lambda last-run status.

---

## References

- External: `litellm-infra-external/infra/stacks/litellm/waf.tf`, `lambda-prefix-sync.tf`, `okta-ip-ranges.tf`, `infra/environments/<env>/terraform.tfvars(.example)`, `lambda/prefix-sync/`, `docs/STRESS-TEST-PLAN.md`
- Related runbooks: RB‑10 (Istio 503 once past WAF), RB‑27 (internal ALB/ingress — backlog)
