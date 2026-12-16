# AGENTS.md

This file is the shared coding contract for all coding agents working in `Studio/` (Codex, Claude, Copilot, and future agents).

## 1) Scope

Applies to everything under:

- `Studio/apps/web`
- `Studio/apps/api`
- `Studio/scripts`
- `Studio/infra`

If another folder adds its own `AGENTS.md`, the deeper file wins for that subtree.

## 2) Goals

- Keep Studio code consistent across agents.
- Make Odyssey migration predictable and incremental.
- Avoid regressions while modernizing UI.
- Document decisions as we go.

## 3) Current Baseline (Migration Status)

As of 2026-08-17:

- Odyssey provider is wired at app root via `apps/web/src/providers/OdysseyAppProvider.tsx` and `apps/web/src/app/layout.tsx`.
- `OdysseyProvider` currently uses:
  - Browser/default language selection (with English fallback) via Odyssey provider defaults
  - `translationOverrides` from `apps/web/src/locales/index.ts`
  - `hasCssBaseline={false}`
  - `hasScopedCssBaseline={false}`
- Design tokens are centralized in one file:
  - `apps/web/src/styles/odyssey-design-tokens.css`
- Global CSS consumes those tokens:
  - `apps/web/src/app/globals.css`
- UI migration is in progress; some screens still use Radix/shadcn wrappers.

## 4) Architecture Map (Where To Look First)

### Web app

- App shell + root providers:
  - `apps/web/src/app/layout.tsx`
  - `apps/web/src/providers/OdysseyAppProvider.tsx`
- Route layouts:
  - `apps/web/src/app/(app)/layout.tsx`
  - `apps/web/src/app/(auth)/layout.tsx`
- API proxy routes (frontend -> backend):
  - `apps/web/src/app/api/fastapi/**`
- Shared UI wrappers (legacy Radix/shadcn layer):
  - `apps/web/src/components/ui/**`
- Feature code:
  - `apps/web/src/features/**`
- Shared cross-app TS libs (repo-root `npm_libs/*`, e.g.
  `@okta-one/conversation`): imported via the `@okta-one/*` tsconfig path
  alias in `apps/web/tsconfig.json` and `transpilePackages` in
  `apps/web/next.config.mjs`, same pattern as `@okta-one/feature-flags`
  (`libs/typescript/feature-flags`). `Studio/cicd/ci.yaml`'s `stageLibs` for
  the `web` service vendors the source into `Studio/vendor/<name>` for the
  production Docker build (context is pinned to `Studio/`); local
  `yarn dev`/tsc fall back to the repo-root source directly.

### API app

- FastAPI entry:
  - `apps/api/main.py`
- OpenAPI docs config:
  - `apps/api/openapi_docs.py`

## 5) Coding Standards

### General

- Prefer small, incremental changes over large rewrites.
- Preserve existing behavior unless explicitly changing product behavior.
- Keep files focused; extract helpers when complexity grows.
- Treat accessibility, performance, and safety as implementation requirements,
  not final polish. New code should include semantic structure,
  keyboard/screen-reader behavior, efficient rendering and data flow,
  defensive null/error handling, and clear loading, empty, and error states
  where relevant.
- Add comments only when code intent is non-obvious.

## Code Quality & Readability Standards

### Write Natural, Proportionate Code

- Prefer the simplest design that solves the problem. Do not add abstractions,
  factory wrappers, indirection, boilerplate, or deeply nested ternaries unless
  they remove real complexity or are required by an established project pattern.
- Write idiomatic code that follows the language, framework, and repository
  conventions. The result should be easy for an experienced engineer to read,
  review, and maintain.
- Keep control flow explicit. Favor linear logic, early returns, and guard
  clauses over clever one-liners or compressed expressions.

### Optimize for Human Understanding

- Use intent-revealing names for variables, functions, components, types, and
  files. Names should describe the domain meaning rather than implementation
  details such as `data`, `obj`, or `result1`.
- Comment the reason behind non-obvious or context-dependent logic, including
  important constraints and tradeoffs. Do not add comments that merely restate
  what the code already says.
- Keep functions and components focused on one responsibility so they remain
  easy to test and review. Extract a helper when it clarifies ownership or
  reduces meaningful duplication, not simply to shorten a file.
- Preserve consistent formatting and follow the repository's linting, typing,
  testing, and style conventions. New code should pass the relevant quality
  checks before it is handed off.

### TypeScript / React

- Always write production-grade React code: components must be maintainable,
  typed, accessible, resilient to loading/error/empty states, performant for
  expected data sizes, and safe against null/undefined or malformed input.
- Use strict typing; avoid `any` unless unavoidable.
- Prefer explicit props/types for reusable components.
- Keep hook usage stable and dependency arrays correct.
- Do not introduce conditional hook calls.
- Follow atomic design methodology for shared and app-shell UI. Split UI into
  focused layers when a component grows beyond a simple leaf component:
  - `atoms/` for small visual primitives with no product logic.
  - `molecules/` for small composed UI blocks.
  - `organisms/` for larger feature or shell sections that wire data, hooks,
    permissions, and route state.
  - Keep configuration and pure helpers in sibling files such as `*-items.tsx`,
    `*-utils.ts`, or `types.d.ts` instead of mixing them into large components.
- Do not put a full page, shell, menu, data mapping, render helpers, and actions
  into one TSX file when they can be separated cleanly. New shared components
  should start with this structure unless the component is intentionally tiny.
- Every change that adds or changes user-facing UI copy must update
  `apps/web/src/locales/en.json` in the same change. Access copy through a
  focused colocated translation key/helper file, for example `translations.ts`,
  instead of hardcoding labels, headings, empty-state text, action text, loading
  text, error text, helper text, placeholders, tooltips, or aria labels across
  component files. Missing translation entries are a merge blocker; branches
  must not be merged until new or changed user-facing copy is added to
  `en.json`.
- Storybook-visible copy for reusable shared Studio components is also treated
  as reviewable UI copy. Keep story labels, action text, notices, empty/error
  state text, and docs descriptions in `en.json` under a `studio.storybook.*`
  namespace; realistic fixture data can remain inline when it represents API
  data rather than product UI chrome.
- For table/listing screens, prefer the shared `apps/web/src/components/common/listing`
  `ListingPageTemplate` before creating a new table wrapper. Add feature-specific
  columns, filters, row actions, and copy through the template API, and keep new
  template copy in `apps/web/src/locales/en.json`.
- Evaluation entry pages are standalone: `/play` hosts chat and `/datasets`
  uses `ListingPageTemplate`. Do not restore shared Play/Datasets tabs.
  Legacy `/eval-new` entry links redirect while preserving query parameters;
  dataset tabs live under `/datasets/{datasetId}/experiments` and `/questions`,
  with session details at `/datasets/{datasetId}/experiments/{sessionId}`.
  Creation uses `/datasets/experiments/new`; old `/eval-new/...` links redirect.
  Keep legacy eval redirects in the single `eval-new/[[...path]]/route.ts`
  compatibility route; do not add separate legacy layouts or loading files.
- For standalone detail/create pages, use
  `apps/web/src/components/common/detail-page/DetailPageTemplate` for header,
  back link, notice, content, and footer slots. Keep feature forms and API calls
  outside the template. It uses installed Odyssey primitives; the newer
  composable `PageHeader` is not exported by the currently installed version.
- For initial detail-page loading, opt into `DetailPageTemplate`'s `isLoading`
  with a localized `loadingLabel`. It preserves the back link and provides
  shared header, tab, and content skeletons with reduced-motion support.
  Use `loadingContent` for a feature-specific skeleton body; keep it
  presentation-only. Do not replace cached data during background refreshes
  or replace table-level DataView loading with this page skeleton.
- Detail pages may use primary/secondary header slots or the legacy
  `headerActions` slot, never both. Tabs use either `tabBasePath` or controlled
  selection; path matching and query preservation are shared with listings
  through `components/common/navigation/usePathTabs`. Routes own default-tab
  redirects and invalid-path handling.
- Keep detail headers/tabs and optional footers outside the scrolling content.
  Use `contentVariant="unframed"` for dashboards and the default framed variant
  for forms. Feature code owns metrics, notices, inner tabs, tables, and APIs.
  Fixture previews must be gated server-side to development and excluded from
  navigation.
- For multi-step creation and editing flows, prefer the shared
  `apps/web/src/components/common/workflow-stepper/WorkflowStepperTemplate`
  before building a feature-local wizard. Keep the shared library atomic:
  adapters and atoms are presentation-only, molecules compose small layout
  regions, the organism owns common navigation/error behavior, and feature
  steps own their domain fields, data loading, API calls, and validation.
- Configure workflows through typed `WorkflowStepDefinition<TData>` entries.
  Keep data in the template's scoped per-instance Zustand store through the
  provided step context; do not create a global workflow store or put Studio
  business logic in the OIN stepper adapter.
- For URL-driven steps, use the template's `activeStepId` and `onStepChange`
  props. Keep query parsing and browser history in the feature, preserve other
  query parameters, and do not remount the workflow when the step changes.
  Only expose deep links to steps that may safely be opened directly.
- Keep requests that must survive step navigation in the feature workflow
  parent, not in a step that unmounts. Use the shared `NavigationGuardProvider`
  and `useNavigationGuard` for pending-work departure confirmation, while
  permitting same-workflow step changes. Attach native `beforeunload` warnings
  only while needed, clean them up, and ignore responses after leaving.
- Use the template `mode` (`"create"` or `"edit"`) to distinguish shared create
  and edit flows. The mode is retained in the scoped store and exposed through
  each step context; do not duplicate route-specific mode state in steps.
- Use `validate` for required-field checks that must run when the user selects
  Next. Do not use `isNextDisabled` to block ordinary required-field validation;
  reserve it for a genuine temporary blocking condition such as an in-flight
  feature action. Step forms may render a semantic `<form noValidate>` for
  field grouping, but must prevent native submission because the shared footer
  owns Previous/Next and invokes the active step's validation.
- Use the shared footer action's opt-in `showOnAllSteps` for in-place draft
  saves. Keep submission validation separate, block saves during pending
  mutations, and reconcile persisted IDs through the action's step context
  without remounting the workflow. Keep redirect and notification behavior
  in the feature rather than the shared stepper.
- Default workflow navigation to `completed`; use `any` only when every step
  may safely be visited in any order, and use `custom` with an explicit
  `canNavigateToStep` callback for prerequisites or authorization rules.
- Use `navigationStatus` for declared sidebar states (`neutral`, `warning`,
  `danger`, or `success`). Runtime step errors always resolve to `danger` and
  completed steps to `success`, unless current validation declares `danger`.
  The OIN stepper design has no error colour, so `danger` keeps the normal
  neutral/active look and is exposed only as `aria-invalid` and an unchecked
  step; the step's error callout carries the message.
  Use a data callback for reactive `navigationStatus` or footer action
  `isDisabled` requirements; keep feature validation in the feature. Disabled
  footer actions are also checked against current store data before saving.
- Preserve the workflow template's fixed-height shell: the sidebar navigation
  and shared footer remain visible while only the active content body scrolls.
  Do not reintroduce page-level scrolling, a scrollable sidebar, or a footer
  inside individual step content.
- Add Storybook states and focused Jest coverage for reusable workflow behavior
  (navigation, loading, validation errors, retry, and completion). Keep common
  and Storybook-visible workflow text in `en.json` under `studio.workflowStepper.*`
  or `studio.storybook.workflowStepper.*`; feature flow copy belongs in its
  feature namespace.
- Every Studio web UI component, shared or feature-specific, must have a
  colocated `*.stories.tsx` Storybook story, even if it has only one visual
  state. Add or update the story whenever the component changes; cover its
  supported states such as default/data, empty, loading, error, notices,
  actions, tabs, and selection. Wrap stories through the Studio Storybook
  preview and ensure interactive states are keyboard and screen-reader
  accessible; fix accessibility violations introduced by the change.
- Do not use Odyssey's deprecated `testId` prop on Odyssey components. Prefer
  semantic selectors in tests, such as `getByRole`, `getByLabelText`, visible
  text, `aria-current`, and form labels. When a stable Playwright hook is still
  needed for dynamic regions or repeated rows, put `data-testid` on a native
  wrapper element instead of passing `testId` into Odyssey components.

### Data + API

- Digital Coworkers are presentation metadata over `skill_category`. Preserve
  existing `category_id`, `category_name`, skill assignments, and API category
  fields. Use `display_name` for Coworker branding. Do not rename existing
  categories in migrations or UI updates.
- Digital Coworker statuses are `active`, `pending`, and `inactive` in the API
  and database. Display `inactive` as "Disabled" in the UI.
- Expert Agent statuses are `SkillStatus` in `apps/api/skills/status.py`, mirrored
  by the `skill_status_check` constraint; Tool statuses are `ToolStatus` in
  `apps/api/enums.py`, mirrored by `agent_tools_status_check`. Change an enum and
  its constraint together, in an Alembic revision.
- Mutations of an existing agent's utterances use
  `skills.helpers._locking_rows_for_utterance_mutations`: lock the active parent
  first, then authored rows in ID order with `NOWAIT`. Keep the locks through
  embedding refresh and commit; roll back on errors and return 409 on contention.
- New Studio frontend API work should use the shared `apiClient` facade from
  `apps/web/src/lib/apiClient.ts`.
- Use generated OpenAPI request/response types exposed through the shared API
  facade for Studio API work. Do not hand-roll feature-local API payload types
  when a generated type already exists.
- App and feature code should not import from `apps/web/src/lib/generated/studio/**`
  directly; generated Orval files are internal to `apps/web/src/lib/studioApi/**`
  and tests.
- Frontend should call Next proxy routes instead of calling backend directly
  from browser code. OpenAPI-backed Studio calls go through `/api/studio/**`;
  existing manual wrappers may still use `/api/fastapi/**` while being migrated.
- Do not hardcode Studio API paths, query params, backend base URLs, cookies,
  bearer tokens, or security headers in components.
- Expose generated model types through `apps/web/src/lib/apiClient.ts` when UI
  code needs request/response types.
- For multi-choice fields that need search, a checkbox per option, or
  free-text custom values, use
  `apps/web/src/components/common/searchable-multi-select`. Odyssey's public
  `Autocomplete` cannot render checkbox rows, so the shared component wraps
  MUI's Autocomplete in Odyssey's `Field`; do not build feature-local copies.
- Odyssey's `Field` (label, Optional marker, hint, error) is only exported
  from `@okta/odyssey-react-mui/__internal`. Import it through
  `apps/web/src/components/common/odyssey-field.ts`, never directly, so an
  Odyssey upgrade has one place to change.
- Workflow page-level banners and status callouts go in
  `WorkflowStepperTemplate`'s `notice` slot, which insets them below the
  header. Do not render them above the template or edge to edge.
- Directory pickers use `apiClient.users.useSearch` with generated user types.
  Debounce input in the feature, disable queries when closed or empty, and
  forward query cancellation signals through the generated client.
- Do not create feature-local copies of API status, auth-method, or other enum-like
  values in component files. Use the shared frontend bridge in
  `apps/web/src/types/studio-status.ts`, where ordered UI values are typed
  against generated API model fields from `apiClient`. Until the backend OpenAPI
  schema exposes true enums, this file is the only allowed short-term place for
  known Studio status/auth value lists; keep component label and severity maps
  exhaustive over those exported union types and keep graceful fallbacks for
  unknown backend strings.
- Handle non-OK responses and network failures.

### Accessibility

- Use shared `components/common/feedback/LoadingSkeleton` for initial content
  loading when the layout is known. Localize its accessible label, let one
  section own announcements, and preserve reduced-motion support. Keep spinners
  for ongoing actions rather than displaying a spinner in every metric tile.

- Interactive controls must be keyboard accessible.
- Preserve or add accessible names for icon-only actions.
- Keep color contrast at acceptable levels.
- Prefer semantic HTML and Odyssey field labels over test-only attributes so QA
  can automate with user-facing selectors. New dialogs, tooltips, callouts,
  tables, filters, steppers, and loading/error/empty states should expose useful
  roles, labels, status text, and focus behavior.

## 6) Odyssey Standards (Web)

### Component usage

- Prefer Odyssey components first: `@okta/odyssey-react-mui`.
- Odyssey 1.67's SideNav has a React 19 compatibility patch in `.yarn/patches`,
  applied through the root package resolution and lockfile. It moves collapse
  callbacks out of state updaters and supplies boolean `inert`. Keep the patch
  until an upstream release fixes both; run the real-component sidebar
  compatibility test and collapse Playwright test when upgrading Odyssey.
- Use legacy Radix/shadcn components only when no Odyssey equivalent exists yet.
- During migration, avoid mixed styling in a single component when possible.

### Token usage

- Single source of truth for CSS tokens:
  - `apps/web/src/styles/odyssey-design-tokens.css`
- Do not duplicate token definitions in route/page-level CSS.
- For TS/TSX styling logic, use `useOdysseyDesignTokens` or `@okta/odyssey-design-tokens` imports.
- Do not hardcode reusable UI styles inline in JSX. Put stable styles in a
  colocated `*.styles.ts` file, a `styled(...)` component, or an existing
  shared style helper. Inline styles are acceptable only for truly dynamic
  runtime values that cannot be expressed cleanly through `sx`, `styled`, or
  token-backed style objects.
- For global CSS/Tailwind bridge, use CSS custom properties from the token file.
- Example TSX token usage:

  ```tsx
  import { useOdysseyDesignTokens } from "@okta/odyssey-react-mui";

  export function ExampleBox() {
    const tokens = useOdysseyDesignTokens();
    return <div style={{ padding: tokens.Spacing2 }} />;
  }
  ```

### Theming

- Root provider controls global Odyssey behavior.
- Theme customizations should be made centrally in provider/theme files, not scattered per page.

## 7) Migration Rules (Radix/shadcn -> Odyssey)

- Migrate screen-by-screen, not all-at-once.
- Keep route behavior and data flow unchanged in visual migrations.
- Replace primitives in this order when feasible:
  1. Typography + spacing
  2. Card/surface/layout primitives
  3. Form controls and dialogs
  4. Utility/edge components
- If an Odyssey equivalent is missing, keep existing component and mark TODO in code.
- Hard boundary: Do not modify `apps/web/src/providers/OdysseyAppProvider.tsx` or `apps/web/src/app/layout.tsx` unless explicitly instructed.

## 8) Quality Gates Before Finishing Changes

After each implementation, agents must run the relevant tests, format check,
and error checks before handing work back. For `apps/web` changes, run these
literal commands from `Studio/` unless a narrower focused check is explicitly
more appropriate for the change:

0. Generate OpenAPI client: `yarn workspace @open-agent-platform/web api:generate`
1. Tests: `yarn workspace @open-agent-platform/web test:jest`
2. Coverage gate: `yarn workspace @open-agent-platform/web test:coverage`
3. Build/type error check: `yarn workspace @open-agent-platform/web build`
4. Lint/error check: `yarn workspace @open-agent-platform/web lint`
5. Formatting: `yarn workspace @open-agent-platform/web format:check`

For local Storybook validation, use `yarn storybook` from `Studio/` to view
stories and `yarn storybook:build` from `Studio/` to verify that stories compile.
Storybook is a local development and review tool; do not add Storybook steps to
CI, Docker, or release workflows unless explicitly requested.

Storybook API fixtures, providers, and the MSW worker belong only in
`apps/web/.storybook`; never use dev-session credentials or live API passthroughs.
New stories must enforce accessibility checks and use isolated query caches.
Run `yarn storybook:test` from `apps/web` against a running local Storybook to
execute play interactions and axe checks. See `.storybook/README.md` for the
inventory, runner compatibility setup, and inherited accessibility failures.

If needed, format specific files with Prettier before re-running checks. If any
required command cannot be run, report which command was skipped and why.

If a backend route, request shape, response shape, or OpenAPI tag changed, start
the FastAPI backend first, then refresh the committed spec snapshot before
generating the client:

```bash
yarn backend-local
yarn workspace @open-agent-platform/web api:spec
yarn workspace @open-agent-platform/web api:generate
```

Commit `apps/web/openapi/ai-studio.openapi.json` when the API contract changes.
Do not commit `apps/web/src/lib/generated/studio/**`; it is gitignored and
regenerated by CI and local commands.

## Developer Workflow & Git Hooks

### Commit Convention

- Follow Conventional Commits using this subject format:
  `<type>(<scope>): BTGAI-<number> - <summary>`.
- Supported types are `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`,
  `refactor`, `revert`, `style`, and `test`.
- Use a short, lowercase scope such as `studio`, `eval`, `agents`, `api`, or
  `githooks`. Omit the scope only when the change genuinely spans the project.
- Begin the summary with lowercase text and write it as a concise, imperative
  phrase without a trailing period. Keep the complete subject and each body
  line within 100 characters.
- Use the first `-m` argument for the subject. Additional `-m` arguments may
  provide context, implementation details, validation, or migration notes.
- Sign commits with both `-S` (cryptographic signature) and `-s` (developer
  sign-off).
- For breaking changes, add `!` before the colon and include a
  `BREAKING CHANGE:` footer. The Jira ID must still remain in the first line.

Examples:

```text
feat(eval): BTGAI-3668 - add experiment history export
fix(agents): BTGAI-3668 - constrain the utterance input height
docs(studio): BTGAI-3668 - document the commit workflow
chore(githooks): BTGAI-3668 - enforce Jira IDs in commit subjects
```

### Git Commit Rules for Studio

- Commits containing changes under `/Studio` require a Jira ticket ID beginning
  with `BTGAI-`, for example `BTGAI-3668`.
- The ticket ID must appear in the commit subject line (the first line). This is
  required by the GitHub-Jira integration. A ticket ID provided only in the
  commit body or a subsequent `-m` block is rejected by the `commit-msg` hook.
- Amending a commit that contains `/Studio` changes revalidates the subject even
  when the amend operation does not stage additional files.
- Git-generated merge commits are exempt from the Jira subject rule so syncing
  a branch with `git merge` or `git pull` can retain the standard merge subject.
  Commitlint still validates the resulting merge message.

Valid commit command:

```bash
git commit -S -s \
  -m "fix(studio): BTGAI-3668 - use scalable SideNav icons" \
  -m "Replace custom icon paths with SVG assets and selected-state variants."
```

Invalid commit command:

```bash
# INVALID: Ticket ID is placed in a secondary -m block
git commit -S -s \
  -m "fix(studio): use scalable SideNav icons" \
  -m "Jira: BTGAI-3668"
```

## 9) Definition of Done for Agent Changes

A change is done when:

- Relevant tests were run and pass, or any skipped tests are explicitly called out.
- Format checks were run and pass.
- Build/type/lint error checks were run and show no new errors from the change.
- It does not break provider or token architecture.
- It follows Odyssey/token rules above.
- This file is updated if a new convention/decision was introduced.
- Commit messages follow the Conventional Commits and Studio Jira rules in
  **Developer Workflow & Git Hooks**.

## 10) AGENTS.md Maintenance Protocol

### Database Schema Changes

- Use the repository's versioned Alembic migrations under `db/migrations/`
  for schema changes, including local development fixes. Never repair schema
  drift with ad hoc `ALTER TABLE`, copied migration SQL, or startup DDL.
- Inspect the target environment and Alembic revision before migrating. From
  `db/`, use `alembic --name agent current` and
  `alembic --name agent upgrade head` with an explicitly selected
  `DATABASE_URL`. Use `--name middleware` only for the middleware database.
- If a recorded revision is missing from the checkout, stop and recover the
  matching migration history or agree on a reviewed reconciliation plan.
  Do not bypass Alembic, edit `alembic_version`, blindly stamp a revision,
  or reset/delete data to make migration commands pass.
- Local migrations do not update shared dev, staging, or production databases.
  Shared environments must use their configured deployment migration job;
  report any required migration and do not claim deployment verification
  without checking it. Do not modify shared databases without explicit approval.
- In uat/prod, migrations run only on an okta-one `db-v*` (or full `v*`) tag,
  never on a `studio-v*` tag. A `studio-v*` release whose commit has unapplied
  `agent`-DB migrations is blocked by the platform's schema check. When a
  Studio change needs a migration, say that okta-one `db-v*` must ship first
  (see `cicd/DEPLOYMENT.md`, _Studio releases and the shared DB_).
- Verify the resulting Alembic revision and affected API behavior after a
  successful migration. `create_all()` is not a migration mechanism for
  existing tables.

Update this file whenever any of the following happens:

- New architectural decision.
- New migration rule.
- New required command/check.
- New canonical file path for shared infrastructure.
- New generated API client workflow or public `apiClient` convention.

Add a short note in PR/commit message: `Updated AGENTS.md: <description of what changed>`.
