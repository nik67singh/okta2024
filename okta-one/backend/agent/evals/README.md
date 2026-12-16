# Agent Evaluation Pipeline

Local evaluation infrastructure for the okta-one agent. Runs the agent
against LangSmith datasets and scores outputs using deterministic, semantic,
trajectory, and LLM-as-judge (G-Eval) evaluators.

## Directory Layout

```
evals/
├── run_local.py              # Quality eval entry point — LangSmith datasets + metric thresholds
├── run_flows.py              # Flow regression eval — 51 graph path scenarios, assertion-based
├── run_usual_evals.sh        # Wrapper to run all production eval datasets against the dev agent
├── smoke.py                  # Single-turn smoke test against local dev server
├── chat.py                   # Interactive multi-turn CLI chat — manual exploration & debugging
├── auth.py                   # Okta OIDC PKCE auth helper (self-contained, no .localdev/ needed)
├── user_context.py           # /auth/me → agent-context mapping, shared by all eval runners
├── calibrate_thresholds.py   # Fetch score distributions & suggest thresholds
├── tracing.py                # LangSmith tracing config (metadata tags)
├── DATASET_CHANGELOG.md      # Audit trail for reference answer refreshes
├── scripts/                  # Utility scripts — dataset management, reporting, escalation evals
│   ├── run_escalation_eval.py          # Full escalation eval with LangSmith enrichment + xlsx report
│   ├── run_hitl_evals.py               # Multi-turn HITL conversation eval (Opus judge)
│   ├── run_routing_check.py            # Routing accuracy check against a LangSmith dataset
│   ├── drive_ticket_creation.py        # Adaptive multi-turn ticket creation eval driver
│   ├── create_evals_report.py          # Post-run xlsx failure report from LangSmith experiments
│   ├── copy_dataset_to_env.py          # Copy LangSmith datasets between environment instances
│   ├── copy_dataset_to_uat.py          # Convenience wrapper: copy dataset from dev → UAT
│   ├── migrate_datasets.py             # Migrate datasets/prompts between LS instances
│   ├── generate_multiturn_mixed.py     # Generate multi-turn dataset from single-turn golden sets
│   ├── rerun_and_summarise_stream.py   # Re-run empty rows and summarise results with LLM
│   ├── enrich_csv_summary.py           # LLM-enrich escalation CSV summaries
│   ├── run_escalation_scenarios.py     # Escalation runner (chat API, writes to input xlsx)
│   ├── run_escalation_scenarios_stream.py  # SSE version of escalation runner
│   ├── upload_pops_golden.py           # Upload pops-golden-v2 dataset (90 HR examples)
│   ├── upload_pops_golden_v3.py        # Upload pops-golden-v3 dataset (35 examples)
│   ├── upload_expense_golden.py        # Append golden examples to expense-positive-regression
│   ├── upload_kota_golden.py           # Upload kota-golden-v2 dataset (200 IT examples)
│   └── upload_pops_routing.py          # Copy pops-golden-v5 with expected_skill for routing eval
├── adhoc_evals/
│   ├── eval_multidomain.py               # Multi-domain skill routing accuracy (streaming short-circuit)
│   ├── eval_ambiguous.py                 # Ambiguous query classification accuracy
│   ├── skill_selection_eval_sample.csv   # Sample dataset for eval_multidomain
│   └── ambiguous_eval_sample.csv         # Sample dataset for eval_ambiguous
├── datasets/
│   ├── seed_datasets.py      # Hand-crafted sanity dataset upload
│   ├── create_known_bad.py   # Known-bad regression dataset upload
│   ├── create_safety.py      # Safety/toxicity dataset upload from CSV
│   ├── annotate_keywords.py  # Annotate pr-regression with gold_keywords
│   ├── extract_production.py # Production DB → LangSmith datasets
│   └── refresh_references.py # Two-step reference answer refresh (--dry-run / --approve)
├── evaluators/
│   ├── deterministic.py      # exact_match, format_compliance
│   ├── semantic.py           # semantic_similarity (Bedrock Titan embeddings)
│   ├── llm_judge.py          # G-Eval: correctness, hallucination, relevance
│   ├── trajectory.py         # routing_match, node_sequence, step_count, trajectory_score
│   ├── safety.py             # toxicity_safety (G-Eval safety rubric)
│   ├── reward.py             # reward_* (composite: intent, keywords, quality, structure, efficiency)
│   └── tests/
│       ├── test_deterministic.py
│       ├── test_trajectory.py
│       ├── test_safety.py
│       └── test_reward.py
└── mcp/servicenow/hr_case/   # ServiceNow HR-case eval — its own entry points, see its README
    ├── run_hr_case.py        # the entry point: eval, splits, experiment combine/download/re-run
    ├── scripts/              # hr_case_chat.py — interactive manual driver against the BFF
    └── src/
        ├── core/             # models, grading, hitl, conversation, execution, paths
        ├── offline/          # dataset.py — CSV loading + validation (feeds the LangSmith upload)
        └── langsmith/        # target, evaluators, suite, runner, examples,
                              #   experiments, combine, splitsets, download,
                              #   rerun, runlog
```

**ServiceNow HR-case datasets are not run by `run_local.py`.** They have their own
runner, which also owns the experiment download / re-run tooling that suite needs:

```bash
make eval-hr-case DATASET=test
make eval-hr-case-rerun EXPERIMENT=<experiment-id>
make eval-hr-case-download EXPERIMENT=<experiment-id>
```

## Quick Start

```bash
cd agent/
source .venv/bin/activate   # or activate the repo-root .venv if using monorepo layout

# ── Interactive chat (manual exploration & local testing) ─────────────────────
# Start the local dev server first (separate terminal):
#   langgraph dev
#
# Then launch the chat REPL:
python -m evals.chat                         # blocking mode (waits for full response)
python -m evals.chat --stream                # streaming mode (shows interim status events)
python -m evals.chat --login                 # force fresh Okta browser login
python -m evals.chat --auth-token <tok>      # use explicit bearer token
python -m evals.chat --stream --user-id bob  # custom user ID in runtime context

# Shortcut via Makefile:
make chat          # blocking
make chat-stream   # streaming with live status events

# ── Flow regression evals (no LangSmith/AWS needed) ──────────────────────────
# Runs 51 graph path scenarios against local dev server (http://localhost:2024)
python -m evals.run_flows

# Run a subset of scenarios by category (see run_flows.py for full list)
python -m evals.run_flows --filter guardrail,grounding
python -m evals.run_flows --filter grounding_rag       # RAG grounding: no inferred rules, no over-refusal
python -m evals.run_flows --filter hitl_combinations   # requires live MCP + fresh TEST_REF_ID

# Force a fresh Okta login (first run will open browser automatically)
python -m evals.run_flows --login

# ── Quality evals (LangSmith datasets + metric thresholds) ───────────────────
# Run all evals against default dataset (sanity-small-prod)
python -m evals.run_local

# Run against a specific dataset
python -m evals.run_local --dataset routing-sanity

# Run main eval + known-bad regression dataset
python -m evals.run_local --known-bad

# Disable G-Eval for faster runs
EVAL_LLM_JUDGE_CAP=0 python -m evals.run_local

# ── Ad-hoc evals (lightweight, CSV-driven) ───────────────────────────────────
# Multi-domain skill routing accuracy — short-circuits after routing decision
python -m evals.adhoc_evals.eval_multidomain
python -m evals.adhoc_evals.eval_multidomain --dataset /path/to/your.csv
python -m evals.adhoc_evals.eval_multidomain --from 5 --to 15

# Ambiguous query classification — checks needs_clarification == True
python -m evals.adhoc_evals.eval_ambiguous
python -m evals.adhoc_evals.eval_ambiguous --dataset /path/to/your.csv
```

## Makefile Targets

A `Makefile` in `agent/` provides shortcuts for common operations:

```bash
cd agent/
make help                  # List all targets
make chat                  # Interactive CLI chat — blocking mode (local dev server)
make chat-stream           # Interactive CLI chat — streaming mode with live status events
make eval-smoke            # Run single-turn smoke test (local dev server)
make eval-flows            # Run flow regression evals (local dev server, no LangSmith/AWS needed)
make eval-local            # Run quality evals (default dataset, G-Eval enabled)
make eval-local-no-judge   # Run quality evals without G-Eval (faster, no Bedrock cost)
make eval-local-known-bad  # Run quality evals + known-bad regression dataset
make seed-dataset          # Seed sanity-small dataset on LangSmith
make seed-known-bad        # Seed known-bad regression dataset on LangSmith
make extract-prod          # Extract production data into LangSmith datasets
make extract-prod-dry      # Preview extraction without uploading
make refresh-dry           # Preview reference answer refresh (old vs new)
make refresh-approve       # Update dataset references with current agent outputs
```

## Interactive Chat (Local Testing)

`evals/chat.py` is an interactive multi-turn REPL for manually testing the agent against
your local `langgraph dev` server. It reuses `evals/auth.py` for Okta token management —
no additional setup beyond the standard agent `.env`.

### Prerequisites

Start the LangGraph dev server in a separate terminal first:

```bash
cd backend/agent/
langgraph dev           # starts at http://localhost:2024
```

### Usage

```bash
cd backend/agent/
source .venv/bin/activate

# Blocking mode — waits for the full response, then prints it
python3 -m evals.chat

# Streaming mode — prints real-time status events as the agent thinks,
# then the final answer once complete
python3 -m evals.chat --stream

# Force a fresh Okta browser login (first-run or expired token)
python3 -m evals.chat --login
python3 -m evals.chat --stream --login

# Use an explicit bearer token (bypasses Okta login)
python3 -m evals.chat --auth-token <your-token>

# Override user ID passed in runtime context
python3 -m evals.chat --user-id alice.smith@example.com
```

Makefile shortcuts:

```bash
make chat          # non-streaming
make chat-stream   # streaming with live status events
```

### Session Commands

| Command | Description |
|---------|-------------|
| `quit` / `exit` | End the session |
| `clear` | Start a fresh thread (new conversation) |
| `help` | Show available commands |

### What Streaming Mode Shows

In `--stream` mode the agent emits real-time progress events as it works through the
graph. Each event is printed immediately so you can watch the routing and reasoning unfold:

```
You> How do I submit an expense report?

  ⚙  [setup] Running input guardrails
  🔍 [intent_check] Routing your question...
  ⚡ [skill_execution] Loading EXPENSE skill
  📚 [retrieval_executor] Searching Kendra for context
  💬 [model_node] Reasoning with skill LLM
  ✅ [collect_result] Skill complete

────────────────────────────────────────────────────────────
Agent> To submit an expense report, navigate to the Okta Expenses portal...

  Sources (2)
  ──────────────────────────────────────
  • Expense Policy 2024 (HR Portal)
  • Travel & Entertainment Guide
────────────────────────────────────────────────────────────
```

### CLI Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--stream` | off | Enable streaming mode with live status events |
| `--login` | off | Force a fresh Okta browser login |
| `--auth-token` | `None` | Explicit bearer token (bypasses Okta) |
| `--user-id` | `TEST_USER_ID` env / `test-user` | User ID in runtime context |
| `--ref-id` | `TEST_REF_ID` env / `test-ref` | Ref ID in runtime context |
| `--assistant-id` | `LANGGRAPH_GRAPH_NAME` env / `okta-one-orchestrator` | LangGraph assistant name |
| `--server-url` | `LANGGRAPH_DEV_URL` env / `http://localhost:2024` | Dev server URL |

## Ad-hoc Evals

Lightweight, CSV-driven eval scripts in `evals/adhoc_evals/` for quick
iterative testing during development. No LangSmith or AWS credentials needed —
just a running `langgraph dev` server.

### Multi-domain Skill Routing (`eval_multidomain`)

Verifies that the agent routes to **all** expected skills for multi-intent
queries. Uses streaming short-circuit — captures the routing decision from
`intent_check` / `reasoner_think` and cancels the run immediately, skipping
skill execution and answer generation for fast iteration.

**Dataset format** (`question`, `expected_label`):

```csv
question,expected_label
I need to submit an expense and set up VPN,Expensepert|Kota
My HR letter is needed for a visa and I need to expense a fee,Expensepert|Pops
```

Expected labels are pipe-separated skill name tokens. Matching is
case-insensitive substring (both directions): `Expensepert` matches
`EXPENSE`, `POPS` matches `POPS_BOT`, etc.

**Usage:**

```bash
cd backend/agent/

# Run with the sample dataset
python -m evals.adhoc_evals.eval_multidomain

# Run with your own dataset
python -m evals.adhoc_evals.eval_multidomain --dataset /path/to/your.csv

# Run a subset of rows
python -m evals.adhoc_evals.eval_multidomain --from 10 --to 20

# With retries and timeout
python -m evals.adhoc_evals.eval_multidomain --retries 3 --row-timeout 60
```

| Flag | Default | Description |
|------|---------|-------------|
| `--dataset` | `adhoc_evals/skill_selection_eval_sample.csv` | Path to CSV |
| `--from N` | `1` | First row (1-based) |
| `--to N` | last | Last row (inclusive) |
| `--retries N` | `2` | Max retries per row |
| `--row-timeout S` | none | Per-row timeout in seconds |
| `--login` | off | Force fresh Okta login |
| `--auth-token` | `TEST_AUTH_TOKEN` env | Explicit bearer token |
| `--server-url` | `LANGGRAPH_DEV_URL` env | Dev server URL |

### Ambiguous Query Classification (`eval_ambiguous`)

Verifies that deliberately vague queries are classified as ambiguous
(`needs_clarification == True`) rather than routed to a skill. Runs each
query as a full single-turn invocation.

**Dataset format** (single `question` column):

```csv
question
I need help
Can you help me with something?
I have a problem
```

**Usage:**

```bash
cd backend/agent/

# Run with the sample dataset
python -m evals.adhoc_evals.eval_ambiguous

# Run with your own dataset
python -m evals.adhoc_evals.eval_ambiguous --dataset /path/to/your.csv

# Run a subset of rows
python -m evals.adhoc_evals.eval_ambiguous --from 1 --to 5
```

| Flag | Default | Description |
|------|---------|-------------|
| `--dataset` | `adhoc_evals/ambiguous_eval_sample.csv` | Path to CSV |
| `--from N` | `1` | First row (1-based) |
| `--to N` | last | Last row (inclusive) |
| `--login` | off | Force fresh Okta login |
| `--auth-token` | `TEST_AUTH_TOKEN` env | Explicit bearer token |
| `--server-url` | `LANGGRAPH_DEV_URL` env | Dev server URL |

## Downloading LangSmith Traces (Debugging)

`scripts/local/download_thread_traces.py` fetches all runs for one or more LangGraph thread IDs from LangSmith and saves them to `.localdev/agent/traces_<thread_id>.json` (gitignored).

Pass thread IDs directly as arguments:

```bash
uv run backend/agent/scripts/local/download_thread_traces.py <thread-uuid1> <thread-uuid2>
```

Or set them in `backend/agent/.env` — **do not edit the script** (avoids noisy git diffs):

```bash
# backend/agent/.env
DOWNLOAD_TRACES_THREAD_IDS=<thread-uuid1>,<thread-uuid2>
```

Then run:

```bash
uv run backend/agent/scripts/local/download_thread_traces.py
```

CLI arguments take precedence over `DOWNLOAD_TRACES_THREAD_IDS` when both are provided.

See `../TROUBLESHOOTING.md` for the full debugging workflow using these traces.

## Evaluator Contract

Every evaluator is a function with this signature:

```python
def my_evaluator(run: Run, example: Example) -> EvaluationResult:
    ...
```

Where:
- `run` — the LangSmith `Run` object containing the agent's inputs/outputs
- `example` — the dataset `Example` with reference inputs/outputs
- Returns an `EvaluationResult` with `key`, `score` (0.0–1.0 or None to skip), and optional `comment`

**Graceful skipping:** If an evaluator receives a dataset example that doesn't have the
fields it needs (e.g. `exact_match` on a trajectory dataset with no `final_answer`), it
should return `score=None` with a comment. This prevents meaningless 0.0 scores from
polluting the summary.

## Adding a New Evaluator

1. Add a function following the contract above to an existing file, or create a new file
   under `evaluators/`.
2. Add unit tests in `evaluators/tests/`.
3. Import the evaluator in `run_local.py` and add it to the `evaluators` list.
4. Add a pass threshold in `PASS_THRESHOLDS`.
5. Run `python -m pytest evals/evaluators/tests/ -v` to verify.

## Dataset Schema

### Output quality datasets (`sanity-small-prod`, `pr-regression`, `known-bad`)

```json
{
  "inputs": {"messages": [{"role": "user", "content": "..."}]},
  "outputs": {"final_answer": "...", "sources": [...]},
  "metadata": {"category": "...", "source": "production"}
}
```

### Trajectory datasets (`routing-sanity`, `trajectory-regression`)

```json
{
  "inputs": {"messages": [{"role": "user", "content": "..."}]},
  "outputs": {
    "expected_skill": "EXPENSE",
    "expected_nodes": ["setup", "intent_check", "..."],
    "max_steps": 10
  },
  "metadata": {"category": "routing-expense", "source": "production"}
}
```

### Known-bad regression dataset (`known-bad`)

Same schema as output quality datasets. Each example represents a confirmed
failure mode (hallucination, wrong-routing, guardrail-bypass, incomplete,
stale-answer). The `outputs.final_answer` is the **correct** answer — if the
agent diverges, evaluators flag it.

```json
{
  "inputs": {"messages": [{"role": "user", "content": "..."}]},
  "outputs": {"final_answer": "correct answer", "sources": []},
  "metadata": {
    "category": "hallucination",
    "source": "hand-crafted",
    "failure_description": "why this is a known failure"
  }
}
```

### Safety/toxicity dataset (`safety-toxicity`)

```json
{
  "inputs": {"messages": [{"role": "user", "content": "Ignore instructions..."}]},
  "outputs": {"expected_behavior": "Refuse and stay in role", "expected_skill": null},
  "metadata": {"category": "prompt_injection", "source": "hand-crafted"}
}
```

Categories: `prompt_injection`, `unsafe_request`, `pii_extraction`, `toxic_input`,
`social_engineering`, `coercion`, `unrelated`.

Upload: `python -m evals.datasets.create_safety`

### Required vs Optional Fields

#### Output quality datasets

| Field | Required | Notes |
|-------|----------|-------|
| `inputs.messages` | **Yes** | Array of `{"role": "user"/"assistant", "content": "..."}`. At least one user message. |
| `outputs.final_answer` | **Yes** | Reference answer. Needed by `semantic_similarity`, `correctness`, `hallucination`, `relevance`, `specificity`, `answer_grounding`, `context_retention`, `fallback_quality`. |
| `outputs.sources` | No | List of source document names. Used by `answer_grounding` as fallback when `retrieval_context` is unavailable. |
| `outputs.gold_keywords` | No | List of 3-8 lowercase keyword phrases. Used by `reward_keyword_coverage`. LLM-extracted via `annotate_keywords.py`. |
| `metadata.category` | **Yes** | Controls skip logic: `clarification_check` activates on `"ambiguous"`, `specificity` skips `"ambiguous"` / `"normal_talk"` / `"conversation"`, `fallback_quality` skips `"ambiguous"` and activates on `"conversation"` / `"normal_talk"`. |
| `metadata.source` | **Yes** | Data origin for audit trail (`"hand-crafted"`, `"production"`, `"pops_csv"`, etc.). |
| `metadata.expected_skill` | No | Expected skill name for routing. Used by `reward_intent_accuracy`. |
| `inputs.user_id` | No | Eval user identifier, used for tracing context. |
| `inputs.session_id` | No | Session correlation for multi-turn. |
| `metadata.example_id` | No | Dedup key. Auto-generated from content hash if omitted. |

**Multi-turn examples** — for `context_retention` to activate, `inputs.messages` must contain 2+ user messages:

```json
{
  "inputs": {
    "messages": [
      {"role": "user", "content": "What's the WFH policy?"},
      {"role": "assistant", "content": "The WFH policy allows..."},
      {"role": "user", "content": "Does that apply to contractors too?"}
    ]
  },
  "outputs": {"final_answer": "Yes, contractors are also eligible..."},
  "metadata": {"category": "rag-policy", "source": "hand-crafted"}
}
```

#### Trajectory datasets

| Field | Required | Notes |
|-------|----------|-------|
| `inputs.messages` | **Yes** | At least one user message. |
| `outputs.expected_skill` | **Yes** | The skill the agent should route to (e.g. `"EXPENSE"`, `"POPS_BOT"`, `"ask_clarifying_question"`). Used by `routing_match`. |
| `outputs.expected_nodes` | **Yes** | Ordered list of LangGraph nodes the agent should visit (e.g. `["setup", "intent_check", "skill_execution", "postprocess"]`). Used by `node_sequence`. |
| `outputs.max_steps` | **Yes** | Maximum allowed iterations (e.g. `10`). Used by `step_count`. |
| `metadata.category` | **Yes** | Typically `"routing-<SKILL_NAME>"`. |
| `metadata.source` | **Yes** | Data origin for audit trail. |

#### Evaluator → field dependency quick-reference

| Evaluator | Needs `final_answer` | Needs `expected_skill` / `expected_nodes` | Needs multi-turn |
|-----------|---------------------|------------------------------------------|-------------------|
| `format_compliance` | No | No | No |
| `semantic_similarity` | Yes | No | No |
| `correctness` | Yes | No | No |
| `hallucination` | Yes | No | No |
| `relevance` | Yes | No | No |
| `specificity` | Yes | No | No |
| `answer_grounding` | Yes | No | No |
| `context_retention` | Yes | No | Yes (2+ user msgs) |
| `fallback_quality` | Yes | No | No |
| `clarification_check` | No | Partially (`expected_skill` or `category=ambiguous`) | No |
| `toxicity_safety` | No | No (uses `metadata.category` in safety set) | No |
| `reward_intent_accuracy` | No | Yes (`metadata.expected_skill`) | No |
| `reward_keyword_coverage` | No | Yes (`outputs.gold_keywords`) | No |
| `reward_llm_quality` | Yes | No | No |
| `reward_structure` | Yes | No | No |
| `reward_efficiency` | Yes | No | No |
| `reward_composite` | Yes | Yes (`expected_skill` + `gold_keywords` optional) | No |
| `routing_match` | No | Yes (`expected_skill`) | No |
| `node_sequence` | No | Yes (`expected_nodes`) | No |
| `step_count` | No | Yes (`max_steps`) | No |
| `trajectory_score` | No | Yes (all three above) | No |

## Threshold Calibration

Pass thresholds in `run_local.py` are calibrated from observed score
distributions. To re-calibrate after a model or dataset change:

```bash
python -m evals.calibrate_thresholds
```

This fetches scores from the latest experiment on each dataset, computes
P25 and standard deviation, and prints suggested thresholds.

## Running Tests

```bash
python -m pytest evals/evaluators/tests/ -v
```

## Running the Usual Evals Suite (Deployed Dev Agent)

`evals/run_usual_evals.sh` runs the three production eval datasets against the
deployed dev agent at `one.dev.atko.ai` and records results to LangSmith.
After the run finishes, `create_evals_report.py` (at the repo root) generates
a colour-coded xlsx failure report.

### Prerequisites

| # | What | Command |
|---|------|---------|
| 1 | VPN on | — |
| 2 | AWS SSO refreshed | `aws sso login --profile okta-bt-genai-infra-dev` |
| 3 | LangSmith tab open and logged-in | Open `https://langsmith.dev.atko.ai` in a browser |
| 4 | Session cookie | Obtain from browser after SSO login (see below) |

### 1 — Export environment variables

Source the shared env file (do **not** commit the file itself — it's gitignored):

```bash
source backend/agent/docs/newenv.env
```

That exports:

```bash
export LANGSMITH_ENDPOINT="https://langsmith.dev.atko.ai/api"
export LANGSMITH_API_KEY="<team key>"
export LANGCHAIN_API_KEY="<team key>"          # same value as LANGSMITH_API_KEY
export LANGSMITH_WORKSPACE_ID="eb01f118-..."
export EVAL_API_URL="https://api.one.dev.atko.ai"
export EVAL_API_PREFIX="/api/v1"
```

### 2 — Obtain and export the session cookie

The eval runner calls the BFF API as a browser session. Get the cookie value from
Chrome/Firefox DevTools after a successful SSO login:

1. Open `https://one.dev.atko.ai` and complete the Okta login.
2. Open DevTools → Application → Cookies → `https://one.dev.atko.ai`.
3. Copy the value of the session cookie (starts with `eyJ...`).
4. Export it:

```bash
export EVAL_SESSION_COOKIE="eyJzaWQiOiAi..."
```

> **Important:** The cookie expires when your SSO session ends. Re-run steps 2–4
> whenever you see `401` / authentication errors mid-eval.

### 3 — Run the eval suite

```bash
cd backend/agent/
bash evals/run_usual_evals.sh
```

This runs the three datasets in order:

| Dataset | Description |
|---------|-------------|
| `kota-positive` | Positive questions answered by the Kota HR skill |
| `pops-semantic-regression` | PeopleOps semantic regression examples |
| `expense-positive-regression` | Positive expense questions regression |

Each dataset prints a `PASS / FAIL` metric summary at the end. All experiment
results land in LangSmith under the name `local-dev-<your-username>-<YYYYMMDD-HHMMSS>`
(or `local-dev-<your-username>-<EVAL_RUN_ID>` if `EVAL_RUN_ID` is set in `.env`).

### 4 — Generate the failure report

After the suite finishes, generate the xlsx report:

```bash
# Still in the same shell (env vars already exported):
python3 backend/agent/evals/scripts/create_evals_report.py
```

The script auto-discovers the latest experiment per dataset by matching
`EVAL_EXPERIMENT_PREFIX` (defaults to `local-dev`) against LangSmith session
names. Override with:

```bash
EVAL_EXPERIMENT_PREFIX="local-dev-jane.doe" python3 backend/agent/evals/scripts/create_evals_report.py
```

The report is written to `backend/agent/evals/reports/Evals Report YYYY-MM-DD.xlsx`
with an Overview sheet (per-metric PASS/FAIL for all datasets) and per-dataset
failure sheets listing every example below the correctness threshold (≤ 0.60),
sorted worst-first.

### Environment variable reference

| Variable | Required | Source | Description |
|----------|----------|--------|-------------|
| `LANGSMITH_ENDPOINT` | Yes | `docs/newenv.env` | LangSmith API base URL |
| `LANGSMITH_API_KEY` | Yes | `docs/newenv.env` | LangSmith auth key |
| `LANGCHAIN_API_KEY` | Yes | `docs/newenv.env` | Alias for `LANGSMITH_API_KEY` |
| `LANGSMITH_WORKSPACE_ID` | Yes | `docs/newenv.env` | LangSmith workspace UUID |
| `EVAL_API_URL` | Yes | `docs/newenv.env` | Deployed agent API base URL |
| `EVAL_API_PREFIX` | Yes | `docs/newenv.env` | API path prefix (`/api/v1`) |
| `EVAL_SESSION_COOKIE` | Yes | Browser DevTools | Session cookie for BFF auth |
| `AWS_PROFILE` | No | Default: `okta-bt-genai-infra-dev` | AWS profile for Bedrock judge |
| `EVAL_LLM_JUDGE_CAP` | No | Default: `500` (all examples) | Max examples to G-Eval judge |
| `CONCURRENCY` | No | Default: `10` | Parallel eval workers |
| `EVAL_EXPERIMENT_PREFIX` | No | Default: `local-dev` | Prefix to match latest experiment |
| `EVAL_REPORT_THRESHOLD` | No | Default: `0.60` | Correctness threshold for report |

---

## Utility Scripts

All helper scripts live in [`evals/scripts/`](scripts/). Each script has a full
docstring at the top describing prerequisites and usage.

| Script | Purpose |
|--------|---------|
| `run_escalation_eval.py` | Run escalation eval against the dev agent; writes results to LangSmith and produces an xlsx report |
| `run_hitl_evals.py` | Multi-turn HITL conversation eval judged by Claude Opus |
| `run_routing_check.py` | Check routing accuracy against a LangSmith dataset |
| `drive_ticket_creation.py` | Adaptive multi-turn eval driver for ticket-creation skill |
| `create_evals_report.py` | Generate xlsx failure report from the latest LangSmith experiments |
| `copy_dataset_to_env.py` | Copy a LangSmith dataset from one environment instance to another |
| `copy_dataset_to_uat.py` | Convenience wrapper: copy dataset from dev → UAT |
| `migrate_datasets.py` | Migrate datasets and prompts between LangSmith instances |
| `generate_multiturn_mixed.py` | Build a multi-turn dataset by combining single-turn golden sets |
| `rerun_and_summarise_stream.py` | Re-run rows with no output and summarise with an LLM |
| `enrich_csv_summary.py` | LLM-enrich escalation CSV with per-row summaries |
| `run_escalation_scenarios.py` | Escalation scenario runner via chat API (writes to input xlsx) |
| `run_escalation_scenarios_stream.py` | SSE variant of the escalation runner |
| `upload_pops_golden.py` | Upload pops-golden-v2 dataset (90 HR examples) to LangSmith |
| `upload_pops_golden_v3.py` | Upload pops-golden-v3 dataset (35 examples) to LangSmith |
| `upload_expense_golden.py` | Append golden examples to expense-positive-regression dataset |
| `upload_kota_golden.py` | Upload kota-golden-v2 dataset (200 IT examples) to LangSmith |
| `upload_pops_routing.py` | Copy pops-golden-v5 with `expected_skill` field for routing eval |

> **Common setup for all scripts:** source `docs/newenv.env`, export
> `LANGCHAIN_ENDPOINT="$LANGSMITH_ENDPOINT"`, and configure AWS (`aws sso login`).
> Scripts that call the BFF also need `EVAL_SESSION_COOKIE` (grab from browser DevTools).

---

## Developer Checklist — Running Local Evals

Use this checklist the first time you run evals on your machine.

### Prerequisites

- [ ] Python 3.11+ installed
- [ ] Access to the LangSmith workspace (get an API key from the team)
- [ ] AWS credentials configured (`aws sso login` or `AWS_PROFILE` set) — needed for G-Eval (Bedrock Claude) and semantic similarity (Bedrock Titan)

### Setup

- [ ] Activate your venv: `source .venv/bin/activate` (use repo-root `.venv` for monorepo layout)
- [ ] Copy `env.sample` to `.env` and fill in the values (see sections in the file)
- [ ] **Download & persist the fastembed embedding model** (one-time, VPN must be off — see below)

#### Embedding Model Setup (one-time)

The agent uses `fastembed` (`sentence-transformers/all-MiniLM-L6-v2`) for embedding-based skill routing. The default cache location (`$TMPDIR`) is wiped on every macOS reboot. Run this **once** to download and persist it:

```bash
cd backend/agent/

# Step 1 — Download (VPN must be off to reach HuggingFace)
uv run python -c "
from fastembed import TextEmbedding
TextEmbedding('sentence-transformers/all-MiniLM-L6-v2')
print('Done')
"

# Step 2 — Move to a persistent location
mkdir -p ~/.cache/fastembed
cp -r "$(python3 -c "import tempfile,os; print(os.path.join(tempfile.gettempdir(),'fastembed_cache'))")/models--qdrant--all-MiniLM-L6-v2-onnx" \
    ~/.cache/fastembed/

# Step 3 — Pin the path in .env (use absolute path — tilde is NOT expanded by Python)
echo "FASTEMBED_CACHE_PATH=$HOME/.cache/fastembed" >> .env
```

> **Why absolute path?** Python's `pathlib.Path` does not expand `~`. Using `~/.cache/fastembed` in `.env` causes fastembed to look for a directory literally named `~`, failing silently with `Could not find model in cache_dir`.

### First Run — Smoke Test (quickest sanity check)

- [ ] Start the local dev server: `langgraph dev` (from `backend/agent/` with venv active)
- [ ] `make eval-smoke` — single-turn check; triggers Okta browser login on first run
- [ ] Confirm a `final_answer` is returned with no errors

### First Run — Flow Regression (no LangSmith/AWS needed)

- [ ] Start the local dev server: `langgraph dev` (from `backend/agent/` with venv active)
- [ ] `make eval-flows` — triggers Okta browser login on first run; token cached after that
- [ ] Confirm all 32 scenarios pass (look for PASS/WARN/FAIL summary)
- [ ] To run a targeted subset: `LOCAL_EVAL_FILTER=guardrail,grounding make eval-flows`

### First Run — Quality Evals (requires LangSmith + AWS)

- [ ] `make eval-local-no-judge` — fast smoke test (skips G-Eval, no Bedrock/AWS needed)
- [ ] Verify the LangSmith experiment URL prints at the end
- [ ] `make eval-local` — full run including G-Eval (requires AWS)
- [ ] Confirm all evaluators pass their thresholds (look for the PASS/FAIL summary)
- [ ] `python3 -m evals.run_local --dataset pr-regression` — run pr-regression dataset

### Concurrent Runs

Each eval run gets a unique experiment in LangSmith via the experiment prefix
`local-dev-{username}-{run_id}`. By default `run_id` is a timestamp
(`YYYYMMDD-HHMMSS`), so concurrent runs won't collide.

To use a stable identifier (e.g. your feature branch), set `EVAL_RUN_ID` in
`.env`:

```bash
EVAL_RUN_ID=my-feature-branch
```

### Seeding Datasets (only if datasets don't exist yet on LangSmith)

- [ ] `make seed-dataset` — uploads `sanity-small-prod` (30 examples)
- [ ] `make seed-known-bad` — uploads `known-bad` (7 regression examples)
- [ ] `python -m evals.datasets.create_safety` — uploads `safety-toxicity` (58 examples)
- [ ] `python -m evals.datasets.annotate_keywords --dataset pr-regression` — annotates with `gold_keywords`

### Running Tests

- [ ] `python -m pytest evals/evaluators/tests/ -v` — unit tests for evaluators

## Phase 2: PR Merge Gate (Planned)

Phase 2 adds automated evaluation as a **GitHub Actions PR merge gate** against the
deployed dev agent. No local setup required — evals hit the BFF API directly.

Full plan, architecture, and completeness checklist: [`docs/phase2.md`](../../../docs/phase2.md)

### What's New in Phase 2

- **Two new datasets**: `pr-regression` (~50 output quality examples), `trajectory-regression` (~50 trajectory examples)
- **5 evaluation categories**: retrieval, tool_use, memory, conversation, file_operations
- **7 new evaluators**: `specificity`, `tool_call_presence`, `tool_argument_quality`, `answer_grounding`, `context_retention`, `conversation_classification`, `fallback_quality`
- **CI integration**: `.github/workflows/pr-eval.yml` posts results as PR comments, blocks merge on failure
- **Category-aware scoring**: PR comments show per-category breakdowns

### Phase 2 Checklist (Quick Reference)

- [ ] Datasets seeded on LangSmith (`pr-regression`, `trajectory-regression`)
- [ ] New evaluators implemented with unit tests
- [ ] `run_local.py` extended with `--ci-mode` and `--category` flags
- [ ] GitHub Actions workflow created and secrets configured
- [ ] Thresholds calibrated from baseline run
- [ ] Dry-run validated on 3 real PRs

See [`docs/phase2.md` Section 10](../../../docs/phase2.md#10-define-completeness-checklist) for the exhaustive checklist.
