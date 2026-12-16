# Studio Playwright tests

TypeScript UI checks for Dev Studio. The tests use the current dashboard and
`/coworker-skills?owner=mine` view observed through Chrome DevTools.

The [Studio test plan](TEST_PLAN.md) maps the current checks and planned rollout.
The [400-case inventory](TEST_CASE_INVENTORY.md) contains the detailed test designs;
the current tests cover selected parts of those cases.

## Local setup

From this directory:

```bash
npm ci
npx playwright install chromium
npm run typecheck
npm test
```

The project loads `../config/.env` with `dotenv`. Set `TEST_USER_EMAIL` and
`TEST_USER_PASSWORD` there, or export them in the shell. Quote password values
containing `#` so both Node and Python dotenv parsers retain the full value.
The ignored env file stays local. When either credential is absent, the setup
reads `Okta_One_Studio_DEV_Credentials` from AWS Secrets Manager using
`AWS_PROFILE` and `AWS_REGION` if set, otherwise the AWS default credential
chain. Secret values and session cookies are never written to test output.

## Local chat checks

With the Studio web app running at `http://localhost:3001/`, run:

```bash
npm run test:local-chat
```

These tests use the configured account against the local app. They verify its
real chat access gate, then use browser-only access and Dex responses to check
Builder skill selection and blank-send behavior. A third check verifies that a
browser-only Skill SME role change cannot bypass the local server's gate. The
local tests are separate from the Dev suite and do not create chat threads.
On 2026-11-08 the configured account was `any_user` with `chat:use` denied, so
a live chat response and a real SME session could not be validated locally.

## Checks

- `npm run test:canary`: dashboard link to My Coworker Skills; verifies the
  ownership filter, listing controls, pagination, and a rendered skill row.
- `npm run test:inventory`: follows every page of the filtered list and checks
  the unique skill links against the displayed row total.
- `npm test`: 65 active checks and two paused dashboard fixture cases. The Dev
  checks cover dashboard counts, status links and quick actions; skill browse,
  authoring, editing, and cleanup; anonymous route protection and role
  validation; digital coworker listing and unsaved preview; and Tools grouping,
  credential redaction, unsafe destination rejection, and registration guidance.
  Chat checks cover the Builder selection shell and assumed Skill SME's
  restricted shell and Reviewer API validation with controlled Dex responses.
  Nine role tests assume Owner, Skill SME, or Any authenticated user and restore
  Super Admin. Controlled checks cover loading, empty and error recovery for
  dashboard, coworker, skill, and Tools lists. Dashboard accessibility checks
  cover keyboard use and reduced motion. The axe audit is paused while Dev
  status links and chart SVGs have known accessible-name findings. These are
  targeted slices of the inventory, not full coverage of all 400 designs.

Each active test has one priority tag from the inventory: `@p0` (25 tests), `@p1`
(36 tests), or `@p2` (3 tests). Four `test.fixme` checks are paused; see
[PAUSED_TESTS.md](PAUSED_TESTS.md) and `tests/dashboard-pending.spec.ts`.
A test covering multiple inventory IDs uses the
highest priority among them. The tag selects that test; it does not mean the
whole inventory case is complete. Run all priorities by default, or select one
tier from this directory:

```bash
npm run test:priority                 # all priorities (same selection as npm test)
npm run test:priority -- p0           # P0 only
npm run test:priority -- p1           # P1 only
npm run test:priority -- p2           # P2 only
npm run test:priority -- p0 --headed  # P0 with a visible browser
```

The existing `npm run test:p0`, `test:p1`, and `test:p2` shortcuts also work.
The priority command forwards other Playwright options, such as `--project` and
`--list`. The paused `test.fixme` cases are reported as skipped.

The inventory defines 88 coworker
skill cases across browse, create, edit, and lifecycle. Assume Role keeps the
same real identity, so the role tests cannot establish separate co-owner or
non-owner access. Dev currently allows `skill:create` in the access policy for
the assumed Skill SME and Any authenticated user roles. Assumed Owner can open
owned and unowned skill details, but Edit and Add co-owners are enabled only for
an owned draft; an unowned edit URL shows a permission alert. The Skill SME
shell redirects list, detail, create, and edit URLs to chat. The Any
authenticated user role has an empty Mine list, can view a direct skill detail
and open the create form, and gets an edit permission alert. The tests record
these actual Dev behaviors and do not claim an API create denial from hidden
navigation.

The create/edit check uses a unique `[e2e-test] - ` name and deletes only the
draft it created through the authenticated Studio API. It opens that draft's
detail view, enters Edit, runs the utterance collision check, updates one
utterance, reruns the check, saves, and verifies persistence. Studio may add
more utterances during creation, so the test checks the ten submitted texts.
To also exercise adding a co-owner, set `STUDIO_TEST_CO_OWNER_EMAIL` to an
approved Dev directory user with an `@okta.com` address. The test selects that
user in Studio, saves the draft, verifies the owner in the API response, and
deletes the draft. Without this setting, the co-owner step is not exercised.

The login setup follows Studio's Auth.js/Okta flow and stores all session cookie
chunks in `../reports/studio-auth-state.json`. Reports, screenshots, traces, and
the storage state are ignored by Git. HTML and JUnit reports are written under
`../reports/`. The Studio GitHub Actions workflow runs the hourly canary and
daily full suite against Dev. Its reports are available as CI artifacts.
The full suite serializes role assumption and verifies the real Super Admin role
is restored. Do not run another local suite with this same account while the
persona checks are in progress.

The [dedicated Dockerfile](Dockerfile) builds a Node-only post-deploy gate:

```bash
docker build -f studio-playwright/Dockerfile -t studio-playwright:dev .
docker run --rm -v "$PWD/reports:/app/reports" studio-playwright:dev
```

The container uses the AWS default credential chain for the Studio credentials
secret. For a local Docker run, mount your AWS configuration and set
`AWS_PROFILE` if needed.
