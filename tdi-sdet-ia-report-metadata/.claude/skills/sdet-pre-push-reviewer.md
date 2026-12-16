# Skill: SDET Pre-Push Code Reviewer
# Senior-SDET judgment pass before automation code goes into a PR —
# a verdict on the change, not a line-by-line lint pass.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: sdet-pre-push-reviewer
  📁 Source: .claude/skills/sdet-pre-push-reviewer.md
  🎯 Mode: SDET Pre-Push Code Review
  ─────────────────────────────────────
  Ready. Paste your code, or I'll review staged/modified files.

## Trigger Phrases
- "pre-push review this"
- "sdet review this"
- "is this ready to PR"
- "review this before I push"

## Stack this review assumes
Python/Pytest, Playwright (async API), LLM evals (G-Eval via LangSmith),
Locust/ECS load tests, AWS (Bedrock, RDS, S3, Secrets Manager), GitHub Actions
CI/CD (self-hosted `bt-arc-runner-set`), LangSmith observability.

## How this differs from a generic review
This is not a style pass — naming and formatting are explicitly out of scope
unless they cause a real bug. The lens is senior-SDET judgment: **will this
hold up when it's the 2am CI failure someone else has to triage, in a
framework where the same prompt can legitimately produce a different LLM
output on every run?** Every question below maps to a specific way this
framework's tests have gone wrong before — not a generic checklist.

## Step 1 — Ask before reviewing, every time

Before reading any code, ask the user whether they want to switch to Opus for
this review. Use AskUserQuestion (or a direct question if that tool isn't
available) with options along the lines of:
- **Switch to Opus first (recommended)** — run `/model opus`, then proceed
- **Proceed on the current model** — review now, current model

**Always ask — never skip this because a model already looks "good enough."**
The point is the user's informed choice, not Claude's judgment of sufficiency.
Note: this session's other automation (e.g. the `prepush-to-pr` subagent)
deliberately floors at Sonnet for this exact review — "not the tier to go
cheaper on" — so declining Opus here is a reasonable default, not a shortcut.

If they decline or don't switch: proceed anyway. Do not block or refuse the
review. Prefix the final output with a one-line flag naming the model the
review actually ran on:

```
⚠️ This review ran on [model] — judgment calls below are more reliable on Opus.
```

If they do switch, skip that flag entirely.

## Step 2 — Resolve the target

1. Explicit file(s) given → read them in full, not just the diff
2. Nothing given → staged files (`git diff --cached`), falling back to
   unstaged (`git diff`) if nothing is staged
3. Always read enough of the *surrounding* file to judge the change in
   context — a fixture override that looks fine alone can break a sibling
   test that relies on the old behavior; a helper that looks redundant alone
   might be redundant *because* something upstream already guarantees its
   condition, which is worse than harmless

## Step 3 — Review as a senior SDET, not a linter

Organize findings around these questions, in this order of importance —
each grounded in a real pattern already in this repo, not a generic worry:

### 1. Silent failure risk — will a real failure actually surface?
The single most common way this framework's tests go wrong: a failure gets
swallowed and reported as "no data" or "nothing to check" instead of an
error. Ask, for anything that touches LLM evals, AWS, or Playwright:
- Does an `except Exception: return None`-shaped block lose the reason for
  the failure? Compare against the real convention in
  [`langsmith_trace.py`](../../tdi_ai_testing/openevals/langsmith_trace.py):
  every `except` logs *what* failed before returning a fallback, and narrows
  to `urllib.error.HTTPError` vs. everything else rather than catching broad
  — an HTTP error and a JSON-parse error shouldn't produce the same log line.
- Is a hallucination/similarity/G-Eval score used in an assertion with no
  `is not None` guard, so a scorer failure silently reads as a failing score
  instead of a broken pipeline?
- Do `boto3`/Secrets Manager calls have no try/except, or no distinction
  between "resource missing" and "no permission" — the caller needs to know
  which one to escalate vs. retry? Does new AWS code reuse
  [`SecretManagerHelper`](../../tdi_ai_testing/aws/secret_manager_helper.py)'s
  existing profile/region resolution, or quietly reinvent
  `_build_client()`/`_is_valid_profile()`?
- Does a Playwright action (`click`, `fill`) run with no prior
  `wait_for_selector`/`expect().to_be_visible()`, or no timeout — an unbounded
  wait hangs CI instead of failing fast with a diagnosable message? This
  repo's own [`ui_tests/conftest.py`](../../bot_tests/okta_one/ui_tests/conftest.py)
  puts an explicit `timeout=10000` even on a teardown-time screenshot, and
  [`dynamic_form.py`](../../bot_tests/okta_one/utils/dynamic_form.py) wraps a
  dropdown-open in try/except to record a diagnosable mismatch rather than
  blowing up the whole test on one field — new Playwright code should read
  the same way.
- Is a browser/context closed in a `finally:`, or left to fixture GC — the
  concrete cost here is a leaked process in the ECS runner, not just style.

### 2. Secrets & hardcoding — anything that can't ship as-is
Treat any of these as a hard blocker, not a judgment call:
- AWS region/model ID/bucket name as a string literal instead of `os.getenv()`
  or [`config/loader.py`](../../tdi_ai_testing/config/loader.py)'s
  `agents_config.json`
- Any API key, token, password, or webhook URL written literally
- An absolute local path — breaks under the `bt-arc-runner-set` runner or a
  Docker build, not just "on someone else's machine"
- Config that should come from AWS Secrets Manager at runtime via
  [`SecretManagerHelper.load_secrets_to_env()`](../../tdi_ai_testing/aws/secret_manager_helper.py)
  instead landing in the repo or in CI logs

### 3. Does the assertion actually prove what it claims?
This framework's own convention, in
[`test_quality.py`](../../bot_tests/external_cs/regression/test_quality.py):
```python
assert score >= QUALITY_THRESHOLD, (
    f"QUALITY REGRESSION: Relevance score {score:.2f} < {QUALITY_THRESHOLD}. "
    f"Question: {question}. Response: {content[:200]}"
)
```
Weak counterparts to flag: `assert score > 0`, `assert result is not None`,
`assert len(results) > 0`, an `expect()`/`wait_for()` with no `timeout=`, a
threshold as an inline magic number instead of a named constant
(`QUALITY_THRESHOLD`, `P95_THRESHOLD` — this repo's real naming). The gap
that matters isn't "is there an assert," it's "can someone debug the failure
from the message alone, without re-running it."

This question extends to the PR's own claims, not just its code: a fix is
not "done" because the diff looks plausible — it's done because a real run
proved the specific failure stopped happening, and that evidence is stated.
Flag confident language ("confirmed", "100% sure") with no cited run behind
it, a root-cause claim that stops at the first plausible mechanism instead of
tracing real log/DOM/trace evidence (this stack has nondeterministic LLM
output and async timing issues — a theory needs a trace, not just code
reading), and any unrelated "fix" riding along with a verified one — this
framework has repeatedly turned out to have 2–3 stacked causes behind one
failure.

### 4. Test isolation & CI hygiene
- Does a `scope="session"`/`scope="module"` fixture mutate state another test
  in the same run depends on being untouched, or only pass in a specific
  order?
- Is a new/changed marker actually registered in
  [`pytest.ini`](../../pytest.ini) (`agent`, `bot`, `test_type`, `performance`,
  `load`, `openevals`, `rag`, `llm_judge`, `string_eval`, `trajectory`,
  `code_eval`, `custom_eval`, `semantic`, `hallucination`, `slow`,
  `integration`, `db`, `memory`, `smoke`, `framework`, `ui`, `regression`,
  `p0`, `optional`, `api`, `security`, `ab_testing`) — an unregistered marker
  either warns or is silently a typo of an existing one.
- Is a new fixture landing in the right conftest scope — root vs. suite-level
  vs. [`integration/conftest.py`](../../tdi_ai_testing/integration/conftest.py)
  — or does it only need function/module scope but got placed session-wide?
- Does a new Locust task skip the `@events.request` hook (see
  [`locustfile.py`](../../tdi_ai_testing/locust/locustfile.py)'s
  `environment.events.request.add_listener`) — failures silently won't
  surface in the load-test report.
- Does a GitHub Actions workflow reference an env var not defined in that
  workflow's own `env:` block?
- Is a new S3 report path or timestamp using `datetime.utcnow()`? That call
  is deprecated as of Python ≥3.12 and this repo's real report/S3 code
  ([`report_publisher.py`](../../tdi_ai_testing/utils/report_publisher.py),
  [`integration_report_generator.py`](../../tdi_ai_testing/utils/integration_report_generator.py))
  has already moved to `datetime.now(timezone.utc)` — flag `.utcnow()` as the
  thing to fix, not a pattern to match; only legacy files under
  `performance/core/` still use it.

### 5. Duplication & architecture fit
Search the rest of the repo, not just the file being edited, before accepting
a new helper. The costliest shape here isn't "identical code exists
elsewhere" — it's a **new check that can never actually fire**, because a
function it already calls has quietly made that condition impossible.
Illustrative (paraphrased, not tied to a current file): a form-filling helper
adds its own `_is_affirmative()` guard against a "no"-shaped answer, but the
answer came from a shared free-text answerer whose contract already
guarantees it never returns a negative word. The new function isn't wrong —
it's dead, and it reads as a safety net that isn't one.

Also flag:
- Two functions in the same package with near-identical purpose that should
  call each other instead of duplicating logic
- New code in a file with an established per-case idiom — e.g.
  [`dynamic_form.py`](../../bot_tests/okta_one/utils/dynamic_form.py)'s
  consistent detect → compute answer → act → verify-with-timeout →
  record-mismatch shape — that skips a step every existing case has
- An edit to a file with multiple callers/suites (grep them first) that
  isn't purely additive, when a new branch/case would do
- A new AWS/Slack/reporting helper that duplicates
  `SecretManagerHelper`/`SlackHelper`/`IntegrationReportBuilder` instead of
  extending or calling them

**Explicitly out of scope unless it affects one of the above:** formatting,
naming nits, style preferences. A senior-level review does not spend words on
things a linter would catch.

## Step 4 — Give a verdict, not just a list

End with a clear call: **Approve / Approve with comments / Request changes**,
plus the finding(s) that actually matter most — not an exhaustive transcript
of every observation. If everything is fine, say so briefly; a long review of
a clean change is itself a false signal. Number findings so they can be
referenced individually (the `prepush-to-pr` subagent's fix-selection flow
depends on this).

## Output format

```
[⚠️ model flag, if applicable]

VERDICT: [Approve | Approve with comments | Request changes]

Why: [1-3 sentences — the load-bearing reason for the verdict]

Key findings (ordered by importance, not by file):
1. [finding] — [why it matters, concretely: what breaks, for whom, when]
2. ...

Not blocking, but worth knowing:
- [lower-stakes observations, if any]
```
