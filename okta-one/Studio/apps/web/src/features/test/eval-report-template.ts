export type { EvalRunRow, EvalReportMeta, EvalType } from "./eval-insights";
import {
  type EvalRunRow,
  type EvalReportMeta,
  type EvalType,
  type SkillInsight,
  computeInsights,
  computeStats,
  scoreTier,
  hallucinationTier,
  skillReadyGap,
} from "./eval-insights";

// Single source of truth for which eval_type a set of runs belongs to.
// Job-level (all rows in one report share the same eval_type), so reading
// row 0 is sufficient — falls back to routing_quality (the pre-existing
// default display) for older data with no eval_type at all.
function reportEvalType(runs: EvalRunRow[]): EvalType {
  return runs[0]?.eval_type ?? "routing_quality";
}
import {
  type FailureMode,
  ALL_FAILURE_MODES,
  FAILURE_MODE_LABELS,
  FAILURE_MODE_DESCRIPTIONS,
  classifyFailureModes,
  significantOverlaps,
  formatOverlapCallout,
  buildFailureModeMatrix,
} from "./eval-failure-modes";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Kendra extracts Word/SharePoint documents and collapses whitespace into runs
// of spaces (no newlines). Normalise before rendering so the browser doesn't
// treat them as meaningful whitespace.
function normalizeKendraText(s: string): string {
  return s.replace(/ {2,}/g, " ").trim();
}

function scoreChip(v: number | null): string {
  if (v === null) return '<span class="chip chip-none">—</span>';
  const pct = (v * 100).toFixed(1);
  const cls = v >= 0.8 ? "green" : v >= 0.6 ? "yellow" : "red";
  return `<span class="chip chip-${cls}">${pct}%</span>`;
}

// hallucination_score is a faithfulness score (higher = better).
// Display inverted as "Hallucination %" — lower is better, colours flipped.
function hallucinationChip(v: number | null): string {
  if (v === null) return '<span class="chip chip-none">—</span>';
  const halPct = (1 - v) * 100;
  const pct = halPct.toFixed(1);
  const cls = halPct <= 20 ? "green" : halPct <= 40 ? "yellow" : "red";
  return `<span class="chip chip-${cls}">${pct}%</span>`;
}

// Unsupported claim count — lower is better, so 0 is a *good* value and is
// coloured green rather than greyed out. null (judge didn't run) stays neutral.
function unsupportedCell(count: number | null): string {
  if (count === null) return '<span class="empty">—</span>';
  const cls = count === 0 ? "green" : count === 1 ? "yellow" : "red";
  return `<span class="chip chip-${cls}">${count}</span>`;
}

// Relevance/specificity share correctness's "higher is better" scale;
// format_compliance is binary (0/1) but the same green/yellow/red bucketing
// reads fine since it only ever lands at the extremes.
function qualityChip(v: number | null): string {
  if (v === null) return '<span class="chip chip-none">—</span>';
  const pct = (v * 100).toFixed(1);
  const cls = v >= 0.8 ? "green" : v >= 0.6 ? "yellow" : "red";
  return `<span class="chip chip-${cls}">${pct}%</span>`;
}

function matchChip(m: boolean | null): string {
  if (m === null) return '<span class="chip chip-none">—</span>';
  return m
    ? '<span class="chip chip-green">✓ Match</span>'
    : '<span class="chip chip-red">✗ No match</span>';
}

function expandCell(content: string, previewLen = 200): string {
  if (!content) return '<span class="empty">—</span>';
  const safe = esc(content);
  if (content.length <= previewLen) return `<span>${safe}</span>`;
  const preview = esc(content.slice(0, previewLen));
  // Use a counter-based id to keep the generated HTML deterministic and
  // avoid relying on Math.random() (which would differ between runs).
  const id = `e${expandCell._counter++}`;
  return (
    `<span class="preview" id="p${id}">${preview}` +
    `<span class="ellipsis">… </span>` +
    `<button class="expand-btn" onclick="toggle('${id}')">Show more</button></span>` +
    `<span class="full" id="f${id}" style="display:none">${safe}` +
    `<button class="expand-btn" onclick="toggle('${id}')">Show less</button></span>`
  );
}
expandCell._counter = 0;

function citationsHtml(citations: EvalRunRow["citations"]): string {
  if (!citations.length) return '<span class="empty">—</span>';
  return citations
    .map((c) => {
      if (!c.uri) return esc(c.title || "");
      // Only allow http/https URIs to prevent javascript:/data: injection
      const safeUri =
        c.uri.startsWith("http://") || c.uri.startsWith("https://")
          ? esc(c.uri)
          : null;
      return safeUri
        ? `<a href="${safeUri}" target="_blank" rel="noopener noreferrer">${esc(c.title || c.uri)}</a>`
        : esc(c.title || c.uri);
    })
    .join("<br>");
}

function kendraHtml(kc: EvalRunRow["kendra_context"]): string {
  if (!kc) return '<span class="empty">—</span>';

  // Prefer context_text — it's the full concatenated context actually fed to the
  // model, not the 300-char-per-passage Kendra excerpts. Extract source links from
  // source_docs for citation, but display the full text.
  if (kc.context_text?.trim()) {
    const sources = (kc.source_docs || [])
      .filter((d) => d.uri || d.title)
      .map((d, i) => {
        const label = d.title ? `[${i + 1}] ${esc(d.title)}` : `[${i + 1}]`;
        const safeUri =
          d.uri && (d.uri.startsWith("http://") || d.uri.startsWith("https://"))
            ? esc(d.uri)
            : null;
        return safeUri
          ? `<a href="${safeUri}" target="_blank" rel="noopener noreferrer">${label}</a>`
          : `<span>${label}</span>`;
      });
    const sourcesBar = sources.length
      ? `<div class="kendra-sources">Sources: ${sources.join(" · ")}</div>`
      : "";
    return (
      sourcesBar +
      `<div class="kendra-context-text">${esc(normalizeKendraText(kc.context_text.trim()))}</div>`
    );
  }

  // Fallback: no context_text, render individual excerpts
  const docs = (kc.source_docs || []).filter((d) => d.excerpt?.trim());
  if (docs.length) {
    const parts = docs.map((d, i) => {
      const label = d.title ? `[${i + 1}] ${esc(d.title)}` : `[${i + 1}]`;
      const safeUri =
        d.uri && (d.uri.startsWith("http://") || d.uri.startsWith("https://"))
          ? esc(d.uri)
          : null;
      const link = safeUri
        ? ` <a href="${safeUri}" target="_blank" rel="noopener noreferrer">(source)</a>`
        : "";
      return (
        `<div class="kendra-doc"><strong>${label}</strong>${link}` +
        `<p>${esc(d.excerpt!.trim())}</p></div>`
      );
    });
    return `<div class="kendra-docs">${parts.join("")}</div>`;
  }

  return '<span class="empty">—</span>';
}

// ---------------------------------------------------------------------------
// Insights — domain-agnostic diagnostics, no prescriptions
// ---------------------------------------------------------------------------

function fmtScoreChip(v: number | null): string {
  if (v === null) return "—";
  return `<span class="chip chip-${scoreTier(v)}">${(v * 100).toFixed(0)}%</span>`;
}

// Hallucination % — lower is better, so colour thresholds are inverted
function fmtHallucinationChip(v: number | null): string {
  if (v === null) return "—";
  return `<span class="chip chip-${hallucinationTier(v)}">${(v * 100).toFixed(0)}%</span>`;
}

function claimsBarHtml(counts: Array<number | null>): string {
  const graded = counts.filter((c): c is number => c !== null);
  const zero = graded.filter((c) => c === 0).length;
  const oneToTwo = graded.filter((c) => c >= 1 && c <= 2).length;
  const threePlus = graded.filter((c) => c >= 3).length;
  const total = zero + oneToTwo + threePlus;
  if (total === 0) return '<span class="empty">—</span>';
  const seg = (count: number, cls: string, label: string) =>
    count > 0
      ? `<div class="claims-seg claims-${cls}" style="width:${(count / total) * 100}%" title="${label}: ${count}"></div>`
      : "";
  return `<div class="claims-bar">${seg(zero, "green", "0 unsupported")}${seg(oneToTwo, "yellow", "1-2 unsupported")}${seg(threePlus, "red", "3+ unsupported")}</div>`;
}

function renderQuickWins(insights: SkillInsight[]): string {
  const withGaps = insights
    .map((ins) => ({ insight: ins, gap: skillReadyGap(ins) }))
    .filter((x) => x.gap.ready === false)
    .slice(0, 5);
  if (withGaps.length === 0) return "";

  const chips = withGaps
    .flatMap(({ insight, gap }) =>
      gap.gaps.map(
        (g) =>
          `<button class="quickwin-chip" onclick="jumpToSkill('${esc(insight.skill)}')">${esc(insight.skill)} · ${esc(g.toLowerCase())}</button>`,
      ),
    )
    .join("");

  return `<div class="quickwins">
  <span class="quickwins-label">Closest to shippable:</span>
  ${chips}
</div>`;
}

function renderPerSkillScoreTable(
  insights: SkillInsight[],
  runs: EvalRunRow[],
): string {
  if (insights.length === 0) return "";

  const rows = insights
    .map((ins) => {
      const { ready, gaps } = skillReadyGap(ins);
      const readyCell =
        ready === null
          ? '<span class="chip chip-none">—</span>'
          : ready
            ? '<span class="ready-yes-sm">✓</span>'
            : '<span class="ready-no-sm">✗</span>';
      const gapCell = gaps.length
        ? gaps.join(", ")
        : ready === false
          ? ""
          : '<span class="empty">—</span>';
      const claimCounts = runs
        .filter((r) => (r.expected_skill || "(unknown)") === ins.skill)
        .map((r) => r.unsupported_claim_count);
      return `
<tr data-skill-row="${esc(ins.skill)}">
  <td class="ins-skill">${esc(ins.skill)}</td>
  <td>${ins.total}</td>
  <td>${fmtScoreChip(ins.routingAccuracy)}</td>
  <td>${fmtScoreChip(ins.avgCorrectness)}</td>
  <td>${fmtHallucinationChip(ins.avgFaithfulness !== null ? 1 - ins.avgFaithfulness : null)}</td>
  <td>${claimsBarHtml(claimCounts)}</td>
  <td>${readyCell}</td>
  <td class="gap-cell">${gapCell}</td>
</tr>`;
    })
    .join("\n");

  return `
${renderQuickWins(insights)}
<section class="insights-section">
  <div class="insights-header">
    <span class="insights-title">Readiness by skill</span>
    <span class="insights-sub">the gate applies per skill — routing &ge; 80%, correctness &ge; 80%, hallucination &lt; 20%</span>
  </div>
  <div class="table-wrap" style="padding:0 0 8px">
  <table class="insights-table score-by-skill">
    <thead><tr>
      <th>Skill</th><th>Questions</th><th>Routing</th>
      <th>Correctness</th><th>Hallucination%</th><th>Claims per response</th><th>Ready</th><th>Gap to target</th>
    </tr></thead>
    <tbody>${rows}</tbody>
  </table>
  </div>
</section>`;
}

function renderDiagnosticsTab(runs: EvalRunRow[]): string {
  const results = classifyFailureModes(runs);
  const totals = Object.fromEntries(
    results.map((r) => [r.mode, r.rowNumbers.length]),
  ) as Record<FailureMode, number>;
  if (Object.values(totals).every((n) => n === 0)) return "";

  const overlaps = significantOverlaps(results);
  const matrix = buildFailureModeMatrix(runs, results);

  // Per-skill headline quality metrics, so the matrix surfaces them alongside
  // failure-mode counts (parity with the in-app Diagnostics). avgFaithfulness
  // is a faithfulness score (higher = better), displayed inverted as a
  // hallucination % (lower = better).
  const qualityBySkill = new Map(
    computeInsights(runs).map((ins) => [
      ins.skill,
      {
        correctness: ins.avgCorrectness,
        hallucinationPct:
          ins.avgFaithfulness !== null ? 1 - ins.avgFaithfulness : null,
      },
    ]),
  );
  const corrCell = (skill: string): string => {
    const c = qualityBySkill.get(skill)?.correctness ?? null;
    if (c === null) return `<td class="mx-corr-none">—</td>`;
    const cls = c >= 0.8 ? "green" : c >= 0.6 ? "yellow" : "red";
    return `<td class="mx-corr-${cls}">${Math.round(c * 100)}%</td>`;
  };
  const hallCell = (skill: string): string => {
    const h = qualityBySkill.get(skill)?.hallucinationPct ?? null;
    if (h === null) return `<td class="mx-corr-none">—</td>`;
    const cls = h <= 0.2 ? "green" : h <= 0.4 ? "yellow" : "red";
    return `<td class="mx-corr-${cls}">${Math.round(h * 100)}%</td>`;
  };

  const cards = ALL_FAILURE_MODES.map((mode) => {
    const count = totals[mode];
    const rows = results.find((r) => r.mode === mode)?.rowNumbers ?? [];
    const onclick =
      count > 0 ? ` onclick="jumpToRows('${rows.join(",")}')"` : "";
    return `
<div class="failure-card${count > 0 ? " clickable" : ""}"${onclick}>
  <span class="failure-count${count > 0 ? "" : " zero"}">${count}</span>
  <span class="failure-label">${esc(FAILURE_MODE_LABELS[mode])}</span>
  <span class="failure-desc">${esc(FAILURE_MODE_DESCRIPTIONS[mode])}</span>
</div>`;
  }).join("");

  const overlapHtml = overlaps.length
    ? `<div class="overlap-callout">${overlaps
        .map((o) => `<p>${esc(formatOverlapCallout(o, totals))}</p>`)
        .join("")}</div>`
    : "";

  const matrixRows = matrix
    .map((row) => {
      const cells = ALL_FAILURE_MODES.map((mode) => {
        const count = row.counts[mode];
        if (count === 0) return `<td class="mx-zero">0</td>`;
        const rows = row.rowsByMode[mode];
        return `<td><a href="#" class="mx-link" onclick="jumpToRows('${rows.join(",")}');return false;">${count}</a></td>`;
      }).join("");
      return `<tr><td class="ins-skill">${esc(row.skill)}</td><td>${row.total}</td>${corrCell(row.skill)}${hallCell(row.skill)}${cells}</tr>`;
    })
    .join("\n");

  const matrixHeaders = ALL_FAILURE_MODES.map(
    (mode) => `<th>${esc(FAILURE_MODE_LABELS[mode])}</th>`,
  ).join("");

  return `
<section class="insights-section">
  <div class="insights-header">
    <span class="insights-title">Failure modes</span>
    <span class="insights-sub">counted separately because they have different owners — click any card to open the rows</span>
  </div>
  <div class="failure-grid">${cards}</div>
</section>
${overlapHtml}
<section class="insights-section">
  <div class="insights-header">
    <span class="insights-title">Where each failure mode lives</span>
    <span class="insights-sub">counts by skill — click any non-zero count to open exactly those rows</span>
  </div>
  <div class="table-wrap" style="padding:0 0 8px">
  <table class="insights-table matrix-table">
    <thead><tr><th>Skill</th><th>QS</th><th title="Mean judge correctness score (higher is better)">Correctness</th><th title="Mean hallucination % — share of the answer not grounded in the reference or retrieved context (lower is better)">Hallucination</th>${matrixHeaders}</tr></thead>
    <tbody>${matrixRows}</tbody>
  </table>
  </div>
</section>`;
}

// ---------------------------------------------------------------------------
// CSS
// ---------------------------------------------------------------------------

const CSS = `
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-size:13px;color:#111;background:#f8f9fa}
header{background:#fff;border-bottom:1px solid #e2e8f0;padding:16px 24px;display:flex;align-items:center;gap:16px}
header h1{font-size:16px;font-weight:700}
.meta{color:#64748b;font-size:12px}
.summary{display:flex;gap:12px;flex-wrap:wrap;padding:16px 24px}
.stat{background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:12px 18px;min-width:120px}
.stat-label{font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:.05em}
.stat-value{font-size:22px;font-weight:700;margin-top:2px}
.stat-sub{font-size:10px;color:#94a3b8;margin-top:3px}
.stat-readiness{min-width:180px}
.ready-yes{color:#166534;font-size:22px;font-weight:700}
.ready-no{color:#991b1b;font-size:22px;font-weight:700}
.filters{padding:0 24px 12px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;position:sticky;top:45px;z-index:10;background:#f8f9fa;border-bottom:1px solid #e2e8f0;padding-top:10px;padding-bottom:10px}
.filters label{font-size:12px;font-weight:600;color:#374151}
.filters input,.filters select{font-size:12px;border:1px solid #d1d5db;border-radius:6px;padding:4px 8px;outline:none;background:#fff}
.filters input:focus,.filters select:focus{border-color:#3b82f6}
.table-wrap{overflow-x:auto;padding:0 24px 40px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden}
th{background:#f1f5f9;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:#475569;padding:10px 12px;text-align:left;border-bottom:2px solid #e2e8f0;white-space:nowrap}
td{padding:10px 12px;border-bottom:1px solid #f1f5f9;vertical-align:top;max-width:380px}
tr:hover td{background:#f8faff}
tr.row-match td{background:#f0fdf4}
tr.row-match:hover td{background:#dcfce7}
tr.row-nomatch td{background:#fff7f7}
tr.row-nomatch:hover td{background:#fee2e2}
.num{color:#9ca3af;font-size:11px;text-align:center;white-space:nowrap;width:36px}
.exp{font-size:11px;color:#6b7280;max-width:160px;word-break:break-all}
.question{font-weight:500}
.center{text-align:center}
.chip{display:inline-flex;align-items:center;border-radius:999px;padding:2px 8px;font-size:11px;font-weight:600}
.chip-green{background:#dcfce7;color:#166534}
.chip-yellow{background:#fef9c3;color:#854d0e}
.chip-blue{background:#dbeafe;color:#1e40af}
.chip-red{background:#fee2e2;color:#991b1b}
.chip-none{background:#f1f5f9;color:#94a3b8}
.empty{color:#cbd5e1}
.muted{color:#94a3b8}
.error-cell{color:#dc2626;font-size:11px;font-family:monospace;word-break:break-all}
.all-skills{color:#9ca3af;font-size:11px}
.expand-btn{background:none;border:none;color:#3b82f6;cursor:pointer;font-size:11px;padding:0 2px;text-decoration:underline}
.expand-btn:hover{color:#1d4ed8}
.kendra-docs{display:flex;flex-direction:column;gap:8px}
.kendra-doc{border-left:3px solid #93c5fd;padding:6px 10px;background:#eff6ff;border-radius:0 4px 4px 0}
.kendra-doc p{margin-top:4px;color:#374151;white-space:pre-wrap;font-size:12px;line-height:1.5}
.kendra-excerpt-note{font-size:10px;color:#94a3b8;font-style:italic;margin-top:3px}
.kendra-context-text{max-height:300px;overflow-y:auto;font-size:12px;line-height:1.6;color:#374151;white-space:normal;background:#eff6ff;border-left:3px solid #93c5fd;padding:8px 10px;border-radius:0 4px 4px 0}
.kendra-sources{font-size:11px;color:#64748b;margin-bottom:4px}
.insights-section{margin:0 24px 24px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;background:#fff}
.insights-header{padding:14px 18px;background:#fafafa;border-bottom:1px solid #e2e8f0;display:flex;align-items:baseline;gap:12px}
.insights-title{font-size:14px;font-weight:700}
.insights-sub{font-size:12px;color:#64748b}
.insight-patterns{display:flex;gap:0;border-bottom:1px solid #e2e8f0}
.insight-pattern{flex:1;padding:12px 18px;border-right:1px solid #e2e8f0;display:flex;align-items:center;gap:10px}
.insight-pattern:last-child{border-right:none}
.ip-count{font-size:24px;font-weight:700;color:#1e293b;min-width:36px}
.ip-label{font-size:12px;color:#475569;line-height:1.4}
.ip-label small{color:#94a3b8;font-size:11px}
.insights-table{width:auto;border-collapse:collapse}
.insights-table th{background:#f8fafc;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:#475569;padding:8px 20px 8px 12px;border-bottom:1px solid #e2e8f0;white-space:nowrap;text-align:left}
.insights-table td{padding:8px 20px 8px 12px;border-bottom:1px solid #f8f9fa;vertical-align:top;font-size:12px;white-space:nowrap}
.insights-table td.gap-cell,.insights-table th:last-child,.insights-table td:last-child{white-space:normal;padding-right:12px}
.ins-skill{font-weight:600}
.gap-cell{font-size:11px;color:#991b1b}
.ready-yes-sm{color:#166534;font-size:14px;font-weight:700}
.ready-no-sm{color:#991b1b;font-size:14px;font-weight:700}
.flag-list{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:3px}
.flag-list li{font-size:11px;color:#475569;padding-left:12px;position:relative}
.flag-list li::before{content:"·";position:absolute;left:2px;color:#94a3b8}
.insights-disclaimer{font-size:11px;color:#94a3b8;padding:10px 18px;border-top:1px solid #f1f5f9;font-style:italic}
a{color:#2563eb;text-decoration:none}
a:hover{text-decoration:underline}
.hidden{display:none}
.tabs{display:flex;gap:4px;padding:0 24px;background:#fff;border-bottom:1px solid #e2e8f0;position:sticky;top:0;z-index:11}
.tab-btn{appearance:none;background:none;border:none;cursor:pointer;font-size:13px;font-weight:600;color:#64748b;padding:12px 16px;border-bottom:2px solid transparent;font-family:inherit}
.tab-btn:hover{color:#334155}
.tab-btn.active{color:#2563eb;border-bottom-color:#2563eb}
.tab-panel{display:none}
.tab-panel.active{display:block}
.row-flash td{background:#fef08a!important;transition:background 1.8s ease-out}
.flag-rows{margin-left:4px}
.flag-rows a{font-size:10px;color:#2563eb;margin-right:3px;white-space:nowrap}
.flag-rows a:hover{text-decoration:underline}
.quickwins{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 24px 16px;padding:10px 16px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px}
.quickwins-label{font-size:12px;font-weight:600;color:#991b1b}
.quickwin-chip{appearance:none;background:#fff;border:1px solid #fca5a5;border-radius:999px;padding:3px 10px;font-size:11px;font-weight:500;color:#b91c1c;cursor:pointer;font-family:inherit}
.quickwin-chip:hover{background:#fef2f2}
.claims-bar{display:flex;height:14px;width:110px;overflow:hidden;border-radius:999px;background:#f1f5f9}
.claims-seg{height:100%}
.claims-green{background:#22c55e}
.claims-yellow{background:#eab308}
.claims-red{background:#ef4444}
.failure-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:#f1f5f9}
.failure-card{display:flex;flex-direction:column;align-items:flex-start;gap:4px;background:#fff;padding:16px;text-align:left;border:none;cursor:default;font-family:inherit}
.failure-card.clickable{cursor:pointer}
.failure-card.clickable:hover{background:#f8fafc}
.failure-count{font-size:24px;font-weight:700;color:#b91c1c}
.failure-count.zero{color:#16a34a}
.failure-label{font-size:12px;font-weight:600;color:#1e293b}
.failure-desc{font-size:11px;color:#94a3b8;line-height:1.4}
.overlap-callout{margin:0 24px 16px;padding:10px 16px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;font-size:12px;color:#475569}
.overlap-callout p{margin:2px 0}
.matrix-table th,.matrix-table td{white-space:nowrap}
.mx-zero{color:#16a34a;font-weight:600}
.mx-corr-green{color:#16a34a;font-weight:600}
.mx-corr-yellow{color:#ca8a04;font-weight:600}
.mx-corr-red{color:#dc2626;font-weight:600}
.mx-corr-none{color:#94a3b8}
.mx-link{font-weight:600;color:#2563eb;cursor:pointer}
.mx-link:hover{text-decoration:underline}
.mini-flag{display:inline-block;background:#f1f5f9;color:#475569;font-size:10px;font-weight:500;border-radius:999px;padding:1px 7px;margin:1px 2px 1px 0}
.filtered-stats{display:flex;gap:20px;margin:0 24px 12px;padding:8px 16px;background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-size:12px}

/* "How to read this report" explainer banner */
.explainer{margin:0 24px 16px;padding:14px 18px;background:#f0f9ff;border:1px solid #bae6fd;border-left:4px solid #0284c7;border-radius:8px;font-size:13px;line-height:1.6;color:#0c4a6e}
.explainer h3{margin:0 0 6px;font-size:14px;color:#075985}
.explainer .legend{margin-top:8px;display:flex;flex-wrap:wrap;gap:10px;font-size:12px;color:#334155}
.explainer .legend span{display:inline-flex;align-items:center;gap:4px}

/* Conversation cards (Results tab) — RETAINED, DISABLED (table layout active;
   manager preferred it). Un-comment this whole block + see the retained JS/row
   markup notes above to switch back. Start of disabled block:
.cards{display:flex;flex-direction:column;gap:12px;margin:0 24px 24px}
.conv-card{border:1px solid #e2e8f0;border-radius:10px;background:#fff;padding:14px 16px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.conv-card.hidden{display:none}
.conv-card.pass{border-left:4px solid #16a34a}
.conv-card.fail{border-left:4px solid #dc2626}
.conv-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}
.conv-num{font-size:12px;color:#94a3b8;font-weight:600}
.result-pill{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:3px 12px;font-size:13px;font-weight:700}
.result-pill.pass{background:#dcfce7;color:#166534}
.result-pill.fail{background:#fee2e2;color:#991b1b}
.reason{font-size:13px;color:#475569}
.conv-turn{display:flex;gap:10px;padding:8px 0;border-top:1px dashed #eef2f7}
.conv-turn:first-of-type{border-top:none}
.conv-turn .who{flex:0 0 92px;font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:.02em}
.conv-turn .body{flex:1;font-size:13px;line-height:1.55;color:#1e293b}
.conv-turn .msg{color:#0f172a}
.conv-turn .arrow{color:#94a3b8;margin:0 6px}
.conv-turn .routed{color:#334155}
.conv-meta{margin-top:4px;font-size:11px;color:#64748b;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.conv-details{margin-top:10px;border-top:1px solid #f1f5f9;padding-top:8px}
.conv-details summary{cursor:pointer;font-size:12px;color:#3b82f6;font-weight:600;user-select:none}
.conv-details summary:hover{color:#1d4ed8}
.conv-details .detail-grid{margin-top:10px;display:grid;grid-template-columns:150px 1fr;gap:6px 14px;font-size:12px;line-height:1.5}
.conv-details .detail-grid .k{color:#64748b;font-weight:600}
.conv-details .detail-grid .v{color:#1e293b;white-space:pre-wrap}
   End of disabled block. */
`;

// ---------------------------------------------------------------------------
// JS (inlined into the HTML file, no external dependencies)
// ---------------------------------------------------------------------------

const INLINE_JS = `

function showTab(name) {
  document.querySelectorAll('.tab-panel').forEach(function(p) {
    p.classList.toggle('active', p.id === 'tab-' + name);
  });
  document.querySelectorAll('.tab-btn').forEach(function(b) {
    b.classList.toggle('active', b.dataset.tab === name);
  });
}

function jumpToRow(n) {
  jumpToRows(String(n));
}

function jumpToRows(csv) {
  showTab('results');
  clearFilters(false);
  applyFilters();
  var nums = String(csv).split(',').filter(Boolean);
  if (!nums.length) return;
  var first = document.getElementById('row-' + nums[0]);
  if (!first) return;
  first.scrollIntoView({ behavior: 'auto', block: 'center' });
  nums.forEach(function(n) {
    var row = document.getElementById('row-' + n);
    if (!row) return;
    row.classList.add('row-flash');
    setTimeout(function() { row.classList.remove('row-flash'); }, 2000);
  });
}

function jumpToSkill(skill) {
  showTab('results');
  clearFilters(false);
  document.getElementById('expectedFilter').value = skill;
  applyFilters();
}

function clearFilters(reapply) {
  document.getElementById('search').value = '';
  document.getElementById('expectedFilter').value = '';
  document.getElementById('routedFilter').value = '';
  document.getElementById('routingFilter').value = '';
  const hitlFilterEl = document.getElementById('hitlFilter');
  if (hitlFilterEl) hitlFilterEl.value = '';
  document.getElementById('failureFilter').value = '';
  if (reapply !== false) applyFilters();
}

function toggle(id) {
  const p = document.getElementById('p' + id);
  const f = document.getElementById('f' + id);
  if (!p || !f) return;
  const showing = f.style.display !== 'none';
  p.style.display = showing ? '' : 'none';
  f.style.display = showing ? 'none' : '';
}

function applyFilters() {
  const q = document.getElementById('search').value.toLowerCase();
  const expected = document.getElementById('expectedFilter').value;
  const routed = document.getElementById('routedFilter').value;
  const routing = document.getElementById('routingFilter').value;
  const hitlFilterEl = document.getElementById('hitlFilter');
  const hitl = hitlFilterEl ? hitlFilterEl.value : '';
  const failure = document.getElementById('failureFilter').value;
  // Table layout targets '#tbody tr'. For the card layout, use
  // '#cards .conv-card' instead (see the retained block in the row builder).
  const rows = document.querySelectorAll('#tbody tr');
  let visible = 0;
  let matchCount = 0, corrSum = 0, corrN = 0, cleanN = 0, gradedN = 0, misrouted = 0;

  rows.forEach(function(row) {
    const text = row.textContent.toLowerCase();
    const qOk = !q || text.includes(q);
    const eOk = !expected || row.dataset.expected === expected;
    const rOk = !routed || row.dataset.routed === routed;
    const matchVal = row.dataset.match;
    const routingOk = !routing || (routing === 'match' ? matchVal === 'true' : matchVal === 'false');
    const modes = (row.dataset.failureModes || '').split(',').filter(Boolean);
    const fOk = !failure || modes.indexOf(failure) !== -1;
    const hitlTurnVal = row.dataset.hitlTurn || '';
    const hitlFiredVal = row.dataset.hitlFired || '';
    const hitlOk = !hitl
      || (hitl === 'turn1' && hitlTurnVal === '1')
      || (hitl === 'turn2' && hitlTurnVal === '2')
      || (hitl === 'none' && hitlFiredVal === 'no');
    const show = qOk && eOk && rOk && routingOk && fOk && hitlOk;
    row.classList.toggle('hidden', !show);
    if (!show) return;
    visible++;
    if (matchVal === 'true') { matchCount++; misrouted += 0; }
    if (matchVal === 'false') misrouted++;
    const corr = parseFloat(row.dataset.correctness);
    if (!isNaN(corr)) {
      corrSum += corr; corrN++;
      gradedN++;
      const unsup = parseInt(row.dataset.unsupported, 10);
      if (!isNaN(unsup) && unsup === 0) cleanN++;
    }
  });

  document.getElementById('count').textContent = visible + ' of ' + rows.length + ' rows';
  const routingPct = visible > 0 ? Math.round((matchCount / visible) * 100) : 0;
  const corrPct = corrN > 0 ? Math.round((corrSum / corrN) * 100) : 0;
  const cleanPct = gradedN > 0 ? Math.round((cleanN / gradedN) * 100) : 0;
  document.getElementById('filteredStats').innerHTML =
    '<span><strong>Rows</strong> ' + visible + '</span>' +
    '<span><strong>Routing</strong> ' + routingPct + '%</span>' +
    '<span><strong>Correctness</strong> ' + corrPct + '%</span>' +
    '<span><strong>Clean</strong> ' + cleanPct + '%</span>' +
    '<span><strong>Misrouted</strong> ' + misrouted + '</span>';
}

var sortState = { col: -1, dir: 1 };
function sortTable(colIndex, type) {
  const tbody = document.getElementById('tbody');
  const rows = Array.prototype.slice.call(tbody.querySelectorAll('tr'));
  const dir = sortState.col === colIndex ? -sortState.dir : 1;
  sortState = { col: colIndex, dir: dir };
  rows.sort(function(a, b) {
    let av = a.cells[colIndex] ? a.cells[colIndex].textContent.trim() : '';
    let bv = b.cells[colIndex] ? b.cells[colIndex].textContent.trim() : '';
    if (type === 'num') {
      const avNum = parseFloat(av);
      const bvNum = parseFloat(bv);
      av = isNaN(avNum) ? -Infinity : avNum;
      bv = isNaN(bvNum) ? -Infinity : bvNum;
      return dir * (av - bv);
    }
    return dir * av.localeCompare(bv);
  });
  rows.forEach(function(row) { tbody.appendChild(row); });
}

applyFilters();
`;

// ---------------------------------------------------------------------------
// Main export
// ---------------------------------------------------------------------------

function renderScoreSection(runs: EvalRunRow[]): string {
  const stats = computeStats(runs);
  const insights = computeInsights(runs);
  const evalType = reportEvalType(runs);
  // "Readiness by skill" (+ Quick Wins) is a correctness/hallucination
  // concept — those scores are always null for hitl_2turn evals (no
  // reference_answer, pass/fail is the HITL gate instead), so the table
  // would be empty/confusing for those reports. Hide it there.
  const perSkillScoreHtml =
    evalType === "hitl_2turn" ? "" : renderPerSkillScoreTable(insights, runs);
  const skillsAtTarget = insights.filter(
    (i) => skillReadyGap(i).ready === true,
  ).length;
  const gatingSkillCount = insights.filter(
    (i) => skillReadyGap(i).ready !== null,
  ).length;
  const cleanCount = runs.filter(
    (r) =>
      (r.unsupported_claim_count ?? 0) === 0 && r.correctness_score !== null,
  ).length;
  const gradedCount = runs.filter((r) => r.correctness_score !== null).length;
  const cleanPct =
    gradedCount > 0 ? Math.round((cleanCount / gradedCount) * 100) : null;

  // HITL-turn breakdown (2-turn evals only): of the rows where the ticket
  // (tool_approval) gate fired, how many fired on turn 1 vs turn 2. Shows
  // whether the initial prompt was already actionable (T1) or the follow-up
  // "create a ticket" drove it (T2).
  const twoTurnRows = runs.filter((r) => !!r.followup_message);
  const gateT1 = twoTurnRows.filter((r) => r.hitl_turn === 1).length;
  const gateT2 = twoTurnRows.filter((r) => r.hitl_turn === 2).length;
  const gateTotal = gateT1 + gateT2;
  const hitlTile =
    twoTurnRows.length > 0
      ? `<div class="stat"><div class="stat-label">HITL Gate Fired</div><div class="stat-value">${gateTotal}/${twoTurnRows.length}</div><div class="stat-sub">${
          gateTotal > 0
            ? `turn 1: ${gateT1} &middot; turn 2: ${gateT2}`
            : "no ticket gate reached"
        }</div></div>`
      : "";

  // full_quality only — mean relevance/specificity/format-compliance tiles.
  const avgOfScore = (
    key: "relevance_score" | "specificity_score" | "format_compliance_score",
  ) => {
    const vals = runs.map((r) => r[key]).filter((v): v is number => v !== null);
    return vals.length
      ? (
          Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 1000) /
          10
        ).toFixed(1) + "%"
      : "—";
  };
  const qualityTiles =
    evalType === "full_quality"
      ? `<div class="stat"><div class="stat-label">Relevance</div><div class="stat-value">${avgOfScore("relevance_score")}</div><div class="stat-sub">mean judge score</div></div>
  <div class="stat"><div class="stat-label">Specificity</div><div class="stat-value">${avgOfScore("specificity_score")}</div><div class="stat-sub">mean judge score</div></div>
  <div class="stat"><div class="stat-label">Format Compliance</div><div class="stat-value">${avgOfScore("format_compliance_score")}</div><div class="stat-sub">structural check</div></div>`
      : "";

  return `
<div class="summary">
  <div class="stat"><div class="stat-label">Questions</div><div class="stat-value">${stats.total}</div></div>
  <div class="stat"><div class="stat-label">Skills at Target</div><div class="stat-value">${skillsAtTarget}/${gatingSkillCount}</div><div class="stat-sub">gate is per skill</div></div>
  <div class="stat"><div class="stat-label">${twoTurnRows.length > 0 ? "Pass Rate" : "Routing Accuracy"}</div><div class="stat-value">${stats.accuracy}</div>${twoTurnRows.length > 0 ? `<div class="stat-sub">reached a HITL gate</div>` : ""}</div>
  ${evalType === "hitl_2turn" ? "" : `<div class="stat"><div class="stat-label">Correctness</div><div class="stat-value">${stats.avgCorrectness}</div><div class="stat-sub">mean judge score</div></div>`}
  ${qualityTiles}
  <div class="stat"><div class="stat-label">Clean Responses</div><div class="stat-value">${cleanPct !== null ? cleanPct + "%" : "—"}</div><div class="stat-sub">${gradedCount > 0 ? `${cleanCount}/${gradedCount} with 0 unsupported claims` : ""}</div></div>
  ${hitlTile}
</div>
${perSkillScoreHtml}`;
}

export function generateEvalHtmlReport(
  runs: EvalRunRow[],
  meta: EvalReportMeta,
): string {
  // Reset expand-cell counter so ids are stable across multiple calls.
  expandCell._counter = 0;

  const scoreHtml = renderScoreSection(runs);
  const diagnosticsHtml = renderDiagnosticsTab(runs);
  const { datasetName, experimentCount } = meta;
  const evalType = reportEvalType(runs);

  const failureByRow = new Map<number, FailureMode[]>();
  for (const result of classifyFailureModes(runs)) {
    for (const rowNum of result.rowNumbers) {
      const existing = failureByRow.get(rowNum) ?? [];
      existing.push(result.mode);
      failureByRow.set(rowNum, existing);
    }
  }

  const tableRows = runs
    .map((r, i) => {
      const rowNum = i + 1;
      const rowClass =
        r.match === true ? "row-match" : r.match === false ? "row-nomatch" : "";
      // Two-turn evals carry per-turn routing; single-turn rows leave those
      // empty, so fall back to the asserted routed_skills for the Turn 1 cell
      // and show "—" for Turn 2.
      const isTwoTurn = !!r.followup_message;
      const skillsList = (arr: string[]) =>
        arr.length > 0 ? esc(arr.join(", ")) : '<span class="empty">—</span>';
      const turn1Cell = isTwoTurn
        ? skillsList(r.turn1_routed_skills)
        : skillsList(r.routed_skills);
      const turn2Cell = isTwoTurn
        ? `${skillsList(r.turn2_routed_skills)}<br><small class="muted">↳ "${esc(r.followup_message)}"</small>`
        : '<span class="empty">—</span>';
      // Turn-2 HITL: a tool_approval form firing is the pass condition; show it
      // as a green chip, other interrupt types as neutral, none as "—".
      // Badge showing which turn the gate fired on (T1 = initial prompt was
      // already actionable; T2 = the follow-up triggered it).
      const turnBadge =
        r.hitl_turn === 1
          ? ' <span class="chip chip-blue">T1</span>'
          : r.hitl_turn === 2
            ? ' <span class="chip chip-blue">T2</span>'
            : "";
      const turn2HitlCell = !isTwoTurn
        ? '<span class="empty">—</span>'
        : r.turn2_hitl_type === "tool_approval"
          ? `<span class="chip chip-green">✓ ${esc(r.turn2_hitl_form || "tool_approval")}</span>${turnBadge}`
          : r.turn2_hitl_type
            ? `<span class="chip chip-yellow">${esc(r.turn2_hitl_type)}</span>`
            : '<span class="empty">—</span>';
      const formIdCategoryCell =
        r.turn2_hitl_form_id || r.turn2_hitl_category
          ? `${r.turn2_hitl_form_id ? `<code>${esc(r.turn2_hitl_form_id)}</code>` : ""}${
              r.turn2_hitl_category
                ? `<br><small class="muted">${esc(r.turn2_hitl_category)}</small>`
                : ""
            }`
          : '<span class="empty">—</span>';
      const hitlHtml = r.hitl_interrupted
        ? `<span class="chip chip-yellow">HITL</span><br><small>${esc(r.hitl_response)}</small>`
        : '<span class="empty">—</span>';
      const errorHtml = r.error
        ? `<span class="error-cell">${esc(r.error)}</span>`
        : '<span class="empty">—</span>';
      const flags = failureByRow.get(rowNum) ?? [];
      const flagsHtml = flags.length
        ? flags
            .map(
              (f) =>
                `<span class="mini-flag">${esc(FAILURE_MODE_LABELS[f])}</span>`,
            )
            .join("")
        : '<span class="empty">—</span>';

      // ── Table row (ACTIVE) — column set depends on evalType; see the
      // matching header-cell list in generateEvalHtmlReport, which must stay
      // in the same order (sortTable's column indices depend on it). ──────
      const cells: string[] = [
        `<td class="num">${rowNum}</td>`,
        `<td class="exp">${esc(r.experiment)}</td>`,
        `<td class="question">${expandCell(r.question, 120)}</td>`,
        `<td>${esc(r.expected_skill)}</td>`,
      ];
      if (evalType === "hitl_2turn") {
        // Turn 1 Routed is only meaningful alongside Turn 2 Routed/HITL — for
        // single-turn evals it's just a redundant echo of routed_skill/Match,
        // so it's hitl_2turn-only, same as the other turn-specific columns.
        cells.push(
          `<td>${turn1Cell}</td>`,
          `<td>${turn2Cell}</td>`,
          `<td>${turn2HitlCell}</td>`,
          `<td>${formIdCategoryCell}</td>`,
        );
      }
      cells.push(`<td class="center">${matchChip(r.match)}</td>`);
      // Correctness/Hallucination shown for routing_quality and full_quality
      // (the "legal and others" default display) — omitted only for
      // hitl_2turn, where pass/fail is the HITL gate, not answer content.
      if (evalType !== "hitl_2turn") {
        cells.push(
          `<td class="center">${scoreChip(r.correctness_score)}</td>`,
          `<td class="center">${hallucinationChip(r.hallucination_score)}</td>`,
        );
      }
      if (evalType === "full_quality") {
        cells.push(
          `<td class="center">${qualityChip(r.relevance_score)}</td>`,
          `<td class="center">${qualityChip(r.specificity_score)}</td>`,
          `<td class="center">${qualityChip(r.format_compliance_score)}</td>`,
        );
      }
      cells.push(
        `<td class="center">${unsupportedCell(r.unsupported_claim_count)}</td>`,
        `<td>${flagsHtml}</td>`,
        `<td>${expandCell(r.agent_answer, 300)}</td>`,
      );
      if (evalType !== "hitl_2turn") {
        // No Reference Answer column for hitl_2turn — those rows pass/fail
        // on whether a HITL gate fired, not on answer content, and rarely
        // carry a reference_answer at all.
        cells.push(`<td>${expandCell(r.reference_answer, 300)}</td>`);
      }
      cells.push(
        `<td>${kendraHtml(r.kendra_context)}</td>`,
        `<td>${citationsHtml(r.citations)}</td>`,
      );
      // Shown for every eval type (BTGAI-3195): a routing/correctness eval no
      // longer auto-answers an ask_user pause on the agent's behalf, so a row
      // that hit one needs to say so here — otherwise it just reads as an
      // unexplained routing miss with a blank/odd answer. (Previously
      // hitl_2turn-only per BTGAI-2804, when the interrupt was silently
      // resolved before this cell was ever built for other eval types.)
      cells.push(`<td>${hitlHtml}</td>`);
      cells.push(`<td>${errorHtml}</td>`);

      return `
<tr class="${rowClass}" id="row-${rowNum}"
    data-expected="${esc(r.expected_skill)}"
    data-routed="${esc(r.routed_skill)}"
    data-match="${r.match === null ? "" : r.match}"
    data-failure-modes="${flags.join(",")}"
    data-correctness="${r.correctness_score ?? ""}"
    data-unsupported="${r.unsupported_claim_count ?? ""}"
    data-hitl-turn="${r.hitl_turn || ""}"
    data-hitl-fired="${["tool_approval", "ask_user", "clarification"].includes(r.turn2_hitl_type) ? "yes" : isTwoTurn ? "no" : ""}">
  ${cells.join("\n  ")}
</tr>`;

      /* ── CONVERSATION-CARD LAYOUT (RETAINED, DISABLED) ──────────────────────
         Manager preferred the table above. Kept here so we can switch back:
         restore this block's `return`, comment out the table `return` above,
         swap the Results-tab markup to the `#cards` container, point the filter
         JS at `.conv-card`, and drop `sortTable`. Card CSS is retained (also
         commented) in the CSS block.

      // Plain-language outcome + one-line reason a first-time reader can follow.
      const passed = r.match === true;
      const resultPill = passed
        ? '<span class="result-pill pass">✓ Passed</span>'
        : '<span class="result-pill fail">✗ Failed</span>';
      let reason;
      if (r.error) {
        reason = "Run error — see details";
      } else if (isTwoTurn) {
        if (r.turn2_hitl_type === "tool_approval") {
          reason = "Ticket form fired on turn " + (r.hitl_turn || 2) + " — no ticket was submitted";
        } else if (r.turn2_hitl_type) {
          reason = "Paused on " + esc(r.turn2_hitl_type) + " instead of the ticket form";
        } else {
          reason = "No ticket-submission form was reached";
        }
      } else {
        reason = passed
          ? "Routed to the expected skill"
          : "Routed to " + esc(r.routed_skill || "(none)") + ", expected " + esc(r.expected_skill);
      }
      const turn1Block =
        '<div class="conv-turn"><div class="who">Turn 1' + (isTwoTurn ? " · question" : "") + '</div>' +
        '<div class="body"><div class="msg">🧑 ' + esc(r.question) + '</div>' +
        '<div class="conv-meta"><span class="arrow">↳ routed to</span> ' + turn1Cell + '</div></div></div>';
      const turn2Block = isTwoTurn
        ? '<div class="conv-turn"><div class="who">Turn 2 · follow-up</div>' +
          '<div class="body"><div class="msg">🧑 ' + esc(r.followup_message) + '</div>' +
          '<div class="conv-meta"><span class="arrow">↳ HITL</span> ' + turn2HitlCell +
          (r.turn2_hitl_form_id ? '<span>· Form ID <code>' + esc(r.turn2_hitl_form_id) + '</code></span>' : "") +
          (r.turn2_hitl_category ? '<span>· Category: ' + esc(r.turn2_hitl_category) + '</span>' : "") +
          '</div></div></div>'
        : "";
      return '<div class="conv-card ' + (passed ? "pass" : "fail") + '" id="row-' + rowNum + '"' +
        ' data-expected="' + esc(r.expected_skill) + '"' +
        ' data-routed="' + esc(r.routed_skill) + '"' +
        ' data-match="' + (r.match === null ? "" : r.match) + '"' +
        ' data-failure-modes="' + flags.join(",") + '"' +
        ' data-correctness="' + (r.correctness_score ?? "") + '"' +
        ' data-unsupported="' + (r.unsupported_claim_count ?? "") + '">' +
        '<div class="conv-head"><span class="conv-num">#' + rowNum + '</span>' + resultPill +
        '<span class="reason">' + reason + '</span></div>' + turn1Block + turn2Block + '</div>';
      ─────────────────────────────────────────────────────────────────────── */
    })
    .join("\n");

  const stats = computeStats(runs);
  const explainerBanner =
    evalType === "hitl_2turn"
      ? `
<div class="explainer">
  <h3>How to read this report</h3>
  Each test is a <strong>2-turn conversation</strong>.
  <strong>Turn 1</strong> sends a real user question and records which agent it routed to.
  <strong>Turn 2</strong> sends a follow-up ("create a ticket") and checks that it reaches a
  human-in-the-loop (HITL) gate — either the ticket-submission approval form, or a
  clarifying question the agent asks before it gets there.
  <strong>Pass = any HITL gate fired.</strong> The eval never actually submits the ticket.
  <div class="legend">
    <span><span class="result-pill pass">✓ Passed</span> HITL gate fired</span>
    <span><span class="result-pill fail">✗ Failed</span> no HITL gate reached</span>
    <span><span class="chip chip-blue">T1</span>/<span class="chip chip-blue">T2</span> which turn the form fired on</span>
    <span><code>Form ID</code> the ServiceNow form the agent opened</span>
    <span>Category — the request type it collected</span>
  </div>
</div>`
      : "";
  const expectedOptions = [
    ...new Set(runs.map((r) => r.expected_skill).filter(Boolean)),
  ]
    .sort()
    .map((s) => `<option value="${esc(s)}">${esc(s)}</option>`)
    .join("");
  const routedOptions = stats.uniqueSkills
    .map((s) => `<option value="${esc(s)}">${esc(s)}</option>`)
    .join("");
  const failureModeOptions = ALL_FAILURE_MODES.map(
    (m) => `<option value="${m}">${esc(FAILURE_MODE_LABELS[m])}</option>`,
  ).join("");

  // Header cells — same order/conditions as the row-cell array above, so
  // column counts always agree. sortTable's column indices are computed
  // from this array's position rather than hardcoded, since the column set
  // (and therefore index) shifts with evalType.
  const headerCells: string[] = [
    `<th onclick="sortTable(0,'num')">#</th>`,
    `<th>Experiment</th>`,
    `<th onclick="sortTable(2,'text')">Question</th>`,
    `<th>Expected Agent</th>`,
  ];
  if (evalType === "hitl_2turn") {
    // Turn 1 Routed is only meaningful alongside Turn 2 Routed/HITL — for
    // single-turn evals it's a redundant echo of routed_skill/Match, so it's
    // hitl_2turn-only, same as the other turn-specific columns (BTGAI-2804).
    headerCells.push(
      `<th title="For 2-turn evals: skills the initial prompt (turn 1) routed to. Used as a fallback for the pass/fail check when no HITL gate fires and turn 2 doesn't produce its own routed skill.">Turn 1 Routed</th>`,
      `<th title="For 2-turn evals: skills the follow-up (turn 2) routed to — this is the asserted turn.">Turn 2 Routed</th>`,
      `<th title="For 2-turn evals: any HITL gate (tool_approval, ask_user, or clarification) triggered by the follow-up. Reaching any HITL gate = pass, regardless of which skill it routed to. The badge shows which turn it fired on (T1/T2).">Turn 2 HITL</th>`,
      `<th title="Form ID (from the tool call) and the Category collected in the approval form, when present.">Form ID / Category</th>`,
    );
  }
  headerCells.push(`<th>Match</th>`);
  // Correctness/Hallucination shown for routing_quality and full_quality
  // (the "legal and others" default display) — omitted only for hitl_2turn.
  if (evalType !== "hitl_2turn") {
    headerCells.push(
      `<th onclick="sortTable(${headerCells.length},'num')" title="Correctness — judge score for how well the answer matches the reference (higher is better)">Correctness</th>`,
      `<th title="Hallucination — % of the answer not grounded in the reference or retrieved context (lower is better)">Hallucination %</th>`,
    );
  }
  if (evalType === "full_quality") {
    headerCells.push(
      `<th title="Does the answer address the user's actual question, on topic, appropriate scope.">Relevance</th>`,
      `<th title="Concrete, actionable details (names/numbers/dates/steps/links) vs. generic non-answers.">Specificity</th>`,
      `<th title="Structural check: a non-empty answer, and sources (when present) is a list.">Format Compliance</th>`,
    );
  }
  const unsupportedColIndex = headerCells.length;
  headerCells.push(
    `<th onclick="sortTable(${unsupportedColIndex},'num')">Unsupported</th>`,
    `<th>Flags</th>`,
    `<th>Agent Answer</th>`,
  );
  if (evalType !== "hitl_2turn") {
    headerCells.push(`<th>Reference Answer</th>`);
  }
  headerCells.push(`<th>Retrieved Context</th>`, `<th>Citations</th>`);
  // Shown for every eval type (BTGAI-3195) — see the matching row-cell comment above.
  headerCells.push(`<th>HITL</th>`);
  headerCells.push(`<th>Error</th>`);

  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(datasetName)} — Eval Report</title>
<style>${CSS}</style>
</head>
<body>

<header>
  <div>
    <h1>${esc(datasetName)} — Eval Report</h1>
    <div class="meta">${runs.length} runs · ${experimentCount} experiment(s)</div>
  </div>
</header>

<div class="tabs">
  <button class="tab-btn active" data-tab="score" onclick="showTab('score')">Score</button>
  ${diagnosticsHtml ? `<button class="tab-btn" data-tab="diagnostics" onclick="showTab('diagnostics')">Diagnostics</button>` : ""}
  <button class="tab-btn" data-tab="results" onclick="showTab('results')">Results</button>
</div>

<div class="tab-panel active" id="tab-score">
${scoreHtml}
</div>

${diagnosticsHtml ? `<div class="tab-panel" id="tab-diagnostics">${diagnosticsHtml}</div>` : ""}

<div class="tab-panel" id="tab-results">
${explainerBanner}
<div class="filters">
  <input id="search" placeholder="Search question, answer, reasoning…" oninput="applyFilters()" style="width:220px">
  <select id="expectedFilter" onchange="applyFilters()">
    <option value="">Expected: any</option>
    ${expectedOptions}
  </select>
  <select id="routedFilter" onchange="applyFilters()">
    <option value="">Routed: any</option>
    ${routedOptions}
  </select>
  <select id="routingFilter" onchange="applyFilters()">
    <option value="">Routing: any</option>
    <option value="match">Match</option>
    <option value="no_match">No match</option>
  </select>
  ${
    evalType === "hitl_2turn"
      ? `<select id="hitlFilter" onchange="applyFilters()">
    <option value="">HITL fired: any</option>
    <option value="turn1">Fired on Turn 1</option>
    <option value="turn2">Fired on Turn 2</option>
    <option value="none">Not fired</option>
  </select>`
      : ""
  }
  <select id="failureFilter" onchange="applyFilters()">
    <option value="">Failure mode: any</option>
    ${failureModeOptions}
  </select>
  <button onclick="clearFilters()" style="font-size:12px;border:1px solid #d1d5db;border-radius:6px;padding:4px 8px;background:#fff;cursor:pointer">Clear</button>
  <span id="count" style="margin-left:8px;font-size:12px;color:#6b7280"></span>
</div>
<div class="filtered-stats" id="filteredStats"></div>

<!-- Table layout (ACTIVE). To switch to the conversation-card layout instead,
     replace this table block with a div#cards wrapper around the row HTML,
     and see the retained/disabled block in the row-builder above + INLINE_JS
     (applyFilters targets '#cards .conv-card' there) + CSS (.conv-card etc.). -->
<div class="table-wrap">
<table id="results-table">
<thead><tr>
${headerCells.join("\n  ")}
</tr></thead>
<tbody id="tbody">
${tableRows}
</tbody>
</table>
</div>
</div>

<script>${INLINE_JS}</script>
</body>
</html>`;
}
