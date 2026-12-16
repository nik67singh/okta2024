# @okta-one/conversation

Shared chat conversation UI — extracted from `frontend/src/components/Conversation`
so it can be reused by Studio's frontend. Fully self-contained: every
component/type/lib it depends on was vendored under `src/`, so nothing here
reaches back into `frontend/` via `@/` aliases.

## Usage

```ts
import { Conversation, type Thread } from '@okta-one/conversation';
```

Add this package to a workspace's `dependencies` pointing at
`npm_libs/conversation`, matching the pattern used by
`libs/typescript/feature-flags`.

> TODO: When this package is published to Artifactory, update Studio to install
> `@okta-one/conversation` from the registry instead of resolving the vendored
> source through its TypeScript path alias. Remove the corresponding `stageLibs`
> entry and vendor-specific build configuration at the same time.

## Peer dependencies

The consuming app must already provide:

- `react`, `react-dom` (v18 or v19)
- `@okta/odyssey-react-mui`, `@okta/odyssey-design-tokens`
- `react-hook-form`, `react-markdown`, `remark-gfm`
- `@mui/material`, `@mui/icons-material` (used internally by Odyssey/HITL form fields)

## What's included

- `Conversation` — the top-level chat transcript renderer (prompts, AI
  responses, HITL forms, streaming, feedback, sources, thinking indicator).
- `Notification`, `Stream`, `FeedbackWidget`, `Sources`, `DexLogo`, `Tooltip`
  — sibling components `Conversation` depends on.
- `lib/hitlForm.ts`, `lib/safeNavigationUrl.ts`, `tokens.ts` — supporting
  utilities/tokens.
- `types.ts` — the `Thread`/`Message`/`HitlForm`/etc. contracts, previously
  ambient globals in `frontend/src/global.d.ts`, now explicit exports.
