# Skill: CI Failure Triage
# Diagnose a failed GitHub Actions run without downloading log archives.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: ci-failure-triage
  📁 Source: .claude/skills/ci-failure-triage.md
  🎯 Mode: CI Failure Triage
  ─────────────────────────────────────
  Give me the run URL or the workflow name.

## Purpose
Recent sessions read CI logs by downloading the archive to `~/Downloads` and
opening the step file — 15,575 tokens for one log, 8,851 for another. `gh` can
return just the failed steps for a fraction of that. This skill is the cheap path.

## Trigger Phrases
- "triage this ci failure"
- "why did the pipeline fail"
- "check this workflow run"

Repo: `atko-bt/tdi-sdet-ia` · self-hosted runner: `bt-arc-runner-set`

---

## RULE 1 — Never download a log archive

```bash
# ❌ what was happening: browser download → ~/Downloads/logs_<id>/… → Read whole file
#    ~15,000 tokens for one step's log

# ✅ failed steps only
gh run view <run-id> --repo atko-bt/tdi-sdet-ia --log-failed | tail -60
```

`--log-failed` returns the log for **failed steps only**. Pipe through `tail` or
`grep` — even the failed-step log can be long for a browser suite.

Narrow further when you know the job:
```bash
gh run view <run-id> --repo atko-bt/tdi-sdet-ia --json jobs \
  --jq '.jobs[] | select(.conclusion=="failure") | {name, databaseId}'

gh run view --repo atko-bt/tdi-sdet-ia --job <job-id> --log-failed | tail -40
```

## RULE 2 — Establish scope before reading anything

Is this run uniquely broken, or is the workflow broken?

```bash
gh run list --repo atko-bt/tdi-sdet-ia --workflow <file.yml> --limit 8 \
  --json displayTitle,conclusion,createdAt,headBranch \
  --jq '.[] | "\(.conclusion)\t\(.createdAt)\t\(.headBranch)\t\(.displayTitle)"'
```

- **First failure after a green streak** → look at the diff since the last pass
- **Failing consistently for days** → environment, secret, or runner, not the code
- **Failing only on one branch** → that branch's changes
- **Intermittent across branches** → flake or a shared dependency

## RULE 3 — Classify before opening a log

Check the cheap signals first. Most CI failures in this repo are not test logic.

```bash
gh run view <run-id> --repo atko-bt/tdi-sdet-ia \
  --json conclusion,displayTitle,headBranch,event,startedAt,updatedAt
```

| Bucket | Signal | Where to look |
|---|---|---|
| **Runner / infra** | queued forever, cancelled, "lost communication" | run metadata, not logs |
| **Auth / secrets** | fails in the AWS or secret-fetch step, before pytest | that step only |
| **Collection error** | pytest exits before any test runs; 0 tests reported | `--log-failed`, top of output |
| **Config** | unknown marker, wrong `asyncio_mode`, missing env var | the workflow yml + ini |
| **Real test failure** | pytest ran, N failed | junit xml / report artifact |
| **Timeout** | duration ≈ `timeout-minutes` | run metadata |

A timeout or an auth failure needs **zero** log tokens to identify.

## RULE 4 — Prefer the junit artifact over the log

These workflows write `reports/junit_*.xml` and upload it. Structured beats prose:

```bash
gh run download <run-id> --repo atko-bt/tdi-sdet-ia --name <artifact> --dir /tmp/ci
python3 -c "
import xml.etree.ElementTree as ET, glob
for f in glob.glob('/tmp/ci/**/*.xml', recursive=True):
    r=ET.parse(f).getroot()
    print(f, r.get('tests'), 'failures=',r.get('failures'), 'errors=',r.get('errors'))
    for tc in r.iter('testcase'):
        for bad in list(tc.iter('failure'))+list(tc.iter('error')):
            print(' -', tc.get('name'), '|', (bad.get('message') or '')[:130])
"
```
One line per failure instead of a full log.

## RULE 5 — Check the workflow file, not just the run

Several failure classes live in the yml and are invisible in logs:

- **Env var referenced but never defined** — `${TEST_ENV}` used in a step whose
  `env:` block doesn't set it
- **Trigger that can never fire** — `push`/`pull_request` on `main`/`develop`
  when this repo's default branch is **`master`**. Such triggers are dead; the
  workflow only ever runs on cron/dispatch
- **`BASE_URL` built as `https://one.${TEST_ENV}.atko.ai/`** — wrong for prod,
  which is `https://one.atko.ai/` with no env segment
- **A `prod` branch in an expression when `options:` only lists `dev`/`uat`** —
  dead code; the run can't reach it

```bash
gh api repos/atko-bt/tdi-sdet-ia --jq '.default_branch'   # confirm: master
```

---

## SCHEDULES — know what runs when

Cron slots are deliberately staggered; a "random" nightly failure is often two
suites colliding on the same tenant. Before blaming a test, check what else was
running in that window:

```bash
gh run list --repo atko-bt/tdi-sdet-ia --limit 25 \
  --json name,createdAt,conclusion \
  --jq '.[] | "\(.createdAt)\t\(.conclusion)\t\(.name)"' | sort
```

---

## OUTPUT FORMAT

```
CI TRIAGE
─────────
RUN      : [id / url]  ·  [workflow]  ·  [branch]  ·  [event]
RESULT   : [conclusion]  ·  duration [Xm]
BUCKET   : [runner|auth|collection|config|test|timeout]
SCOPE    : [this run only | N consecutive | branch-specific | intermittent]
EVIDENCE : [what you actually read — metadata / failed step / junit]
CAUSE    : [root cause, or "unconfirmed"]

NEXT     : [smallest next action]
TOKENS   : [rough cost of this triage]
```

If the cause is environment- or org-side (expired secret, Salesforce permission,
runner capacity), say so plainly and name **who owns the fix**. Don't open code
changes for an infra failure.
