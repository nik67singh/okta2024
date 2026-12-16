# Running and reporting

## Syntax check (no import, no bytecode)

```bash
"$PYTHON" -I -c "import ast,sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" <generated file>
```

## Isolated pytest command

Run from `paths.run_dir`, so the developer code is importable the same way its own tests import it:

```bash
cd "<run_dir>"
env -u PYTEST_ADDOPTS -u PYTEST_PLUGINS -u PYTHONPATH -u PYTHONSAFEPATH \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <ENV_VARS_THE_MODULE_NEEDS_AT_IMPORT> \
  "$PYTHON" -B -m pytest \
  -c "<CONFIG>" --rootdir "<ROOTDIR>" \
  -o addopts= --noconftest --import-mode=importlib -p no:cacheprovider \
  -o junit_family=xunit2 --junitxml "<report_dir>/junit-<run>.xml" -q \
  <existing test files from the intake> <generated files for this run>
```

| Placeholder | Value |
|---|---|
| `<CONFIG>` | the pytest config in `run_dir` (`pytest.ini`, or `pyproject.toml` / `tox.ini` / `setup.cfg` with a pytest section) if there is one; otherwise `${CLAUDE_SKILL_DIR}/scripts/pytest-isolated.ini` |
| `<ROOTDIR>` | the closest common parent of `run_dir` and the generated tests folder, so test IDs show which repo each file is in |
| `<run>` | `auto` for unit + in-process API, `live` for live API. UI uses its own command and `junit-ui.xml` (see `references/ui-tests.md`). |

Why each part is there:
- `python -m pytest` from `run_dir` puts `run_dir` on `sys.path`; `--import-mode=importlib` doesn't change `sys.path`.
- Clearing the `PYTEST_*` and `PYTHON*` variables means inherited shell settings can't change what loads; `PYTHONSAFEPATH` would block the import from the current directory.
- Plugin autoload is off, so installed pytest plugins don't load. If the existing tests need one (e.g. pytest-asyncio), add only that one with `-p <name>`.
- `--noconftest` because conftests can load secrets or publish reports at session end. If the existing tests truly need a conftest, review it first. Run with it only if it has no secret, network or publishing side effects, and say so in the blueprint.
- `-B` and `-p no:cacheprovider` mean no `.pyc` or `.pytest_cache` files get written into the dev repo.

The command controls what pytest loads. **It is not a network sandbox.** Running auto tests is safe only because they are reviewed and call no network.

Run the `live` file with the same command (separate JUnit file), and only after the user confirms. Remember: if exit code 5 ("no tests collected") appears, something is wrong with the selection. Report it; don't ignore it.

## blueprint.md

Use these sections:
1. **Header:** ticket key + link, intake label, dev repo path + commit (`git -C <dev_repo> log -1 --format='%h %s'`), date.
2. **Source evidence:** file:line for each target, call sites/routes, independent declarations (annotations, specs), and drift.
3. **Requirement matrix:** `ID | type | source evidence | existing coverage | planned cases and assertions | status`.
4. **Source observations:** reported, not asserted.
5. **Not demonstrated:** what this run does not cover: unsupported test types, and live runs that were not run.
6. **Latest results:** replace this section on every run; never append. Include the exact commands, interpreter and pytest versions, counts per run, failures with requirement IDs, and disagreements.

## blueprint.json (input for the HTML report)

```json
{
  "intake_id": "dpe-123-tool-scopes",
  "title": "DPE-123: Retrieval MCP tool scopes",
  "label": "Requirements from DPE-123; expectations confirmed by <user> on <date>",
  "ticket": {"key": "DPE-123", "url": "https://oktainc.atlassian.net/browse/DPE-123", "summary": "..."},
  "project": "Okta One MCP",
  "environment": "local",
  "dev_repo": {"path": "../oktaone-mcp-server", "commit": "f94bf24"},
  "requirements": [
    {"id": "REQ-01", "type": "unit", "scenario": "...", "expected": "...", "status": "partially covered"},
    {"id": "REQ-04", "type": "api", "api_mode": "in_process", "scenario": "...", "expected": "...", "status": "ready to generate"}
  ],
  "disagreements": [{"req_id": "REQ-02", "intake_expects": "...", "source_does": "..."}],
  "observations": ["..."],
  "not_demonstrated": ["UI tests (not supported in v1)"],
  "runs": [
    {"label": "unit + in-process API", "kind": "auto", "status": "ran", "junit": "junit-auto.xml", "command": "..."},
    {"label": "live API", "kind": "live", "status": "not_run", "reason": "user declined", "junit": null}
  ]
}
```

- `runs[].junit` is relative to the folder containing `blueprint.json`.
- `status` is `ran` or `not_run`. A run that started but couldn't collect or import is `ran`, with the error described in `reason`.

## HTML report

```bash
"$PYTHON" -I "${CLAUDE_SKILL_DIR}/scripts/render_report.py" --blueprint "<report_dir>/blueprint.json" --out "<report_dir>/report.html"
```

The report is one self-contained HTML file with no external CSS or JS. It contains:
- a header with the ticket link, environment and dev repo commit,
- stat tiles and a pass/fail banner,
- disagreements and failed-test links,
- the requirement coverage table, mapped through the `REQ-xx` IDs in test names,
- the runs table with commands and not-run reasons,
- filterable per-test cards with failure text,
- source observations and the not-demonstrated list.

Tests with no `REQ-xx` in their name (existing tests run alongside) appear as "existing / unmapped".

## Failure triage

| What you see | What it is | What to do |
|---|---|---|
| A generated test has a wrong import, typo or wrong fixture | defect in the generated test | fix the generated file, rerun |
| `ModuleNotFoundError` for a third-party package, plugin missing, wrong directory | environment | `BLOCKED` for that run; report it; no `sys.path` hacks or installs |
| A correct assertion fails because the code behaves differently from the intake | `DISAGREEMENT <REQ-ID>: intake expects X, source does Y` | keep the assertion; record it in `blueprint.json` → `disagreements`; someone must decide whether the ticket or the code is wrong |
| Connection refused / proxy error on a live run | sandbox or network | `not_run` with that reason |
