# Setup: framework, AWS access, browsers

Show the parts that preflight flagged. Never run install or login commands for the user; they run them in their own terminal.

## What preflight checks

| Check | How (read-only) | If missing |
|---|---|---|
| `tdi-ai-testing` installed in the test interpreter, ≥ 0.9.0 (an editable checkout reports 0.0.0 and is accepted) | package metadata in a separate `python -I` process; the package is not imported | **BLOCKED**: show "Install the framework" below and wait |
| Declared in the repo (requirements*, pyproject, uv.lock, poetry.lock, Pipfile, Dockerfile) | text search, skipping virtualenvs and node_modules | tell the user; add `requirements-tests.txt` to exports |
| Extras: `regression-tests` (Playwright, pytest-playwright, pyotp), `services` (mcp) | presence of those packages | UI tests need `regression-tests` |
| CLIs: `aws`, `ocm`, `jf`, `uv`, `git` | `PATH` lookup | `ocm` is needed for JFrog access |
| AWS profile `okta-bt-ia-devprod-cicd` | `aws configure list-profiles` (names only) | highlight: secret-based tests will be `not_run` |
| Playwright browsers | `~/Library/Caches/ms-playwright`, `~/.cache/ms-playwright`, `$PLAYWRIGHT_BROWSERS_PATH` | UI tests need `playwright install chromium` |
| Framework helpers (`fixtures`, `okta_web_login`, `credentials`, clients, ...) | file names in the package metadata; for an editable checkout, its source folder | generate the missing ones into the tests folder (`ui-tests.md`, "Missing helpers") |
| Sandbox: `SBX0`, profile, Secrets Manager route, each `--host` | env vars (route by name only) and `nono why --self --json --host <h>` | see "Sandbox" below |

Not checked by preflight:
- **Whether the AWS SSO session is valid.** That needs a network call; ask the user, or run `aws sts get-caller-identity --profile okta-bt-ia-devprod-cicd` only with their OK.
- **Network reach outside the sandbox** (VPN, proxies). Inside sbx0, preflight checks it per host.

## Install the framework (local)

1. **One-time access.**
   - **JFrog Artifactory** (TDI): follow the setup doc, [Pulling tdi-ai-testing from TDI Artifactory (JFrog) — local setup](https://oktainc.atlassian.net/wiki/spaces/~712020568f4bb943304ee19c5a123ae40922f8/pages/1037075137/Pulling+tdi-ai-testing+from+TDI+Artifactory+JFrog+Local+Setup).
   - **AWS account `okta-bt-ia-devprod-cicd` (020125249763)**, needed for test secrets. ReadOnly is enough to run tests; PowerUser only to edit secrets. Request it in #BT-SRE: [BT AWS - Account Access or New Account Requests](https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/807835072/BT+AWS+-+Account+Access+or+New+Account+Requests).
2. **Install into the interpreter that runs the tests** (ideally the repo's virtualenv):
   ```bash
   ocm auth artifactory
   eval "$(ocm handler init)"
   pip install "tdi-ai-testing[regression-tests]>=0.9.0"     # add ,services for MCP clients
   playwright install chromium                                # UI tests only
   ```
3. **Declare it for the team.** Add `tdi-ai-testing[regression-tests]>=0.9.0` to the repo's test requirements file. The JFrog index is configured by `ocm`, not written into the file.
4. **Before secret-based tests:** `aws sso login --profile okta-bt-ia-devprod-cicd`

Then tell Claude "done", and preflight runs again.

## Sandbox (Okta sbx0)

The terminal `claude` runs inside sbx0, and on Okta laptops that's mandatory. The default `general` profile blocks the UAT app hosts, the Okta sign-in hosts, AWS, and all of `~/.aws`. So live UI/API runs and secret loading fail there. (The VS Code extension, launched normally, is not sandboxed.)

For end-to-end runs, use the opt-in **e2e** profile. Tell the user these steps; never run them for them:

1. **Create `~/.config/nono/profiles/e2e.jsonc`** on the host, then run `nono profile validate e2e`:
   ```jsonc
   {
     "meta": { "name": "e2e", "description": "general + UAT apps, Okta sign-in, signed Secrets Manager route" },
     "network": {
       "allow_domain": ["one.uat.atko.ai", "api.one.uat.atko.ai", "studio.one.uat.atko.ai",
                        "studio-api.one.uat.atko.ai", "ooo-ai.oktapreview.com", "login.okta.com",
                        "op3static2.oktacdn.com"],
       "credentials": ["aws_sm_usw2"],
       "custom_credentials": {
         "aws_sm_usw2": {
           "upstream": "https://secretsmanager.us-west-2.amazonaws.com",
           "aws_auth": { "profile": "okta-bt-ia-devprod-cicd", "region": "us-west-2", "service": "secretsmanager" },
           "endpoint_rules": [{ "method": "POST", "path": "/" }],
           "rate_limit": { "requests_per_minute": 30, "burst": 5 }
         }
       }
     }
   }
   ```
2. **On the host:** `aws sso login --profile okta-bt-ia-devprod-cicd`.
3. **Start the session:** `sbx0 --extends e2e claude`.

How it works:
- nono signs Secrets Manager calls **on the host**, so `~/.aws` stays unreadable inside the sandbox.
- The framework's `load_test_credentials` sees `SBX0=1` and calls the route through `AWS_SM_USW2_BASE_URL`. To use a different variable name, set `TDI_SECRETS_ENDPOINT_ENV`.
- Chromium gets `--no-sandbox`.

Trade-offs to tell the user:
- The route can't be limited to `GetSecretValue`: while the session runs, any Secrets Manager call in that account/region is possible, rate-limited.
- Add other environments' hosts (dev, prod) only when needed.

After restarting, re-run preflight with `--host`. Every host should be `allowed`, and the secrets route should be `yes`.

## Install in CI (GitHub Actions)

The job needs `permissions: id-token: write`:

```yaml
- uses: jfrog/setup-jfrog-cli@v5
  env: { JF_URL: https://artifactory.atko.biz }
  with: { oidc-provider-name: github-atko-bt, oidc-audience: https://artifactory.atko.biz, disable-auto-build-publish: true }
- run: jf pipc --repo-resolve=python && jf pip install -r requirements.txt
```

AWS access in CI comes from the repo's `aws_config_data` secret, as in `tdi-regression-tests-ai-agents`.

## Framework facts that matter for generated tests

- Its pytest plugins only add fixtures: `tdi_services` (`service_target`, `rest_client`, `mcp_client`) and, in releases after 0.11.0, `tdi_fixtures` (login, sessions, clients). The isolated run commands turn plugin autoload off, so load the fixtures with `-p tdi_ai_testing.pytest_fixtures`.
- In releases after 0.11.0, `tdi_ai_testing.aws.credentials.load_test_credentials` returns only the keys asked for and never writes `os.environ`. Prefer it over the helper below.
- `SecretManagerHelper.load_secrets_to_env([name])` copies **every** key of the secret into `os.environ`, replacing values already set. Give generated tests' own settings names that won't collide (e.g. `OKTA_ONE_WEB_BASE_URL`).
- A bad `AWS_PROFILE` makes `SecretManagerHelper()` raise `ProfileNotFound`. Wrap the call and skip with a clear reason.
- The helper prefers `AwsSSOProfileName` over `AWS_PROFILE`. Set both explicitly in run commands.
- The framework does not load the target repo's `.env`, and generated tests must not either.
