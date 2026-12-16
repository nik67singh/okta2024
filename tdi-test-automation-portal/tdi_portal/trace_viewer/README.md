# Playwright trace viewer

Playwright's own trace viewer, served by the portal at `/trace-viewer/` (see
`trace_viewer_file` in `tdi_portal.py`), so a failed test's trace (page
snapshots, network, console) is opened on the portal and never sent to
trace.playwright.dev. It runs only in the browser: `sw.bundle.js` is a service
worker that fetches the trace from the portal and renders it.

Copied unchanged from the `playwright` Python package 1.64.1
(`playwright/driver/package/lib/vite/traceViewer/`), Apache-2.0: see `LICENSE`
and `NOTICE`. Only what the viewer loads is kept:

| File | Why |
|---|---|
| `index.html`, `index.*.js`, `index.*.css` | the viewer page |
| `sw.bundle.js` | the service worker that reads the trace |
| `snapshot.html`, `snapshot.*.js` | a recorded page, opened in its own tab |
| `assets/defaultSettingsView-*.js`, `defaultSettingsView.*.css` | the viewer's UI |
| `assets/codeMirrorModule-*.js`, `codeMirrorModule.*.css` | the Source tab |
| `assets/urlMatch-*.js` | the Network tab's filters |
| `codicon.*.ttf` | the icons |
| `manifest.webmanifest`, `playwright-logo.svg` | linked from `index.html` |

Left out: `uiMode.*` and `xtermModule*`, Playwright's UI-mode test runner
(`npx playwright test --ui`), which a trace never loads.

To update: copy the folder from a newer `playwright` package, drop the files
left out above, and open a trace from a failed portal run to check it loads.
