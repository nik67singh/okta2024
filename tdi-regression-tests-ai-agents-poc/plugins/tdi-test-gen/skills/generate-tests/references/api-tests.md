# API / integration tests

There are two modes, written to **separate files**:

| Mode | What it calls | Runs |
|---|---|---|
| `in_process` | The app object inside the test process (ASGI/WSGI), no network | automatically |
| `live` | A deployed environment over HTTP | only after the user confirms |

Use only HTTP and test libraries already installed in the chosen interpreter. Check with `"$PYTHON" -c "import importlib.metadata as m; print(m.version('<pkg>'))"`. Never install anything. Prefer whatever the repo's own API tests already use.

## In-process (`test_<id>_api.py`)

1. **Build the app the way the repo's tests do.** Look for an app factory (`create_app()`), a module-level `app`, or an MCP server object (`FastMCP(...).streamable_http_app()`). If importing the module has heavy side effects (DB engines, `load_dotenv()`, cloud clients at import), follow the repo's own test conftest approach: env defaults, patching the engine factory. If that isn't possible without the full dependency stack, mark the requirement `blocked` and say why.
2. **Client:** prefer the synchronous `starlette.testclient.TestClient(app)` (also works for FastAPI). Use `with TestClient(app) as client:` only when the requirement needs the app's lifespan/startup (for example, MCP streamable-HTTP sessions need `session_manager.run()`); otherwise skip heavy lifespans. Use `httpx.ASGITransport` only if the repo already does, and then load only the async plugin the repo uses (`-p anyio` or `-p pytest_asyncio`).
3. **Assertions:** the status code **and** the meaningful part of the response: content type, JSON fields, error codes, headers named in the requirement. For error cases, assert the documented error shape, not just "not 200".
4. **Patch only boundaries:** downstream HTTP calls, databases, caches, clocks. Never patch the route handler or the logic the requirement is about.
5. Requirement-based test IDs and names, as for unit tests.

## Live (`test_<id>_api_live.py`)

1. **Base URL from an env var** named in the intake (`api.live.base_url_env`), defaulting to `api.live.default_base_url`:
   ```python
   BASE_URL = os.environ.get("<BASE_URL_ENV>", "<default_base_url>").rstrip("/")
   ```
2. **Auth:**
   - `none`: send no credentials.
   - `bearer_env`: read the token from `os.environ["<token_env>"]` at test time; if it's missing, call `pytest.skip("<token_env> not set")` with that reason.
   - `session` (Okta One chat / Studio, preflight `okta_one_client` / `studio_client`): use the framework fixtures `okta_one_client` / `studio_client`. They log in without a browser as the shared test user, and log in again once on a 401. Run with `-p tdi_ai_testing.pytest_fixtures` and the session loop-scope options from `ui-tests.md`. Read-only calls (`me()`, `is_authenticated()`, `api("GET", ...)`) need no extra confirmation. `okta_one_thread`, `send_message` and `ask` **create data** and need the step-6 "yes".

   Never write a token or session cookie into a file.
3. **Safe requests only by default:** GET/HEAD, or the unauthenticated rejection checks a requirement asks for (for example, POST without a session must return 401/403/redirect). Any request that changes data in the environment needs its own explicit "yes" in the step-6 run confirmation.
4. **Timeouts on every request** (e.g. `timeout=15`) and `allow_redirects=False` when the requirement is about auth redirects.
5. **No suite conftests:** live files must not inherit conftests that load secrets, log in, or publish reports (e.g. Okta One's `smoke/conftest.py`). Run them with `--noconftest`. Framework fixtures are loaded with `-p`, so they still work.
6. **Assertions:** status code sets taken from the intake (e.g. `in (401, 403, 302, 303, 307, 308)`), plus the response-body checks the requirement names. Include the URL and status in assertion messages.

Reference pattern (unauthenticated rejection probe):
`tdi-regression-tests-ai-agents/bot_tests/okta_one/smoke/test_api_smoke.py` (POST without a cookie → 401/403/redirect, or 200 without a `thread_id`).

## Sandbox note

Inside Okta's sbx0 sandbox (profile `general`), outbound HTTP is limited to an allowlist. Deployed app hosts such as `one.uat.atko.ai` are **not** on it, and neither is AWS. Before a live run, check preflight's `--host` results and tell the user. They can:
- restart with the e2e profile (`setup.md`, "Sandbox"): app hosts, Okta sign-in and a signed Secrets Manager route,
- for a logged-out probe only, add the domain to `~/.config/nono/profiles/user.jsonc` or run `sbx0 request domain <host>` on the host, or
- run the live file outside the sandbox.

If the run fails with a proxy or connection error, record it as `not_run: blocked by sandbox network policy`, not as a test failure.
