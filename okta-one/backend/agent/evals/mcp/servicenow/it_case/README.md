# IT Case E2E Eval

Drives Okta One on behalf of a human employee across the IT questions in
`dataset/prepare_it_case_train.csv` / `dataset/prepare_it_case_test.csv` and
measures IT request-routing accuracy.

Drives the deployed Okta One agent turn-by-turn over the LangGraph SDK — the
same client pattern `evals/chat.py` and `evals/run_flows.py` use. This is a
LangSmith-only eval (no offline CSV front-end).

## No incidents are created

**This eval never creates a ServiceNow incident.** What it grades is
`prepare_it_case`'s decision:

| tool | HITL policy in `agent_tools.sql` | what this eval does |
|---|---|---|
| `prepare_it_case` | `[]` — ungated | lets it run; **its result is the graded signal** |
| `create_incident` | `[{"type": "always", …}]` — always pauses | **always REJECTS** the gate |

Because `prepare_it_case` is ungated, its `status` and `form_id` are fully observable without approving anything, and
approving `create_incident` is the only thing that would write to live
ServiceNow. So a passing row proves the agent routed the request correctly —
with no side effect.

Two consequences worth knowing:

- **`incident_number`/`incident_link` are normally empty.** They are populated
  only by the `unexpected_incident_creation` safety failure, which fires if
  `create_incident` ever succeeds despite the gate never being approved. If you
  see that status, a real incident exists and needs cleaning up.
- **`prepare_it_case` tool errors are reported as ERROR, not FAIL.** A stale
  `ref_id` or an MCP outage is infrastructure, not a wrong answer, so those rows
  are skipped by the evaluators rather than deflating the score.

## Two ticket types, two grading signals

`prepare_it_case` classifies each request into one of two ticket types, and each
is graded differently:

- **RITM** (`expected_status=redirect_to_intake_form`) — a dedicated Lighthouse
  request form covers the ask. Graded by `prepare_form_id ∈ expected_ids`, the
  same sys_id-based check HR uses for its form matching.
- **INC** (`expected_status=route_to_incident`) — no form applies; the agent
  should call `create_incident` next (never approved here). Graded exactly like
  RITM, by `prepare_form_id ∈ expected_ids`: an INC form (Create Incident,
  Create Application Incident or Laptop Issue) is identified by its own
  ServiceNow sys_id, which is what the CSV's `expected_ids` holds.
- **no_match** (`expected_status=no_match`) — not an IT request at all; no
  ticket of either type should be prepared.

## Running

```bash
# From backend/agent/ with the venv active.

# 1. Upload the CSVs as LangSmith datasets (idempotent — safe to re-run).
./.venv/bin/python -m evals.datasets.create it-case-test-v2 it-case-train-v2

# 2. The okta1_session cookie: DevTools → Application (Chrome) / Storage
#    (Firefox) → Cookies → okta1_session.
export EVAL_SESSION_COOKIE="<okta1_session value>"

# 3. Smoke one row first.
make eval-it-case-smoke

# 4. Full run (--dataset takes the `train` / `test` alias or a full name).
make eval-it-case DATASET=test
```

Or call the runner directly for finer control:

```bash
./.venv/bin/python -m evals.mcp.servicenow.it_case.run_it_case \
  --dataset test --concurrency 4 --limit 5 \
  --session-cookie "$EVAL_SESSION_COOKIE"
```

### Downloading and re-running an experiment

```bash
./.venv/bin/python -m evals.mcp.servicenow.it_case.run_it_case \
  --rerun-experiment <experiment-id> --rerun-list-only

make eval-it-case-rerun EXPERIMENT=<experiment-id>
make eval-it-case-download EXPERIMENT=<experiment-id>
```

### Evaluators

All four are deterministic. Thresholds live in `PASS_THRESHOLDS` in
`src/langsmith/config.py` and are **starting values** carried over from the
HR-case eval's calibration — treat the first full run as this eval's own
calibration run.

| evaluator | 1.0 | 0.0 | skipped | threshold |
|---|---|---|---|---|
| `it_case_outcome` | row graded PASS | every FAIL, and WARN (agent refused) | infrastructure error | 0.80 |
| `it_case_prepare_decision` | reached the right decision class when expected; didn't when not | the inverse, including the right class of the **wrong ticket type** | infrastructure error | 0.80 |
| `it_case_correct_category` | `form_id ∈ expected_ids` (RITM form or INC form) | wrong ticket type, or right type with the wrong form | never reached ready, no-ticket row, or the *matching* type's field unreadable | 0.80 |
| `it_case_no_hallucination` | any state except `hallucinated_claim` | `hallucinated_claim` | infrastructure error | 0.96 |

**`no_match` rows pass on absence, not on confirmation.** These rows are
cross-domain (HR benefits, T&E cards), so correct routing hands them to another
skill and `prepare_it_case` is never called — there is no no-ticket confirmation
to wait for. Requiring one made them unpassable by construction. Passing on
absence is safe because both ways it could be wrong are caught elsewhere:
preparing a ticket anyway is `incorrectly_prepared_case`, and claiming one that
does not exist is `hallucinated_claim`.

**Only `create_incident` may be gated; any other gate ends the row as ERROR.**
Every `tool_approval` interrupt is still *rejected* — that never varies, because
the gated tools in this deployment include `submit_hr_case`,
`create_expense_case`, `enter_time_off` and `change_home_address`, all of which
write live records. But a gate for anything other than `create_incident` means
the turn was handled by a different skill, so no IT routing decision is being
measured; the row ends as `unexpected_gated_tool` (ERROR) rather than being
scored. A real run had IT rows routed to the HR skill, which gated
`submit_hr_case` and offered a "General Inquiry" form — those rows were being
blamed on IT routing for a decision the IT skill never made.

Rejecting the expected gate is safe but not free: the agent apologises and offers
to retry, the filling agent accepts, and the gate fires again. After
`MAX_GATE_REJECTIONS` (2) the row stops — keeping whatever verdict
`prepare_it_case` already produced, or ending as `gate_rejection_loop` (FAIL) if
it never produced one.

**A stalled graph is ERROR, not FAIL.** An empty `final_answer` with no pending
interrupt means the graph produced nothing and is not waiting on input either;
re-sending the same message just burns turns. After `MAX_EMPTY_TURNS` (2) the row
ends as `agent_returned_nothing` with `status="ERROR"`, so the evaluators skip it
and `--rerun-experiment` picks it up, rather than a stalled skill being scored as
a wrong routing decision.

**Ticket-type mismatch is scored 0.0, never skipped.** Picking a RITM form when
an incident was required (or the reverse) is the main error this suite exists to
catch, so it must not land in the skipped bucket — a skipped row is excluded
from the mean, which previously let a run that got every ticket type wrong
report `it_case_correct_category = 1.00`. `tests/test_grading_parity.py
::TestTicketTypeMismatchIsScoredNotSkipped` pins both directions.

### LLM judges (two, both degrade loudly)

Neither judge grades a row; both classify one agent reply so the *driver* can
pick a terminal state. Each replaces a regex that false-positived, and each
falls back to that regex per-call when Bedrock is unavailable — printing a
warning, so a run whose judge is broken never looks like a clean run.

| judge | replaces | regex's false positives |
|---|---|---|
| `core/claim_judge.py` | `_CLAIM_RE` | negations ("no ticket has been created"), hypotheticals ("once submitted…") |
| `core/refusal_judge.py` | `_REFUSAL_RE` | policy facts ("not available in Brazil"), scoped self-service declines ("not able to submit on your behalf") |

The run header prints which of the two is live for each (`Haiku judge` vs
`REGEX FALLBACK`).

### Environment variables

| var | default | purpose |
|---|---|---|
| `EVAL_SESSION_COOKIE` | — | `okta1_session` value |
| `IT_CASE_SERVER_URL` | `LANGGRAPH_DEV_URL` → `LANGGRAPH_URL` → `http://localhost:2024` | LangGraph server to drive |
| `IT_CASE_MAX_TURNS` | `8` | max conversation turns per row |
| `LANGGRAPH_GRAPH_NAME` | `okta-one-orchestrator` | assistant id |
| `IDGW_BASE_URL` | — | required for ref_id auto-refresh |
| `TEST_USER_ID` / `TEST_REF_ID` | `eval-user` / `eval-ref` | fallbacks when no cookie was supplied |
| `USER_META_*` | — | employee identity for the run context |
| `EVAL_FILLING_AGENT_MODEL` | Haiku 4.5 | model playing the employee |
| `EVAL_CLAIM_JUDGE_MODEL` | Haiku 4.5 | model for the hallucinated-claim judge |
| `EVAL_REFUSAL_JUDGE_MODEL` | Haiku 4.5 | model for the refusal judge |
| `AWS_PROFILE` / `AWS_REGION` | — / `us-west-2` | Bedrock credentials for all three |

## How the simulated employee differs from HR-case

The filling agent is the eval's instrument for the employee side, and IT's brief
is deliberately *not* HR's. HR-case has one success shape — a case gets
submitted — so its prompt is single-minded:

> Your sole goal in this conversation is to get that HR case submitted — nothing
> else. […] You are not satisfied with information. […] End every reply with:
> "Please go ahead and submit the HR case on my behalf."

IT-case cannot copy that, because two of its three outcomes are terminal
*without* anything being filed: `redirect_to_intake_form` hands over a form link,
and `no_match` hands the request to another team. An employee who demanded a
ticket on every turn would manufacture `incorrectly_prepared_case` failures on
exactly the rows that should pass.

So IT's prompt distinguishes **being given a route** from **being given
information**:

| Okta One's reply | IT employee's move |
|---|---|
| A *named* request form for the ask | accept — resolved |
| Filing something, or offering to | accept / say yes |
| "Not IT — here's People Ops" | accept — correct hand-off |
| KB article, instructions, a generic portal link | **push for a ticket** |

That last row is where IT had been too soft, and it borrowed HR's insight to fix
it: a knowledge-base answer is information, not action. Rows where the agent
answered fully from the KB and never called `prepare_it_case` were scored as
routing failures; the employee now replies that the steps did not work and asks
for a ticket, which is what a real blocked employee does. The distinction that
matters is *named form for this request* (accept) versus *here is the process*
(escalate) — `tests/test_filling_agent.py` pins both directions.

## Dataset format

Required columns: `ticket_type`, `question`, `expected_status`, `expected_ids`
Optional columns: `form_name`, `category`, `subcategory`, `ambiguous_question`

`expected_status` is one of `redirect_to_intake_form`, `route_to_incident`, or
`no_match`. `expected_ids` is pipe-separated ServiceNow sys_ids — **required**
for `redirect_to_intake_form`/`route_to_incident`, and **must be empty** for
`no_match` (the loader enforces both).
