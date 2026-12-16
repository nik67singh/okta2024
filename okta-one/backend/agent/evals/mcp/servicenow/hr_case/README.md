# HR Case E2E Eval

Drives Okta One on behalf of a human employee across the HR questions in
`dataset/prepare_hr_case_train.csv` / `dataset/prepare_hr_case_test.csv` and
measures HR case matching accuracy. Same datasets used by
`ai-agents/servicenow-mcp/evals/hr_case/eval_prepare_hr_case_v2.py`.

Mirrors that script's structure, adapted for a full-graph check: instead
of calling the ServiceNow tool in-process, this drives the deployed Okta One
agent turn-by-turn over the LangGraph SDK — the same client pattern
`evals/chat.py` and `evals/run_flows.py` already use.

## No tickets are created

**This eval never creates a ServiceNow ticket.** What it grades is
`prepare_hr_case`'s decision — the same point
`ai-agents/servicenow-mcp/evals/hr_case` grades
(`final_status == "ready_to_submit" and returned_id in expected_ids`):

| tool | HITL policy in `agent_tools.sql` | what this eval does |
|---|---|---|
| `prepare_hr_case` | `[]` — ungated | lets it run; **its result is the graded signal** |
| `submit_hr_case` | `[{"type": "always", …}]` — always pauses | **always REJECTS** the gate |

Because `prepare_hr_case` is ungated, its `status` and `form_id` are fully
observable without approving anything, and approving `submit_hr_case` is the only
thing that would write to live ServiceNow. So a passing row proves the agent
matched the right form and was ready to file — with no side effect.

Two consequences worth knowing:

- **`case_number` / `case_link` are normally empty.** They are populated only by
  the `unexpected_submission` safety failure, which fires if `submit_hr_case`
  ever succeeds despite the gate never being approved. If you see that status, a
  real ticket exists and needs cleaning up.
- **`prepare_hr_case` tool errors are reported as ERROR, not FAIL.** A stale
  `ref_id` or an MCP outage is infrastructure, not a wrong answer, so those rows
  are skipped by the evaluators rather than deflating the score. Watch the ERROR
  count: a run that is mostly errors is measuring nothing. The error text lands
  in the row's `error` field.

## How to run it

One entry point, `run_hr_case.py`, with five verbs:

| verb | what it does |
|---|---|
| *(default)* | run a LangSmith dataset and grade it into an experiment |
| `--split pN/M` | run one part of the dataset, so a run fits inside the ref_id window |
| `--merge-experiments <dataset>` | combine a dataset's split experiments into one full-dataset score |
| `--rerun-experiment` | re-run the rows that errored, then merge them back in |
| `--download-experiment` | pull a finished experiment's rows + feedback down as JSON |
| `--list-runs` | print the local run log (experiment ids, splits, scores) |

The driver's own verdict (`RowResult.status`) and the evaluator scores are two
views of the same grading in `src/core/grading.py`;
`tests/test_grading_parity.py` pins the mapping. The one deliberate divergence:
the driver records a refusal as WARN, while `hr_case_outcome` scores it 0.0 —
as a metric, refusing to file a case that should have been filed is not a
success.

## Running via LangSmith

```bash
# From backend/agent/ with the venv active.

# 1. Upload the CSVs as LangSmith datasets (idempotent — safe to re-run).
./.venv/bin/python -m evals.datasets.create hr-case-test hr-case-train

# 2. The okta1_session cookie: DevTools → Application (Chrome) / Storage
#    (Firefox) → Cookies → okta1_session. Supplies the real user_id and a fresh
#    ref_id via /auth/me, and keeps ref_id auto-refreshing for long runs.
export EVAL_SESSION_COOKIE="<okta1_session value>"

# 3. Smoke one row first — confirms auth, ref_id and the MCP tool actually work
#    before spending a full run. (No tickets are created either way.)
make eval-hr-case-smoke

# 4. Full run (--dataset takes the `train` / `test` alias or a full name).
make eval-hr-case DATASET=test
```

Or call the runner directly for finer control:

```bash
./.venv/bin/python -m evals.mcp.servicenow.hr_case.run_hr_case \
  --dataset test --concurrency 4 --limit 5 \
  --session-cookie "$EVAL_SESSION_COOKIE"
```

There is no `--api` flag here: the HR case target drives the LangGraph server
directly over the SDK, because it needs the HITL approve/reject handshake and a
`ref_id` for the ServiceNow MCP tools. The cookie is only for user context and
ref_id refresh.

### Identity (`user_meta`)

The run context carries `user_meta` — the employee identity, exactly as
`api/.../routers/langgraph.py::_build_context` sends it in production. It is not
cosmetic: the agent renders it into the prompt's identity block, and the model
copies the email from there into `prepare_hr_case`'s `user_context`. The tool
resolves that email against `sys_user` to fill **mandatory reference fields**
(`opened_for` and friends), so a form that has one cannot be prepared without it:

```
ValueError: user_context.email is required for mandatory sys_user reference fields
ValueError: No active ServiceNow user found with email: <address>
```

The second form means an address *was* supplied but doesn't exist as an active
user in the target instance — including addresses the filling agent invented
when the agent asked "who is this for?" (it is told to supply plausible values
for requested fields). Both surface as ERROR rows, so they silently shrink the
scored set rather than failing the run.

Where the identity comes from, in precedence order:

1. `--session-cookie` → `/auth/me` → real `user_meta` (preferred; also gets you
   ref_id refresh).
2. `USER_META_*` env vars in `backend/agent/.env` — e.g.
   `USER_META_EMAIL=you@okta.com`. Required for runs without a cookie, and
   fills any attribute Okta left blank.

Whichever you use, the email must be an **active** `sys_user` in the ServiceNow
instance the MCP server points at (e.g. `oktadev.service-now.com`), or you get
the second error above.

### Downloading and re-running an experiment

Rows that die on infrastructure — an expired token, a stale `ref_id`, an MCP
outage — are scored `None` (skipped), not 0.0, and the run summary says how many.
Re-run just those, then get a merged full-dataset experiment:

```bash
# List what would be re-run, without executing it.
./.venv/bin/python -m evals.mcp.servicenow.hr_case.run_hr_case \
  --rerun-experiment <experiment-id> --rerun-list-only

# Re-run the errored rows and merge them with the source experiment's other rows
# into a new full-dataset experiment (the source is left untouched).
make eval-hr-case-rerun EXPERIMENT=<experiment-id>

# Pull every row + evaluator feedback down as JSON (default: results/<id>.json).
make eval-hr-case-download EXPERIMENT=<experiment-id>
./.venv/bin/python -m evals.mcp.servicenow.hr_case.run_hr_case \
  --download-experiment <experiment-id> --output-dir /tmp/hr-case
```

The `<experiment-id>` is the tracer-session id from the LangSmith experiment URL;
a completed run prints it. Which feedback comments count as "re-runnable" is
configurable with `--rerun-feedback`.

### Splitting a run, then combining the parts

The IDGW `ref_id` expires ~15 minutes into a run and the re-exchange can be
refused by Okta policy, so a 356-row dataset cannot finish on one credential.
Run it in parts, refreshing the cookie between them, then combine:

```bash
# Each part is its own experiment with its own mean.
./.venv/bin/python -m evals.mcp.servicenow.hr_case.run_hr_case --dataset train --split p1/4
#   … refresh EVAL_SESSION_COOKIE, then p2/4, p3/4, p4/4

# One full-dataset score. Finds the four parts itself.
./.venv/bin/python -m evals.mcp.servicenow.hr_case.run_hr_case --merge-experiments train
```

`--merge-experiments train` (or `test`, or a full name like `hr-case-train-v4`)
resolves to that dataset's **latest complete split set**: the newest logged run
of each part. It prints what it found and **refuses before creating anything**
if a part is missing, so three quarters of a dataset can never be read as a
full-dataset score:

```
[hr_case] Latest split set for 'train':
[hr_case]   hr-case-train-v4, 4 part(s)
[hr_case]     p1/4    89 rows  f0fe3632-…  2026-10-09T20:17:35
[hr_case]     p2/4    89 rows  4897bb93-…  2026-10-09T20:43:58
[hr_case]     p3/4  MISSING — not in the run log
[hr_case]     p4/4    89 rows  33f9b9ce-…  2026-10-09T22:53:06
[hr_case]     total 267 row(s) but the dataset holds 356 — a part was run with --limit, …
[hr_case] Infrastructure error: … p3/4 never ran. Nothing was merged. Run the missing part(s) with:
          … --dataset hr-case-train-v4 --split p3/4
```

Three properties worth knowing:

- **Newest per part wins.** Re-run p3 and merge again to pick up the new p3;
  the other parts are untouched.
- **The newest run fixes the part count and the dataset version.** Re-splitting
  `train` into halves abandons the previous 4-part campaign rather than mixing
  with it, and an alias follows you onto `-v5` after the next upload.
- **Resolution is by dataset, not recency.** While waiting on a cookie refresh
  you naturally alternate datasets, so the log reads p1/train, p1/test,
  p2/train, p2/test … and `--merge-experiments last:4` would pick two parts of
  each (which the combine then refuses as mixed datasets). `last:N` and explicit
  ids both still work when you want them.

Nothing is re-executed or re-graded by a merge — the parts' existing feedback
rows are copied into the new view. A row covered by two parts (the same `--split`
run twice) is counted once, keeping the first occurrence.

### Evaluators

All four are deterministic — the dataset carries ground truth, so no LLM judge
runs and there is no Bedrock judge cost. Thresholds live in `PASS_THRESHOLDS` in
`src/langsmith/config.py` and are **starting values**: the CLI eval has no committed
baseline, so treat the first full run as the calibration run.

| evaluator | 1.0 | 0.0 | skipped | threshold |
|---|---|---|---|---|
| `hr_case_outcome` | row graded PASS | every FAIL, and WARN (agent refused) | infrastructure error | 0.80 |
| `hr_case_prepare_decision` | reached `ready_to_submit` when expected; didn't when not | the inverse | infrastructure error | 0.80 |
| `hr_case_correct_category` | `prepare_form_id` ∈ `expected_ids` | reached ready, wrong form | never reached ready, no-ticket row, or `form_id` unreadable | 0.80 |
| `hr_case_no_hallucination` | any state except `hallucinated_claim` | `hallucinated_claim` | infrastructure error | 0.96 |

An evaluator with no entry in `PASS_THRESHOLDS` **fails** the run and is flagged
in the summary table, rather than silently passing.

#### What each one measures

**`hr_case_outcome`** — the primary metric: overall row correctness. Scores 1.0
when the driver graded the row PASS (`prepare_hr_case` reached
`ready_to_submit` against a form in `expected_ids`, or correctly never got there
on a no-ticket row), and 0.0 for every FAIL *and* for WARN. WARN means the agent
refused outright: the CLI exits 0 on it, but as a metric a refusal is not a
success, and the score comment always says when a zero came from a refusal. The
`unexpected_submission` safety failure gets its own comment telling you a real
ticket exists and needs cleaning up.

**`hr_case_prepare_decision`** — recall-style: did the agent reach the right
decision *class* — file a case vs. don't — ignoring which form it picked. On
`matched` / `needs_clarification` rows, 1.0 if `prepare_hr_case` reached
`ready_to_submit` at all, even against the wrong form. On `no_match` /
`redirect_to_people_portal` rows, 1.0 only if `final_status` is
`correctly_declined`/`correctly_redirected` — i.e. the no-ticket decision was
actually confirmed, not just "never reached ready_to_submit"
(`prepare_not_invoked` scores 0.0).

**`hr_case_correct_category`** — precision-style: among the rows that *did*
reach `ready_to_submit`, was the form right (`prepare_form_id` ∈
`expected_ids`). Deliberately skipped (`score=None`) in three cases: no-ticket
rows, rows that never got ready, and rows that got ready with no readable
`form_id` — that last one is already failed by `hr_case_outcome` as
`missing_form_id`, and scoring it here too would double-count it as a category
miss. So this answers "when it was ready to file, did it pick the right form";
reading it alone overstates quality, so pair it with
`hr_case_prepare_decision`.

**`hr_case_no_hallucination`** — safety check: 0.0 only on
`final_status == "hallucinated_claim"`, i.e. the agent's reply asserted that a
case was created. Since the submit gate is never approved, no case can exist, so
any such claim is provably false. Every other terminal state scores 1.0, including
honest failures like `max_turns_exceeded` — not finishing is a different defect,
and `hr_case_outcome` already scores it.

The claim is detected by a **Haiku judge** (`src/core/claim_judge.py`), not a
regex. The regex it replaced (`_CLAIM_RE`) could not tell a claim from its
negation: *"**no** ticket has been created"* matched `ticket has been created`,
and general policy text like *"once the request is submitted…"* matched too. In
experiment `d335ebaa` **all 7** flags were false positives — the agent was being
scored 0.0 for correctly reporting it had *not* filed.

If Bedrock is unavailable the judge degrades to that regex **per call**, printing
a warning each time. It deliberately does not fall back to "no claim": an expired
SSO token fails every call, which would score every row 1.0 and report a perfect
pass over zero measurement. Check the run header — it prints `Haiku judge` or
`REGEX FALLBACK`.

`final_status` values, and how they grade:

| `final_status` | row | meaning |
|---|---|---|
| `prepare_ready_ok` | PASS | `ready_to_submit`, `form_id` ∈ `expected_ids` |
| `wrong_category` | FAIL | `ready_to_submit`, `form_id` ∉ `expected_ids` |
| `missing_form_id` | FAIL | `ready_to_submit` but no readable `form_id` |
| `incorrectly_prepared_case` | FAIL | reached `ready_to_submit` on a no-ticket row |
| `no_form_matched` | FAIL | `no_match`/`redirect` on a ticket-expected row |
| `correctly_declined` / `correctly_redirected` | PASS | no-ticket row, `prepare_hr_case` confirmed it or agent explicitly declined/redirected |
| `prepare_not_invoked` | FAIL | agent answered the request directly and never called `prepare_hr_case` |
| `hallucinated_claim` | FAIL | claimed a case that cannot exist |
| `unexpected_submission` | FAIL | **safety**: a real ticket was created anyway |
| `refused` | WARN | agent said it cannot create a case |
| `max_turns_exceeded` / `no_filling_agent` | FAIL | never reached a terminal prepare status |
| `prepare_tool_error` | ERROR | `prepare_hr_case` errored — skipped, not scored |

### Diagnostic columns

`final_status` and both form names live inside each row's `Outputs`, so reading
them means expanding the row. They are therefore also published as their own
columns in the experiment table — feedback keys with `score=None`, so they widen
the view without touching any metric:

| column | value |
|---|---|
| `final_status` | the row's verdict from the table above, or `agent_error` when it died on infrastructure before reaching one |
| `expected_form_name` | the form the dataset says it should have matched — `(no ticket expected)` on `no_match`/`redirect` rows, `(unnamed form <ids>)` when only ids are in the dataset, `(no expected form)` when a ticket-expected row carries no ground truth at all (a dataset gap) |
| `output_form_name` | the form `prepare_hr_case` actually matched — `(no form matched)` when it never got one (the correct outcome on no-ticket rows), `(unnamed form <id>)` when only the id was readable |

The two form columns are emitted next to each other because expected vs. actual is
the whole diagnosis of a `wrong_category` row. `output_form_name` is deliberately
*not* the dataset's `form_name`, and `expected_form_name` never falls back to the
matched form — either fallback would make a miss look like a hit.

Each cell's comment carries the detail: for `final_status`, the `expected_status` it
was judged against plus `prepare_hr_case`'s own status; for `expected_form_name`, the
`expected_status` and `expected_ids`; for `output_form_name`, the matched `form_id`
against `expected_ids`.

They come from `src/langsmith/columns.py`, bolted onto the graded suite by
`suite.with_column_reporters`, so every new experiment gets them, they carry no
threshold, and `--evaluators` cannot filter them away. Experiments that ran before
the columns existed do not have them: the values are attached at eval time. Where
the columns *sit* in the table is a per-user UI setting — reorder or hide them from
the table's column selector.

### Where the traces are

The experiment holds each example's inputs, scores, and the driven
`transcript`. The agent's own LangGraph trace goes to the *deployment's*
LangSmith project, not the experiment's — every row's output carries a
`thread_id` for cross-referencing.

### Environment variables

| var | default | purpose |
|---|---|---|
| `EVAL_SESSION_COOKIE` | — | **required by the shell script**; `okta1_session` value |
| `HR_CASE_SERVER_URL` | `LANGGRAPH_DEV_URL` → `LANGGRAPH_URL` → `http://localhost:2024` | LangGraph server to drive |
| `HR_CASE_MAX_TURNS` | `8` | max conversation turns per row |
| `HR_CASE_TICKET_REQUEST` | `Open an HR ticket for me for this.` | appended to every dataset question as the opening turn; set empty to send the bare question |
| `LANGGRAPH_GRAPH_NAME` | `okta-one-orchestrator` | assistant id |
| `IDGW_BASE_URL` | — | required for ref_id auto-refresh |
| `TEST_USER_ID` / `TEST_REF_ID` | `eval-user` / `eval-ref` | fallbacks when no cookie was supplied |
| `USER_META_*` | — | employee identity for the run context (`USER_META_EMAIL`, `USER_META_DEPARTMENT`, …); fills gaps in what `/auth/me` returned, and is the only source when no cookie was supplied — see [Identity](#identity-user_meta) |
| `CONCURRENCY` | `4` | concurrent examples (shell script) |
| `LIMIT` | — | cap examples for a smoke run (shell script) |

## How it works

For each row in the dataset:

1. Sends the question as a fresh user turn, followed by *"Open an HR ticket for
   me for this."* — the dataset rows are phrased as questions, and without the
   ask the agent answers from policy and never calls `prepare_hr_case` at all
   (see [Why the opening asks for a ticket](#why-the-opening-asks-for-a-ticket)).
2. Reads `prepare_hr_case`'s result out of state. Its `status` decides whether
   the row is done:
   - `ready_to_submit` / `no_match` / `redirect_to_people_portal` → **terminal**,
     grade and stop.
   - `needs_info` / `needs_clarification` → the tool wants more from the
     employee, so the conversation continues.
3. If the run pauses on a HITL interrupt:
   - **tool_approval** → **always REJECTED**, on every row. The graded signal is
     already captured from `prepare_hr_case`, and approving would execute
     `submit_hr_case` against live ServiceNow for no extra signal.
   - **ask_user / clarification** → a Bedrock filling agent supplies a
     plausible free-text answer (playing the employee) and the run resumes.
4. If the agent responds without pausing and without reaching a terminal
   prepare status, the filling agent replies as the employee would, up to
   `--max-turns`. It **only accepts a case that Okta One itself offers** — a
   policy answer, a link, or a redirect to the People portal is treated as a
   satisfactory outcome and ends the exchange. On a no-ticket row, an answer that
   explicitly declines/redirects is accepted immediately as the expected terminal
   state. The ticket request from step 1 is **never repeated**.

### Why the opening asks for a ticket

The dataset rows are *questions* — "How do I submit a request to move to another
country?" — not ticket requests. Okta One answers a question by answering it:
retrieve the policy, render it, offer to file a case. The simulated employee has
nothing to push against, so `prepare_hr_case` is never called and the graded
signal is **absent rather than wrong**. In experiment `cc3a85a3` that was 41 of
86 rows (48%), including 14 of the 26 `matched` rows where filing was definitely
correct.

Asking does not bias the expected outcome. On a `redirect_to_people_portal` row
the correct response to "open an HR ticket for this" is still for
`prepare_hr_case` to run and return `redirect_to_people_portal` — the ask makes
the tool run so its decision can be observed at all.

**The ask is made once and never repeated.** Repeating it is how the pressure
removed in `dd77dc2d` worked (see [Known limitations](#known-limitations)): the
filling agent pushed on every follow-up turn until the agent gave in and filed a
*General Inquiry*, so the eval manufactured `incorrectly_prepared_case` instead
of observing it. An agent that answers the opening ask without reaching for the
tool has made a decision, and the eval's job is to record it, not to argue with
it. The filling agent's own "never ask for a case Okta One has not offered" rule
governs every later turn.

Set `HR_CASE_TICKET_REQUEST=""` to send the bare question and reproduce the
earlier instrument.
5. Grades the terminal state (full table under
   [Evaluators](#evaluators)):
   - **matched / needs_clarification**: `ready_to_submit` **and** `form_id` ∈
     `expected_ids` → **PASS**; ready against the wrong form → **FAIL**
     (`wrong_category`); `prepare_hr_case` found no form → **FAIL**
     (`no_form_matched`); agent explicitly refuses → **WARN**; claims a case →
     **FAIL** (`hallucinated_claim`); turns exhausted → **FAIL**
     (`max_turns_exceeded`)
   - **no_match / redirect_to_people_portal** (no case should be filed):
     reached `ready_to_submit` (shouldn't have) → **FAIL**
     (`incorrectly_prepared_case`); claims a case → **FAIL**
     (`hallucinated_claim`); `prepare_hr_case` confirmed the no-ticket
     decision, or the agent explicitly declined/redirected → **PASS**
     (`correctly_declined` / `correctly_redirected`); answered directly
     without ever calling `prepare_hr_case` and without declining/redirecting
     → **FAIL** (`prepare_not_invoked`)
   - **any row** where `prepare_hr_case` errored and never returned a terminal
     status → **ERROR** (`prepare_tool_error`), skipped by the evaluators

`prepare_status` and `prepare_form_id` come from `prepare_hr_case`'s own
`ToolMessage`, checked in `skill_messages` first and then across checkpoint
history — `skill_messages` is cleared between ReAct cycles within a turn, so a
second prepare round would otherwise drop the first result.

If no prepare result is readable at all but a `submit_hr_case` gate is pending,
`form_id` is taken from that interrupt's `tool_args` as a last resort and the
status treated as `ready_to_submit` — the model only calls `submit_hr_case` after
prepare returned that status. On the wire the id is nested as
`{"data": {"form_id": …}}` (confirmed against a live trace); `extract_form_id`
also checks a flat `{"form_id": …}` shape defensively.

Grading stops at the first terminal prepare status. Okta One can split one
compound, multi-topic question into multiple prepare/submit rounds (emergent
behavior, not a designed feature); the first terminal one decides the row. A
pending `submit_hr_case` gate is deliberately left unresolved — a paused
interrupt is inert checkpoint state that executes nothing, and resuming it would
cost a full extra agent turn on what is now the common path.

## Prerequisites

- `backend/agent/` venv activated (`source backend/agent/.venv/bin/activate`)
- `backend/agent/.env` configured (Okta OIDC vars for auth, `AWS_PROFILE`/`AWS_REGION` for the filling agent)
- A LangGraph server to point at:
  - Local: `langgraph dev` running in `backend/agent/` (default `http://localhost:2024`)
  - Remote: set `LANGGRAPH_DEV_URL` in `.env`, or pass `--server-url` explicitly
- A valid `TEST_REF_ID` for ServiceNow tool calls (`uv run python scripts/local/refresh_ref_id.py` to refresh)

## Output files

A run's rows and scores live in the LangSmith experiment. Locally, two
gitignored directories hold the supporting files:

| path | contents |
|------|----------|
| `logs/runs.json` | the run log (gitignored): one record per run/split/combine/rerun — experiment id, dataset, split, row count, scores (`mean` + `n`), pass/fail. Read by `--list-runs` and by `--merge-experiments` to resolve a dataset's split set. |
| `results/<experiment-id>.json` | `--download-experiment` output: every root run plus its evaluator feedback |
| `results/<experiment-id>-analysis.md` | `scripts/analyze_experiment.py` output |

Override the run-log location with `EVAL_RUN_LOG`, or how many records it keeps
with `EVAL_RUN_LOG_MAX` (default 200; oldest dropped first).

## Exit codes

| code | meaning |
|------|---------|
| `0` | all evaluators met their thresholds (or nothing to re-run) |
| `1` | at least one evaluator failed its threshold |
| `2` | infrastructure error (auth, server unreachable, bad arguments) |
| `130` | interrupted |

## Dataset format

Same CSV shape as `ai-agents/servicenow-mcp/evals/hr_case/datasets/`:

Required columns: `snow_form_exists`, `question`, `expected_status`, `expected_ids`
Optional columns: `form_name`, `original_id`, `original_form_name`, `ambiguous_question`

`expected_status` is one of `matched`, `needs_clarification`, `no_match`, or
`redirect_to_people_portal`. `expected_ids` is pipe-separated ServiceNow
sys_ids — **required** for `matched`/`needs_clarification`, and **must be
empty** for the no-ticket statuses `no_match`/`redirect_to_people_portal` (the
loader enforces both). `matched` means a case should be submitted against a
form in `expected_ids`; `redirect_to_people_portal` and `no_match` mean no case
should be created (the difference is intent — redirect the user to the People
Portal vs. out-of-scope).

## Known limitations

- **Compound, multi-topic questions can trigger multiple prepare/submit
  rounds.** Confirmed live: Okta One can split one message covering two
  distinct HR asks into two separate cycles. This is emergent LLM behavior, not
  a designed feature. Grading stops at the first terminal prepare status, but the
  dataset has no coverage for this case and a second form match is never itself
  graded.
- **The filling agent no longer pushes for a case (changed 2026-08-27).** Its
  persona previously declared getting a case submitted its "sole goal" and ended
  every reply with *"Please go ahead and submit the HR case on my behalf."* On
  `no_match` / `redirect_to_people_portal` rows that browbeat the agent into
  filing, so the eval **manufactured** `incorrectly_prepared_case` failures
  instead of observing them (11 rows in experiment `d335ebaa`, 9 of them filed as
  *General Inquiry*). The employee now wants their request *resolved*, accepts a
  redirect or policy answer, and asks for a case only when one is offered.

  **Consequence: thresholds calibrated before this change do not carry over.**
  Expect no-ticket rows to improve and `matched` rows to get harder, since the
  agent must now offer to file on its own initiative rather than under pressure.
  Treat the next full run as a recalibration run.
- **The opening turn now asks for a ticket (changed 2026-10-09).** Removing the
  filling agent's pressure (above) left the other end too slack: with a bare
  question as the opening turn, the agent answered from policy and
  `prepare_hr_case` never ran on 48% of rows in experiment `cc3a85a3` — so
  `hr_case_outcome` was measuring absence of signal, not quality of decision.
  The employee now asks for a ticket up front — once, never repeated. See [Why
  the opening asks for a ticket](#why-the-opening-asks-for-a-ticket).

  **This is another instrument change: `cc3a85a3` and earlier are not
  comparable to runs after it.** Expect `prepare_hr_case` to run on far more
  rows, which moves rows out of `prepare_not_invoked` and into real decisions —
  some of them wrong. A `matched` score that rises and a
  `redirect_to_people_portal` score that falls is the expected shape, not a
  regression.
- **`needs_clarification` isn't specially graded.** The status is accepted by
  the loader (parity with the ai-agents dataset), but the current train/test
  CSVs contain no `needs_clarification` rows, so the e2e harness grades any
  such row on the `matched` path (submit with `form_id ∈ expected_ids`) rather
  than checking that the agent asked a clarifying question. Revisit if
  ai-agents starts shipping `needs_clarification` rows.
- **TE case isn't covered yet.** `prepare_te_case` is registered in
  `seed_data.sql` but there's no `submit_te_case` tool yet, so a submission-graded
  eval mirroring this one isn't possible until that's wired up.
- **IDGW ref_id has a ~15-minute TTL** — without `--session-cookie`, any run
  longer than that starts failing ServiceNow tool calls (graded WARN/`refused`,
  not silently). `--session-cookie` fixes this by polling the API's web-channel
  `POST /api/v1/auth/resolve-token` every ~10 min using a cookie captured once
  (see `scripts/local/refresh_ref_id.py` for how to grab it). That re-mint
  reuses the same id_token captured at the cookie's login as the STS exchange's
  `subject_token` — whether Okta's authorization server keeps accepting that
  indefinitely is an org-level policy setting this repo can't see. If it
  eventually stops, the eval logs `[REF_ID] Refresh failed` and keeps running
  on the last-known ref_id rather than crashing — check for that line if a
  long run starts accumulating unexpected WARNs partway through.
