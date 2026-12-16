# Okta One Studio test plan (Dev)

## Purpose and status

Plan the Studio TypeScript Playwright work using the [400-case source inventory](TEST_CASE_INVENTORY.md), inspected against `atko-bt/okta-one` commit `f1d7fc30` on 2026-11-02. That inventory is a **design backlog**, not a passing test report. Recheck the current Studio UI, API contracts, policies, and data before implementing each case.

This repository currently has **65 active checks** and **two `test.fixme` dashboard cases** in [`tests/`](tests/). Active checks touch **67 of the 400 inventory IDs**; those IDs remain partial until all documented steps, personas, and proof modes are verified. The other **333 IDs** have no active check yet. The inventory includes **88 coworker skill cases** across browse, create, edit, and lifecycle. Active tests have 25 `@p0`, 36 `@p1`, and 4 `@p2` tags; the two paused tests add one `@p0` and one `@p1`. A composite test uses the highest priority among its cited inventory IDs. The authoring check creates a uniquely named draft, opens and edits it, checks utterance collisions, moves it to Staging and back to Draft, verifies dashboard counts, and deletes only that draft. Optional co-owner coverage requires `STUDIO_TEST_CO_OWNER_EMAIL` to name an approved Dev user. The global setup authenticates one Super Admin service account; Assume Role changes its effective permissions but does not supply a separate Builder or Reviewer identity. The workflow runs only against **Dev**.

The `@persona` tests use the real Dev account menu to assume Owner, Skill SME, and Any authenticated user. They assert the access response and route behavior, then revert the account to Super Admin, including a teardown fallback. The assumed Owner retains this identity's real ownership. It can view owned and unowned details, but Edit and Add co-owners are enabled only on its owned draft; an unowned edit URL shows a permission alert. Skill SME has no inherited ownership and its list, detail, create, and edit URLs redirect to the restricted chat shell. The assumed Any authenticated user has an empty Mine skill list but can view a direct detail, open create, and receives a permission alert on edit. Dashboard personal counts remain tied to the signed-in account when it assumes another role. On the inspected Dev policy, `skill:create` is allowed for both Skill SME and Any authenticated user. These are current policy observations, not proof of a create API denial or of another person's access. Separate real identities remain necessary for cases explicitly comparing different people's ownership or conversation data; the current role checks do not depend on them.

## Coverage to build

| Area (case prefix) | P0 | P1 | P2 | Total | Main proof |
| --- | ---: | ---: | ---: | ---: | --- |
| Auth, navigation, roles (`AUTH`) | 16 | 9 | 1 | 26 | Real identity and authorization |
| Dashboard (`DASH`) | 3 | 10 | 1 | 14 | Personal counts and drilldowns |
| Digital coworkers (`DCW`) | 6 | 12 | 2 | 20 | Role-specific list and admin writes |
| Skill browse (`SKB`) | 3 | 11 | 2 | 16 | Ownership, filters, detail, actions |
| Skill create (`SKC`) | 5 | 22 | 3 | 30 | Five-step authoring and validation |
| Skill edit (`SKE`) | 14 | 10 | 0 | 24 | Draft editing and review |
| Skill lifecycle (`SKL`) | 15 | 3 | 0 | 18 | Promotion, clone, activation, deactivation |
| Reviewer roster (`REV`) | 5 | 5 | 0 | 10 | Grant and revoke behavior |
| Tools (`TOL`) | 8 | 10 | 0 | 18 | Discovery, scope, admin endpoints |
| Unstructured Data (`UDP`) | 15 | 16 | 1 | 32 | Source, collection, document flow |
| Builder chat (`PLY`) | 12 | 13 | 1 | 26 | Live chat, reconnect, history |
| Shared chat feedback (`FBK`) | 8 | 11 | 1 | 20 | Feedback submission and identity |
| Datasets (`DST`) | 5 | 19 | 2 | 26 | CSV upload and data rules |
| Experiments (`EXP`) | 14 | 12 | 0 | 26 | Run, progress, results, cancel, export |
| Observability feedback (`OBF`) | 9 | 13 | 2 | 24 | Owned-skill feedback and filters |
| Chat history/downloads (`OCH`) | 15 | 13 | 0 | 28 | Scoped history and safe CSV |
| Reviewer chat (`SME`) | 13 | 5 | 0 | 18 | Restricted chat and routing pool |
| Cross-module/security (`XMD`) | 8 | 2 | 0 | 10 | Propagation and isolation |
| Accessibility/visual (`A11`) | 0 | 10 | 4 | 14 | Keyboard, layout, notification, performance |
| **Total** | **174** | **206** | **20** | **400** | 152 real browser, 101 real API authorization, 30 real integration, 85 controlled integration, 19 visual, 13 accessibility |

Each ID, persona, prerequisites, actions, expected result, cleanup, and primary proof mode is in the [inventory](TEST_CASE_INVENTORY.md). Parameterized inputs and personas can produce more executions than 400 IDs.

## Implementation order

### 0. Make the current checks a reliable baseline

Keep the existing hourly `@canary` focused on a short, read-only Dev journey. Make its test data expectation explicit: the original checks assume at least one owned skill, and the inventory check assumes a stable list while it pages. The current checks use the same Super Admin service account; only role assumptions, not separate real identities, are now covered. Record the account's effective role and owned fixture IDs without logging credentials or cookies. Track all currently exercised inventory IDs as **partial** until their full assertions and personas are present.

### 1. Read-only browser regression

Implement these first with the current Builder account, then add a second real Builder account for ownership comparisons. Use fresh browser contexts, existing non-sensitive fixtures, and no shared resource mutation.

| ID | Test action and release assertion | Mode |
| --- | --- | --- |
| `AUTH-001` | Sign in to a protected URL; assert account identity, Builder shell, access response, and expected ownership. | Real browser |
| `DASH-008` | Follow each nonzero My status bucket; assert URL parameters, selected filters, and matching rows/counts. | Real browser |
| `SKB-002`, `SKB-004`, `SKB-005`, `SKB-006` | Search, combine owner/category/status filters, restore deep links, sort/page through a fixed list without missing or duplicate IDs. | Real browser |
| `SKB-009`, `SKB-011` | Open a known skill and direct detail URL; verify fields, drawer history, and return to the filtered list. | Real browser |
| `DASH-002`, `SKB-003` | Compare two real Builder contexts with owned, co-owned, and unowned skills; assert personal counts and Mine scope. | Real browser |
| `DCW-001`, `DCW-002`, `DASH-007` | Compare Builder/Admin cards and global Tools totals; verify active-skill card links and role-specific controls. | Real browser |

Run these in the daily suite after their fixtures are stable. Keep the hourly canary to one or two fast checks rather than adding the entire 400-case backlog to it.

### 2. Core authoring and permission journeys

Provision dedicated **real** Super Admin, primary/co-owner Builder, non-owner Builder, and global Reviewer test accounts. Use isolated test skills and an exact resource ledger. Implement the P0 journeys below; each must verify persisted state through a fresh context or authorized API read and clean up only its own resources.

1. **Builder authoring:** `SKC-030`, `SKE-001/007`, `SKL-001/003/008`, `XMD-001`. Create a draft with utterances, tool, collection, and co-owner; edit it; advance status; activate as Admin; verify list, routing, and ownership continuity.
2. **Ownership and revocation:** `AUTH-010`, `SKB-010`, `XMD-004/005/006`. Compare owner and non-owner read/write behavior, revoke a grant across open tabs, and reject foreign IDs at the API boundary.
3. **Reviewer chat and feedback:** `SME-001/005/011/018`, `FBK-006`, `OBF-001/020`, `OCH-001/018`, `XMD-003`. Send a safe prompt, record routed feedback, compare owner reports with unrated history, and verify private Reviewer history.
4. **Dataset and evaluation:** `DST-002`, `EXP-001/006/009/014/019/021/022/023/024`. Upload a valid CSV, start and observe a run, inspect results and download, and check rerun/cancel permissions.
5. **Connection recovery:** `AUTH-018/019`, `PLY-018`, `EXP-020`. Disconnect only an isolated browser session, verify reconnect behavior, and ensure no duplicate chat send or experiment start.

The inventory's six composed E2E journeys are in section 4 of [the source inventory](TEST_CASE_INVENTORY.md). Run mutating journeys in a dedicated Dev test tenant or isolated fixture space; serialize shared policy, grant, roster, and experiment-lock changes.

### 3. API, integration, and boundary coverage

Add real API authorization cases (`A/R`) for authentication, owner scope, role gates, and direct URL/ID attacks. A hidden button is not an authorization assertion. Add real upstream integration (`I/R`) for source indexing, workers, model/chat, and cross-account propagation only when those dependencies are healthy. Add controlled integration (`I/M`) for 500s, timeouts, malformed data, race conditions, loading, and recovery. Register interception before navigation and remove it after each test. A controlled response must never be reported as a real permission or persistence check.

Then add accessibility (`K/M`) and visual (`V/M`) cases with fixed viewports/data, keyboard and focus checks, and stable snapshots. The inventory separates these modes; the nightly/full result should report each mode separately. P0 cases with an unresolved `R/Gxx` or `N/Gxx` contract remain **needs confirmation**, not a green assertion of current behavior.

## Test architecture and data

Proposed structure, added incrementally as cases are implemented:

```text
studio-playwright/
  src/auth.ts                 # existing single-account login; extend for real personas
  fixtures/                   # persona contexts, policy snapshot, resource ledger
  test-data/                  # synthetic CSV, SVG, prompts, boundary files
  tests/
    smoke/                    # short real Dev checks (@canary)
    e2e/                      # real browser journeys (@real)
    api/                      # real identity/authorization (@api)
    controlled/               # injected errors and deterministic UI (@controlled)
    accessibility/            # keyboard, axe, responsive (@a11y/@visual)
```

- **Identity:** Use approved test accounts and the existing `.env`/Secrets Manager mechanism. The current global setup creates one storage-state file, so multi-persona cases need separate state files and contexts. Keep all state files and reports ignored; never log tokens, passwords, secret values, or conversation data.
- **Fixtures:** Seed owned/unowned skills, lifecycle states, safe tools, RAG sources, chat threads, datasets, experiments, and feedback through approved test APIs. Use `[e2e-test] - <name>-<short-id>` names and track exact created IDs plus original values. Restore or delete only those IDs.
- **Readiness:** Verify role/policy configuration, authenticated API, Dex connection, database migrations, RAG/indexing, directory, LangSmith, model, and worker before a journey that requires them. Report each unavailable dependency separately.
- **Assertions:** Prefer accessible role/label locators scoped to a row, form, or dialog; wait for specific requests or state changes. For eventual propagation use bounded polling with diagnostics. Parse downloaded CSVs and compare IDs/content, not just file existence.
- **Isolation:** Separate real and controlled suites. Do not run global role or lifecycle mutations concurrently in the shared Dev tenant. Use a new context per test even when authentication is reused.

## CI and reporting plan

The current [Dev workflow](../.github/workflows/okta-one-studio-playwright.yml) runs an hourly canary and daily `npm test` with a 20-minute job limit, one Playwright worker, and one retry in CI. The 65 active checks and two paused placeholders include the isolated draft create/edit/delete and serialized role assumption cases. `npm run test:priority` runs all priorities locally; add `-- p0`, `-- p1`, or `-- p2` to select one. As the suite grows, select tests by tags/projects or scripts so `npm test` does not accidentally turn the daily job into a 400-case run. Keep auth/read-only smoke hourly; run stable read-only and small controlled suites daily; run multi-persona, dependency-heavy, visual, and large-data suites in separate scheduled/manual jobs with suitable time limits and fixture isolation. Splitting the CI jobs is future work; the current workflow triggers remain as configured.

For each case record: **ID, priority, proof mode, persona, environment/commit, fixture version, status** (`not implemented`, `ready`, `passed`, `failed`, `blocked`, `needs confirmation`), evidence, and cleanup outcome. A retry is still a flaky first failure and should be visible in the report. Do not merge real and controlled pass counts.

## Decisions needed before gating cases

The source inventory records `G01`–`G16`. Resolve their expected contracts with product/API owners before using affected cases as a release gate. Highest-impact decisions are Reviewer navigation versus direct API scope (`G01`), cached export after revocation (`G02`), partial skill saves (`G05`), feedback message identity (`G11`), history completeness/export limits (`G14`), and external readiness/performance budgets (`G16`). Other gaps cover edit affordance, metric meaning, comment-only feedback, unsupported deletion/cleanup, filter state, validation parity, export fidelity, dependency recovery, upstream error redaction, and notification timing. Keep the inventory's explicit `R`/`N` classification when implementing those cases.

## How to inspect or run the current baseline

From `studio-playwright/` after approved credentials and dependencies are configured:

```bash
npm ci
npx playwright install chromium
npm run typecheck
npx playwright test --list
npm run test:canary
npm test
```

These commands run the **current 19 checks**, not the 400 planned cases. `STUDIO_BASE_URL` defaults to `https://studio.one.dev.atko.ai`; keep this project Dev-only until a separate environment is explicitly planned and provisioned.
