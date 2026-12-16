# Blueprint: okta-one-web-ui-logged-out

## 1. Header

- Request: "write UI test cases for okta one" (batch 1 of 2: chat web app, `frontend/`)
- Label: Expectations transcribed from source (main @32581a4) and confirmed by Nikhil Singh in Claude Code on 2026-11-04
- Dev repo: `.` at `32581a4` (Merge pull request #1210 from atko-bt/BTGAI-4191-pin-udp-rag-actions-column)
- Environment: uat, `https://one.uat.atko.ai` (env var `OKTA_ONE_WEB_BASE_URL`)
- Auth: logged out only (`ui_auth: none`). No secrets are loaded.
- Date: 2026-11-04

## 2. Source evidence

| Item | Source |
|---|---|
| Login page content | `frontend/src/components/LoginForm/LoginForm.tsx:26-59` |
| Page title | `frontend/src/app/layout.tsx:7-10` |
| Error messages | `frontend/src/components/LoginError/LoginError.tsx:11-24` |
| Redirects, public paths | `frontend/src/middleware.ts:15-59` |
| Login hand-off | `frontend/src/app/api/auth/login/route.ts:21-40` |
| Logout | `frontend/src/app/api/auth/logout/route.ts:62-67` |
| Callback | `frontend/src/app/api/auth/callback/route.ts:49-57` |

Every deployed string may differ if uat runs an older release than main. A mismatch is reported as possible version drift.

## 3. Requirement matrix

| ID | Type | Source evidence | Existing coverage | Planned cases and assertions | Status |
|---|---|---|---|---|---|
| REQ-01 | ui | LoginForm.tsx, layout.tsx | Jest component tests only | title, logo alt, tagline, button | ready to generate |
| REQ-02 | ui | LoginError.tsx:11-13 | Storybook story | `?error=missing_params` message | ready to generate |
| REQ-03 | ui | LoginError.tsx:14-15 | Storybook story | `?error=server_error` message | ready to generate |
| REQ-04 | ui | LoginError.tsx:18-24 | none | fallback message for unknown error | ready to generate |
| REQ-05 | ui | LoginForm.tsx | none | no error message without `error` | ready to generate |
| REQ-06 | ui | middleware.ts:29-59 | one weak middleware test | 6 paths end on `/login?next=<path>` | ready to generate |
| REQ-07 | ui | login/route.ts:21-40 | Jest route tests | redirect to another host, not followed | ready to generate |
| REQ-08 | ui | logout/route.ts:62-67 | Jest route tests | redirect to `/login`, cookie expired | ready to generate |
| REQ-09 | ui | callback/route.ts:55-57 | Jest route tests | redirect to `/login?error=missing_params` | ready to generate |
| REQ-10 | ui | callback/route.ts:49-51 | Jest route tests | 200 JSON `ok: false` | ready to generate |
| REQ-11 | ui | middleware.ts:15-25 | none | 2 assets return 200, no redirect | ready to generate |

## 4. Source observations

Reported only, not asserted.

- `frontend/src/app/api/login/route.ts` is a dummy POST with a 1 s delay and looks like dead code.
- `/slack/connected` is not in the middleware public paths, so a logged-out visit goes to `/login`.
- `src/middleware.test.ts` has a single test and `MarkdownRenderer.test.tsx:7` and `stream/route.test.ts:93` assert only `toBeTruthy()`.
- Redirect targets are built from `NEXT_PUBLIC_BASE_URL`, so a wrong value on the deployed environment would send users to the wrong host.

## 5. Not demonstrated

- Any logged-in page (chat, threads, connectors, tickets). A real Okta login is needed.
- Real Okta authentication. REQ-07 checks only the hand-off host.
- dev and prod environments, and mobile viewports.
- Tests for REQ-08 to REQ-10 use the browser's request API, not page rendering, so they have no screenshots.

## 6. Latest results

2026-11-04, re-run by the user outside the sandbox against uat after the fixes. 17 tests: **17 passed**, 0 failed, 0 errors. Disagreements: none.

- The first run had REQ-08 failing (`headers_array` is a property in Playwright Python) and two REQ-11 teardown errors (screenshot of a raw SVG timed out). Both are fixed in the generated files and now pass.
