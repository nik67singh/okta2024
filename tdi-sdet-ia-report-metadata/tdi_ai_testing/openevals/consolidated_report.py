"""Consolidated HTML eval report — one row per question, dynamic evaluator columns.

Produces a self-contained HTML report with:
  - Summary cards (total, passed, failed, avg score)
  - Table: # | Status | Question | Agent Response | Reference | <evaluator_1> | <evaluator_2> | ...
  - Evaluator columns are determined dynamically from the scores passed in
  - Color-coded score cells (green >= 0.7, yellow >= 0.4, red < 0.4)
  - Expandable text for long responses

Usage:
    from tdi_ai_testing.openevals.consolidated_report import ConsolidatedEvalReport

    report = ConsolidatedEvalReport(
        bot_name="external_cs",
        env="dev",
        experiment="qa-accuracy-abc123",
        endpoint="https://...",
        thresholds={"correctness": 0.7, "hallucination": 0.5},
    )

    report.add_row(
        row_num=1,
        question="How do I reset my password?",
        agent_response="Go to Settings > Security...",
        reference_answer="Navigate to Admin > Security...",
        scores={"correctness": 0.85, "hallucination": 0.90, "relevance": 0.75},
        response_quality=1.0,
    )

    path = report.write()  # → reports/eval_report_external_cs.html
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

# Single source of truth for the external_cs A2A metric weights. Used by BOTH eval
# gates (run_langsmith_eval.py → ArgoCD lane, and test_eval_correctness.py → GitHub
# Actions lane) so they compute the same weighted "Agent Score" and can't drift apart.
DEFAULT_AGENT_WEIGHTS: dict[str, float] = {
    "helpfulness": 0.30,
    "accuracy_logic": 0.40,
    "actionability_depth": 0.075,
    "tone_formatting": 0.075,
    "prompt_adherence": 0.15,
}


class ConsolidatedEvalReport:
    """One row per question. Evaluator columns derived from scores dict keys."""

    def __init__(
        self,
        *,
        bot_name: str,
        env: str,
        experiment: str,
        endpoint: str,
        dataset_label: str = "",
        thresholds: dict[str, float] | None = None,
        weights: dict[str, float] | None = None,
        confidence: str = "",
        scored_summary: str = "",
        output_dir: str | Path = "reports",
    ) -> None:
        self.bot_name = bot_name
        self.env = env
        self.experiment = experiment
        self.endpoint = endpoint
        self.dataset_label = dataset_label
        self.thresholds = thresholds or {}
        self.weights = weights or {}
        self.confidence = confidence
        self.scored_summary = scored_summary
        self.output_dir = Path(output_dir)
        self._rows: list[dict[str, Any]] = []
        self._evaluator_names: list[str] = []

    def add_row(
        self,
        *,
        row_num: int,
        question: str,
        agent_response: str,
        reference_answer: str,
        scores: dict[str, float],
        response_quality: float = 1.0,
    ) -> None:
        self._rows.append({
            "row": row_num,
            "question": question,
            "agent_response": agent_response,
            "reference_answer": reference_answer,
            "scores": scores,
            "response_quality": response_quality,
        })
        for name in scores:
            if name not in self._evaluator_names:
                self._evaluator_names.append(name)

    def _compute_weighted_score(self, scores: dict[str, float]) -> float | None:
        """Compute weighted average using configured weights. Returns None if no weights set."""
        if not self.weights:
            return None
        total_weight = 0.0
        weighted_sum = 0.0
        for metric, weight in self.weights.items():
            if metric in scores:
                weighted_sum += scores[metric] * weight
                total_weight += weight
        return weighted_sum / total_weight if total_weight > 0 else None

    def weighted_agent_score(self) -> float | None:
        """Headline 'Agent Score (weighted)' — weighted mean of per-metric averages
        over scored rows (response_quality > 0). Returns None when no weights are
        configured or no rows were scored. This is the value the report displays AND
        the number the eval gates check against ACCURACY_THRESHOLD, so they agree.
        """
        if not self.weights:
            return None
        per_metric: dict[str, list[float]] = {e: [] for e in self._evaluator_names}
        for r in self._rows:
            if r["response_quality"] == 0.0:
                continue
            for e in self._evaluator_names:
                if e in r["scores"]:
                    per_metric[e].append(r["scores"][e])
        metric_means = {
            e: (sum(vals) / len(vals)) if vals else 0.0
            for e, vals in per_metric.items()
        }
        return self._compute_weighted_score(metric_means)

    def _render_metrics_summary(self, per_metric_scores: dict[str, list[float]]) -> str:
        """Render a metrics summary table with avg, min, max per evaluator + weight contribution."""
        rows = ""
        for metric in self._evaluator_names:
            vals = per_metric_scores.get(metric, [])
            avg = sum(vals) / len(vals) if vals else 0.0
            min_val = min(vals) if vals else 0.0
            max_val = max(vals) if vals else 0.0
            weight = self.weights.get(metric, 0.0)
            contribution = avg * weight if weight else ""

            def _color(v: float) -> str:
                if v >= 0.7:
                    return "#155724"
                elif v >= 0.4:
                    return "#856404"
                return "#721c24"

            weight_cell = f'<td style="text-align:center">{weight:.3f}</td>' if weight else '<td style="text-align:center;color:#aaa">—</td>'
            contrib_cell = f'<td style="text-align:center;font-weight:600">{contribution:.4f}</td>' if contribution != "" else '<td style="text-align:center;color:#aaa">—</td>'

            rows += (
                f'<tr>'
                f'<td>{self._esc(metric)}</td>'
                f'<td style="text-align:center;color:{_color(avg)};font-weight:600">{avg:.3f}</td>'
                f'<td style="text-align:center;color:{_color(min_val)}">{min_val:.2f}</td>'
                f'<td style="text-align:center;color:{_color(max_val)}">{max_val:.2f}</td>'
                f'{weight_cell}'
                f'{contrib_cell}'
                f'</tr>'
            )
        return f"""
  <details open style="margin-bottom:16px;font-size:13px">
    <summary style="cursor:pointer;font-weight:600;color:#8e44ad">Metrics Summary</summary>
    <table style="width:auto;margin-top:8px;font-size:12px;border-collapse:collapse">
      <thead><tr>
        <th style="padding:6px 14px;text-align:left">Metric</th>
        <th style="padding:6px 14px">Avg</th>
        <th style="padding:6px 14px">Min</th>
        <th style="padding:6px 14px">Max</th>
        <th style="padding:6px 14px">Weight</th>
        <th style="padding:6px 14px">Contribution</th>
      </tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </details>"""

    def write(self, filename: str | None = None) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        fname = filename or f"eval_report_{self.bot_name}.html"
        path = self.output_dir / fname
        path.write_text(self._render_html(), encoding="utf-8")
        return path

    def _render_confidence_badge(self) -> str:
        if not self.confidence:
            return ""
        colors = {
            "High": ("#d4edda", "#155724"),
            "Medium": ("#fff3cd", "#856404"),
            "Low": ("#f8d7da", "#721c24"),
            "None": ("#e2e3e5", "#383d41"),
        }
        bg, fg = colors.get(self.confidence, ("#e2e3e5", "#383d41"))
        return (
            f'<div class="card">'
            f'<div class="num" style="font-size:18px;color:{fg};background:{bg};'
            f'padding:4px 12px;border-radius:6px;display:inline-block">{self._esc(self.confidence)}</div>'
            f'<div class="label">Confidence</div></div>'
        )

    @staticmethod
    def _esc(text: str) -> str:
        return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def _expandable(self, text: str, uid_counter: list[int], preview: int = 100) -> str:
        if len(text) <= preview:
            return self._esc(text)
        uid_counter[0] += 1
        uid = f"ex{uid_counter[0]}"
        cut = text.rfind(" ", 0, preview)
        if cut == -1:
            cut = preview
        head = text[:cut]
        return (
            f'<span id="h-{uid}">{self._esc(head)} '
            f'<a href="javascript:void(0)" onclick="exToggle(\'{uid}\',true)" '
            f'class="toggle-link">more</a></span>'
            f'<span id="f-{uid}" style="display:none">{self._esc(text)} '
            f'<a href="javascript:void(0)" onclick="exToggle(\'{uid}\',false)" '
            f'class="toggle-link">less</a></span>'
        )

    def _score_cell(self, score: float, eval_name: str) -> str:
        if score >= 0.7:
            bg, color = "#d4edda", "#155724"
        elif score >= 0.4:
            bg, color = "#fff3cd", "#856404"
        else:
            bg, color = "#f8d7da", "#721c24"
        return (
            f'<td style="text-align:center;background:{bg};color:{color};'
            f'font-weight:600;font-size:12px">{score:.2f}</td>'
        )

    def _render_html(self) -> str:
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        total = len(self._rows)

        all_scores = []
        for r in self._rows:
            all_scores.extend(r["scores"].values())
        avg_score = sum(all_scores) / len(all_scores) if all_scores else 0

        weighted_agent_score: float | None = None
        per_metric_avgs: dict[str, list[float]] = {e: [] for e in self._evaluator_names}
        if self.weights:
            for r in self._rows:
                if r["response_quality"] == 0.0:
                    continue
                for e in self._evaluator_names:
                    if e in r["scores"]:
                        per_metric_avgs[e].append(r["scores"][e])
            metric_means = {
                e: (sum(vals) / len(vals)) if vals else 0.0
                for e, vals in per_metric_avgs.items()
            }
            weighted_agent_score = self._compute_weighted_score(metric_means)

        row_pass_count = 0
        for r in self._rows:
            if r["response_quality"] == 0.0:
                continue
            row_passed = all(
                r["scores"].get(e, 0) >= self.thresholds.get(e, 0)
                for e in self._evaluator_names
            )
            if row_passed:
                row_pass_count += 1

        failed = total - row_pass_count
        empty = sum(1 for r in self._rows if r["response_quality"] == 0.0)
        pass_pct = round(row_pass_count / total * 100) if total else 0

        uid_counter = [0]

        eval_headers = "".join(
            f'<th class="eval-col">{self._esc(e)}</th>'
            for e in self._evaluator_names
        )

        row_html = ""
        for r in self._rows:
            score_cells = ""
            for e in self._evaluator_names:
                score = r["scores"].get(e, 0.0)
                score_cells += self._score_cell(score, e)

            row_html += f"""
            <tr>
              <td style="text-align:center">{r["row"]}</td>
              <td>{self._expandable(r["question"], uid_counter)}</td>
              <td>{self._expandable(r["agent_response"], uid_counter)}</td>
              {score_cells}
            </tr>"""

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Eval Report — {self._esc(self.experiment)}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; padding: 20px; background: #f9f9f9; color: #333; }}
  h1 {{ font-size: 20px; margin-bottom: 4px; }}
  .meta {{ font-size: 13px; color: #666; margin-bottom: 20px; }}
  .meta span {{ margin-right: 16px; }}
  .summary {{ display: flex; gap: 16px; margin-bottom: 24px; flex-wrap: wrap; }}
  .card {{ background: #fff; border-radius: 8px; padding: 16px 24px; box-shadow: 0 1px 4px rgba(0,0,0,.1); min-width: 120px; }}
  .card .num {{ font-size: 28px; font-weight: 700; }}
  .card .label {{ font-size: 12px; color: #888; margin-top: 2px; }}
  .pass-num {{ color: #27ae60; }}
  .fail-num {{ color: #e74c3c; }}
  .avg-num {{ color: #2980b9; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.1); font-size: 12px; }}
  th {{ background: #2c3e50; color: #fff; padding: 10px 8px; text-align: left; font-weight: 600; font-size: 11px; }}
  .eval-col {{ writing-mode: vertical-rl; text-orientation: mixed; padding: 12px 4px; min-width: 32px; text-align: center; }}
  td {{ padding: 8px; vertical-align: top; border-bottom: 1px solid #eee; }}
  tr:hover td {{ background: #f5f9ff; }}
  .badge {{ padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; white-space: nowrap; }}
  .badge.pass {{ background: #d4edda; color: #155724; }}
  .badge.fail {{ background: #f8d7da; color: #721c24; }}
  .toggle-link {{ color: #2980b9; font-size: 11px; text-decoration: none; cursor: pointer; }}
  .toggle-link:hover {{ text-decoration: underline; }}
  .footer {{ text-align: center; font-size: 12px; color: #aaa; margin-top: 24px; }}
</style>
<script>
  function exToggle(id, expand) {{
    document.getElementById('h-' + id).style.display = expand ? 'none' : '';
    document.getElementById('f-' + id).style.display = expand ? '' : 'none';
  }}
</script>
</head>
<body>
  <h1>Eval Report — {self._esc(self.experiment)}</h1>
  <div class="meta">
    <span><strong>Bot:</strong> {self._esc(self.bot_name)}</span>
    <span><strong>Env:</strong> {self._esc(self.env)}</span>
    <span><strong>Dataset:</strong> {self._esc(self.dataset_label)}</span>
    <span><strong>Endpoint:</strong> {self._esc(self.endpoint)}</span>
    <span><strong>Generated:</strong> {now}</span>
  </div>

  <div class="summary">
    <div class="card"><div class="num">{total}</div><div class="label">Total Questions</div></div>
    <div class="card"><div class="num">{total - empty}</div><div class="label">Scored</div></div>
    <div class="card"><div class="num fail-num">{empty}</div><div class="label">Empty (excluded)</div></div>
    {f'<div class="card"><div class="num" style="color:#8e44ad">{weighted_agent_score:.3f}</div><div class="label">Agent Score (weighted)</div></div>' if weighted_agent_score is not None else f'<div class="card"><div class="num avg-num">{avg_score:.2f}</div><div class="label">Avg Score</div></div>'}
    {self._render_confidence_badge()}
  </div>
  {f'<div style="font-size:12px;color:#666;margin-bottom:12px">{self._esc(self.scored_summary)}</div>' if self.scored_summary else ''}
  {self._render_metrics_summary(per_metric_avgs) if weighted_agent_score is not None else ''}

  <table>
    <thead>
      <tr>
        <th>#</th><th style="min-width:180px">Question</th>
        <th style="min-width:180px">Agent Response</th>
        {eval_headers}
      </tr>
    </thead>
    <tbody>{row_html}
    </tbody>
  </table>
  <div class="footer">AI Testing Framework — Consolidated Eval Report</div>
</body>
</html>"""
