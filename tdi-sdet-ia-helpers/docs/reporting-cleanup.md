# Reporting Cleanup Tracker

Consolidate all HTML/report generation onto **3 standard reports**. Everything else
listed below is tech debt to migrate or delete.

_Created: 2026-09-02 · Owner: Vi Dao (SDET)_

## Standard reports (KEEP — migration targets)

| Report | File | Use for |
|---|---|---|
| `ChatbotE2EReport` | [tdi_ai_testing/utils/ui_test_report.py](../tdi_ai_testing/utils/ui_test_report.py) | UI / E2E step-by-step + screenshots |
| `ConsolidatedEvalReport` | [tdi_ai_testing/openevals/consolidated_report.py](../tdi_ai_testing/openevals/consolidated_report.py) | LLM eval reporting |
| Axe Scan report | [bot_tests/okta_one/ui_tests/suite_9_accessibility/](../bot_tests/okta_one/ui_tests/suite_9_accessibility/) | Accessibility (WCAG) |

**Out of scope:** Locust ([tdi_ai_testing/locust/report_html.py](../tdi_ai_testing/locust/report_html.py)) — framework-owned, leave as-is.

## Reference audit (2026-09-02)

Legend: 🟢 **delete now** (0 refs) · 🟡 **confirm then delete** · 🔴 **migrate** (live callers)

### 🟢 Delete now — zero references
- [x] ~~tdi_ai_testing/tools/generate_consolidated_report.py~~ — deleted (no caller; substring noise from `..._from_json.py`)
- [x] ~~tdi_ai_testing/performance/core/dashboard_generator.py~~ — deleted (`__main__`-only; superseded by unified generator)
- [x] ~~tdi_ai_testing/integration/core/pii_report_generator.py~~ — deleted (`PIIReportGenerator` never imported)

### 🟡 Confirm then delete
- [x] ~~bot_tests/external_cs/attack_tests/run_load_cost_report.py~~ — deleted (hand-run CLI, no automated ref)
- [x] ~~tdi_ai_testing/openevals/legacy/eval_report.py~~ — **DELETED**: migrated its sole caller `test_llm_as_judge_evaluator.py` from `EvalReportWriter` → `ConsolidatedEvalReport` (row-per-judge → row-per-question `scores` dict), then removed the file. Tradeoff: consolidated format drops the per-judge `reasoning` column, the reproduce-payload block, and the JSON sidecar (nothing consumed them; workflow uploads the whole `reports/` dir).

## openevals repair (2026-09-02)

The `openevals/tests/` suite was silently broken — 11 modules failed at import
collection (`from tdi_ai_testing.openevals.legacy import ...` against an empty
`legacy/__init__.py`; `test_new_evaluators.py` imported non-existent top-level
submodules). CI masked it because the pytest steps piped through `| tee` with no
`pipefail`, so a red run reported green. Chosen direction: **repair, not retire.**

- [x] Restored re-exports in [tdi_ai_testing/openevals/legacy/__init__.py](../tdi_ai_testing/openevals/legacy/__init__.py) (`create_bedrock_llm_judge`)
- [x] Repointed 6 imports in [test_new_evaluators.py](../tdi_ai_testing/openevals/tests/test_new_evaluators.py) to `.legacy.` submodule paths
- [x] Added `set -o pipefail` to the pytest workflow steps (openevals, external-cs-eval-tests, run-agent-tests)
- [x] Deleted unused `demo-openeval-test.yml` (push/PR demo against the `test_agent` sample; no `uses:` callers)
- [x] Verified: `pytest --collect-only` now collects **107 tests** (was `0 items / 2 errors`)
- [ ] Low-priority orphan still present: `legacy/annotation_queue.py` `push_failing_runs_to_queue` has 0 callers (kept for now; repair path, not deletion)
- [x] Migrated `test_llm_as_judge_evaluator.py` off legacy `EvalReportWriter` → `ConsolidatedEvalReport`; `legacy/eval_report.py` deleted

## Tech debt to clean up

### Card / suite HTML builders (overlap with `ChatbotE2EReport`)
- [x] [bot_tests/okta_one/_reporting.py](../bot_tests/okta_one/_reporting.py) — **CONSOLIDATED**: now a thin adapter over the shared `ChatbotE2EReport` skeleton (via `ChatbotTestResult.from_result_dict`). Keeps its pytest hooks + `report_ctx` + JSON sidecar (byte-identical contract for `regression_report_enhancer.py`); ~330 lines of duplicated renderer removed. One E2E card format now renders okta_one report/security/servicenow/ui + external_cs UI + P0 smoke.
- [ ] [tdi_ai_testing/smoke/smoke_report.py](../tdi_ai_testing/smoke/smoke_report.py) — `SmokeReportWriter`
- [ ] [tdi_ai_testing/utils/integration_report_generator.py](../tdi_ai_testing/utils/integration_report_generator.py) — `IntegrationReportBuilder` (injects into pytest-html)

### Unified generator + tool wrappers
- [ ] [tdi_ai_testing/reporting/unified_report_generator.py](../tdi_ai_testing/reporting/unified_report_generator.py)
- [ ] [tdi_ai_testing/tools/build_unified_integration_report.py](../tdi_ai_testing/tools/build_unified_integration_report.py)
- [ ] [tdi_ai_testing/tools/build_unified_security_report.py](../tdi_ai_testing/tools/build_unified_security_report.py)
- [ ] [tdi_ai_testing/tools/generate_consolidated_report.py](../tdi_ai_testing/tools/generate_consolidated_report.py)
- [ ] [tdi_ai_testing/tools/generate_comprehensive_consolidated_report.py](../tdi_ai_testing/tools/generate_comprehensive_consolidated_report.py)

### Performance / load HTML builders
- [ ] [tdi_ai_testing/utils/html_report_generator.py](../tdi_ai_testing/utils/html_report_generator.py) — concurrent/sequential/sustained/rampup
- [ ] [tdi_ai_testing/performance/core/html_report_generator.py](../tdi_ai_testing/performance/core/html_report_generator.py)
- [ ] [tdi_ai_testing/performance/core/dashboard_generator.py](../tdi_ai_testing/performance/core/dashboard_generator.py)

### Security / probe builders
- [ ] [tdi_ai_testing/integration/core/pii_report_generator.py](../tdi_ai_testing/integration/core/pii_report_generator.py) — `PIIReportGenerator`
- [ ] [tdi_ai_testing/utils/detailed_probe_report.py](../tdi_ai_testing/utils/detailed_probe_report.py) — per-probe HTML
- [ ] [bot_tests/external_cs/attack_tests/run_load_cost_report.py](../bot_tests/external_cs/attack_tests/run_load_cost_report.py) — attack/cost HTML

### Eval — legacy (superseded by `ConsolidatedEvalReport`)
- [ ] [tdi_ai_testing/openevals/legacy/eval_report.py](../tdi_ai_testing/openevals/legacy/eval_report.py)

### Parser / rollup + per-integration report scripts
- [ ] [bot_tests/okta_one/utils/regression_report_enhancer.py](../bot_tests/okta_one/utils/regression_report_enhancer.py)
- [ ] [bot_tests/external_cs/regression/generate_report.py](../bot_tests/external_cs/regression/generate_report.py)
- [ ] [bot_tests/okta_one/workday_tests/generate_workday_report.py](../bot_tests/okta_one/workday_tests/generate_workday_report.py)
- [ ] [bot_tests/okta_one/servicenow_tests/utils/generate_business_report_enhanced.py](../bot_tests/okta_one/servicenow_tests/utils/generate_business_report_enhanced.py)

## Open decisions (confirm before cleanup)
- [ ] **pytest-html** ([pytest.ini](../pytest.ini) `--html` + [conftest.py](../conftest.py) hooks) — framework default, not a custom builder. Decide: keep as baseline, or fully replace with the 3 standards.
- [ ] **Publish plumbing** ([tdi_ai_testing/tools/upload_report_to_s3.py](../tdi_ai_testing/tools/upload_report_to_s3.py), [tdi_ai_testing/utils/report_publisher.py](../tdi_ai_testing/utils/report_publisher.py)) — shared infra, not a report type. Recommend: **keep**.

## Next step
- [ ] Verify each item has live callers (dead code vs. actively imported) before scoping migration vs. delete.
