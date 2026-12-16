# Studio Storybook

Storybook renders real Studio components with Odyssey. It needs no application
server, authentication, database, or dev-session credentials. The three existing
template collections remain available alongside the new component collections.

## Local commands

From `Studio/apps/web`:

```sh
STUDIO_DEV_RELAY_ENABLED=0 yarn storybook --ci --host 127.0.0.1
yarn storybook:test
STUDIO_DEV_RELAY_ENABLED=0 yarn storybook:build
yarn tsc -p .storybook/tsconfig.json --noEmit
```

Open <http://127.0.0.1:6006>. Start Storybook before running interactions.
`storybook:test --url http://127.0.0.1:6007` supports another local port.
The test runner uses its own Playwright browser version. If Chromium is missing,
run `node ../../node_modules/playwright-core/cli.js install chromium`.
No CI or release pipeline changes are included.

## Isolation and maintenance

- `StudioProviders` creates a fresh React Query client for each story and cancels
  queries/clears caches on unmount. It supplies a synthetic session and the real
  capability provider; session refetching is disabled.
- `handlers.ts` provides named MSW handler groups. Override only the relevant
  group in `parameters.msw.handlers`. Use `once: true` for deterministic retry
  and completion transitions, rather than module-level mutable counters.
- The MSW addon resets handlers between stories, and the loader restores
  one-shot handlers when revisiting a story. Component unmounts clean up
  polling/notification timers; story hooks reset active-run and sidebar storage.
- Unhandled API and cross-origin requests are rejected. Never add credentials
  or a passthrough to a live API to make a story work.
  The final handler returns a network error explicitly. It uses MSW's predicate
  API because the repository's forced URL-parser version cannot parse MSW's
  wildcard patterns. Same-origin Storybook assets remain available.
- The generated worker lives only in `.storybook/public`, not application
  `public`. Regenerate with `yarn msw init .storybook/public --no-save`.
- Resolve the framework from this workspace: hoisted and workspace Next.js
  framework copies otherwise create separate router mocks.
- `runner-compat.mjs` adapts only the local runner-config import. Storybook 10
  tries to register a process-wide Node TypeScript loader, which Jest 30 rejects.
  The adapter uses Jest's ESM mocking and transform instead; the test command
  enables VM modules. Remove it when upstream supports this combination.
- Use localized `studio.storybook.*` copy for UI chrome; synthetic API fixture
  values may remain inline. Do not export private components just for stories.

## Inventory

| Collection              | Coverage                                                                                                                              |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Navigation              | Expanded/collapsed, collapse interaction, restricted capabilities, keyboard and logo routing, branding, avatars, signed-in/out footer |
| ResourceDetailsDrawer   | Populated, loading, empty, composed error/Retry, SubtitleDrawer with long content, footer action, Escape and focus return             |
| Feedback                | Callout severities, actions, dismissal, retry, keyboard-focusable dotted spinner tooltip                                              |
| Skeletons               | Shimmer, loading, table, composed layout, WorkflowStepperSkeleton                                                                     |
| DetailPageTemplate      | Existing content/footer, tabs, loading, shared error, constrained height                                                              |
| ListingPageTemplate     | Existing loading, empty, errors, banners, filters, tabs, actions and row selection                                                    |
| WorkflowStepperTemplate | Existing workflow validation/recovery examples retained                                                                               |
| DatasetUpload           | Required fields, file selection, invalid file, submitting, success, API failure/retry                                                 |
| AgentPicker             | Loading, empty, API error, populated table, selection across pages, tags, apply and focus return                                      |
| ReviewerChat            | Fresh, loaded, loading, no-testable-skills, and misroute-without-routed-skill states                                                  |
| RunningNotices          | Single/multiple, View more/less, dataset links, cancellation permissions, cancelling, cancellation and completion notifications       |
| ExperimentPreviews      | Populated navigation, empty/unavailable with retry, missing scores, long name, running status and contextual actions                  |
| QuestionResults         | Populated/empty, missing scores, filter apply/clear, real detail drawer with missing/long content, keyboard dismissal                 |

## Accessibility and known gaps

New stories enforce `a11y.test: "error"`. The runner also checks WCAG 2/2.1 A/AA
with axe after interactions. Existing collections retain their prior `todo`
policy. No global accessibility rules have been disabled.

The initial validation exposed inherited failures that intentionally remain red:

- AgentPicker Populated: Odyssey DataView emits an empty trailing column header.
- AgentPicker Loading/Empty/Error: table sort controls have empty accessible names.
- DatasetUpload Submitting: the busy circular progress indicator has no name.
- QuestionResults Empty: its h2 is followed by an EmptyState h4.

The existing ListingPageTemplate stories also report accessibility warnings and
an existing Fragment `fontSize` warning. These are not caused by fixture code.
The agent picker does not currently offer a retry action in its error state;
the Error story exposes that gap rather than inventing a story-only control.
ResourceDetailsDrawer supports custom error content, so its Retry example uses
that existing slot and the common callout; its default error has no retry.

Visual inspection covered desktop (1440x900), mobile (390x844), short-height
(1280x500), long names/content, and reduced-motion skeletons. Existing mobile
issues: the agent picker remains 60vw with cramped pagination, and the upload
file card compresses the filename next to its actions. These require separate
production layout fixes. Storybook does not mask them with decorator CSS.

Scoped TypeScript currently reports existing errors in `StudioSideNav.tsx`
(`PrefetchOptions.kind`) and `studio-status.ts` (`pending`/`ready` RAG states).
No Storybook-file type errors remain. Full application/backend regression checks
are outside this documentation-only UI coverage change.
