# Skill: Local Test Preflight
# Run a test locally against the right environment, first try.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: local-test-preflight
  📁 Source: .claude/skills/local-test-preflight.md
  🎯 Mode: Local Test Preflight
  ─────────────────────────────────────
  Which test, and which environment — dev, uat or prod?

## Purpose
Roughly 56 Bash calls across recent sessions went on AWS/env ceremony
(`export AWS_PROFILE`, `aws sso login`, `export TEST_ENV`, secret fetches), and
runs still landed on the wrong environment. This skill front-loads the checks so
the first run is the correct run.

## Trigger Phrases
- "run this test locally"
- "run it in uat"
- "run this against uat"
- "preflight this test run"

---

## RULE 0 — Ask the environment. Never infer it.

`config/.env` ships `TEST_ENV=dev`. A test invoked without an explicit env
**silently runs against dev**, which looks like a pass and proves nothing about
UAT. If the environment wasn't stated, ask before running — one question is
cheaper than a wasted 90-second browser run against the wrong stack.

## RULE 1 — Override per command. Never edit `config/.env`.

`config/.env` is shared, version-controlled, and the single source of truth for
everyone. Do not edit it to change one run.

```bash
# ✅ command-scoped — leaves config/.env untouched
SECRET_NAME_LOCATOR=External_CS_UAT_Credentials TEST_ENV=uat \
  python -m pytest bot_tests/external_cs/ui_tests/test_external_cs_login_chat.py \
  --profile=sa -v -s

# ❌ never
#   sed -i '' 's/TEST_ENV=dev/TEST_ENV=uat/' config/.env
```

Two variables matter:
- `TEST_ENV` — selects env-derived URLs and report paths
- `SECRET_NAME_LOCATOR` — selects which AWS secret gets loaded into `os.environ`
  by `SecretManagerHelper.load_secrets_to_env()`

Set **both**. Setting only `TEST_ENV` leaves you authenticating with the wrong
tenant's credentials.

---

## PREFLIGHT — run this as ONE Bash call

```bash
export AWS_PROFILE=okta-bt-ia-devprod-cicd
export AWS_REGION=us-west-2
aws sts get-caller-identity --query Arn --output text 2>&1 | tail -1
aws secretsmanager list-secrets \
  --query "SecretList[?contains(Name,'UAT')].Name" --output text 2>&1 | tr '\t' '\n'
```

If `get-caller-identity` fails with an expired/invalid token:
```bash
aws sso login --profile okta-bt-ia-devprod-cicd
```

Confirm the secret you intend to use **exists** before running the test. A
missing secret surfaces as a confusing skip or a `KeyError` several layers deep.

---

## ENVIRONMENT MAP

**Bot under test — Okta CS External Agent (external_cs / Project Beacon)**

| Env | URL |
|---|---|
| prod | `support.okta.com` |
| uat | `support.trexcloud.com` |
| dev | `support.clouditude.com` |

**Okta One (okta_one / servicenow / workday)**

| Env | `BASE_URL` |
|---|---|
| prod | `https://one.atko.ai/` ← **no env segment** |
| uat | `https://one.uat.atko.ai/` |
| dev | `https://one.dev.atko.ai/` |

The prod form drops the segment. Anything that builds
`https://one.${TEST_ENV}.atko.ai/` produces a nonexistent host for prod.

**Secret naming pattern** — verify with `list-secrets`, don't assume:
- `Okta_One_{ENV}_Credentials` (e.g. `Okta_One_UAT_Credentials`)
- `External_CS_{ENV}_Credentials` (e.g. `External_CS_UAT_Credentials`)
- Bot-config secrets are separate from user-credential secrets and load alongside

---

## WHICH `pytest.ini` GOVERNS YOUR RUN

pytest uses **exactly one** ini file, found by searching upward from the common
ancestor of your path arguments. This repo has three, and they disagree:

| Path you run | Active ini | `asyncio_mode` |
|---|---|---|
| `bot_tests/okta_one/servicenow_tests/…` | `servicenow_tests/pytest.ini` | `auto` |
| `bot_tests/okta_one/ui_tests/…` | `ui_tests/pytest.ini` | `auto` |
| `bot_tests/external_cs/…` | **root** `pytest.ini` | root value |
| `tdi_ai_testing/…` | **root** `pytest.ini` | root value |

Consequences worth knowing before you debug the wrong thing:
- A marker registered in one ini is **unknown** under another → `PytestUnknownMarkWarning`
- Under `asyncio_mode = strict`, an `async def test_` **without**
  `@pytest.mark.asyncio` hard-fails on pytest 9 with
  *"async def functions are not natively supported"* — it does not skip quietly
- `--collect-only` succeeding proves **nothing** about whether tests execute

Check which ini is in force:
```bash
python -m pytest <path> --collect-only -q 2>&1 | head -5   # prints rootdir + configfile
```

---

## PROFILES (external_cs UI tests)

`conftest.py` exposes `--profile`, resolved from secrets at runtime:

| Value | Meaning |
|---|---|
| `sa` | Super Admin (default) |
| `ca` | Case Admin |
| `aa` | Application Admin |
| `all` | every discovered profile, one test each |

```bash
--profile=sa      # default if omitted
--profile=all     # parametrizes across all discovered profiles
```

---

## RUN THE TEST, NOT THE ORCHESTRATOR

Scripts like `run_argo_pipeline_tests.py` do far more than run a test — eval,
jailbreak suites, Slack posts, S3 uploads. To debug one UI test, invoke **pytest
directly** on the test file. Read the orchestrator only to copy its pytest
arguments.

---

## CHECKLIST — confirm all six before running

```
[ ] Environment stated explicitly by the user (not inferred from config/.env)
[ ] AWS_PROFILE exported + sts get-caller-identity succeeds
[ ] Target secret confirmed to exist via list-secrets
[ ] TEST_ENV *and* SECRET_NAME_LOCATOR both set, command-scoped
[ ] config/.env untouched
[ ] Correct pytest.ini for this path (asyncio_mode + markers)
```

## OUTPUT FORMAT

```
PREFLIGHT
─────────
TEST     : [path::nodeid]
ENV      : [dev|uat|prod]  → [resolved URL]
SECRET   : [name]  (exists: yes/no)
AWS      : [caller ARN]
INI      : [which pytest.ini]  asyncio_mode=[…]
COMMAND  : [the exact one-liner, env vars inline]
```

Show the command and let it be confirmed before executing anything that logs in
to a real tenant or creates real tickets.
