# Blueprint: okta-one-studio-ui-logged-out

## 1. Header

- Request: "write UI test cases for okta one" (batch 2 of 2: Studio, `Studio/apps/web`)
- Label: Expectations transcribed from source (main @32581a4) and confirmed by Nikhil Singh in Claude Code on 2026-11-04
- Dev repo: `.` at `32581a4` (Merge pull request #1210 from atko-bt/BTGAI-4191-pin-udp-rag-actions-column)
- Environment: uat, `https://studio.one.uat.atko.ai` (env var `OKTA_ONE_STUDIO_BASE_URL`)
- Auth: logged out only (`ui_auth: none`). No secrets are loaded.
- Date: 2026-11-04

## 2. Source evidence

| Item | Source |
|---|---|
| Sign-in page content | `Studio/apps/web/src/features/signin/index.tsx:43-60` |
| Sign-in page title | `Studio/apps/web/src/app/(auth)/layout.tsx:6` |
| Redirect rule, public paths | `Studio/apps/web/src/middleware-auth-gate.ts:6-56` |
| returnTo sanitising | `Studio/apps/web/src/features/signin/index.tsx:18-21`, `Studio/apps/web/src/lib/safe-navigation-url.ts` |
| Connect URL | `Studio/apps/web/src/features/signin/signin-callback-url.ts:12-15` |

Every deployed string may differ if uat runs an older release than main. A mismatch is reported as possible version drift.

## 3. Requirement matrix

| ID | Type | Source evidence | Existing coverage | Planned cases and assertions | Status |
|---|---|---|---|---|---|
| REQ-01 | ui | (auth)/layout.tsx:6 | none | title 'Okta One Studio - Sign In' | ready to generate |
| REQ-02 | ui | signin/index.tsx:43-60 | `signin.spec.ts` (mocked session) | logo alt, tagline, button | ready to generate |
| REQ-03 | ui | middleware-auth-gate.ts:35-56 | unit tests only | 10 paths end on `/signin?returnTo=<path>` | ready to generate |
| REQ-04 | ui | middleware-auth-gate.ts:50 | unit tests only | query string kept in returnTo | ready to generate |
| REQ-05 | ui | middleware-auth-gate.ts:35-56 | none | unknown path goes to sign-in, no 404 | ready to generate |
| REQ-06 | ui | middleware-auth-gate.ts:6-27 | none | sign-in asset returns 200, no redirect | ready to generate |
| REQ-07 | ui | signin/index.tsx:18-21, safe-navigation-url.ts | unit test of the helper | `//evil.com` and `https://evil.com` give `return_to=/` | ready to generate |
| REQ-08 | ui | signin-callback-url.ts:12-15 | none | `/tools` is kept as `return_to=/tools` | ready to generate |
| REQ-09 | ui | signin/index.tsx:54-58 | none | navigation to a different host, blocked | ready to generate |

## 4. Source observations

Reported only, not asserted.

- Logged-out `GET /api/health` redirects to `/signin` instead of answering 200, because it is not in the public paths. This may matter for uptime checks.
- Unauthenticated `/api/*` requests (other than `/api/auth`) get a 302 HTML redirect, not a 401.
- Most Studio Playwright specs `test.skip` anywhere but localhost or without `NEXTAUTH_SECRET`, so they never run against deployed environments.
- `eval-new.spec.ts:39` and `:1264` assert only `toBeTruthy()`.

## 5. Not demonstrated

- Any logged-in page (dashboard, skills, tools, UDP RAG, datasets, observability, access states). A real Okta login is needed.
- Real Okta authentication. REQ-09 only checks that the browser starts navigating to another host, and blocks it.
- REQ-07 and REQ-08 read the sign-in request that next-auth sends, assuming a form-encoded `callbackUrl`. If uat sends it differently, the failure is reported as possible drift.
- dev and prod environments, and mobile viewports.

## 6. Latest results

2026-11-04, re-run by the user outside the sandbox against uat after the fix. 19 tests: **19 passed**, 0 failed, 0 errors. Disagreements: none.

- The first run had one REQ-06 teardown error (screenshot of a raw SVG timed out). The screenshot step is now guarded and the test passes.
