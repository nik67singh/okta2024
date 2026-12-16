# UI tests (Playwright)

UI tests drive a deployed web app in a real browser, so they are **always live**. Run them only after the user confirms (step 6 of SKILL.md).

Each UI requirement has `ui_auth`:

| `ui_auth` | Meaning | Credentials |
|---|---|---|
| `none` | Pages a logged-out user sees (login page, error pages, redirects), or a fake/tampered cookie | none |
| `shared_session` | A logged-in page using the cached session for the shared test user (framework fixture, or the QA repo's helper) | yes, loaded at test time |
| `dedicated_login` | A test that would break the shared session (e.g. logout) does its own fresh login | yes, loaded at test time |

## Files

Write both into `<tests_dir>/<intake_id>/`:
- `conftest.py`: fixtures for this folder only.
- `test_<intake_id_with_underscores>_ui_live.py`: the tests.

The run uses `--confcutdir <that folder>`, so **no other conftest is loaded**. Existing UI conftests often patch the browser, write their own reports or load secrets as autouse fixtures.

## Framework fixtures (preflight `fixtures=yes`)

Use these instead of writing browser, login or secret code. The generated `conftest.py` then holds only what is specific to this batch (page-level helpers, test data), and nothing is imported from the QA repo.

| Fixture | Use for |
|---|---|
| `tdi_page` / `tdi_context` | `ui_auth: none` (fresh logged-out context per test) |
| `okta_one_page`, `studio_page` | `ui_auth: shared_session` (one real login per run, reused; never logs out) |
| `okta_one_credentials`, `studio_credentials` + `tdi_browser` | `ui_auth: dedicated_login`: own context, then `await okta_web_login(page, okta_one_app, creds)` from `tdi_ai_testing.ui` |
| `okta_one_app`, `studio_app` | host, sign-in path and cookie name for `TEST_ENV` (URL checks, cookie assertions) |
| `tdi_screenshot` | `await tdi_screenshot(page, "<test-id>")` in a `finally` block (rule 6) |

- The credentials fixtures **skip** with the reason when AWS access is missing, so tests don't need their own wrapper.
- Secrets default to `Okta_One_<ENV>_Credentials` / `Okta_One_Studio_<ENV>_Credentials`. Override them with `OKTA_ONE_SECRET_NAME` / `STUDIO_SECRET_NAME`, and hosts with `OKTA_ONE_WEB_BASE_URL` / `STUDIO_WEB_BASE_URL`.
- Accessibility: `tdi_ai_testing.ui.accessibility.scan_page` + `assert_no_violations`.
- Locators that may drift: `tdi_ai_testing.ui.self_healing.resolve_locator`. AI healing stays off (it's off unless `TDI_SELF_HEAL=1`; never set that in generated runs).

## Missing helpers

If a test needs a helper the framework doesn't have (preflight `missing_helpers`, or a project with no preset, such as a new app's login):

1. **Generate it** into `<tests_dir>/<intake_id>/helpers/<name>.py`, in the framework's style: small functions, env-var names only, no secrets in messages. Import it from the batch conftest.
2. **Write `<tests_dir>/<intake_id>/helpers/UPSTREAM.md`**: what the helper does, the framework module it belongs in (e.g. `tdi_ai_testing/ui/web_login.py` for a new `OktaWebApp` preset), and the unit tests to add with it.
3. **Tell the user** in the step-7 summary that it is a candidate for the framework, so the next release can drop the local copy.

Never copy a helper out of the QA repo into the tests folder when the framework already has it.

## Rules

1. **Async Playwright + pytest-asyncio**, loaded explicitly with `-p pytest_asyncio.plugin` and session loop scope. Headless by default. Inside sbx0, Chromium needs `--no-sandbox`: `tdi_browser` adds it; your own launches use `tdi_ai_testing.sandbox.chromium_launch_args()`.
2. **No framework fixtures?** Reuse the target QA repo's helpers (login helper, cookie/session manager, page objects) instead of writing new login code. Import them from the repo root; the run starts there.
3. **No AI self-healing.** If a reused QA-repo page object finds elements through a self-healing resolver (for example `resolve_locator(..., heal=True)` that calls an LLM when every selector misses and writes a committed selector cache), patch the name the page object imported to pass `heal=False`. Do this in a session fixture of the generated conftest. The framework's copy needs no patch: healing is off unless `TDI_SELF_HEAL=1`. A missing element must fail the test, not call a model or change repo files.
4. **Locators from the frontend source.** Prefer `get_by_role(..., name=...)`, then exact visible text, then stable attributes (`name`, `placeholder`, `aria-label`). Record each expected string's source `file:line` in the blueprint. Remember the deployed environment may run an older release than the dev repo's main branch. A mismatch on a string is reported as possible version drift, not edited away.
5. **Fail, never skip,** when an expected element is missing. `pytest.skip` is only for a missing prerequisite the user knows about (for example, no AWS session for authenticated tests), with that reason.
6. **A screenshot per test.** Save it to `<report_dir>/screenshots/<test-id>.png` (full page, in a `finally` block) and call `record_property("screenshot", "screenshots/<test-id>.png")`. The HTML report embeds it.
7. **Credentials:**
   - Load them only in the fixtures that need them (authenticated tests): the framework's credentials fixtures, or else the QA repo's existing secret helper. The env var named by `ui.secret_name_env` selects the secret.
   - Never print credentials, put them in assertion messages, or write them to files. Assertion messages may show URLs and page text, but not passwords.
   - Unauthenticated tests must not trigger the secret fetch.
8. **Shared test user safety:**
   - `shared_session` tests reuse one cached session and never log out.
   - `dedicated_login` tests run **last** in the file, one at a time (no xdist), with their own browser context.
   - At most one fresh login per run.
9. **Never submit data** (send a chat message, create or delete records) unless a requirement explicitly asks for it and the user confirmed that in step 6. Typing into an input without submitting is fine.
10. **URL checks:** compare `urlparse(page.url)` parts (host, path, query) rather than substrings. For example, `"login" in url` also matches the app's own `/api/auth/login`.
11. Requirement-based test names and IDs, as for the other types.

## Run command (from the QA repo root)

```bash
env -u PYTEST_ADDOPTS -u PYTEST_PLUGINS -u PYTHONPATH -u PYTHONSAFEPATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  <SECRET_SELECTOR_ENV>=<env> <AWS_PROFILE_VARS> \
  "$PYTHON" -B -m pytest -c "${CLAUDE_SKILL_DIR}/scripts/pytest-isolated.ini" --rootdir . \
  --confcutdir <tests_dir>/<intake_id> -p pytest_asyncio.plugin -p tdi_ai_testing.pytest_fixtures \
  -o asyncio_mode=auto -o asyncio_default_fixture_loop_scope=session -o asyncio_default_test_loop_scope=session \
  -o addopts= -p no:cacheprovider -o junit_family=legacy --junitxml <report_dir>/junit-ui.xml -q \
  <tests_dir>/<intake_id>/test_<id>_ui_live.py
```

- `junit_family=legacy` is required for UI runs: pytest drops `record_property` data (the screenshot paths) from JUnit XML under `xunit2`, and the report could not embed the screenshots.
- Drop `-p tdi_ai_testing.pytest_fixtures` when the framework has no `fixtures` (0.11.0 and earlier; the helpers ship in the release after 0.11.0).
- Running from the repo root with `python -m` makes the QA repo's packages (e.g. `bot_tests.*`) importable.
- If the QA repo's secret helper prefers a different profile variable over `AWS_PROFILE` (the TDI helper reads `AwsSSOProfileName` first), set both explicitly, so a stray `.env` value can't redirect the run.

## Prerequisites to tell the user before an authenticated run

- A valid AWS SSO session, which **the user** creates (`aws sso login --profile <profile>`). Never run it for them, and never read `~/.aws`.
- Network access to the app host, its identity provider and AWS Secrets Manager. Inside sbx0 this needs the e2e profile (`setup.md`, "Sandbox"); preflight's `--host` check shows what is blocked.
- If the session or network is missing, record the run as `not_run` with the reason.
