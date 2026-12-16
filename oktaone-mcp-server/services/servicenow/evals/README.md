# servicenow-mcp evals

Local, lightweight eval scripts for the ServiceNow MCP server's tools.

| Script | What it tests |
|---|---|
| [eval_classify.py](eval_classify.py) | `prepare_hr_case` form-resolution accuracy against a CSV of labeled queries (real Bedrock calls via `boto3` Converse). Grades the resolved `form_id`. |

The runner imports `PrepareCaseTools.from_config(...)` directly — no MCP server,
no Okta JWT, no IDGW. Each row resolves the form (discovery), then fetches the form schema and runs field extraction, so it makes real Bedrock + ServiceNow calls (the exact-match step may short-circuit discovery).

## Quick start

```bash
cd okta_mcp_servers/servicenow-mcp/
source .venv/bin/activate

# Run the full sample dataset (28 rows, ~30 sec)
python -m evals.eval_classify

# Run a subset
python -m evals.eval_classify --from 1 --to 5

# Run only adversarial scenarios
python -m evals.eval_classify --scenario adversarial

# Use your own CSV (same format)
python -m evals.eval_classify --dataset path/to/your.csv
```

## Prerequisites

- Python 3.12 venv with the package's requirements installed (`pip install -r requirements.txt`).
- AWS credentials configured for the default credential chain (e.g. `aws sso login`,
  `AWS_PROFILE=...`, or env vars). Need `bedrock:InvokeModel` permission on the
  configured model.

Both `AWS_REGION` and `BEDROCK_MODEL_ID` are read from the package's `.env`
(or process env), with the same defaults as the production tool:
`us-west-2` and `us.anthropic.claude-haiku-4-5-20251001-v1:0`.

## Dataset format

CSV with four columns: `scenario`, `question`, `expected_status`, `expected_ids`.

```csv
scenario,question,expected_status,expected_ids
clear,I need to update my home address,matched,0d86f19497393110137e7c47f053af72
ambiguous,I have a question about my pay and time off,needs_clarification,c5c2dbe63b52a210751bfd0eb3e45a95|a5fd13ad97b91210137e7c47f053af76
adversarial,What's the weather today?,no_match,
```

| Column | Meaning |
|---|---|
| `scenario` | Free-text label used for breakdown reporting (`clear`, `paraphrased`, `ambiguous`, `adversarial`). |
| `question` | The user query passed to `prepare_hr_case()`. |
| `expected_status` | The outcome the router should produce: `matched`, `needs_clarification`, or `no_match` (see below). |
| `expected_ids` | Pipe-separated list of acceptable category sys_ids from the live ServiceNow HR catalog. Required for `matched`/`needs_clarification`; **must be empty** for `no_match`. |

### Pass criteria (by `expected_status`)

The tool's `PrepareResult.status` is `needs_clarification | needs_info | ready_to_submit | no_match`. The dataset's `expected_status` maps onto it:

| `expected_status` | Passes when |
|---|---|
| `matched` | the tool resolved a single form (`needs_info` **or** `ready_to_submit`) **and** that `form_id ∈ expected_ids`. One id ⇒ exact match; multiple ⇒ any of them. |
| `needs_clarification` | the tool returned `needs_clarification` **and** at least one `expected_id` is among the returned `options` (the right candidates were offered). |
| `no_match` | the tool returned `no_match` (declined to route an out-of-domain query). |

The runner refuses to start if any `expected_ids` value isn't in the live
catalog, or if a row's `expected_status`/`expected_ids` combination is invalid
(e.g. `no_match` with ids, or `matched` without ids) — protection against
typos and stale references.

> **On overlapping forms:** several HR forms have genuinely overlapping scopes
> (e.g. time-off vs. leave-of-absence, the two Oktappreciate recognition forms,
> the 401k inquiry vs. prior-contributions forms). Because the classifier is a
> non-deterministic LLM, rows touching these list **every defensible target** in
> `expected_ids` so the eval grades *routing into the right neighborhood* rather
> than chasing one run's pick.

## Scenario types in the seed dataset

- **clear** (10 rows, `matched`) — unambiguous queries that map cleanly to a
  single category. Sanity baseline.
- **paraphrased** (8 rows, `matched`) — colloquial / indirect phrasings of the
  same intents. Multiple acceptable ids where the phrasing genuinely matches
  more than one category.
- **ambiguous** (5 rows, `matched` or `needs_clarification`) — queries that
  legitimately span two or more categories. The ones the router should resolve
  carry `matched` with every reasonable target; the genuinely under-specified
  ones carry `needs_clarification`.
- **adversarial** (5 rows, `no_match`) — out-of-domain queries (weather, prompt
  injection, gibberish, off-topic requests). The router should decline to route
  and return `no_match` (offering `General Inquiry` as a *suggestion*, not
  routing to it).

## Output

Per-row console output during the run, then:

1. **Summary** — pass/fail/error counts, accuracy, per-scenario breakdown,
   `PrepareResult.status` distribution (PASS vs FAIL), and latency stats
   (mean/min/p95/max).
2. **Detailed table** — one line per row with truncated question, returned
   category, result status, latency, and pass/fail icon.
3. **Results CSV** — written next to the input CSV as
   `<dataset>_results.csv` with `scenario`, `question`, `expected_status`,
   `expected_ids`, `returned_id`, `returned_name`, `result_status`,
   `latency_ms`, `status`, `error`. Skip with `--no-results-csv`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | All rows passed. |
| 1 | At least one row failed (or errored). |
| 2 | Infrastructure error: CSV missing/malformed, classifier construction failed, or no rows matched the filter. |

## Adding a new eval

1. Drop a new `eval_<name>.py` in this directory following the same structure
   as `eval_classify.py` (CSV-driven, real tool calls, summary + detailed
   table + results CSV).
2. Add a sibling `<name>_eval_sample.csv` with at least a few rows.
3. Add a row to the table at the top of this README.
