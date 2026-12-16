"""
Demo-first multiturn eval for the ServiceNow `prepare_hr_case` tool.

Drives the real (stateless) tool through scripted conversations: each scenario
starts with a user message, and on every turn the eval merges scripted answers
(or a form pick) into the accumulated `collected_data` and re-invokes the tool
until it reaches `ready_to_submit` or `no_match`. For each scenario it prints a
turn-by-turn transcript ending with the exact `collected_data` payload that
`submit_hr_case` will consume — the handoff contract for that tool.

Makes REAL Bedrock + ServiceNow calls (discovery + extraction), exactly like
evals.eval_classify. Needs AWS creds and SN_CATALOG_* env set.

Dataset (JSON)
──────────────
A list of scenarios. Each scenario:

    {
      "scenario": "address change (happy path)",
      "initial_message": "I need to update my home address",
      "user_context": {"full_name": "Jane Doe"},
      "form_id": null,
      "turns": [
        {"expect": "needs_info", "answers": {"home_address": "123 Main St"}},
        {"expect": "ready_to_submit"}
      ]
    }

  scenario         : free-text label (also the --only substring filter target)
  initial_message  : the user's turn-1 message
  user_context     : dict passed to the tool (drives auto-fill)
  form_id          : optional; if set, turn 1 skips discovery
  turns            : ordered list; each turn has
                       expect  : status the tool should return BEFORE this turn's
                                 reply is applied (soft assertion, ✓/✗, non-fatal)
                       answers : {field_name: value} merged when status is needs_info
                       pick    : a form_id to select when status is needs_clarification

Usage
─────
    # From okta_mcp_servers/servicenow-mcp/ with venv active:
    python -m evals.eval_prepare_multiturn
    python -m evals.eval_prepare_multiturn --dataset /path/to/other.json
    python -m evals.eval_prepare_multiturn --only address

Environment variables
─────────────────────
    AWS_REGION         AWS region for Bedrock (default: us-west-2)
    BEDROCK_MODEL_ID   Bedrock model id (default: claude-haiku-4-5 cross-region profile)
    SN_CATALOG_USER / SN_CATALOG_PASSWORD / SN_INSTANCE (or SN_CATALOG_BASE_URL)

Exit codes
──────────
    0  All scenarios passed
    1  At least one scenario failed or errored
    2  Infrastructure error (dataset missing/invalid, AWS/SN auth failure)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# ── Resolve paths and load .env ──────────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent          # evals/
_pkg_dir = _script_dir.parent                          # servicenow-mcp/
_env_path = _pkg_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_pkg_dir) not in sys.path:
    sys.path.insert(0, str(_pkg_dir))

from app.auth.config import BedrockConfig, CatalogConfig  # noqa: E402
from app.tools.prepare_case import PrepareCaseTools, PrepareResult  # noqa: E402

_DEFAULT_DATASET = _script_dir / "datasets" / "prepare_multiturn_sample.json"
_MAX_TURNS = 6
_VALID_EXPECT = {"needs_clarification", "needs_info", "ready_to_submit", "no_match"}


@dataclass
class Turn:
    expect: str
    answers: dict = field(default_factory=dict)
    pick: str | None = None


@dataclass
class Scenario:
    scenario: str
    initial_message: str
    user_context: dict = field(default_factory=dict)
    form_id: str | None = None
    turns: list[Turn] = field(default_factory=list)


def _load_scenarios(path: Path) -> list[Scenario]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in {path}: {e}") from e
    if not isinstance(raw, list):
        raise ValueError("Dataset root must be a list of scenarios")

    scenarios: list[Scenario] = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"scenario {i}: must be an object")
        if not (item.get("initial_message") or "").strip():
            raise ValueError(f"scenario {i}: missing initial_message")
        raw_turns = item.get("turns") or []
        if not raw_turns:
            raise ValueError(f"scenario {i}: needs at least one turn")
        turns: list[Turn] = []
        for j, t in enumerate(raw_turns, start=1):
            expect = (t.get("expect") or "").strip()
            if expect not in _VALID_EXPECT:
                raise ValueError(
                    f"scenario {i} turn {j}: invalid expect {expect!r} "
                    f"(must be one of {sorted(_VALID_EXPECT)})"
                )
            turns.append(Turn(
                expect=expect,
                answers=dict(t.get("answers") or {}),
                pick=t.get("pick"),
            ))
        scenarios.append(Scenario(
            scenario=(item.get("scenario") or f"scenario {i}").strip(),
            initial_message=item["initial_message"].strip(),
            user_context=dict(item.get("user_context") or {}),
            form_id=item.get("form_id"),
            turns=turns,
        ))
    return scenarios


@dataclass
class TurnResult:
    index: int
    user_input: str | None      # the reply applied to REACH this status (None on turn 1)
    status: str
    expect: str
    expect_ok: bool
    form_id: str | None = None
    form_name: str | None = None
    missing: list = field(default_factory=list)      # list[MissingField]
    options: list = field(default_factory=list)      # list[FormOption]
    clarifying_question: str | None = None
    suggestions: list = field(default_factory=list)
    summary: list = field(default_factory=list)
    collected_data: dict = field(default_factory=dict)
    applied_reply: dict | str | None = None           # answers dict or picked form_id


@dataclass
class ScenarioResult:
    scenario: str
    turns: list[TurnResult] = field(default_factory=list)
    final_status: str | None = None
    final_form_id: str | None = None
    final_form_name: str | None = None
    final_collected_data: dict = field(default_factory=dict)
    final_summary: list = field(default_factory=list)
    errored: bool = False
    error: str = ""
    latency_ms: int | None = None

    @property
    def reached_terminal(self) -> bool:
        return self.final_status in ("ready_to_submit", "no_match")

    @property
    def passed(self) -> bool:
        if self.errored:
            return False
        if not all(t.expect_ok for t in self.turns):
            return False
        return self.reached_terminal


def run_scenario(tools, scenario: Scenario, max_turns: int = _MAX_TURNS) -> ScenarioResult:
    """Drive the stateless tool through the scenario's scripted turns.

    `tools` is anything with a `.prepare_hr_case(user_message, user_context,
    form_id=None, collected_data=None) -> PrepareResult` method.
    """
    res = ScenarioResult(scenario=scenario.scenario)
    collected: dict = {}
    form_id = scenario.form_id
    user_message = scenario.initial_message
    applied_reply: dict | str | None = None
    user_input_for_turn: str | None = None

    started = time.monotonic()
    for i in range(max_turns):
        try:
            out: PrepareResult = tools.prepare_hr_case(
                user_message, scenario.user_context, form_id, collected,
            )
        except Exception as exc:  # noqa: BLE001 — eval surfaces any tool failure
            res.errored = True
            res.error = f"{type(exc).__name__}: {exc}"
            res.latency_ms = int((time.monotonic() - started) * 1000)
            return res

        turn = scenario.turns[i] if i < len(scenario.turns) else None
        expect = turn.expect if turn else "(none)"
        expect_ok = bool(turn) and out.status == turn.expect

        tr = TurnResult(
            index=i + 1, user_input=user_input_for_turn, status=out.status,
            expect=expect, expect_ok=expect_ok,
            form_id=out.form_id, form_name=out.form_name,
            missing=list(out.missing_fields), options=list(out.options),
            clarifying_question=out.clarifying_question,
            suggestions=list(out.suggestions), summary=list(out.summary),
            collected_data=dict(out.collected_data), applied_reply=applied_reply,
        )
        res.turns.append(tr)

        if out.form_id:
            form_id = out.form_id
        if out.collected_data:
            collected = {**collected, **out.collected_data}

        if out.status in ("ready_to_submit", "no_match"):
            res.final_status = out.status
            res.final_form_id = out.form_id
            res.final_form_name = out.form_name
            res.final_collected_data = dict(out.collected_data)
            res.final_summary = list(out.summary)
            break

        if turn is None:
            res.final_status = out.status  # ran out of scripted turns mid-flow
            break
        if out.status == "needs_clarification" and turn.pick:
            form_id = turn.pick
            applied_reply = turn.pick
            user_input_for_turn = f"(selects form {turn.pick})"
        elif out.status == "needs_info" and turn.answers:
            collected = {**collected, **turn.answers}
            applied_reply = dict(turn.answers)
            user_input_for_turn = ", ".join(f"{k}={v}" for k, v in turn.answers.items())
        else:
            applied_reply = None
            user_input_for_turn = None

    else:
        res.final_status = res.final_status or "(max_turns_exceeded)"

    res.latency_ms = int((time.monotonic() - started) * 1000)
    return res


# ── Shared formatting helpers (mirrors eval_classify) ─────────────────────────

def _sep(char: str = "=", width: int = 78) -> None:
    print(char * width)


def _truncate(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def _short_id(form_id: str | None) -> str:
    if not form_id:
        return "—"
    return form_id if len(form_id) <= 12 else f"{form_id[:4]}…{form_id[-4:]}"


def _handoff_block(form_id: str | None, collected_data: dict) -> str:
    payload = json.dumps(collected_data, indent=8, ensure_ascii=False)
    payload = payload[:-1] + "    }" if payload.endswith("}") else payload
    return f'    collected_data → submit_hr_case(form_id={form_id}, data={payload})'


# ── Bootstrap (real Bedrock + ServiceNow) ─────────────────────────────────────

def _build_catalog_config() -> CatalogConfig:
    base_url = (
        os.getenv("SN_CATALOG_BASE_URL")
        or f"https://{(os.getenv('SN_INSTANCE') or 'oktadev').strip()}.service-now.com"
    ).strip()
    user = (os.getenv("SN_CATALOG_USER") or "").strip()
    password = (os.getenv("SN_CATALOG_PASSWORD") or "").strip()
    if not user or not password:
        raise SystemExit("SN_CATALOG_USER and SN_CATALOG_PASSWORD must be set to run the eval")
    return CatalogConfig(base_url=base_url, username=user, password=password)


def _build_tools() -> PrepareCaseTools:
    region = (os.getenv("AWS_REGION") or "us-west-2").strip()
    model_id = (
        os.getenv("BEDROCK_MODEL_ID")
        or "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    ).strip()
    print(f"  Bedrock region : {region}")
    print(f"  Model id       : {model_id}")
    return PrepareCaseTools.from_config(
        BedrockConfig(region=region, model_id=model_id), _build_catalog_config(), None
    )


# ── Transcript ────────────────────────────────────────────────────────────────

def _check(ok: bool) -> str:
    return "✓" if ok else "✗"


def print_transcript(res: ScenarioResult) -> None:
    _sep()
    print(f"[{res.scenario}]")
    _sep("-", 78)

    if res.errored:
        print(f"  [⚠ ERROR] {res.error}")
        return

    for t in res.turns:
        print(f"  TURN {t.index}")
        form = ""
        if t.form_name:
            form = f"   (form: {t.form_name} · {_short_id(t.form_id)})"
        print(f"    → status  : {t.status}{form}   [expect {t.expect} {_check(t.expect_ok)}]")

        if t.status == "needs_info" and t.missing:
            print("    asks      :")
            for m in t.missing:
                req = "required" if m.required else "optional"
                print(f'        • {m.label or m.name} ({m.normalized_type}, {req}) — "{m.question}"')
        if t.status == "needs_clarification":
            print(f"    question  : {t.clarifying_question}")
            print("    options   :")
            for o in t.options:
                print(f"        • {o.form_name} · {_short_id(o.form_id)}")
        if t.status == "no_match" and t.suggestions:
            print(f"    suggests  : {', '.join(t.suggestions)}")
        if isinstance(t.applied_reply, dict) and t.applied_reply:
            kv = ", ".join(f"{k}: {v!r}" for k, v in t.applied_reply.items())
            print(f"    reply     : {{{kv}}}")
        elif isinstance(t.applied_reply, str):
            print(f"    reply     : selects form {t.applied_reply}")

    print()
    print(f"  FINAL → {res.final_status}")
    if res.final_status == "ready_to_submit":
        if res.final_summary:
            print("    summary (masked fields hidden):")
            for row in res.final_summary:
                print(f"        • {row['label']} : {row['value']}")
        print(_handoff_block(res.final_form_id, res.final_collected_data))
    print(f"  [{_check(res.passed)} {'PASS' if res.passed else 'FAIL'}]  ({res.latency_ms} ms)")


def print_summary(results: list[ScenarioResult]) -> None:
    print("\n")
    _sep()
    print("RESULTS")
    _sep()
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = sum(1 for r in results if not r.passed and not r.errored)
    errored = sum(1 for r in results if r.errored)
    pct = (passed / total * 100) if total else 0.0
    print(f"  PASS: {passed}   FAIL: {failed}   ERROR: {errored}   TOTAL: {total}")
    print(f"  Accuracy: {passed}/{total} ({pct:.1f}%)")
    print()
    for r in results:
        icon = "⚠" if r.errored else _check(r.passed)
        end = r.error if r.errored else (r.final_status or "")
        print(f"    [{icon}] {_truncate(r.scenario, 44):<44}  {end}")
    _sep()


# ── CLI ────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Demo-first multiturn eval for the ServiceNow prepare_hr_case tool",
    )
    parser.add_argument("--dataset", default=str(_DEFAULT_DATASET),
                        help=f"Path to JSON dataset (default: {_DEFAULT_DATASET})")
    parser.add_argument("--only", default=None,
                        help="Run only scenarios whose label contains this substring")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    try:
        scenarios = _load_scenarios(dataset_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[eval_prepare_multiturn] {exc}")
        sys.exit(2)

    if args.only:
        before = len(scenarios)
        scenarios = [s for s in scenarios if args.only.lower() in s.scenario.lower()]
        print(f"[eval_prepare_multiturn] --only '{args.only}': {len(scenarios)} of {before}")
    if not scenarios:
        print("[eval_prepare_multiturn] No scenarios to run.")
        sys.exit(2)

    print()
    _sep()
    print("BUILDING TOOLS")
    _sep()
    try:
        tools = _build_tools()
    except Exception as exc:  # noqa: BLE001
        print(f"[eval_prepare_multiturn] FATAL: tool construction failed: {exc}")
        sys.exit(2)

    _sep()
    print("PREPARE_HR_CASE MULTITURN EVAL")
    _sep()
    print(f"  Scenarios : {len(scenarios)}")
    print(f"  Max turns : {_MAX_TURNS}")
    _sep()

    results: list[ScenarioResult] = []
    for s in scenarios:
        print()
        print(f"opening   : {_truncate(s.initial_message, 80)}")
        if s.user_context:
            ctx = ", ".join(f"{k}={v}" for k, v in s.user_context.items())
            print(f"context   : {ctx}")
        res = run_scenario(tools, s)
        print_transcript(res)
        results.append(res)

    print_summary(results)
    failed_or_errored = any((not r.passed) for r in results)
    sys.exit(1 if failed_or_errored else 0)


if __name__ == "__main__":
    main()
