# Coverage map: okta-one UI (commit 32581a4)

Scope: UI projects only. Backend, db and CLI projects were not scanned.

## frontend (Next.js 16, https://one.<env>.atko.ai)

| Area | Types | Gap | Blocked | Effort |
|---|---|---|---|---|
| fe-login-page: login content, `?error=` messages | ui | deployed login page untested | no | S |
| fe-auth-redirects: protected routes to `/login?next=` | ui | one weak middleware test | no | S |
| fe-login-click: Continue with Okta leads to Okta host | ui | hand-off untested | assert host only | S |
| fe-auth-endpoints: logout, callback, public assets | ui | deployed behaviour untested | no | S |
| fe-logged-in: chat shell, threads, connectors, tickets | ui | none on deployed envs | real Okta login needed | L |

## Studio/apps/web (Next.js, next-auth, https://studio.one.<env>.atko.ai)

| Area | Types | Gap | Blocked | Effort |
|---|---|---|---|---|
| st-signin-page: sign-in content and titles | ui | one mocked test | no | S |
| st-auth-redirects: routes to `/signin?returnTo=` | ui | no browser test | no | M |
| st-returnto-sanitisation: unsafe returnTo falls back to `/` | ui | browser behaviour untested | no | S |
| st-signin-click: Continue with Okta leads to Okta host | ui | hand-off untested | assert host only | S |
| st-logged-in: dashboard, skills, tools, UDP RAG, datasets, observability | ui | never run on deployed envs | real Okta login needed | L |

## Notes

- Existing Playwright suites use fake or forged sessions, so they only work on localhost. Most Studio specs `test.skip` anywhere else.
- Generated tests use their own config driven by a base-URL env var and start no servers.
- Studio: unauthenticated `/api/*` (other than `/api/auth`) redirects with 302 HTML, not 401. `/api/health` also redirects when logged out.
