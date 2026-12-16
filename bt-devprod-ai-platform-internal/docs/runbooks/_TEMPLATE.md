# Runbook: <symptom-first title>

<!--
Copy this file to a kebab-case filename describing the SYMPTOM, not the cause.
Keep section order. Delete the "Platform variants" and "What we ruled out"
sections only if they genuinely don't apply. Every runbook MUST keep the
metadata block, the Ownership & triage banner, and the References section.

Placeholders resolved via ../platform-parameters.md (do not hardcode these):
  <CTX>        kubectl context alias        (k-ext-* / k-int-*) — see the alias-setup section if not configured
  <ACCT>       AWS account ID               (per platform + env)
  <SM_PREFIX>  Secrets Manager path prefix  (litellm-external-* / ai-platform-internal/*)
  <BRANCH>     GitOps bootstrap branch      (feat/litellm-external-initial-setup / feature/okta-one-bootstrap)

Runbooks live in ./p0/ or ./p1/ by severity; shared docs (_TEMPLATE.md,
platform-parameters.md, README.md) stay at the runbooks/ root. From a runbook,
reference shared docs as ../platform-parameters.md.

Divergence callouts use blockquotes:
  > **External:** ...
  > **Internal:** ...

Controlled vocab:
  Severity = P0 | P1 | P2
  Owner    = SRE | DevProd | shared
-->

**Status:** Active <!-- Active | Open (root cause pending) | Deprecated -->
**Applies to:** External + Internal <!-- list platforms + envs; e.g. "External only (UAT/prod)" -->
**Owner / Triage:** shared <!-- SRE | DevProd | shared -->
**Severity:** P0 <!-- P0 | P1 | P2 -->
**Updated:** <YYYY-MM-DD>
**Related code:** `<repo/path/to/controlling/config>`
**Related PRs:** <links, optional>

---

## Ownership & triage banner

> **Who fixes this:** <one line>.
> **Triage rule:** if <condition A> → **SRE** owns the fix; if <condition B> → **DevProd** owns the fix.

(2–4 lines. The single most important section for a shared SRE↔DevProd runbook — it stops the issue from ping-ponging between teams.)

---

## Symptom

What the operator actually sees — exact error strings, UI states, alert names.

```
<paste the verbatim error / log line / status here>
```

---

## Platform variants

*(Include ONLY when behavior — not just parameters — diverges between platforms.)*

| Aspect | External | Internal |
|---|---|---|
| <e.g. WAF present> | Yes | No |

---

## Quick triage

The 2–3 fastest discriminating checks. Each line: what it tells you + where to look.

1. <check> — `kubectl --context <CTX> ...`
2. <check>
3. <check>

---

## What we ruled out

*(Optional. Fill in during a live incident so the next responder moves fast.)*

| Layer | Status |
|---|---|
| <layer> | ✅ / ❌ + one-line evidence |

---

## Root-cause classes

Enumerate the distinct causes, each mapped to the controlling config path.

1. **<cause>** — `<repo/path>` — <one line>
2. **<cause>** — `<repo/path>` — <one line>

---

## Diagnosis

Ordered investigation steps. Cite the resource/namespace/context and the config file each maps to.

### 1. <step>
```bash
<command>
```
<what a good vs bad result looks like>

### 2. <step>
...

---

## Fix options

Least-disruptive first. Tag each with the owning team.

### Option 1 — <title> (Owner: DevProd)
<steps>

### Option 2 — <title> (Owner: SRE)
<steps>

---

## Verification

How to confirm the issue is resolved (metric, status, log pattern).

---

## Escalation / handoff

- Page: <team / rotation>
- Attach: <evidence to hand off>

---

## References

- External: `litellm-infra-external/<path>`
- Internal: `bt-devprod-ai-platform-internal/<path>` · `bt-sre-platform-pipeline/<path>`
- Related runbooks: <RB-xx links>
