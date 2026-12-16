# Runbook: LangSmith Bedrock evaluator / Playground model ID invalid (DPE-427)

**Status:** Active — infra (Pod Identity + IAM) resolved; model-config double-prefix is the remaining operator fix
**Applies to:** Internal platform (dev / uat / prod self-hosted LangSmith)
**Owner / Triage:** DevProd (Helm + model config); SRE (Bedrock IAM on `LangSmithApp` role)
**Severity:** P1
**Updated:** 2026-07-08
**Tracking:** DPE-427, BTI-1715
**Related code:** `k8s/base/addons/langsmith-values.yaml` (playground + aceBackend SA → `langsmith-app`)

---

## Ownership & triage banner

> **Who fixes this:** DevProd owns LangSmith Helm values and workspace model configurations; SRE owns `bedrock:InvokeModel` / `inference-profile/*` on `ai-platform-internal-LangSmithApp-{env}`.
> **Triage rule:** `NoCredentialsError` → Pod Identity / SA wiring; `AccessDeniedException` → IAM; `ValidationException: model identifier is invalid` with `us. us.` → model config double-prefix (this runbook).

---

## Symptom

Playground or LLM-as-judge evaluator **Test** fails after credentials are fixed:

```
ValidationException: The provided model identifier is invalid.
```

Trace metadata shows a **double geo prefix**:

```
us. us.anthropic.claude-sonnet-4-5-20250929-v1:0
```

Earlier in DPE-427 (now resolved):

```
botocore.exceptions.NoCredentialsError: Unable to locate credentials
```

---

## Quick triage

1. **Pod Identity on playground + ace-backend** — both should use `langsmith-app`:

   ```bash
   kubectl --context k-int-uat get deploy langsmith-playground langsmith-ace-backend -n langchain \
     -o custom-columns=NAME:.metadata.name,SA:.spec.template.spec.serviceAccountName
   ```

   Expected: `langsmith-app` for both.

2. **AWS creds injected on playground pod** (EKS Pod Identity):

   ```bash
   kubectl --context k-int-uat get pod -n langchain -l app.kubernetes.io/component=langsmith-playground \
     -o jsonpath='{range .items[0].spec.containers[?(@.name=="playground")].env[*]}{.name}{"\n"}{end}' | grep AWS
   ```

   Expected: `AWS_CONTAINER_CREDENTIALS_FULL_URI`, `AWS_REGION`, `AWS_DEFAULT_REGION`.

3. **Model ID in trace** — if it contains `us. us.` (space after first `us.`), the workspace model configuration has **both** Inference Profile prefix **and** a prefixed model ID. Fix per §Fix below.

4. **Bedrock IAM smoke test** (from a pod using `langsmith-app` SA, or after IAM fix):

   ```bash
   # Correct model ID only — must NOT contain "us. us."
   aws bedrock-runtime converse --region us-west-2 \
     --model-id "us.anthropic.claude-sonnet-4-5-20250929-v1:0" \
     --messages '[{"role":"user","content":[{"text":"ping"}]}]' \
     --inference-config '{"maxTokens":8,"temperature":0}'
   ```

   Use a role with `LangSmithApp` permissions (not necessarily your SSO user).

---

## Root cause: double inference-profile prefix

LangSmith v0.13.12+ adds a **Bedrock Inference Profile** dropdown (geo prefix: `None`, `US`, `EU`, `global`, …). The platform builds the Bedrock `modelId` as:

```
{inference_profile_prefix} + "." + {model_field}
```

If **both** fields already contain the geo prefix, Bedrock receives an invalid ID:

| Inference Profile | Model field | Sent to Bedrock |
|---|---|---|
| `US` | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` | `us. us.anthropic...` ← **broken** |
| `None` | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` | `us.anthropic...` ← **correct** |
| `US` | `anthropic.claude-sonnet-4-5-20250929-v1:0` | `us.anthropic...` ← **correct** |
| `None` | `anthropic.claude-sonnet-4-5-20250929-v1:0` | `anthropic...` ← **wrong** (on-demand not supported) |

Cross-region inference profile IDs verified in UAT account `814562774165`:

```
us.anthropic.claude-sonnet-4-5-20250929-v1:0
global.anthropic.claude-sonnet-4-5-20250929-v1:0
```

This matches how okta-one passes Bedrock models (`ChatBedrockConverse(model="us.anthropic....")`).

---

## Fix

### 1. Infra (GitOps — already in `langsmith-values.yaml`)

- `playground` and `aceBackend` use SA `langsmith-app` (Pod Identity → `LangSmithApp` role). **Internal divergence from external:** external leaves chart-default SAs on playground/aceBackend; we reuse `langsmith-app` for Bedrock evaluators (DPE-427). Region/credentials come from EKS Pod Identity injection — no `commonEnv` / `extraEnv` override (parity with external).
- SRE: `LangSmithApp` role includes `bedrock:InvokeModel` / `Converse` on `inference-profile/*` and foundation models (BTI-1715). **Follow-up (2026-07-08):** foundation-model resources must use `arn:aws:bedrock:*::foundation-model/*` — cross-region profiles route to `us-east-1`/`us-east-2`; `us-west-2`-only scope causes `AccessDeniedException`. See `docs/sre-asks/langsmith-bedrock-iam-cross-region-jira-comment.md`.

After merge, sync ArgoCD and restart:

```bash
kubectl --context k-int-uat rollout restart deployment/langsmith-playground deployment/langsmith-ace-backend -n langchain
```

### 2. Workspace model configuration (operator — fixes ValidationException)

LangSmith 0.15.x uses **shared workspace model configurations** (Settings → Model configurations). Evaluators reference saved configs; editing inline on the evaluator may not update the underlying preset.

**Recommended preset (Option A — matches okta-one):**

1. Open **Settings → Model configurations → + Create** (or edit the broken preset).
2. Set:

   | Field | Value |
   |---|---|
   | Provider | Amazon Bedrock |
   | **Inference Profile** | **None** |
   | **Model** | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` |
   | **Region** | `us-west-2` |
   | AWS credentials | Leave empty — Pod Identity on playground/ace-backend |

3. **Save** (not just close the panel).
4. Suggested name: `bedrock-sonnet-4-5-us-west-2`.

**Alternative (Option B — use dropdown):**

| Field | Value |
|---|---|
| Inference Profile | **US** |
| Model | `anthropic.claude-sonnet-4-5-20250929-v1:0` |
| Region | `us-west-2` |

5. Re-bind the evaluator (`Hallucination_check`, etc.) to the fixed preset, or **Fork evaluator** if it keeps reusing a stale config reference.
6. Click **Test** — trace metadata should show exactly:

   ```
   us.anthropic.claude-sonnet-4-5-20250929-v1:0
   ```

   with **no** space or double `us.`.

### 3. Do not combine

- Do **not** set Inference Profile `US` while the model field still starts with `us.`.
- Do **not** use bare `anthropic.claude-sonnet-4-5-20250929-v1:0` with Inference Profile `None` (Bedrock rejects on-demand for this model family).

---

## Verification

```bash
# 1. Deployments on langsmith-app
kubectl --context k-int-uat get deploy -n langchain langsmith-playground langsmith-ace-backend \
  -o jsonpath='{range .items[*]}{.metadata.name}{" sa="}{.spec.template.spec.serviceAccountName}{"\n"}{end}'

# 2. Optional: run in-cluster Bedrock probe (requires RBAC to create pod in langchain)
./scripts/verify-langsmith-bedrock.sh uat
```

In LangSmith UI: evaluator **Test** succeeds; trace shows valid `modelId` and a Bedrock response.

---

## References

- [LangSmith model configurations](https://docs.langchain.com/langsmith/model-configurations)
- [LangSmith Bedrock model providers](https://docs.langchain.com/langsmith/playground-model-providers)
- [AWS Bedrock geographic cross-Region inference](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)
- Internal Helm: `k8s/base/addons/langsmith-values.yaml`
- okta-one judge model pattern: `okta-one/backend/agent/evals/evaluators/llm_judge.py` (`EVAL_JUDGE_MODEL=us.anthropic....`)
