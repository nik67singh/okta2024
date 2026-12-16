# Skill: Playwright Failure Triage
# Diagnose a failed/flaky Playwright test in this framework, cheapest signal first.
# Team: Himanshu, Vi, Joseph, Nikhil

## Activation Confirmation
When this skill is triggered, before doing anything else,
output exactly this:

  ✅ SKILL LOADED: playwright-failure-triage
  📁 Source: .claude/skills/playwright-failure-triage.md
  🎯 Mode: Playwright Failure Triage
  ─────────────────────────────────────
  Which test failed, and do you have the log or the run URL?

## Purpose
This is the most frequent debugging loop in this repo (chatbot_page.py,
hitl sweeps, auto_login, catalog runners). The failure message is usually
misleading, and the screenshots are the most expensive artifact available.
This skill fixes the order you look at things.

## Trigger Phrases
- "triage this test failure"
- "why did this test fail"
- "debug this playwright failure"
- "this test is flaky"

---

## THE ORDER — cheapest signal first, always

Do **not** open screenshots first. Work down this list and stop as soon as you
have a hypothesis.

### Step 1 — The assertion, not the log (≈50 tokens)
```bash
grep -n "FAILED\|Error\|assert\|pytest.fail" <log> | tail -20
```
You want the failing line and the message. Not the whole log.

### Step 2 — Read the code at that line (≈200 tokens)
`grep -n` the failing function, then read the surrounding 40 lines. The message
text almost always comes from a `pytest.fail(f"…")` whose variable was set
several layers down — find where that variable is *assigned*, not where it's
printed.

### Step 3 — Screenshot manifest, not screenshots (≈100 tokens)
```bash
ls -la --time-style=+%H:%M:%S reports/screenshots/<suite>/ 2>/dev/null \
  || ls -lT reports/screenshots/<suite>/
```
Check **timestamps and sizes** first. This tells you which artifacts belong to
this run and which are stale — for free.

### Step 4 — At most TWO screenshots
**Hard rule: never read more than 2 images before forming a hypothesis.**

Each full-page screenshot is ~1,800 tokens (Claude caps images at 1568px, so
cost ≈ `(w×h)/750` after that cap). Ten screenshots is ~18k tokens for
information you usually get from two.

Read the **before/after pair** around the failing action. That pair answers the
only question that matters early: *did the action have any effect at all?*

If you genuinely need several, downscale first — macOS native, no deps:
```bash
sips -Z 900 shot.png --out /tmp/s.png    # ~1,844 tok → ~607 tok (3×)
```

---

## VERIFY THE ARTIFACT BEFORE YOU TRUST IT

Real incident from this repo: a `last_response.txt` was used as evidence for a
failure, then found to be **3 months old and from a different test profile**.

Before citing any artifact:
```bash
ls -lT <artifact>                    # when was it written?
head -3 <artifact>                   # whose profile / what timestamp inside?
```
Reports and screenshot dirs are **not** cleaned between runs. An artifact
existing does not mean this run produced it.

---

## TRAPS SPECIFIC TO THIS FRAMEWORK

### Trap 1 — `wait_for(state="visible")` is not the same check as `click()`
`locator.wait_for(state="visible")` checks attachment + CSS visibility only.
**It does not check occlusion.** `locator.click()` runs full actionability
checks, including whether the element actually receives pointer events.

So this sequence is entirely possible and very confusing:
- `wait_for_widget()` reports `status = "ready"` ✅
- `_click_open_launcher()` then fails ❌

…because a modal, backdrop, cookie banner, or survey overlay is sitting on top
of the button. The element *is* visible. It just isn't clickable.

**Tell:** the before/after screenshots look **identical**, and an overlay is
present in both. If nothing changed, the click never landed.

### Trap 2 — Narrow `except` matching silently swallows the real error
This pattern exists in the page objects:
```python
except Exception as exc:
    if "Execution context was destroyed" in str(exc) or "navigation" in str(exc).lower():
        return "navigating"
# …falls through to a JS fallback
```
A Playwright `TimeoutError` from an occluded click matches **neither** substring.
It is caught, matches nothing, and execution falls through — so the true error is
**discarded with no logging**, and you get whatever the fallback returns instead.

**When triaging, assume the reported reason is not the real reason.** Before
theorising, add the one line that surfaces it:
```python
logger.warning(f"[chat] click failed: {type(exc).__name__}: {exc}", exc_info=True)
```

### Trap 3 — `'no-shadow-root'` is a red herring on closed shadow DOM
The widget deployment uses a **closed** shadow root. In JS,
`document.querySelector('#chat-widget-container').shadowRoot` is **always
`null`** — permanently, by design. So a JS fallback reporting `'no-shadow-root'`
is technically accurate and diagnostically useless.

Native Playwright locators *can* pierce closed shadow roots via CDP. So:
- Native locator failing → real problem (occlusion, timing, selector)
- JS fallback saying `no-shadow-root` → expected; carries no information

### Trap 4 — Login "success" in a report may not be a login
A report can show a green ✓ on a login step because the step *completed without
raising*, not because auth succeeded. Check the embedded screenshot. A real case:
Salesforce returned `INVALID_EXECUTION_USER: User must have Manage Users` on a
page that the report marked ✓ — an org-side SSO permission issue, not a code bug.

### Trap 5 — Which `pytest.ini` is in force
Rootdir resolution decides `asyncio_mode` and markers, and it differs by path.
See `local-test-preflight` for the mapping. A test that "won't run" may be a
config-resolution problem, not a Playwright problem.

---

## CLASSIFY BEFORE YOU FIX

Put the failure in exactly one bucket and say which:

| Bucket | Signal |
|---|---|
| **UI structure change** | selector never resolves; `LocatorResolutionError`; DOM genuinely differs |
| **Occlusion / timing** | element visible but not clickable; overlay in screenshots; passes on retry |
| **Navigation race** | "Execution context was destroyed"; page reloaded mid-action |
| **Env / auth** | login page, permission error, wrong `BASE_URL`, missing secret |
| **Real bot failure** | UI worked fine; the bot's *response* is wrong |
| **Stale artifact** | the "evidence" predates this run |

Misclassifying env/auth as a bot failure is the most common error here and it
sends people to the wrong repo.

---

## OUTPUT FORMAT

```
FAILURE TRIAGE
──────────────
TEST      : [nodeid]
REPORTED  : [the message the test printed]
ACTUAL    : [what really happened, or "unconfirmed — needs logging"]
BUCKET    : [one of the six above]
EVIDENCE  : [log line / screenshot pair / timestamp check — what you actually looked at]
CONFIDENCE: [confirmed / probable / speculative]

NEXT      : [smallest next step — usually one log line, not a fix]
```

**State confidence honestly.** If the real exception was swallowed, the correct
answer is "unconfirmed — add logging first", not a plausible guess presented as
a diagnosis. Do not edit page objects to "fix" a failure until the actual error
has been surfaced and the approach agreed.
