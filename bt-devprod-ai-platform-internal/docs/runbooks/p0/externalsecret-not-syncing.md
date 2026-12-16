# Runbook: ExternalSecret not syncing

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `k8s/charts/ai-agent/templates/external-secret.yaml`, `k8s/base/addons/cluster-secret-store.yaml`

---

## Ownership & triage banner

> **Who fixes this:** secrets are stored in AWS Secrets Manager and synced to K8s by the
> External Secrets Operator (ESO) via Pod Identity on the `external-secrets` SA.
> **Triage rule:** if the SM key/path/JSON-property is wrong, or the manifest uses the wrong API
> version → **DevProd** (manifest/value). If ESO has no IAM permission, the Pod Identity
> association is missing, or the ClusterSecretStore isn't Ready → **SRE** (controller/IAM).
> On external, both layers are the same team — the split still tells you the fix *layer*.

---

## Symptom

```
status: SecretSyncedError
message: could not get secret data from provider: ResourceNotFoundException
```
or `AccessDeniedException`, or the K8s Secret exists but a pod fails:

```
CreateContainerConfigError: secret "<name>" not found  /  couldn't find key <KEY>
```

---

## Quick triage

1. **ExternalSecret status:** `kubectl --context k-<x>-<env> -n <ns> get externalsecret -o wide` — `SecretSynced` vs `SecretSyncedError`.
2. **Error class:** `kubectl --context k-<x>-<env> -n <ns> describe externalsecret <name>` — `ResourceNotFound` (path/key) vs `AccessDenied` (IAM) vs `InvalidProviderConfig` (store).
3. **Store health:** `kubectl --context k-<x>-<env> get clustersecretstore aws-secrets-manager -o wide`.

---

## Root-cause classes

1. **Missing SM secret at the configured path** — paths from `k8s/overlays/.../services-appset.yaml` (`<SM_PREFIX>/<service>`). SRE creates the empty SM shell + KMS; DevProd populates/confirms the path.
2. **Wrong env in the SM path (unpatched base default)** — e.g. external base LangSmith pins `litellm-external-prod/...`; chart default `secretKey` must be overridden per env.
3. **Missing/wrong JSON `property`** — per-key `property:` in `k8s/charts/ai-agent/templates/external-secret.yaml`. A typo'd key syncs an empty value.
4. **Plain-string vs JSON mismatch** — some secrets (DB/Redis URLs) are plain strings (no `property:`); adding/omitting `property` incorrectly fails the sync.
5. **IAM AccessDenied (Pod Identity role scope)** — external `litellm-infra-external/infra/modules/eks/iam.tf`; internal `bt-sre-platform-pipeline/infra/modules/eks/iam.tf`. The role's allowed SM prefixes must include the path.
6. **Pod Identity association missing for `external-secrets` SA** — `.../infra/modules/eks/pod-identity.tf` (`namespace: external-secrets-system`, `service_account: external-secrets`).
7. **ClusterSecretStore not installed/Ready** — `k8s/base/addons/cluster-secret-store.yaml`.
8. **Deprecated `external-secrets.io/v1beta1`** — must be `v1` (warned in both `CLAUDE.md`).

---

## Diagnosis

### 1. Read the exact error
```bash
kubectl --context k-<x>-<env> -n <ns> describe externalsecret <name> | sed -n '/Status:/,$p'
```
- `ResourceNotFoundException` ⇒ root cause 1/2/3/4 (DevProd path/property, or SRE create shell).
- `AccessDeniedException` ⇒ root cause 5/6 (SRE).
- `InvalidProviderConfig` / store not found ⇒ root cause 7 (SRE).

### 2. Confirm the SM secret + property exist
```bash
aws --profile <env-profile> secretsmanager get-secret-value --secret-id <SM_PREFIX>/<service> \
  --query SecretString --output text | jq 'keys'
```
Compare the keys against the `property:` values in the ExternalSecret.

### 3. Confirm ESO identity
```bash
kubectl --context k-<x>-<env> -n external-secrets-system logs deploy/external-secrets | grep -i denied
```

---

## Fix options

### Option 1 — Fix the path/property (Owner: DevProd)
Correct the SM path/env or the `property:` key in the overlay/AppSet `valuesObject`; commit to `<BRANCH>`.

### Option 2 — Populate the SM secret (Owner: SRE creates shell + KMS, DevProd/value-owner fills)
Create the secret at the expected path with the expected JSON keys.

### Option 3 — Grant IAM / fix Pod Identity (Owner: SRE)
Add the SM prefix to the ESO role policy or repair the PIA for the `external-secrets` SA; re-apply Terraform.

### Option 4 — Restore the ClusterSecretStore (Owner: SRE)
Re-install/repair `aws-secrets-manager` ClusterSecretStore; confirm `Ready`.

### Option 5 — Bump API version (Owner: DevProd)
Change `apiVersion` to `external-secrets.io/v1`.

> After any fix, the synced value may lag up to the refresh interval — see RB‑18 to force a sync.

---

## Verification

- `kubectl get externalsecret <name>` shows `SecretSynced`.
- The target K8s Secret contains the expected keys; the dependent pod starts.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to SRE on `AccessDenied`, missing PIA, or store-not-ready.
- Attach: `describe externalsecret` status, the SM path, ESO controller logs.

---

## References

- Both: `k8s/charts/ai-agent/templates/external-secret.yaml`, `k8s/base/addons/cluster-secret-store.yaml`
- External: `litellm-infra-external/infra/modules/eks/iam.tf`, `infra/modules/eks/pod-identity.tf`
- Internal: `bt-sre-platform-pipeline/infra/modules/eks/{iam,pod-identity}.tf`, `bt-devprod-ai-platform-internal/k8s/overlays/.../services-appset.yaml`, `docs/sre-asks/observability-sm-secrets.md`
- Related runbooks: RB‑02 (plugin token), RB‑18 (rotation), RB‑06/RB‑17 (ESO pods Pending)
