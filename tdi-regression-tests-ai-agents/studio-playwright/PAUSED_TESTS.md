# Paused Studio E2E checks

These checks remain in Playwright as `test.fixme` so CI reports them as skipped. Re-enable each check when its prerequisite is available; a skipped check is not a pass.

| Check | Priority | Why paused | Resume when |
| --- | --- | --- | --- |
| DASH-013 chat quick action reaches `/play` | P1 | Studio SSO reaches the separate Okta One agent login, so the current test account does not land on `/play`. The other dashboard quick actions remain active. | CI has an approved agent session, or the product defines a reliable expected redirect for this action. Then assert the intended behavior in a real browser run. |
| A11-012 dashboard WCAG A/AA axe audit | P2 | Dev currently reports serious `label-content-name-mismatch` findings on status links and `svg-img-alt` on four chart SVGs. | Fix the dashboard labels and chart SVG accessible names in Studio, then remove `test.fixme` and rerun the audit. |

Both findings were reproduced in [full CI run 43191826785](https://github.com/atko-bt/tdi-regression-tests-ai-agents/actions/runs/43191826785). The earlier DASH-004 and DASH-005 fixture-dependent checks remain paused in `tests/dashboard-pending.spec.ts`.
