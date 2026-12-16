# Evaluation UI Ownership

- `play/`: Aneesh's Play components, hooks, styles, and unit tests.
- `dataset-experiments/`: Uthaiah's dataset and experiment components, hooks,
  styles, and unit tests.
- `shared/`: Shared title, subtitle, and route-tab layout. Coordinate edits here.

Each Client Component route imports only its own feature. The Next.js
`app/(app)/datasets/layout.tsx` supplies the dataset and experiment route shell.
Neither feature should import the other feature's implementation.

Add dataset and experiment pages under `app/(app)/datasets/`; chat uses `/play`.
The old `/eval-new/` routes redirect to these canonical paths.
They inherit the shared shell and parent tab selection. Keep new feature tests
in the owning folder; shared routing browser tests live in
`tests/e2e/studio/eval-new.spec.ts`.

Translation keys remain in the existing shared locale catalog; coordinate
changes there and use distinct Play and Dataset key namespaces for new copy.
